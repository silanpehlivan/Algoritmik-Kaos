"""İster 1.5: aynı anda gelen yol durumu değişiklikleri.

PATCH /api/yollar/{id}/durum eski durumu okuma, aynı durum kontrolü, güncelleme ve
geçmiş kaydını tek bir işlemde (BEGIN IMMEDIATE) yapmalı. Buradaki testler istekleri
threading.Barrier ile tam aynı anda bırakır ve geçmişin tutarlı kaldığını sınar.

Her test kendi geçici veritabanında çalışır; kis_kalkani.db'ye dokunulmaz.
"""
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect
from app.seed import aktar, veri_klasoru

DURUMLAR = ("acik", "riskli", "kapali")


@pytest.fixture
def istemci(tmp_path, monkeypatch):
    conn = connect(tmp_path / "atomik_test.db")
    aktar(conn, veri_klasoru())
    monkeypatch.setattr(main, "conn", conn)  # test bitince eski bağlantı geri gelir
    yield TestClient(main.app, raise_server_exceptions=False)
    conn.close()


def ayni_anda(istekler):
    """[(yol_id, yeni_durum), ...] isteklerini ayrı thread'lerden tam aynı anda gönderir."""
    engel = threading.Barrier(len(istekler), timeout=20)

    def gonder(sira_istek):
        sira, (yol_id, yeni) = sira_istek
        istemci = TestClient(main.app, raise_server_exceptions=False)
        govde = {"yeni_durum": yeni, "degistiren": f"kullanıcı {sira}", "gerekce": f"istek {sira}"}
        engel.wait()
        return istemci.patch(f"/api/yollar/{yol_id}/durum", json=govde)

    with ThreadPoolExecutor(len(istekler)) as havuz:
        return list(havuz.map(gonder, enumerate(istekler)))


def gecmis(istemci, yol_id):
    r = istemci.get(f"/api/yollar/{yol_id}/gecmis")
    assert r.status_code == 200
    return r.json()


def durum(istemci, yol_id):
    return istemci.get(f"/api/yollar/{yol_id}").json()["durum"]


def gecmis_sayisi():
    return main.conn.execute("SELECT COUNT(*) FROM yol_durum_gecmisi").fetchone()[0]


def zincir_tutarli(kayitlar, ilk_durum, son_durum):
    """Her kaydın eski durumu bir öncekinin yeni durumu; son kayıt yolun şu anki durumu."""
    beklenen_eski = ilk_durum
    for k in kayitlar:
        assert k["eski_durum"] == beklenen_eski, f"kayıt {k['id']}: eski {k['eski_durum']}, beklenen {beklenen_eski}"
        assert k["eski_durum"] != k["yeni_durum"]
        beklenen_eski = k["yeni_durum"]
    assert beklenen_eski == son_durum, "son geçmiş kaydı yolun şu anki durumuyla aynı değil"


def basarili_yanit_dogru(r):
    """200 yanıtının biçimi değişmedi: {"yol": {...}, "degisiklik": {...}}."""
    veri = r.json()
    assert set(veri) == {"yol", "degisiklik"}
    assert veri["yol"]["durum"] == veri["degisiklik"]["yeni_durum"]
    assert veri["degisiklik"]["yol_id"] == veri["yol"]["id"]


# ---------- aynı yol, aynı anda ----------

def test_ayni_yol_ayni_anda_farkli_durumlara(istemci):
    yol_id = istemci.get("/api/yollar").json()[0]["id"]
    ilk = durum(istemci, yol_id)
    basarili = 0
    for tur in range(10):
        hedefler = [DURUMLAR[(tur + i) % 3] for i in range(12)]
        for r in ayni_anda([(yol_id, h) for h in hedefler]):
            assert r.status_code in (200, 400), r.text
            if r.status_code == 200:
                basarili_yanit_dogru(r)
                basarili += 1
            else:
                assert "zaten" in r.json()["hata"]
    kayitlar = gecmis(istemci, yol_id)
    assert len(kayitlar) == basarili  # her başarılı değişiklik için tam bir kayıt
    zincir_tutarli(kayitlar, ilk, durum(istemci, yol_id))


def test_ayni_duruma_ayni_anda_tek_kayit(istemci):
    yol_id = istemci.get("/api/yollar", params={"durum": "acik"}).json()[0]["id"]
    beklenen = ["acik"]
    for hedef in ("kapali", "riskli", "acik", "kapali"):
        kodlar = sorted(r.status_code for r in ayni_anda([(yol_id, hedef)] * 12))
        assert kodlar == [200] + [400] * 11, kodlar  # yalnızca biri geçer, diğerleri "zaten"
        beklenen.append(hedef)
    kayitlar = gecmis(istemci, yol_id)
    assert [(k["eski_durum"], k["yeni_durum"]) for k in kayitlar] == list(zip(beklenen, beklenen[1:]))
    assert durum(istemci, yol_id) == "kapali"


