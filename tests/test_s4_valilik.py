"""S4, Valilik kararı: gece kuralı ve çamur kuralı (diğer kurallar aynen geçerli).

Gece kuralı: 22:00–06:00 (22:00 dahil, 06:00 hariç) en yüksek rakımı 1800 m ve üzeri yola +1.
Çamur kuralı: toprak yolda sıcaklık 0 °C'nin üzerindeyse +1.
Rotalar 4x4 ambulans içindir; yolların elle verilen durumları yollar.json'dan gelir.
"""
import pytest
from fastapi.testclient import TestClient

from app import main
from app.risk import camur_puani, gece_puani, gece_saati_mi, risk_skoru
from app.seed import aktar, veri_klasoru


@pytest.fixture
def istemci(monkeypatch):
    monkeypatch.delenv("VALILIK_KURALLARI", raising=False)
    aktar(main.conn, veri_klasoru())
    return TestClient(main.app)


def rota(istemci, kaynak, saat):
    r = istemci.get("/api/rota", params={"kaynak": kaynak, "arac": "4x4", "saat": saat}).json()
    return r["sonuc"], r["hedef"], r["maliyet"], r["yollar"]


# ---------- kurallar ----------

@pytest.mark.parametrize("saat, gece", [(21, False), (22, True), (23, True), (0, True), (3, True), (5, True), (6, False), (12, False)])
def test_gece_saatleri_22_dahil_06_haric(saat, gece):
    assert gece_saati_mi(saat) is gece


def test_gece_puani_yalnizca_1800_m_ve_uzeri():
    assert (gece_puani(23, 1799), gece_puani(23, 1800), gece_puani(2, 2400)) == (0, 1, 1)
    assert (gece_puani(6, 2400), gece_puani(21, 2400), gece_puani(22, 1800)) == (0, 0, 1)


def test_camur_puani_toprak_ve_sifirin_uzeri():
    assert (camur_puani("toprak", 0), camur_puani("toprak", 0.5), camur_puani("toprak", -3)) == (0, 1, 0)
    assert (camur_puani("stabilize", 10), camur_puani("asfalt", 10)) == (0, 0)


def test_yeni_puanlar_eskilere_eklenir(monkeypatch):
    monkeypatch.delenv("VALILIK_KURALLARI", raising=False)
    ilik = {"kar_cm": 0, "ruzgar_kmh": 0, "sicaklik_c": 4}
    yol = {"tip": "toprak", "en_yuksek_rakim_m": 1900}
    assert risk_skoru(yol, ilik, 23) == 2 + 1 + 1 + 1  # yol tipi + rakım + gece + çamur
    assert risk_skoru(yol, ilik, 12) == 2 + 1 + 1      # gündüz: gece puanı yok
    monkeypatch.setenv("VALILIK_KURALLARI", "0")
    assert risk_skoru(yol, ilik, 23) == 2 + 1          # karar kapalıyken Modül 2 kuralları


def test_skor_etkenlerin_toplami(istemci):
    for saat in ("01", "05", "12", "22"):
        for r in istemci.get("/api/risk", params={"saat": saat}).json():
            assert sum(r["etkenler"].values()) == r["skor"]


# ---------- S4 sorguları ----------

def test_bozdag_0500_ulasilamaz(istemci):
    assert rota(istemci, "K15", "05") == ("ULAŞILAMAZ", None, None, [])


def test_bozdag_0600_guroymak(istemci):
    assert rota(istemci, "K15", "06") == ("ULAŞILDI", "GUR", 19.5, ["Y29", "Y28"])


def test_kartalkaya_0100_ahlat(istemci):
    assert rota(istemci, "K10", "01") == ("ULAŞILDI", "AHL", 30.0, ["Y24", "Y23"])


def test_suphanalti_2300_adilcevaz(istemci):
    assert rota(istemci, "K12", "23") == ("ULAŞILDI", "ADC", 25.0, ["Y26", "Y25"])


def test_y22_1200_skor_5_kapali(istemci):
    r = istemci.get("/api/risk/Y22", params={"saat": "12"}).json()
    assert (r["skor"], r["durum"]) == (5, "kapali")
    assert r["etkenler"] == {"yol_tipi": 2, "kar": 1, "ruzgar": 0, "rakim": 1, "buzlanma": 0, "gece": 0, "camur": 1}


def test_karar_kapatilinca_eski_sonuclar_doner(istemci, monkeypatch):
    monkeypatch.setenv("VALILIK_KURALLARI", "0")
    assert rota(istemci, "K15", "05") == ("ULAŞILDI", "GUR", 19.5, ["Y29", "Y28"])
    r = istemci.get("/api/risk/Y22", params={"saat": "12"}).json()
    assert (r["skor"], r["durum"], r["etkenler"]["gece"], r["etkenler"]["camur"]) == (4, "riskli", 0, 0)


def test_ic_api_ve_ajan_ayni_kurallari_kullanir(istemci, monkeypatch):
    """Ajanın çağırdığı /ic/rota da kararı uygular (verilen hava ile hesapta da)."""
    monkeypatch.setenv("SERVIS_ANAHTARI", "s4-anahtar")
    h = {"X-Servis-Anahtari": "s4-anahtar"}
    r = istemci.post("/ic/rota", headers=h, json={"kaynak": "K15", "arac": "4x4", "saat": "05"}).json()
    assert r["sonuc"] == "ULAŞILAMAZ"
    hava = istemci.get("/ic/hava", headers=h, params={"saat": "05"}).json()
    r = istemci.post("/ic/rota", headers=h, json={"kaynak": "K15", "arac": "4x4", "saat": "05", "hava": hava}).json()
    assert r["sonuc"] == "ULAŞILAMAZ"
