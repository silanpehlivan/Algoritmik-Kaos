"""Ek geliştirme: yol bilgi kartı (hissedilen uzaklık ve okunur etkenler)."""
import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect
from app.rota import hissedilen_uzaklik, yol_maliyeti
from app.seed import aktar, veri_klasoru


@pytest.fixture
def istemci(tmp_path, monkeypatch):
    conn = connect(tmp_path / "k.db")
    aktar(conn, veri_klasoru())
    monkeypatch.setattr(main, "conn", conn)
    monkeypatch.delenv("VALILIK_KURALLARI", raising=False)
    yield TestClient(main.app)
    conn.close()


@pytest.mark.parametrize("durum,beklenen", [("acik", 8), ("riskli", 12), ("kapali", None)])
def test_hissedilen_uzaklik(durum, beklenen):
    assert hissedilen_uzaklik(8, durum) == beklenen


def test_riskli_toprak_yol_karti(istemci):
    """Y19 07:00: toprak, 8 km, riskli -> hissedilen 12 km; buzlanma yok (−9 °C)."""
    y = istemci.get("/api/risk/Y19", params={"saat": "07"}).json()
    assert (y["durum"], y["uzunluk_km"], y["hissedilen_km"]) == ("riskli", 8.0, 12.0)
    assert y["aciklamalar"] == ["Toprak yol (+2)", "Kar 24 cm (+1)", "Yüksek geçit: 1980 m (+1)"]


def test_kapali_yolda_buzlanma_ve_gece(istemci):
    """Y19 05:00: kapalı -> hissedilen yok; buzlanma (−11 °C) ve gece kuralı listelenir."""
    y = istemci.get("/api/risk/Y19", params={"saat": "05"}).json()
    assert y["durum"] == "kapali" and y["hissedilen_km"] is None
    assert "Buzlanma: −11 °C (+1)" in y["aciklamalar"]
    assert "Gece kuralı, Valilik kararı (+1)" in y["aciklamalar"]


def test_liste_ve_rota_ayni_kurali_kullanir(istemci):
    """Kartın hissedilen uzaklığı Dijkstra'nın yol maliyetiyle aynıdır: rota toplamı adımların toplamıdır."""
    riskler = {r["id"]: r for r in istemci.get("/api/risk", params={"saat": "07"}).json()}
    for r in riskler.values():
        beklenen = None if r["durum"] == "kapali" else yol_maliyeti(r["uzunluk_km"], r["durum"])
        assert r["hissedilen_km"] == beklenen
    rota = istemci.get("/api/rota", params={"kaynak": "K08", "arac": "4x4", "saat": "07"}).json()
    assert rota["maliyet"] == sum(riskler[y]["hissedilen_km"] for y in rota["yollar"])
