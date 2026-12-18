"""Sesli mod: görme engelli kullanıcının ekrana bakmadan kullanımı (okuma ve sesli komut)."""
import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="requirements-arayuz-test.txt kurulu değil")
expect = sync_api.expect

# Tarayıcının konuşma tanıma özelliğinin yerine geçer: test sahteTanima.soyle("...") ile komut verir.
SAHTE_TANIMA = """
window.sahteTanima = { baslatilan: 0, etkin: null,
  soyle(metin) { const s = [{ transcript: metin }]; s.isFinal = true; this.etkin.onresult({ results: [s] }); } };
window.SpeechRecognition = function () {
  this.start = () => { sahteTanima.baslatilan++; sahteTanima.etkin = this; };
  this.abort = () => { if (sahteTanima.etkin === this) sahteTanima.etkin = null; };
};
"""


def okunan(sayfa):
    return sayfa.evaluate("sahteSes.okunan")


def sesli_modu_ac(sayfa):
    sayfa.keyboard.press("Alt+Shift+S")
    expect(sayfa.locator("#sesli-mod")).to_have_attribute("aria-pressed", "true")


def test_dugme_klavyeyle_ve_kisayolla_acilip_kapanir(sayfa):
    dugme = sayfa.get_by_role("button", name="Sesli mod")
    expect(dugme).to_have_attribute("aria-pressed", "false")
    dugme.focus()
    sayfa.keyboard.press("Enter")
    expect(dugme).to_have_attribute("aria-pressed", "true")
    assert okunan(sayfa)[0].startswith("Sesli mod açık.")
    expect(sayfa.locator("#duyuru")).to_contain_text("Sesli mod açık.")

    sayfa.keyboard.press("Alt+Shift+S")
    expect(dugme).to_have_attribute("aria-pressed", "false")
    assert okunan(sayfa)[-1] == "Sesli mod kapalı."


def test_tercih_saklanir_ve_acilista_sessiz_gelir(sayfa_ac):
    sayfa = sayfa_ac(hazirlik=SAHTE_TANIMA)
    sesli_modu_ac(sayfa)
    sayfa.reload()
    sayfa.locator("#yerlesim-liste .satir").first.wait_for()
    expect(sayfa.locator("#sesli-mod")).to_have_attribute("aria-pressed", "true")
    assert okunan(sayfa) == []  # sayfa açılır açılmaz konuşmaz


def test_acikken_acilan_ayrinti_kendiliginden_okunur(sayfa):
    sayfa.click('[data-anahtar="yer:TAT"]')
    sayfa.locator("#detay .ses-denetim").wait_for()
    assert okunan(sayfa) == []  # sesli mod kapalıyken okuma düğmeyle başlar

    sesli_modu_ac(sayfa)
    sayfa.click('[data-anahtar="yer:AHL"]')
    expect(sayfa.locator("#detay h2")).to_contain_text("Ahlat")
    sayfa.wait_for_function("sahteSes.okunan.includes('Seçilen yerleşim: Ahlat.')")
    assert sayfa.evaluate("sahteSes.simdiki.text") == "Seçilen yerleşim: Ahlat."


def test_sesli_komutla_rota_bulunur_ve_okunur(sayfa_ac):
    sayfa = sayfa_ac(hazirlik=SAHTE_TANIMA)
    sesli_modu_ac(sayfa)
    assert sayfa.evaluate("sahteTanima.baslatilan") == 1
    sayfa.evaluate("sahteSes.bitir()")  # karşılama cümlesi bitsin, okuma sürüyor

    sayfa.evaluate("sahteTanima.soyle('Tatvan için hastane')")  # okuma sürerken yalnızca susturma geçerli
    expect(sayfa.locator("#sesli-mod-durum")).to_contain_text("Tatvan için hastane")
    assert not sayfa.locator("#rota-sonuc .ses-denetim").count()

    sayfa.evaluate("sahteTanima.soyle('dur')")
    assert sayfa.evaluate("sahteSes.simdiki") is None

    sayfa.evaluate("sahteTanima.soyle('Rota Tatvan')")
    sayfa.locator("#rota-sonuc .ses-denetim").wait_for()
    sayfa.wait_for_function("sahteSes.simdiki && sahteSes.simdiki.text.startsWith('Başlangıç: Tatvan.')")
    expect(sayfa.locator("[data-sekme=rota]")).to_have_attribute("aria-pressed", "true")


def test_bilinmeyen_komut_ve_yardim_sesli_yanitlanir(sayfa_ac):
    sayfa = sayfa_ac(hazirlik=SAHTE_TANIMA)
    sesli_modu_ac(sayfa)
    sayfa.evaluate("sahteTanima.soyle('dur')")
    sayfa.evaluate("sahteTanima.soyle('merhaba')")
    assert okunan(sayfa)[-1] == "Komut anlaşılamadı. Komutları duymak için yardım deyin."
    sayfa.evaluate("sahteSes.bitir()")
    sayfa.evaluate("sahteTanima.soyle('yardım')")
    assert okunan(sayfa)[-1] == "Sesli komutlar:"

    sayfa.evaluate("sahteTanima.soyle('dur')")
    sayfa.evaluate("sahteTanima.soyle('sesli modu kapat')")
    expect(sayfa.locator("#sesli-mod")).to_have_attribute("aria-pressed", "false")
    assert sayfa.evaluate("sahteTanima.etkin") is None


def test_menudeki_aciklama_gormeden_kullanimi_anlatir(sayfa):
    sayfa.click("#erisim-dugme")
    expect(sayfa.locator("#ses-aciklama")).to_contain_text("Sesli mod")
