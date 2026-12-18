"""İster 3.5: hava kaynağı kesilince ajan son bilinen hava verisiyle cevap verir.

Hava kaynağı gerçek hava servisidir (app/hava_servisi.py); kesinti, ajanın HTTP istemcisinin
yerine geçen `Ag` ile taklit edilir. Çekirdeğe giden istekler gerçek iç API'ye ulaşır.
"""
import json
import random
import re
import threading

import httpx
import pytest
from fastapi.testclient import TestClient

from ajan import akis, hava_yedegi
from ajan import main as ajan_main
from ajan.ayarlar import Ayarlar
from ajan.cekirdek import CekirdekIstemcisi
from ajan.gerekce import gerekce_yaz
from ajan.gunluk import AdimGunlugu
from ajan.hatalar import HavaAlinamadi, SoruCozumlenemedi
from ajan.hava_yedegi import GUNCEL, GecersizHavaVerisi, HavaOnbellegi, hava_al, kayitlari_denetle
from app import hava_servisi
from app import main as cekirdek_main
from app.hava import hava_listesi
from app.seed import aktar, veri_klasoru

# Ajan her çağrıda zaman aşımı verir; Starlette'in TestClient'ı bunun için uyarı basar.
pytestmark = pytest.mark.filterwarnings("ignore:You should not use the 'timeout' argument")

ANAHTAR = "hava-yedegi-test-anahtari"
AYARLAR = Ayarlar("http://cekirdek:8000", "http://hava:8002/hava", ANAHTAR, 5)
SORU = {"soru": "Saat 10:00'da Taşlıyamaç'tan ambulans çıkarsa hangi hastaneye gider, hangi yoldan?"}


def gercek(saat):
    return hava_listesi(saat=saat)


@pytest.fixture(autouse=True)
def ortam(monkeypatch):
    monkeypatch.setenv("SERVIS_ANAHTARI", ANAHTAR)
    monkeypatch.delenv("SERVIS_ANAHTARI_DOSYASI", raising=False)
    monkeypatch.setenv("CEKIRDEK_URL", "http://cekirdek:8000")  # docker-compose'daki adresler
    monkeypatch.setenv("HAVA_URL", "http://hava:8002/hava")
    hava_yedegi.ONBELLEK.temizle()
    yield
    hava_yedegi.ONBELLEK.temizle()


@pytest.fixture(scope="module")
def cekirdek():
    aktar(cekirdek_main.conn, veri_klasoru())
    return TestClient(cekirdek_main.app)


class Ag:
    """Ajanın HTTP istemcisi: hava kaynağına gidenleri `kaynak` karşılar, gerisi gerçek çekirdeğe gider."""

    def __init__(self, cekirdek=None):
        self.cekirdek = cekirdek
        self.hava_servisi = TestClient(hava_servisi.app)
        self.kaynak = self.gercek
        self.hava_cagrisi = 0

    def gercek(self, metot, url, **istek):
        return self.hava_servisi.request(metot, url, **istek)

    def request(self, metot, url, **istek):
        if httpx.URL(url).host == "hava":
            self.hava_cagrisi += 1
            return self.kaynak(metot, url, **istek)
        return self.cekirdek.request(metot, url, **istek)


def firlat(hata):
    def kaynak(*_, **__):
        raise hata
    return kaynak


def cevap(kod, govde):
    return lambda *_, **__: httpx.Response(kod, json=govde)


KESINTILER = {
    "servis kapalı": (firlat(httpx.ConnectError("bağlantı reddedildi")), "ConnectError"),
    "DNS hatası": (firlat(httpx.ConnectError("[Errno -2] Name or service not known")), "ConnectError"),
    "bağlantı zaman aşımı": (firlat(httpx.ConnectTimeout("zaman aşımı")), "ConnectTimeout"),
    "okuma zaman aşımı": (firlat(httpx.ReadTimeout("zaman aşımı")), "ReadTimeout"),
    "HTTP 500": (cevap(500, {"hata": "iç hata"}), "CekirdekHatasi 500"),
    "HTTP 502": (cevap(502, {"hata": "ağ geçidi"}), "CekirdekHatasi 502"),
    "HTTP 503": (cevap(503, {"hata": "bakımda"}), "CekirdekHatasi 503"),
    "boş kayıt": (cevap(200, []), "HavaAlinamadi"),
    "JSON olmayan cevap": (lambda *_, **__: httpx.Response(200, text="<html>bakım</html>"), "CekirdekHatasi 502"),
}


