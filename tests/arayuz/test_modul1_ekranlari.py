"""Modül 1 ekranları (1.2 - 1.6): harita, listeler, süzgeçler, detay paneli, durum değiştirme."""
import base64
import re
from collections import Counter

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="requirements-arayuz-test.txt kurulu değil")
expect = sync_api.expect

RENK = {"acik": "#1f8a4c", "riskli": "#e07b00", "kapali": "#d02c2c"}
DURUM = {"acik": "açık", "riskli": "riskli", "kapali": "kapalı"}
KARO = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def cizgi_renkleri(sayfa):
    return sayfa.eval_on_selector_all(
        "#harita .leaflet-overlay-pane path:not(.leaflet-interactive)",
        "cizgiler => cizgiler.map((c) => c.getAttribute('stroke'))")


def isaret_konumlari(sayfa):
    """Haritadaki işaretler: ad -> ekrandaki orta nokta (x, y)"""
    return dict(sayfa.eval_on_selector_all("#harita .isaret", """isaretler => isaretler.map((i) => {
        const k = i.getBoundingClientRect();
        return [i.title, [k.x + k.width / 2, k.y + k.height / 2]];
    })"""))


# ---------- 1.4 harita ----------

def test_harita_gercek_veriyi_cizer(sayfa, sunucu):
    yollar = sunucu.al("/yollar")
    assert Counter(cizgi_renkleri(sayfa)) == Counter(RENK[y["durum"]] for y in yollar)
    assert len(yollar) == 30  # her çift yönlü yol bir kez
    assert sayfa.locator("#harita .isaret.merkez.hastane").count() == 7
    assert sayfa.locator("#harita .isaret.koy").count() == 16
    sayilar = [int(s) for s in sayfa.locator("#ozet strong").all_inner_texts()]
    durumlar = Counter(y["durum"] for y in yollar)
    assert sayilar == [30, durumlar["acik"], durumlar["riskli"], durumlar["kapali"]]


def test_isaretler_gercek_koordinatlara_gore_dizilir_ve_ekrana_sigar(sayfa, sunucu):
    yerler = sunucu.al("/yerlesimler")
    konum = isaret_konumlari(sayfa)
    kutu = sayfa.locator("#harita").bounding_box()
    for x, y in konum.values():
        assert kutu["x"] < x < kutu["x"] + kutu["width"] and kutu["y"] < y < kutu["y"] + kutu["height"]
    for a in yerler:
        for b in yerler:
            if a["lon"] - b["lon"] > 0.01:  # daha doğudaki daha sağda
                assert konum[a["ad"]][0] > konum[b["ad"]][0]
            if a["lat"] - b["lat"] > 0.01:  # daha kuzeydeki daha yukarıda
                assert konum[a["ad"]][1] < konum[b["ad"]][1]


@pytest.mark.parametrize("genislik, yukseklik", [(1366, 768), (1366, 900), (390, 844)])
def test_secilen_yerlesim_renk_gostergesinin_altinda_kalmaz(sayfa_ac, genislik, yukseklik):
    sayfa = sayfa_ac(genislik, yukseklik)
    sayfa.click('[data-anahtar="yer:HIZ"]')  # en güneydeki yerleşim; panel açılınca harita daralır
    sayfa.locator("#detay dl").wait_for()
    sayfa.wait_for_timeout(500)
    isaret = sayfa.locator("#harita .isaret[title=Hizan]").bounding_box()
    assert isaret["y"] + isaret["height"] <= sayfa.locator("#gosterge").bounding_box()["y"]


def test_yol_cizgisine_tiklayinca_detay_acilir(sayfa):
    orta = sayfa.evaluate("""() => {
        for (const c of document.querySelectorAll("#harita .leaflet-overlay-pane path.leaflet-interactive")) {
            const p = c.getPointAtLength(c.getTotalLength() / 2).matrixTransform(c.getScreenCTM());
            if (document.elementFromPoint(p.x, p.y) === c) return [p.x, p.y];
        }
    }""")
    sayfa.mouse.click(*orta)
    expect(sayfa.locator("#detay form")).to_be_visible()


# ---------- harita altlığı (OpenStreetMap) ----------

