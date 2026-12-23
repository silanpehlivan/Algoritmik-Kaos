"""Erişilebilirlik: klavye, ekran okuyucu adları, metinsel harita, görünüm tercihleri, axe-core taraması.

Otomatik tarama her sorunu bulamaz. Ekran okuyucuyla (NVDA, VoiceOver, TalkBack) elle deneme yine gerekir.
"""
import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="requirements-arayuz-test.txt kurulu değil")
expect = sync_api.expect

MASAUSTU, MOBIL = (1366, 768), (390, 844)
TASMIYOR = "document.documentElement.scrollWidth <= innerWidth"
DURUM = {"acik": "açık", "riskli": "riskli", "kapali": "kapalı"}


def odak(sayfa, ozellik):
    return sayfa.evaluate(f"document.activeElement.{ozellik}")


def yerlesim_detayi(sayfa):
    sayfa.click('[data-anahtar="yer:TAT"]')
    sayfa.locator("#detay dl").first.wait_for()


def yol_detayi(sayfa):
    sayfa.click("[data-sekme=yollar]")
    sayfa.click('[data-anahtar="yol:Y05"]')
    sayfa.locator("#detay form").wait_for()


def menu(sayfa):
    sayfa.click("#erisim-dugme")


def kontrast(sayfa):
    menu(sayfa)
    sayfa.check("#tercih-kontrast")


def yazi_200(sayfa):
    menu(sayfa)
    for _ in range(4):
        sayfa.click("#yazi-buyut")


def metinsel_harita(sayfa):
    sayfa.click("[data-gorunum=metin]")
    sayfa.click('[data-anahtar="metin:TAT"]')
    sayfa.locator("#metin-secilen h4").first.wait_for()


# ---------- otomatik tarama ----------

@pytest.mark.parametrize("ekran, adimlar", [
    (MASAUSTU, []),
    (MASAUSTU, [yerlesim_detayi]),
    (MASAUSTU, [yol_detayi]),
    (MASAUSTU, [menu]),
    (MASAUSTU, [yol_detayi, kontrast]),
    (MASAUSTU, [yazi_200]),
    (MASAUSTU, [metinsel_harita]),
    (MASAUSTU, [metinsel_harita, kontrast]),
    (MOBIL, []),
    (MOBIL, [yerlesim_detayi]),
    (MOBIL, [metinsel_harita]),
], ids=lambda d: "+".join(a.__name__ for a in d) or "ana" if isinstance(d, list) else f"{d[0]}px")
@pytest.mark.parametrize("sesler", [["tr-TR"], ["en-US"]], ids=["turkce_ses", "turkce_ses_yok"])
def test_axe_ihlal_bulmaz(sayfa_ac, ekran, adimlar, sesler):
    axe = pytest.importorskip("axe_playwright_python.sync_playwright", reason="requirements-arayuz-test.txt kurulu değil")
    sayfa = sayfa_ac(*ekran, sesler=sesler)
    for adim in adimlar:
        adim(sayfa)
    sonuc = axe.Axe().run(sayfa)
    assert sonuc.violations_count == 0, sonuc.generate_report()


def test_axe_guncelleme_uyarilarinda_ihlal_bulmaz(sayfa, sunucu, arka_plan_yenilemesi):
    axe = pytest.importorskip("axe_playwright_python.sync_playwright", reason="requirements-arayuz-test.txt kurulu değil")
    yol_detayi(sayfa)
    sayfa.locator("#detay").get_by_role("button", name="Bilgileri Sesli Oku").click()
    sunucu.durum_degistir("Y05", "kapali")
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator("#detay .uyari-kutusu:visible")).to_have_count(2)
    sonuc = axe.Axe().run(sayfa)
    assert sonuc.violations_count == 0, sonuc.generate_report()


# ---------- klavye ----------

def test_ilk_sekme_ana_icerige_gecis_baglantisi(sayfa):
    sayfa.keyboard.press("Tab")
    assert odak(sayfa, "textContent") == "Ana içeriğe geç"
    sayfa.keyboard.press("Enter")
    expect(sayfa.locator("#ana")).to_be_focused()


@pytest.mark.parametrize("yazi", [100, 200])
def test_atlama_baglantilari_yalnizca_odaklaninca_gorunur(sayfa_ac, yazi):
    sayfa = sayfa_ac(*MOBIL, hazirlik=f"localStorage.setItem('kis-kalkani-gorunum', '{{\"yazi\": {yazi}}}')")
    baglantilar = sayfa.locator(".atla").all()
    assert len(baglantilar) == 2
    for baglanti in baglantilar:
        assert baglanti.evaluate("(a) => getComputedStyle(a).clipPath") == "inset(50%)"  # hiçbir noktası çizilmez
        baglanti.focus()
        assert baglanti.evaluate("""(a) => {
            const k = a.getBoundingClientRect();
            return document.elementFromPoint(k.x + k.width / 2, k.y + k.height / 2) === a && k.x >= 0 && k.right <= innerWidth;
        }""")


