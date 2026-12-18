"""Tema (açık / koyu / sistem), özet kartları ve tam ekran harita.

Tema yalnızca <html>'deki data-tema niteliğini değiştirir; seçili saat, hesaplanan rota ve
haritanın konumu tema değişince olduğu gibi kalmalıdır.
"""
import re
from collections import Counter

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="requirements-arayuz-test.txt kurulu değil")
expect = sync_api.expect

KOYU_ZEMIN = "rgb(14, 26, 42)"   # koyu temada --buz
ACIK_ZEMIN = "rgb(230, 241, 250)"  # açık temada --buz


def tema(sayfa):
    return sayfa.evaluate("document.documentElement.dataset.tema")


def zemin(sayfa):
    return sayfa.evaluate("getComputedStyle(document.body).backgroundColor")


def tema_sec(sayfa, ad):
    sayfa.get_by_role("group", name="Tema").get_by_role("button", name=ad).click()


def test_koyu_tema_secilir_ve_yeniden_yuklemede_kalir(sayfa):
    expect(sayfa.locator("[data-tema-secim=sistem]")).to_have_attribute("aria-pressed", "true")
    assert (tema(sayfa), zemin(sayfa)) == ("acik", ACIK_ZEMIN)
    tema_sec(sayfa, "Koyu")
    assert (tema(sayfa), zemin(sayfa)) == ("koyu", KOYU_ZEMIN)
    expect(sayfa.locator("[data-tema-secim=koyu]")).to_have_attribute("aria-pressed", "true")
    expect(sayfa.locator("[data-tema-secim=sistem]")).to_have_attribute("aria-pressed", "false")
    sayfa.reload()
    sayfa.locator("#yerlesim-liste .satir").first.wait_for()
    assert (tema(sayfa), zemin(sayfa)) == ("koyu", KOYU_ZEMIN)
    assert sayfa.evaluate("localStorage.getItem('kis-kalkani-tema')") == "koyu"
    tema_sec(sayfa, "Açık")
    assert (tema(sayfa), zemin(sayfa)) == ("acik", ACIK_ZEMIN)


def test_sistem_temasi_isletim_sisteminin_tercihini_izler(sayfa):
    sayfa.emulate_media(color_scheme="dark")
    sayfa.wait_for_function("document.documentElement.dataset.tema === 'koyu'")
    sayfa.emulate_media(color_scheme="light")
    sayfa.wait_for_function("document.documentElement.dataset.tema === 'acik'")
    tema_sec(sayfa, "Açık")  # elle seçilen tema sistemi izlemez
    sayfa.emulate_media(color_scheme="dark")
    assert tema(sayfa) == "acik"


def durum(sayfa):
    return sayfa.evaluate("""() => ({
        saat: document.querySelector("#saat").value,
        rota: document.querySelector("#rota-sonuc").innerText,
        bant: document.querySelectorAll("#harita .rota-bant").length,
        konum: document.querySelector("#harita .leaflet-map-pane").style.transform,
        yollar: document.querySelectorAll("#harita .leaflet-overlay-pane path").length,
    })""")


def test_tema_degisince_saat_rota_ve_harita_yerinde_kalir(sayfa):
    sayfa.select_option("#saat", "10")
    expect(sayfa.locator("#ozet")).to_contain_text("10:00")
    sayfa.click("[data-sekme=rota]")
    sayfa.select_option("#rota-form [name=kaynak]", "K06")
    sayfa.check("#rota-form [value='4x4']")
    sayfa.click("text=En Yakın Hastaneyi Bul")
    expect(sayfa.locator("#rota-sonuc")).to_contain_text("Mutki")
    expect(sayfa.locator("#harita .rota-bant")).to_have_count(1)
    once = durum(sayfa)
    for ad in ("Koyu", "Açık", "Sistem", "Koyu"):
        tema_sec(sayfa, ad)
        assert durum(sayfa) == once, (ad, durum(sayfa), once)


