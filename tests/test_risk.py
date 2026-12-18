"""İster 2.2 ve 2.5: risk motoru birim testleri ve ornek_testler.json'daki 5 yol sonucu."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect
from app.hava import hava
from app.risk import (
    buzlanma_puani, kar_puani, rakim_puani, risk_skoru, ruzgar_puani,
    skordan_durum, son_durum, yol_durumlari, yol_riski,
)
from app.seed import aktar, veri_klasoru

ORNEKLER = [t for t in json.loads((Path(__file__).resolve().parent.parent / "data" / "ornek_testler.json")
                                  .read_text(encoding="utf-8")) if "yol" in t]


@pytest.fixture
def db(tmp_path):
    conn = connect(tmp_path / "risk.db")
    aktar(conn, veri_klasoru())  # yollar.json'daki ilk durumlar (S1 kapatmalarından önce)
    yield conn
    conn.close()


@pytest.fixture
def istemci(db, monkeypatch):
    monkeypatch.setattr(main, "conn", db)
    return TestClient(main.app)


def yol(db, yol_id):
    return dict(db.execute("SELECT * FROM yollar WHERE id = ?", (yol_id,)).fetchone())


# ---- ornek_testler.json: 5 yol sonucu ----

def test_ornek_dosyasinda_5_yol_var():
    assert [t["yol"] for t in ORNEKLER] == ["Y01", "Y09", "Y14", "Y26", "Y29"]


@pytest.fixture
def modul2_kurallari(monkeypatch):
    """Organizatörün Modül 2 örnekleri Valilik kararından (S4) önceki kurallarla hesaplanmıştır."""
    monkeypatch.setenv("VALILIK_KURALLARI", "0")


@pytest.mark.parametrize("ornek", ORNEKLER, ids=lambda t: f"{t['yol']}@{t['saat']}")
@pytest.mark.usefixtures("modul2_kurallari")
def test_ornek_yol_sonucu_fonksiyon(db, ornek):
    r = yol_riski(yol(db, ornek["yol"]), int(ornek["saat"][:2]))
    assert (r["skor"], r["durum"]) == (ornek["beklenen_skor"], ornek["beklenen_durum"])


@pytest.mark.parametrize("ornek", ORNEKLER, ids=lambda t: f"{t['yol']}@{t['saat']}")
@pytest.mark.usefixtures("modul2_kurallari")
def test_ornek_yol_sonucu_api(istemci, ornek):
    r = istemci.get(f"/api/risk/{ornek['yol']}", params={"saat": ornek["saat"]})
    assert r.status_code == 200
    assert (r.json()["skor"], r.json()["durum"]) == (ornek["beklenen_skor"], ornek["beklenen_durum"])
    tum = {x["id"]: x for x in istemci.get("/api/risk", params={"saat": ornek["saat"]}).json()}
    assert (tum[ornek["yol"]]["skor"], tum[ornek["yol"]]["durum"]) == (ornek["beklenen_skor"], ornek["beklenen_durum"])


# ---- risk fonksiyonu birim testleri ----

@pytest.mark.parametrize("kar, puan", [(0, 0), (9, 0), (10, 1), (29, 1), (30, 2), (49, 2), (50, 3), (120, 3)])
def test_kar_esikleri(kar, puan):
    assert kar_puani(kar) == puan


@pytest.mark.parametrize("ruzgar, puan", [(0, 0), (39, 0), (40, 1), (59, 1), (60, 2), (95, 2)])
def test_ruzgar_esikleri(ruzgar, puan):
    assert ruzgar_puani(ruzgar) == puan


def test_rakim_ve_buzlanma_esikleri():
    assert (rakim_puani(1799), rakim_puani(1800), rakim_puani(2400)) == (0, 1, 1)
    assert (buzlanma_puani(-9), buzlanma_puani(-10), buzlanma_puani(-25)) == (0, 1, 1)


@pytest.mark.parametrize("skor, durum", [(0, "acik"), (2, "acik"), (3, "riskli"), (4, "riskli"), (5, "kapali"), (9, "kapali")])
def test_skordan_durum(skor, durum):
    assert skordan_durum(skor) == durum


@pytest.mark.usefixtures("modul2_kurallari")
def test_puanlar_toplanir():
    sakin = {"kar_cm": 0, "ruzgar_kmh": 0, "sicaklik_c": 5}
    firtina = {"kar_cm": 55, "ruzgar_kmh": 70, "sicaklik_c": -12}
    assert risk_skoru({"tip": "asfalt", "en_yuksek_rakim_m": 1500}, sakin) == 0
    assert risk_skoru({"tip": "toprak", "en_yuksek_rakim_m": 1500}, sakin) == 2
    assert risk_skoru({"tip": "toprak", "en_yuksek_rakim_m": 1900}, firtina) == 2 + 3 + 2 + 1 + 1


@pytest.mark.parametrize("hesaplanan, manuel, beklenen", [
    ("acik", "kapali", "kapali"), ("riskli", "kapali", "kapali"),
    ("acik", "riskli", "riskli"), ("riskli", "riskli", "riskli"), ("kapali", "riskli", "kapali"),
    ("acik", "acik", "acik"), ("kapali", "acik", "kapali"),
])
def test_manuel_durum_kurallari(hesaplanan, manuel, beklenen):
    assert son_durum(hesaplanan, manuel) == beklenen


def test_yol_kendi_hava_bolgesinin_saatini_kullanir(db):
    y = yol(db, "Y29")
    r = yol_riski(y, 3)
    assert r["hava_bolgesi"] == "Güroymak"
    assert r["hava"] == {k: hava("Güroymak", 3)[k] for k in ("kar_cm", "ruzgar_kmh", "sicaklik_c")}
    assert sum(r["etkenler"].values()) == r["skor"]


# ---- manuel durum veritabanından gelir ----

def test_elle_kapatilan_yol_hava_ne_olursa_kapali(istemci):
    istemci.patch("/api/yollar/Y01/durum", json={"yeni_durum": "kapali", "degistiren": "test", "gerekce": "deneme"})
    r = istemci.get("/api/risk/Y01?saat=07").json()
    assert (r["skor"], r["hesaplanan_durum"], r["manuel_durum"], r["durum"]) == (2, "acik", "kapali", "kapali")


def test_elle_riskli_yol_en_az_riskli(istemci):
    istemci.patch("/api/yollar/Y01/durum", json={"yeni_durum": "riskli", "degistiren": "test", "gerekce": "deneme"})
    assert istemci.get("/api/risk/Y01?saat=07").json()["durum"] == "riskli"
    istemci.patch("/api/yollar/Y29/durum", json={"yeni_durum": "riskli", "degistiren": "test", "gerekce": "deneme"})
    assert istemci.get("/api/risk/Y29?saat=03").json()["durum"] == "kapali"  # skor 6, riskliden kötü


# ---- API ----

def test_tum_yollar_ve_durum_suzgeci(istemci, db):
    tum = istemci.get("/api/risk?saat=07").json()
    assert len(tum) == 30 and all(r["saat"] == "07:00" for r in tum)
    riskliler = istemci.get("/api/risk?saat=07&durum=riskli").json()
    assert riskliler == [r for r in tum if r["durum"] == "riskli"]
    assert yol_durumlari(db, "07") == {r["id"]: r["durum"] for r in tum}


@pytest.mark.parametrize("adres, kod", [
    ("/api/risk", 400), ("/api/risk?saat=24", 400), ("/api/risk?saat=7:30", 400),
    ("/api/risk?saat=07&durum=acikk", 400), ("/api/risk/YOK?saat=07", 404), ("/api/risk/Y01?saat=99", 400),
])
def test_hatali_istekler(istemci, adres, kod):
    assert istemci.get(adres).status_code == kod


def test_swagger_risk_kodlari(istemci):
    yollar = istemci.get("/openapi.json").json()["paths"]
    assert set(yollar["/api/risk"]["get"]["responses"]) == {"200", "400"}
    assert set(yollar["/api/risk/{yol_id}"]["get"]["responses"]) == {"200", "400", "404"}
