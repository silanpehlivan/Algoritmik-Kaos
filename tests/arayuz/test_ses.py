"""Türkçe sesli okuma: denetimler, ses bulunmayan cihazlar ve okuma sürerken veri yenilenmesi."""
import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="requirements-arayuz-test.txt kurulu değil")
expect = sync_api.expect

OKU = "Bilgileri Sesli Oku"
YENIDEN = "Güncel Bilgileri Dinle"


def okunan(sayfa):
    return sayfa.evaluate("sahteSes.okunan")


def cumle_bitir(sayfa, kez=1):
    for _ in range(kez):
        sayfa.evaluate("sahteSes.bitir()")


def tatvani_ac(sayfa, gorunum="panel"):
    """Tatvan'ın ayrıntısını detay panelinde ya da metinsel haritada açar, kutusunu döndürür."""
    if gorunum == "panel":
        sayfa.click('[data-anahtar="yer:TAT"]')
        kutu = sayfa.locator("#detay")
    else:
        sayfa.click("[data-gorunum=metin]")
        sayfa.click('[data-anahtar="metin:TAT"]')
        kutu = sayfa.locator("#metin-secilen")
    kutu.locator(".ses-denetim").wait_for()
    return kutu


def test_kendiliginden_baslamaz_istenince_bastan_sona_okur(sayfa, sunucu):
    kutu = tatvani_ac(sayfa)
    assert okunan(sayfa) == []

    kutu.get_by_role("button", name=OKU).click()
    while sayfa.evaluate("sahteSes.simdiki !== null"):
        cumle_bitir(sayfa)

    metin = okunan(sayfa)
    assert metin[0] == "Seçilen yerleşim: Tatvan."
    assert "Hastane: Var." in metin
    durum = {"acik": "açık", "riskli": "riskli", "kapali": "kapalı"}
    risk = {y["id"]: y["durum"] for y in sunucu.al("/risk?saat=07")}  # açılış saati
    for yol in sunucu.al("/yerlesimler/TAT")["bagli_yollar"]:
        assert f"{yol['komsu_ad']}: {yol['uzunluk_km']:g} kilometre, {yol['tip']}, {durum[risk[yol['id']]]}." in metin
    assert metin[-1].startswith("Komşu yerleşimler: ")
    assert set(sayfa.evaluate("sahteSes.diller")) == {"tr-TR"}
    expect(kutu.locator(".ses-denetim")).to_contain_text("Okuma tamamlandı.")


def test_duraklat_devam_durdur(sayfa):
    kutu = tatvani_ac(sayfa)
    kutu.get_by_role("button", name=OKU).click()
    cumle_bitir(sayfa, 2)
    kutu.get_by_role("button", name="Duraklat").click()
    assert sayfa.evaluate("sahteSes.simdiki") is None
    kutu.get_by_role("button", name="Devam et").click()
    metin = okunan(sayfa)
    assert metin[-1] == metin[-2] and len(metin) == 4  # yarım kalan cümle baştan okunur

    durdur = kutu.get_by_role("button", name="Durdur")
    durdur.focus()
    sayfa.keyboard.press("Enter")
    assert sayfa.evaluate("sahteSes.simdiki") is None
    expect(kutu.get_by_role("button", name=OKU)).to_be_focused()  # gizlenen düğmeyle odak kaybolmaz


def test_menuden_durdurulur(sayfa):
    kutu = tatvani_ac(sayfa)
    kutu.get_by_role("button", name=OKU).click()
    sayfa.click("#erisim-dugme")
    sayfa.click("#ses-durdur")
    assert sayfa.evaluate("sahteSes.simdiki") is None
    expect(kutu.locator(".ses-denetim")).to_contain_text("Okuma durduruldu.")


