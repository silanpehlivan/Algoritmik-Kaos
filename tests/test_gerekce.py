"""İster 3.3: gerekçe yalnızca çekirdeğin sayılarından yazılır; yapay zekâ metni denetlenir.

Gerçek veriyle yapılan testlerde çekirdek, ajanın çağırdığı iç API'dir (/ic/risk, /ic/rota).
"""
import copy
import itertools
import re

import pytest
from fastapi.testclient import TestClient

from ajan.gerekce import gerekce_dogrula, gerekce_yaz, sablon_gerekce, yol_gerekcesi
from app import main as cekirdek_main
from app.seed import aktar, veri_klasoru

ANAHTAR = "gerekce-test-anahtari"
H = {"X-Servis-Anahtari": ANAHTAR}
SAATLER = ("03", "07", "10", "12")


@pytest.fixture(autouse=True)
def anahtar(monkeypatch):
    monkeypatch.setenv("SERVIS_ANAHTARI", ANAHTAR)
    monkeypatch.delenv("SERVIS_ANAHTARI_DOSYASI", raising=False)


@pytest.fixture(scope="module")
def cekirdek():
    aktar(cekirdek_main.conn, veri_klasoru())  # yollar.json'daki ilk durumlar
    yield TestClient(cekirdek_main.app)
    aktar(cekirdek_main.conn, veri_klasoru())


def veri(cekirdek, kaynak, arac, saat):
    """(rota, riskler): ajanın çekirdekten aldığı iki cevap, tüm yollarla."""
    riskler = cekirdek.post("/ic/risk", headers=H, json={"saat": saat}).json()
    rota = cekirdek.post("/ic/rota", headers=H, json={"kaynak": kaynak, "arac": arac, "saat": saat}).json()
    return rota, riskler


def tum_durumlar(cekirdek):
    yerler = [y["id"] for y in cekirdek.get("/ic/yerlesimler", headers=H).json()]
    for saat, arac, kaynak in itertools.product(SAATLER, ("standart", "4x4"), yerler):
        yield (saat, arac, kaynak), *veri(cekirdek, kaynak, arac, saat)


def yol(id, durum, skor, etkenler=None, *, hesap=None, manuel="acik", hava=None, tip="asfalt",
        uzunluk=10.0, bas="K01", bit="K02", rakim=1500):
    """Çekirdeğin risk kaydı biçiminde elle kurulmuş yol."""
    return {"id": id, "baslangic": bas, "bitis": bit, "uzunluk_km": uzunluk, "tip": tip,
            "en_yuksek_rakim_m": rakim, "hava_bolgesi": "Mutki", "saat": "10:00",
            "hava": hava or {"kar_cm": 0, "ruzgar_kmh": 0, "sicaklik_c": 0},
            "etkenler": {"yol_tipi": 0, "kar": 0, "ruzgar": 0, "rakim": 0, "buzlanma": 0, **(etkenler or {})},
            "skor": skor, "hesaplanan_durum": hesap or durum, "manuel_durum": manuel, "durum": durum}


# ---------- 1-3: açık, riskli ve kapalı yollar ----------

def test_acik_yol_dogru_aciklanir():
    r = yol("Y18", "acik", 2, {"yol_tipi": 1, "kar": 1}, tip="stabilize", hava={"kar_cm": 24, "ruzgar_kmh": 12, "sicaklik_c": -2})
    assert yol_gerekcesi(r) == "Y18 açık (skor 2: yol tipi stabilize +1, kar 24 cm +1)"


