"""İster 1.7: Swagger belgesi API'nin gerçekte döndüğü hata kodlarını gösterir."""
from fastapi.testclient import TestClient

from app import main


def test_swagger_sayfasi_acilir():
    r = TestClient(main.app).get("/docs")
    assert r.status_code == 200 and "swagger-ui" in r.text


def test_belgede_422_yok_400_ve_404_var():
    belge = TestClient(main.app).get("/openapi.json").json()
    cevaplar = {(m.upper(), a): set(i["responses"]) for a, ism in belge["paths"].items() for m, i in ism.items()}
    assert all("422" not in c for c in cevaplar.values())
    assert cevaplar[("PATCH", "/api/yollar/{yol_id}/durum")] == {"200", "400", "404"}
    assert cevaplar[("GET", "/api/yollar")] == {"200", "400"}
    assert cevaplar[("GET", "/api/yerlesimler")] == {"200", "400"}
    assert cevaplar[("GET", "/api/yollar/{yol_id}")] == {"200", "404"}
    assert cevaplar[("GET", "/api/yerlesimler/{yerlesim_id}")] == {"200", "404"}
    assert cevaplar[("GET", "/api/yollar/{yol_id}/gecmis")] == {"200", "404"}