def test_tab_ile_her_yere_ulasilir_adsiz_durak_ve_tuzak_yoktur(sayfa):
    duraklar = []
    for _ in range(150):
        sayfa.keyboard.press("Tab")
        ad = sayfa.evaluate("""() => {
            const e = document.activeElement;
            if (e === document.body) return null;
            const etiket = e.labels?.[0]?.textContent;
            return (e.getAttribute("aria-label") || etiket || e.textContent || "ADSIZ " + e.outerHTML.slice(0, 80)).trim();
        }""")
        if ad is None or (duraklar and ad == "Ana içeriğe geç"):
            break
        duraklar.append(ad)
    else:
        pytest.fail("Tab turu bitmedi: klavye tuzağı olabilir")
    assert [d for d in duraklar if d.startswith("ADSIZ")] == []
    for beklenen in ("API belgesi", "Erişilebilirlik", "Yerleşimler", "Yollar", "Görsel Harita", "Erişilebilir Harita",
                     "Harita işaretlerini atla", "Tatvan, ilçe merkezi, hastane var", "Kartalkaya, köy"):
        assert beklenen in duraklar


@pytest.mark.parametrize("tus", ["Enter", "Space"])
def test_harita_isareti_klavyeyle_acilir_esc_ile_odak_geri_doner(sayfa, tus):
    isaret = sayfa.get_by_role("button", name="Tatvan, ilçe merkezi, hastane var")
    isaret.focus()
    sayfa.keyboard.press(tus)
    expect(sayfa.locator("#detay h2")).to_have_text("Tatvan")
    expect(sayfa.locator("#detay h2")).to_be_focused()
    sayfa.keyboard.press("Escape")
    expect(sayfa.locator("#detay")).to_be_hidden()
    expect(isaret).to_be_focused()


def test_form_klavyeyle_gonderilir_odak_ayni_yola_doner(sayfa):
    sayfa.click("[data-sekme=yollar]")
    satir = sayfa.locator('[data-anahtar="yol:Y05"]')
    satir.focus()
    sayfa.keyboard.press("Enter")
    sayfa.focus("#detay [name=degistiren]")
    sayfa.keyboard.type("Merve")
    sayfa.keyboard.press("Tab")
    sayfa.keyboard.type("Tipi")
    sayfa.keyboard.press("Enter")
    expect(sayfa.locator("#detay .kayit")).to_have_count(1)
    expect(satir.locator(".rozet")).to_contain_text("Riskli")  # liste yenilendi, düğme yeniden oluştu
    sayfa.keyboard.press("Escape")
    expect(satir).to_be_focused()


def test_esc_once_menuyu_sonra_paneli_kapatir(sayfa):
    yerlesim_detayi(sayfa)
    menu(sayfa)
    sayfa.focus("#tercih-kontrast")
    sayfa.keyboard.press("Escape")
    expect(sayfa.locator("#erisim-menu")).to_be_hidden()
    expect(sayfa.locator("#erisim-dugme")).to_be_focused()
    expect(sayfa.locator("#detay")).to_be_visible()
    sayfa.keyboard.press("Escape")
    expect(sayfa.locator("#detay")).to_be_hidden()


# ---------- görünüm tercihleri ----------

def test_tercihler_uygulanir_ve_saklanir(sayfa):
    kontrast(sayfa)
    for _ in range(4):
        sayfa.click("#yazi-buyut")
    for _ in range(2):  # önce değişir değişmez, sonra sayfa yeniden açılınca
        assert sayfa.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(0, 0, 0)"
        assert sayfa.evaluate("getComputedStyle(document.body).fontSize") == "32px"
        sayfa.reload()
        sayfa.locator("#yerlesim-liste .satir").first.wait_for()
    # Yalnızca ekran tercihleri tutulur; kullanıcı hakkında bir bilgi yazılmaz.
    assert sayfa.evaluate("Object.entries(localStorage)") == [
        ["kis-kalkani-gorunum", '{"ses":true,"kontrast":true,"metin":false,"uc":false,"yazi":200}']]


def test_yuksek_kontrastta_yol_renkleri_parlaklasir(sayfa):
    kontrast(sayfa)
    renkler = sayfa.eval_on_selector_all(
        "#harita .leaflet-overlay-pane path:not(.leaflet-interactive)", "y => y.map((c) => getComputedStyle(c).stroke)")
    assert set(renkler) == {"rgb(77, 255, 143)", "rgb(255, 181, 46)", "rgb(255, 122, 122)"}


def test_tarayici_depolamasi_kapaliyken_de_calisir(sayfa_ac):
    sayfa = sayfa_ac(hazirlik="Object.defineProperty(window, 'localStorage', { get() { throw new Error('kapalı'); } });")
    kontrast(sayfa)
    assert sayfa.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(0, 0, 0)"


@pytest.mark.parametrize("genislik, yukseklik", [(390, 844), (683, 384), (320, 256)],
                         ids=["telefon", "yakinlastirma_200", "yakinlastirma_400"])
