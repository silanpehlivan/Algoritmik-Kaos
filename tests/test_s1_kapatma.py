"""S1 (Fırtına uyarısı): kapatma listesinin aktarılması ve hastaneye ulaşımı kalmayan köyler."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect
from app.erisim import hastaneye_ulasamayan_koyler, rapor
from app.kapatma import VARSAYILAN_DOSYA, BilinmeyenYol, kapatmalari_uygula
from app.seed import aktar, veri_klasoru

LISTE = json.loads(Path(VARSAYILAN_DOSYA).read_text(encoding="utf-8"))
BEKLENEN_KOYLER = ["K03", "K04", "K05", "K08"]


@pytest.fixture
def db(tmp_path):
    conn = connect(tmp_path / "s1.db")
    aktar(conn, veri_klasoru())
    yield conn
    conn.close()


@pytest.fixture
def istemci(db, monkeypatch):
    monkeypatch.setattr(main, "conn", db)
    return TestClient(main.app)


def gecmis(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM yol_durum_gecmisi ORDER BY id")]


def test_liste_dosyasi_yedi_yol_iceriyor():
    assert LISTE["kapatilan_yollar"] == ["Y08", "Y11", "Y14", "Y19", "Y20", "Y22", "Y27"]


def test_kapatma_yollari_kapatir_ve_gecmise_yazar(db):
    sonuc = kapatmalari_uygula(db, LISTE["kapatilan_yollar"], LISTE["kaynak"])
    assert sonuc == {"kapatilan": LISTE["kapatilan_yollar"], "zaten_kapali": []}
    durumlar = dict(db.execute("SELECT id, durum FROM yollar").fetchall())
    assert all(durumlar[i] == "kapali" for i in LISTE["kapatilan_yollar"])
    kayitlar = gecmis(db)
    assert [k["yol_id"] for k in kayitlar] == LISTE["kapatilan_yollar"]
    assert {k["degistiren"] for k in kayitlar} == {"AKOM"}
    assert {k["gerekce"] for k in kayitlar} == {LISTE["kaynak"]}
    assert {k["yeni_durum"] for k in kayitlar} == {"kapali"}
    assert next(k for k in kayitlar if k["yol_id"] == "Y27")["eski_durum"] == "riskli"


def test_ikinci_aktarma_gecmisi_cogaltmaz(db):
    kapatmalari_uygula(db, LISTE["kapatilan_yollar"], LISTE["kaynak"])
    ikinci = kapatmalari_uygula(db, LISTE["kapatilan_yollar"], LISTE["kaynak"])
    assert ikinci == {"kapatilan": [], "zaten_kapali": LISTE["kapatilan_yollar"]}
    assert len(gecmis(db)) == 7


def test_bilinmeyen_yol_hicbir_seyi_degistirmez(db):
    once = db.execute("SELECT id, durum FROM yollar ORDER BY id").fetchall()
    with pytest.raises(BilinmeyenYol):
        kapatmalari_uygula(db, ["Y08", "Y99"], "deneme")
    assert db.execute("SELECT id, durum FROM yollar ORDER BY id").fetchall() == once
    assert gecmis(db) == []


def test_kapatmadan_once_tum_koyler_hastaneye_ulasir(db):
    assert rapor(db) == {"koyler": [], "koy_sayisi": 0, "toplam_nufus": 0}


def test_kapatmadan_sonra_ulasamayan_koyler_ve_nufus(db):
    kapatmalari_uygula(db, LISTE["kapatilan_yollar"], LISTE["kaynak"])
    r = rapor(db)
    assert [k["id"] for k in r["koyler"]] == BEKLENEN_KOYLER
    assert r["koy_sayisi"] == 4
    assert r["toplam_nufus"] == 915


def test_riskli_yol_gecilir_kapali_yol_gecilmez():
    yerlesimler = [
        {"id": "H", "tur": "merkez", "hastane": 1, "nufus": None},
        {"id": "A", "tur": "koy", "hastane": 0, "nufus": 10},
        {"id": "B", "tur": "koy", "hastane": 0, "nufus": 20},
        {"id": "C", "tur": "koy", "hastane": 0, "nufus": 30},
    ]
    yollar = [
        {"baslangic": "H", "bitis": "A", "durum": "riskli"},
        {"baslangic": "A", "bitis": "B", "durum": "acik"},
        {"baslangic": "B", "bitis": "C", "durum": "kapali"},
    ]
    assert [k["id"] for k in hastaneye_ulasamayan_koyler(yerlesimler, yollar)] == ["C"]


def test_api_kapatma_ve_rapor(istemci):
    r = istemci.post("/api/kapatmalar", json=LISTE)  # dosya olduğu gibi gönderilebilir
    assert r.status_code == 200
    govde = r.json()
    assert govde["kapatilan"] == LISTE["kapatilan_yollar"]
    assert govde["rapor"]["toplam_nufus"] == 915
    r = istemci.get("/api/analiz/hastaneye-ulasamayan-koyler")
    assert r.status_code == 200
    assert [k["id"] for k in r.json()["koyler"]] == BEKLENEN_KOYLER
    assert r.json()["toplam_nufus"] == 915
    assert istemci.get("/api/yollar/Y27").json()["durum"] == "kapali"
    assert istemci.get("/api/yollar/Y27/gecmis").json()[-1]["degistiren"] == "AKOM"


def test_api_bilinmeyen_yol_400(istemci):
    r = istemci.post("/api/kapatmalar", json={"kaynak": "deneme", "kapatilan_yollar": ["Y99"]})
    assert r.status_code == 400
    assert "Y99" in r.json()["hata"]
    r = istemci.post("/api/kapatmalar", json={"kaynak": "deneme", "kapatilan_yollar": []})
    assert r.status_code == 400
