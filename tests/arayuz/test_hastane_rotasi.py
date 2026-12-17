"""Hastane rotası ekranı: form, sonuç, haritadaki çizim, kendiliğinden yeniden hesaplama, metin ve ses.

Beklenen değerler test sunucusunun /api/rota yanıtından ve data/ornek_testler.json'dan okunur.
Yol durumu değişiklikleri yalnızca testin geçici veritabanında yapılır.
"""
import json
import re

import pytest

from app.seed import ROOT

sync_api = pytest.importorskip("playwright.sync_api", reason="requirements-arayuz-test.txt kurulu değil")
expect = sync_api.expect

ARAC = {"standart": "Standart araç", "4x4": "4x4 / Ambulans"}
DURUM = {"acik": "Açık", "riskli": "Riskli", "kapali": "Kapalı"}
BULUNAMADI = "Seçilen saat ve araç tipi için ulaşılabilir hastane bulunamadı."
ORNEKLER = [o for o in json.loads((ROOT / "data/ornek_testler.json").read_text(encoding="utf-8")) if "arac" in o]
S1 = json.loads((ROOT / "data/S1_kapatma_listesi.json").read_text(encoding="utf-8"))

# Çizili rota: bandın ve üstündeki uç / sıra yazılarının ekrandaki yeri.
CIZIM = """() => {
    const orta = (e) => { const k = e.getBoundingClientRect(); return [k.x + k.width / 2, k.y + k.height / 2]; };
    const pane = (ad) => document.querySelector(`#harita .leaflet-${ad}-pane`);
    return {
        bant: pane("rota").querySelectorAll("path").length,
        sira: [...pane("rota-isaret").querySelectorAll(".rota-sira")].map((e) => [e.textContent, ...orta(e.firstChild)]),
        uclar: [...pane("rota-isaret").querySelectorAll(".rota-uc")].map((e) => e.textContent),
        soluk: pane("rota").classList.contains("soluk-rota"),
        z: Number(pane("rota").style.zIndex),
    };
}"""


def yer_adlari(sunucu):
    return {y["id"]: y["ad"] for y in sunucu.al("/yerlesimler")}


def saat_sec(sayfa, saat):
    sayfa.select_option("#saat", saat)
    expect(sayfa.locator("#ozet")).to_contain_text(f"{saat}:00")


def formu_doldur(sayfa, kaynak, arac):
    sayfa.click("[data-sekme=rota]")
    sayfa.select_option("#rota-form [name=kaynak]", kaynak)
    sayfa.check(f"#rota-form [value='{arac}']")


def rota_bul(sayfa, kaynak, arac, saat="07"):
    """Formu kullanıcı gibi doldurur ve sonucun ekrana gelmesini bekler."""
    if sayfa.locator("#saat").input_value() != saat:
        saat_sec(sayfa, saat)
    formu_doldur(sayfa, kaynak, arac)
    sayfa.click("text=En Yakın Hastaneyi Bul")
    guncel_olunca(sayfa, saat)


def guncel_olunca(sayfa, saat):
    expect(sayfa.locator("#rota-sonuc .rota-durum")).to_have_text(f"15 Ocak 2027, {saat}:00 için güncel.")


def bilgiler(sayfa):
    sonuc = sayfa.locator("#rota-sonuc")
    return dict(zip(sonuc.locator("dt").all_inner_texts(), sonuc.locator("dd").all_inner_texts()))


def km(n):
    return f"{n:g}".replace(".", ",")


def harita_durdu(sayfa):
    sayfa.evaluate("window.oncekiYer = null")
    sayfa.wait_for_function("""() => {
        const yer = JSON.stringify([...document.querySelectorAll("#harita .isaret")].slice(0, 2).map((i) => i.getBoundingClientRect()));
        const durdu = window.oncekiYer === yer;
        window.oncekiYer = yer;
        return durdu;
    }""", polling=120)


# ---------- form ve sonuç ----------

