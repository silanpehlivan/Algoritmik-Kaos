"""Saat seçici (2.4) erişilebilir arayüzle birlikte: metinsel harita, sesli okuma, duyurular ve açık form."""
import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="requirements-arayuz-test.txt kurulu değil")
expect = sync_api.expect

DURUM = {"acik": "açık", "riskli": "riskli", "kapali": "kapalı"}


def saat_sec(sayfa, saat):
    sayfa.select_option("#saat", saat)
    expect(sayfa.locator("#ozet")).to_contain_text(f"{saat}:00")


def test_metinsel_harita_secilen_saati_gosterir(sayfa, sunucu):
    sayfa.click("[data-gorunum=metin]")
    sayfa.click('[data-anahtar="metin:HIZ"]')
    bagli = sunucu.al("/yerlesimler/HIZ")["bagli_yollar"]
    for saat in ("03", "12"):
        saat_sec(sayfa, saat)  # saat seçici metinsel görünümde de ekranda
        risk = {y["id"]: y["durum"] for y in sunucu.al(f"/risk?saat={saat}")}
        expect(sayfa.locator("#metin-yol-baslik")).to_have_text(f"Yolların durumu, saat {saat}:00")
        for durum in DURUM:
            expect(sayfa.locator("#metin-yollar")).to_contain_text(
                f"{DURUM[durum].capitalize()} yollar ({list(risk.values()).count(durum)})")
        secilen = sayfa.locator("#metin-secilen")
        expect(secilen).to_contain_text(f"Bağlı yollar ({len(bagli)}), saat {saat}:00")
        for y in bagli:
            expect(secilen).to_contain_text(f"{y['komsu_ad']}: {y['uzunluk_km']:g} kilometre, {y['tip']}, {DURUM[risk[y['id']]]}.")


def test_sesli_okuma_secilen_saatin_riskini_okur(sayfa, sunucu):
    saat_sec(sayfa, "03")
    sayfa.click("[data-sekme=yollar]")
    sayfa.click('[data-anahtar="yol:Y29"]')
    sayfa.get_by_role("button", name="Bilgileri Sesli Oku").click()
    while sayfa.evaluate("sahteSes.simdiki !== null"):
        sayfa.evaluate("sahteSes.bitir()")
        sayfa.wait_for_timeout(5)
    metin = sayfa.evaluate("sahteSes.okunan")
    y = sunucu.al("/risk/Y29?saat=03")
    assert "Saat 03:00 durumu: Kapalı." in metin
    assert f"Risk skoru: {y['skor']}. Hesaplanan durum: Kapalı. Manuel durum: Açık." in metin
    assert any(f"Sıcaklık eksi {abs(y['hava']['sicaklik_c'])} derece" in c for c in metin)


def test_saat_degisimi_kisa_duyurulur(sayfa, sunucu):
    sayfa.get_by_role("button", name="Sonraki saat").click()
    durumlar = [y["durum"] for y in sunucu.al("/risk?saat=08")]
    expect(sayfa.locator("#duyuru")).to_have_text(
        f"Saat 08:00. {durumlar.count('acik')} açık, {durumlar.count('riskli')} riskli, {durumlar.count('kapali')} kapalı yol.")


def test_saat_degisince_form_baskasi_degistirdi_demez(sayfa, sunucu, arka_plan_yenilemesi):
    """Saatle değişen hesaplanan durumdur; formun uyarısı yalnızca manuel durum değişince çıkar."""
    sayfa.click("[data-sekme=yollar]")
    sayfa.click('[data-anahtar="yol:Y29"]')
    expect(sayfa.locator("#detay > .rozet")).not_to_contain_text("Kapalı")
    sayfa.select_option("#detay [name=yeni_durum]", "kapali")
    saat_sec(sayfa, "03")
    expect(sayfa.locator("#detay > .rozet")).to_contain_text("Kapalı")
    expect(sayfa.locator("#detay form .uyari-kutusu")).to_be_hidden()
    expect(sayfa.locator("#detay [name=yeni_durum]")).to_have_value("kapali")

    sunucu.durum_degistir("Y29", "kapali")
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator("#detay form .uyari-kutusu")).to_contain_text("manuel durumu az önce Kapalı")
    expect(sayfa.locator("#detay form")).to_contain_text("Şu anki manuel durum: Kapalı")
    expect(sayfa.locator("#detay [name=yeni_durum]")).to_have_value("")
