"""Canlı demo (Render, app/demo.py): ayrı demo veritabanı, her açılışta baştan kurulum, salt okunur API.

Son test, Render'ın başlatma komutunu (python -m uvicorn app.main:app ...) gerçek bir süreçte çalıştırır.
"""
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import demo, main
from app.db import connect
from app.seed import ROOT, aktar, veri_klasoru

S1 = json.loads((ROOT / "data" / "S1_kapatma_listesi.json").read_text(encoding="utf-8"))
YAZMA = {"yeni_durum": "kapali", "degistiren": "Jüri", "gerekce": "deneme"}
ACILIS_0700 = {"acik": 12, "riskli": 7, "kapali": 11}  # 07:00, S1 kapatmaları uygulanmış


def oku(dosya, sql):
    c = sqlite3.connect(dosya)
    try:
        return c.execute(sql).fetchall()
    finally:
        c.close()


def degistir(dosya):
    """Demo verisini başlangıçtan uzaklaştırır: Y01 kapanır, geçmiş silinir."""
    c = sqlite3.connect(dosya)
    c.execute("UPDATE yollar SET durum = 'kapali' WHERE id = 'Y01'")
    c.execute("DELETE FROM yol_durum_gecmisi")
    c.commit()
    c.close()


@pytest.fixture
def demo_db(tmp_path):
    dosya = tmp_path / "kis_kalkani_demo.db"
    demo.veritabanini_hazirla(dosya)
    return dosya


# ---------- demo veritabanı ----------

def test_yarisma_verisi_ve_s1_ile_kurulur(tmp_path):
    s = demo.veritabanini_hazirla(tmp_path / "kis_kalkani_demo.db")
    assert (s["yerlesim"], s["yol"], s["kapatilan"]) == (23, 30, S1["kapatilan_yollar"])
    assert ([k["id"] for k in s["koyler"]], s["toplam_nufus"]) == (["K03", "K04", "K05", "K08"], 915)
    gecmis = oku(tmp_path / "kis_kalkani_demo.db", "SELECT yol_id, degistiren, yeni_durum, gerekce FROM yol_durum_gecmisi ORDER BY id")
    assert gecmis == [(y, "AKOM", "kapali", S1["kaynak"]) for y in S1["kapatilan_yollar"]]


def test_elle_calistirilan_iki_komutla_ayni_sonuc(demo_db, tmp_path):
    elle = tmp_path / "elle.db"
    for modul in ("app.seed", "app.kapatma"):
        subprocess.run([sys.executable, "-m", modul, "--db", str(elle)], cwd=ROOT, check=True, capture_output=True)
    for sql in ("SELECT * FROM yerlesimler ORDER BY id", "SELECT * FROM yollar ORDER BY id",
                "SELECT yol_id, degistiren, eski_durum, yeni_durum, gerekce FROM yol_durum_gecmisi ORDER BY id"):
        assert oku(demo_db, sql) == oku(elle, sql)


def test_her_kurulumda_baslangic_durumuna_doner(demo_db):
    degistir(demo_db)
    demo.veritabanini_hazirla(demo_db)
    assert oku(demo_db, "SELECT durum FROM yollar WHERE id = 'Y01'") == [("acik",)]
    assert len(oku(demo_db, "SELECT id FROM yol_durum_gecmisi")) == len(S1["kapatilan_yollar"])


def test_bozuk_ya_da_yarim_kalan_dosya_yeniden_kurulur(tmp_path):
    dosya = tmp_path / "kis_kalkani_demo.db"
    dosya.write_bytes(b"bozuk dosya")
    Path(f"{dosya}-wal").write_bytes(b"eski kayit")
    demo.veritabanini_hazirla(dosya)
    assert oku(dosya, "SELECT COUNT(*) FROM yollar") == [(30,)]