@pytest.mark.parametrize("gorunum", ["panel", "metin"])
def test_ilgisiz_yol_degisince_okuma_kesilmez(sayfa, sunucu, arka_plan_yenilemesi, gorunum):
    kutu = tatvani_ac(sayfa, gorunum)
    kutu.get_by_role("button", name=OKU).click()
    cumle_bitir(sayfa, 2)
    once = okunan(sayfa)

    sunucu.durum_degistir("Y17", "kapali")  # Mutki - Kayalıdere: Tatvan'a bağlı değil
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator("#duyuru")).to_contain_text("Mutki – Kayalıdere yolu artık kapalı.")

    assert sayfa.evaluate("sahteSes.kesilen") == 0
    assert okunan(sayfa) == once
    cumle_bitir(sayfa)
    assert okunan(sayfa)[-1] == "Hastane: Var."  # kaldığı yerden sürüyor
    expect(kutu.get_by_role("button", name=YENIDEN)).to_have_count(0)


@pytest.mark.parametrize("gorunum", ["panel", "metin"])
def test_okunan_bilgi_degisince_uyarir_ve_yeniden_dinletir(sayfa, sunucu, arka_plan_yenilemesi, gorunum):
    kutu = tatvani_ac(sayfa, gorunum)
    kutu.get_by_role("button", name=OKU).click()
    cumle_bitir(sayfa, 7)
    assert okunan(sayfa)[-1] == "Bitlis Merkez: 25 kilometre, asfalt, açık."

    sunucu.durum_degistir("Y21", "kapali")  # Tatvan - Gölkenarı: az önce "açık" diye okundu
    sunucu.durum_degistir("Y05", "riskli")  # Tatvan - Ahlat: henüz okunmadı
    arka_plan_yenilemesi(sayfa)

    # Ekranda: neyin değiştiği ve yeniden dinleme düğmesi.
    yeniden = kutu.get_by_role("button", name=YENIDEN)
    expect(yeniden).to_be_visible()
    expect(kutu.locator(".ses-denetim")).to_contain_text("Bilgi değişti: Gölkenarı: 9 kilometre, asfalt, kapalı.")

    # Seste: cümle yarıda kesilmez, hemen ardından değişiklik söylenir, gerisi güncel okunur.
    assert sayfa.evaluate("sahteSes.kesilen") == 0
    cumle_bitir(sayfa, 5)
    assert okunan(sayfa)[8:] == [
        "Dikkat, bilgi değişti.",
        "Gölkenarı: 9 kilometre, asfalt, kapalı.",
        "Ahlat: 40 kilometre, asfalt, riskli.",
        "Güroymak: 25 kilometre, asfalt, açık.",
        "Ahlat: 40 kilometre, asfalt, riskli.",
    ]

    yeniden.click()
    expect(kutu.get_by_role("button", name=OKU)).to_be_visible()
    assert okunan(sayfa)[-1] == "Seçilen yerleşim: Tatvan."
    cumle_bitir(sayfa, 6)
    assert okunan(sayfa)[-1] == "Gölkenarı: 9 kilometre, asfalt, kapalı."


def test_dinleme_bittikten_sonra_degisirse_ses_kendiliginden_baslamaz(sayfa, sunucu, arka_plan_yenilemesi):
    kutu = tatvani_ac(sayfa)
    kutu.get_by_role("button", name=OKU).click()
    while sayfa.evaluate("sahteSes.simdiki !== null"):
        cumle_bitir(sayfa)
    adet = len(okunan(sayfa))
    sunucu.durum_degistir("Y05", "kapali")
    arka_plan_yenilemesi(sayfa)
    expect(kutu.get_by_role("button", name=YENIDEN)).to_be_visible()
    assert len(okunan(sayfa)) == adet


def test_duraklatilmisken_degisirse_devamda_once_uyari_okunur(sayfa, sunucu, arka_plan_yenilemesi):
    kutu = tatvani_ac(sayfa)
    kutu.get_by_role("button", name=OKU).click()
    cumle_bitir(sayfa)
    kutu.get_by_role("button", name="Duraklat").click()
    sunucu.durum_degistir("Y05", "kapali")
    arka_plan_yenilemesi(sayfa)
    expect(kutu.locator(".ses-denetim")).to_contain_text("Bilgi değişti")
    assert sayfa.evaluate("sahteSes.simdiki") is None  # duraklatılmış okuma kendiliğinden sürmez
    kutu.get_by_role("button", name="Devam et").click()
    assert okunan(sayfa)[-1] == "Dikkat, bilgi değişti."


