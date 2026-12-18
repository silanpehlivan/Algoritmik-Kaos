"""İster 3.4 / 3.5: hava kaynağı servisi.

Gerçekte hava verisi dışarıdan (ör. meteoroloji) gelir. docker compose'da bunu ayrı bir
servis temsil eder: data/hava.json'u `GET /hava?saat=&ilce=` ile sunar. Ajan havayı buradan
alır; servis durdurulunca (docker compose stop hava) ajanın "hava verisi alınamadı"
durumu denenebilir (İster 3.5). Çekirdek kendi risk hesabında hava.json'u doğrudan okur.

Servisler arası çağrı olduğu için `X-Servis-Anahtari` ister. /health anahtar istemez.
Çalıştırma: uvicorn app.hava_servisi:app --port 8002
"""
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.hava import hava_listesi
from app.servis_anahtari import servis_anahtari_dogrula

app = FastAPI(title="Kış Kalkanı Hava Servisi", version="0.1.0")


@app.exception_handler(HTTPException)
async def http_hata(_: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"hata": exc.detail})


@app.get("/health", tags=["Sağlık"])
def saglik():
    try:
        kayit = len(hava_listesi())
    except (OSError, ValueError) as e:
        return JSONResponse(status_code=503, content={"durum": "hata", "servis": "hava", "hata": str(e)})
    return {"durum": "ok", "servis": "hava", "hava_kaydi": kayit}


@app.get("/hava", dependencies=[Depends(servis_anahtari_dogrula)], tags=["Hava"])
def hava(saat: str | None = None, ilce: str | None = None):
    """Hava kayıtları; ilçe ve saat filtreleri isteğe bağlı (saat 5, 05 ya da 05:00)."""
    try:
        return hava_listesi(ilce, saat)
    except ValueError as e:
        raise HTTPException(400, str(e))
