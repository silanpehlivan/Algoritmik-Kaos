"""Seçilen yerleşim ya da yolun iki ucu haritada her zaman görünür kalır.

Hiçbiri renk göstergesinin, yakınlaştırma düğmelerinin ya da telefonda alttan açılan detay
panelinin arkasında kalmamalı. Testler yalnızca okur; yol durumlarını değiştirmez.
"""
import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="requirements-arayuz-test.txt kurulu değil")
expect = sync_api.expect

MASAUSTU = [(1024, 768), (1280, 720), (1366, 768), (1366, 800), (1920, 950)]
TELEFON = [(390, 844), (360, 640), (412, 915), (844, 390), (820, 1180)]  # son ikisi: yan tutulan telefon, tablet

# Adı verilen işaretin üstünü örten ya da onu dışarıda bırakan ne varsa listeler.
ENGELLER = """(ad) => {
    const kutu = (secici) => document.querySelector(secici).getBoundingClientRect();
    const isaret = kutu(`#harita .isaret[title="${ad}"]`);
    const harita = kutu("#harita");
    const sorunlar = [];
    if (isaret.left < harita.left || isaret.right > harita.right || isaret.top < harita.top || isaret.bottom > harita.bottom)
        sorunlar.push("haritanın dışında");
    if (isaret.top < 0 || isaret.bottom > innerHeight) sorunlar.push("ekranın dışında");
    for (const [secici, adi] of [["#gosterge", "renk göstergesi"], ["#harita .leaflet-control-zoom", "yakınlaştırma düğmeleri"],
                                 ["#detay", "detay paneli"]]) {
        const k = kutu(secici);
        if (k.width && isaret.left < k.right && isaret.right > k.left && isaret.top < k.bottom && isaret.bottom > k.top)
            sorunlar.push(adi + " örtüyor");
    }
    return sorunlar;
}"""


# İşaretlerin harita kutusuna göre yeri: harita kaymış ya da yakınlaşmışsa değişir.
HARITADAKI_YERLER = """() => {
    const h = document.querySelector("#harita").getBoundingClientRect();
    return [...document.querySelectorAll("#harita .isaret")].map((i) => {
        const k = i.getBoundingClientRect();
        return [i.title, Math.round(k.x - h.x), Math.round(k.y - h.y)];
    });
}"""

# İki merkezin ekrandaki uzaklığı (piksel): yakınlaştırma düzeyinin ölçüsü.
UZAKLIK = """() => {
    const [a, b] = ["Tatvan", "Ahlat"].map((ad) => document.querySelector(`#harita .isaret[title="${ad}"]`).getBoundingClientRect());
    return Math.hypot(a.x - b.x, a.y - b.y);
}"""


@pytest.fixture
def kayitlar(sunucu):
    """Bütün yerleşimler ve yollar: (tür, id, sıra, haritada görünmesi gereken adlar)"""
    ad = {y["id"]: y["ad"] for y in sunucu.al("/yerlesimler")}
    return ([("yer", i, sira, [ad[i]]) for sira, i in enumerate(ad)]
            + [("yol", y["id"], sira, [ad[y["baslangic"]], ad[y["bitis"]]]) for sira, y in enumerate(sunucu.al("/yollar"))])


def panel_acildi(sayfa):
    sayfa.locator("#detay dl").first.wait_for()


def harita_durdu(sayfa):
    """Kaydırma ve yakınlaştırma animasyonunun bitmesini bekler."""
    sayfa.evaluate("window.oncekiYer = null")
    sayfa.wait_for_function("""() => {
        const yer = JSON.stringify([...document.querySelectorAll("#harita .isaret")].slice(0, 2).map((i) => i.getBoundingClientRect()));
        const durdu = window.oncekiYer === yer;
        window.oncekiYer = yer;
        return durdu;
    }""", polling=120)


def gorunmeli(sayfa, *adlar):
    harita_durdu(sayfa)
    for ad in adlar:
        assert sayfa.evaluate(ENGELLER, ad) == [], ad


# ---------- masaüstü ----------

