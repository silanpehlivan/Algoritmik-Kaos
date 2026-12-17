"""Arayüz testlerinin ortak parçaları: gerçek tarayıcı, gerçek sunucu, geçici veritabanı.

- Sunucu ayrı bir süreçte ve yalnızca bu testlere ait bir SQLite dosyasıyla açılır (KK_DB).
- Her testten önce o dosya yarışma verisinden baştan kurulur. Testlerdeki yol durumu
  değişiklikleri ne birbirini ne de kis_kalkani.db'yi etkiler.
- OpenStreetMap istekleri engellenir, ses motoru sahtedir: testler internetsiz ve
  hoparlörsüz bir bilgisayarda da aynı sonucu verir.
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

from app.db import connect
from app.seed import ROOT, aktar, veri_klasoru

KURULUM = "pip install -r requirements-arayuz-test.txt && python -m playwright install chromium"

# Tarayıcının ses motorunun yerine geçer. Cümleler kendiliğinden bitmez; test sahteSes.bitir()
# dedikçe ilerler. Böylece "okuma sürerken" ne olduğu zamanlamaya bağlı kalmadan sınanır.
SAHTE_SES = """
(() => {
  const sesler = __SESLER__.map((lang) => ({ lang, name: "Deneme " + lang }));
  const dinleyenler = [];
  window.sahteSes = {
    okunan: [], diller: [], kesilen: 0, simdiki: null, bozuk: false,
    bitir() { const s = this.simdiki; this.simdiki = null; s.onend(); },
    sesEkle(lang) { sesler.push({ lang, name: lang }); dinleyenler.forEach((d) => d()); },
  };
  Object.defineProperty(window, "speechSynthesis", { value: {
    getVoices: () => sesler,
    addEventListener: (ad, d) => dinleyenler.push(d),
    cancel() { if (sahteSes.simdiki) sahteSes.kesilen++; sahteSes.simdiki = null; },
    speak(s) {
      sahteSes.okunan.push(s.text);
      sahteSes.diller.push(s.lang);
      sahteSes.simdiki = s;
      if (!sahteSes.bozuk) queueMicrotask(() => { if (sahteSes.simdiki === s) s.onstart(); });
    },
  } });
  window.SpeechSynthesisUtterance = function (metin) { this.text = metin; };
})();
"""
SES_DESTEGI_YOK = "Object.defineProperty(window, 'speechSynthesis', { value: undefined });"


class Sunucu:
    """Test sunucusu. durum_degistir(), ekranı açık olmayan başka bir yetkilinin yerine geçer."""

    def __init__(self, adres, db):
        self.adres = adres
        self.db = db

    def al(self, yol):
        with urllib.request.urlopen(f"{self.adres}/api{yol}", timeout=10) as yanit:
            return json.load(yanit)

    def gonder(self, metot, yol, govde):
        istek = urllib.request.Request(
            f"{self.adres}/api{yol}", method=metot,
            data=json.dumps(govde).encode(), headers={"Content-Type": "application/json"})
        urllib.request.urlopen(istek, timeout=10).close()

    def durum_degistir(self, yol_id, yeni_durum, degistiren="Başka Yetkili", gerekce="Çığ düştü"):
        self.gonder("PATCH", f"/yollar/{yol_id}/durum",
                    {"yeni_durum": yeni_durum, "degistiren": degistiren, "gerekce": gerekce})


def veriyi_kur(db):
    conn = connect(db)
    aktar(conn, veri_klasoru())
    conn.close()


@pytest.fixture(scope="session")
def _acik_sunucu(tmp_path_factory):
    db = tmp_path_factory.mktemp("arayuz") / "arayuz_test.db"
    veriyi_kur(db)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    surec = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"],
        cwd=ROOT, env={**os.environ, "KK_DB": str(db)})
    sunucu = Sunucu(f"http://127.0.0.1:{port}", db)
    try:
        for _ in range(150):
            try:
                sunucu.al("/yollar")
                break
            except urllib.error.URLError:
                time.sleep(0.1)
        else:
            pytest.fail("Test sunucusu açılmadı")
        yield sunucu
    finally:
        surec.terminate()
        surec.wait(timeout=10)


@pytest.fixture
def sunucu(_acik_sunucu):
    veriyi_kur(_acik_sunucu.db)
    return _acik_sunucu


# Modül başına bir tarayıcı: Playwright'ın olay döngüsü, sonra çalışan backend testlerine kalmasın.
@pytest.fixture(scope="module")
def tarayici():
    sync_api = pytest.importorskip("playwright.sync_api", reason=KURULUM)
    with sync_api.sync_playwright() as p:
        # Playwright'ın Chromium'u yoksa bilgisayardaki Chrome, o da yoksa Edge kullanılır.
        for secenek in ({}, {"channel": "chrome"}, {"channel": "msedge"}):
            try:
                tarayici = p.chromium.launch(**secenek)
                break
            except sync_api.Error:
                continue
        else:
            pytest.skip(f"Tarayıcı bulunamadı. Kurulum: {KURULUM}")
        yield tarayici
        tarayici.close()


@pytest.fixture
def sayfa_ac(tarayici, sunucu):
    """Uygulamayı yeni bir tarayıcı oturumunda açar ve listeler yüklenince sayfayı döndürür.

    sesler: cihazdaki ses dilleri; None ise tarayıcı sesli okumayı hiç desteklemiyor.
    karolar: harita altlığı isteklerine verilecek yanıt; varsayılan olarak hepsi başarısız.
    hareketsiz: kullanıcı işletim sisteminde animasyonları kapatmış; harita beklemeden yerine oturur.
    Test bitince sayfada hiç JavaScript hatası oluşmadığı da denetlenir.
    """
    oturumlar, hatalar = [], []

    def ac(genislik=1366, yukseklik=768, sesler=("tr-TR",), karolar=lambda rota: rota.abort(), hazirlik="",
           hareketsiz=False):
        oturum = tarayici.new_context(viewport={"width": genislik, "height": yukseklik}, locale="tr-TR",
                                      reduced_motion="reduce" if hareketsiz else "no-preference")
        oturumlar.append(oturum)
        oturum.set_default_timeout(5000)
        oturum.route("https://tile.openstreetmap.org/**", karolar)
        oturum.add_init_script(
            SES_DESTEGI_YOK if sesler is None else SAHTE_SES.replace("__SESLER__", json.dumps(list(sesler))))
        if hazirlik:
            oturum.add_init_script(hazirlik)
        sayfa = oturum.new_page()
        sayfa.on("pageerror", lambda hata: hatalar.append(str(hata)))
        sayfa.clock.install()  # 15 saniyelik yenilemeyi beklemeden ileri sarabilmek için
        sayfa.goto(sunucu.adres)
        sayfa.locator("#yerlesim-liste .satir").first.wait_for()
        # Açılıştaki yakınlaştırma animasyonu bitsin; o sırada Leaflet tıklamaları yok sayar.
        sayfa.wait_for_function("""() => {
            const yer = document.querySelector("#harita .isaret").getBoundingClientRect().x;
            const durdu = window.oncekiYer === yer;
            window.oncekiYer = yer;
            return durdu;
        }""", polling=150)
        return sayfa

    yield ac
    for oturum in oturumlar:
        oturum.close()
    assert not hatalar, f"Sayfada JavaScript hatası: {hatalar}"


@pytest.fixture
def sayfa(sayfa_ac):
    return sayfa_ac()


@pytest.fixture
def arka_plan_yenilemesi():
    """Uygulamanın 15 saniyede bir yaptığı yenilemeyi hemen tetikler."""
    return lambda sayfa: sayfa.clock.fast_forward(15_000)
