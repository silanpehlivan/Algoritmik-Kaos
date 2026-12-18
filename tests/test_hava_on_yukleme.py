"""İster 3.5: ajan açılışta her saatin havasını önbelleğe alır.

Böylece hava kaynağı ajana ilk soru sorulmadan kesilse de (docker compose up, ardından
docker compose stop hava) ajan son bilinen veriyle cevap verir. Hava kaynağı gerçek hava
servisidir (app/hava_servisi.py); kesinti, ajanın HTTP istemcisinin yerine geçen `Ag` ile
taklit edilir. Çekirdeğe giden istekler gerçek iç API'ye ulaşır.
"""
import threading

import httpx
import pytest
from fastapi.testclient import TestClient

from ajan import hava_yedegi
from ajan import main as ajan_main
from ajan.ayarlar import Ayarlar
from ajan.cekirdek import CekirdekIstemcisi
from ajan.gunluk import AdimGunlugu, istek_adimlari
from ajan.hatalar import HavaAlinamadi
from ajan.hava_yedegi import GUNCEL, HavaOnbellegi, hava_al, onbellegi_doldur
from app import hava_servisi
from app import main as cekirdek_main
from app.hava import hava_listesi
from app.seed import aktar, veri_klasoru

# Ajan her çağrıda zaman aşımı verir; Starlette'in TestClient'ı bunun için uyarı basar.
pytestmark = pytest.mark.filterwarnings("ignore:You should not use the 'timeout' argument")

ANAHTAR = "hava-on-yukleme-test-anahtari"
AYARLAR = Ayarlar("http://cekirdek:8000", "http://hava:8002/hava", ANAHTAR, 5)
SORU = {"soru": "Saat 10:00'da Taşlıyamaç'tan ambulans çıkarsa hangi hastaneye gider, hangi yoldan?"}
HER_SAAT = list(range(24))