def istemci(ag):
    return CekirdekIstemcisi(AYARLAR, AdimGunlugu(), ag)


def adimlar(c):
    return [a["adim"] for a in c.gunluk.adimlar]


def adim(c, ad):
    return next(a for a in c.gunluk.adimlar if a["adim"] == ad)


# ---------- 1-2: güncel veri ve önbellek ----------

def test_guncel_hava_alinir():
    c = istemci(Ag())
    kayitlar, metin = hava_al(c, "10:00")
    assert (kayitlar, metin) == (gercek(10), GUNCEL)
    assert adimlar(c)[-2:] == ["arac_cagrisi", "hava_yedege_alindi"]
    a = adim(c, "hava_yedege_alindi")
    assert (a["istenen_saat"], a["kaynak_saat"], a["kayit_sayisi"]) == ("10:00", "10:00", 7)


def test_basarili_veri_onbellege_kaydedilir():
    onbellek = HavaOnbellegi()
    kayitlar, _ = hava_al(istemci(Ag()), 10, onbellek=onbellek)
    saklanan = onbellek.son_bilinen(10)
    assert (saklanan.saat, saklanan.kaynak_saat, saklanan.kayitlar) == (10, "10:00", gercek(10))
    assert saklanan.alinma_zamani.tzinfo is not None
    kayitlar[0]["kar_cm"] = 999  # dönen liste önbelleğin kendisi değil
    assert onbellek.son_bilinen(10).kayitlar == gercek(10)


# ---------- 3-6: kesintiler ----------

@pytest.mark.parametrize("kesinti", KESINTILER, ids=list(KESINTILER))
def test_kesintide_son_bilinen_veri_kullanilir(kesinti):
    ag = Ag()
    hava_al(istemci(ag), 10)
    ag.kaynak, hata_turu = KESINTILER[kesinti]
    c = istemci(ag)
    kayitlar, metin = hava_al(c, 10)
    assert (kayitlar, metin) == (gercek(10), "son bilinen (10:00 verisi)")
    assert adimlar(c)[-2:] == ["hava_kesintisi", "son_bilinen_hava_kullanildi"]
    assert adim(c, "hava_kesintisi")["hata_turu"] == hata_turu
    assert adim(c, "son_bilinen_hava_kullanildi")["kaynak_saat"] == "10:00"


def test_onbellek_yoksa_kontrollu_503():
    ag = Ag()
    ag.kaynak = KESINTILER["servis kapalı"][0]
    c = istemci(ag)
    with pytest.raises(HavaAlinamadi) as hata:
        hava_al(c, 10)
    assert hata.value.durum_kodu == 503 and "daha önce alınmış hava verisi yok" in str(hata.value)
    assert adimlar(c)[-2:] == ["hava_kesintisi", "hava_yedegi_yok"]


BOZUK = {
    "eksik ilçe": lambda k: k[1:],
    "aynı ilçe iki kez": lambda k: k + [dict(k[0])],
    "eksik alan": lambda k: [{x: y for x, y in k[0].items() if x != "kar_cm"}] + k[1:],
    "sayı olmayan ölçüm": lambda k: [{**k[0], "ruzgar_kmh": "çok"}] + k[1:],
    "mantıksız ölçüm": lambda k: [{**k[0], "kar_cm": -5}] + k[1:],
    "başka saatin kaydı": lambda k: gercek(9),
    "ilçesiz kayıt": lambda k: [{**k[0], "ilce": ""}] + k[1:],
}


@pytest.mark.parametrize("bozukluk", BOZUK, ids=list(BOZUK))
def test_bozuk_cevap_onbellegi_bozmaz(bozukluk):
    onbellek = HavaOnbellegi()
    ag = Ag()
    hava_al(istemci(ag), 10, onbellek=onbellek)
    once = onbellek.son_bilinen(10)
    ag.kaynak = cevap(200, BOZUK[bozukluk](gercek(10)))
    c = istemci(ag)
    assert hava_al(c, 10, onbellek=onbellek) == (gercek(10), "son bilinen (10:00 verisi)")
    assert onbellek.son_bilinen(10) == once
    assert adim(c, "hava_kesintisi")["hata_turu"] == "GecersizHavaVerisi"


def test_bos_kayit_onbellegi_bozmaz():
    onbellek = HavaOnbellegi()
    ag = Ag()
    hava_al(istemci(ag), 10, onbellek=onbellek)
    ag.kaynak = cevap(200, [])
    assert hava_al(istemci(ag), 10, onbellek=onbellek)[1] == "son bilinen (10:00 verisi)"
    assert onbellek.son_bilinen(10).kayitlar == gercek(10)


