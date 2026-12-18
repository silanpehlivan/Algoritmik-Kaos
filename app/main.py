"""Kış Kalkanı REST API (İster 1.7).

Hata biçimi her yerde aynı: {"hata": "<açıklama>"}
  404 -> olmayan yol / yerleşim
  400 -> geçersiz parametre veya gövde (ör. durum = "acikk")
"""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from app import ic_api
from app.db import connect, init_schema
from app.erisim import rapor as erisim_raporu
from app.hava import GecersizSaat, hava_listesi, saat_coz
from app.risk import tum_yollarin_riski, yol_riski
from app.rota import rota as rota_bul
from app.kapatma import BilinmeyenYol, kapatmalari_uygula

Durum = Literal["acik", "riskli", "kapali"]
Tip = Literal["asfalt", "stabilize", "toprak"]
Siralama = Literal["rakim", "nufus"]
Yon = Literal["asc", "desc"]

SIRALAMA_SUTUNU = {"rakim": "rakim_m", "nufus": "nufus"}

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


# Swagger (/docs) gerçek hata kodlarını göstersin: FastAPI belgeye 422 yazar ama API 400 döner;
# {id} içeren adreslerde 404 de belgelensin. Yalnızca belge değişir, API davranışı aynı kalır.
_fastapi_openapi = app.openapi