@pytest.mark.parametrize("genislik, yukseklik", MASAUSTU)
def test_listeden_secilen_her_kayit_gorunur(sayfa_ac, kayitlar, genislik, yukseklik):
    sayfa = sayfa_ac(genislik, yukseklik, hareketsiz=True)
    sorunlar = {}
    for tur, kayit, _, adlar in kayitlar:
        sayfa.locator(f'[data-anahtar="{tur}:{kayit}"]').dispatch_event("click")
        panel_acildi(sayfa)
        for ad in adlar:
            if engel := sayfa.evaluate(ENGELLER, ad):
                sorunlar[f"{kayit} {ad}"] = engel
    assert sorunlar == {}


@pytest.mark.parametrize("yol, adlar", [
    ("Y08", ["Hizan", "Dereboyu"]), ("Y11", ["Hizan", "Yaylakonak"]), ("Y04", ["Bitlis Merkez", "Hizan"])])
@pytest.mark.parametrize("genislik, yukseklik", [(1280, 720), (1366, 800)])
def test_sayfa_yeni_acilmisken_secilen_guney_yollari_gorunur(sayfa_ac, genislik, yukseklik, yol, adlar):
    """Bildirilen hata: Hizan, renk göstergesinin arkasında yarım kalıyordu."""
    sayfa = sayfa_ac(genislik, yukseklik)
    sayfa.click("[data-sekme=yollar]")
    sayfa.click(f'[data-anahtar="yol:{yol}"]')
    panel_acildi(sayfa)
    gorunmeli(sayfa, *adlar)


# ---------- telefon ----------

@pytest.mark.parametrize("genislik, yukseklik", TELEFON)
def test_telefonda_haritadan_secilen_her_kayit_panelin_ustunde_kalir(sayfa_ac, kayitlar, genislik, yukseklik):
    sayfa = sayfa_ac(genislik, yukseklik, hareketsiz=True)
    sorunlar = {}
    for tur, kayit, sira, adlar in kayitlar:
        sayfa.evaluate("() => { Detay.kapat(); scrollTo(0, 0); }")
        ogeler = "#harita .isaret" if tur == "yer" else "#harita path.leaflet-interactive"
        hedef = sayfa.locator(f'{ogeler}[title="{adlar[0]}"]' if tur == "yer" else ogeler)
        (hedef if tur == "yer" else hedef.nth(sira)).dispatch_event("click")
        panel_acildi(sayfa)
        for ad in adlar:
            if engel := sayfa.evaluate(ENGELLER, ad):
                sorunlar[f"{kayit} {ad}"] = engel
    assert sorunlar == {}


def test_telefonda_isarete_dokununca_gorunur_kalir_kapaninca_odak_doner(sayfa_ac):
    sayfa = sayfa_ac(390, 844)
    isaret = sayfa.locator("#harita .isaret[title=Hizan]")
    isaret.click()
    panel_acildi(sayfa)
    gorunmeli(sayfa, "Hizan")
    # Panelden komşuya geçilince o da görünür.
    sayfa.locator("#detay .satir", has_text="Dereboyu").last.click()
    expect(sayfa.locator("#detay h2")).to_have_text("Dereboyu")
    gorunmeli(sayfa, "Dereboyu")
    sayfa.click("#detay .kapat")
    expect(isaret).to_be_focused()


@pytest.mark.parametrize("genislik, yukseklik", [(390, 844), (1280, 720)], ids=["telefon", "masaustu"])
def test_haritadan_secilen_kapaninca_harita_eski_yerine_doner(sayfa_ac, genislik, yukseklik):
    sayfa = sayfa_ac(genislik, yukseklik)
    once = sayfa.evaluate(HARITADAKI_YERLER)
    for _ in range(3):  # üst üste seçimlerde kayma birikmemeli
        sayfa.locator("#harita .isaret[title=Hizan]").click()
        panel_acildi(sayfa)
        gorunmeli(sayfa, "Hizan")
        sayfa.locator("#detay .satir", has_text="Bitlis Merkez yolu").click()  # panelden uzun bir yola geç
        expect(sayfa.locator("#detay h2")).to_have_text("Bitlis Merkez – Hizan")
        gorunmeli(sayfa, "Bitlis Merkez", "Hizan")
        sayfa.click("#detay .kapat")
        harita_durdu(sayfa)
    assert sayfa.evaluate(HARITADAKI_YERLER) == once


