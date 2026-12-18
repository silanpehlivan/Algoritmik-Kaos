"""İster 3.5 (Merve): hava verisi alınamazsa ajan son bilinen veriyle devam eder.

    kayitlar, hava_verisi = hava_al(cekirdek, saat)

Kaynak cevap verirse kayıtlar denetlenir, saat başına önbelleğe yazılır ve `hava_verisi`
"güncel" olur. Kaynağa ulaşılamazsa (servis kapalı, bağlantı ya da DNS hatası, zaman aşımı,
5xx, boş ya da bozuk cevap) önbellekteki son tam kayıt döner: aynı saatin kaydı varsa o,
yoksa en son alınan kayıt. `hava_verisi` o zaman "son bilinen (10:00 verisi)" olur; kayıtların
ait olduğu saat değiştirilmez. Önbellek boşsa HavaAlinamadi yükselir (ajan 503 döner, çökmez):
hava, risk ya da rota uydurulmaz.

Kesintide loglanan adımlar: hava_kesintisi (istenen saat, hata türü), ardından
son_bilinen_hava_kullanildi (kaynak saat, alınma zamanı) ya da hava_yedegi_yok.

Ajan açılışta `onbellegi_doldur` ile her saatin havasını bir kez alır (ajan/main.py). Böylece hava
kaynağı ilk sorudan önce kesilse de cevap son bilinen veriyle verilir; önbellek ancak kaynağa
açılışta da hiç ulaşılamadıysa boş kalır.

Riski ve rotayı çekirdek bu kayıtlarla yeniden hesaplar (ajan risk hesaplamaz):
    cekirdek.riskler(saat, hava_kayitlari=kayitlar)
    cekirdek.rota(kaynak, arac, saat, hava_kayitlari=kayitlar)
"""
import copy
import math
import re
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone

from ajan.cekirdek import CekirdekIstemcisi
from ajan.hatalar import HavaAlinamadi, SoruCozumlenemedi

GUNCEL = "güncel"
OLCUMLER = ("kar_cm", "ruzgar_kmh", "sicaklik_c")
_SAAT = re.compile(r"^(\d{1,2})(?::00)?$")


class GecersizHavaVerisi(ValueError):
    """Kaynak cevap verdi ama kayıtlar kullanılamaz (eksik ilçe, eksik alan, başka saat...)."""


@dataclass(frozen=True)
class SaklananHava:
    saat: int                 # verinin ait olduğu saat, 0-23
    kayitlar: list[dict]
    alinma_zamani: datetime   # kaynaktan başarıyla alındığı an (UTC)
    sira: int                 # kaçıncı başarılı alım: "en son alınan" bununla bulunur

    @property
    def kaynak_saat(self) -> str:
        return f"{self.saat:02d}:00"


class HavaOnbellegi:
    """Saat başına son başarılı tam hava kaydı. Aynı anda gelen isteklerde kilitle korunur.

    Bir kez görülen ilçelerin hepsi sonraki kayıtlarda da bulunmalıdır: eksik ilçeli bir cevap
    önbelleğe girmez, eldeki tam kaydı bozmaz.
    """

    def __init__(self):
        self._kilit = threading.Lock()
        self._saatler: dict[int, SaklananHava] = {}
        self._ilceler: frozenset[str] = frozenset()
        self._sira = 0

    def kaydet(self, saat: int, kayitlar: list[dict]) -> SaklananHava:
        ilceler = frozenset(k["ilce"] for k in kayitlar)
        with self._kilit:
            eksik = self._ilceler - ilceler
            if eksik:
                raise GecersizHavaVerisi(f"Hava kaydı eksik ilçe: {', '.join(sorted(eksik))}")
            self._sira += 1
            saklanan = SaklananHava(saat, copy.deepcopy(kayitlar), datetime.now(timezone.utc), self._sira)
            self._saatler[saat] = saklanan
            self._ilceler |= ilceler
            return saklanan

    def son_bilinen(self, saat: int) -> SaklananHava | None:
        """O saatin kaydı; yoksa en son alınan kayıt; hiç yoksa None. Kopya döner."""
        with self._kilit:
            saklanan = self._saatler.get(saat) or max(self._saatler.values(), key=lambda s: s.sira, default=None)
            if saklanan is None:
                return None
            return SaklananHava(saklanan.saat, copy.deepcopy(saklanan.kayitlar), saklanan.alinma_zamani, saklanan.sira)

    def temizle(self) -> None:
        with self._kilit:
            self._saatler.clear()
            self._ilceler = frozenset()
            self._sira = 0


ONBELLEK = HavaOnbellegi()  # ajan süreci boyunca tek önbellek; testler kendi önbelleğini verebilir


def hava_al(cekirdek: CekirdekIstemcisi, saat: str | int, *,
            onbellek: HavaOnbellegi | None = None) -> tuple[list[dict], str]:
    """(hava kayıtları, cevaptaki `hava_verisi` metni). Kaynak kesikse son bilinen; o da yoksa HavaAlinamadi."""
    onbellek = ONBELLEK if onbellek is None else onbellek
    s = saat_coz(saat)
    try:
        kayitlar = kayitlari_denetle(cekirdek.hava(f"{s:02d}"), s)
        onbellek.kaydet(s, kayitlar)
    except (HavaAlinamadi, GecersizHavaVerisi) as hata:
        return _son_bilinen(cekirdek, onbellek, s, hata)
    # Başarılı alımda ayrı adım yazılmaz: çağrı `arac_cagrisi`, sonucu akışın (ajan/akis.py)
    # `hava_alindi` adımında görünür. Ayrı adım yalnızca kesintide yazılır.
    return kayitlar, GUNCEL