@pytest.mark.parametrize("genislik, yukseklik", [(1366, 768), (390, 844)], ids=["masaustu", "telefon"])
def test_altlik_gelmezse_harita_graf_olarak_calisir(sayfa_ac, genislik, yukseklik):
    sayfa = sayfa_ac(genislik, yukseklik)
    uyari = sayfa.locator("#altlik-uyari")
    expect(uyari).to_have_text(
        "Harita altlığı yüklenemedi: OpenStreetMap sunucusuna ulaşılamadı. Yerleşimler ve yollar kullanılabilir.")
    assert len(cizgi_renkleri(sayfa)) == 30
    # Uyarı haritayı örtmez; 23 yerleşim de görünür alanda ve renk göstergesinin üstünde kalır.
    harita = sayfa.locator("#harita").bounding_box()
    assert uyari.bounding_box()["y"] >= harita["y"] + harita["height"] - 1
    gosterge_ust = sayfa.locator("#gosterge").bounding_box()["y"]
    assert len(isaret_konumlari(sayfa)) == 23
    assert all(harita["y"] < y < gosterge_ust for _, y in isaret_konumlari(sayfa).values())

    sayfa.locator("#harita .isaret[title=Tatvan]").click()
    expect(sayfa.locator("#detay h2")).to_have_text("Tatvan")
    sayfa.click("#detay .kapat")
    sayfa.click("[data-gorunum=metin]")
    expect(uyari).to_be_hidden()


def test_altlik_gelirse_uyari_cikmaz_ve_site_kimligi_gonderilir(sayfa_ac, sunucu):
    istekler = []

    def karo_ver(rota):
        istekler.append(rota.request)
        rota.fulfill(content_type="image/png", body=KARO)

    sayfa = sayfa_ac(karolar=karo_ver)
    expect(sayfa.locator("#harita .leaflet-tile-loaded").first).to_be_attached()
    expect(sayfa.locator("#altlik-uyari")).to_be_hidden()
    # OpenStreetMap, Referer göndermeyen siteleri engelliyor (osm.wiki/Blocked).
    assert istekler and all(i.headers.get("referer") == sunucu.adres + "/" for i in istekler)


def test_baglanti_donunce_altlik_kendiliginden_gelir(sayfa_ac):
    sunucu_acik, adresler = [], []

    def karo(rota):
        adresler.append(rota.request.url)
        if sunucu_acik:
            rota.fulfill(content_type="image/png", body=KARO)
        else:
            rota.abort()

    sayfa = sayfa_ac(karolar=karo)
    sayfa.context.set_offline(True)
    sayfa.get_by_role("button", name="Uzaklaştır").click()
    expect(sayfa.locator("#altlik-uyari")).to_contain_text("internet bağlantısı yok")
    sunucu_acik.append(True)
    sayfa.context.set_offline(False)
    expect(sayfa.locator("#altlik-uyari")).to_be_hidden()
    assert all(re.search(r"/\d+/\d+/\d+\.png$", a) for a in adresler)  # kesirli yakınlıkta da tam sayı


# ---------- 1.2 ve 1.3 listeler ----------

@pytest.mark.parametrize("alan", ["rakim", "nufus"])
@pytest.mark.parametrize("yon", ["asc", "desc"])
def test_yerlesim_siralamasi(sayfa, sunucu, alan, yon):
    sayfa.select_option("#yerlesim-filtre [name=sirala]", alan)
    sayfa.select_option("#yerlesim-filtre [name=yon]", yon)
    beklenen = [y["ad"] for y in sunucu.al(f"/yerlesimler?sirala={alan}&yon={yon}")]
    expect(sayfa.locator("#yerlesim-liste .satir > span:first-child")).to_contain_text(beklenen)


def test_yerlesim_ilce_suzgeci(sayfa, sunucu):
    sayfa.select_option("#yerlesim-filtre [name=ilce]", "Tatvan")
    beklenen = [y["ad"] for y in sunucu.al("/yerlesimler?ilce=Tatvan")]
    expect(sayfa.locator("#yerlesim-liste .satir > span:first-child")).to_contain_text(beklenen)


@pytest.mark.parametrize("suzgec", [
    {"durum": "riskli"}, {"tip": "toprak"}, {"hava_bolgesi": "Hizan"}, {"durum": "acik", "tip": "asfalt"}])
def test_yol_suzgecleri(sayfa, sunucu, suzgec):
    sayfa.click("[data-sekme=yollar]")
    for alan, deger in suzgec.items():
        sayfa.select_option(f"#yol-filtre [name={alan}]", deger)
    beklenen = [y for y in sunucu.al("/yollar") if all(y[a] == d for a, d in suzgec.items())]
    assert 0 < len(beklenen) < 30
    expect(sayfa.locator("#yol-liste .satir")).to_have_count(len(beklenen))


