"""Ek geliştirme: en güvenli kalkış saati (GET /api/kalkis-saati)."""
import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect
from app.seed import aktar, veri_klasoru


@pytest.fixture
def istemci(tmp_path, monkeypatch):
    conn = connect(tmp_path / "k.db")
    aktar(conn, veri_klasoru())
    monkeypatch.setattr(main, "conn", conn)
    monkeypatch.delenv("VALILIK_KURALLARI", raising=False)   # S4 kuralları geçerli
    yield TestClient(main.app)
    conn.close()


def kalkis(istemci, **q):
    r = istemci.get("/api/kalkis-saati", params=q)
    assert r.status_code == 200, r.text
    return r.json()


def test_sariciçek_s6_ile_tutarli(istemci):
    """S6: K08, 4x4. 05:00 ULAŞILAMAZ, 06:00 Mutki 33 (Y20), 07:00 Mutki 29 (Y19, Y18, Y17)."""
    s = kalkis(istemci, kaynak="K08", arac="4x4")
    saat = {x["saat"]: x for x in s["saatler"]}
    assert saat["05:00"]["sonuc"] == "ULAŞILAMAZ"
    assert (saat["06:00"]["hedef"], saat["06:00"]["maliyet"], saat["06:00"]["yollar"]) == ("MUT", 33, ["Y20"])
    assert (saat["07:00"]["maliyet"], saat["07:00"]["yollar"]) == (29, ["Y19", "Y18", "Y17"])
    assert s["en_erken"]["saat"] == "06:00" and s["en_ucuz"]["saat"] == "07:00"
    assert s["oneri"] == ("Sarıçiçek, 4x4 ambulans: en erken kalkış saati 06:00 (Mutki, maliyet 33). "
                          "En ucuz saat 07:00 (Mutki, maliyet 29).")


def test_her_saat_rota_ile_ayni(istemci):
    s = kalkis(istemci, kaynak="K15", arac="4x4")
    assert len(s["saatler"]) == 24
    for x in s["saatler"]:
        r = istemci.get("/api/rota", params={"kaynak": "K15", "arac": "4x4", "saat": x["saat"]}).json()
        assert (x["sonuc"], x["hedef"], x["maliyet"], x["yollar"]) == (r["sonuc"], r["hedef"], r["maliyet"], r["yollar"])
    assert s["ulasilabilir_saat"] == sum(x["sonuc"] == "ULAŞILDI" for x in s["saatler"])


def test_en_ucuz_esitlikte_erken_saat(istemci):
    s = kalkis(istemci, kaynak="K08", arac="4x4")
    en_dusuk = min(x["maliyet"] for x in s["saatler"] if x["maliyet"] is not None)
    ilk = next(x["saat"] for x in s["saatler"] if x["maliyet"] == en_dusuk)
    assert s["en_ucuz"]["saat"] == ilk


def test_baslangic_saatinden_sonra_aranir(istemci):
    s = kalkis(istemci, kaynak="K08", arac="4x4", baslangic="23")
    assert s["en_erken"] is None and s["en_ucuz"]["saat"] == "07:00"
    assert "23:00 ve sonrasında ulaşım yok" in s["oneri"]


def test_hic_ulasilamiyor(istemci):
    s = kalkis(istemci, kaynak="K04", arac="standart")
    assert s["en_erken"] is None and s["en_ucuz"] is None and s["ulasilabilir_saat"] == 0
    assert "hiçbir saatte hastaneye ulaşılamıyor" in s["oneri"]


def test_hastaneli_yerlesim(istemci):
    s = kalkis(istemci, kaynak="MUT", arac="standart")
    assert s["ulasilabilir_saat"] == 24 and s["oneri"] == "Mutki: hastane bu yerleşimde, yola çıkmaya gerek yok."


@pytest.mark.parametrize("q,kod", [
    ({"kaynak": "X99"}, 404),
    ({"kaynak": "K08", "baslangic": "25"}, 400),
    ({"kaynak": "K08", "arac": "kamyon"}, 400),
])
def test_hatalar(istemci, q, kod):
    assert istemci.get("/api/kalkis-saati", params=q).status_code == kod


def test_uc_boyutlu_harita_sayfasi(istemci):
    """3D sayfa sunulur, veriyi aynı /api uç noktalarından alır; ana sayfadan bağlantı vardır."""
    r = istemci.get("/3d")
    assert r.status_code == 200 and "maplibre-gl" in r.text
    for uc in ("/api/risk?saat=", "/api/yerlesimler", "/api/yollar"):
        assert uc in r.text
    assert 'href="/3d"' in istemci.get("/").text


def test_ana_sayfada_3d_varsayilan_gorunum(istemci):
    """3D arazi, harita panelinde varsayılan görünümdür; 2D ve Erişilebilir Harita sekme olarak kalır."""
    html = istemci.get("/").text
    assert 'data-gorunum="uc" aria-pressed="true"' in html and 'src="/3d?gomulu=1"' in html
    assert 'data-gorunum="gorsel"' in html and 'data-gorunum="metin"' in html
    js = istemci.get("/static/erisim.js").text
    assert "uc: true" in js and "postMessage" in js
