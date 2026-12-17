"""İster 3.1: çekirdeğin iç API'si (/ic/*) ve paylaşılan anahtar; İster 3.4: /health."""
import pytest
from fastapi.testclient import TestClient

from app import main
from app.hava import hava_listesi
from app.risk import skordan_durum
from app.seed import aktar, veri_klasoru

ANAHTAR = "test-servis-anahtari-1234"
H = {"X-Servis-Anahtari": ANAHTAR}
KOYLER = [f"K{i:02d}" for i in range(1, 17)]

IC_ISTEKLER = [
    ("GET", "/ic/yerlesimler", {}),
    ("GET", "/ic/hava", {"params": {"saat": "10"}}),
    ("POST", "/ic/risk", {"json": {"saat": "10"}}),
    ("POST", "/ic/rota", {"json": {"kaynak": "K06", "arac": "4x4", "saat": "10"}}),
]


@pytest.fixture(scope="module")
def client():
    aktar(main.conn, veri_klasoru())
    return TestClient(main.app)


@pytest.fixture(autouse=True)
def anahtar(monkeypatch):
    monkeypatch.setenv("SERVIS_ANAHTARI", ANAHTAR)
    monkeypatch.delenv("SERVIS_ANAHTARI_DOSYASI", raising=False)


def hava_kayitlari(kar=0, ruzgar=0, sicaklik=0, haric=()):
    ilceler = sorted({k["ilce"] for k in hava_listesi()})
    return [{"ilce": i, "kar_cm": kar, "ruzgar_kmh": ruzgar, "sicaklik_c": sicaklik}
            for i in ilceler if i not in haric]


# ---------- paylaşılan anahtar ----------

@pytest.mark.parametrize("metot,adres,istek", IC_ISTEKLER)
def test_anahtarsiz_istek_401(client, metot, adres, istek):
    r = client.request(metot, adres, **istek)
    assert r.status_code == 401 and "anahtar" in r.json()["hata"]


@pytest.mark.parametrize("metot,adres,istek", IC_ISTEKLER)
def test_yanlis_anahtar_401(client, metot, adres, istek):
    r = client.request(metot, adres, headers={"X-Servis-Anahtari": ANAHTAR + "x"}, **istek)
    assert r.status_code == 401


@pytest.mark.parametrize("metot,adres,istek", IC_ISTEKLER)
def test_dogru_anahtar_200(client, metot, adres, istek):
    assert client.request(metot, adres, headers=H, **istek).status_code == 200


def test_anahtar_tanimli_degilse_ic_api_kapali(client, monkeypatch):
    monkeypatch.delenv("SERVIS_ANAHTARI")
    r = client.get("/ic/yerlesimler", headers=H)
    assert r.status_code == 503 and "tanımlı değil" in r.json()["hata"]


def test_anahtar_dosyadan_okunur(client, monkeypatch, tmp_path):
    dosya = tmp_path / "servis_anahtari"
    dosya.write_text("dosyadaki-anahtar\n", encoding="utf-8")
    monkeypatch.delenv("SERVIS_ANAHTARI")
    monkeypatch.setenv("SERVIS_ANAHTARI_DOSYASI", str(dosya))
    assert client.get("/ic/yerlesimler", headers={"X-Servis-Anahtari": "dosyadaki-anahtar"}).status_code == 200
    assert client.get("/ic/yerlesimler", headers=H).status_code == 401


def test_arayuz_api_anahtarsiz_calismaya_devam_eder(client):
    """Tarayıcı arayüzü /api/* kullanır; iç API'nin anahtarı onu etkilemez."""
    assert client.get("/api/yerlesimler").status_code == 200
    assert client.get("/api/risk", params={"saat": "10"}).status_code == 200
    assert client.get("/api/rota", params={"kaynak": "K06", "arac": "4x4", "saat": "10"}).status_code == 200


# ---------- /health ----------

def test_health_anahtarsiz_200(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"durum": "ok", "servis": "cekirdek", "yerlesim": 23, "yol": 30, "hava_kaydi": 168}


# ---------- araçlar /api ile aynı sonucu verir ----------

@pytest.mark.parametrize("saat", ["00", "03", "07", "10", "12", "18", "23"])
def test_ic_rota_api_rota_ile_ayni(client, saat):
    for kaynak in KOYLER:
        for arac in ("standart", "4x4"):
            ic = client.post("/ic/rota", headers=H, json={"kaynak": kaynak, "arac": arac, "saat": saat}).json()
            api = client.get("/api/rota", params={"kaynak": kaynak, "arac": arac, "saat": saat}).json()
            assert ic.pop("hava_kaynagi") == "cekirdek"
            assert ic == api


@pytest.mark.parametrize("saat", ["01", "07", "10", "23"])
def test_ic_risk_api_risk_ile_ayni(client, saat):
    assert client.post("/ic/risk", headers=H, json={"saat": saat}).json() == \
        client.get("/api/risk", params={"saat": saat}).json()


