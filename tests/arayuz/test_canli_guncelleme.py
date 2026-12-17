"""Başka bir yetkili yol durumunu değiştirince açık ekranlar güncellenir;
kullanıcının klavye odağı, yazmakta olduğu form ve kaydırma konumu yerinde kalır."""
import json
import re

import pytest

from app.kapatma import VARSAYILAN_DOSYA as S1_LISTESI

sync_api = pytest.importorskip("playwright.sync_api", reason="requirements-arayuz-test.txt kurulu değil")
expect = sync_api.expect


def yol_panelini_ac(sayfa, yol_id):
    sayfa.click("[data-sekme=yollar]")
    sayfa.click(f'[data-anahtar="yol:{yol_id}"]')
    sayfa.locator("#detay form").wait_for()


def yerlesim_panelini_ac(sayfa, yerlesim_id):
    sayfa.click(f'[data-anahtar="yer:{yerlesim_id}"]')
    sayfa.locator("#detay dl").first.wait_for()


def test_yol_paneli_durum_ve_gecmisi_gunceller(sayfa, sunucu, arka_plan_yenilemesi):
    yol_panelini_ac(sayfa, "Y05")
    expect(sayfa.locator("#detay > .rozet")).to_contain_text("Açık")
    expect(sayfa.locator("#detay")).to_contain_text("Henüz değişiklik yok.")

    sunucu.durum_degistir("Y05", "kapali", "Fırat", "Çığ düştü")
    arka_plan_yenilemesi(sayfa)

    expect(sayfa.locator("#detay > .rozet")).to_contain_text("Kapalı")
    expect(sayfa.locator("#detay .kayit")).to_contain_text("Açık → Kapalı: Çığ düştü")
    expect(sayfa.locator("#detay form")).to_contain_text("Bu yolun manuel durumu az önce Kapalı olarak değiştirildi.")


def test_yazilmakta_olan_form_ve_imlec_korunur(sayfa, sunucu, arka_plan_yenilemesi):
    yol_panelini_ac(sayfa, "Y05")
    sayfa.select_option("#detay [name=yeni_durum]", "kapali")
    sayfa.fill("#detay [name=degistiren]", "Merve")
    sayfa.locator("#detay [name=gerekce]").press_sequentially("Tipi nedeniyle")
    sayfa.evaluate("""() => {
        const alan = document.activeElement;
        alan.setSelectionRange(4, 4);
        window.yazilanAlan = alan;
    }""")

    sunucu.durum_degistir("Y05", "riskli")
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator("#detay > .rozet")).to_contain_text("Riskli")

    # Aynı kutu, aynı imleç: kullanıcı ara vermeden yazmaya devam eder.
    assert sayfa.evaluate("document.activeElement === window.yazilanAlan")
    sayfa.keyboard.type("!")
    expect(sayfa.locator("#detay [name=gerekce]")).to_have_value("Tipi! nedeniyle")
    expect(sayfa.locator("#detay [name=degistiren]")).to_have_value("Merve")
    expect(sayfa.locator("#detay [name=yeni_durum]")).to_have_value("kapali")

    sayfa.click("#detay .birincil")
    expect(sayfa.locator("#detay > .rozet")).to_contain_text("Kapalı")
    assert [(k["eski_durum"], k["yeni_durum"]) for k in sunucu.al("/yollar/Y05/gecmis")] == [
        ("acik", "riskli"), ("riskli", "kapali")]


def test_secilen_durum_gecersiz_kalirsa_yeniden_sorulur(sayfa, sunucu, arka_plan_yenilemesi):
    """Kullanıcı 'Kapalı' seçmişken başkası yolu kapatırsa seçim sessizce başka duruma kaymamalı."""
    yol_panelini_ac(sayfa, "Y05")
    sayfa.select_option("#detay [name=yeni_durum]", "kapali")
    sayfa.fill("#detay [name=degistiren]", "Merve")
    sayfa.fill("#detay [name=gerekce]", "Tipi")

    sunucu.durum_degistir("Y05", "kapali")
    arka_plan_yenilemesi(sayfa)

    secim = sayfa.locator("#detay [name=yeni_durum]")
    expect(secim).to_have_value("")
    expect(sayfa.locator("#detay form")).to_contain_text("Yeni durumu yeniden seçin.")
    expect(sayfa.locator("#detay [name=gerekce]")).to_have_value("Tipi")

    sayfa.click("#detay .birincil")  # seçim yapılmadan gönderilemez
    assert len(sunucu.al("/yollar/Y05/gecmis")) == 1
    secim.select_option("riskli")
    sayfa.click("#detay .birincil")
    expect(sayfa.locator("#detay > .rozet")).to_contain_text("Riskli")


