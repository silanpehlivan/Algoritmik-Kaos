import pytest
from fastapi.testclient import TestClient

from app import main
from app.seed import aktar, veri_klasoru


@pytest.fixture(scope="module")
def client():
    aktar(main.conn, veri_klasoru())
    return TestClient(main.app)


def test_ice_aktarma_sayilari(client):
    assert len(client.get("/api/yerlesimler").json()) == 23  # 7 merkez + 16 köy
    assert len(client.get("/api/yollar").json()) == 30


def test_merkezlerde_hastane_var(client):
    merkezler = [y for y in client.get("/api/yerlesimler").json() if y["tur"] == "merkez"]
    assert len(merkezler) == 7 and all(m["hastane"] for m in merkezler)


def test_olmayan_yol_404(client):
    r = client.get("/api/yollar/YOK")
    assert r.status_code == 404 and "hata" in r.json()


def test_olmayan_yerlesim_404(client):
    assert client.get("/api/yerlesimler/YOK").status_code == 404


def test_gecersiz_durum_filtresi_400(client):
    assert client.get("/api/yollar?durum=acikk").status_code == 400


def test_gecersiz_durum_degisikligi_400(client):
    yol_id = client.get("/api/yollar").json()[0]["id"]
    r = client.patch(f"/api/yollar/{yol_id}/durum",
                     json={"yeni_durum": "yarim", "degistiren": "test", "gerekce": "deneme"})
    assert r.status_code == 400


def test_olmayan_yolun_durumu_404(client):
    r = client.patch("/api/yollar/YOK/durum",
                     json={"yeni_durum": "kapali", "degistiren": "test", "gerekce": "deneme"})
    assert r.status_code == 404
