"""Canlı ortam korumaları (app/guvenlik.py): başlıklar, istek sınırı, gövde ve alan sınırları."""
import pytest
from fastapi.testclient import TestClient

from app import guvenlik, main
from app.seed import aktar, veri_klasoru


@pytest.fixture
def istemci(monkeypatch):
    aktar(main.conn, veri_klasoru())
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("ISTEMCI_IP_BASLIGI", raising=False)
    monkeypatch.setattr(guvenlik.time, "monotonic", lambda: 0.0)  # pencere test ortasında değişmesin
    main.app.middleware_stack = None  # sayaçlar her testte sıfırdan başlasın
    yield TestClient(main.app)
    main.app.middleware_stack = None


@pytest.mark.parametrize("adres", ["/", "/api/yollar", "/static/stil.css", "/api/yollar/YOK"])
def test_guvenlik_basliklari_her_cevapta_var(istemci, adres):
    h = istemci.get(adres).headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert "unsafe-inline" not in h["content-security-policy"]


def test_baska_siteye_cors_izni_yok(istemci):
    r = istemci.get("/api/yollar", headers={"Origin": "https://baska.example"})
    assert "access-control-allow-origin" not in r.headers


def test_istek_siniri_429_ve_health_serbest(istemci, monkeypatch):
    monkeypatch.setenv("ISTEK_SINIRI", "2")
    kodlar = [istemci.get("/api/yollar").status_code for _ in range(3)]
    assert kodlar == [200, 200, 429]
    r = istemci.get("/api/yollar")
    assert r.json()["hata"] and r.headers["retry-after"] and r.headers["x-frame-options"] == "DENY"
    assert istemci.get("/health").status_code == 200


def test_yazma_siniri_anahtar_denemesini_keser_okumayi_kesmez(istemci, monkeypatch):
    monkeypatch.setenv("YAZMA_SINIRI", "2")
    monkeypatch.setenv("OPERATOR_ANAHTARI", "dogru")
    govde = {"yeni_durum": "kapali", "degistiren": "a", "gerekce": "b"}
    kodlar = [istemci.patch("/api/yollar/Y01/durum", json=govde, headers={"X-Operator-Anahtari": f"y{i}"}).status_code
              for i in range(3)]
    assert kodlar == [401, 401, 429]
    assert istemci.get("/api/yollar").status_code == 200


def test_renderda_her_istemci_ayri_sayilir(istemci, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("ISTEK_SINIRI", "1")

    def kod(ip=None):
        return istemci.get("/api/yollar", headers={"CF-Connecting-IP": ip} if ip else {}).status_code

    assert [kod("1.1.1.1"), kod("1.1.1.1"), kod("2.2.2.2")] == [200, 429, 200]
    assert [kod(), kod()] == [200, 200]  # başlık yoksa vekilin IP'si herkes adına sayılmaz


def test_buyuk_govde_413(istemci):
    def parcali():  # Content-Length göndermez
        for _ in range(3):
            yield b"x" * (guvenlik.AZAMI_GOVDE // 2)

    assert istemci.post("/api/kapatmalar", content=parcali()).status_code == 413


def test_uzun_gerekce_400(istemci):
    govde = {"yeni_durum": "kapali", "degistiren": "a", "gerekce": "b" * 501}
    assert istemci.patch("/api/yollar/Y01/durum", json=govde).status_code == 400


def test_health_veritabani_hatasinin_ayrintisini_gostermez(istemci, monkeypatch):
    def bozuk(_):
        raise main.sqlite3.OperationalError("gizli ayrıntı")

    monkeypatch.setattr(main.depo, "sayilar", bozuk)
    r = istemci.get("/health")
    assert r.status_code == 503 and "gizli" not in r.text