@pytest.fixture(autouse=True)
def ortam(monkeypatch):
    monkeypatch.setenv("SERVIS_ANAHTARI", ANAHTAR)
    monkeypatch.delenv("SERVIS_ANAHTARI_DOSYASI", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("CEKIRDEK_URL", "http://cekirdek:8000")  # docker-compose'daki adresler
    monkeypatch.setenv("HAVA_URL", "http://hava:8002/hava")
    hava_yedegi.ONBELLEK.temizle()
    yield
    hava_yedegi.ONBELLEK.temizle()
    ajan_main.app.dependency_overrides.clear()


@pytest.fixture(scope="module")
def cekirdek():
    aktar(cekirdek_main.conn, veri_klasoru())
    return TestClient(cekirdek_main.app)


class Ag:
    """Ajanın HTTP istemcisi: hava kaynağına gidenler gerçek hava servisine, gerisi gerçek çekirdeğe.

    hava_kapali: kaynak kapalı (docker compose stop hava). gec_acilma: kaynak bu kadar çağrı
    boyunca kapalı kalır, sonra açılır. kapanmadan_once: kaynak bu kadar çağrıya cevap verip
    kapanır. bozuk_saatler: bu saatlerde kaynak bozuk ölçüm döndürür.
    """

    def __init__(self, cekirdek):
        self.cekirdek = cekirdek
        self.hava_servisi = TestClient(hava_servisi.app)
        self.hava_kapali = False
        self.gec_acilma = 0
        self.kapanmadan_once: int | None = None
        self.bozuk_saatler: set[str] = set()
        self.hava_cagrisi = 0

    def request(self, metot, url, **istek):
        if httpx.URL(url).host != "hava":
            return self.cekirdek.request(metot, url, **istek)
        self.hava_cagrisi += 1
        if self.kapanmadan_once == 0:
            self.hava_kapali = True
        elif self.kapanmadan_once is not None:
            self.kapanmadan_once -= 1
        if self.hava_kapali or self.gec_acilma > 0:
            self.gec_acilma = max(self.gec_acilma - 1, 0)
            raise httpx.ConnectError("hava servisi kapalı")
        saat = (istek.get("params") or {}).get("saat")
        if saat in self.bozuk_saatler:
            return httpx.Response(200, json=[{**k, "kar_cm": -1} for k in hava_listesi(saat=saat)])
        return self.hava_servisi.request(metot, url, **istek)


def istemci(ag):
    return CekirdekIstemcisi(AYARLAR, AdimGunlugu(), ag)


def adimlar(istek_id):
    return [a["adim"] for a in istek_adimlari(istek_id)]


# ---------- onbellegi_doldur ----------

def test_her_saatin_havasi_kaynaktaki_gibi_onbellege_yazilir(cekirdek):
    ag, onbellek = Ag(cekirdek), HavaOnbellegi()
    assert onbellegi_doldur(istemci(ag), onbellek=onbellek) == HER_SAAT
    for s in HER_SAAT:
        saklanan = onbellek.son_bilinen(s)
        assert saklanan.saat == s
        assert saklanan.kayitlar == hava_listesi(saat=f"{s:02d}")


def test_kaynak_kapaliysa_hata_verir_ve_bir_kez_dener(cekirdek):
    ag, onbellek = Ag(cekirdek), HavaOnbellegi()
    ag.hava_kapali = True
    with pytest.raises(HavaAlinamadi):
        onbellegi_doldur(istemci(ag), onbellek=onbellek)
    assert ag.hava_cagrisi == 1  # kapalı kaynağa 24 kez gidilmez
    assert onbellek.son_bilinen(10) is None


def test_onbellekte_olan_saat_yeniden_alinmaz(cekirdek):
    ag, onbellek = Ag(cekirdek), HavaOnbellegi()
    c = istemci(ag)
    hava_al(c, 10, onbellek=onbellek)  # bir soru 10:00'ın havasını almış
    ilk = onbellek.son_bilinen(10)
    ag.hava_cagrisi = 0
    assert onbellegi_doldur(c, onbellek=onbellek) == [s for s in HER_SAAT if s != 10]
    assert ag.hava_cagrisi == 23
    assert onbellek.son_bilinen(10).sira == ilk.sira


def test_bozuk_gelen_saat_atlanir_digerleri_yazilir(cekirdek):
    ag, onbellek = Ag(cekirdek), HavaOnbellegi()
    ag.bozuk_saatler = {"03"}
    assert onbellegi_doldur(istemci(ag), onbellek=onbellek) == [s for s in HER_SAAT if s != 3]
    assert onbellek.son_bilinen(3).saat != 3  # 03:00 için uydurulmuş kayıt yok


def test_kaynak_yarida_kesilirse_alinanlar_kalir(cekirdek):
    ag, onbellek = Ag(cekirdek), HavaOnbellegi()
    ag.kapanmadan_once = 5  # beş saat alındıktan sonra hava servisi duruyor
    assert onbellegi_doldur(istemci(ag), onbellek=onbellek) == list(range(5))
    assert [onbellek.son_bilinen(s).saat for s in range(5)] == list(range(5))
    assert onbellek.son_bilinen(12).saat == 4  # alınamayan saat için en son alınan kayıt


def test_hicbir_saat_yazilmadan_kaynak_kesilirse_hata_verir(cekirdek):
    ag, onbellek = Ag(cekirdek), HavaOnbellegi()
    c = istemci(ag)
    assert onbellegi_doldur(c, onbellek=onbellek, saatler=range(5)) == list(range(5))
    ag.hava_kapali = True
    with pytest.raises(HavaAlinamadi):  # 0-4 zaten var, 5 alınamadı: çağıran sonra yeniden dener
        onbellegi_doldur(c, onbellek=onbellek, saatler=range(10))
    assert [onbellek.son_bilinen(s).saat for s in range(5)] == list(range(5))


# ---------- açılışta önceden alma (ajan/main.py) ----------

def test_onceden_alma_kaynak_gec_acilirsa_yeniden_dener(cekirdek):
    ag = Ag(cekirdek)
    ag.gec_acilma = 2  # hava servisi ajandan biraz sonra açılıyor
    assert ajan_main.havayi_onceden_al(ag, deneme=5, bekleme_sn=0) == HER_SAAT
    log = adimlar("hava_onbellegi")
    assert log.count("arac_hatasi") == 2 and log[-1] == "hava_onbellegi_dolduruldu"
    assert hava_yedegi.ONBELLEK.son_bilinen(10).saat == 10


def test_onceden_alma_kaynak_hic_acilmazsa_loglar_ajan_calisir(cekirdek):
    ag = Ag(cekirdek)
    ag.hava_kapali = True
    assert ajan_main.havayi_onceden_al(ag, deneme=3, bekleme_sn=0) == []
    log = adimlar("hava_onbellegi")
    assert log.count("arac_hatasi") == 3 and log[-1] == "hava_onbellegi_doldurulamadi"
    assert hava_yedegi.ONBELLEK.son_bilinen(10) is None


def test_ajan_acilinca_onceden_alma_arka_planda_baslar(monkeypatch):
    cagrilar, basladi = [], threading.Event()

    def kaydedici(http, **_):
        cagrilar.append(http)
        basladi.set()
        return []

    monkeypatch.setattr(ajan_main, "havayi_onceden_al", kaydedici)
    with TestClient(ajan_main.app):  # açılış (lifespan) çalışır
        assert basladi.wait(5)
    assert cagrilar == [ajan_main._http]


# ---------- uçtan uca: ilk sorudan önce kesinti ----------

def test_ilk_sorudan_once_hava_kesilirse_son_bilinen_veriyle_cevaplar(cekirdek):
    ag = Ag(cekirdek)
    ajan_main.app.dependency_overrides[ajan_main.http_istemcisi] = lambda: ag
    ajan_ = TestClient(ajan_main.app)
    assert ajan_main.havayi_onceden_al(ag, deneme=1, bekleme_sn=0) == HER_SAAT

    ag.hava_kapali = True  # docker compose stop hava; ajana henüz soru sorulmadı
    r = ajan_.post("/api/sor", json=SORU)
    assert r.status_code == 200
    cevap = r.json()
    assert cevap["hava_verisi"] == "son bilinen (10:00 verisi)"
    assert cevap["cevap"] == "Mutki, 17 birim maliyetle ulaşılır." and cevap["rota"] == ["Y18", "Y17"]
    log = istek_adimlari(r.headers["X-Istek-Id"])
    sira = [a["adim"] for a in log]
    assert sira.index("hava_kesintisi") < sira.index("son_bilinen_hava_kullanildi") < sira.index("cevap_gonderildi")
    yedek = log[sira.index("son_bilinen_hava_kullanildi")]
    assert (yedek["istenen_saat"], yedek["kaynak_saat"]) == ("10:00", "10:00")

    ag.hava_kapali = False  # hava geri gelince cevap güncel veriyle ve aynı
    guncel = ajan_.post("/api/sor", json=SORU).json()
    assert guncel["hava_verisi"] == GUNCEL
    assert (guncel["cevap"], guncel["rota"], guncel["gerekce"]) == (cevap["cevap"], cevap["rota"], cevap["gerekce"])
