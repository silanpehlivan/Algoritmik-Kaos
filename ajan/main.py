"""Kış Kalkanı ajan servisi (İster 3.1, 3.4).

    GET  /health                 servis ayakta mı; çekirdeğe ulaşılıyor mu (anahtar istemez)
    POST /api/sor                {"soru": "..."} -> gerekçeli JSON cevap (akış: ajan/akis.py)
    GET  /api/gunluk             son isteklerin listesi
    GET  /api/gunluk/{istek_id}  bir isteğin adım adım logu

Ajan çekirdeğin koduna ya da veritabanına erişmez; çekirdeği yalnızca HTTP üzerinden,
paylaşılan anahtarla çağırır (ajan/cekirdek.py). Hiçbir hatada çökmez: her hata
{"hata": "...", "istek_id": "..."} olarak döner ve loglanır.

Yerelde: CEKIRDEK_URL=http://localhost:8000 SERVIS_ANAHTARI=... uvicorn ajan.main:app --port 8001
"""
import threading
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ajan import akis, hava_yedegi
from ajan.ayarlar import ayarlari_oku
from ajan.cekirdek import CekirdekIstemcisi
from ajan.gunluk import AdimGunlugu, istek_adimlari, son_istekler
from ajan.hatalar import AjanHatasi, HavaAlinamadi

ORNEK_SORU = "Saat 10:00'da Taşlıyamaç'tan ambulans çıkarsa hangi hastaneye gider, hangi yoldan?"

_http = httpx.Client()


def havayi_onceden_al(http: httpx.Client, *, deneme: int = 60, bekleme_sn: float = 2.0) -> list[int]:
    """İster 3.5: açılışta her saatin havasını önbelleğe alır; hava kaynağı ilk sorudan önce
    kesilse de ajan son bilinen veriyle cevap verir. Kaynak ajandan geç açılırsa bir süre yeniden
    dener; hiç ulaşamazsa yalnızca loglar (ajan yine çalışır, ilk soruda kaynağı yeniden dener).
    """
    gunluk = AdimGunlugu("hava_onbellegi")
    for _ in range(deneme):
        try:
            saatler = hava_yedegi.onbellegi_doldur(CekirdekIstemcisi(ayarlari_oku(), gunluk, http))
        except HavaAlinamadi:
            time.sleep(bekleme_sn)
            continue
        except Exception as e:  # açılıştaki bu hazırlık ajanı hiçbir hatada durdurmaz
            gunluk.adim("hava_onbellegi_hatasi", hata=type(e).__name__, mesaj=str(e))
            return []
        gunluk.adim("hava_onbellegi_dolduruldu", yeni_saat=len(saatler))
        return saatler
    gunluk.adim("hava_onbellegi_doldurulamadi", deneme=deneme)
    return []


@asynccontextmanager
async def _yasam_dongusu(_: FastAPI):
    ayarlar = ayarlari_oku()
    AdimGunlugu("baslangic").adim(
        "servis_basladi", cekirdek_url=ayarlar.cekirdek_url, hava_url=ayarlar.hava_url,
        servis_anahtari="tanimli" if ayarlar.servis_anahtari else "yok")
    threading.Thread(target=havayi_onceden_al, args=(_http,), name="hava_onbellegi", daemon=True).start()
    yield


app = FastAPI(title="Kış Kalkanı Ajan Servisi", version="0.1.0", lifespan=_yasam_dongusu)


def http_istemcisi() -> httpx.Client:
    """Çekirdeğe ve hava kaynağına giden HTTP istemcisi (testlerde değiştirilir)."""
    return _http


@app.exception_handler(HTTPException)
async def http_hata(_: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"hata": exc.detail})


@app.exception_handler(RequestValidationError)
async def gecersiz_istek(_: Request, exc: RequestValidationError):
    alanlar = [{"alan": ".".join(str(p) for p in e["loc"][1:]), "mesaj": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=400, content={"hata": "Geçersiz istek", "detay": alanlar})


class SoruIstegi(BaseModel):
    soru: str = Field(min_length=1, max_length=500, examples=[ORNEK_SORU])


@app.get("/health", tags=["Sağlık"])
def saglik(http: httpx.Client = Depends(http_istemcisi)):
    """İster 3.4: ajan ayakta. Çekirdeğin durumu da yazılır; çekirdek kapalı olsa da ajan 200 döner."""
    ayarlar = ayarlari_oku()
    try:
        r = http.get(f"{ayarlar.cekirdek_url}/health", timeout=2)
        cekirdek = "ok" if r.status_code == 200 else f"hata ({r.status_code})"
    except httpx.HTTPError:
        cekirdek = "erisilemiyor"
    return {
        "durum": "ok",
        "servis": "ajan",
        "cekirdek": cekirdek,
        "servis_anahtari": "tanimli" if ayarlar.servis_anahtari else "yok",
    }


@app.post("/api/sor", tags=["Ajan"])
def sor(istek: SoruIstegi, http: httpx.Client = Depends(http_istemcisi)):
    """Doğal dildeki soruyu cevaplar. Cevap başlığındaki X-Istek-Id ile adımlar /api/gunluk/{id} altında."""
    gunluk = AdimGunlugu()
    gunluk.adim("soru_alindi", soru=istek.soru)
    cekirdek = CekirdekIstemcisi(ayarlari_oku(), gunluk, http)
    try:
        cevap = akis.cevapla(istek.soru, cekirdek, gunluk)
    except NotImplementedError as e:
        return _hata_cevabi(gunluk, 501, str(e))
    except AjanHatasi as e:
        return _hata_cevabi(gunluk, e.durum_kodu, str(e))
    except Exception as e:  # ajan çökmez: beklenmeyen hata da JSON döner ve loglanır
        gunluk.adim("beklenmeyen_hata", hata=type(e).__name__, mesaj=str(e))
        return _hata_cevabi(gunluk, 500, "Beklenmeyen hata; ayrıntı ajan logunda")
    gunluk.adim("cevap_gonderildi", durum_kodu=200)
    return JSONResponse(jsonable_encoder(cevap), headers={"X-Istek-Id": gunluk.istek_id})


def _hata_cevabi(gunluk: AdimGunlugu, kod: int, mesaj: str) -> JSONResponse:
    gunluk.adim("hata_cevabi", durum_kodu=kod, hata=mesaj)
    return JSONResponse(status_code=kod, content={"hata": mesaj, "istek_id": gunluk.istek_id},
                        headers={"X-Istek-Id": gunluk.istek_id})


@app.get("/api/gunluk", tags=["Log"])
def gunluk_listesi():
    """Son isteklerin kimlikleri ve ilk adımları (en yeni başta)."""
    return son_istekler()


@app.get("/api/gunluk/{istek_id}", tags=["Log"])
def gunluk_detayi(istek_id: str):
    """Bir isteğin bütün adımları: soru, araç çağrıları (kod ve süre), cevap ya da hata."""
    adimlar = istek_adimlari(istek_id)
    if adimlar is None:
        raise HTTPException(404, f"İstek bulunamadı: {istek_id}")
    return adimlar