def test_riskli_yol_skoru_ve_cekirdegin_maliyetiyle_aciklanir():
    y29 = yol("Y29", "riskli", 3, {"yol_tipi": 1, "kar": 1, "rakim": 1}, tip="stabilize", rakim=1840,
              hava={"kar_cm": 23, "ruzgar_kmh": 20, "sicaklik_c": -6}, bas="K15", bit="K14")
    y28 = yol("Y28", "acik", 1, {"kar": 1}, hava={"kar_cm": 23, "ruzgar_kmh": 20, "sicaklik_c": -6}, bas="K14", bit="GUR")
    rota = {"kaynak": "K15", "kaynak_ad": "Bozdağ", "arac": "4x4", "saat": "07:00", "sonuc": "ULAŞILDI",
            "hedef": "GUR", "hedef_ad": "Güroymak", "maliyet": 19.5, "yollar": ["Y29", "Y28"],
            "adimlar": [{"id": "Y29", "durum": "riskli", "uzunluk_km": 9.0, "maliyet": 13.5, "nereden": "K15", "nereye": "K14"},
                        {"id": "Y28", "durum": "acik", "uzunluk_km": 6.0, "maliyet": 6.0, "nereden": "K14", "nereye": "GUR"}]}
    assert gerekce_yaz(rota, [y29, y28]) == [
        "Y29 riskli (skor 3: yol tipi stabilize +1, kar 23 cm +1, rakım 1840 m +1); rotada 9 km, maliyet 13,5.",
        "Y28 açık (skor 1: kar 23 cm +1); rotada 6 km, maliyet 6.",
    ]


def test_kapali_yol_risk_etkenleriyle_aciklanir_sifir_puanlar_yazilmaz():
    r = yol("Y12", "kapali", 6, {"kar": 3, "ruzgar": 2, "yol_tipi": 1}, tip="toprak",
            hava={"kar_cm": 55, "ruzgar_kmh": 64, "sicaklik_c": -4})
    assert yol_gerekcesi(r) == "Y12 kapalı (skor 6: kar 55 cm +3, rüzgâr 64 km/sa +2, yol tipi toprak +1)"
    assert "rakım" not in yol_gerekcesi(r) and "buzlanma" not in yol_gerekcesi(r)


def test_s4_gece_ve_camur_etkenleri_turkce_ve_olcumuyle():
    """S4 (Valilik kararı) çekirdeğe iki etken ekler; gerekçe onları da çekirdeğin değeriyle yazar."""
    r = yol("Y30", "kapali", 6, {"yol_tipi": 2, "kar": 1, "rakim": 1, "gece": 1, "camur": 1}, tip="toprak",
            rakim=1850, hava={"kar_cm": 26, "ruzgar_kmh": 20, "sicaklik_c": 2})
    r["saat"] = "03:00"
    assert yol_gerekcesi(r) == ("Y30 kapalı (skor 6: yol tipi toprak +2, kar 26 cm +1, rakım 1850 m +1, "
                                "gece 03:00 +1, çamur 2 °C +1)")
    rota = {"kaynak": "K15", "kaynak_ad": "Bozdağ", "arac": "4x4", "saat": "03:00", "sonuc": "ULAŞILAMAZ",
            "hedef": None, "hedef_ad": None, "maliyet": None, "yollar": [], "adimlar": []}
    r.update(baslangic="K15", bitis="K16")
    assert gerekce_dogrula(gerekce_yaz(rota, [r]), rota, [r]) == []
    assert "Y30 etken puanı uyuşmuyor" in " ".join(gerekce_dogrula(
        ["Bozdağ için ulaşılabilir hastane yok.", "Y30 kapalı (çamur +2)."], rota, [r]))


# ---------- 4: skor ve durum çekirdekle aynı (gerçek veri) ----------

def test_skor_ve_durum_her_yolda_cekirdekle_ayni(cekirdek):
    for durum_adi, rota, riskler in tum_durumlar(cekirdek):
        kayit = {r["id"]: r for r in riskler}
        for satir in gerekce_yaz(rota, riskler):
            for y, durum, skor in re.findall(r"\b(Y\d+) (açık|riskli|kapalı)\b[^;]*?\bskor (\d+)", satir):
                assert (durum, int(skor)) == ({"acik": "açık", "riskli": "riskli", "kapali": "kapalı"}[kayit[y]["durum"]],
                                              kayit[y]["skor"]), (durum_adi, satir)


def test_sablon_kendi_denetiminden_gecer(cekirdek):
    for durum_adi, rota, riskler in tum_durumlar(cekirdek):
        assert gerekce_dogrula(gerekce_yaz(rota, riskler), rota, riskler) == [], durum_adi


# ---------- 5-6: elle verilen durumlar ----------

