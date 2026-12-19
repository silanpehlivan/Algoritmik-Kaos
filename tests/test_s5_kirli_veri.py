"""S5: kirli veri. İçe aktarma bozuk kayıtta çökmemeli, sorunları raporlamalı.

tests/veri/s5/: organizatörün S5_yerlesimler_v2.json ve S5_yollar_v2.json dosyaları.
"""
from pathlib import Path

import pytest

from app.db import connect
from app.dogrulama import dogrula
from app.seed import aktar, veri_klasoru

S5 = Path(__file__).parent / "veri" / "s5"

BEKLENEN_SORUNLU = {"K06", "K07", "K09", "K12", "K14",
                    "Y03", "Y05", "Y10", "Y11", "Y14", "Y18", "Y21", "Y24", "Y29"}


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "s5.db")
    yield c
    c.close()


def test_s5_cokmez_ve_13_sorunu_raporlar(conn):
    rapor = []
    n_y, n_r = aktar(conn, S5, rapor)  # hata fırlatmamalı
    sorunlu = {r["id"] for r in rapor if r["seviye"] in ("hata", "uyari")}
    assert sorunlu == BEKLENEN_SORUNLU
    assert (n_y, n_r) == (19, 20)
    # Reddedilen kayıtlar veritabanına girmedi, tekrarların ilki girdi.
    idler = {r["id"] for r in conn.execute("SELECT id FROM yerlesimler")}
    assert {"K06", "K09", "K12", "K14"}.isdisjoint(idler) and "K07" in idler
    assert conn.execute("SELECT ad FROM yerlesimler WHERE id = 'K07'").fetchone()["ad"] == "Kayalıdere"
    yollar = {r["id"] for r in conn.execute("SELECT id FROM yollar")}
    assert {"Y10", "Y18", "Y21", "Y24", "Y29"}.isdisjoint(yollar) and {"Y03", "Y05", "Y11"} <= yollar


@pytest.mark.parametrize("kayit,parca", [
    ("K06", "Eksik alan: ilce"),
    ("K07", "Tekrar eden kayıt"),
    ("K09", "rakim_m sayı değil"),
    ("K12", "Eksik alan: nufus"),
    ("K14", "rakim_m negatif"),
    ("Y03", "Tekrar eden kayıt"),
    ("Y05", "en yüksek rakım 1350"),
    ("Y10", "başlangıç ve bitiş aynı"),
    ("Y11", "en yüksek rakım 1950"),
    ("Y14", "kuş uçuşu 17.2 km"),
    ("Y18", "Geçersiz tip: 'asflat'"),
    ("Y21", "uzunluk_km"),
    ("Y24", "K19 diye bir yerleşim yok"),
    ("Y29", "Geçersiz durum: 'acık'"),
])
def test_s5_sorun_aciklamalari(conn, kayit, parca):
    rapor = []
    aktar(conn, S5, rapor)
    assert any(r["id"] == kayit and parca in r["sorun"] for r in rapor), kayit


def test_gercek_veri_aynen_aktarilir(conn):
    """Temiz veride her kayıt aktarılır; uyarılar yalnızca PROJECT_GUIDE.md'deki "Veri notları"ndaki iki tutarsızlık:
    Y11 (en yüksek nokta Yaylakonak'tan alçak) ve Y14 (yol kuş uçuşundan kısa)."""
    rapor = []
    assert aktar(conn, veri_klasoru(), rapor) == (23, 30)
    assert [(r["id"], r["seviye"]) for r in rapor] == [("Y11", "uyari"), ("Y14", "uyari")]


def test_bozuk_yapida_da_cokmez():
    yerlesimler, yollar, rapor = dogrula({"koyler": [None, {"ad": "kimliksiz"}]}, [None, {"id": "Y99"}])
    assert yerlesimler == [] and yollar == []
    assert {r["id"] for r in rapor} == {"?", "Y99"}