def test_kendi_degisikliginde_baskasi_uyarisi_cikmaz(sayfa, arka_plan_yenilemesi):
    yol_panelini_ac(sayfa, "Y05")
    sayfa.select_option("#detay [name=yeni_durum]", "kapali")
    sayfa.fill("#detay [name=degistiren]", "Merve")
    sayfa.fill("#detay [name=gerekce]", "Tipi")
    sayfa.click("#detay .birincil")
    expect(sayfa.locator("#detay .kayit")).to_have_count(1)
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator("#detay")).not_to_contain_text("az önce")


def test_kendi_degisikligi_gonderilirken_araya_giren_yenileme_sasirtmaz(sayfa, sunucu, arka_plan_yenilemesi):
    """Sunucu değişikliği yazdı ama yanıtı yolda: bu sırada gelen yenileme 'başkası değiştirdi' dememeli."""
    yol_panelini_ac(sayfa, "Y05")
    sayfa.select_option("#detay [name=yeni_durum]", "kapali")
    sayfa.fill("#detay [name=degistiren]", "Merve")
    sayfa.fill("#detay [name=gerekce]", "Tipi")
    bekleyen = []
    sayfa.route(re.compile(r"/durum$"), lambda rota: bekleyen.append((rota, rota.fetch())))
    sayfa.click("#detay .birincil")
    while not bekleyen:
        sayfa.wait_for_timeout(20)
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator("#detay > .rozet")).to_contain_text("Kapalı")
    expect(sayfa.locator("#detay form .uyari-kutusu")).to_be_hidden()
    expect(sayfa.locator("#duyuru")).not_to_contain_text("yeniden seçin")

    rota, yanit = bekleyen[0]
    rota.fulfill(response=yanit)
    expect(sayfa.locator("#detay [name=gerekce]")).to_have_value("")  # kaydedildi, form yenilendi
    assert len(sunucu.al("/yollar/Y05/gecmis")) == 1


def test_yerlesim_paneli_guncellenir_odak_ve_kaydirma_kalir(sayfa, sunucu, arka_plan_yenilemesi):
    yerlesim_panelini_ac(sayfa, "TAT")
    satir = sayfa.locator("#detay .satir", has_text="Ahlat yolu")
    satir.focus()
    sayfa.evaluate("() => { window.odaktaki = document.activeElement; document.querySelector('#detay').scrollTop = 40; }")

    sunucu.durum_degistir("Y05", "kapali")
    arka_plan_yenilemesi(sayfa)

    expect(satir.locator(".rozet")).to_contain_text("Kapalı")
    assert sayfa.evaluate("document.activeElement === window.odaktaki")
    assert sayfa.evaluate("document.querySelector('#detay').scrollTop") == 40


def test_metinsel_harita_guncellenir_odak_kalir(sayfa, sunucu, arka_plan_yenilemesi):
    sayfa.click("[data-gorunum=metin]")
    sayfa.click('[data-anahtar="metin:TAT"]')
    satir = sayfa.locator('[data-anahtar="metin-yol:Y05"]')
    satir.focus()
    sayfa.evaluate("() => { window.odaktaki = document.activeElement; }")

    sunucu.durum_degistir("Y05", "kapali")
    arka_plan_yenilemesi(sayfa)

    expect(satir).to_contain_text("Ahlat: 40 kilometre, asfalt, kapalı.")
    assert sayfa.evaluate("document.activeElement === window.odaktaki")
    kapali = sum(y["durum"] == "kapali" for y in sunucu.al("/risk?saat=07"))
    expect(sayfa.locator("#metin-yollar")).to_contain_text(f"Kapalı yollar ({kapali})")


def test_gruptaki_odak_yol_baska_gruba_gecince_izlenir(sayfa, sunucu, arka_plan_yenilemesi):
    sayfa.click("[data-gorunum=metin]")
    sayfa.focus('[data-anahtar="metin-durum:Y05"]')
    sunucu.durum_degistir("Y05", "kapali")
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator('[data-anahtar="metin-durum:Y05"]')).to_contain_text("kapalı")
    expect(sayfa.locator('[data-anahtar="metin-durum:Y05"]')).to_be_focused()