def test_elle_kapatilan_yol_hava_nedeniyle_degil_diye_aciklanir():
    r = yol("Y08", "kapali", 1, {"kar": 1}, hesap="acik", manuel="kapali", hava={"kar_cm": 28, "ruzgar_kmh": 12, "sicaklik_c": 0})
    assert yol_gerekcesi(r) == ("Y08 kapalı: hava nedeniyle değil, elle kapatıldığı için "
                                "(havaya göre hesaplanan durum açık, skor 1: kar 28 cm +1)")


def test_hem_elle_hem_havaya_gore_kapali_iki_neden_birlikte():
    r = yol("Y11", "kapali", 6, {"kar": 3, "yol_tipi": 1, "rakim": 1, "buzlanma": 1}, hesap="kapali", manuel="kapali",
            hava={"kar_cm": 52, "ruzgar_kmh": 30, "sicaklik_c": -14}, rakim=1950, tip="stabilize")
    assert yol_gerekcesi(r) == ("Y11 kapalı (skor 6: kar 52 cm +3, yol tipi stabilize +1, rakım 1950 m +1, "
                                "buzlanma -14 °C +1); hem havaya göre hem elle kapalı")


@pytest.mark.parametrize("hesap, durum, beklenen", [
    ("acik", "riskli", "Y16 riskli: hava nedeniyle değil, elle riskli işaretlendiği için (havaya göre hesaplanan durum açık, skor 2"),
    ("riskli", "riskli", "Y16 riskli (skor 2"),
    ("kapali", "kapali", "Y16 kapalı (skor 2"),  # elle riskli, havaya göre kapalı: son durum kapalı
])
def test_elle_riskli_yol(hesap, durum, beklenen):
    metin = yol_gerekcesi(yol("Y16", durum, 2, {"kar": 1, "yol_tipi": 1}, hesap=hesap, manuel="riskli"))
    assert metin.startswith(beklenen)
    assert "elle riskli" in metin


def test_elle_kapatilan_komsu_yol_rotada_kullanilmadi_diye_yazilir(cekirdek):
    govde = {"yeni_durum": "kapali", "degistiren": "test", "gerekce": "çığ"}
    assert cekirdek.patch("/api/yollar/Y18/durum", json=govde).status_code == 200
    try:
        rota, riskler = veri(cekirdek, "K06", "4x4", "10")
        y18 = next(r for r in riskler if r["id"] == "Y18")
        assert (y18["hesaplanan_durum"], y18["durum"]) == ("acik", "kapali")
        assert "Y18" not in rota["yollar"]
        satir = next(s for s in gerekce_yaz(rota, riskler) if s.startswith("Y18"))
        assert satir == (f"Y18 kapalı: hava nedeniyle değil, elle kapatıldığı için (havaya göre hesaplanan durum açık, "
                         f"skor {y18['skor']}: yol tipi stabilize +1, kar 24 cm +1); 4x4 kullanamaz, rotada kullanılmadı.")
    finally:
        aktar(cekirdek_main.conn, veri_klasoru())


# ---------- 7-9: rota, ULAŞILAMAZ ve uydurma yol ----------

def test_rota_maliyeti_ve_cekirdek_verisi_degismez(cekirdek):
    rota, riskler = veri(cekirdek, "K15", "4x4", "07")
    once = copy.deepcopy((rota, riskler))
    satirlar = gerekce_yaz(rota, riskler)
    assert (rota, riskler) == once
    assert rota["maliyet"] == 19.5 == sum(a["maliyet"] for a in rota["adimlar"])
    for adim, satir in zip(rota["adimlar"], satirlar[:len(rota["adimlar"])], strict=True):  # rota sırasıyla
        maliyet = f"{adim['maliyet']:g}".replace(".", ",")
        assert satir.startswith(f"{adim['id']} ") and satir.endswith(f"maliyet {maliyet}.")


