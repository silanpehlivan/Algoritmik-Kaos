"""İster 2.4: saat seçici. Harita, özet, liste ve detay seçilen saatin gerçek risk verisini gösterir.

Beklenen değerler test sunucusunun /api/risk yanıtından ve data/ornek_testler.json'dan okunur.
Yol durumu değişiklikleri yalnızca testin geçici veritabanında yapılır.
"""
import json
import re

import pytest

from app.seed import ROOT

sync_api = pytest.importorskip("playwright.sync_api", reason="requirements-arayuz-test.txt kurulu değil")
expect = sync_api.expect

SAATLER = [f"{s:02d}" for s in range(24)]
STIL = {"acik": ("#1f8a4c", None), "riskli": ("#e07b00", "11 8"), "kapali": ("#d02c2c", "2 9")}
DURUM = {"acik": "Açık", "riskli": "Riskli", "kapali": "Kapalı"}
ORNEKLER = [o for o in json.loads((ROOT / "data/ornek_testler.json").read_text(encoding="utf-8")) if "yol" in o]
S1 = json.loads((ROOT / "data/S1_kapatma_listesi.json").read_text(encoding="utf-8"))

# Haritadaki yollar çizim sırasıyla (Y01, Y02, ...): görünen çizginin rengi ve deseni.
CIZGILER = """() => [...document.querySelectorAll("#harita .leaflet-overlay-pane path:not(.leaflet-interactive)")]
    .map((c) => [c.getAttribute("stroke"), c.getAttribute("stroke-dasharray")])"""

# Haritanın baktığı yer ve yakınlığı, işaretlerin ekrandaki yerinden okunur.
ISARETLER = """() => [...document.querySelectorAll("#harita .isaret")].map((i) => {
    const k = i.getBoundingClientRect();
    return [i.title, k.x, k.y];
})"""


@pytest.fixture
def ac(sayfa_ac):
    """Sayfayı açar ve 07:00 verisinin haritaya çizilmesini bekler."""
    def _ac(*args, **kwargs):
        sayfa = sayfa_ac(*args, **kwargs)
        ozet_bekle(sayfa, "07")
        return sayfa
    return _ac


@pytest.fixture
def sayfa(ac):
    return ac()


def ozet_bekle(sayfa, saat):
    expect(sayfa.locator("#ozet")).to_contain_text(f"{saat}:00")


def saat_sec(sayfa, saat):
    sayfa.select_option("#saat", saat)
    ozet_bekle(sayfa, saat)


def ozet_sayilari(sayfa):
    metin = " ".join(sayfa.locator("#ozet").inner_text().split())
    return {ad: int(adet) for adet, ad in re.findall(r"(\d+) (yol|açık|riskli|kapalı)", metin)}


def harita_dogru(sayfa, yollar):
    assert sayfa.evaluate(CIZGILER) == [list(STIL[y["durum"]]) for y in yollar]


def yol_detayi(sayfa, yol_id):
    """Yolu haritadaki çizgisinden açar."""
    sayfa.locator("#harita path.leaflet-interactive").nth(int(yol_id[1:]) - 1).dispatch_event("click")
    expect(sayfa.locator("#detay dl").first).to_contain_text(yol_id)


def risk_bilgileri(sayfa):
    """Detay panelindeki risk bölümü: (durumlar ve skor, etken -> (değer, puan))"""
    bolum = sayfa.locator("#detay .risk")
    adlar, degerler = bolum.locator("dt").all_inner_texts(), bolum.locator("dd").all_inner_texts()
    satirlar = [s.locator("th, td").all_inner_texts() for s in bolum.locator("tbody tr, tfoot tr").all()]
    return dict(zip(adlar, degerler)), {ad: (deger, puan) for ad, deger, puan in satirlar}


# ---------- M1: saat seçici ----------

def test_24_saat_var_varsayilan_yedi(sayfa):
    secenekler = sayfa.locator("#saat option")
    assert secenekler.all_inner_texts() == [f"{s}:00" for s in SAATLER]
    assert sayfa.locator("#saat").input_value() == "07"
    expect(sayfa.locator("#saat-secici")).to_contain_text("15 Ocak 2027")


def test_dugmelerle_ve_klavyeyle_saat_degisir(sayfa):
    sayfa.get_by_role("button", name="Sonraki saat").click()
    ozet_bekle(sayfa, "08")
    sayfa.get_by_role("button", name="Önceki saat").press("Enter")
    ozet_bekle(sayfa, "07")
    sayfa.locator("#saat").focus()
    sayfa.keyboard.press("ArrowDown")
    sayfa.keyboard.press("Tab")
    ozet_bekle(sayfa, "08")


