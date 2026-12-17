"""İster 2.3 ve 2.5: rota birim testleri ve ornek_testler.json'daki 2 rota sorgusu."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect
from app.rota import ULASILAMAZ, ULASILDI, BilinmeyenArac, en_yakin_hastane, rota
from app.seed import aktar, veri_klasoru

ROTA_ORNEKLERI = [t for t in json.loads((Path(__file__).resolve().parent.parent / "data" / "ornek_testler.json")
                                        .read_text(encoding="utf-8")) if "arac" in t]


@pytest.fixture
def db(tmp_path):
    conn = connect(tmp_path / "rota.db")
    aktar(conn, veri_klasoru())  # yollar.json'daki ilk durumlar (S1 kapatmalarından önce)
    yield conn
    conn.close()


@pytest.fixture
def istemci(db, monkeypatch):
    monkeypatch.setattr(main, "conn", db)
    return TestClient(main.app)


# ---- Küçük elle kurulmuş harita: veritabanı ve hava yok ----
#
#   H1 (hastane) --Y1 10km-- K --Y2 4km-- A --Y3 4km-- H2 (hastane)
#
YERLESIMLER = [
    {"id": "K", "hastane": 0},
    {"id": "A", "hastane": 0},
    {"id": "H1", "hastane": 1},
    {"id": "H2", "hastane": 1},
]
YOLLAR = [
    {"id": "Y1", "baslangic": "H1", "bitis": "K", "uzunluk_km": 10},
    {"id": "Y2", "baslangic": "K", "bitis": "A", "uzunluk_km": 4},
    {"id": "Y3", "baslangic": "A", "bitis": "H2", "uzunluk_km": 4},
]


def bul(durumlar, arac="standart", kaynak="K"):
    return en_yakin_hastane(YERLESIMLER, YOLLAR, durumlar, kaynak, arac)


def test_en_ucuz_hastane_secilir():
    r = bul({"Y1": "acik", "Y2": "acik", "Y3": "acik"})
    assert (r["sonuc"], r["hedef"], r["maliyet"], r["yollar"]) == (ULASILDI, "H2", 8, ["Y2", "Y3"])


def test_riskli_yol_carpani_rotayi_degistirir():
    # 4x4 riskli yolları kullanır ama ×1,5: K→H2 = 4×1,5 + 4×1,5 = 12 > K→H1 = 10.
    r = bul({"Y1": "acik", "Y2": "riskli", "Y3": "riskli"}, arac="4x4")
    assert (r["hedef"], r["maliyet"], r["yollar"]) == ("H1", 10, ["Y1"])
    # Tek riskli yol: 4×1,5 + 4 = 10, H1 ile eşit; eşitlikte id sırası (H1 < H2) bozulmaz.
    r = bul({"Y1": "acik", "Y2": "riskli", "Y3": "acik"}, arac="4x4")
    assert (r["hedef"], r["maliyet"]) == ("H1", 10)


def test_standart_arac_riskli_yolu_kullanmaz_4x4_kullanir():
    durumlar = {"Y1": "kapali", "Y2": "riskli", "Y3": "acik"}
    assert bul(durumlar, arac="standart")["sonuc"] == ULASILAMAZ
    r = bul(durumlar, arac="4x4")
    assert (r["sonuc"], r["hedef"], r["maliyet"], r["yollar"]) == (ULASILDI, "H2", 10, ["Y2", "Y3"])


def test_kapali_yol_hicbir_araca_acik_degil():
    durumlar = {"Y1": "kapali", "Y2": "kapali", "Y3": "acik"}
    for arac in ("standart", "4x4"):
        r = bul(durumlar, arac=arac)
        assert (r["sonuc"], r["hedef"], r["maliyet"], r["yollar"]) == (ULASILAMAZ, None, None, [])


def test_adimlar_yon_ve_maliyetle_doner():
    r = bul({"Y1": "kapali", "Y2": "riskli", "Y3": "acik"}, arac="4x4")
    assert [(a["nereden"], a["nereye"], a["maliyet"]) for a in r["adimlar"]] == [("K", "A", 6.0), ("A", "H2", 4)]


def test_hastanedeki_yerlesimin_maliyeti_sifir():
    r = bul({"Y1": "kapali", "Y2": "kapali", "Y3": "kapali"}, kaynak="H1")
    assert (r["sonuc"], r["hedef"], r["maliyet"], r["yollar"]) == (ULASILDI, "H1", 0, [])


def test_gecersiz_arac_hata_verir():
    with pytest.raises(BilinmeyenArac):
        bul({"Y1": "acik", "Y2": "acik", "Y3": "acik"}, arac="kamyon")


# ---- ornek_testler.json: 2 rota sorgusu ----

def test_ornek_dosyasinda_2_rota_var():
    assert len(ROTA_ORNEKLERI) == 2


def _kaynak(ornek):
    return ornek["sorgu"].split()[0]  # "K06 en yakın hastane" -> "K06"


@pytest.mark.parametrize("ornek", ROTA_ORNEKLERI, ids=lambda t: f"{_kaynak(t)}-{t['arac']}@{t['saat']}")
def test_ornek_rota_fonksiyon(db, ornek):
    r = rota(db, _kaynak(ornek), ornek["arac"], ornek["saat"])
    assert (r["hedef"], r["maliyet"], r["yollar"]) == (
        ornek["beklenen_hedef"], ornek["beklenen_maliyet"], ornek["beklenen_yollar"])


@pytest.mark.parametrize("ornek", ROTA_ORNEKLERI, ids=lambda t: f"{_kaynak(t)}-{t['arac']}@{t['saat']}")
def test_ornek_rota_api(istemci, ornek):
    r = istemci.get("/api/rota", params={"kaynak": _kaynak(ornek), "arac": ornek["arac"], "saat": ornek["saat"]})
    assert r.status_code == 200
    j = r.json()
    assert (j["sonuc"], j["hedef"], j["maliyet"], j["yollar"]) == (
        ULASILDI, ornek["beklenen_hedef"], ornek["beklenen_maliyet"], ornek["beklenen_yollar"])


# ---- API hata kodları ----

def test_rota_ulasilamaz_200_doner(istemci):
    # 03:00'te fırtına: K04'ün tüm yolları (Y10, Y11) kapalı.
    r = istemci.get("/api/rota", params={"kaynak": "K04", "arac": "4x4", "saat": "03"})
    assert r.status_code == 200 and r.json()["sonuc"] == ULASILAMAZ and r.json()["yollar"] == []


def test_rota_olmayan_yerlesim_404(istemci):
    r = istemci.get("/api/rota", params={"kaynak": "YOK", "saat": "07"})
    assert r.status_code == 404 and "hata" in r.json()


@pytest.mark.parametrize("params", [
    {"kaynak": "K06", "saat": "25"},
    {"kaynak": "K06", "saat": "07:30"},
    {"kaynak": "K06", "saat": "07", "arac": "kamyon"},
    {"kaynak": "K06"},
])
def test_rota_gecersiz_istek_400(istemci, params):
    r = istemci.get("/api/rota", params=params)
    assert r.status_code == 400 and "hata" in r.json()