@pytest.mark.parametrize("ad", ["kis_kalkani.db", "kis_kalkani_2026-12-18_S1_7-kayit.db"])
def test_gercek_veritabani_silinmez(tmp_path, ad):
    gercek = tmp_path / ad
    gercek.write_bytes(b"gercek kayitlar")
    with pytest.raises(demo.DemoAyarHatasi, match="demo"):
        demo.veritabanini_hazirla(gercek)
    assert gercek.read_bytes() == b"gercek kayitlar"


# ---------- demo modunun açılması ----------

@pytest.mark.parametrize("ortam, beklenen", [
    ({}, False),
    ({"KK_DEMO": "1"}, True),
    ({"KK_DEMO": "0"}, False),
    ({"RENDER": "true"}, True),  # Render'da KK_DEMO unutulsa da demo salt okunur açılır
    ({"RENDER": "true", "KK_DEMO": "0"}, False),
])
def test_demo_modu_ve_render_varsayilani(monkeypatch, ortam, beklenen):
    for ad in ("KK_DEMO", "RENDER"):
        monkeypatch.delenv(ad, raising=False)
    for ad, deger in ortam.items():
        monkeypatch.setenv(ad, deger)
    assert demo.demo_modu() is beklenen


def test_gecersiz_kk_demo_degeri_acilisi_durdurur(monkeypatch):
    monkeypatch.setenv("KK_DEMO", "evet")
    with pytest.raises(demo.DemoAyarHatasi):
        demo.demo_modu()


def test_birden_cok_surecle_demo_acilmaz(monkeypatch, tmp_path):
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    monkeypatch.setattr(demo.db, "DB_PATH", tmp_path / "kis_kalkani_demo.db")
    with pytest.raises(demo.DemoAyarHatasi, match="WEB_CONCURRENCY"):
        demo.acilista_kur()
    assert not (tmp_path / "kis_kalkani_demo.db").exists()


# ---------- salt okunur API ----------

@pytest.fixture
def demo_istemci(demo_db, monkeypatch):
    conn = connect(demo_db)
    monkeypatch.setattr(main, "conn", conn)
    monkeypatch.setattr(main, "DEMO", True)
    yield TestClient(main.app)
    conn.close()


@pytest.mark.parametrize("metot, adres, govde", [
    ("PATCH", "/api/yollar/Y01/durum", YAZMA),
    ("PATCH", "/api/yollar/Y08/durum", {**YAZMA, "yeni_durum": "acik"}),
    ("POST", "/api/kapatmalar", S1),
    ("PUT", "/api/yollar/Y01/durum", YAZMA),
    ("DELETE", "/api/yollar/Y01", None),
])
def test_canli_demoda_yazma_istegi_403_ve_veri_degismez(demo_istemci, demo_db, metot, adres, govde):
    once = oku(demo_db, "SELECT * FROM yollar"), oku(demo_db, "SELECT * FROM yol_durum_gecmisi")
    r = demo_istemci.request(metot, adres, json=govde)
    assert (r.status_code, r.json()) == (403, {"hata": demo.SALT_OKUNUR})
    assert (oku(demo_db, "SELECT * FROM yollar"), oku(demo_db, "SELECT * FROM yol_durum_gecmisi")) == once


@pytest.mark.parametrize("adres", [
    "/", "/docs", "/openapi.json", "/static/harita.js", "/api/yerlesimler?ilce=Hizan", "/api/yerlesimler/K06",
    "/api/yollar?durum=kapali", "/api/yollar/Y08/gecmis", "/hava?ilce=Hizan&saat=03", "/api/risk?saat=03",
    "/api/risk/Y29?saat=03", "/api/rota?kaynak=K15&arac=4x4&saat=07", "/api/analiz/hastaneye-ulasamayan-koyler",
])
def test_canli_demoda_okuma_istekleri_calisir(demo_istemci, adres):
    assert demo_istemci.get(adres).status_code == 200


def test_canli_demo_s1_uygulanmis_veriyle_hesaplar(demo_istemci):
    assert Counter(y["durum"] for y in demo_istemci.get("/api/risk?saat=07").json()) == ACILIS_0700
    r = demo_istemci.get("/api/rota", params={"kaynak": "K06", "arac": "4x4", "saat": "07"}).json()
    assert (r["hedef_ad"], r["maliyet"], r["yollar"]) == ("Mutki", 17, ["Y18", "Y17"])


