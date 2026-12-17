"""İster 3.1 ve 3.4: ajan servisinin iskeleti.

Ajan çekirdeği HTTP üzerinden, paylaşılan anahtarla çağırır. Testlerde çekirdek, ajanın
HTTP istemcisinin yerine geçen bir TestClient'tır; istekler yine gerçek uç noktalara gider.
Ajanın akışı (ajan/akis.py, İster 3.2) burada sahte bir akışla değiştirilir.
"""
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from ajan import akis
from ajan import main as ajan_main
from ajan.ayarlar import Ayarlar, ayarlari_oku
from ajan.cekirdek import CekirdekIstemcisi
from ajan.gunluk import AdimGunlugu
from ajan.hatalar import CekirdekErisilemiyor, CekirdekHatasi, HavaAlinamadi, SoruCozumlenemedi
from app import main as cekirdek_main
from app.seed import aktar, veri_klasoru

# Ajan her çağrıda zaman aşımı verir; Starlette'in TestClient'ı bunun için uyarı basar.
pytestmark = pytest.mark.filterwarnings("ignore:You should not use the 'timeout' argument")

ANAHTAR = "ajan-test-anahtari-5678"
SORU = {"soru": "Saat 10:00'da Taşlıyamaç'tan ambulans çıkarsa hangi hastaneye gider, hangi yoldan?"}


@pytest.fixture(scope="module")
def cekirdek():
    aktar(cekirdek_main.conn, veri_klasoru())
    return TestClient(cekirdek_main.app)


@pytest.fixture(autouse=True)
def ortam(monkeypatch):
    # Çekirdek ve ajan aynı süreçte: ikisi de aynı SERVIS_ANAHTARI'nı okur.
    monkeypatch.setenv("SERVIS_ANAHTARI", ANAHTAR)
    monkeypatch.setenv("CEKIRDEK_URL", "http://cekirdek:8000")
    monkeypatch.delenv("SERVIS_ANAHTARI_DOSYASI", raising=False)
    monkeypatch.delenv("HAVA_URL", raising=False)


def kapali_ag():
    """Hiçbir yere bağlanamayan HTTP istemcisi (çekirdek kapalı)."""
    def reddet(istek):
        raise httpx.ConnectError("bağlantı reddedildi", request=istek)
    return httpx.Client(transport=httpx.MockTransport(reddet))


@pytest.fixture
def ajan_istemcisi(cekirdek):
    def kur(http=cekirdek):
        ajan_main.app.dependency_overrides[ajan_main.http_istemcisi] = lambda: http
        return TestClient(ajan_main.app)
    yield kur
    ajan_main.app.dependency_overrides.clear()


def ornek_akis(soru, cekirdek, gunluk):
    """İster 3.2'nin yerine geçen sahte akış: araçları sırayla çağırır."""
    yer = next(y for y in cekirdek.yerlesimler() if y["ad"] == "Taşlıyamaç")
    hava = cekirdek.hava(10)
    rota = cekirdek.rota(yer["id"], "4x4", 10, hava_kayitlari=hava)
    riskler = cekirdek.riskler(10, hava_kayitlari=hava, yollar=rota["yollar"])
    gunluk.adim("ornek_akis_bitti")
    return {"soru": soru, "cevap": f"{rota['hedef_ad']}, {rota['maliyet']} birim maliyetle ulaşılır.",
            "rota": rota["yollar"], "gerekce": [f"{r['id']} {r['durum']} (skor {r['skor']})" for r in riskler],
            "hava_verisi": "güncel"}


# ---------- /health ----------

def test_health_cekirdek_ayakta(ajan_istemcisi):
    r = ajan_istemcisi().get("/health")
    assert r.status_code == 200
    assert r.json() == {"durum": "ok", "servis": "ajan", "cekirdek": "ok", "servis_anahtari": "tanimli"}


def test_health_cekirdek_kapaliyken_de_200(ajan_istemcisi):
    r = ajan_istemcisi(kapali_ag()).get("/health")
    assert r.status_code == 200 and r.json()["cekirdek"] == "erisilemiyor"


# ---------- POST /api/sor ----------

def test_sor_cekirdegi_arac_olarak_cagirir_ve_her_adimi_loglar(ajan_istemcisi, cekirdek, monkeypatch):
    monkeypatch.setattr(akis, "cevapla", ornek_akis)
    istemci = ajan_istemcisi()
    r = istemci.post("/api/sor", json=SORU)
    assert r.status_code == 200
    cevap = r.json()
    beklenen = cekirdek.get("/api/rota", params={"kaynak": "K06", "arac": "4x4", "saat": "10"}).json()
    assert cevap["rota"] == beklenen["yollar"]
    assert cevap["cevap"] == f"{beklenen['hedef_ad']}, {beklenen['maliyet']} birim maliyetle ulaşılır."

    adimlar = istemci.get(f"/api/gunluk/{r.headers['X-Istek-Id']}").json()
    assert [a["adim"] for a in adimlar] == [
        "soru_alindi", "arac_cagrisi", "arac_cagrisi", "arac_cagrisi", "arac_cagrisi",
        "ornek_akis_bitti", "cevap_gonderildi"]
    cagrilar = [a for a in adimlar if a["adim"] == "arac_cagrisi"]
    assert [c["arac"] for c in cagrilar] == ["yerlesimler", "hava", "rota", "riskler"]
    assert all(c["durum_kodu"] == 200 and c["cagri_ms"] >= 0 for c in cagrilar)
    assert {a["istek_id"] for a in adimlar} == {r.headers["X-Istek-Id"]}
    assert ANAHTAR not in str(adimlar)  # anahtar loga yazılmaz
    assert r.headers["X-Istek-Id"] in [i["istek_id"] for i in istemci.get("/api/gunluk").json()]