def test_eksik_ilceli_ilk_dogrulamada_reddedilir():
    with pytest.raises(GecersizHavaVerisi, match="birden çok kez"):
        kayitlari_denetle(gercek(10) + [gercek(10)[0]], 10)
    with pytest.raises(GecersizHavaVerisi, match="09:00 saatine ait"):
        kayitlari_denetle(gercek(9), 10)


# ---------- 9-10: kaynak saat ve güncelleme ----------

def test_baska_saatin_verisi_gercek_saatiyle_soylenir():
    ag = Ag()
    hava_al(istemci(ag), 10)
    ag.kaynak = KESINTILER["servis kapalı"][0]
    c = istemci(ag)
    kayitlar, metin = hava_al(c, 12)
    assert metin == "son bilinen (10:00 verisi)"
    assert {k["saat"] for k in kayitlar} == {"10:00"} and all(k["zaman"].endswith("T10:00") for k in kayitlar)
    a = adim(c, "son_bilinen_hava_kullanildi")
    assert (a["istenen_saat"], a["kaynak_saat"]) == ("12:00", "10:00")


def test_ayni_saatin_kaydi_daha_yeni_baska_saate_tercih_edilir():
    ag = Ag()
    hava_al(istemci(ag), 12)
    hava_al(istemci(ag), 10)  # en son alınan 10:00
    ag.kaynak = KESINTILER["HTTP 503"][0]
    assert hava_al(istemci(ag), 12) == (gercek(12), "son bilinen (12:00 verisi)")
    assert hava_al(istemci(ag), 7) == (gercek(10), "son bilinen (10:00 verisi)")


def test_yeni_basarili_veri_onbellegi_gunceller():
    ag = Ag()
    hava_al(istemci(ag), 10)
    yeni = [{**k, "kar_cm": k["kar_cm"] + 5} for k in gercek(10)]
    ag.kaynak = cevap(200, yeni)
    assert hava_al(istemci(ag), 10) == (yeni, GUNCEL)
    ag.kaynak = KESINTILER["servis kapalı"][0]
    assert hava_al(istemci(ag), 10) == (yeni, "son bilinen (10:00 verisi)")


def test_gecersiz_saat_soru_cozumlenemedi_kaynaga_gidilmez():
    ag = Ag()
    for saat in ("25", "10:30", "sabah", True):
        with pytest.raises(SoruCozumlenemedi):
            hava_al(istemci(ag), saat)
    assert ag.hava_cagrisi == 0


# ---------- 11: aynı anda gelen istekler ----------

def test_es_zamanli_isteklerde_veri_tutarli_kalir():
    onbellek = HavaOnbellegi()
    saatler = (7, 10, 12)
    dogru = {s: gercek(s) for s in saatler}
    yerel = threading.local()

    def kaynak(metot, url, params=None, **_):
        if yerel.kesik:
            raise httpx.ConnectError("kesik")
        return httpx.Response(200, json=dogru[int(params["saat"])])

    ag = Ag()
    ag.kaynak = kaynak
    sonuclar, hatalar, baslangic = [], [], threading.Barrier(8)

    def calis(no):
        zar = random.Random(no)
        baslangic.wait()
        for _ in range(40):
            saat, yerel.kesik = zar.choice(saatler), zar.random() < 0.5
            try:
                sonuclar.append((saat, *hava_al(istemci(ag), saat, onbellek=onbellek)))
            except HavaAlinamadi:
                pass  # henüz hiç veri alınmamışken kesinti: kontrollü hata
            except Exception as e:  # başka her şey test hatasıdır
                hatalar.append(e)

    isler = [threading.Thread(target=calis, args=(i,)) for i in range(8)]
    for i in isler:
        i.start()
    for i in isler:
        i.join()
    assert not hatalar and len(sonuclar) > 250
    for saat, kayitlar, metin in sonuclar:
        if metin == GUNCEL:
            assert kayitlar == dogru[saat]
        else:
            kaynak_saat = int(re.fullmatch(r"son bilinen \((\d\d):00 verisi\)", metin).group(1))
            assert kayitlar == dogru[kaynak_saat]  # hiçbir saatin kaydı başka saatinkiyle karışmaz
    for s in saatler:
        assert onbellek.son_bilinen(s).kayitlar == dogru[onbellek.son_bilinen(s).saat]


# ---------- 12: yedek hava çekirdeğe gider, risk ve rota yeniden hesaplanır ----------