def test_gunun_basinda_ve_sonunda_dugme_kapanir_odak_kaybolmaz(sayfa):
    onceki, sonraki = (sayfa.get_by_role("button", name=ad) for ad in ("Önceki saat", "Sonraki saat"))
    saat_sec(sayfa, "22")
    sonraki.press("Enter")
    ozet_bekle(sayfa, "23")
    expect(sonraki).to_be_disabled()
    expect(sayfa.locator("#saat")).to_be_focused()
    saat_sec(sayfa, "00")
    expect(onceki).to_be_disabled()
    expect(sonraki).to_be_enabled()


# ---------- M2, M3, M5: gerçek API, renk, desen, ipucu, sayılar ----------

def test_24_saatin_tamaminda_harita_ve_ozet_api_ile_ayni(sayfa, sunucu):
    renkler = set()
    for saat in SAATLER:
        yollar = sunucu.al(f"/risk?saat={saat}")
        saat_sec(sayfa, saat)
        harita_dogru(sayfa, yollar)
        durumlar = [y["durum"] for y in yollar]
        renkler.update(durumlar)
        assert ozet_sayilari(sayfa) == {
            "yol": 30, "açık": durumlar.count("acik"), "riskli": durumlar.count("riskli"), "kapalı": durumlar.count("kapali")}
    assert renkler == set(STIL)


def test_saat_degisince_tek_istek_gider_sayfa_ve_harita_yerinde_kalir(sayfa):
    sayfa.get_by_role("button", name="Zoom in").or_(sayfa.get_by_role("button", name="Yakınlaştır")).click()
    sayfa.wait_for_timeout(500)
    sayfa.evaluate("window.ilkIsaretler = [...document.querySelectorAll('#harita .isaret')]")
    once = sayfa.evaluate(ISARETLER)
    istekler = []
    sayfa.on("request", lambda i: istekler.append(i.url.split("/api")[-1]) if "/api/" in i.url else None)
    saat_sec(sayfa, "03")
    assert istekler == ["/risk?saat=03"]  # geometri için ikinci istek yok
    assert sayfa.evaluate(ISARETLER) == once
    assert sayfa.evaluate("ilkIsaretler.every((i) => i.isConnected)")  # sayfa yenilense ilkIsaretler de kalmazdı


def test_ipucu_secilen_saatin_durumunu_yazar(sayfa, sunucu):
    for saat in ("07", "03"):
        saat_sec(sayfa, saat)
        yol = next(y for y in sunucu.al(f"/risk?saat={saat}") if y["id"] == "Y08")
        sayfa.locator("#harita path.leaflet-interactive").nth(7).dispatch_event("mouseover")
        ipucu = sayfa.locator(".leaflet-tooltip", has_text="Dereboyu –").or_(sayfa.locator(".leaflet-tooltip", has_text="– Dereboyu"))
        expect(ipucu).to_have_text(f"Hizan – Dereboyu, {saat}:00: {DURUM[yol['durum']]}")


def test_yol_listesi_ve_suzgecler_secilen_saate_gore(sayfa, sunucu):
    sayfa.click("[data-sekme=yollar]")
    satirlar = sayfa.locator("#yol-liste .satir")
    sayfa.select_option("#yol-filtre [name=durum]", "kapali")
    for saat in ("03", "12", "07"):  # süzgeç, saat değişince de seçili kalır
        saat_sec(sayfa, saat)
        expect(satirlar).to_have_count(len(sunucu.al(f"/risk?saat={saat}&durum=kapali")))
        expect(satirlar.locator(".rozet.kapali")).to_have_count(satirlar.count())
    sayfa.select_option("#yol-filtre [name=durum]", "")
    sayfa.select_option("#yol-filtre [name=tip]", "toprak")
    sayfa.select_option("#yol-filtre [name=hava_bolgesi]", "Mutki")
    beklenen = [y for y in sunucu.al("/yollar?tip=toprak&hava_bolgesi=Mutki")]
    assert beklenen
    expect(satirlar).to_have_count(len(beklenen))


# ---------- M4: risk ayrıntıları ----------

