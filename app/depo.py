"""Veri erişim katmanı (repository): çekirdekteki bütün SQL burada.

API katmanı (app/main.py, app/ic_api.py) ve iş mantığı (app/risk.py, app/rota.py,
app/erisim.py, app/kapatma.py) veritabanına yalnızca bu fonksiyonlarla erişir. Böylece:
    - sorgular tek yerde, /api ve /ic aynı fonksiyonlardan beslenir (tekrar yok),
    - kullanıcı girdisi SQL'e yalnızca `?` parametresiyle girer; sütun adları sabit sözlükten gelir,
    - durum değişikliği ve geçmiş kaydı tek bir yerde, aynı kurallarla yazılır.

`conn`: app.db.connect() bağlantısı (thread başına ayrı SQLite bağlantısı).
"""
from datetime import datetime, timezone

SIRALAMA_SUTUNU = {"rakim": "rakim_m", "nufus": "nufus"}
YOL_FILTRELERI = ("durum", "tip", "hava_bolgesi")


class YolBulunamadi(LookupError):
    pass


class AyniDurum(ValueError):
    pass


def _yerlesim(row) -> dict:
    d = dict(row)
    d["hastane"] = bool(d["hastane"])
    return d


def simdi() -> str:
    """Geçmiş kayıtlarındaki zaman: ISO 8601, UTC, saniye hassasiyetinde."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- Yerleşimler ----------

def yerlesim(conn, yerlesim_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM yerlesimler WHERE id = ?", (yerlesim_id,)).fetchone()
    return None if row is None else _yerlesim(row)


def yerlesimler(conn, ilce: str | None = None, sirala: str | None = None, yon: str = "asc") -> list[dict]:
    """İlçe filtresi ve rakım/nüfus sıralaması. Nüfusu boş olan merkezler yön ne olursa olsun sona kalır."""
    sql, params = "SELECT * FROM yerlesimler", []
    if ilce is not None:
        sql += " WHERE ilce = ?"
        params.append(ilce)
    if sirala is not None:
        sutun = SIRALAMA_SUTUNU[sirala]                       # sabit sözlük: girdi SQL'e girmez
        yon_sql = "DESC" if yon == "desc" else "ASC"
        sql += f" ORDER BY {sutun} IS NULL, {sutun} {yon_sql}, id"
    else:
        sql += " ORDER BY id"
    return [_yerlesim(r) for r in conn.execute(sql, params).fetchall()]


def bagli_yollar(conn, yerlesim_id: str) -> list[dict]:
    """Yerleşime bağlı yollar (yollar çift yönlü: başlangıç ya da bitiş olabilir)."""
    return [dict(r) for r in conn.execute(
        "SELECT * FROM yollar WHERE baslangic = ? OR bitis = ? ORDER BY uzunluk_km, id",
        (yerlesim_id, yerlesim_id))]


# ---------- Yollar ----------

def yol(conn, yol_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM yollar WHERE id = ?", (yol_id,)).fetchone()
    return None if row is None else dict(row)


def yollar(conn, **filtre) -> list[dict]:
    """Durum, tip ve hava bölgesine göre filtre; verilenler VE ile birleşir."""
    kosullar, params = [], []
    for sutun in YOL_FILTRELERI:                              # sabit liste: girdi SQL'e girmez
        if filtre.get(sutun) is not None:
            kosullar.append(f"{sutun} = ?")
            params.append(filtre[sutun])
    sql = "SELECT * FROM yollar"
    if kosullar:
        sql += " WHERE " + " AND ".join(kosullar)
    return [dict(r) for r in conn.execute(sql + " ORDER BY id", params).fetchall()]


def yol_gecmisi(conn, yol_id: str) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM yol_durum_gecmisi WHERE yol_id = ? ORDER BY zaman, id", (yol_id,))]


def sayilar(conn) -> tuple[int, int]:
    """(yerleşim sayısı, yol sayısı): sağlık kontrolü için."""
    return (conn.execute("SELECT COUNT(*) FROM yerlesimler").fetchone()[0],
            conn.execute("SELECT COUNT(*) FROM yollar").fetchone()[0])


# ---------- Durum değişikliği ----------

def durum_yaz(conn, yol_id: str, eski: str, yeni: str, degistiren: str, gerekce: str,
              zaman: str | None = None) -> int:
    """Yolun durumunu günceller ve geçmişe yazar; kayıt id'sini döner.

    İşlemi (transaction) çağıran açar: tek değişiklikte `durum_degistir`, toplu kapatmada
    app/kapatma.py. Böylece güncelleme ve geçmiş kaydı her zaman birlikte yazılır ya da hiç yazılmaz.
    """
    conn.execute("UPDATE yollar SET durum = ? WHERE id = ?", (yeni, yol_id))
    cur = conn.execute(
        "INSERT INTO yol_durum_gecmisi (yol_id, degistiren, zaman, eski_durum, yeni_durum, gerekce)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (yol_id, degistiren, zaman or simdi(), eski, yeni, gerekce),
    )
    return cur.lastrowid


def durum_degistir(conn, yol_id: str, yeni: str, degistiren: str, gerekce: str) -> tuple[dict, dict]:
    """İster 1.5: (güncel yol, geçmiş kaydı). Yol yoksa YolBulunamadi, durum aynıysa AyniDurum.

    BEGIN IMMEDIATE yazma kilidini okumadan önce alır: aynı anda gelen ikinci istek birincinin
    bitmesini bekler ve onun yazdığı durumu "eski" olarak görür. Hata olursa rollback.
    """
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        mevcut = yol(conn, yol_id)
        if mevcut is None:
            raise YolBulunamadi(f"Yol bulunamadı: {yol_id}")
        if mevcut["durum"] == yeni:
            raise AyniDurum(f"Yol zaten '{yeni}' durumunda: {yol_id}")
        kayit_id = durum_yaz(conn, yol_id, mevcut["durum"], yeni, degistiren, gerekce)
        kayit = dict(conn.execute("SELECT * FROM yol_durum_gecmisi WHERE id = ?", (kayit_id,)).fetchone())
        return yol(conn, yol_id), kayit


# ---------- Algoritmaların girdileri ----------

def risk_icin_yollar(conn) -> list[dict]:
    """Risk motoru (2.2) için bütün yollar, id sırasıyla."""
    return [dict(r) for r in conn.execute("SELECT * FROM yollar ORDER BY id")]


def graf(conn) -> tuple[list[dict], list[dict]]:
    """Rota (2.3) ve erişim (S1) için düğümler ve kenarlar: (yerleşimler, yollar)."""
    yerler = [_yerlesim(r) for r in conn.execute("SELECT id, ad, ilce, tur, hastane, nufus FROM yerlesimler")]
    kenarlar = [dict(r) for r in conn.execute("SELECT id, baslangic, bitis, uzunluk_km, durum FROM yollar")]
    return yerler, kenarlar
