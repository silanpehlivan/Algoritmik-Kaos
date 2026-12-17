"""Aynı anda gelen isteklerde veritabanı bağlantısının doğru davrandığını sınar.

Eskiden tek bir sqlite3 bağlantısı tüm thread'ler arasında paylaşılıyordu; yoğun
istekte rastgele 500 ve var olan kayıt için yanlış 404 dönüyordu.
"""
import random
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import main
from app.seed import aktar, veri_klasoru


@pytest.fixture(scope="module")
def yol_idleri():
    aktar(main.conn, veri_klasoru())
    return [r["id"] for r in main.conn.execute("SELECT id FROM yollar").fetchall()]


def test_her_thread_kendi_baglantisini_kullanir():
    # Bağlantı nesneleri listede tutulur: thread bitince silinen bir nesnenin id'si
    # sonraki thread'in yeni nesnesine verilebilir (Python 3.10'da oluyor), bu da testi yanıltır.
    baglantilar = []
    kilit = threading.Lock()

    def al():
        with kilit:
            baglantilar.append(main.conn._baglanti())

    threadler = [threading.Thread(target=al) for _ in range(4)]
    for t in threadler:
        t.start()
    for t in threadler:
        t.join()
    assert len({id(b) for b in baglantilar}) == 4


def test_ayni_anda_okuma_dogru_sonuc_verir(yol_idleri):
    """32 thread aynı sorguyu farklı id'lerle çalıştırır; her biri kendi satırını almalı."""

    def oku(_):
        hatalar = 0
        for _ in range(200):
            yol_id = random.choice(yol_idleri)
            satir = main.conn.execute("SELECT * FROM yollar WHERE id = ?", (yol_id,)).fetchone()
            if satir is None or satir["id"] != yol_id:
                hatalar += 1
        return hatalar

    with ThreadPoolExecutor(32) as ex:
        assert sum(ex.map(oku, range(32))) == 0


def test_ayni_anda_yazma_gecmisi_kaybetmez(yol_idleri):
    """Paralel durum değişiklikleri: her güncelleme geçmişe tam bir kez yazılmalı."""
    once = main.conn.execute("SELECT COUNT(*) FROM yol_durum_gecmisi").fetchone()[0]

    def yaz(i):
        yol_id = yol_idleri[i % len(yol_idleri)]
        with main.conn:
            main.conn.execute("UPDATE yollar SET durum = 'riskli' WHERE id = ?", (yol_id,))
            main.conn.execute(
                "INSERT INTO yol_durum_gecmisi (yol_id, degistiren, zaman, eski_durum, yeni_durum, gerekce)"
                " VALUES (?, 'test', '2026-12-17T00:00:00+00:00', 'acik', 'riskli', 'eşzamanlılık')",
                (yol_id,),
            )

    with ThreadPoolExecutor(16) as ex:
        list(ex.map(yaz, range(200)))
    sonra = main.conn.execute("SELECT COUNT(*) FROM yol_durum_gecmisi").fetchone()[0]
    assert sonra - once == 200