def test_yerel_kurulumda_manuel_duzenleme_calisir(tmp_path, monkeypatch):
    conn = connect(tmp_path / "yerel.db")
    aktar(conn, veri_klasoru())
    monkeypatch.setattr(main, "conn", conn)
    assert main.DEMO is False
    r = TestClient(main.app).patch("/api/yollar/Y01/durum", json=YAZMA)
    assert r.status_code == 200 and r.json()["yol"]["durum"] == "kapali"
    conn.close()


# ---------- Render'ın başlatma komutu, gerçek süreçte ----------

class Sunucu:
    """Render'ın start command'ı; testte yalnızca bu bilgisayara açılır (--host 127.0.0.1)."""

    def __init__(self, ortam, gunluk):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.adres = f"http://127.0.0.1:{s.getsockname()[1]}"
        self.gunluk = gunluk
        self.surec = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", self.adres.rsplit(":", 1)[1]],
            cwd=ROOT, env=ortam, stdout=gunluk.open("w"), stderr=subprocess.STDOUT)
        for _ in range(150):
            try:
                self.iste("GET", "/api/yollar")
                return
            except urllib.error.URLError:
                if self.surec.poll() is not None:
                    break
                time.sleep(0.1)
        self.kapat()
        pytest.fail("Sunucu açılmadı:\n" + gunluk.read_text(encoding="utf-8"))

    def iste(self, metot, yol, govde=None):
        istek = urllib.request.Request(self.adres + yol, method=metot, headers={"Content-Type": "application/json"},
                                       data=None if govde is None else json.dumps(govde).encode())
        try:
            with urllib.request.urlopen(istek, timeout=10) as yanit:
                return yanit.status, json.load(yanit)
        except urllib.error.HTTPError as hata:
            return hata.code, json.load(hata)

    def al(self, yol):
        kod, govde = self.iste("GET", yol)
        assert kod == 200, (yol, kod, govde)
        return govde

    def kapat(self):
        self.surec.terminate()
        self.surec.wait(timeout=10)
        return self.gunluk.read_text(encoding="utf-8")


def test_render_baslatma_komutu_demoyu_kurar_her_acilista_sifirlar(tmp_path):
    dosya = tmp_path / "kis_kalkani_demo.db"
    ortam = {**os.environ, "RENDER": "true", "KK_DEMO": "1", "KK_DB": str(dosya), "WEB_CONCURRENCY": "1"}

    ilk = Sunucu(ortam, tmp_path / "ilk.log")
    try:
        assert Counter(y["durum"] for y in ilk.al("/api/risk?saat=07")) == ACILIS_0700
        assert ilk.al("/api/analiz/hastaneye-ulasamayan-koyler")["toplam_nufus"] == 915
        assert ilk.iste("PATCH", "/api/yollar/Y01/durum", YAZMA) == (403, {"hata": demo.SALT_OKUNUR})
        with urllib.request.urlopen(ilk.adres + "/", timeout=10) as sayfa:
            assert "Kış Kalkanı" in sayfa.read().decode("utf-8")
    finally:
        gunluk = ilk.kapat()
    assert "Canlı demo:" in gunluk and "915 kişi" in gunluk  # Render günlüğünde görünür

    # Kapalıyken dosya değişse de yeniden açılışta başlangıca döner. KK_DEMO bu kez verilmiyor:
    # Render'daki varsayılan da demo modudur.
    degistir(dosya)
    del ortam["KK_DEMO"]
    ikinci = Sunucu(ortam, tmp_path / "ikinci.log")
    try:
        assert ikinci.al("/api/yollar/Y01")["durum"] == "acik"
        assert [k["degistiren"] for k in ikinci.al("/api/yollar/Y08/gecmis")] == ["AKOM"]
        assert ikinci.iste("POST", "/api/kapatmalar", S1)[0] == 403
    finally:
        ikinci.kapat()
