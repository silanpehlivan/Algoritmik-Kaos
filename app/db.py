"""SQLite bağlantısı ve şema (İster 1.1)."""
import os
import sqlite3
import threading
from pathlib import Path

DB_PATH = Path(os.environ.get("KK_DB", Path(__file__).resolve().parent.parent / "kis_kalkani.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS yerlesimler (
    id        TEXT PRIMARY KEY,
    ad        TEXT NOT NULL,
    ilce      TEXT NOT NULL,
    tur       TEXT NOT NULL CHECK (tur IN ('merkez', 'koy')),
    rakim_m   INTEGER NOT NULL,
    lat       REAL NOT NULL,
    lon       REAL NOT NULL,
    hastane   INTEGER NOT NULL DEFAULT 0,   -- merkezler için 1
    nufus     INTEGER                       -- köyler için dolu
);

CREATE TABLE IF NOT EXISTS yollar (
    id                 TEXT PRIMARY KEY,
    baslangic          TEXT NOT NULL REFERENCES yerlesimler(id),
    bitis              TEXT NOT NULL REFERENCES yerlesimler(id),
    uzunluk_km         REAL NOT NULL,
    tip                TEXT NOT NULL CHECK (tip IN ('asfalt', 'stabilize', 'toprak')),
    en_yuksek_rakim_m  INTEGER NOT NULL,
    hava_bolgesi       TEXT NOT NULL,
    durum              TEXT NOT NULL CHECK (durum IN ('acik', 'riskli', 'kapali'))
);

-- İster 1.5: her durum değişikliği buraya yazılır
CREATE TABLE IF NOT EXISTS yol_durum_gecmisi (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    yol_id      TEXT NOT NULL REFERENCES yollar(id),
    degistiren  TEXT NOT NULL,
    zaman       TEXT NOT NULL,              -- ISO 8601, UTC
    eski_durum  TEXT NOT NULL,
    yeni_durum  TEXT NOT NULL,
    gerekce     TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_yollar_baslangic ON yollar(baslangic);
CREATE INDEX IF NOT EXISTS ix_yollar_bitis ON yollar(bitis);
CREATE INDEX IF NOT EXISTS ix_gecmis_yol ON yol_durum_gecmisi(yol_id);
"""


def _yeni_baglanti(path: Path | str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=10)  # kilitliyse 10 sn bekle, hemen hata verme
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite'ta FK denetimi varsayılan olarak kapalıdır
    conn.execute("PRAGMA journal_mode = WAL")  # okuyanlar yazanı, yazan okuyanları bekletmez
    return conn


class IpligeOzelBaglanti:
    """Her iş parçacığına (thread) kendi SQLite bağlantısını veren ince sarmalayıcı.

    FastAPI `def` uç noktalarını bir thread havuzunda aynı anda çalıştırır. Tek bir
    sqlite3 bağlantısı thread'ler arasında paylaşılınca hazırlanmış sorgular birbirini
    ezer: yoğun istekte rastgele 500 (IndexError, TypeError) ve var olan kayıt için
    yanlış 404 döner. Burada her thread ilk kullanımda kendi bağlantısını açar ve
    sonra hep onu kullanır. Dışarıdan bakınca normal bir bağlantı gibi davranır:
    conn.execute(...), conn.commit(), `with conn:` aynen çalışır.
    """

    def __init__(self, path: Path | str | None = None):
        self.path = path or DB_PATH
        self._yerel = threading.local()

    def _baglanti(self) -> sqlite3.Connection:
        conn = getattr(self._yerel, "conn", None)
        if conn is None:
            conn = self._yerel.conn = _yeni_baglanti(self.path)
        return conn

    def __getattr__(self, ad):
        return getattr(self._baglanti(), ad)

    def __enter__(self):
        return self._baglanti().__enter__()

    def __exit__(self, *hata):
        return self._baglanti().__exit__(*hata)


def connect(path: Path | str | None = None) -> IpligeOzelBaglanti:
    """Thread başına ayrı bağlantı açan, thread'ler arasında paylaşılabilir bağlantı."""
    return IpligeOzelBaglanti(path)


def init_schema(conn: sqlite3.Connection | IpligeOzelBaglanti) -> None:
    conn.executescript(SCHEMA)
    conn.commit()