def test_yedek_hava_ile_cekirdek_risk_ve_rotayi_yeniden_hesaplar(cekirdek):
    ag = Ag(cekirdek)
    hava_al(istemci(ag), 3)  # 03:00 fırtınası önbellekte
    ag.kaynak = KESINTILER["servis kapalı"][0]
    c = istemci(ag)
    kayitlar, metin = hava_al(c, 10)
    assert metin == "son bilinen (03:00 verisi)"

    riskler = c.riskler(10, hava_kayitlari=kayitlar)
    rota = c.rota("K06", "4x4", 10, hava_kayitlari=kayitlar)
    hava = {k["ilce"]: k for k in kayitlar}
    for r in riskler:
        assert r["saat"] == "10:00"
        assert r["hava"] == {x: hava[r["hava_bolgesi"]][x] for x in ("kar_cm", "ruzgar_kmh", "sicaklik_c")}
    assert rota["hava_kaynagi"] == "istek" and rota["sonuc"] == "ULAŞILAMAZ"
    guncel = cekirdek.post("/ic/rota", headers={"X-Servis-Anahtari": ANAHTAR},
                           json={"kaynak": "K06", "arac": "4x4", "saat": "10"}).json()
    assert guncel["sonuc"] == "ULAŞILDI"  # eski rota değil: yedek hava ile yeniden hesaplandı
    assert "Y18 kapalı (skor 5: kar 36 cm +2" in " ".join(gerekce_yaz(rota, riskler))


# ---------- ajan servisi uçtan uca (İster 3.2 akışının sözleşmesiyle) ----------

def ornek_akis(soru, cekirdek, gunluk):
    """ajan/akis.py yazılınca onun yapacağı sırayla: hava -> rota ve riskler -> gerekçe."""
    kayitlar, hava_verisi = hava_al(cekirdek, 10)
    rota = cekirdek.rota("K06", "4x4", 10, hava_kayitlari=kayitlar)
    riskler = cekirdek.riskler(10, hava_kayitlari=kayitlar)
    return {"soru": soru, "cevap": f"{rota['hedef_ad']}, {rota['maliyet']} birim maliyetle ulaşılır.",
            "rota": rota["yollar"], "gerekce": gerekce_yaz(rota, riskler), "hava_verisi": hava_verisi}


@pytest.fixture
def ajan(cekirdek, monkeypatch):
    ag = Ag(cekirdek)
    monkeypatch.setattr(akis, "cevapla", ornek_akis)
    ajan_main.app.dependency_overrides[ajan_main.http_istemcisi] = lambda: ag
    yield ag, TestClient(ajan_main.app)
    ajan_main.app.dependency_overrides.clear()


def test_ajan_hava_kesilince_cokmez_son_bilinen_veriyle_cevaplar(ajan):
    ag, istemci_ = ajan
    ilk = istemci_.post("/api/sor", json=SORU)
    assert ilk.status_code == 200 and ilk.json()["hava_verisi"] == GUNCEL

    ag.kaynak = KESINTILER["servis kapalı"][0]
    r = istemci_.post("/api/sor", json=SORU)
    assert r.status_code == 200
    assert r.json()["hava_verisi"] == "son bilinen (10:00 verisi)"
    assert (r.json()["rota"], r.json()["gerekce"]) == (ilk.json()["rota"], ilk.json()["gerekce"])
    log = istemci_.get(f"/api/gunluk/{r.headers['X-Istek-Id']}").json()
    adimlar_ = [a["adim"] for a in log]
    assert adimlar_.index("hava_kesintisi") < adimlar_.index("son_bilinen_hava_kullanildi") < adimlar_.index("cevap_gonderildi")
    yedek = log[adimlar_.index("son_bilinen_hava_kullanildi")]
    assert (yedek["istenen_saat"], yedek["kaynak_saat"]) == ("10:00", "10:00")
    assert log[adimlar_.index("hava_kesintisi")]["hata_turu"] == "ConnectError"
    assert ANAHTAR not in json.dumps(log, ensure_ascii=False)

    ag.kaynak = ag.gercek
    assert istemci_.post("/api/sor", json=SORU).json()["hava_verisi"] == GUNCEL


def test_ajan_hic_hava_almadan_kesintide_503_doner(ajan):
    ag, istemci_ = ajan
    ag.kaynak = KESINTILER["servis kapalı"][0]
    r = istemci_.post("/api/sor", json=SORU)
    assert r.status_code == 503 and "daha önce alınmış hava verisi yok" in r.json()["hata"]
    assert r.json()["istek_id"] == r.headers["X-Istek-Id"]
