"""SQLite bağlantısı ve şema (İster 1.1)."""
import os
import sqlite3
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


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()