def test_listeden_secilen_kapaninca_haritada_kalir(sayfa):
    """Başka yere yakınlaşmışken listeden seçilen yer, panel kapanınca da haritada durur."""
    for _ in range(2):
        sayfa.get_by_role("button", name="Yakınlaştır").click()
        harita_durdu(sayfa)
    sayfa.click('[data-anahtar="yer:HIZ"]')
    panel_acildi(sayfa)
    gorunmeli(sayfa, "Hizan")
    sayfa.click("#detay .kapat")
    gorunmeli(sayfa, "Hizan")


def test_panel_acikken_kullanici_yakinlastirdiysa_harita_geri_donmez(sayfa):
    sayfa.locator("#harita .isaret[title=Hizan]").click()
    panel_acildi(sayfa)
    harita_durdu(sayfa)
    sayfa.get_by_role("button", name="Yakınlaştır").click()
    harita_durdu(sayfa)
    uzaklik = sayfa.evaluate(UZAKLIK)
    sayfa.click("#detay .kapat")
    harita_durdu(sayfa)
    assert abs(sayfa.evaluate(UZAKLIK) - uzaklik) < 1


def test_telefonda_listeden_secince_sayfa_yerinden_oynamaz(sayfa_ac):
    sayfa = sayfa_ac(390, 844)
    satir = sayfa.locator('[data-anahtar="yer:HIZ"]')
    satir.scroll_into_view_if_needed()
    sayfa.evaluate("scrollBy(0, 500)")
    once = sayfa.evaluate("scrollY")
    satir.dispatch_event("click")
    panel_acildi(sayfa)
    harita_durdu(sayfa)
    assert sayfa.evaluate("scrollY") == once


@pytest.mark.parametrize("genislik, yukseklik", TELEFON)
def test_telefonda_listeden_secilene_haritaya_kaydirinca_ulasilir(sayfa_ac, genislik, yukseklik):
    """Panel açıkken haritaya dönülünce, en güneydeki yerleşim de panelin arkasında kalmaz."""
    sayfa = sayfa_ac(genislik, yukseklik)
    sayfa.evaluate("scrollTo(0, document.body.scrollHeight)")
    sayfa.locator('[data-anahtar="yer:HIZ"]').dispatch_event("click")
    panel_acildi(sayfa)
    sayfa.evaluate("document.querySelector('#harita-alani').scrollIntoView()")
    gorunmeli(sayfa, "Hizan")


# ---------- haritanın kendi davranışı ----------

def test_zaten_gorunen_secimde_harita_kimildamaz(sayfa):
    konum = "document.querySelector('#harita .leaflet-map-pane').style.transform"
    sayfa.click('[data-anahtar="yer:TAT"]')
    panel_acildi(sayfa)
    harita_durdu(sayfa)
    once = sayfa.evaluate(konum)
    sayfa.click('[data-anahtar="yer:AHL"]')
    expect(sayfa.locator("#detay h2")).to_have_text("Ahlat")
    gorunmeli(sayfa, "Ahlat", "Tatvan")
    assert sayfa.evaluate(konum) == once


def test_yakinlastirilmisken_uzun_yol_secilince_iki_ucu_da_gorunur(sayfa):
    ilk = sayfa.evaluate(UZAKLIK)
    for _ in range(3):
        sayfa.get_by_role("button", name="Yakınlaştır").click()
        harita_durdu(sayfa)
    yakin = sayfa.evaluate(UZAKLIK)
    assert yakin > 5 * ilk
    sayfa.click("[data-sekme=yollar]")
    sayfa.click('[data-anahtar="yol:Y04"]')
    panel_acildi(sayfa)
    gorunmeli(sayfa, "Bitlis Merkez", "Hizan")
    uzak = sayfa.evaluate(UZAKLIK)
    assert uzak < yakin
    # Kısa yol seçilince harita kendiliğinden yakınlaşmaz.
    sayfa.click('[data-anahtar="yol:Y08"]')
    expect(sayfa.locator("#detay h2")).to_have_text("Hizan – Dereboyu")
    gorunmeli(sayfa, "Hizan", "Dereboyu")
    assert sayfa.evaluate(UZAKLIK) <= uzak + 1


