"""İster 2.4: haritadaki saat seçicinin dayandığı API sözleşmesi.

Arayüz testleri (tests/arayuz) tarayıcı ister ve CI'da atlanır. Bu dosya her push'ta çalışır:
seçilebilen 24 saatin hepsinde arayüzün okuduğu alanlar eksiksiz gelmeli.
"""
import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect
from app.seed import aktar, veri_klasoru

SAATLER = [f"{s:02d}" for s in range(24)]
DURUMLAR = {"acik", "riskli", "kapali"}
YOL_ALANLARI = {"id", "baslangic", "bitis", "uzunluk_km", "tip", "en_yuksek_rakim_m", "hava_bolgesi"}


@pytest.fixture
def istemci(tmp_path, monkeypatch):
    conn = connect(tmp_path / "saat.db")
    aktar(conn, veri_klasoru())
    monkeypatch.setattr(main, "conn", conn)
    yield TestClient(main.app)
    conn.close()


def test_sayfa_saat_seciciyi_sunar(istemci):
    sayfa = istemci.get("/").text
    assert 'id="saat"' in sayfa
    for dosya in ("saat.js", "risk.js"):
        assert f'src="/static/{dosya}"' in sayfa
        assert istemci.get(f"/static/{dosya}").status_code == 200


@pytest.mark.parametrize("saat", SAATLER)
def test_her_saatte_butun_yollar_arayuzun_okudugu_alanlarla_gelir(istemci, saat):
    yollar = istemci.get("/api/risk", params={"saat": saat}).json()
    assert [y["id"] for y in yollar] == [y["id"] for y in istemci.get("/api/yollar").json()]
    for y in yollar:
        assert YOL_ALANLARI <= y.keys()
        assert y["saat"] == f"{saat}:00"
        assert {y["durum"], y["hesaplanan_durum"], y["manuel_durum"]} <= DURUMLAR
        assert y["hava"].keys() == {"kar_cm", "ruzgar_kmh", "sicaklik_c"}
        # S4 (Valilik kararı) iki etken ekledi: gece ve çamur.
        assert y["etkenler"].keys() == {"yol_tipi", "kar", "ruzgar", "rakim", "buzlanma", "gece", "camur"}


def test_elle_kapatilan_yol_24_saatin_hicbirinde_acilmaz(istemci):
    govde = {"yeni_durum": "kapali", "degistiren": "test", "gerekce": "deneme"}
    assert istemci.patch("/api/yollar/Y01/durum", json=govde).status_code == 200
    assert {istemci.get("/api/risk/Y01", params={"saat": s}).json()["durum"] for s in SAATLER} == {"kapali"}
