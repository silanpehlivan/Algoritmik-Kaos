"""S1: AKOM kapatma listesini sisteme aktarır.

Listedeki her yol 'kapali' yapılır ve yol_durum_gecmisi tablosuna kayıt düşülür
(degistiren = AKOM, gerekce = listenin kaynağı). Tek işlemde (BEGIN IMMEDIATE) yapılır:
listede bilinmeyen bir yol varsa hiçbir yol değişmez. Zaten kapalı yollar atlanır,
böylece komut iki kez çalışsa da geçmiş çoğalmaz.

Kullanım:  python -m app.kapatma [data/S1_kapatma_listesi.json]
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from app.db import DB_PATH, connect, init_schema
from app.erisim import rapor

VARSAYILAN_DOSYA = Path(__file__).resolve().parent.parent / "data" / "S1_kapatma_listesi.json"


class BilinmeyenYol(ValueError):
    pass


def kapatmalari_uygula(conn, yol_idleri: list[str], gerekce: str, degistiren: str = "AKOM") -> dict:
    kapatilan, zaten_kapali = [], []
    with conn:  # hata olursa rollback
        conn.execute("BEGIN IMMEDIATE")
        bilinmeyen = [i for i in yol_idleri
                      if conn.execute("SELECT 1 FROM yollar WHERE id = ?", (i,)).fetchone() is None]
        if bilinmeyen:
            raise BilinmeyenYol(f"Bilinmeyen yol: {', '.join(bilinmeyen)}")
        zaman = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for yol_id in yol_idleri:
            eski = conn.execute("SELECT durum FROM yollar WHERE id = ?", (yol_id,)).fetchone()["durum"]
            if eski == "kapali":
                zaten_kapali.append(yol_id)
                continue
            conn.execute("UPDATE yollar SET durum = 'kapali' WHERE id = ?", (yol_id,))
            conn.execute(
                "INSERT INTO yol_durum_gecmisi (yol_id, degistiren, zaman, eski_durum, yeni_durum, gerekce)"
                " VALUES (?, ?, ?, ?, 'kapali', ?)",
                (yol_id, degistiren, zaman, eski, gerekce),
            )
            kapatilan.append(yol_id)
    return {"kapatilan": kapatilan, "zaten_kapali": zaten_kapali}


def main() -> None:
    p = argparse.ArgumentParser(description="AKOM kapatma listesini içe aktarır")
    p.add_argument("dosya", nargs="?", type=Path, default=VARSAYILAN_DOSYA)
    p.add_argument("--db", type=Path, default=DB_PATH)
    a = p.parse_args()
    liste = json.loads(a.dosya.read_text(encoding="utf-8"))
    conn = connect(a.db)
    init_schema(conn)
    sonuc = kapatmalari_uygula(conn, liste["kapatilan_yollar"], liste.get("kaynak") or a.dosya.name)
    print(f"Kapatılan: {', '.join(sonuc['kapatilan']) or '-'} | Zaten kapalı: {', '.join(sonuc['zaten_kapali']) or '-'}")
    r = rapor(conn)
    koyler = ", ".join(f"{k['id']} {k['ad']} ({k['nufus']})" for k in r["koyler"]) or "-"
    print(f"Hastaneye ulaşımı kalmayan köyler: {koyler}")
    print(f"Toplam nüfus: {r['toplam_nufus']}")


if __name__ == "__main__":
    main()