@pytest.mark.parametrize("ornek", ORNEKLER, ids=lambda o: f"{o['yol']}-{o['saat'][:2]}")
def test_ornek_sonuclar_detayda_dogru(sayfa, sunucu, ornek):
    saat = ornek["saat"][:2]
    saat_sec(sayfa, saat)
    yol_detayi(sayfa, ornek["yol"])
    expect(sayfa.locator("#detay .risk h3")).to_have_text(f"Risk analizi, {ornek['saat']}")
    bilgi, etkenler = risk_bilgileri(sayfa)
    # S4 (Valilik kararı) gece ve çamur puanı ekledi; organizatörün Modül 2 örnek sayıları
    # karardan önceki kurallarla tests/test_risk.py'de doğrulanır. Burada ekran API'yle aynı mı?
    api = sunucu.al(f"/risk/{ornek['yol']}?saat={saat}")
    assert bilgi["Nihai durum"] == DURUM[api["durum"]]
    assert bilgi["Risk skoru"] == str(api["skor"])
    assert (bilgi["Hesaplanan durum"], bilgi["Manuel durum"]) == (DURUM[api["hesaplanan_durum"]], DURUM[api["manuel_durum"]])
    puan = {ad: str(p) for ad, p in api["etkenler"].items()}
    hava = api["hava"]
    assert etkenler == {
        "Yol tipi": (api["tip"].capitalize(), puan["yol_tipi"]),
        "Kar kalınlığı": (f"{hava['kar_cm']} cm", puan["kar"]),
        "Rüzgâr hızı": (f"{hava['ruzgar_kmh']} km/sa", puan["ruzgar"]),
        "En yüksek nokta": (f"{api['en_yuksek_rakim_m']:,} m".replace(",", "."), puan["rakim"]),
        "Sıcaklık (buzlanma)": (f"{hava['sicaklik_c']} °C", puan["buzlanma"]),
        "Toplam": ("", str(api["skor"])),
    }


def test_acik_panel_saatle_guncellenir_formda_yazilan_kalir(sayfa, sunucu):
    yol_detayi(sayfa, "Y01")
    sayfa.fill("#detay [name=gerekce]", "Tipi bekleniyor")
    sayfa.select_option("#detay [name=yeni_durum]", "kapali")
    saat_sec(sayfa, "03")
    expect(sayfa.locator("#detay .risk h3")).to_have_text("Risk analizi, 03:00")
    assert risk_bilgileri(sayfa)[0]["Risk skoru"] == str(sunucu.al("/risk/Y01?saat=03")["skor"])
    assert sayfa.locator("#detay [name=gerekce]").input_value() == "Tipi bekleniyor"
    assert sayfa.locator("#detay [name=yeni_durum]").input_value() == "kapali"


def test_yerlesim_panelindeki_yollar_haritayla_ayni_saati_gosterir(sayfa, sunucu):
    sayfa.locator("#harita .isaret[title=Hizan]").click()
    rozetler = sayfa.locator("#detay .rozet")
    bagli = [y["id"] for y in sunucu.al("/yerlesimler/HIZ")["bagli_yollar"]]
    for saat in ("03", "12"):
        saat_sec(sayfa, saat)
        durum = {y["id"]: y["durum"] for y in sunucu.al(f"/risk?saat={saat}")}
        expect(sayfa.locator("#detay")).to_contain_text(f"Bağlı yollar ({len(bagli)}), saat {saat}:00")
        assert [r.get_attribute("class") for r in rozetler.all()] == [f"rozet {durum[i]}" for i in bagli]


def test_panel_yuklenirken_saat_degisirse_yeni_saat_gecerlidir(sayfa):
    bekleyen = []
    sayfa.route("**/api/risk/Y01?saat=07", lambda rota: bekleyen.append(rota))
    sayfa.locator("#harita path.leaflet-interactive").first.dispatch_event("click")
    sayfa.wait_for_function("document.querySelector('#detay').textContent.includes('Yükleniyor')")
    saat_sec(sayfa, "03")
    bekleyen[0].continue_()  # 07:00 için istenen kayıt şimdi geliyor
    expect(sayfa.locator("#detay .risk h3")).to_have_text("Risk analizi, 03:00")


# ---------- M6: elle verilen durum ----------

def test_s1_kapatmalari_hicbir_saatte_acik_gorunmez(sayfa, sunucu, arka_plan_yenilemesi):
    sunucu.gonder("POST", "/kapatmalar", S1)
    arka_plan_yenilemesi(sayfa)
    for saat in SAATLER:
        saat_sec(sayfa, saat)
        cizgiler = sayfa.evaluate(CIZGILER)
        for yol_id in S1["kapatilan_yollar"]:
            assert cizgiler[int(yol_id[1:]) - 1] == list(STIL["kapali"]), (saat, yol_id)
    # Örnek dosyada Y14 07:00 riskli: skor aynı kalır, nihai durum elle kapatma yüzünden kapalıdır.
    saat_sec(sayfa, "07")
    yol_detayi(sayfa, "Y14")
    bilgi, _ = risk_bilgileri(sayfa)
    assert bilgi == {"Nihai durum": "Kapalı", "Hesaplanan durum": "Riskli", "Manuel durum": "Kapalı", "Risk skoru": "3"}
    expect(sayfa.locator("#detay .risk")).to_contain_text("elle kapatıldı")


