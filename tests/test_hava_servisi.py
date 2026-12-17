"""İster 3.4 / 3.5: hava kaynağı servisi ve docker compose'un ürettiği servis anahtarı."""
import stat

import pytest
from fastapi.testclient import TestClient

from app import hava_servisi
from app.servis_anahtari import anahtar_dosyasi_uret

ANAHTAR = "hava-test-anahtari"
H = {"X-Servis-Anahtari": ANAHTAR}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SERVIS_ANAHTARI", ANAHTAR)
    return TestClient(hava_servisi.app)


def test_health_anahtarsiz(client):
    assert client.get("/health").json() == {"durum": "ok", "servis": "hava", "hava_kaydi": 168}


def test_hava_anahtar_ister(client):
    assert client.get("/hava", params={"saat": "10"}).status_code == 401
    r = client.get("/hava", params={"saat": "10"}, headers=H)
    assert r.status_code == 200 and len(r.json()) == 7 and {k["saat"] for k in r.json()} == {"10:00"}


def test_hava_filtreler_ve_hatalar(client):
    r = client.get("/hava", params={"saat": "05", "ilce": "hizan"}, headers=H).json()
    assert [(k["ilce"], k["kar_cm"], k["ruzgar_kmh"], k["sicaklik_c"]) for k in r] == [("Hizan", 42, 50, -12)]
    assert client.get("/hava", params={"saat": "24"}, headers=H).status_code == 400
    assert client.get("/hava", params={"ilce": "Van"}, headers=H).status_code == 400


def test_anahtar_dosyasi_bir_kez_uretilir(tmp_path):
    dosya = tmp_path / "anahtar" / "servis_anahtari"
    assert anahtar_dosyasi_uret(dosya) is True
    ilk = dosya.read_text(encoding="utf-8")
    assert len(ilk) == 64 and int(ilk, 16) >= 0
    assert stat.S_IMODE(dosya.stat().st_mode) == 0o600  # yalnızca sahibi okur
    assert anahtar_dosyasi_uret(dosya) is False and dosya.read_text(encoding="utf-8") == ilk
