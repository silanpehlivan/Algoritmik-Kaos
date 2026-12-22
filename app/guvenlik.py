"""Canlı ortam korumaları: güvenlik başlıkları, istek sınırı ve gövde boyutu sınırı.

    ISTEK_SINIRI        IP başına dakikadaki istek (varsayılan 300; 0 kapatır)
    YAZMA_SINIRI        IP başına dakikadaki yazma isteği: PATCH, POST... (varsayılan 30; 0 kapatır).
                        Operatör anahtarını deneme yoluyla bulmayı da yavaşlatır.
    ISTEMCI_IP_BASLIGI  istemcinin IP'sini taşıyan başlık. Yalnızca sunucunun önündeki vekil bu
                        başlığı kendisi yazıyorsa tanımlanmalı, yoksa istemci uydurabilir.
                        Render'da varsayılan CF-Connecting-IP (Render, Cloudflare'in arkasındadır).

Sayaçlar bellektedir: tek süreç için yeterlidir, yeniden başlatmada sıfırlanır.
"""
import os
import threading
import time

from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders

PENCERE_SN = 60
AZAMI_GOVDE = 64 * 1024
AZAMI_IP = 10_000

CSP = ("default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
# Swagger ve ReDoc sayfaları kodunu CDN'den ve satır içi betikten yükler.
CSP_BELGE = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
             "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
             "font-src https://fonts.gstatic.com; img-src 'self' data: https:; worker-src blob:; "
             "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
BASLIKLAR = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    # OpenStreetMap karo sunucusu Referer ister: no-referrer yapılırsa harita gelmez.
    "Referrer-Policy": "strict-origin-when-cross-origin",
    # Sesli mod mikrofonu kullanır.
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
    "Strict-Transport-Security": "max-age=31536000",  # tarayıcılar düz HTTP'de yok sayar
}


class IstekSayaci:
    """Sabit pencereli sayaç: her anahtar için PENCERE_SN içindeki istek sayısı."""

    def __init__(self):
        self._kilit = threading.Lock()
        self._pencere = None
        self._sayilar: dict[tuple, int] = {}

    def izin_var(self, anahtar: tuple, sinir: int) -> bool:
        if sinir <= 0:
            return True
        with self._kilit:
            pencere = int(time.monotonic() // PENCERE_SN)
            if pencere != self._pencere or len(self._sayilar) >= AZAMI_IP:
                self._pencere, self._sayilar = pencere, {}
            sayi = self._sayilar[anahtar] = self._sayilar.get(anahtar, 0) + 1
            return sayi <= sinir


def _sinir(ad: str, varsayilan: int) -> int:
    return int(os.environ.get(ad, "").strip() or varsayilan)


def istemci_ip(scope) -> str | None:
    """İstemcinin IP'si; vekilin başlığı bekleniyor ama gelmediyse None.

    None'da sınır uygulanmaz: vekilin IP'si sayılsaydı bütün kullanıcılar tek sayacı paylaşır,
    biri sınırı doldurunca site herkese kapanırdı.
    """
    baslik = os.environ.get("ISTEMCI_IP_BASLIGI", "").strip()
    if not baslik and os.environ.get("RENDER"):
        baslik = "CF-Connecting-IP"
    if baslik:
        return Headers(scope=scope).get(baslik)
    return scope["client"][0] if scope.get("client") else None


class Koruma:
    """ASGI katmanı. /health sınırlanmaz: barındırma platformu onu sürekli yoklar."""

    def __init__(self, app):
        self.app = app
        self.sayac = IstekSayaci()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def baslikli_gonder(mesaj):
            if mesaj["type"] == "http.response.start":
                basliklar = MutableHeaders(scope=mesaj)
                for ad, deger in BASLIKLAR.items():
                    basliklar[ad] = deger
                belge = scope["path"].startswith(("/docs", "/redoc"))
                basliklar["Content-Security-Policy"] = CSP_BELGE if belge else CSP
            await send(mesaj)

        if not self._izin_var(scope):
            cevap = JSONResponse({"hata": "Çok fazla istek gönderildi, biraz sonra yeniden deneyin"},
                                 status_code=429, headers={"Retry-After": str(PENCERE_SN)})
            return await cevap(scope, receive, baslikli_gonder)

        if scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, baslikli_gonder)

        # Gövde uygulamaya verilmeden okunur: Content-Length'e güvenmeden sınırı aşan istek kesilir.
        govde = b""
        while True:
            mesaj = await receive()
            if mesaj["type"] == "http.disconnect":
                return
            govde += mesaj.get("body", b"")
            if len(govde) > AZAMI_GOVDE:
                cevap = JSONResponse({"hata": "İstek gövdesi çok büyük"}, status_code=413)
                return await cevap(scope, receive, baslikli_gonder)
            if not mesaj.get("more_body"):
                break
        verildi = False

        async def govdeyi_ver():
            nonlocal verildi
            if verildi:
                return await receive()
            verildi = True
            return {"type": "http.request", "body": govde, "more_body": False}

        await self.app(scope, govdeyi_ver, baslikli_gonder)

    def _izin_var(self, scope) -> bool:
        ip = istemci_ip(scope)
        if ip is None or scope["path"] == "/health":
            return True
        # /ic/* anahtarlıdır ve bütün çağrıları tek adresten (ajan) gelir: yazma sayılmaz.
        yazma = scope["method"] not in ("GET", "HEAD", "OPTIONS") and not scope["path"].startswith("/ic/")
        if yazma and not self.sayac.izin_var((ip, "yazma"), _sinir("YAZMA_SINIRI", 30)):
            return False
        return self.sayac.izin_var((ip, "istek"), _sinir("ISTEK_SINIRI", 300))
