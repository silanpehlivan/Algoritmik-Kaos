"""Detay panelindeki hava durumu ve S1 (hastaneye ulaşamayan köyler) paneli.

Değerler gerçek /api/hava ve /api/analiz yanıtlarıyla karşılaştırılır. S1 listesi yalnızca testin
geçici veritabanına uygulanır.
"""
import json
from urllib.parse import quote

import pytest

from app.seed import ROOT

sync_api = pytest.importorskip("playwright.sync_api", reason="requirements-arayuz-test.txt kurulu değil")
expect = sync_api.expect

S1 = json.loads((ROOT / "data/S1_kapatma_listesi.json").read_text(encoding="utf-8"))


def saat_sec(sayfa, saat):
    sayfa.select_option("#saat", saat)
    expect(sayfa.locator("#ozet")).to_contain_text(f"{saat}:00")


def hava_bolumu(sayfa):
    return sayfa.locator("#detay div", has=sayfa.locator("h3", has_text="Hava durumu")).last


def hava_dogru(sayfa, sunucu, ilce, saat):
    (api,) = sunucu.al(f"/hava?ilce={quote(ilce)}&saat={saat}")
    bolum = hava_bolumu(sayfa)
    expect(bolum).to_contain_text(f"15 Ocak 2027 {saat}:00")
    expect(bolum.locator("h3")).to_have_text(f"Hava durumu, {ilce} ilçesi")
    assert bolum.locator("dd").all_inner_texts() == [
        f"{api['kar_cm']} cm", f"{api['ruzgar_kmh']} km/sa", f"{api['sicaklik_c']} °C"]


# ---------- hava ----------

def test_yerlesim_havasi_secili_saati_izler(sayfa, sunucu):
    sayfa.click('[data-anahtar="yer:HIZ"]')
    hava_dogru(sayfa, sunucu, "Hizan", "07")
    for saat in ("05", "23", "00"):
        saat_sec(sayfa, saat)
        hava_dogru(sayfa, sunucu, "Hizan", saat)


def test_yol_havasi_yolun_hava_bolgesinden_gelir(sayfa, sunucu):
    yol = next(y for y in sunucu.al("/yollar") if y["id"] == "Y29")
    sayfa.click("[data-sekme=yollar]")
    sayfa.click('[data-anahtar="yol:Y29"]')
    hava_dogru(sayfa, sunucu, yol["hava_bolgesi"], "07")
    saat_sec(sayfa, "03")
    hava_dogru(sayfa, sunucu, yol["hava_bolgesi"], "03")


def test_panel_yuklenirken_saat_degisirse_hava_da_yeni_saate_gecer(sayfa, sunucu):
    bekleyen = []
    sayfa.route("**/api/hava?*saat=07", lambda rota: bekleyen.append(rota))
    sayfa.click('[data-anahtar="yer:HIZ"]')
    while not bekleyen:
        sayfa.wait_for_timeout(20)
    saat_sec(sayfa, "03")
    bekleyen[0].continue_()
    hava_dogru(sayfa, sunucu, "Hizan", "03")


def test_hava_alinamazsa_soylenir_deger_uydurulmaz(sayfa):
    sayfa.route("**/api/hava?*", lambda rota: rota.abort())
    sayfa.click('[data-anahtar="yer:HIZ"]')
    expect(hava_bolumu(sayfa)).to_contain_text("Hava bilgisi alınamadı.")
    expect(hava_bolumu(sayfa).locator("dd")).to_have_count(0)
    expect(sayfa.locator("#detay")).to_contain_text("Bağlı yollar (3)")  # panelin geri kalanı çalışır


def test_hava_metinsel_haritada_da_yazar(sayfa, sunucu):
    (api,) = sunucu.al("/hava?ilce=Hizan&saat=07")
    sayfa.click("[data-gorunum=metin]")
    sayfa.click('[data-anahtar="metin:HIZ"]')
    expect(sayfa.locator("#metin-secilen")).to_contain_text(
        f"Hava, saat 07:00: kar kalınlığı {api['kar_cm']} santimetre, rüzgâr saatte {api['ruzgar_kmh']} kilometre")


# ---------- S1 ----------

def test_s1_paneli_ulasamayan_koyleri_listeler(sayfa, sunucu, arka_plan_yenilemesi):
    sayfa.click("[data-sekme=rota]")
    panel = sayfa.locator("#s1")
    assert sunucu.al("/analiz/hastaneye-ulasamayan-koyler")["koy_sayisi"] == 0
    expect(panel).to_have_text("Elle kapatılan yollar hiçbir köyün hastane yolunu kesmiyor.")

    sunucu.gonder("POST", "/kapatmalar", S1)
    arka_plan_yenilemesi(sayfa)
    rapor = sunucu.al("/analiz/hastaneye-ulasamayan-koyler")
    assert ([k["id"] for k in rapor["koyler"]], rapor["toplam_nufus"]) == (["K03", "K04", "K05", "K08"], 915)
    expect(panel).to_contain_text("4 köy, toplam 915 kişi")
    expect(panel.locator(".satir")).to_contain_text([k["ad"] for k in rapor["koyler"]])
    expect(panel.locator(".satir")).to_contain_text([f"{k['ilce']}, nüfus {k['nufus']}" for k in rapor["koyler"]])

    saat_sec(sayfa, "12")  # S1 sonucu saate bağlı değildir
    expect(panel).to_contain_text("4 köy, toplam 915 kişi")
    panel.locator(".satir", has_text="Dereboyu").click()
    expect(sayfa.locator("#detay h2")).to_have_text("Dereboyu")


def test_s1_yolu_acilinca_panel_guncellenir(sayfa, sunucu, arka_plan_yenilemesi):
    sunucu.gonder("POST", "/kapatmalar", S1)
    arka_plan_yenilemesi(sayfa)
    sayfa.click("[data-sekme=yollar]")
    sayfa.click('[data-anahtar="yol:Y08"]')  # Hizan – Dereboyu
    sayfa.select_option("#detay [name=yeni_durum]", "acik")
    sayfa.fill("#detay [name=degistiren]", "Merve")
    sayfa.fill("#detay [name=gerekce]", "Yol açıldı")
    sayfa.click("#detay .birincil")
    expect(sayfa.locator("#detay .kayit").first).to_contain_text("Yol açıldı")
    rapor = sunucu.al("/analiz/hastaneye-ulasamayan-koyler")
    assert rapor["koy_sayisi"] < 4
    sayfa.click("[data-sekme=rota]")
    expect(sayfa.locator("#s1")).not_to_contain_text("Dereboyu")


def test_s1_hatasi_tekrar_denenir(sayfa, sunucu, arka_plan_yenilemesi):
    sayfa.click("[data-sekme=rota]")
    sayfa.route("**/api/analiz/**", lambda rota: rota.abort())
    sunucu.gonder("POST", "/kapatmalar", S1)
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator("#s1 [role=alert]")).to_contain_text("Sunucuya ulaşılamadı.")
    sayfa.unroute("**/api/analiz/**")
    sayfa.locator("#s1").get_by_role("button", name="Tekrar dene").click()
    expect(sayfa.locator("#s1")).to_contain_text("4 köy, toplam 915 kişi")