def test_kesirli_maliyet_yuvarlanmaz():
    rota = {"kaynak": "K01", "kaynak_ad": "A", "arac": "4x4", "saat": "10:00", "sonuc": "ULAŞILDI", "hedef": "M",
            "hedef_ad": "Bitlis Merkez", "maliyet": 12.25, "yollar": ["Y01"],
            "adimlar": [{"id": "Y01", "durum": "riskli", "uzunluk_km": 8.5, "maliyet": 12.25, "nereden": "K01", "nereye": "M"}]}
    y01 = yol("Y01", "riskli", 3, {"kar": 2, "yol_tipi": 1}, bit="M", hava={"kar_cm": 32, "ruzgar_kmh": 10, "sicaklik_c": -3})
    assert gerekce_yaz(rota, [y01]) == ["Y01 riskli (skor 3: kar 32 cm +2, yol tipi asfalt +1); rotada 8,5 km, maliyet 12,25."]


def test_ulasilamaz_korunur_ve_neden_risk_kayitlarindan_yazilir(cekirdek):
    rota, riskler = veri(cekirdek, "K06", "4x4", "03")
    assert rota["sonuc"] == "ULAŞILAMAZ"
    satirlar = gerekce_yaz(rota, riskler)
    kaynaktan = sorted(r["id"] for r in riskler if "K06" in (r["baslangic"], r["bitis"]))
    assert [s.split()[0] for s in satirlar] == kaynaktan == ["Y18", "Y19"]
    kayit = {r["id"]: r for r in riskler}
    for s in satirlar:
        assert s.startswith(f"{s.split()[0]} kapalı (skor {kayit[s.split()[0]]['skor']}") and s.endswith("4x4 kullanamaz.")
    assert not any("hastane" in s or "üzerinden" in s or "maliyet" in s for s in satirlar)


def test_ulasilamaz_bolge_sinirindaki_yolun_iki_ucu_yazilir():
    """Kaynaktan bir yerleşime gidilebiliyor ama oradan öteye gidilemiyorsa sınır yolu da yazılır."""
    riskler = [yol("Y01", "acik", 1, {"kar": 1}, bas="K01", bit="K02"),
               yol("Y02", "kapali", 5, {"kar": 3, "yol_tipi": 2}, tip="toprak", bas="K02", bit="H1",
                   hava={"kar_cm": 55, "ruzgar_kmh": 10, "sicaklik_c": -3})]
    rota = {"kaynak": "K01", "kaynak_ad": "Köy", "arac": "standart", "saat": "10:00", "sonuc": "ULAŞILAMAZ",
            "hedef": None, "hedef_ad": None, "maliyet": None, "yollar": [], "adimlar": []}
    assert gerekce_yaz(rota, riskler) == [
        "Y02 kapalı (skor 5: kar 55 cm +3, yol tipi toprak +2); standart araç kullanamaz; "
        "Köy çıkışlı ulaşılabilen bölgenin sınırında (K02 → H1)."]


def test_ulasilamaz_ve_risk_kaydi_yoksa_bu_acikca_soylenir(cekirdek):
    rota, _ = veri(cekirdek, "K06", "4x4", "03")
    assert gerekce_yaz(rota, []) == ["Yol risk kayıtları eksik; ULAŞILAMAZ sonucunun nedeni bu verilerden açıklanamıyor."]


def test_bilinmeyen_yol_uretilmez(cekirdek):
    for durum_adi, rota, riskler in tum_durumlar(cekirdek):
        bilinen = {r["id"] for r in riskler} | set(rota["yollar"])
        anilan = set(re.findall(r"\bY\d+\b", " ".join(gerekce_yaz(rota, riskler))))
        assert anilan <= bilinen, durum_adi


def test_risk_kaydi_gelmeyen_rota_yolu_icin_sayi_uydurulmaz(cekirdek):
    rota, riskler = veri(cekirdek, "K06", "4x4", "10")
    satirlar = gerekce_yaz(rota, [r for r in riskler if r["id"] != "Y18"])
    assert satirlar[0] == ("Y18 açık; rotada 10 km, maliyet 10; bu yolun risk kaydı alınamadı, "
                           "skoru ve etkenleri açıklanamıyor.")


def test_hastane_baslangictaysa(cekirdek):
    rota, riskler = veri(cekirdek, "MUT", "standart", "10")
    assert gerekce_yaz(rota, riskler) == [
        "Hastane başlangıç yerleşiminde (Mutki); yola çıkmak gerekmiyor, toplam maliyet 0."]