def test_form_butun_yerlesimleri_ve_araclari_sunar(sayfa, sunucu):
    sayfa.click("[data-sekme=rota]")
    secenekler = sayfa.eval_on_selector_all("#rota-form optgroup option", "o => o.map((x) => [x.value, x.parentElement.label])")
    assert dict(secenekler) == {y["id"]: y["ilce"] for y in sunucu.al("/yerlesimler")}
    assert sayfa.locator("#rota-form fieldset label").all_inner_texts() == list(ARAC.values())
    expect(sayfa.locator("#rota-saat")).to_have_text("15 Ocak 2027, 07:00")
    saat_sec(sayfa, "05")
    expect(sayfa.locator("#rota-saat")).to_have_text("15 Ocak 2027, 05:00")


def test_baslangic_secilmeden_istek_gitmez(sayfa):
    istekler = []
    sayfa.on("request", lambda i: istekler.append(i.url) if "/api/rota" in i.url else None)
    sayfa.click("[data-sekme=rota]")
    sayfa.click("text=En Yakın Hastaneyi Bul")
    sayfa.wait_for_timeout(200)
    assert istekler == []
    expect(sayfa.locator("#rota-sonuc")).to_be_empty()


@pytest.mark.parametrize("ornek", ORNEKLER, ids=lambda o: f"{o['sorgu'][:3]}-{o['arac']}")
def test_ornek_rotalar_dogru_gosterilir_ve_cizilir(sayfa, sunucu, ornek):
    kaynak, saat = ornek["sorgu"].split()[0], ornek["saat"][:2]
    istekler = []
    sayfa.on("request", lambda i: istekler.append(i.url.split("/api")[-1]) if "/api/rota" in i.url else None)
    rota_bul(sayfa, kaynak, ornek["arac"], saat)
    assert istekler == [f"/rota?kaynak={kaynak}&arac={ornek['arac']}&saat={saat}"]

    ad = yer_adlari(sunucu)
    api = sunucu.al(f"/rota?kaynak={kaynak}&arac={ornek['arac']}&saat={saat}")
    assert (api["hedef"], api["maliyet"], api["yollar"]) == (
        ornek["beklenen_hedef"], ornek["beklenen_maliyet"], ornek["beklenen_yollar"])
    assert bilgiler(sayfa) == {
        "Başlangıç": ad[kaynak], "Hedef hastane": ad[ornek["beklenen_hedef"]], "Araç": ARAC[ornek["arac"]],
        "Tarih ve saat": f"15 Ocak 2027, {ornek['saat']}",
        "Gerçek mesafe": f"{km(sum(a['uzunluk_km'] for a in api['adimlar']))} km",
        "Ağırlıklı maliyet": km(ornek["beklenen_maliyet"]), "Kullanılan yollar": ", ".join(ornek["beklenen_yollar"])}
    cizim = sayfa.evaluate(CIZIM)
    assert cizim["bant"] == 1 and not cizim["soluk"]
    assert [s[0] for s in cizim["sira"]] == [str(i + 1) for i in range(len(api["yollar"]))]
    assert cizim["uclar"] == [f"Başlangıç: {ad[kaynak]}", f"Hastane: {ad[ornek['beklenen_hedef']]}"]