def test_akis_yazilmamissa_501(ajan_istemcisi, monkeypatch):
    def yazilmadi(*_):
        raise NotImplementedError("İster 3.2: ajan akışı henüz yazılmadı")
    monkeypatch.setattr(akis, "cevapla", yazilmadi)
    r = ajan_istemcisi().post("/api/sor", json=SORU)
    assert r.status_code == 501 and r.json()["istek_id"] == r.headers["X-Istek-Id"]


def test_yanlis_anahtarla_cekirdek_reddeder_ajan_502(ajan_istemcisi, monkeypatch):
    yanlis = Ayarlar("http://cekirdek:8000", "http://cekirdek:8000/ic/hava", "yanlis-anahtar", 5)
    monkeypatch.setattr(ajan_main, "ayarlari_oku", lambda: yanlis)
    monkeypatch.setattr(akis, "cevapla", ornek_akis)
    r = ajan_istemcisi().post("/api/sor", json=SORU)
    assert r.status_code == 502 and "401" in r.json()["hata"]


def test_cekirdek_kapaliysa_ajan_cokmez_503(ajan_istemcisi, monkeypatch):
    monkeypatch.setattr(akis, "cevapla", ornek_akis)
    istemci = ajan_istemcisi(kapali_ag())
    r = istemci.post("/api/sor", json=SORU)
    assert r.status_code == 503 and "ulaşılamadı" in r.json()["hata"]
    adimlar = istemci.get(f"/api/gunluk/{r.json()['istek_id']}").json()
    assert [a["adim"] for a in adimlar] == ["soru_alindi", "arac_hatasi", "hata_cevabi"]


@pytest.mark.parametrize("hata,kod", [
    (SoruCozumlenemedi("Soruda yer adı yok"), 400),
    (KeyError("beklenmeyen"), 500),
])
def test_akis_hatalari_json_doner(ajan_istemcisi, monkeypatch, hata, kod):
    def patlayan(*_):
        raise hata
    monkeypatch.setattr(akis, "cevapla", patlayan)
    r = ajan_istemcisi().post("/api/sor", json=SORU)
    assert r.status_code == kod and "hata" in r.json() and "istek_id" in r.json()


def test_bos_soru_400(ajan_istemcisi):
    assert ajan_istemcisi().post("/api/sor", json={"soru": ""}).status_code == 400


def test_olmayan_gunluk_404(ajan_istemcisi):
    assert ajan_istemcisi().get("/api/gunluk/yok").status_code == 404


# ---------- çekirdek istemcisi ----------

def test_istemci_cekirdek_hatasini_iletir(cekirdek):
    istemci = CekirdekIstemcisi(ayarlari_oku(), AdimGunlugu(), cekirdek)
    with pytest.raises(CekirdekHatasi) as e:
        istemci.rota("K99", "4x4", 10)
    assert e.value.durum_kodu == 404


class HavaServisiKapali:
    """Hava servisine giden isteği reddeder, gerisini çekirdeğe iletir."""

    def __init__(self, cekirdek):
        self.cekirdek = cekirdek

    def request(self, metot, url, **istek):
        if httpx.URL(url).host == "hava":
            raise httpx.ConnectError("hava servisi kapalı")
        return self.cekirdek.request(metot, url, **istek)


def test_hava_kaynagi_kapaliysa_HavaAlinamadi(cekirdek, monkeypatch):
    monkeypatch.setenv("HAVA_URL", "http://hava:8002/hava")
    gunluk = AdimGunlugu()
    istemci = CekirdekIstemcisi(ayarlari_oku(), gunluk, HavaServisiKapali(cekirdek))
    with pytest.raises(HavaAlinamadi):
        istemci.hava(10)
    assert istemci.rota("K06", "4x4", 10)["hedef"]  # çekirdeğin kendisi çalışmaya devam eder
    assert gunluk.adimlar[0]["adim"] == "arac_hatasi" and gunluk.adimlar[0]["arac"] == "hava"


def test_cekirdek_erisilemiyor_hatasi():
    istemci = CekirdekIstemcisi(ayarlari_oku(), AdimGunlugu(), kapali_ag())
    with pytest.raises(CekirdekErisilemiyor):
        istemci.yerlesimler()


def test_ajan_cekirdegin_kodunu_kullanmaz():
    """İster 3.1/3.3: ajan sayıları yalnızca çekirdekten HTTP ile alır; app paketini içe aktarmaz."""
    for dosya in (Path(__file__).resolve().parent.parent / "ajan").glob("*.py"):
        kaynak = dosya.read_text(encoding="utf-8")
        assert "from app" not in kaynak and "import app" not in kaynak, dosya.name
