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


# ---------- İster 1.2: yerleşim listesi ----------

def test_yerlesim_ilce_filtresi(client):
    tumu = client.get("/api/yerlesimler").json()
    ilce = tumu[0]["ilce"]
    sonuc = client.get("/api/yerlesimler", params={"ilce": ilce}).json()
    assert sonuc and all(y["ilce"] == ilce for y in sonuc)
    assert len(sonuc) == sum(1 for y in tumu if y["ilce"] == ilce)


def test_yerlesim_olmayan_ilce_bos_liste(client):
    assert client.get("/api/yerlesimler", params={"ilce": "Yok"}).json() == []


def test_yerlesim_rakima_gore_siralama(client):
    artan = [y["rakim_m"] for y in client.get("/api/yerlesimler?sirala=rakim").json()]
    azalan = [y["rakim_m"] for y in client.get("/api/yerlesimler?sirala=rakim&yon=desc").json()]
    assert artan == sorted(artan) and azalan == sorted(artan, reverse=True)


def test_yerlesim_nufusa_gore_siralama_bosluklar_sonda(client):
    for yon in ("asc", "desc"):
        liste = [y["nufus"] for y in client.get(f"/api/yerlesimler?sirala=nufus&yon={yon}").json()]
        dolu = [n for n in liste if n is not None]
        assert liste == dolu + [None] * (len(liste) - len(dolu))
        assert dolu == sorted(dolu, reverse=(yon == "desc"))


def test_yerlesim_gecersiz_siralama_400(client):
    assert client.get("/api/yerlesimler?sirala=ad").status_code == 400
    assert client.get("/api/yerlesimler?sirala=rakim&yon=yukari").status_code == 400


# ---------- İster 1.3: yol listesi ----------

def test_yol_filtreleri(client):
    tumu = client.get("/api/yollar").json()
    for alan, deger in (("durum", "riskli"), ("tip", "stabilize"), ("hava_bolgesi", tumu[0]["hava_bolgesi"])):
        sonuc = client.get("/api/yollar", params={alan: deger}).json()
        assert len(sonuc) == sum(1 for y in tumu if y[alan] == deger)
        assert all(y[alan] == deger for y in sonuc)


def test_yol_filtreleri_birlikte(client):
    tumu = client.get("/api/yollar").json()
    ilk = tumu[0]
    p = {"durum": ilk["durum"], "tip": ilk["tip"], "hava_bolgesi": ilk["hava_bolgesi"]}
    sonuc = client.get("/api/yollar", params=p).json()
    assert ilk["id"] in [y["id"] for y in sonuc]
    assert all(all(y[k] == v for k, v in p.items()) for y in sonuc)


def test_gecersiz_tip_filtresi_400(client):
    assert client.get("/api/yollar?tip=beton").status_code == 400


# ---------- İster 1.5: durum değiştirme ve geçmiş ----------

def test_durum_degisikligi_ve_gecmis(client):
    yol = client.get("/api/yollar").json()[0]
    yol_id, eski = yol["id"], yol["durum"]
    yeni = "kapali" if eski != "kapali" else "acik"
    assert client.get(f"/api/yollar/{yol_id}/gecmis").json() == []

    r = client.patch(f"/api/yollar/{yol_id}/durum",
                     json={"yeni_durum": yeni, "degistiren": "Fırat", "gerekce": "Çığ riski"})
    assert r.status_code == 200
    assert r.json()["yol"]["durum"] == yeni
    assert client.get(f"/api/yollar/{yol_id}").json()["durum"] == yeni

    r2 = client.patch(f"/api/yollar/{yol_id}/durum",
                      json={"yeni_durum": eski, "degistiren": "Merve", "gerekce": "Yol açıldı"})
    assert r2.status_code == 200

    gecmis = client.get(f"/api/yollar/{yol_id}/gecmis").json()
    assert [(g["eski_durum"], g["yeni_durum"]) for g in gecmis] == [(eski, yeni), (yeni, eski)]
    assert [g["degistiren"] for g in gecmis] == ["Fırat", "Merve"]
    assert gecmis[0]["gerekce"] == "Çığ riski" and gecmis[0]["zaman"].endswith("+00:00")


def test_ayni_duruma_degisiklik_400(client):
    yol = client.get("/api/yollar").json()[1]
    r = client.patch(f"/api/yollar/{yol['id']}/durum",
                     json={"yeni_durum": yol["durum"], "degistiren": "test", "gerekce": "deneme"})
    assert r.status_code == 400 and "hata" in r.json()


def test_bos_degistiren_400(client):
    yol_id = client.get("/api/yollar").json()[1]["id"]
    r = client.patch(f"/api/yollar/{yol_id}/durum",
                     json={"yeni_durum": "kapali", "degistiren": "   ", "gerekce": "deneme"})
    assert r.status_code == 400


def test_olmayan_yolun_gecmisi_404(client):
    assert client.get("/api/yollar/YOK/gecmis").status_code == 404