def test_yuksek_kontrast_koyu_temada_da_gecerli(sayfa):
    tema_sec(sayfa, "Koyu")
    sayfa.click("#erisim-dugme")
    sayfa.check("#tercih-kontrast")
    assert zemin(sayfa) == "rgb(0, 0, 0)"  # yüksek kontrastın zemini, koyu temanınki değil
    sayfa.uncheck("#tercih-kontrast")
    assert zemin(sayfa) == KOYU_ZEMIN


def test_ozet_kartlari_api_ile_ayni_ve_saatle_guncellenir(sayfa, sunucu):
    yerlesimler = sunucu.al("/yerlesimler")
    ozet = sayfa.locator("#ozet")
    expect(ozet).to_contain_text(f"{len(yerlesimler)} yerleşim")
    expect(ozet).to_contain_text(f"{sum(1 for y in yerlesimler if y['hastane'])} hastane")
    for saat in ("03", "10"):
        sayfa.select_option("#saat", saat)
        expect(ozet).to_contain_text(f"{saat}:00 itibarıyla")
        sayilar = Counter(y["durum"] for y in sunucu.al(f"/risk?saat={saat}"))
        for kod, ad in (("acik", "açık"), ("riskli", "riskli"), ("kapali", "kapalı")):
            # simge + sayı + durum; "\\D*" başka bir sayının (ör. 16) eşleşmesini önler
            expect(ozet.locator(f".ozet-durum.{kod}")).to_have_text(re.compile(rf"^\D*{sayilar[kod]} {ad}\s*$"))
    s1 = sunucu.al("/analiz/hastaneye-ulasamayan-koyler")
    kart = sayfa.locator("#ozet-s1")
    expect(kart).to_contain_text(f"{s1['koy_sayisi']} köy hastaneye ulaşamıyor")
    expect(kart).to_contain_text("S1, saatten bağımsız")


def test_tam_ekran_harita(sayfa):
    if not sayfa.evaluate("document.fullscreenEnabled"):
        pytest.skip("Bu tarayıcıda tam ekran kullanılamıyor")
    dugme = sayfa.get_by_role("button", name="Tam ekran")
    dugme.click()
    sayfa.wait_for_function("document.fullscreenElement?.id === 'ana'")
    expect(sayfa.locator("#tam-ekran")).to_have_attribute("aria-pressed", "true")
    expect(sayfa.locator("#listeler")).to_be_hidden()
    sayfa.get_by_role("button", name="Tam ekrandan çık").click()
    sayfa.wait_for_function("document.fullscreenElement === null")
    expect(sayfa.locator("#listeler")).to_be_visible()


def test_isi_haritasi_katmanlari_api_verisiyle_cizilir(sayfa, sunucu):
    isi, gosterge = sayfa.locator("#harita canvas.leaflet-heatmap-layer"), sayfa.locator("#isi-gosterge")
    yollar = sayfa.locator("#harita .leaflet-overlay-pane path").count()
    sayfa.select_option("#katman", "risk")
    expect(isi).to_have_count(1)
    skorlar = [y["skor"] for y in sunucu.al("/risk?saat=07")]
    expect(gosterge).to_contain_text(f"skorlar {min(skorlar)} ile {max(skorlar)} arasında")
    assert sayfa.locator("#harita .leaflet-overlay-pane path").count() == yollar  # yollar görünür kalır
    sayfa.select_option("#saat", "03")  # saat değişince güncellenir
    skorlar = [y["skor"] for y in sunucu.al("/risk?saat=03")]
    expect(gosterge).to_contain_text(f"03:00")
    expect(gosterge).to_contain_text(f"skorlar {min(skorlar)} ile {max(skorlar)} arasında")
    for katman, birim in (("kar", "cm"), ("sicaklik", "°C"), ("ruzgar", "km/sa")):
        sayfa.select_option("#katman", katman)
        expect(gosterge).to_contain_text(birim)
        expect(gosterge).to_contain_text("Tahmini görselleştirme")
        expect(isi).to_have_count(1)
    sayfa.select_option("#katman", "yol")
    expect(isi).to_have_count(0)
    expect(gosterge).to_be_hidden()