def test_panel_kapaninca_metinsel_haritadaki_okuma_surer(sayfa):
    kutu = tatvani_ac(sayfa, "metin")
    sayfa.click('[data-anahtar="yer:AHL"]')
    sayfa.locator("#detay dl").first.wait_for()
    kutu.get_by_role("button", name=OKU).click()
    sayfa.click("#detay .kapat")
    assert sayfa.evaluate("sahteSes.kesilen") == 0
    assert sayfa.evaluate("sahteSes.simdiki !== null")


def test_turkce_ses_yoksa_acik_uyari(sayfa_ac):
    sayfa = sayfa_ac(sesler=["en-US", "de-DE"])
    kutu = tatvani_ac(sayfa)
    uyari = kutu.get_by_text("Bu cihazda Türkçe ses yüklü değil.")
    expect(uyari).to_be_visible()
    expect(uyari).to_contain_text("Bilgilerin tamamı bu ekranda yazılı")
    sayfa.evaluate("sahteSes.sesEkle('tr-TR')")  # ses sonradan yüklenirse uyarı kalkar
    expect(uyari).to_be_hidden()


def test_turkce_ses_varsa_uyari_gorunmez(sayfa):
    kutu = tatvani_ac(sayfa)
    expect(kutu.get_by_text("Bu cihazda Türkçe ses yüklü değil.")).to_be_hidden()


def test_ses_hic_baslamazsa_haber_verir(sayfa_ac):
    sayfa = sayfa_ac(sesler=[])
    kutu = tatvani_ac(sayfa)
    sayfa.evaluate("sahteSes.bozuk = true")
    kutu.get_by_role("button", name=OKU).click()
    sayfa.clock.fast_forward(10_000)
    expect(kutu.locator(".ses-denetim")).to_contain_text("Ses çalınamadı. Bilgilerin tamamı bu ekranda yazılı.")
    expect(sayfa.locator("#duyuru")).to_contain_text("Ses çalınamadı.")


def test_hic_baslamadan_biten_cumle_okunmus_sayilmaz(sayfa):
    """Ses çalamayan tarayıcılar 'başladı' demeden 'bitti' diyor; 'Okuma tamamlandı' yazmamalı."""
    kutu = tatvani_ac(sayfa)
    sayfa.evaluate("sahteSes.bozuk = true")
    kutu.get_by_role("button", name=OKU).click()
    cumle_bitir(sayfa)
    expect(kutu.locator(".ses-denetim")).to_contain_text("Ses çalınamadı.")
    assert len(okunan(sayfa)) == 1


def test_sayfa_arka_plandayken_susan_okuma_kaldigi_yerden_surer(sayfa):
    """Telefonda ekran kapanınca tarayıcı okumayı keser; dönünce metnin kalanı atlanmamalı."""
    kutu = tatvani_ac(sayfa)
    kutu.get_by_role("button", name=OKU).click()
    sayfa.evaluate("""() => {
        window.gizli = sahteSes.bozuk = true;
        Object.defineProperty(document, "hidden", { get: () => window.gizli });
    }""")
    cumle_bitir(sayfa, 2)  # ilk cümle bitti, ikincisi hiç başlayamadı
    expect(kutu.locator(".ses-denetim")).to_contain_text("Sayfa arka plandayken okuma duraklatıldı.")
    sayfa.evaluate("window.gizli = sahteSes.bozuk = false")
    kutu.get_by_role("button", name="Devam et").click()
    assert okunan(sayfa)[-1] == okunan(sayfa)[-2] == "Tür: İlçe merkezi. İlçe: Tatvan."


def test_ses_destegi_olmayan_tarayicida_her_sey_calisir(sayfa_ac, sunucu, arka_plan_yenilemesi):
    sayfa = sayfa_ac(sesler=None)
    kutu = tatvani_ac(sayfa)
    expect(kutu).to_contain_text("Tarayıcınız sesli okumayı desteklemiyor.")
    expect(kutu).to_contain_text("Bağlı yollar (4)")
    sunucu.durum_degistir("Y05", "kapali")
    arka_plan_yenilemesi(sayfa)
    expect(kutu.locator(".satir", has_text="Ahlat yolu")).to_contain_text("Kapalı")