def test_adimlar_sirayla_durum_ve_maliyetle_listelenir(sayfa, sunucu):
    """Riskli yol içeren rota: gerçek mesafe ile ağırlıklı maliyet farklıdır."""
    api = sunucu.al("/rota?kaynak=K15&arac=4x4&saat=07")
    uzunluk = sum(a["uzunluk_km"] for a in api["adimlar"])
    assert any(a["durum"] == "riskli" for a in api["adimlar"]) and api["maliyet"] != uzunluk
    rota_bul(sayfa, "K15", "4x4")
    bilgi = bilgiler(sayfa)
    assert (bilgi["Gerçek mesafe"], bilgi["Ağırlıklı maliyet"]) == (f"{km(uzunluk)} km", km(api["maliyet"]))
    ad = yer_adlari(sunucu)
    adimlar = sayfa.locator("#rota-sonuc ol > li")
    expect(adimlar).to_have_count(len(api["adimlar"]))
    for satir, a in zip(adimlar.all(), api["adimlar"]):
        expect(satir).to_contain_text(f"{ad[a['nereden']]} → {ad[a['nereye']]}")
        expect(satir).to_contain_text(f"{a['id']}, {km(a['uzunluk_km'])} km, maliyet {km(a['maliyet'])}")
        expect(satir.locator(f".rozet.{a['durum']}")).to_contain_text(DURUM[a["durum"]])
    adimlar.first.locator("button").click()  # adımdan yolun risk analizine geçilir
    expect(sayfa.locator("#detay .risk")).to_be_visible()


def test_standart_arac_riskli_yola_girmez_4x4_girer(sayfa, sunucu):
    """Aynı köy, aynı saat: standart araç için sonuç yok, 4x4 ulaşıyor."""
    sonuc = {a: {y["id"]: sunucu.al(f"/rota?kaynak={y['id']}&arac={a}&saat=07") for y in sunucu.al("/yerlesimler")} for a in ARAC}
    kaynak = next(i for i in sonuc["4x4"] if sonuc["4x4"][i]["sonuc"] == "ULAŞILDI" and sonuc["standart"][i]["sonuc"] == "ULAŞILAMAZ")
    rota_bul(sayfa, kaynak, "standart")
    expect(sayfa.locator("#rota-sonuc")).to_contain_text(BULUNAMADI)
    rota_bul(sayfa, kaynak, "4x4")
    expect(sayfa.locator("#rota-sonuc .rota-adimlar .rozet.riskli").first).to_be_visible()
    assert bilgiler(sayfa)["Hedef hastane"] == sonuc["4x4"][kaynak]["hedef_ad"]


def test_ulasilamazsa_mesaj_cikar_onceki_rota_silinir(sayfa, sunucu):
    rota_bul(sayfa, "K06", "4x4")
    assert sayfa.evaluate(CIZIM)["bant"] == 1
    assert sunucu.al("/rota?kaynak=K04&arac=4x4&saat=03")["sonuc"] == "ULAŞILAMAZ"
    saat_sec(sayfa, "03")
    rota_bul(sayfa, "K04", "4x4", "03")
    expect(sayfa.locator("#rota-sonuc .rota-yok")).to_have_text(BULUNAMADI)
    expect(sayfa.locator("#rota-sonuc ol")).to_have_count(0)
    cizim = sayfa.evaluate(CIZIM)
    assert (cizim["bant"], cizim["sira"], cizim["uclar"]) == (0, [], ["Başlangıç: Yaylakonak"])
    expect(sayfa.locator("#gosterge-rota")).to_be_hidden()


def test_hastanesi_olan_yerde_yola_cikmaya_gerek_yok(sayfa):
    rota_bul(sayfa, "HIZ", "standart", "03")
    expect(sayfa.locator("#rota-sonuc")).to_contain_text("Başlangıç yerleşiminde hastane var, yola çıkmaya gerek yok.")
    bilgi = bilgiler(sayfa)
    assert (bilgi["Gerçek mesafe"], bilgi["Ağırlıklı maliyet"]) == ("0 km", "0")
    assert sayfa.evaluate(CIZIM)["uclar"] == ["Başlangıç ve hastane: Hizan"]


def test_yerlesim_detayindan_rota_baslatilir(sayfa):
    sayfa.locator("#harita .isaret[title=Taşlıyamaç]").dispatch_event("click")
    sayfa.locator("#detay").get_by_role("button", name="En yakın hastaneye rota").click()
    guncel_olunca(sayfa, "07")
    assert sayfa.locator("#rota-form [name=kaynak]").input_value() == "K06"
    assert bilgiler(sayfa)["Başlangıç"] == "Taşlıyamaç"