# ---------- 1.5 durum değiştirme, 1.6 yerleşim detayı ----------

def test_yerlesim_detayi_api_ile_ayni_ve_komsuya_gecilir(sayfa, sunucu):
    sayfa.locator("#harita .isaret[title=Tatvan]").click()
    detay = sunucu.al("/yerlesimler/TAT")
    satirlar = sayfa.locator("#detay ul.liste")
    expect(satirlar.nth(0).locator(".satir")).to_contain_text([
        re.compile(f"{y['komsu_ad']} yolu.*{y['uzunluk_km']:g} km.*{DURUM[y['durum']]}", re.IGNORECASE | re.DOTALL)
        for y in detay["bagli_yollar"]])
    expect(satirlar.nth(1).locator(".satir")).to_contain_text([k["ad"] for k in detay["komsular"]])
    satirlar.nth(1).locator(".satir").first.click()
    expect(sayfa.locator("#detay h2")).to_have_text(detay["komsular"][0]["ad"])


def test_durum_degisince_harita_liste_ve_gecmis_guncellenir(sayfa, sunucu):
    sayfa.click("[data-sekme=yollar]")
    sayfa.click('[data-anahtar="yol:Y05"]')
    sayfa.select_option("#detay [name=yeni_durum]", "kapali")
    sayfa.fill("#detay [name=degistiren]", "Merve")
    sayfa.fill("#detay [name=gerekce]", "<img src=x onerror=alert(1)>")
    sayfa.click("#detay .birincil")

    expect(sayfa.locator("#detay .kayit")).to_contain_text("Açık → Kapalı: <img src=x onerror=alert(1)>")
    assert sayfa.locator("#detay .kayit img").count() == 0  # gerekçe yazı olarak kalır, çalışmaz
    expect(sayfa.locator('[data-anahtar="yol:Y05"] .rozet')).to_contain_text("Kapalı")
    expect(sayfa.locator("#ozet")).to_contain_text("2 kapalı")
    assert Counter(cizgi_renkleri(sayfa)) == Counter(RENK[y["durum"]] for y in sunucu.al("/yollar"))
    (kayit,) = sunucu.al("/yollar/Y05/gecmis")
    assert (kayit["eski_durum"], kayit["yeni_durum"], kayit["degistiren"]) == ("acik", "kapali", "Merve")


def test_sunucunun_reddettigi_form_hatayi_gosterir(sayfa, sunucu):
    sayfa.click("[data-sekme=yollar]")
    sayfa.click('[data-anahtar="yol:Y05"]')
    sayfa.fill("#detay [name=degistiren]", "Merve")
    sayfa.fill("#detay [name=gerekce]", "   ")  # yalnızca boşluk: sunucu 400 döner
    sayfa.click("#detay .birincil")
    expect(sayfa.locator("#detay form .hata")).to_have_text("Geçersiz istek")
    expect(sayfa.locator("#detay .birincil")).to_be_enabled()
    assert sunucu.al("/yollar/Y05/gecmis") == []


# ---------- hata durumları ----------

def test_sunucu_hatasinda_tekrar_denenebilir(sayfa):
    sayfa.route("**/api/**", lambda rota: rota.fulfill(status=500, body="x"))
    sayfa.reload()
    expect(sayfa.locator("#ozet")).to_contain_text("Sunucu hatası (500)")
    sayfa.unroute("**/api/**")
    sayfa.click("#ozet button")
    expect(sayfa.locator("#yerlesim-liste .satir")).to_have_count(23)


def test_geciken_eski_yanit_yeni_durumu_ezmez(sayfa, sunucu, arka_plan_yenilemesi):
    bekletilen = []

    def ilk_yaniti_beklet(rota):
        if bekletilen:
            rota.continue_()
        else:
            bekletilen.append((rota, rota.fetch()))

    sayfa.route(re.compile(r"/api/yollar$"), ilk_yaniti_beklet)
    with sayfa.expect_request(re.compile(r"/api/yollar$")):
        arka_plan_yenilemesi(sayfa)
    while not bekletilen:
        sayfa.wait_for_timeout(20)
    sunucu.durum_degistir("Y05", "kapali")
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator("#ozet")).to_contain_text("2 kapalı")

    rota, eski_yanit = bekletilen[0]
    rota.fulfill(response=eski_yanit)
    sayfa.wait_for_timeout(200)
    expect(sayfa.locator("#ozet")).to_contain_text("2 kapalı")
