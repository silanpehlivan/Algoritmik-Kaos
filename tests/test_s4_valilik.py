"""S4: Bitlis Valiliği kararı. Risk motoruna iki kural eklenir (`?valilik=true`).

    Gece    22:00–06:00 arası (22:00 dahil, 06:00 hariç), en yüksek nokta 1800 m ve üzeri  +1
    Çamur   toprak yolda sıcaklık 0 °C'nin üzerinde                                         +1

Kurallar varsayılan olarak kapalıdır: Modül 2'nin organizatör örnekleri değişmez.
Rotalar 4x4 ambulans için, hedef en yakın hastane.
"""
import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect
from app.risk import camur_puani, gece_puani
from app.seed import aktar, veri_klasoru


@pytest.fixture
def istemci(tmp_path, monkeypatch):
    conn = connect(tmp_path / "s4.db")
    aktar(conn, veri_klasoru())  # yollar.json'daki ilk durumlar
    monkeypatch.setattr(main, "conn", conn)
    yield TestClient(main.app)
    conn.close()


@pytest.mark.parametrize("saat,rakim,puan", [
    (22, 1800, 1), (23, 2000, 1), (0, 1900, 1), (5, 1850, 1),  # gece, yüksek yol
    (6, 2000, 0), (21, 2000, 0), (12, 2000, 0),                # gece değil (06:00 hariç)
    (23, 1799, 0), (3, 1500, 0),                               # gece ama alçak yol
])
def test_gece_kurali(saat, rakim, puan):
    assert gece_puani(rakim, saat) == puan


@pytest.mark.parametrize("tip,sicaklik,puan", [
    ("toprak", 3, 1), ("toprak", 0.5, 1),
    ("toprak", 0, 0), ("toprak", -5, 0),        # 0 °C dahil değil
    ("stabilize", 5, 0), ("asfalt", 10, 0),     # yalnızca toprak yol
])
def test_camur_kurali(tip, sicaklik, puan):
    assert camur_puani(tip, sicaklik) == puan


# ---------- S4'ün 5 sorgusu ----------

@pytest.mark.parametrize("kaynak,saat,hedef,maliyet,yollar", [
    ("K15", "05", None, None, []),                    # Y29 gece kuralıyla kapalı, Y30 kapalı
    ("K15", "06", "GUR", 19.5, ["Y29", "Y28"]),       # 06:00 gece değil: Y29 riskli (9 x 1,5) + Y28 (6)
    ("K10", "01", "AHL", 30, ["Y24", "Y23"]),         # Y22 kapalı; Y24 riskli (16 x 1,5) + Y23 (6)
    ("K12", "23", "ADC", 25, ["Y26", "Y25"]),         # Y27 kapalı; Y26 riskli (12 x 1,5) + Y25 (7)
])
def test_s4_rota_sorgulari(istemci, kaynak, saat, hedef, maliyet, yollar):
    r = istemci.get("/api/rota", params={"kaynak": kaynak, "arac": "4x4", "saat": saat, "valilik": "true"})
    assert r.status_code == 200
    c = r.json()
    assert (c["hedef"], c["maliyet"], c["yollar"]) == (hedef, maliyet, yollar)
    assert c["sonuc"] == ("ULAŞILAMAZ" if hedef is None else "ULAŞILDI")


def test_s4_y22_saat_12(istemci):
    r = istemci.get("/api/risk/Y22", params={"saat": "12", "valilik": "true"}).json()
    # toprak 2 + kar (20 cm) 1 + rakım (2140 m) 1 + çamur (3 °C) 1 = 5
    assert r["etkenler"] == {"yol_tipi": 2, "kar": 1, "ruzgar": 0, "rakim": 1, "buzlanma": 0, "gece": 0, "camur": 1}
    assert (r["skor"], r["durum"], r["valilik_karari"]) == (5, "kapali", True)


# ---------- kurallar kapalıyken Modül 2 aynen ----------

def test_varsayilan_kapali_eski_kurallar(istemci):
    r = istemci.get("/api/risk/Y22", params={"saat": "12"}).json()
    assert "gece" not in r["etkenler"] and "camur" not in r["etkenler"]
    assert (r["skor"], r["durum"], r["valilik_karari"]) == (4, "riskli", False)


@pytest.mark.parametrize("yol,saat,eski,yeni", [
    ("Y26", "01", (4, "riskli"), (5, "kapali")),   # organizatör örneği: kural kapalıyken 4 riskli
    ("Y29", "03", (6, "kapali"), (7, "kapali")),   # organizatör örneği: kural kapalıyken 6 kapalı
    ("Y01", "07", (2, "acik"), (2, "acik")),       # gündüz, asfalt: kural etkilemez
])
def test_organizator_ornekleri_kural_kapaliyken_degismez(istemci, yol, saat, eski, yeni):
    for valilik, beklenen in (("false", eski), ("true", yeni)):
        r = istemci.get(f"/api/risk/{yol}", params={"saat": saat, "valilik": valilik}).json()
        assert (r["skor"], r["durum"]) == beklenen, valilik


def test_kural_rotayi_degistirir(istemci):
    """K15 05:00: kural kapalıyken Güroymak'a gidilir, açıkken Y29 kapanır ve ULAŞILAMAZ."""
    kapali = istemci.get("/api/rota", params={"kaynak": "K15", "arac": "4x4", "saat": "05"}).json()
    acik = istemci.get("/api/rota", params={"kaynak": "K15", "arac": "4x4", "saat": "05", "valilik": "1"}).json()
    assert (kapali["hedef"], kapali["yollar"]) == ("GUR", ["Y29", "Y28"])
    assert acik["sonuc"] == "ULAŞILAMAZ"


def test_risk_listesi_valilik(istemci):
    liste = istemci.get("/api/risk", params={"saat": "23", "valilik": "true"}).json()
    assert len(liste) == 30 and all(r["valilik_karari"] for r in liste)
    assert all(r["skor"] == sum(r["etkenler"].values()) for r in liste)
    assert {r["id"] for r in liste if r["etkenler"]["gece"]} == {
        r["id"] for r in liste if r["en_yuksek_rakim_m"] >= 1800}


def test_gecersiz_valilik_degeri_400(istemci):
    assert istemci.get("/api/risk", params={"saat": "05", "valilik": "belki"}).status_code == 400
