"""Canlı demo (Render): ayrı veritabanı, her açılışta baştan kurulum, salt okunur API.

Demo modu KK_DEMO=1 ile açılır. Render her serviste RENDER=true verir; orada KK_DEMO verilmese de
demo modu açıktır, yazılabilir bir sunucu için KK_DEMO=0 gerekir. Yerelde KK_DEMO yoksa hiçbir şey
değişmez.

Demo modunda:
  - KK_DB'deki demo veritabanı her açılışta silinir ve yarışma verisiyle S1 kapatma listesinden
    yeniden kurulur. Sonuç `python -m app.seed` ve ardından `python -m app.kapatma` ile aynıdır.
    Gerçek veritabanı yanlışlıkla silinmesin diye dosya adında "demo" geçmelidir.
  - API salt okunurdur: veriyi değiştiren her istek 403 döner (app/main.py).
"""
import json
import os
from pathlib import Path

from app import db
from app.erisim import rapor
from app.kapatma import VARSAYILAN_DOSYA, kapatmalari_uygula
from app.seed import aktar, veri_klasoru

SALT_OKUNUR = "Canlı demo salt okunur: yol durumu değiştirilemez. Manuel düzenleme yerel kurulumda çalışır."


class DemoAyarHatasi(RuntimeError):
    """Demo modu yanlış ayarlandı. Uygulama açılmaz, nedeni günlüğe yazılır."""


def demo_modu() -> bool:
    deger = os.environ.get("KK_DEMO", "1" if os.environ.get("RENDER") else "0").strip()
    if deger not in ("0", "1"):
        raise DemoAyarHatasi(f"KK_DEMO 1 ya da 0 olmalı, verilen: {deger!r}")
    return deger == "1"


def veritabanini_hazirla(dosya: Path | str) -> dict:
    """Demo veritabanını siler, yarışma verisi ve S1 kapatma listesiyle yeniden kurar.

    Döner: yerleşim ve yol sayısı, kapatılan yollar ve S1 raporu (hastaneye ulaşamayan köyler).
    """
    dosya = Path(dosya)
    if "demo" not in dosya.name.lower():
        raise DemoAyarHatasi(
            f"Demo veritabanının adında 'demo' geçmeli (ör. KK_DB=/tmp/kis_kalkani_demo.db), verilen: {dosya}. "
            "Bu dosya her açılışta silinir; gerçek veritabanına dokunulmaz.")
    dosya.parent.mkdir(parents=True, exist_ok=True)
    for ek in ("", "-wal", "-shm", "-journal"):  # önceki çalıştırmadan kalan her şey
        Path(f"{dosya}{ek}").unlink(missing_ok=True)
    conn = db.connect(dosya)
    try:
        yerlesim_sayisi, yol_sayisi = aktar(conn, veri_klasoru())
        liste = json.loads(VARSAYILAN_DOSYA.read_text(encoding="utf-8"))
        kapatma = kapatmalari_uygula(conn, liste["kapatilan_yollar"], liste.get("kaynak") or VARSAYILAN_DOSYA.name)
        return {"yerlesim": yerlesim_sayisi, "yol": yol_sayisi, "kapatilan": kapatma["kapatilan"], **rapor(conn)}
    finally:
        conn.close()


def acilista_kur() -> None:
    """app/main.py, demo modunda sunucu istek almadan önce çağırır."""
    # Her süreç açılışta veritabanını silip kurar; ikinci bir süreç ilkinin kullandığı dosyayı silerdi.
    if os.environ.get("WEB_CONCURRENCY", "1").strip() != "1":
        raise DemoAyarHatasi("Demo modu tek süreçle çalışır: WEB_CONCURRENCY=1 olmalı.")
    s = veritabanini_hazirla(db.DB_PATH)
    print(f"Canlı demo: {db.DB_PATH} baştan kuruldu ({s['yerlesim']} yerleşim, {s['yol']} yol; "
          f"S1: {len(s['kapatilan'])} yol kapalı, {s['koy_sayisi']} köy, {s['toplam_nufus']} kişi). "
          "API salt okunur.", flush=True)
