"""Kış Kalkanı REST API (İster 1.7).

Hata biçimi her yerde aynı: {"hata": "<açıklama>"}
  404 -> olmayan yol / yerleşim
  400 -> geçersiz parametre veya gövde (ör. durum = "acikk")
"""
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.db import connect, init_schema

Durum = Literal["acik", "riskli", "kapali"]
Tip = Literal["asfalt", "stabilize", "toprak"]

app = FastAPI(title="Kış Kalkanı API", version="0.1.0")
conn = connect()
init_schema(conn)

STATIC = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


# ---------- Hata kodları ----------

@app.exception_handler(HTTPException)
async def http_hata(_: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"hata": exc.detail})


@app.exception_handler(RequestValidationError)
async def gecersiz_istek(_: Request, exc: RequestValidationError):
    # FastAPI varsayılanı 422; şartname geçersiz değer için 400 istiyor.
    alanlar = [
        {"alan": ".".join(str(p) for p in e["loc"][1:]), "mesaj": e["msg"]}
        for e in exc.errors()
    ]
    return JSONResponse(status_code=400, content={"hata": "Geçersiz istek", "detay": alanlar})


def yol_getir(yol_id: str) -> dict:
    row = conn.execute("SELECT * FROM yollar WHERE id = ?", (yol_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"Yol bulunamadı: {yol_id}")
    return dict(row)


def yerlesim_getir(yerlesim_id: str) -> dict:
    row = conn.execute("SELECT * FROM yerlesimler WHERE id = ?", (yerlesim_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"Yerleşim bulunamadı: {yerlesim_id}")
    d = dict(row)
    d["hastane"] = bool(d["hastane"])
    return d


# ---------- Yerleşimler ----------

@app.get("/api/yerlesimler")
def yerlesim_listesi():
    # TODO(F1ratbl, #2 / İster 1.2): ?ilce=..., ?sirala=rakim|nufus, ?yon=asc|desc
    rows = conn.execute("SELECT * FROM yerlesimler ORDER BY id").fetchall()
    return [{**dict(r), "hastane": bool(r["hastane"])} for r in rows]


@app.get("/api/yerlesimler/{yerlesim_id}")
def yerlesim_detayi(yerlesim_id: str):
    """İster 1.6: yerleşim bilgisi + bağlı yollar + tekrarsız komşular."""
    y = yerlesim_getir(yerlesim_id)
    # Yollar çift yönlü: yerleşim yolun başlangıcında da bitişinde de olabilir.
    yollar = conn.execute(
        "SELECT * FROM yollar WHERE baslangic = ? OR bitis = ? ORDER BY uzunluk_km, id",
        (yerlesim_id, yerlesim_id),
    ).fetchall()
    komsular = {}  # anahtar komşunun id'si: iki yol aynı komşuya gitse de bir kez yazılır
    y["bagli_yollar"] = []
    for yol in yollar:
        komsu_id = yol["bitis"] if yol["baslangic"] == yerlesim_id else yol["baslangic"]
        if komsu_id not in komsular:
            komsular[komsu_id] = yerlesim_getir(komsu_id)
        y["bagli_yollar"].append({**dict(yol), "komsu_id": komsu_id, "komsu_ad": komsular[komsu_id]["ad"]})
    y["komsular"] = list(komsular.values())
    return y


# ---------- Yollar ----------

@app.get("/api/yollar")
def yol_listesi(durum: Durum | None = None, tip: Tip | None = None, hava_bolgesi: str | None = None):
    # Geçersiz durum/tip değerleri burada zaten 400 döner.
    # TODO(F1ratbl, #3 / İster 1.3): parametrelere göre filtrele
    return [dict(r) for r in conn.execute("SELECT * FROM yollar ORDER BY id").fetchall()]


@app.get("/api/yollar/{yol_id}")
def yol_detayi(yol_id: str):
    return yol_getir(yol_id)


class DurumDegisikligi(BaseModel):
    yeni_durum: Durum
    degistiren: str = Field(min_length=1)
    gerekce: str = Field(min_length=1)


@app.patch("/api/yollar/{yol_id}/durum")
def yol_durumu_degistir(yol_id: str, istek: DurumDegisikligi):
    yol_getir(yol_id)  # yoksa 404; geçersiz yeni_durum zaten 400
    # TODO(F1ratbl, #5 / İster 1.5): yollar.durum güncelle + yol_durum_gecmisi'ne kayıt yaz
    raise HTTPException(501, "Henüz yapılmadı (#5)")


@app.get("/api/yollar/{yol_id}/gecmis")
def yol_gecmisi(yol_id: str):
    yol_getir(yol_id)
    # TODO(F1ratbl, #5 / İster 1.5): yol_durum_gecmisi'nden zamana göre sırala
    raise HTTPException(501, "Henüz yapılmadı (#5)")


# ---------- Ön yüz ----------

@app.get("/", include_in_schema=False)
def ana_sayfa():
    return FileResponse(STATIC / "index.html")