# ---------- haritadaki çizim ----------

@pytest.mark.parametrize("genislik, yukseklik", [(1366, 768), (1920, 950), (390, 844)])
@pytest.mark.parametrize("kaynak", ["K06", "K15", "K12"])
def test_rota_gorunur_alana_sigar(sayfa_ac, sunucu, kaynak, genislik, yukseklik):
    sayfa = sayfa_ac(genislik, yukseklik)
    rota_bul(sayfa, kaynak, "4x4")
    sayfa.click("text=Haritada göster")
    harita_durdu(sayfa)
    api = sunucu.al(f"/rota?kaynak={kaynak}&arac=4x4&saat=07")
    ad = yer_adlari(sunucu)
    duraklar = [ad[kaynak]] + [ad[a["nereye"]] for a in api["adimlar"]]
    tasan = sayfa.evaluate("""(duraklar) => {
        const h = document.querySelector("#harita").getBoundingClientRect();
        const alt = Math.min(document.querySelector("#gosterge").getBoundingClientRect().top, innerHeight);
        const kutular = [...duraklar.map((ad) => document.querySelector(`#harita .isaret[title="${ad}"]`)),
                         ...document.querySelectorAll("#harita .rota-uc span")].map((e) => [e.title || e.textContent, e.getBoundingClientRect()]);
        return kutular.filter(([, k]) => k.left < h.left || k.right > h.right || k.top < Math.max(h.top, 0) || k.bottom > alt).map(([ad]) => ad);
    }""", duraklar)
    assert tasan == []


@pytest.mark.parametrize("gecis", ["text=Haritada göster", "[data-gorunum=gorsel]"], ids=["dugme", "sekme"])
def test_metinsel_gorunumde_bulunan_rota_haritada_yakindan_gosterilir(sayfa, gecis):
    sayfa.click("[data-gorunum=metin]")
    rota_bul(sayfa, "K06", "4x4")
    sayfa.click(gecis)
    expect(sayfa.locator("#harita")).to_be_visible()
    harita_durdu(sayfa)
    uzaklik = sayfa.evaluate("""() => {
        const [a, b] = ["Taşlıyamaç", "Mutki"].map((ad) => document.querySelector(`#harita .isaret[title="${ad}"]`).getBoundingClientRect());
        return Math.hypot(a.x - b.x, a.y - b.y);
    }""")
    assert uzaklik > 200  # başlangıç görünümünde iki yer 60 pikselden yakındır


def test_rota_bandi_risk_renklerinin_altinda_kalir(sayfa, sunucu):
    rota_bul(sayfa, "K15", "4x4")
    harita_durdu(sayfa)
    sonuc = sayfa.evaluate("""() => {
        const yollar = document.querySelector("#harita .leaflet-overlay-pane");
        const bant = document.querySelector("#harita .leaflet-rota-pane path");
        return { altta: Number(getComputedStyle(bant.closest(".leaflet-pane")).zIndex) < Number(getComputedStyle(yollar).zIndex),
                 kalin: Number(bant.getAttribute("stroke-width")) > 2 * 5,
                 renkler: [...yollar.querySelectorAll("path:not(.leaflet-interactive)")].map((c) => c.getAttribute("stroke")) };
    }""")
    assert sonuc["altta"] and sonuc["kalin"]
    renk = {"acik": "#1f8a4c", "riskli": "#e07b00", "kapali": "#d02c2c"}
    assert sonuc["renkler"] == [renk[y["durum"]] for y in sunucu.al("/risk?saat=07")]


def test_rota_temizlenince_cizim_ve_sonuc_kalkar(sayfa):
    rota_bul(sayfa, "K06", "4x4")
    sayfa.click("text=Rotayı temizle")
    expect(sayfa.locator("#rota-sonuc")).to_be_empty()
    expect(sayfa.locator("#rota-form [name=kaynak]")).to_be_focused()
    cizim = sayfa.evaluate(CIZIM)
    assert (cizim["bant"], cizim["sira"], cizim["uclar"]) == (0, [], [])
    saat_sec(sayfa, "08")  # temizlenen rota saat değişince geri gelmez
    sayfa.wait_for_timeout(200)
    expect(sayfa.locator("#rota-sonuc")).to_be_empty()


