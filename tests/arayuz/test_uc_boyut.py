"""Ek geliştirme: harita panelindeki 3D Harita sekmesi ve kalkış saati şeridi (PR #50, #56)."""

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

UNPKG = "https://unpkg.com/**"


def uc_ac(sayfa):
    sayfa.context.route(UNPKG, lambda rota: rota.abort())  # internetsiz: 3D kütüphanesi gelmez
    sayfa.click("[data-gorunum=uc]")


@pytest.mark.parametrize("genislik,yukseklik", [(1366, 768), (390, 844)], ids=["masaustu", "telefon"])
def test_3d_sekmesi_acilinca_yuklenir_ve_yer_kaplar(sayfa_ac, genislik, yukseklik):
    sayfa = sayfa_ac(genislik, yukseklik)
    expect(sayfa.locator("#harita")).to_be_visible()  # varsayılan görünüm 2D
    assert sayfa.locator("#uc-cerceve").get_attribute("src") is None
    uc_ac(sayfa)
    expect(sayfa.locator("#harita")).to_be_hidden()
    assert sayfa.locator("#uc-cerceve").bounding_box()["height"] >= 300
    expect(sayfa.locator("#katman")).to_be_hidden()
    expect(sayfa.frame_locator("#uc-cerceve").locator("#durum")).to_contain_text("2D harita çalışmaya devam eder")
    sayfa.click("[data-gorunum=gorsel]")
    expect(sayfa.locator("#harita")).to_be_visible()


def test_3d_acikken_rota_2d_haritada_gosterilir(sayfa_ac):
    sayfa = sayfa_ac()
    uc_ac(sayfa)
    sayfa.click("[data-sekme=rota]")
    sayfa.select_option("#rota-form [name=kaynak]", "K08")
    sayfa.check("#rota-form [value='4x4']")
    sayfa.click("#rota-form button.birincil")
    expect(sayfa.locator(".kalkis-saat")).to_have_count(24)
    expect(sayfa.locator(".kalkis-oneri")).to_contain_text("en erken kalkış saati 06:00")
    sayfa.click("text=Haritada göster")
    expect(sayfa.locator("#harita")).to_be_visible()
    expect(sayfa.locator("[data-gorunum=gorsel]")).to_have_attribute("aria-pressed", "true")
