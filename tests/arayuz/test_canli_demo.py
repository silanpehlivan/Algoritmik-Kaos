"""Canlı demo (KK_DEMO=1, app/demo.py) gerçek tarayıcıda: S1 uygulanmış veri, salt okunur durum formu."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

from app.demo import SALT_OKUNUR
from app.seed import ROOT

sync_api = pytest.importorskip("playwright.sync_api", reason="requirements-arayuz-test.txt kurulu değil")
expect = sync_api.expect


class DemoSunucu:
    def __init__(self, adres):
        self.adres = adres

    def al(self, yol):
        with urllib.request.urlopen(f"{self.adres}/api{yol}", timeout=10) as yanit:
            return json.load(yanit)


@pytest.fixture(scope="module")
def sunucu(tmp_path_factory):
    """Bu dosyada conftest'teki sunucunun yerine demo modunda çalışan sunucu kullanılır."""
    dosya = tmp_path_factory.mktemp("canli_demo") / "kis_kalkani_demo.db"
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    surec = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"],
        cwd=ROOT, env={**os.environ, "KK_DEMO": "1", "KK_DB": str(dosya), "WEB_CONCURRENCY": "1"})
    sunucu = DemoSunucu(f"http://127.0.0.1:{port}")
    try:
        for _ in range(150):
            try:
                sunucu.al("/yollar")
                break
            except urllib.error.URLError:
                time.sleep(0.1)
        else:
            pytest.fail("Demo sunucusu açılmadı")
        yield sunucu
    finally:
        surec.terminate()
        surec.wait(timeout=10)


def test_s1_ile_acilir_durum_formu_hicbir_seyi_degistirmez(sayfa, sunucu):
    expect(sayfa.locator("#ozet")).to_contain_text("11 kapalı")  # 07:00, S1 kapatmaları uygulanmış
    sayfa.click("[data-sekme=rota]")
    expect(sayfa.locator("#s1")).to_contain_text("4 köy, toplam 915 kişi")

    sayfa.click("[data-sekme=yollar]")
    sayfa.click('[data-anahtar="yol:Y01"]')
    sayfa.fill("#detay [name=degistiren]", "Jüri")
    sayfa.fill("#detay [name=gerekce]", "Deneme")
    sayfa.click("#detay .birincil")
    expect(sayfa.locator("#detay form .hata")).to_have_text(SALT_OKUNUR)
    expect(sayfa.locator("#detay .birincil")).to_be_enabled()
    assert sunucu.al("/yollar/Y01")["durum"] == "acik"
    assert sunucu.al("/yollar/Y01/gecmis") == []
