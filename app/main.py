"""Kış Kalkanı REST API (İster 1.7).

Hata biçimi her yerde aynı: {"hata": "<açıklama>"}
  404 -> olmayan yol / yerleşim
  400 -> geçersiz parametre veya gövde (ör. durum = "acikk")
"""
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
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
def yerlesim_listesi(
    ilce: str | None = None,
    tur: Literal["merkez", "koy"] | None = None,
    sirala: Literal["rakim", "nufus", "ad"] | None = None,
    yon: Literal["asc", "desc"] = "asc",
):
    """İster 1.2: ilçeye göre filtre, rakım / nüfusa göre sıralama."""
    sql, args = "SELECT * FROM yerlesimler WHERE 1=1", []
    if ilce:
        sql += " AND ilce = ?"
        args.append(ilce)
    if tur:
        sql += " AND tur = ?"
        args.append(tur)
    # Sütun adları sabit sözlükten gelir, kullanıcı girdisi SQL'e doğrudan girmez.
    kolon = {"rakim": "rakim_m", "nufus": "nufus", "ad": "ad"}.get(sirala, "id")
    yon_sql = "DESC" if yon == "desc" else "ASC"
    # Nüfusu olmayan merkezler sıralamada hep sona düşsün.
    sql += f" ORDER BY {kolon} IS NULL, {kolon} {yon_sql}, id"
    rows = conn.execute(sql, args).fetchall()
    return [{**dict(r), "hastane": bool(r["hastane"])} for r in rows]


@app.get("/api/ilceler")
def ilce_listesi():
    return [r[0] for r in conn.execute("SELECT DISTINCT ilce FROM yerlesimler ORDER BY ilce")]


@app.get("/api/yerlesimler/{yerlesim_id}")
def yerlesim_detayi(yerlesim_id: str):
    """İster 1.6: bağlı yollar ve komşu yerleşimler."""
    y = yerlesim_getir(yerlesim_id)
    rows = conn.execute(
        """SELECT r.*, k.id AS komsu_id, k.ad AS komsu_ad, k.ilce AS komsu_ilce, k.tur AS komsu_tur
           FROM yollar r
           JOIN yerlesimler k ON k.id = CASE WHEN r.baslangic = ? THEN r.bitis ELSE r.baslangic END
           WHERE r.baslangic = ? OR r.bitis = ?
           ORDER BY r.id""",
        (yerlesim_id, yerlesim_id, yerlesim_id),
    ).fetchall()
    y["bagli_yollar"] = []
    komsular = {}
    for r in rows:
        d = dict(r)
        komsu = {"id": d.pop("komsu_id"), "ad": d.pop("komsu_ad"),
                 "ilce": d.pop("komsu_ilce"), "tur": d.pop("komsu_tur")}
        d["komsu"] = komsu
        y["bagli_yollar"].append(d)
        komsular.setdefault(komsu["id"], {**komsu, "yollar": []})["yollar"].append(d["id"])
    y["komsular"] = list(komsular.values())
    return y


# ---------- Yollar ----------

@app.get("/api/yollar")
def yol_listesi(durum: Durum | None = None, tip: Tip | None = None, hava_bolgesi: str | None = None):
    """İster 1.3: duruma, tipe ve hava bölgesine göre filtre. Geçersiz değer -> 400."""
    sql, args = "SELECT * FROM yollar WHERE 1=1", []
    for kolon, deger in (("durum", durum), ("tip", tip), ("hava_bolgesi", hava_bolgesi)):
        if deger:
            sql += f" AND {kolon} = ?"
            args.append(deger)
    return [dict(r) for r in conn.execute(sql + " ORDER BY id", args).fetchall()]


@app.get("/api/yollar/{yol_id}")
def yol_detayi(yol_id: str):
    return yol_getir(yol_id)


class DurumDegisikligi(BaseModel):
    yeni_durum: Durum
    degistiren: str = Field(min_length=1, pattern=r"\S")
    gerekce: str = Field(min_length=1, pattern=r"\S")


@app.patch("/api/yollar/{yol_id}/durum")
def yol_durumu_degistir(yol_id: str, istek: DurumDegisikligi):
    """İster 1.5: durumu değiştirir ve değişikliği geçmişe yazar."""
    yol = yol_getir(yol_id)  # yoksa 404; geçersiz yeni_durum zaten 400
    if yol["durum"] == istek.yeni_durum:
        raise HTTPException(400, f"Yol zaten '{istek.yeni_durum}' durumunda")
    zaman = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with conn:  # güncelleme ve geçmiş kaydı tek işlemde
        conn.execute("UPDATE yollar SET durum = ? WHERE id = ?", (istek.yeni_durum, yol_id))
        conn.execute(
            "INSERT INTO yol_durum_gecmisi (yol_id, degistiren, zaman, eski_durum, yeni_durum, gerekce)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (yol_id, istek.degistiren.strip(), zaman, yol["durum"], istek.yeni_durum, istek.gerekce.strip()),
        )
    return yol_getir(yol_id)


@app.get("/api/yollar/{yol_id}/gecmis")
def yol_gecmisi(yol_id: str):
    yol_getir(yol_id)
    rows = conn.execute(
        "SELECT * FROM yol_durum_gecmisi WHERE yol_id = ? ORDER BY zaman DESC, id DESC", (yol_id,)
    ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/gecmis")
def tum_gecmis(limit: int = Query(default=50, ge=1, le=500)):
    rows = conn.execute(
        "SELECT * FROM yol_durum_gecmisi ORDER BY zaman DESC, id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


# ---------- Ön yüz ----------

@app.get("/", include_in_schema=False)
def ana_sayfa():
    return FileResponse(STATIC / "index.html")
