"""Ek geliştirme: ısı haritası (GET /api/erisim-haritasi)."""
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
    monkeypatch.delenv("VALILIK_KURALLARI", raising=False)
    yield TestClient(main.app)
    conn.close()


def test_her_yerlesim_rota_ile_ayni(istemci):
    harita = istemci.get("/api/erisim-haritasi", params={"saat": "05", "arac": "4x4"}).json()
    assert len(harita) == 23
    for x in harita:
        r = istemci.get("/api/rota", params={"kaynak": x["kaynak"], "arac": "4x4", "saat": "05"}).json()
        assert (x["sonuc"], x["hedef"], x["maliyet"]) == (r["sonuc"], r["hedef"], r["maliyet"])


def test_s6_ile_tutarli(istemci):
    bul = lambda saat: next(x for x in istemci.get("/api/erisim-haritasi", params={"saat": saat}).json() if x["kaynak"] == "K08")
    assert bul("05")["sonuc"] == "ULAŞILAMAZ" and bul("06")["maliyet"] == 33 and bul("07")["maliyet"] == 29


def test_gecersiz_saat(istemci):
    assert istemci.get("/api/erisim-haritasi", params={"saat": "25"}).status_code == 400