# ---------- kendiliğinden yeniden hesaplama ----------

def test_saat_degisince_rota_yenilenir_once_guncel_degil_denir(sayfa, sunucu):
    rota_bul(sayfa, "K15", "4x4")
    bekleyen = []
    sayfa.route("**/api/rota?*", lambda rota: bekleyen.append(rota))
    saat_sec(sayfa, "12")
    expect(sayfa.locator("#rota-sonuc .rota-durum")).to_have_text("Güncel değil (07:00), yeniden hesaplanıyor…")
    assert sayfa.evaluate(CIZIM)["soluk"]
    assert bekleyen[0].request.url.endswith("/api/rota?kaynak=K15&arac=4x4&saat=12")
    bekleyen[0].continue_()
    guncel_olunca(sayfa, "12")
    api = sunucu.al("/rota?kaynak=K15&arac=4x4&saat=12")
    assert bilgiler(sayfa)["Ağırlıklı maliyet"] == km(api["maliyet"])
    assert not sayfa.evaluate(CIZIM)["soluk"]


def test_guzergah_ayni_kalirsa_saat_degisince_harita_kimildamaz(sayfa, sunucu):
    yollar = {s: sunucu.al(f"/rota?kaynak=K09&arac=4x4&saat={s}")["yollar"] for s in ("07", "12")}
    assert yollar["07"] == yollar["12"]
    rota_bul(sayfa, "K09", "4x4")
    sayfa.get_by_role("button", name="Uzaklaştır").click()
    harita_durdu(sayfa)
    yer = "JSON.stringify([...document.querySelectorAll('#harita .isaret')].map((i) => i.getBoundingClientRect().x))"
    once = sayfa.evaluate(yer)
    saat_sec(sayfa, "12")
    guncel_olunca(sayfa, "12")
    harita_durdu(sayfa)
    assert sayfa.evaluate(yer) == once


def test_rotadaki_yol_kapatilinca_yeni_rota_bulunur(sayfa, sunucu):
    """Kullanıcı rotadaki yolu kendisi kapatır: rota kapalı yoldan geçmez."""
    rota_bul(sayfa, "K06", "4x4")
    sayfa.click('[data-anahtar="rota-yol:Y17"]')
    sayfa.select_option("#detay [name=yeni_durum]", "kapali")
    sayfa.fill("#detay [name=degistiren]", "Merve")
    sayfa.fill("#detay [name=gerekce]", "Çığ düştü")
    sayfa.click("#detay .birincil")
    api = sunucu.al("/rota?kaynak=K06&arac=4x4&saat=07")
    beklenen = ", ".join(api["yollar"]) if api["sonuc"] == "ULAŞILDI" else BULUNAMADI
    expect(sayfa.locator("#rota-sonuc")).to_contain_text(beklenen)
    expect(sayfa.locator('[data-anahtar="rota-yol:Y17"]')).to_have_count(0)


def test_baskasi_yolu_kapatinca_rota_yenilenir(sayfa, sunucu, arka_plan_yenilemesi):
    rota_bul(sayfa, "K09", "standart")
    sunucu.durum_degistir("Y21", "kapali")
    assert sunucu.al("/rota?kaynak=K09&arac=standart&saat=07")["yollar"] != ["Y21"]
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator('[data-anahtar="rota-yol:Y21"]')).to_have_count(0)