def test_dar_ekranda_yatay_tasma_olmaz(sayfa_ac, sunucu, arka_plan_yenilemesi, genislik, yukseklik):
    sayfa = sayfa_ac(genislik, yukseklik, sesler=["en-US"])
    assert sayfa.evaluate(TASMIYOR)
    menu(sayfa)
    assert sayfa.evaluate(TASMIYOR)
    sayfa.keyboard.press("Escape")
    yol_detayi(sayfa)
    sunucu.durum_degistir("Y05", "kapali")
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator("#detay form .uyari-kutusu")).to_be_visible()
    assert sayfa.evaluate(TASMIYOR)
    sayfa.click("#detay .kapat")
    metinsel_harita(sayfa)
    assert sayfa.evaluate(TASMIYOR)


def test_yazi_200_iken_yatay_tasma_olmaz(sayfa):
    yazi_200(sayfa)
    assert sayfa.evaluate(TASMIYOR)
    sayfa.keyboard.press("Escape")
    yerlesim_detayi(sayfa)
    assert sayfa.evaluate(TASMIYOR)


# ---------- metinsel (erişilebilir) harita ----------

def test_metinsel_harita_butun_veriyi_listeler(sayfa, sunucu):
    sayfa.click("[data-gorunum=metin]")
    expect(sayfa.locator("#metin-sonuclar .satir")).to_have_count(23)
    expect(sayfa.locator("#metin-yollar .satir")).to_have_count(30)
    adlar = {y["id"]: y["ad"] for y in sunucu.al("/yerlesimler")}
    metin = sayfa.locator("#metin-yollar").inner_text()
    for y in sunucu.al("/risk?saat=07"):  # açılış saati
        assert (f"{adlar[y['baslangic']]} – {adlar[y['bitis']]}: {y['uzunluk_km']:g} kilometre, "
                f"{y['tip']}, {DURUM[y['durum']]}.") in metin


def test_metinsel_haritada_arama_ve_suzgecler(sayfa):
    sayfa.click("[data-gorunum=metin]")
    sonuclar = sayfa.locator("#metin-sonuclar .satir")
    sayfa.fill("#metin-filtre [name=ara]", "tasliyamac")  # Türkçe harf kullanmadan da bulunur
    expect(sonuclar).to_have_count(1)
    expect(sonuclar).to_contain_text("Taşlıyamaç")
    expect(sayfa.locator("#duyuru")).to_contain_text("1 yerleşim bulundu.")
    sayfa.fill("#metin-filtre [name=ara]", "")
    sayfa.check("#metin-filtre [name=hastane]")
    expect(sonuclar).to_have_count(7)
    sayfa.select_option("#metin-filtre [name=ilce]", "Tatvan")
    expect(sonuclar).to_have_count(1)


def test_metinsel_haritada_secilen_yerlesim_api_ile_ayni(sayfa, sunucu):
    metinsel_harita(sayfa)
    metin = sayfa.locator("#metin-secilen").inner_text()
    assert "Seçilen yerleşim: Tatvan" in metin and "Rakım: 1650 metre" in metin and "Hastane: Var" in metin
    detay = sunucu.al("/yerlesimler/TAT")
    risk = {y["id"]: y["durum"] for y in sunucu.al("/risk?saat=07")}
    for y in detay["bagli_yollar"]:
        assert f"{y['komsu_ad']}: {y['uzunluk_km']:g} kilometre, {y['tip']}, {DURUM[risk[y['id']]]}." in metin
    sayfa.locator("#metin-secilen .satir", has_text="Bu yerleşimi seç").first.click()
    expect(sayfa.locator("#metin-secilen h3")).to_have_text(f"Seçilen yerleşim: {detay['komsular'][0]['ad']}")


def test_metin_gorunumunde_acilan_sayfada_gorsel_harita_sonradan_sigar(sayfa):
    sayfa.click("[data-gorunum=metin]")
    sayfa.reload()
    sayfa.locator("#metin-sonuclar .satir").first.wait_for()
    sayfa.click("[data-gorunum=gorsel]")
    sayfa.wait_for_timeout(200)
    kutu = sayfa.locator("#harita").bounding_box()
    yerler = [i.bounding_box() for i in sayfa.locator("#harita .isaret").all()]
    assert all(kutu["x"] < y["x"] < kutu["x"] + kutu["width"] and kutu["y"] < y["y"] < kutu["y"] + kutu["height"] for y in yerler)
    assert max(y["x"] for y in yerler) - min(y["x"] for y in yerler) > kutu["width"] / 3


def test_rota_yokken_rota_varmis_gibi_gosterilmez(sayfa):
    sayfa.click("[data-gorunum=metin]")
    expect(sayfa.locator("#rota-metin")).to_contain_text("Henüz hesaplanmış rota yok.")
    assert sayfa.locator("#harita .leaflet-rota-pane path, #harita .rota-uc").count() == 0