def test_gerekce_tekrarsiz_ve_sirali(cekirdek):
    rota, riskler = veri(cekirdek, "K15", "standart", "07")
    satirlar = gerekce_yaz(rota, riskler + riskler)  # aynı kayıt iki kez gelse de
    assert len(satirlar) == len(set(satirlar))
    yollar = [s.split()[0] for s in satirlar]
    assert yollar == sorted(yollar) == ["Y29", "Y30"]


# ---------- 10-11: yapay zekâ ----------

def test_yapay_zeka_anahtari_olmadan_calisir(cekirdek, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    rota, riskler = veri(cekirdek, "K06", "4x4", "10")
    assert gerekce_yaz(rota, riskler) == sablon_gerekce(rota, riskler)
    assert gerekce_yaz(rota, riskler)[0].startswith("Y18 açık (skor 2: yol tipi stabilize +1, kar 24 cm +1); rotada 10 km")


DOGRU = ["Ambulans Mutki hastanesine Y18 ve Y17 üzerinden gider, toplam maliyet 17.",
         "Y18 açık, skoru 2 (yol tipi +1, kar 24 cm +1); 10 km.",
         "Y17 açık, skoru 1 (kar +1); 7 km."]


@pytest.mark.parametrize("metin", [
    DOGRU,
    ["Saat 10'da ambulans Mutki Devlet Hastanesi'ne Y18 → Y17 üzerinden 17 birim maliyetle ulaşır.",
     "Y18 ve Y17 açık; Y18 2 puan, 10 km, maliyet 10.", "Y17 1 puan (kar 24 cm +1), 7 km, maliyet 7."],
], ids=["kisa", "farkli-anlatim"])
def test_yapay_zekanin_tutarli_metni_kullanilir(cekirdek, metin):
    rota, riskler = veri(cekirdek, "K06", "4x4", "10")
    assert gerekce_dogrula(metin, rota, riskler) == []
    assert gerekce_yaz(rota, riskler, yazici=lambda *_: "\n".join(metin)) == metin


@pytest.mark.parametrize("yapay_zeka, sorun", [
    ([DOGRU[0], "Y18 açık, skoru 3.", DOGRU[2]], "Y18 bilgisi uyuşmuyor"),             # yanlış skor
    ([DOGRU[0], "Y18 açık (skor 1).", DOGRU[2]], "Y18 bilgisi uyuşmuyor"),             # Y17'nin skoru Y18'e yazılmış
    ([DOGRU[0], DOGRU[1], "Y17 açık, 10 km."], "Y17 bilgisi uyuşmuyor"),                # Y18'in uzunluğu Y17'ye
    ([DOGRU[0], DOGRU[1], "Y17 açık (kar +2)."], "Y17 etken puanı uyuşmuyor"),
    ([DOGRU[0], "Y18 1 puanla açık.", DOGRU[2]], "Y18 skoru uyuşmuyor"),
    ([DOGRU[0], DOGRU[1], DOGRU[2], "Y99 kapalı olduğu için kullanılmadı."], "bilinmeyen yol: Y99"),
    (["Ambulans Tatvan hastanesine Y18 ve Y17 üzerinden gider.", *DOGRU[1:]], "yanlış hastane: Tatvan"),
    (["Ambulans Tatvan Devlet Hastanesi'ne Y18 ve Y17 üzerinden gider.", *DOGRU[1:]], "yanlış hastane: Tatvan"),
    (["Ambulans Mutki hastanesine Y18 ve Y17 üzerinden gider, toplam maliyet 16.", *DOGRU[1:]], "toplam maliyet uyuşmuyor"),
    ([DOGRU[0], "Y18 riskli, skoru 2.", DOGRU[2]], "Y18 için yanlış durum: riskli"),
    ([*DOGRU, "Y18 ve Y19 kapalı."], "Y18 için yanlış durum: kapalı"),                 # gruplu iddia
    ([*DOGRU, "Y12 riskli (havaya göre)."], "Y12 için son durum (kapalı) yazılmamış"),  # elle kapalı gizlenmiş
    ([DOGRU[0], "Y18 açık; ortalama hız 40.", DOGRU[2]], "kaynağı belirsiz sayı: 40"),
    (["Ambulans Mutki hastanesine Y18 üzerinden gider.", DOGRU[1]], "rotadaki yol anılmamış: Y17"),
    (["Ambulans Mutki hastanesine Y19 ve Y17 üzerinden gider.", *DOGRU[1:]], "rotayla uyuşmayan güzergâh"),
    (["Ambulans Mutki hastanesine Y17 ve Y18 üzerinden gider.", *DOGRU[1:]], "rotayla uyuşmayan güzergâh"),
    ([*DOGRU, "Standart araç da aynı yoldan gider."], "doğrulanamayan araç iddiası"),
    (["Saat 12:00'de ambulans Mutki hastanesine Y18 ve Y17 üzerinden gider.", *DOGRU[1:]], "saat uyuşmuyor"),
], ids=["skor", "skor-baska-yolun", "km-baska-yolun", "etken", "puan", "uydurma-yol", "hastane",
        "hastane-uzun-ad", "maliyet", "durum", "gruplu-durum", "son-durum-gizli", "belirsiz-sayi",
        "eksik-rota", "rotada-olmayan-yol", "ters-sira", "arac", "saat"])
def test_tutarsiz_yapay_zeka_metni_sablona_doner(cekirdek, yapay_zeka, sorun):
    rota, riskler = veri(cekirdek, "K06", "4x4", "10")
    assert any(sorun in s for s in gerekce_dogrula(yapay_zeka, rota, riskler))
    assert gerekce_yaz(rota, riskler, yazici=lambda *_: yapay_zeka) == sablon_gerekce(rota, riskler)


def test_ulasilamaz_icin_dogru_yapay_zeka_metni_kullanilir(cekirdek):
    rota, riskler = veri(cekirdek, "K06", "4x4", "03")
    kayit = {r["id"]: r for r in riskler}
    y18, y19 = kayit["Y18"], kayit["Y19"]
    metin = ["Saat 03:00'te Taşlıyamaç'tan ambulans için ulaşılabilir hastane yok.",
             f"Y18 kapalı (skor {y18['skor']}: kar {y18['hava']['kar_cm']:g} cm +{y18['etkenler']['kar']}).",
             f"Y19 kapalı (skor {y19['skor']})."]
    assert gerekce_yaz(rota, riskler, yazici=lambda *_: metin) == metin


def test_ulasilamazken_ulasilir_diyen_metin_sablona_doner(cekirdek):
    rota, riskler = veri(cekirdek, "K06", "4x4", "03")
    metin = ["Ambulans yine de ulaşır.", f"Y18 kapalı (skor {next(r for r in riskler if r['id'] == 'Y18')['skor']})."]
    assert "ULAŞILAMAZ iken ulaşılır deniyor" in gerekce_dogrula(metin, rota, riskler)
    assert gerekce_yaz(rota, riskler, yazici=lambda *_: metin) == sablon_gerekce(rota, riskler)


def test_ulasilamazken_rota_uyduran_metin_sablona_doner(cekirdek):
    rota, riskler = veri(cekirdek, "K06", "4x4", "03")
    uydurma = ["Ambulans Mutki hastanesine Y18 ve Y17 üzerinden gider."]
    assert gerekce_dogrula(uydurma, rota, riskler)
    assert gerekce_yaz(rota, riskler, yazici=lambda *_: uydurma) == sablon_gerekce(rota, riskler)


@pytest.mark.parametrize("yazici", [
    lambda *_: (_ for _ in ()).throw(RuntimeError("yapay zekâ servisi yanıt vermedi")),
    lambda *_: "",
    lambda *_: ["   "],
], ids=["hata", "bos", "bosluk"])
def test_yapay_zeka_cevap_vermezse_sablon(cekirdek, yazici):
    rota, riskler = veri(cekirdek, "K06", "4x4", "10")
    assert gerekce_yaz(rota, riskler, yazici=yazici) == sablon_gerekce(rota, riskler)
