"""İster 1.6: GET /api/yerlesimler/{id}

Her test kendi geçici veritabanında çalışır; kis_kalkani.db'ye ve durum geçmişine dokunulmaz.
"""
import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect
from app.seed import aktar, veri_klasoru


@pytest.fixture
def client(tmp_path, monkeypatch):
    conn = connect(tmp_path / "detay_test.db")
    aktar(conn, veri_klasoru())
    monkeypatch.setattr(main, "conn", conn)  # test bitince eski bağlantı kendiliğinden geri gelir
    yield TestClient(main.app)
    conn.close()


def test_detay_temel_bilgiler(client):
    for y in client.get("/api/yerlesimler").json():
        r = client.get(f"/api/yerlesimler/{y['id']}")
        assert r.status_code == 200
        assert {k: r.json()[k] for k in y} == y


def test_bagli_yollar_iki_uctan_da_bulunur(client):
    yollar = client.get("/api/yollar").json()
    for y in client.get("/api/yerlesimler").json():
        detay = client.get(f"/api/yerlesimler/{y['id']}").json()
        beklenen = {r["id"] for r in yollar if y["id"] in (r["baslangic"], r["bitis"])}
        assert {r["id"] for r in detay["bagli_yollar"]} == beklenen


def test_komsuluk_karsilikli(client):
    """A, B'nin komşusuysa B de A'nın komşusudur."""
    komsular = {
        y["id"]: {k["id"] for k in client.get(f"/api/yerlesimler/{y['id']}").json()["komsular"]}
        for y in client.get("/api/yerlesimler").json()
    }
    for a, liste in komsular.items():
        assert a not in liste
        assert all(a in komsular[b] for b in liste)


def test_iki_yol_ayni_komsuya_gitse_de_komsu_tekrarlanmaz(client):
    yol = client.get("/api/yollar").json()[0]
    a, b = yol["baslangic"], yol["bitis"]
    with main.conn:  # aynı iki yerleşim arasına ters yönde ikinci yol
        main.conn.execute(
            "INSERT INTO yollar VALUES ('TEST', ?, ?, 5, 'asfalt', 1500, 'Merkez', 'acik')", (b, a))
    detay = client.get(f"/api/yerlesimler/{a}").json()
    assert {"TEST", yol["id"]} <= {r["id"] for r in detay["bagli_yollar"]}
    assert [k["id"] for k in detay["komsular"]].count(b) == 1


def test_olmayan_yerlesim_detayi_404(client):
    r = client.get("/api/yerlesimler/YOK")
    assert r.status_code == 404 and "hata" in r.json()