def test_yakinlastirma_animasyonu_surerken_secilen_kayit_da_gorunur(sayfa):
    for _ in range(3):
        sayfa.get_by_role("button", name="Yakınlaştır").click()
        harita_durdu(sayfa)
    sayfa.evaluate("""() => new Promise((bitti) => {
        document.querySelector('[data-anahtar="yol:Y04"]').click();  // harita uzaklaşmaya başlar
        setTimeout(() => { document.querySelector('[data-anahtar="yer:ADC"]').click(); bitti(); }, 100);
    })""")
    expect(sayfa.locator("#detay h2")).to_have_text("Adilcevaz")
    sayfa.wait_for_timeout(400)
    gorunmeli(sayfa, "Adilcevaz")


def test_pencere_boyutu_degisince_secim_gorunur_kalir(sayfa):
    sayfa.click('[data-anahtar="yer:HIZ"]')
    panel_acildi(sayfa)
    for genislik, yukseklik in ((1000, 560), (1600, 900), (390, 844)):
        sayfa.set_viewport_size({"width": genislik, "height": yukseklik})
        sayfa.wait_for_function("(g) => innerWidth === g && document.documentElement.classList.contains('dar') === (g <= 1000)", arg=genislik)
        sayfa.evaluate("document.querySelector('#harita-alani').scrollIntoView()")
        sayfa.wait_for_timeout(150)
        gorunmeli(sayfa, "Hizan")


def test_dar_pencere_buyutulunce_harita_genis_duzene_gecer(sayfa_ac):
    """Küçük pencerede açılıp büyütülen sayfa, baştan geniş açılmış gibi görünür: ilçe adları ve sığdırma."""
    beklenen = sayfa_ac(1366, 768).evaluate(HARITADAKI_YERLER)
    sayfa = sayfa_ac(600, 700)
    assert sayfa.locator("#harita .leaflet-tooltip").count() == 0
    sayfa.set_viewport_size({"width": 1366, "height": 768})
    expect(sayfa.locator("#harita .leaflet-tooltip")).to_have_count(7)
    harita_durdu(sayfa)
    fark = [abs(a - b) for (_, *yeni), (_, *eski) in zip(sayfa.evaluate(HARITADAKI_YERLER), beklenen) for a, b in zip(yeni, eski)]
    assert max(fark) <= 12


def test_metinsel_haritada_secilen_gorsel_haritaya_gecince_gorunur(sayfa):
    sayfa.click("[data-gorunum=metin]")
    sayfa.click('[data-anahtar="yer:HIZ"]')
    panel_acildi(sayfa)
    sayfa.click("[data-gorunum=gorsel]")
    sayfa.wait_for_timeout(150)
    gorunmeli(sayfa, "Hizan")


def test_kullanici_haritayi_tasidiysa_harita_geri_sicramaz(sayfa):
    sayfa.click('[data-anahtar="yer:HIZ"]')
    panel_acildi(sayfa)
    harita_durdu(sayfa)
    kutu = sayfa.locator("#harita").bounding_box()
    x, y = kutu["x"] + kutu["width"] / 2, kutu["y"] + 60
    sayfa.mouse.move(x, y)
    sayfa.mouse.down()
    sayfa.mouse.move(x, y + 330, steps=8)
    sayfa.mouse.up()
    harita_durdu(sayfa)
    assert sayfa.evaluate(ENGELLER, "Hizan")  # kullanıcı Hizan'ı görünmeyecek yere taşıdı
    sayfa.set_viewport_size({"width": 1366, "height": 740})
    sayfa.wait_for_timeout(200)
    harita_durdu(sayfa)
    assert sayfa.evaluate(ENGELLER, "Hizan")  # kullanıcının seçtiği görünüm korunur