def openapi_belgesi():
    if app.openapi_schema is None:
        belge = _fastapi_openapi()
        semalar = belge.setdefault("components", {}).setdefault("schemas", {})
        semalar.pop("HTTPValidationError", None)
        semalar.pop("ValidationError", None)
        semalar["Hata"] = {
            "type": "object", "required": ["hata"],
            "properties": {"hata": {"type": "string"}, "detay": {"type": "array", "items": {"type": "object"}}},
        }

        def hata(aciklama):
            return {"description": aciklama,
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Hata"}}}}

        for adres, islemler in belge["paths"].items():
            for islem in islemler.values():
                cevaplar = islem["responses"]
                cevaplar.pop("422", None)
                if "requestBody" in islem:
                    cevaplar["400"] = hata("Geçersiz gövde (ör. yeni_durum=acikk) ya da yol zaten bu durumda"
                                           if adres.endswith("/durum") else "Geçersiz gövde")
                elif any(p["in"] == "query" for p in islem.get("parameters", [])):
                    cevaplar["400"] = hata("Geçersiz parametre değeri (ör. durum=acikk, sirala=boy)")
                if "{" in adres:
                    cevaplar["404"] = hata("Kayıt bulunamadı")
    return app.openapi_schema


app.openapi = openapi_belgesi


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
def yerlesim_listesi(ilce: str | None = None, sirala: Siralama | None = None, yon: Yon = "asc"):
    """İster 1.2: ?ilce=... ile filtre, ?sirala=rakim|nufus&yon=asc|desc ile sıralama.

    Merkezlerin nüfusu boş (NULL); nüfusa göre sıralamada yön ne olursa olsun sona kalırlar.
    """
    sql, params = "SELECT * FROM yerlesimler", []
    if ilce is not None:
        sql += " WHERE ilce = ?"
        params.append(ilce)
    if sirala is not None:
        # Sütun adı sabit sözlükten gelir, kullanıcı girdisi SQL'e girmez.
        sutun = SIRALAMA_SUTUNU[sirala]
        sql += f" ORDER BY {sutun} IS NULL, {sutun} {yon.upper()}, id"
    else:
        sql += " ORDER BY id"
    rows = conn.execute(sql, params).fetchall()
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
    """İster 1.3: durum, tip ve hava bölgesine göre filtre; verilenler VE ile birleşir.

    Geçersiz durum/tip değerleri burada zaten 400 döner.
    """
    kosullar, params = [], []
    for sutun, deger in (("durum", durum), ("tip", tip), ("hava_bolgesi", hava_bolgesi)):
        if deger is not None:
            kosullar.append(f"{sutun} = ?")
            params.append(deger)
    sql = "SELECT * FROM yollar"
    if kosullar:
        sql += " WHERE " + " AND ".join(kosullar)
    sql += " ORDER BY id"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


@app.get("/api/yollar/{yol_id}")
def yol_detayi(yol_id: str):
    return yol_getir(yol_id)


class DurumDegisikligi(BaseModel):
    # Boşluklar kırpılır; sadece boşluktan oluşan isim / gerekçe 400 döner.
    model_config = ConfigDict(str_strip_whitespace=True)

    yeni_durum: Durum
    degistiren: str = Field(min_length=1)
    gerekce: str = Field(min_length=1)


@app.patch("/api/yollar/{yol_id}/durum")
def yol_durumu_degistir(yol_id: str, istek: DurumDegisikligi):
    """İster 1.5: durumu değiştirir ve kim / ne zaman / eski -> yeni / gerekçe olarak geçmişe yazar.

    Eski durumu okuma, aynı durum kontrolü, güncelleme ve geçmiş kaydı tek işlemdedir.
    BEGIN IMMEDIATE yazma kilidini okumadan önce alır: aynı anda gelen ikinci istek
    birincinin bitmesini bekler ve onun yazdığı durumu "eski" olarak görür.
    """
    with conn:  # hata yoksa commit; 404 / 400 / veritabanı hatasında rollback, hiçbir şey yazılmaz
        conn.execute("BEGIN IMMEDIATE")
        eski = yol_getir(yol_id)["durum"]  # yoksa 404; geçersiz yeni_durum zaten 400
        if eski == istek.yeni_durum:
            raise HTTPException(400, f"Yol zaten '{eski}' durumunda: {yol_id}")
        zaman = datetime.now(timezone.utc).isoformat(timespec="seconds")  # kilit içinde: sıra bozulmaz
        conn.execute("UPDATE yollar SET durum = ? WHERE id = ?", (istek.yeni_durum, yol_id))
        cur = conn.execute(
            "INSERT INTO yol_durum_gecmisi (yol_id, degistiren, zaman, eski_durum, yeni_durum, gerekce)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (yol_id, istek.degistiren, zaman, eski, istek.yeni_durum, istek.gerekce),
        )
        kayit = conn.execute("SELECT * FROM yol_durum_gecmisi WHERE id = ?", (cur.lastrowid,)).fetchone()
        yol = yol_getir(yol_id)
    return {"yol": yol, "degisiklik": dict(kayit)}


@app.get("/api/yollar/{yol_id}/gecmis")
def yol_gecmisi(yol_id: str):
    """İster 1.5: yolun durum değişiklikleri, eskiden yeniye."""
    yol_getir(yol_id)
    rows = conn.execute(
        "SELECT * FROM yol_durum_gecmisi WHERE yol_id = ? ORDER BY zaman, id", (yol_id,)
    ).fetchall()
    return [dict(r) for r in rows]


# ---------- S1: Fırtına uyarısı (AKOM kapatma listesi) ----------

class KapatmaListesi(BaseModel):
    kaynak: str = Field(min_length=1)
    kapatilan_yollar: list[str] = Field(min_length=1)


@app.post("/api/kapatmalar")
def kapatma_listesi_aktar(liste: KapatmaListesi):
    """S1: listedeki yolları kapatır, geçmişe yazar (degistiren=AKOM) ve güncel raporu döner."""
    try:
        sonuc = kapatmalari_uygula(conn, liste.kapatilan_yollar, liste.kaynak)
    except BilinmeyenYol as e:
        raise HTTPException(400, str(e))
    return {**sonuc, "rapor": erisim_raporu(conn)}


@app.get("/api/analiz/hastaneye-ulasamayan-koyler")
def hastaneye_ulasamayan_koyler():
    """S1: kapalı yol geçilemez, riskli yol geçilebilir; hastaneye ulaşımı kalmayan köyler ve toplam nüfus."""
    return erisim_raporu(conn)


# ---------- Modül 2: hava ----------

@app.get("/hava")
@app.get("/api/hava")
def hava_verisi(ilce: str | None = None, saat: str | None = None):
    """İster 2.1: senaryo günü hava verisi. Örn. ?ilce=Hizan&saat=05 (saat 5, 05 ya da 05:00).

    İki filtre de isteğe bağlı; verilmezse 7 ilçe × 24 saatin tamamı döner.
    """
    try:
        return hava_listesi(ilce, saat)
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---------- Modül 2: risk motoru ----------

# S4 (Bitlis Valiliği kararı): ?valilik=true ile gece ve çamur kuralları eklenir (app/risk.py).
# Varsayılan kapalı: Modül 2'nin organizatör örnekleri ve harita aynen kalır.
VALILIK = Query(False, description="S4 Valilik kararı: gece (22:00–06:00, ≥1800 m) ve çamur (toprak, >0 °C) kuralları, +1'er puan")

@app.get("/api/risk")
def risk_listesi(saat: str, durum: Durum | None = None, valilik: bool = VALILIK):
    """İster 2.2: verilen saatte tüm yolların risk skoru, etken dökümü ve durumu.

    `durum` manuel durum kurallarından sonraki son durumdur; `?durum=` ile süzülebilir.
    """
    try:
        sonuc = tum_yollarin_riski(conn, saat, valilik=valilik)
    except GecersizSaat as e:
        raise HTTPException(400, str(e))
    return [r for r in sonuc if durum is None or r["durum"] == durum]


@app.get("/api/risk/{yol_id}")
def yol_risk_detayi(yol_id: str, saat: str, valilik: bool = VALILIK):
    """İster 2.2: tek yolun verilen saatteki risk skoru ve durumu."""
    yol = yol_getir(yol_id)
    try:
        return yol_riski(yol, saat_coz(saat), valilik=valilik)
    except GecersizSaat as e:
        raise HTTPException(400, str(e))


# ---------- Modül 2: rota ----------

@app.get("/api/rota")
def en_yakin_hastaneye_rota(kaynak: str, saat: str, arac: Literal["standart", "4x4"] = "standart",
                            valilik: bool = VALILIK):
    """İster 2.3: kaynak yerleşim + araç tipi + saat -> en yakın hastane, maliyet, yol listesi.

    Standart araç yalnızca açık, 4x4 açık ve riskli yolları kullanır; riskli yolda uzunluk ×1,5.
    Hiçbir hastaneye yol yoksa `sonuc` = "ULAŞILAMAZ" (200 döner; bu bir hata değil, cevaptır).
    Olmayan yerleşim 404, geçersiz saat veya araç 400.
    """
    yerlesim_getir(kaynak)
    try:
        return rota_bul(conn, kaynak, arac, saat, valilik)
    except GecersizSaat as e:
        raise HTTPException(400, str(e))


# ---------- Modül 3: iç API ve sağlık ----------

# İster 3.1: ajan servisinin araç olarak çağırdığı /ic/* (paylaşılan anahtar ister).
app.include_router(ic_api.router_kur(conn))


@app.get("/health", tags=["Sağlık"])
def saglik():
    """İster 3.4: servis ayakta mı, veritabanı ve hava verisi okunuyor mu. Anahtar istemez."""
    try:
        yerlesim = conn.execute("SELECT COUNT(*) FROM yerlesimler").fetchone()[0]
        yol = conn.execute("SELECT COUNT(*) FROM yollar").fetchone()[0]
    except sqlite3.Error as e:
        return JSONResponse(status_code=503, content={
            "durum": "hata", "servis": "cekirdek", "hata": f"Veritabanı okunamadı: {e}"})
    hazir = yerlesim > 0 and yol > 0
    return JSONResponse(status_code=200 if hazir else 503, content={
        "durum": "ok" if hazir else "veri_yok",
        "servis": "cekirdek",
        "yerlesim": yerlesim,
        "yol": yol,
        "hava_kaydi": len(hava_listesi()),
    })


# ---------- Ön yüz ----------

@app.get("/", include_in_schema=False)
def ana_sayfa():
    return FileResponse(STATIC / "index.html")