def test_organizator_rota_ornekleri(client):
    r = client.post("/ic/rota", headers=H, json={"kaynak": "K06", "arac": "4x4", "saat": "07:00"}).json()
    assert (r["hedef"], r["maliyet"], r["yollar"]) == ("MUT", 17.0, ["Y18", "Y17"])
    r = client.post("/ic/rota", headers=H, json={"kaynak": "K09", "arac": "standart", "saat": 7}).json()
    assert (r["hedef"], r["maliyet"], r["yollar"]) == ("TAT", 9.0, ["Y21"])


def test_ic_yerlesimler_ve_hava(client):
    yerlesimler = client.get("/ic/yerlesimler", headers=H).json()
    assert len(yerlesimler) == 23 and {"id": "K06", "ad": "Taşlıyamaç"}.items() <= next(
        y for y in yerlesimler if y["id"] == "K06").items()
    assert len(client.get("/ic/hava", headers=H, params={"saat": "10"}).json()) == 7


# ---------- İster 3.5 için: verilen hava ile hesap ----------

def test_verilen_guncel_hava_ile_sonuc_degismez(client):
    """Ajan hava.json'daki saat 10 kayıtlarını gönderirse sonuç hava vermemekle aynıdır."""
    hava10 = client.get("/ic/hava", headers=H, params={"saat": "10"}).json()
    for kaynak in KOYLER:
        govde = {"kaynak": kaynak, "arac": "4x4", "saat": "10"}
        verilen = client.post("/ic/rota", headers=H, json={**govde, "hava": hava10}).json()
        kendi = client.post("/ic/rota", headers=H, json=govde).json()
        assert verilen.pop("hava_kaynagi") == "istek" and kendi.pop("hava_kaynagi") == "cekirdek"
        assert verilen == kendi


def test_sakin_havada_skor_yalnizca_yol_tipi_ve_rakim(client):
    riskler = client.post("/ic/risk", headers=H, json={"saat": "10", "hava": hava_kayitlari()}).json()
    assert len(riskler) == 30
    for r in riskler:
        assert r["etkenler"]["kar"] == r["etkenler"]["ruzgar"] == r["etkenler"]["buzlanma"] == 0
        assert r["skor"] == r["etkenler"]["yol_tipi"] + r["etkenler"]["rakim"]
        assert r["hesaplanan_durum"] == skordan_durum(r["skor"])
        assert r["hava"] == {"kar_cm": 0, "ruzgar_kmh": 0, "sicaklik_c": 0}


def test_sert_havada_her_yol_kapali_ve_rota_ulasilamaz(client):
    sert = hava_kayitlari(kar=60, ruzgar=70, sicaklik=-15)  # kar +3, rüzgâr +2, buzlanma +1
    riskler = client.post("/ic/risk", headers=H, json={"saat": "10", "hava": sert}).json()
    assert all(r["skor"] >= 6 and r["durum"] == "kapali" for r in riskler)
    r = client.post("/ic/rota", headers=H, json={"kaynak": "K06", "arac": "4x4", "saat": "10", "hava": sert}).json()
    assert (r["sonuc"], r["yollar"], r["hava_kaynagi"]) == ("ULAŞILAMAZ", [], "istek")


def test_verilen_havada_eksik_ilce_400(client):
    r = client.post("/ic/risk", headers=H, json={"saat": "10", "hava": hava_kayitlari(haric=("Mutki",))})
    assert r.status_code == 400 and "Mutki" in r.json()["hata"]


def test_verilen_havada_ayni_ilce_iki_kez_400(client):
    hava = hava_kayitlari()
    r = client.post("/ic/rota", headers=H, json={"kaynak": "K06", "saat": "10", "hava": hava + hava[:1]})
    assert r.status_code == 400


# ---------- süzgeç ve hatalar ----------

def test_risk_yol_suzgeci(client):
    r = client.post("/ic/risk", headers=H, json={"saat": "10", "yollar": ["Y18", "Y17"]}).json()
    assert [y["id"] for y in r] == ["Y17", "Y18"]
    assert client.post("/ic/risk", headers=H, json={"saat": "10", "yollar": ["Y99"]}).status_code == 404


@pytest.mark.parametrize("govde,kod", [
    ({"kaynak": "K99", "arac": "4x4", "saat": "10"}, 404),
    ({"kaynak": "K06", "arac": "bisiklet", "saat": "10"}, 400),
    ({"kaynak": "K06", "arac": "4x4", "saat": "24"}, 400),
    ({"kaynak": "K06", "arac": "4x4"}, 400),
])
def test_rota_hatali_girdi(client, govde, kod):
    r = client.post("/ic/rota", headers=H, json=govde)
    assert r.status_code == kod and "hata" in r.json()


def test_swagger_ic_api_401_ve_anahtar_semasi(client):
    belge = client.get("/openapi.json").json()
    assert {"401", "503", "404", "400", "200"} <= set(belge["paths"]["/ic/rota"]["post"]["responses"])
    sema = belge["components"]["securitySchemes"]["ServisAnahtari"]
    assert sema == {**sema, "type": "apiKey", "in": "header", "name": "X-Servis-Anahtari"}
    assert "security" not in belge["paths"]["/api/rota"]["get"]
