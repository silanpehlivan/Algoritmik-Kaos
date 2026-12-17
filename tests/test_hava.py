"""İster 2.1: hava.json uç noktası."""
import json

import pytest
from fastapi.testclient import TestClient

from app import main
from app.hava import HAVA_DOSYASI, GecersizSaat, hava, ilceler, saat_coz

HAM = json.loads(HAVA_DOSYASI.read_text(encoding="utf-8"))
istemci = TestClient(main.app)


def test_veri_7_ilce_24_saat():
    assert len(HAM) == 168
    assert ilceler() == ["Adilcevaz", "Ahlat", "Güroymak", "Hizan", "Merkez", "Mutki", "Tatvan"]
    for ilce in ilceler():
        assert [k["saat"] for k in istemci.get("/hava", params={"ilce": ilce}).json()] == [f"{s:02d}:00" for s in range(24)]


def test_her_yolun_hava_bolgesi_veride_var():
    yollar = json.loads((HAVA_DOSYASI.parent / "yollar.json").read_text(encoding="utf-8"))
    assert {y["hava_bolgesi"] for y in yollar} <= set(ilceler())


def test_ilce_ve_saat_ile_tek_kayit():
    r = istemci.get("/hava?ilce=Hizan&saat=05")
    assert r.status_code == 200
    ham = next(k for k in HAM if k["ilce"] == "Hizan" and k["zaman"] == "2027-01-15T05:00")
    assert r.json() == [{
        "ilce": "Hizan", "saat": "05:00", "zaman": "2027-01-15T05:00",
        "kar_cm": ham["kar_cm"], "ruzgar_kmh": ham["ruzgar_kmh"], "sicaklik_c": ham["sicaklik_c"],
    }]


@pytest.mark.parametrize("saat", ["5", "05", "05:00", " 05 "])
def test_saat_bicimleri(saat):
    assert istemci.get("/api/hava", params={"ilce": "Hizan", "saat": saat}).json() == istemci.get("/hava?ilce=Hizan&saat=05").json()


def test_gece_saatleri_ayni_gunden_okunur():
    for saat in ("23", "01"):
        kayitlar = istemci.get("/hava", params={"saat": saat}).json()
        assert len(kayitlar) == 7
        assert {k["zaman"] for k in kayitlar} == {f"2027-01-15T{saat}:00"}


def test_filtresiz_tum_veri_ve_buyuk_kucuk_harf():
    assert len(istemci.get("/api/hava").json()) == 168
    assert istemci.get("/hava?ilce=hizan&saat=5").json()[0]["ilce"] == "Hizan"


@pytest.mark.parametrize("sorgu", ["saat=24", "saat=5:30", "saat=abc", "saat=-1", "ilce=Van", "ilce=Van&saat=05"])
def test_gecersiz_sorgu_400(sorgu):
    r = istemci.get(f"/hava?{sorgu}")
    assert r.status_code == 400
    assert r.json()["hata"]


def test_saat_coz_ve_hava_fonksiyonu():
    assert saat_coz("7") == saat_coz("07:00") == saat_coz(7) == 7
    with pytest.raises(GecersizSaat):
        saat_coz(24)
    assert hava("Tatvan", 7)["kar_cm"] == next(
        k["kar_cm"] for k in HAM if k["ilce"] == "Tatvan" and k["zaman"].endswith("T07:00")
    )


def test_swagger_hava_400_belgeli():
    belge = istemci.get("/openapi.json").json()
    for adres in ("/hava", "/api/hava"):
        assert set(belge["paths"][adres]["get"]["responses"]) == {"200", "400"}
