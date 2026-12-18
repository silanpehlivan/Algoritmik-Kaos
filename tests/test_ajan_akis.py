"""İster 3.2: ajan doğal dildeki soruyu çözümler, çekirdeği araç olarak çağırır, JSON döner.

Çözümleyici (ajan/cozumleme.py) birim testleriyle, akış (ajan/akis.py) ise gerçek çekirdeğe
HTTP ile, paylaşılan anahtarla giden uçtan uca isteklerle sınanır. Ajanın cevabındaki hedef,
maliyet ve yollar her durumda çekirdeğin /api/rota cevabıyla aynı olmalı (İster 3.3).
"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ajan import akis, gerekce, hava_yedegi
from ajan import main as ajan_main
from ajan.cozumleme import arac_bul, coz, saat_bul, sadelestir, yer_bul
from ajan.gunluk import AdimGunlugu
from ajan.hatalar import SoruCozumlenemedi
from ajan.yapay_zeka import YzCozumu, yz_ile_coz
from app import main as cekirdek_main
from app.seed import aktar, veri_klasoru

pytestmark = pytest.mark.filterwarnings("ignore:You should not use the 'timeout' argument")

ANAHTAR = "ajan-akis-test-anahtari"
ORNEK = "Saat 10:00'da Taşlıyamaç'tan ambulans çıkarsa hangi hastaneye gider, hangi yoldan?"
_VERI = json.loads((Path(__file__).resolve().parent.parent / "data" / "yerlesimler.json").read_text(encoding="utf-8"))
YERLESIMLER = ([{**y, "tur": "merkez"} for y in _VERI["merkezler"]] + [{**y, "tur": "koy"} for y in _VERI["koyler"]])
KOYLER = [y for y in YERLESIMLER if y["tur"] == "koy"]


# ---------- çözümleyici ----------

@pytest.mark.parametrize("soru,beklenen", [
    (ORNEK, ("K06", 10, "4x4")),
    ("TAŞLIYAMAÇTAN akşam 8'de araba ile en yakın hastane?", ("K06", 20, "standart")),
    ("Mutki'deki Taşlıyamaç köyünden gece 2'de 4x4 ile nereye gideriz?", ("K06", 2, "4x4")),
    ("K09 sabah 7 standart araç", ("K09", 7, "standart")),
    ("Kuşkonağı'ndan öğlen ambulans çıkarsa?", ("K16", 12, "4x4")),
    ("Ovacık'ta hasta var, saat 03.00, cip ile hangi hastane?", ("K14", 3, "4x4")),
    ("Tatvan'dan Ahlat'a saat 5'te otomobille", ("TAT", 5, "standart")),
    ("Ilıcak köyünden akşam saat 9'da dört çeker", ("K02", 21, "4x4")),
    ("Taslıyamactan gece 11 ambulans", ("K06", 23, "4x4")),
    ("Gölkenarı'ndan gece yarısı ambulans", ("K09", 0, "4x4")),
])
def test_soru_cozumlenir(soru, beklenen):
    s = coz(soru, YERLESIMLER)
    assert (s.kaynak, s.saat, s.arac) == beklenen
    assert s.yontem == "kural"


def test_turkce_harfler_sadelestirilir():
    assert sadelestir("TAŞLIYAMAÇ'TAN İçin") == "tasliyamac'tan icin"


def test_arac_yoksa_standart_varsayilir_ve_soylenir():
    assert arac_bul("Gölkenarı saat 7") == ("standart", ["araç belirtilmedi, standart araç varsayıldı"])


def test_birden_cok_yerde_cikma_eki_kaynak_olur():
    assert yer_bul("Ahlat'a Selçukbağ'dan saat 4", YERLESIMLER)[0]["id"] == "K11"


@pytest.mark.parametrize("soru,parca", [
    ("Ankara'dan saat 5 ambulans", "yerleşim"),
    ("Tatvan Ahlat saat 5 ambulans", "birden çok"),
    ("Taşlıyamaç'tan ambulans çıkarsa?", "saat yok"),
    ("Taşlıyamaç'tan saat 25 ambulans", "0-23"),
    ("Taşlıyamaç'tan 07:30'da ambulans", "saatlik"),
    ("Taşlıyamaç'tan saat 5 ambulans değil araba", "hem 4x4"),
])
def test_cozumlenemeyen_soru_aciklamali_hata(soru, parca):
    with pytest.raises(SoruCozumlenemedi) as e:
        coz(soru, YERLESIMLER)
    assert parca in str(e.value)


def test_saat_bicimleri():
    assert [saat_bul(s) for s in ("saat 7", "07:00", "7.00", "7'de", "akşam 7", "öğleden sonra 3", "gece 12")] \
        == [7, 7, 7, 7, 19, 15, 0]


# ---------- yapay zeka (sahte istemciyle; gerçek çağrı yapılmaz) ----------

class SahteYz:
    def __init__(self, cozum=None, hata=None, durdurma="end_turn"):
        self.cozum, self.hata, self.durdurma, self.istekler = cozum, hata, durdurma, []
        self.messages = self

    def parse(self, **istek):
        self.istekler.append(istek)
        if self.hata:
            raise self.hata
        return SimpleNamespace(parsed_output=self.cozum, stop_reason=self.durdurma)


def test_yapay_zeka_cozumu_dogrulanip_kullanilir():
    istemci = SahteYz(YzCozumu(kaynak_id="K06", saat=10, arac="4x4"))
    s = yz_ile_coz("Taşlıyamaç'ta sabah onda ambulans lazım", YERLESIMLER, AdimGunlugu(), istemci)
    assert (s.kaynak, s.kaynak_ad, s.saat, s.arac, s.yontem) == ("K06", "Taşlıyamaç", 10, "4x4", "yapay_zeka")
    istek = istemci.istekler[0]
    assert istek["output_format"] is YzCozumu and "K06: Taşlıyamaç" in istek["system"]


@pytest.mark.parametrize("istemci", [
    SahteYz(YzCozumu(kaynak_id="K99", saat=10, arac="4x4")),       # listede olmayan yer
    SahteYz(YzCozumu(kaynak_id="K06", saat=None, arac="4x4")),     # saat yok
    SahteYz(YzCozumu(kaynak_id="K06", saat=7, dakika=30, arac=None)),  # dakikalı saat
    SahteYz(None, durdurma="refusal"),                              # model reddetti
    SahteYz(hata=TimeoutError("zaman aşımı")),                      # ağ hatası
])
def test_yapay_zeka_olmazsa_none_doner(istemci):
    gunluk = AdimGunlugu()
    assert yz_ile_coz("soru", YERLESIMLER, gunluk, istemci) is None
    assert gunluk.adimlar  # ne olduğu loga düşer


def test_anahtar_yoksa_yapay_zeka_hic_cagrilmaz(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    gunluk = AdimGunlugu()
    assert yz_ile_coz(ORNEK, YERLESIMLER, gunluk) is None and gunluk.adimlar == []


# ---------- uçtan uca: ajan -> çekirdek ----------

@pytest.fixture(scope="module")
def cekirdek():
    aktar(cekirdek_main.conn, veri_klasoru())
    return TestClient(cekirdek_main.app)


@pytest.fixture(autouse=True)
def ortam(monkeypatch):
    monkeypatch.setenv("SERVIS_ANAHTARI", ANAHTAR)
    monkeypatch.setenv("CEKIRDEK_URL", "http://cekirdek:8000")
    for ad in ("SERVIS_ANAHTARI_DOSYASI", "HAVA_URL", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(ad, raising=False)


@pytest.fixture
def ajan(cekirdek):
    ajan_main.app.dependency_overrides[ajan_main.http_istemcisi] = lambda: cekirdek
    yield TestClient(ajan_main.app)
    ajan_main.app.dependency_overrides.clear()


def sor(ajan, soru):
    return ajan.post("/api/sor", json={"soru": soru})


def test_ornek_soru(ajan, cekirdek):
    r = sor(ajan, ORNEK)
    assert r.status_code == 200
    c = r.json()
    beklenen = cekirdek.get("/api/rota", params={"kaynak": "K06", "arac": "4x4", "saat": "10"}).json()
    assert c["soru"] == ORNEK
    assert c["rota"] == beklenen["yollar"] == ["Y18", "Y17"]
    assert c["cevap"] == "Mutki, 17 birim maliyetle ulaşılır."
    assert (c["sonuc"], c["hedef"], c["hedef_ad"], c["maliyet"]) == ("ULAŞILDI", "MUT", "Mutki", beklenen["maliyet"])
    assert c["hava_verisi"] == "güncel"
    assert c["sorgu"] == {"kaynak": "K06", "kaynak_ad": "Taşlıyamaç", "saat": "10:00", "arac": "4x4",
                          "cozumleme": "kural", "varsayimlar": []}
    assert [g.split()[0] for g in c["gerekce"]] == ["Y18", "Y17"]


def test_her_adim_ve_her_arac_cagrisi_loglanir(ajan):
    r = sor(ajan, ORNEK)
    adimlar = ajan.get(f"/api/gunluk/{r.headers['X-Istek-Id']}").json()
    assert [a["adim"] for a in adimlar] == [
        "soru_alindi", "arac_cagrisi", "soru_cozumlendi", "arac_cagrisi", "hava_alindi",
        "arac_cagrisi", "arac_cagrisi", "rota_bulundu", "gerekce_yazildi", "cevap_gonderildi"]
    assert [a["arac"] for a in adimlar if a["adim"] == "arac_cagrisi"] == ["yerlesimler", "hava", "rota", "riskler"]
    cozum = next(a for a in adimlar if a["adim"] == "soru_cozumlendi")
    assert (cozum["kaynak"], cozum["saat"], cozum["arac"], cozum["yontem"]) == ("K06", 10, "4x4", "kural")


@pytest.mark.parametrize("soru,hedef,maliyet,yollar", [
    ("Saat 07:00'de Taşlıyamaç'tan 4x4 ile en yakın hastane?", "MUT", 17, ["Y18", "Y17"]),
    ("Saat 07:00'de Gölkenarı'ndan standart araçla en yakın hastane?", "TAT", 9, ["Y21"]),
])
def test_organizator_rota_ornekleri(ajan, soru, hedef, maliyet, yollar):
    c = sor(ajan, soru).json()
    assert (c["hedef"], c["maliyet"], c["rota"]) == (hedef, maliyet, yollar)


@pytest.mark.parametrize("saat", [3, 7, 10, 18])
@pytest.mark.parametrize("arac,kelime", [("4x4", "ambulans"), ("standart", "otomobil")])
def test_sayilar_cekirdekle_ayni(ajan, cekirdek, saat, arac, kelime):
    """İster 3.3: hedef, maliyet ve yollar her köy için çekirdeğin rota motorundan gelir."""
    for koy in KOYLER:
        c = sor(ajan, f"{koy['ad']}'dan saat {saat}'te {kelime} çıkarsa?").json()
        m = cekirdek.get("/api/rota", params={"kaynak": koy["id"], "arac": arac, "saat": saat}).json()
        assert (c["sonuc"], c["hedef"], c["maliyet"], c["rota"]) == \
            (m["sonuc"], m["hedef"], m["maliyet"], m["yollar"]), koy["id"]


def test_ulasilamaz_cevap_200_ve_gerekceli(ajan):
    r = sor(ajan, "Yaylakonak'tan saat 03:00'te ambulans çıkarsa hangi hastaneye gider?")
    assert r.status_code == 200
    c = r.json()
    assert (c["sonuc"], c["hedef"], c["rota"]) == ("ULAŞILAMAZ", None, [])
    assert "hiçbir hastaneye ulaşılamıyor" in c["cevap"]
    assert sorted(g.split()[0] for g in c["gerekce"]) == ["Y10", "Y11"]
    assert all("kapalı (skor" in g and "4x4 kullanamaz" in g for g in c["gerekce"])


def test_standart_arac_riskli_yolu_kullanamaz_gerekcesi(ajan, cekirdek):
    riskler = {r["id"]: r for r in cekirdek.get("/api/risk", params={"saat": "10"}).json()}
    c = sor(ajan, "Taşlıyamaç'tan saat 10'da otomobille hangi hastaneye gidilir?").json()
    y19 = next(g for g in c["gerekce"] if g.startswith("Y19"))
    assert y19.startswith(f"Y19 riskli (skor {riskler['Y19']['skor']}") and "standart araç kullanamaz" in y19


def test_kaynakta_hastane_varsa(ajan):
    c = sor(ajan, "Mutki'den saat 10'da ambulans çıkarsa?").json()
    assert (c["hedef"], c["maliyet"], c["rota"]) == ("MUT", 0, [])
    assert c["cevap"] == "Mutki yerleşiminde hastane var; yola çıkmaya gerek yok."


def test_anlasilmayan_soru_400_ajan_cokmez(ajan):
    r = sor(ajan, "Yarın hava nasıl olacak?")
    assert r.status_code == 400 and "yerleşim" in r.json()["hata"]
    adimlar = ajan.get(f"/api/gunluk/{r.json()['istek_id']}").json()
    assert adimlar[-1]["adim"] == "hata_cevabi" and adimlar[-1]["durum_kodu"] == 400
    assert sor(ajan, ORNEK).status_code == 200  # sonraki soru yine cevaplanır


def test_gerekce_yaz_doluysa_o_kullanilir(ajan, monkeypatch):
    monkeypatch.setattr(gerekce, "gerekce_yaz", lambda rota, riskler: [f"{rota['yollar'][0]} ilk yol"])
    assert sor(ajan, ORNEK).json()["gerekce"] == ["Y18 ilk yol"]


def test_hava_yedegindeki_kayitlarla_hesaplanir(ajan, monkeypatch):
    """İster 3.5 arayüzü: hava_al'ın verdiği kayıtlar çekirdeğe gider, metni cevaba yazılır."""
    firtina = [{"ilce": i, "kar_cm": 80, "ruzgar_kmh": 90, "sicaklik_c": -20}
               for i in ("Merkez", "Tatvan", "Ahlat", "Adilcevaz", "Hizan", "Mutki", "Güroymak")]
    monkeypatch.setattr(hava_yedegi, "hava_al", lambda cekirdek, saat: (firtina, "son bilinen (09:00 verisi)"))
    c = sor(ajan, ORNEK).json()
    assert c["hava_verisi"] == "son bilinen (09:00 verisi)"
    assert c["sonuc"] == "ULAŞILAMAZ"  # fırtınada her yol kapalı


def test_yapay_zeka_cozumu_akista_kullanilir(ajan, monkeypatch):
    sahte = SahteYz(YzCozumu(kaynak_id="K09", saat=7, arac="standart"))
    monkeypatch.setattr(akis, "yz_ile_coz", lambda s, y, g: yz_ile_coz(s, y, g, istemci=sahte))
    c = sor(ajan, "Gölkenarı'nda sabahın yedisinde arabayla hastaneye gitmem lazım").json()
    assert c["sorgu"]["cozumleme"] == "yapay_zeka"
    assert (c["hedef"], c["maliyet"], c["rota"]) == ("TAT", 9, ["Y21"])  # sayılar yine çekirdekten