def test_suzgece_uymayan_kayit_dusunce_odak_listede_kalir(sayfa, sunucu, arka_plan_yenilemesi):
    sayfa.click("[data-sekme=yollar]")
    sayfa.select_option("#yol-filtre [name=durum]", "acik")
    acik = len(sunucu.al("/risk?saat=07&durum=acik"))
    expect(sayfa.locator("#yol-liste .satir")).to_have_count(acik)
    sayfa.focus('[data-anahtar="yol:Y05"]')
    sunucu.durum_degistir("Y05", "kapali")
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator("#yol-liste .satir")).to_have_count(acik - 1)
    assert sayfa.evaluate("document.querySelector('#yol-liste').contains(document.activeElement)")


@pytest.mark.parametrize("gorunum", ["panel", "metin"])
def test_yenileme_basarisizsa_ekrandaki_bilgi_silinmez(sayfa, sunucu, arka_plan_yenilemesi, gorunum):
    if gorunum == "panel":
        yerlesim_panelini_ac(sayfa, "TAT")
        kutu = sayfa.locator("#detay")
    else:
        sayfa.click("[data-gorunum=metin]")
        sayfa.click('[data-anahtar="metin:TAT"]')
        kutu = sayfa.locator("#metin-secilen")
    expect(kutu).to_contain_text("Ahlat")
    onceki = kutu.inner_text()

    sayfa.route(re.compile(r"/api/yerlesimler/TAT$"), lambda rota: rota.abort())
    sunucu.durum_degistir("Y05", "kapali")
    with sayfa.expect_event("requestfailed"):
        arka_plan_yenilemesi(sayfa)
    sayfa.wait_for_timeout(100)
    assert kutu.inner_text() == onceki

    # Bağlantı dönünce, yollarda yeni bir değişiklik olmasa bile bilgi yakalanır.
    sayfa.unroute(re.compile(r"/api/yerlesimler/TAT$"))
    arka_plan_yenilemesi(sayfa)
    expect(kutu).to_contain_text(re.compile("kapalı", re.IGNORECASE))


def test_art_arda_duyurular_birbirini_silmez(sayfa, sunucu, arka_plan_yenilemesi):
    yol_panelini_ac(sayfa, "Y05")
    sayfa.select_option("#detay [name=yeni_durum]", "kapali")
    sunucu.durum_degistir("Y05", "kapali")
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator("#duyuru")).to_contain_text("Tatvan – Ahlat yolu artık kapalı.")
    expect(sayfa.locator("#duyuru")).to_contain_text("yeniden seçin")


def test_s1_toplu_kapatma_acik_ekranlara_yansir(sayfa, sunucu, arka_plan_yenilemesi):
    """AKOM listesi 7 yolu birden kapatır: ekran açıkken hepsi görünür, duyuru kısa kalır."""
    yol_panelini_ac(sayfa, "Y08")
    once = {y["id"] for y in sunucu.al("/risk?saat=07&durum=kapali")}
    sunucu.gonder("POST", "/kapatmalar", json.loads(S1_LISTESI.read_text(encoding="utf-8")))
    sonra = {y["id"] for y in sunucu.al("/risk?saat=07&durum=kapali")}
    arka_plan_yenilemesi(sayfa)

    expect(sayfa.locator("#ozet")).to_contain_text(f"{len(sonra)} kapalı")
    assert len(sonra - once) > 3  # listedekilerin bir kısmı 07:00'de hava yüzünden zaten kapalı
    expect(sayfa.locator("#duyuru")).to_contain_text(f"{len(sonra - once)} yolun durumu değişti.")
    expect(sayfa.locator("#detay > .rozet")).to_contain_text("Kapalı")
    expect(sayfa.locator("#detay .kayit")).to_contain_text("AKOM")
    sayfa.click("[data-gorunum=metin]")
    expect(sayfa.locator("#metin-yollar")).to_contain_text(f"Kapalı yollar ({len(sonra)})")


def test_sekmeye_donunce_beklemeden_yenilenir(sayfa, sunucu):
    yol_panelini_ac(sayfa, "Y05")
    sunucu.durum_degistir("Y05", "kapali")
    sayfa.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(sayfa.locator("#detay > .rozet")).to_contain_text("Kapalı")