def test_s1_kapatmalarinda_hicbir_arac_kapali_yoldan_gecmez(sayfa, sunucu, arka_plan_yenilemesi):
    sunucu.gonder("POST", "/kapatmalar", S1)
    arka_plan_yenilemesi(sayfa)
    kapali = set(S1["kapatilan_yollar"])
    for kaynak in ("K05", "K08", "K10"):
        for arac in ARAC:
            rota_bul(sayfa, kaynak, arac, "12")
            expect(sayfa.locator("#rota-sonuc")).to_contain_text(ARAC[arac])
            assert not kapali & set(re.findall(r"Y\d\d", bilgiler(sayfa).get("Kullanılan yollar", "")))
    assert bilgiler(sayfa)  # son sorgunun sonucu ekranda


def test_gec_gelen_eski_rota_yenisinin_ustune_yazilmaz(sayfa):
    bekleyen = {}
    sayfa.route("**/api/rota?kaynak=K06*", lambda rota: bekleyen.setdefault("K06", rota))
    formu_doldur(sayfa, "K06", "4x4")
    sayfa.click("text=En Yakın Hastaneyi Bul")
    rota_bul(sayfa, "K09", "standart")
    with sayfa.expect_response("**/api/rota?kaynak=K06*"):
        bekleyen["K06"].continue_()
    sayfa.wait_for_timeout(200)
    assert bilgiler(sayfa)["Başlangıç"] == "Gölkenarı"


# ---------- hata ----------

def test_rota_hatasinda_uyari_ve_tekrar_dene(sayfa):
    sayfa.route("**/api/rota?*", lambda rota: rota.abort())
    formu_doldur(sayfa, "K06", "4x4")
    sayfa.click("text=En Yakın Hastaneyi Bul")
    sonuc = sayfa.locator("#rota-sonuc")
    expect(sonuc.locator("[role=alert]")).to_contain_text("Rota hesaplanamadı. Sunucuya ulaşılamadı.")
    sayfa.unroute("**/api/rota?*")
    sonuc.get_by_role("button", name="Tekrar dene").click()
    guncel_olunca(sayfa, "07")


def test_yeniden_hesap_hatasinda_eski_rota_uyariyla_kalir_sonra_duzelir(sayfa, arka_plan_yenilemesi):
    rota_bul(sayfa, "K06", "4x4")
    sayfa.route("**/api/rota?*", lambda rota: rota.fulfill(status=500, body="{}"))
    saat_sec(sayfa, "08")
    expect(sayfa.locator("#rota-sonuc [role=alert]")).to_contain_text(
        "Rota yeniden hesaplanamadı. Sunucu hatası (500). Ekrandaki rota 07:00 içindir, güncel olmayabilir.")
    assert sayfa.evaluate(CIZIM)["soluk"]
    sayfa.unroute("**/api/rota?*")
    arka_plan_yenilemesi(sayfa)  # bağlantı dönünce kendiliğinden düzelir
    guncel_olunca(sayfa, "08")


def test_baska_baslangic_icin_hata_olursa_eski_rota_kalmaz(sayfa):
    rota_bul(sayfa, "K06", "4x4")
    sayfa.route("**/api/rota?*", lambda rota: rota.abort())
    formu_doldur(sayfa, "K09", "standart")
    sayfa.click("text=En Yakın Hastaneyi Bul")
    expect(sayfa.locator("#rota-sonuc [role=alert]")).to_contain_text("Rota hesaplanamadı.")
    expect(sayfa.locator("#rota-sonuc dl")).to_have_count(0)
    assert sayfa.evaluate(CIZIM)["bant"] == 0


# ---------- erişilebilirlik ----------

def test_rota_sesli_okunur_kendiliginden_baslamaz(sayfa, sunucu):
    rota_bul(sayfa, "K15", "4x4")
    assert sayfa.evaluate("sahteSes.okunan") == []
    sayfa.locator("#rota-sonuc").get_by_role("button", name="Bilgileri Sesli Oku").click()
    while sayfa.evaluate("sahteSes.simdiki !== null"):
        sayfa.evaluate("sahteSes.bitir()")
        sayfa.wait_for_timeout(5)
    metin = " ".join(sayfa.evaluate("sahteSes.okunan"))
    api = sunucu.al("/rota?kaynak=K15&arac=4x4&saat=07")
    for parca in ("Başlangıç: Bozdağ.", f"Hedef hastane: {api['hedef_ad']}.", f"Ağırlıklı maliyet: {km(api['maliyet'])}.",
                  "Rotada 1 riskli yol var: Bozdağ – Ovacık.", "1. adım, Bozdağ – Ovacık: 9 kilometre, riskli."):
        assert parca in metin


