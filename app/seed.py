"""JSON dosyalarını veritabanına aktarır (İster 1.1).

Kullanım:
    python -m app.seed                 # data/ varsa onu, yoksa data/ornek/ kullanır
    python -m app.seed --veri data/    # klasörü elle seç
    python -m app.seed --bos-ise       # veritabanı boşsa aktar, doluysa dokunma (docker açılışı)

Varsayılan davranış veritabanını JSON'dan baştan kurar: elle yapılan durum değişiklikleri ve
geçmiş silinir. Docker her açılışta `--bos-ise` ile çalıştırır; veritabanı kalıcı hacimde
durduğundan yeniden başlatmada operatörün değişiklikleri ve geçmiş korunur.
"""
import argparse
import json
import sqlite3
from pathlib import Path

from app.db import DB_PATH, IpligeOzelBaglanti, connect, init_schema
from app.dogrulama import dogrula, rapor_metni

ROOT = Path(__file__).resolve().parent.parent


def veri_klasoru() -> Path:
    gercek = ROOT / "data"
    if (gercek / "yerlesimler.json").exists() and (gercek / "yollar.json").exists():
        return gercek
    return ROOT / "data" / "ornek"


def _liste(obj, anahtar):
    """Dosya düz liste ya da {anahtar: [...]} biçiminde olabilir."""
    return obj[anahtar] if isinstance(obj, dict) else obj


def aktar(conn: "sqlite3.Connection | IpligeOzelBaglanti", klasor: Path,
          rapor: list[dict] | None = None) -> tuple[int, int]:
    """Kayıtlar önce doğrulanır (app/dogrulama.py, S5): bozuk kayıt atlanır ve `rapor`a yazılır,
    içe aktarma çökmez. Sağlam kayıtlar tek işlemde aktarılır."""
    yerlesim = json.loads((klasor / "yerlesimler.json").read_text(encoding="utf-8"))
    yollar = _liste(json.loads((klasor / "yollar.json").read_text(encoding="utf-8")), "yollar")
    yerlesimler, yollar, sorunlar = dogrula(yerlesim, yollar)
    if rapor is not None:
        rapor.extend(sorunlar)

    init_schema(conn)
    with conn:  # tek işlem: ya hepsi ya hiçbiri
        conn.execute("DELETE FROM yol_durum_gecmisi")
        conn.execute("DELETE FROM yollar")
        conn.execute("DELETE FROM yerlesimler")
        for tur, y in yerlesimler:
            conn.execute(
                "INSERT INTO yerlesimler (id, ad, ilce, tur, rakim_m, lat, lon, hastane, nufus)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (str(y["id"]), y["ad"], y["ilce"], tur, y["rakim_m"], y["lat"], y["lon"],
                 1 if y.get("hastane", tur == "merkez") else 0, y.get("nufus")),
            )
        for r in yollar:
            conn.execute(
                "INSERT INTO yollar (id, baslangic, bitis, uzunluk_km, tip, en_yuksek_rakim_m, hava_bolgesi, durum)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (str(r["id"]), str(r["baslangic"]), str(r["bitis"]), r["uzunluk_km"], r["tip"],
                 r["en_yuksek_rakim_m"], r["hava_bolgesi"], r["durum"]),
            )
    n_y = conn.execute("SELECT COUNT(*) FROM yerlesimler").fetchone()[0]
    n_r = conn.execute("SELECT COUNT(*) FROM yollar").fetchone()[0]
    return n_y, n_r


def bos_mu(conn: "sqlite3.Connection | IpligeOzelBaglanti") -> bool:
    """Veritabanında hiç yerleşim yoksa True (şema yoksa önce kurulur)."""
    init_schema(conn)
    return conn.execute("SELECT COUNT(*) FROM yerlesimler").fetchone()[0] == 0


def main() -> None:
    p = argparse.ArgumentParser(description="Kış Kalkanı veri içe aktarma")
    p.add_argument("--veri", type=Path, default=None, help="yerlesimler.json ve yollar.json klasörü")
    p.add_argument("--db", type=Path, default=DB_PATH)
    p.add_argument("--bos-ise", action="store_true",
                   help="yalnızca veritabanı boşsa aktar; doluysa durum değişikliklerine ve geçmişe dokunma")
    a = p.parse_args()
    klasor = a.veri or veri_klasoru()
    conn = connect(a.db)
    if a.bos_ise and not bos_mu(conn):
        n_y = conn.execute("SELECT COUNT(*) FROM yerlesimler").fetchone()[0]
        n_g = conn.execute("SELECT COUNT(*) FROM yol_durum_gecmisi").fetchone()[0]
        print(f"{a.db}: veritabanı dolu ({n_y} yerleşim, {n_g} geçmiş kaydı), içe aktarma atlandı.")
        return
    rapor: list[dict] = []
    n_y, n_r = aktar(conn, klasor, rapor)
    print(f"{klasor} -> {a.db}: {n_y} yerleşim, {n_r} yol aktarıldı.")
    hatali = sorted({r["id"] for r in rapor if r["seviye"] in ("hata", "uyari")})
    print(f"Doğrulama: {len(hatali)} kayıtta sorun" + (f" ({', '.join(hatali)})" if hatali else ""))
    print(rapor_metni(rapor))


if __name__ == "__main__":
    main()
