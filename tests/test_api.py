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


# ---------- 1.2 ----------

def test_ilce_filtresi(client):
    r = client.get("/api/yerlesimler?ilce=Tatvan").json()
    assert r and all(y["ilce"] == "Tatvan" for y in r)


def test_rakim_siralamasi(client):
    r = client.get("/api/yerlesimler?sirala=rakim&yon=desc").json()
    rakimlar = [y["rakim_m"] for y in r]
    assert rakimlar == sorted(rakimlar, reverse=True)


def test_nufus_siralamasi_merkezler_sonda(client):
    r = client.get("/api/yerlesimler?sirala=nufus").json()
    nufus = [y["nufus"] for y in r if y["nufus"] is not None]
    assert nufus == sorted(nufus)
    assert all(y["nufus"] is None for y in r[len(nufus):])


def test_gecersiz_siralama_400(client):
    assert client.get("/api/yerlesimler?sirala=boy").status_code == 400


# ---------- 1.3 ----------

@pytest.mark.parametrize("param", ["durum=acik", "tip=toprak", "hava_bolgesi=Merkez"])
def test_yol_filtreleri(client, param):
    k, v = param.split("=")
    r = client.get(f"/api/yollar?{param}").json()
    assert r and all(y[k] == v for y in r)


def test_gecersiz_tip_400(client):
    assert client.get("/api/yollar?tip=beton").status_code == 400


# ---------- 1.5 ----------

def test_durum_degisikligi_ve_gecmis(client):
    yol = client.get("/api/yollar").json()[0]
    yeni = "kapali" if yol["durum"] != "kapali" else "acik"
    r = client.patch(f"/api/yollar/{yol['id']}/durum",
                     json={"yeni_durum": yeni, "degistiren": "Şilan", "gerekce": "Tipi"})
    assert r.status_code == 200 and r.json()["durum"] == yeni
    g = client.get(f"/api/yollar/{yol['id']}/gecmis").json()
    assert g[0]["eski_durum"] == yol["durum"] and g[0]["yeni_durum"] == yeni
    assert g[0]["degistiren"] == "Şilan" and g[0]["gerekce"] == "Tipi" and g[0]["zaman"]


def test_ayni_durum_400(client):
    yol = client.get("/api/yollar").json()[0]
    r = client.patch(f"/api/yollar/{yol['id']}/durum",
                     json={"yeni_durum": yol["durum"], "degistiren": "x", "gerekce": "y"})
    assert r.status_code == 400


def test_bos_gerekce_400(client):
    yol = client.get("/api/yollar").json()[0]
    r = client.patch(f"/api/yollar/{yol['id']}/durum",
                     json={"yeni_durum": "riskli", "degistiren": "x", "gerekce": "  "})
    assert r.status_code == 400


def test_olmayan_yolun_gecmisi_404(client):
    assert client.get("/api/yollar/YOK/gecmis").status_code == 404


# ---------- 1.6 ----------

def test_yerlesim_detayi_komsular(client):
    d = client.get("/api/yerlesimler/M1").json()
    assert d["bagli_yollar"] and d["komsular"]
    for yol in d["bagli_yollar"]:
        assert "M1" in (yol["baslangic"], yol["bitis"])
        assert yol["komsu"]["id"] != "M1"