def test_okunurken_rota_degisirse_yeni_bilgi_okunur(sayfa, sunucu, arka_plan_yenilemesi):
    rota_bul(sayfa, "K09", "standart")
    sayfa.locator("#rota-sonuc").get_by_role("button", name="Bilgileri Sesli Oku").click()
    sunucu.durum_degistir("Y21", "kapali")
    arka_plan_yenilemesi(sayfa)
    expect(sayfa.locator("#rota-sonuc .ses-denetim")).to_contain_text("Bilgi değişti")
    while sayfa.evaluate("sahteSes.simdiki !== null"):
        sayfa.evaluate("sahteSes.bitir()")
        sayfa.wait_for_timeout(5)
    assert "Dikkat, bilgi değişti." in sayfa.evaluate("sahteSes.okunan")


def test_metinsel_haritada_rota_yazili_ve_sonuc_duyurulur(sayfa, sunucu):
    sayfa.click("[data-gorunum=metin]")
    sayfa.locator("#rota-metin").get_by_role("button", name="Hastane rotası hesapla").click()
    expect(sayfa.locator("#rota-form [name=kaynak]")).to_be_focused()
    rota_bul(sayfa, "K06", "4x4")
    expect(sayfa.locator("#duyuru")).to_contain_text("Rota hazır: Taşlıyamaç – Mutki, 17 kilometre.")
    metin = sayfa.locator("#rota-metin")
    expect(metin).to_contain_text("Hedef hastane: Mutki.")
    expect(metin).to_contain_text("2. adım, Kayalıdere – Mutki: 7 kilometre, açık.")


def test_rota_klavyeyle_bulunur(sayfa):
    sayfa.locator("[data-sekme=rota]").press("Enter")
    sayfa.locator("#rota-form [name=kaynak]").focus()
    sayfa.keyboard.type("Taşlı")
    sayfa.keyboard.press("Tab")
    sayfa.keyboard.press("ArrowRight")  # araç tipi: 4x4 / Ambulans
    sayfa.keyboard.press("Tab")
    sayfa.keyboard.press("Enter")
    guncel_olunca(sayfa, "07")
    assert (bilgiler(sayfa)["Başlangıç"], bilgiler(sayfa)["Araç"]) == ("Taşlıyamaç", "4x4 / Ambulans")


@pytest.mark.parametrize("ekran", [(1366, 768), (390, 844)], ids=["masaustu", "telefon"])
@pytest.mark.parametrize("tercih", ["{}", '{"kontrast": true}', '{"yazi": 200}'], ids=["varsayilan", "kontrast", "yazi200"])
def test_rota_ekraninda_axe_ihlal_bulmaz_ve_tasma_olmaz(sayfa_ac, ekran, tercih):
    axe = pytest.importorskip("axe_playwright_python.sync_playwright", reason="requirements-arayuz-test.txt kurulu değil")
    sayfa = sayfa_ac(*ekran, hazirlik=f"localStorage.setItem('kis-kalkani-gorunum', '{tercih}')")
    for kaynak, arac, saat in (("K15", "4x4", "07"), ("K04", "standart", "03")):  # ulaşıldı ve ulaşılamaz
        rota_bul(sayfa, kaynak, arac, saat)
        harita_durdu(sayfa)
        sonuc = axe.Axe().run(sayfa)
        assert sonuc.violations_count == 0, sonuc.generate_report()
        assert sayfa.evaluate("document.documentElement.scrollWidth") <= ekran[0]