# ---------- farklı yollar, aynı anda ----------

def test_farkli_yollar_ayni_anda(istemci):
    yollar = istemci.get("/api/yollar").json()
    hedef = {y["id"]: DURUMLAR[(DURUMLAR.index(y["durum"]) + 1) % 3] for y in yollar}
    yanitlar = ayni_anda(list(hedef.items()))
    assert [r.status_code for r in yanitlar] == [200] * len(yollar)
    for y in yollar:
        assert durum(istemci, y["id"]) == hedef[y["id"]]
        assert [(k["eski_durum"], k["yeni_durum"]) for k in gecmis(istemci, y["id"])] == [(y["durum"], hedef[y["id"]])]
    assert gecmis_sayisi() == len(yollar)


def test_son_gecmis_kaydi_yolun_durumuyla_ayni(istemci):
    yollar = istemci.get("/api/yollar").json()[:5]
    ilk = {y["id"]: y["durum"] for y in yollar}
    for tur in range(4):
        istekler = [(y["id"], DURUMLAR[(tur + i + j) % 3]) for i, y in enumerate(yollar) for j in range(8)]
        assert all(r.status_code in (200, 400) for r in ayni_anda(istekler))
    for y in yollar:
        kayitlar = gecmis(istemci, y["id"])
        assert kayitlar, "en az bir değişiklik bekleniyordu"
        zincir_tutarli(kayitlar, ilk[y["id"]], durum(istemci, y["id"]))


# ---------- başarısız istek geçmişe yazılmaz ----------

def test_ayni_duruma_gecis_400_ve_kayit_yok(istemci):
    yol = istemci.get("/api/yollar").json()[0]
    r = istemci.patch(f"/api/yollar/{yol['id']}/durum",
                      json={"yeni_durum": yol["durum"], "degistiren": "test", "gerekce": "deneme"})
    assert r.status_code == 400 and "hata" in r.json()
    assert gecmis_sayisi() == 0 and durum(istemci, yol["id"]) == yol["durum"]


def test_gecersiz_durum_400_ve_kayit_yok(istemci):
    yol = istemci.get("/api/yollar").json()[0]
    r = istemci.patch(f"/api/yollar/{yol['id']}/durum",
                      json={"yeni_durum": "yarim", "degistiren": "test", "gerekce": "deneme"})
    assert r.status_code == 400 and "hata" in r.json()
    assert gecmis_sayisi() == 0 and durum(istemci, yol["id"]) == yol["durum"]


def test_olmayan_yol_404_ve_kayit_yok(istemci):
    r = istemci.patch("/api/yollar/YOK/durum", json={"yeni_durum": "kapali", "degistiren": "test", "gerekce": "deneme"})
    assert r.status_code == 404 and "hata" in r.json()
    assert gecmis_sayisi() == 0


def test_yazma_hatasinda_geri_alinir(istemci):
    """Geçmiş kaydı yazılamazsa yolun durumu da değişmemeli (rollback)."""
    yol = istemci.get("/api/yollar").json()[0]
    yeni = "kapali" if yol["durum"] != "kapali" else "acik"
    with main.conn:  # gerekçesi ZORLA-HATA olan geçmiş kaydını veritabanı reddetsin
        main.conn.execute(
            "CREATE TRIGGER test_hata BEFORE INSERT ON yol_durum_gecmisi WHEN NEW.gerekce = 'ZORLA-HATA'"
            " BEGIN SELECT RAISE(ABORT, 'test: yazma hatası'); END")
    r = istemci.patch(f"/api/yollar/{yol['id']}/durum",
                      json={"yeni_durum": yeni, "degistiren": "test", "gerekce": "ZORLA-HATA"})
    assert r.status_code == 500
    assert durum(istemci, yol["id"]) == yol["durum"]  # UPDATE geri alındı
    assert gecmis_sayisi() == 0
    # Kilit bırakıldı: sonraki istekler normal çalışır.
    r = istemci.patch(f"/api/yollar/{yol['id']}/durum",
                      json={"yeni_durum": yeni, "degistiren": "test", "gerekce": "normal"})
    assert r.status_code == 200 and gecmis_sayisi() == 1