def test_elle_riskli_yol_en_az_riskli_gorunur(sayfa, sunucu):
    elle_riskli = [y["id"] for y in sunucu.al("/yollar?durum=riskli")]
    assert elle_riskli
    gorulen = set()
    for saat in SAATLER:
        saat_sec(sayfa, saat)
        durum = {y["id"]: y["durum"] for y in sunucu.al(f"/risk?saat={saat}")}
        for yol_id in elle_riskli:
            assert sayfa.evaluate(CIZGILER)[int(yol_id[1:]) - 1] == list(STIL[durum[yol_id]])
            gorulen.add(durum[yol_id])
    assert gorulen == {"riskli", "kapali"}


def test_form_manuel_duruma_gore_calisir_ve_secili_saati_korur(sayfa, sunucu):
    # 03:00'te hesaplanan durum kapalı, elle verilen durum açık olan yol
    yol = next(y for y in sunucu.al("/risk?saat=03") if y["durum"] == "kapali" and y["manuel_durum"] == "acik")
    saat_sec(sayfa, "03")
    yol_detayi(sayfa, yol["id"])
    expect(sayfa.locator("#detay form")).to_contain_text("Şu anki manuel durum: Açık")
    secenekler = sayfa.locator("#detay [name=yeni_durum] option")
    assert secenekler.all_inner_texts() == ["Riskli", "Kapalı"]
    assert sunucu.al(f"/yollar/{yol['id']}")["durum"] == "acik"  # bakmak veritabanını değiştirmez

    saat_sec(sayfa, "12")
    istekler = []
    sayfa.on("request", lambda i: istekler.append(i.url.split("/api")[-1]) if "/api/risk?" in i.url else None)
    sayfa.select_option("#detay [name=yeni_durum]", "kapali")
    sayfa.fill("#detay [name=degistiren]", "Merve")
    sayfa.fill("#detay [name=gerekce]", "Çığ tehlikesi")
    sayfa.click("#detay .birincil")
    expect(sayfa.locator("#detay form")).to_contain_text("Şu anki manuel durum: Kapalı")
    assert secenekler.all_inner_texts() == ["Açık", "Riskli"]
    expect(sayfa.locator("#detay .kayit")).to_contain_text("Çığ tehlikesi")
    assert istekler == ["/risk?saat=12"]
    assert sayfa.locator("#saat").input_value() == "12"
    harita_dogru(sayfa, sunucu.al("/risk?saat=12"))
    assert sayfa.evaluate(CIZGILER)[int(yol["id"][1:]) - 1] == list(STIL["kapali"])


# ---------- M7: güvenilirlik ----------

def test_hizli_secimde_gec_gelen_eski_yanit_ekrana_yazilmaz(sayfa, sunucu):
    bekleyen = {}
    sayfa.route(re.compile(r"/api/risk\?saat=(03|04)$"), lambda rota: bekleyen.setdefault(rota.request.url[-2:], rota))
    for saat in ("03", "04", "12"):
        sayfa.select_option("#saat", saat)
    ozet_bekle(sayfa, "12")
    for rota in (bekleyen["04"], bekleyen["03"]):  # eskiler ters sırayla, sonradan geliyor
        with sayfa.expect_response(rota.request.url):
            rota.continue_()
    sayfa.wait_for_timeout(200)
    ozet_bekle(sayfa, "12")
    harita_dogru(sayfa, sunucu.al("/risk?saat=12"))


