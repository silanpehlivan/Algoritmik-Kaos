"""Mimari sağlamlaştırma: kalıcı veritabanı, depo katmanı, operatör anahtarı."""
import ast
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import depo, main
from app.db import connect
from app.seed import aktar, bos_mu, veri_klasoru

KOK = Path(__file__).resolve().parent.parent
DEGISIKLIK = {"yeni_durum": "kapali", "degistiren": "Operatör", "gerekce": "Çığ riski"}


@pytest.fixture
def db(tmp_path):
    conn = connect(tmp_path / "s.db")
    aktar(conn, veri_klasoru())
    yield conn
    conn.close()


@pytest.fixture
def istemci(db, monkeypatch):
    monkeypatch.setattr(main, "conn", db)
    monkeypatch.delenv("OPERATOR_ANAHTARI", raising=False)
    return TestClient(main.app)


# ---------- Kalıcılık: docker açılışında seed yalnızca boş veritabanını doldurur ----------

def _seed(*arg, db):
    return subprocess.run([sys.executable, "-m", "app.seed", "--db", str(db), *arg],
                          cwd=KOK, capture_output=True, text=True, check=True).stdout


def test_bos_ise_dolu_veritabanina_dokunmaz(tmp_path):
    yol = tmp_path / "kalici.db"
    assert "23 yerleşim, 30 yol aktarıldı" in _seed("--bos-ise", db=yol)   # ilk açılış: aktarır
    conn = connect(yol)
    depo.durum_degistir(conn, "Y01", "kapali", "Operatör", "Çığ")
    conn.close()

    cikti = _seed("--bos-ise", db=yol)                                     # yeniden başlatma
    assert "içe aktarma atlandı" in cikti
    conn = connect(yol)
    assert depo.yol(conn, "Y01")["durum"] == "kapali"
    assert [k["gerekce"] for k in depo.yol_gecmisi(conn, "Y01")] == ["Çığ"]
    conn.close()

    _seed(db=yol)                                                          # bayraksız: baştan kurar
    conn = connect(yol)
    assert depo.yol(conn, "Y01")["durum"] == "acik" and depo.yol_gecmisi(conn, "Y01") == []
    conn.close()


def test_bos_mu(tmp_path):
    conn = connect(tmp_path / "b.db")
    assert bos_mu(conn)
    aktar(conn, veri_klasoru())
    assert not bos_mu(conn)


def test_docker_kalici_hacim_ve_bos_ise():
    assert "app.seed --bos-ise" in (KOK / "Dockerfile").read_text(encoding="utf-8")
    compose = (KOK / "docker-compose.yml").read_text(encoding="utf-8")
    assert "veritabani:/var/lib/kis-kalkani" in compose


# ---------- Depo katmanı: SQL tek yerde ----------

def test_sql_yalnizca_depo_db_ve_seed_icinde():
    """API ve iş mantığı dosyalarında SQL sorgusu yok; hepsi app/depo.py üzerinden."""
    izinli = {"depo.py", "db.py", "seed.py"}
    for dosya in (KOK / "app").glob("*.py"):
        if dosya.name in izinli:
            continue
        for dugum in ast.walk(ast.parse(dosya.read_text(encoding="utf-8"))):
            if isinstance(dugum, ast.Call) and getattr(dugum.func, "attr", None) == "execute":
                ilk = dugum.args[0] if dugum.args else None
                metin = ilk.value if isinstance(ilk, ast.Constant) else ""
                assert metin == "BEGIN IMMEDIATE", f"{dosya.name}: depo dışında SQL: {metin!r}"


def test_durum_degistir_tek_islem(db):
    yol, kayit = depo.durum_degistir(db, "Y05", "riskli", "Ayşe", "Buzlanma")
    assert yol["durum"] == "riskli"
    assert (kayit["eski_durum"], kayit["yeni_durum"], kayit["degistiren"]) == ("acik", "riskli", "Ayşe")
    with pytest.raises(depo.AyniDurum):
        depo.durum_degistir(db, "Y05", "riskli", "Ayşe", "tekrar")
    with pytest.raises(depo.YolBulunamadi):
        depo.durum_degistir(db, "Y99", "kapali", "Ayşe", "yok")
    assert len(depo.yol_gecmisi(db, "Y05")) == 1          # başarısız denemeler geçmişe yazılmadı


def test_siralama_girdisi_sqle_girmez(db):
    with pytest.raises(KeyError):
        depo.yerlesimler(db, sirala="rakim_m; DROP TABLE yollar")
    assert depo.sayilar(db) == (23, 30)


def test_api_ve_ic_rota_ayni_fonksiyon(istemci, monkeypatch):
    monkeypatch.setenv("SERVIS_ANAHTARI", "test-anahtari")
    for kaynak in ("K06", "K04", "K15"):
        api = istemci.get("/api/rota", params={"kaynak": kaynak, "arac": "4x4", "saat": "07"}).json()
        ic = istemci.post("/ic/rota", json={"kaynak": kaynak, "arac": "4x4", "saat": "07"},
                          headers={"X-Servis-Anahtari": "test-anahtari"}).json()
        assert ic.pop("hava_kaynagi") == "cekirdek"
        assert ic == api


# ---------- Operatör anahtarı ----------

def test_operator_anahtari_tanimsizsa_yazma_acik(istemci):
    assert istemci.patch("/api/yollar/Y01/durum", json=DEGISIKLIK).status_code == 200


def test_operator_anahtari_tanimliysa_yazma_ister(istemci, monkeypatch):
    monkeypatch.setenv("OPERATOR_ANAHTARI", "gizli-op")
    assert istemci.patch("/api/yollar/Y01/durum", json=DEGISIKLIK).status_code == 401
    yanlis = {"X-Operator-Anahtari": "yanlis"}
    assert istemci.patch("/api/yollar/Y01/durum", json=DEGISIKLIK, headers=yanlis).status_code == 401
    assert istemci.get("/api/yollar/Y01").json()["durum"] == "acik"       # reddedilen istek yazmadı
    r = istemci.patch("/api/yollar/Y01/durum", json=DEGISIKLIK, headers={"X-Operator-Anahtari": "gizli-op"})
    assert r.status_code == 200 and r.json()["yol"]["durum"] == "kapali"


def test_operator_anahtari_kapatmalari_da_korur(istemci, monkeypatch):
    monkeypatch.setenv("OPERATOR_ANAHTARI", "gizli-op")
    liste = {"kaynak": "AKOM", "kapatilan_yollar": ["Y08"]}
    assert istemci.post("/api/kapatmalar", json=liste).status_code == 401
    assert istemci.post("/api/kapatmalar", json=liste,
                        headers={"X-Operator-Anahtari": "gizli-op"}).status_code == 200


def test_okuma_operator_anahtari_istemez(istemci, monkeypatch):
    monkeypatch.setenv("OPERATOR_ANAHTARI", "gizli-op")
    for adres in ("/api/yollar", "/api/yerlesimler", "/api/risk?saat=07", "/api/yollar/Y01/gecmis"):
        assert istemci.get(adres).status_code == 200, adres


def test_bagimliliklarin_ust_siniri_var():
    for dosya in ("requirements.txt", "ajan/requirements.txt"):
        for satir in (KOK / dosya).read_text(encoding="utf-8").splitlines():
            satir = satir.strip()
            if satir and not satir.startswith(("#", "-r")):
                assert ">=" in satir and "<" in satir, f"{dosya}: {satir}"