def _son_bilinen(cekirdek: CekirdekIstemcisi, onbellek: HavaOnbellegi, saat: int,
                 hata: Exception) -> tuple[list[dict], str]:
    istenen = f"{saat:02d}:00"
    cekirdek.gunluk.adim("hava_kesintisi", istenen_saat=istenen, hata_turu=hata_turu(hata), hata=str(hata))
    yedek = onbellek.son_bilinen(saat)
    if yedek is None:
        cekirdek.gunluk.adim("hava_yedegi_yok", istenen_saat=istenen)
        raise HavaAlinamadi(f"Hava verisi alınamadı ve daha önce alınmış hava verisi yok; {istenen} için "
                            "risk ve rota hesaplanmadı.") from hata
    cekirdek.gunluk.adim("son_bilinen_hava_kullanildi", istenen_saat=istenen, kaynak_saat=yedek.kaynak_saat,
                         alinma_zamani=yedek.alinma_zamani.isoformat(timespec="seconds"),
                         kayit_sayisi=len(yedek.kayitlar))
    return yedek.kayitlar, f"son bilinen ({yedek.kaynak_saat} verisi)"


def onbellegi_doldur(cekirdek: CekirdekIstemcisi, *, onbellek: HavaOnbellegi | None = None,
                     saatler: Iterable[int] = range(24)) -> list[int]:
    """Her saatin havasını kaynaktan bir kez alıp önbelleğe yazar; yazılan saatleri döner.

    Ajan açılışta çağırır: hava kaynağı ilk sorudan önce kesilse de son bilinen veri hazır olur.
    Önbellekte zaten olan saat (bir soru daha önce aldıysa) yeniden alınmaz; bozuk gelen saat
    atlanır, önbellekteki kaydı bozmaz. Hiçbir saat yazılmadan kaynağa ulaşılamazsa HavaAlinamadi
    yükselir (çağıran sonra yeniden dener).
    """
    onbellek = ONBELLEK if onbellek is None else onbellek
    yazilan: list[int] = []
    for s in saatler:
        eldeki = onbellek.son_bilinen(s)
        if eldeki is not None and eldeki.saat == s:
            continue
        try:
            onbellek.kaydet(s, kayitlari_denetle(cekirdek.hava(f"{s:02d}"), s))
        except GecersizHavaVerisi:
            continue
        except HavaAlinamadi:
            if not yazilan:
                raise
            continue
        yazilan.append(s)
    return yazilan


def saat_coz(saat: str | int) -> int:
    """10, "10", "10:00" -> 10. 0-23 dışı ya da dakikalı saat SoruCozumlenemedi (400)."""
    if isinstance(saat, bool):
        raise SoruCozumlenemedi(f"Geçersiz saat: {saat}")
    if isinstance(saat, int):
        deger = saat
    else:
        m = _SAAT.match(str(saat).strip())
        if m is None:
            raise SoruCozumlenemedi(f"Geçersiz saat: {saat} (ör. 10 ya da 10:00)")
        deger = int(m.group(1))
    if not 0 <= deger <= 23:
        raise SoruCozumlenemedi(f"Geçersiz saat: {saat} (00-23 arası olmalı)")
    return deger


def kayitlari_denetle(kayitlar, saat: int) -> list[dict]:
    """Kaynağın cevabı kullanılabilir mi: boş değil, her ilçe bir kez, ölçümler sayı, saat doğru."""
    if not isinstance(kayitlar, list) or not kayitlar:
        raise GecersizHavaVerisi("Hava kaydı yok")
    gorulen = set()
    for k in kayitlar:
        if not isinstance(k, dict):
            raise GecersizHavaVerisi("Hava kaydı sözlük değil")
        ilce = k.get("ilce")
        if not isinstance(ilce, str) or not ilce.strip():
            raise GecersizHavaVerisi("Hava kaydında ilçe adı yok")
        if ilce.casefold() in gorulen:
            raise GecersizHavaVerisi(f"Hava kaydı bir ilçe için birden çok kez geldi: {ilce}")
        gorulen.add(ilce.casefold())
        for alan in OLCUMLER:
            deger = k.get(alan)
            if isinstance(deger, bool) or not isinstance(deger, (int, float)) or not math.isfinite(deger):
                raise GecersizHavaVerisi(f"{ilce}: {alan} eksik ya da sayı değil")
        if k["kar_cm"] < 0 or k["ruzgar_kmh"] < 0 or not -90 <= k["sicaklik_c"] <= 60:
            raise GecersizHavaVerisi(f"{ilce}: ölçüm olası aralığın dışında")
        kayit_saati = _kayit_saati(k)
        if kayit_saati is not None and kayit_saati != saat:
            raise GecersizHavaVerisi(f"{ilce}: kayıt {kayit_saati:02d}:00 saatine ait, istenen {saat:02d}:00")
    return copy.deepcopy(kayitlar)


def _kayit_saati(k: dict) -> int | None:
    if "saat" in k:
        m = _SAAT.match(str(k["saat"]).strip())
        if m is None:
            raise GecersizHavaVerisi(f"{k['ilce']}: saat okunamadı ({k['saat']})")
        return int(m.group(1))
    zaman = k.get("zaman")
    if isinstance(zaman, str) and len(zaman) >= 13 and zaman[10] == "T" and zaman[11:13].isdigit():
        return int(zaman[11:13])
    return None


def hata_turu(hata: Exception) -> str:
    """Logdaki hata türü: zincirin kökü (ConnectError, ReadTimeout...) ve varsa HTTP kodu."""
    zincir = [hata]
    while zincir[-1].__cause__ is not None:
        zincir.append(zincir[-1].__cause__)
    kod = next((h.cekirdek_kodu for h in zincir if hasattr(h, "cekirdek_kodu")), None)
    return type(zincir[-1]).__name__ + (f" {kod}" if kod else "")