def test_api_hatasinda_son_harita_kalir_ve_tekrar_denenir(sayfa, sunucu, arka_plan_yenilemesi):
    yedi = sunucu.al("/risk?saat=07")
    sayfa.route("**/api/risk?*", lambda rota: rota.abort())
    sayfa.select_option("#saat", "03")
    uyari = sayfa.locator("#saat-uyari [role=alert]")
    expect(uyari).to_contain_text("03:00 verisi alınamadı. Sunucuya ulaşılamadı. Haritada 07:00 verisi gösteriliyor.")
    ozet_bekle(sayfa, "07")
    harita_dogru(sayfa, yedi)
    yol_detayi(sayfa, "Y29")  # panel de haritadaki saati gösterir
    expect(sayfa.locator("#detay .risk h3")).to_have_text("Risk analizi, 07:00")

    # Sunucu sürerken 500 verirse de aynı; uyarı her yenilemede yeniden okunmaz.
    sayfa.evaluate("window.ilkUyari = document.querySelector('#saat-uyari [role=alert]')")
    arka_plan_yenilemesi(sayfa)
    sayfa.wait_for_timeout(200)
    assert sayfa.evaluate("ilkUyari.isConnected")

    sayfa.unroute("**/api/risk?*")
    sayfa.get_by_role("button", name="Tekrar dene").click()
    ozet_bekle(sayfa, "03")
    expect(uyari).to_have_count(0)
    expect(sayfa.locator("#saat")).to_be_focused()
    harita_dogru(sayfa, sunucu.al("/risk?saat=03"))
    expect(sayfa.locator("#detay .risk h3")).to_have_text("Risk analizi, 03:00")


def test_yenileme_hatasi_bildirilir_ve_kendiliginden_kalkar(sayfa, arka_plan_yenilemesi):
    sayfa.route("**/api/risk?*", lambda rota: rota.fulfill(status=500, body="{}"))
    arka_plan_yenilemesi(sayfa)
    uyari = sayfa.locator("#saat-uyari")
    expect(uyari).to_contain_text("07:00 verisi yenilenemedi. Sunucu hatası (500). Haritada son alınan veri gösteriliyor.")
    sayfa.unroute("**/api/risk?*")
    arka_plan_yenilemesi(sayfa)
    expect(uyari).to_be_empty()


def test_acilista_veri_gelmezse_tekrar_denenir(sayfa_ac, sunucu):
    """Risk API'si açılışta yanıt vermese de yerleşimler gelir; sonra her şey yüklenebilir."""
    sayfa = sayfa_ac(hazirlik="""
        const gercek = window.fetch;
        window.riskKapali = true;
        window.fetch = (adres, s) => riskKapali && String(adres).startsWith("/api/risk") ? Promise.reject(new TypeError()) : gercek(adres, s);
    """)
    expect(sayfa.locator("#ozet [role=alert]")).to_contain_text("Sunucuya ulaşılamadı")
    expect(sayfa.locator("#yerlesim-liste .satir")).to_have_count(23)
    sayfa.evaluate("window.riskKapali = false")
    sayfa.locator("#ozet").get_by_role("button", name="Tekrar dene").click()
    ozet_bekle(sayfa, "07")
    harita_dogru(sayfa, sunucu.al("/risk?saat=07"))


def test_otomatik_yenileme_secili_saati_korur(sayfa, sunucu, arka_plan_yenilemesi):
    saat_sec(sayfa, "12")
    acik = next(y["id"] for y in sunucu.al("/risk?saat=12") if y["durum"] == "acik")
    sunucu.durum_degistir(acik, "kapali")  # başka bir yetkili
    with sayfa.expect_request("**/api/risk?saat=12"):
        arka_plan_yenilemesi(sayfa)
    sayfa.wait_for_function(
        "([sira, renk]) => document.querySelectorAll('#harita .leaflet-overlay-pane path:not(.leaflet-interactive)')[sira].getAttribute('stroke') === renk",
        arg=[int(acik[1:]) - 1, STIL["kapali"][0]])
    assert sayfa.locator("#saat").input_value() == "12"
    harita_dogru(sayfa, sunucu.al("/risk?saat=12"))


# ---------- mobil ----------

@pytest.mark.parametrize("genislik, yukseklik", [(390, 844), (360, 640)])
def test_telefonda_saat_secici_gorunur_ve_kullanilir(ac, sunucu, genislik, yukseklik):
    sayfa = ac(genislik, yukseklik)
    for secici in ("#saat", "[data-adim='-1']", "[data-adim='1']"):
        kutu = sayfa.locator(f"#saat-secici {secici}").bounding_box()
        assert kutu["x"] >= 0 and kutu["x"] + kutu["width"] <= genislik and kutu["y"] + kutu["height"] <= yukseklik
        assert min(kutu["width"], kutu["height"]) >= 36  # parmakla basılabilir
    assert sayfa.evaluate("document.documentElement.scrollWidth") <= genislik
    sayfa.get_by_role("button", name="Sonraki saat").click()
    ozet_bekle(sayfa, "08")
    harita_dogru(sayfa, sunucu.al("/risk?saat=08"))
