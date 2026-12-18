"""İster 3.1: çekirdek servisi araç olarak çağıran istemci.

Ajanın çekirdeğe giden bütün istekleri buradan geçer:
  - her isteğe `X-Servis-Anahtari` başlığı eklenir (paylaşılan anahtar),
  - her çağrı adım olarak loglanır (İster 3.4): araç adı, HTTP kodu, süre,
  - bağlantı hatası, zaman aşımı ve hata kodları ajanın kendi hata türlerine çevrilir.

Araçlar:
    yerlesimler()                               GET  /ic/yerlesimler
    hava(saat, ilce=None)                       GET  {HAVA_URL}?saat=      (hata: HavaAlinamadi)
    riskler(saat, hava_kayitlari=None, yollar=None)  POST /ic/risk
    rota(kaynak, arac, saat, hava_kayitlari=None)    POST /ic/rota

`hava_kayitlari` verilirse çekirdek riski ve rotayı o hava kayıtlarıyla hesaplar
(İster 3.5: hava kaynağına ulaşılamayınca son bilinen hava).
"""
import time
from typing import Any

import httpx

from ajan.ayarlar import Ayarlar
from ajan.gunluk import AdimGunlugu
from ajan.hatalar import CekirdekErisilemiyor, CekirdekHatasi, HavaAlinamadi

BASLIK = "X-Servis-Anahtari"


class CekirdekIstemcisi:
    def __init__(self, ayarlar: Ayarlar, gunluk: AdimGunlugu, http: httpx.Client):
        self.ayarlar = ayarlar
        self.gunluk = gunluk
        self.http = http

    # ---------- araçlar ----------

    def yerlesimler(self) -> list[dict]:
        return self._cagir("yerlesimler", "GET", "/ic/yerlesimler")

    def hava(self, saat: str | int, ilce: str | None = None) -> list[dict]:
        """O saatin hava kayıtları. Kaynağa ulaşılamazsa, hata dönerse ya da cevap boşsa HavaAlinamadi."""
        params = {"saat": str(saat)} | ({"ilce": ilce} if ilce else {})
        try:
            kayitlar = self._cagir("hava", "GET", self.ayarlar.hava_url, params=params)
        except CekirdekErisilemiyor as e:
            raise HavaAlinamadi(f"Hava verisi alınamadı: hava kaynağına ulaşılamadı "
                                f"({type(e.__cause__).__name__})") from e
        except CekirdekHatasi as e:
            raise HavaAlinamadi(f"Hava verisi alınamadı: hava kaynağı {e.cekirdek_kodu} döndü") from e
        if not isinstance(kayitlar, list) or not kayitlar:
            self.gunluk.adim("hava_bos", saat=str(saat))
            raise HavaAlinamadi("Hava verisi alınamadı: kaynak boş cevap döndü")
        return kayitlar

    def riskler(self, saat: str | int, hava_kayitlari: list[dict] | None = None,
                yollar: list[str] | None = None) -> list[dict]:
        govde: dict[str, Any] = {"saat": str(saat)}
        if hava_kayitlari is not None:
            govde["hava"] = hava_kayitlari
        if yollar is not None:
            govde["yollar"] = yollar
        return self._cagir("riskler", "POST", "/ic/risk", json=govde)

    def rota(self, kaynak: str, arac: str, saat: str | int,
             hava_kayitlari: list[dict] | None = None) -> dict:
        govde: dict[str, Any] = {"kaynak": kaynak, "arac": arac, "saat": str(saat)}
        if hava_kayitlari is not None:
            govde["hava"] = hava_kayitlari
        return self._cagir("rota", "POST", "/ic/rota", json=govde)

    # ---------- ortak çağrı ----------

    def _cagir(self, arac: str, metot: str, adres: str, **istek) -> Any:
        url = adres if adres.startswith("http") else f"{self.ayarlar.cekirdek_url}{adres}"
        anahtar = self.ayarlar.servis_anahtari or ""
        baslangic = time.perf_counter()
        try:
            r = self.http.request(metot, url, headers={BASLIK: anahtar},
                                  timeout=self.ayarlar.zaman_asimi_sn, **istek)
        except httpx.HTTPError as e:  # bağlantı reddi, DNS, zaman aşımı...
            self.gunluk.adim("arac_hatasi", arac=arac, url=url, hata=type(e).__name__,
                             cagri_ms=_ms(baslangic))
            raise CekirdekErisilemiyor(f"Çekirdek servise ulaşılamadı ({arac}): {type(e).__name__}") from e
        self.gunluk.adim("arac_cagrisi", arac=arac, metot=metot, url=url,
                         durum_kodu=r.status_code, cagri_ms=_ms(baslangic))
        try:
            veri = r.json()
        except ValueError:
            veri = None
        if r.status_code >= 400:
            mesaj = veri.get("hata") if isinstance(veri, dict) else None
            raise CekirdekHatasi(r.status_code, mesaj or r.reason_phrase, arac)
        if veri is None:
            raise CekirdekHatasi(502, "JSON olmayan cevap", arac)
        return veri


def _ms(baslangic: float) -> float:
    return round((time.perf_counter() - baslangic) * 1000, 1)
