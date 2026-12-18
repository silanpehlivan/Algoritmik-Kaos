"""İster 3.2: doğal dildeki sorudan yer, saat ve araç tipini çıkaran kural tabanlı çözümleyici.

    "Saat 10:00'da Taşlıyamaç'tan ambulans çıkarsa hangi hastaneye gider?"
        -> Sorgu(kaynak="K06", kaynak_ad="Taşlıyamaç", saat=10, arac="4x4")

Yapay zeka anahtarı yoksa ya da yapay zeka cevap veremezse ajan bunu kullanır. Yalnızca
soruyu çözümler; hiçbir sayı (maliyet, skor, durum) hesaplamaz. Yer adları çekirdekten
(`cekirdek.yerlesimler()`) gelir, burada sabit bir liste yoktur.
"""
import re
from dataclasses import dataclass, field

from ajan.hatalar import SoruCozumlenemedi

_HARF = str.maketrans("çğıöşüâîû×’‘`´", "cgiosuaiux''''")


def sadelestir(metin: str) -> str:
    """Türkçe büyük/küçük harf ve şapkalı harf farklarını kaldırır: "Taşlıyamaç'TAN" -> "taslıyamac'tan"."""
    return metin.replace("I", "ı").replace("İ", "i").lower().translate(_HARF)


@dataclass
class Sorgu:
    kaynak: str
    kaynak_ad: str
    saat: int
    arac: str  # "standart" | "4x4"
    yontem: str = "kural"  # "kural" | "yapay_zeka"
    varsayimlar: list[str] = field(default_factory=list)


# ---------- yer ----------

# Çıkma eki (-dan/-den/-tan/-ten, kaynaştırmalı -ndan/-nden) yerin kaynak olduğunu gösterir;
# bulunma eki (-da/-de/-ta/-te, -daki/-deki) ikinci sırada gelir.
_EK = r"(?P<ek>'?(?:[a-z]*))(?:\s+(?P<tur>koy\w*|ilce\w*|merkez\w*))?"
_TUR_KOKU = re.compile(r"^(?:koyu|koy|ilcesi|ilce|merkezi|merkez)")
_CIKMA = re.compile(r"^'?n?(?:dan|den|tan|ten)")
_BULUNMA = re.compile(r"^'?n?(?:da|de|ta|te)(?:ki)?$")
_ID = re.compile(r"(?<![a-z0-9])k(\d{2})(?![0-9])")
# Merkez yerleşimin halk arasındaki adı ("Bitlis'ten" -> Bitlis Merkez); yalnızca başka yer yoksa.
_TAKMA_AD = {"bitlis": "M"}


def yer_bul(soru: str, yerlesimler: list[dict]) -> tuple[dict, list[str]]:
    """Sorudaki kaynak yerleşim. Birden çok yer geçiyorsa çıkma eki alan ("...'tan") seçilir."""
    metin = sadelestir(soru)
    adaylar: dict[str, int] = {}  # yerleşim id -> öncelik (küçük olan önce)
    for y in sorted(yerlesimler, key=lambda y: -len(y["ad"])):  # "Bitlis Merkez" "Merkez"den önce
        desen = re.compile(r"(?<![a-z0-9])" + re.escape(sadelestir(y["ad"])) + _EK)
        for e in desen.finditer(metin):
            ek = e.group("ek")
            if e.group("tur") and not ek:  # "Taşlıyamaç köyünden": ek "köy" kelimesinde
                ek = _TUR_KOKU.sub("", e.group("tur"))
            oncelik = 0 if _CIKMA.match(ek) else 1 if _BULUNMA.match(ek) else 2 if not ek or ek.startswith("'") else None
            if oncelik is not None:  # "tatvanlı" gibi kelimenin parçası olan eşleşmeler sayılmaz
                adaylar[y["id"]] = min(oncelik, adaylar.get(y["id"], 9))
            metin = metin[:e.start()] + " " * (e.end() - e.start()) + metin[e.end():]
    kimlikler = {y["id"].lower(): y["id"] for y in yerlesimler}
    for e in _ID.finditer(metin):
        if f"k{e.group(1)}" in kimlikler:
            adaylar.setdefault(kimlikler[f"k{e.group(1)}"], 2)
    varsayimlar: list[str] = []
    if not adaylar:
        for takma, yid in _TAKMA_AD.items():
            if re.search(r"(?<![a-z])" + takma + r"(?:'|\b)", metin) and yid in {y["id"] for y in yerlesimler}:
                adaylar[yid] = 2
                varsayimlar.append(f"'{takma.title()}' Bitlis Merkez olarak anlaşıldı")
    if not adaylar:
        raise SoruCozumlenemedi("Soruda bilinen bir yerleşim adı yok (ör. Taşlıyamaç, K06)")
    en_iyi = min(adaylar.values())
    secilen = [yid for yid, o in adaylar.items() if o == en_iyi]
    if len(secilen) > 1:
        adlar = ", ".join(sorted(y["ad"] for y in yerlesimler if y["id"] in secilen))
        raise SoruCozumlenemedi(f"Soruda birden çok yerleşim var ({adlar}); hangisinden çıkılacağını "
                                "\"...'dan\" ekiyle belirtin")
    return next(y for y in yerlesimler if y["id"] == secilen[0]), varsayimlar


# ---------- saat ----------

_SAAT_DAKIKA = re.compile(r"(?<![\d:.])(\d{1,2})[:.](\d{2})(?![\d:.])")
_SAAT_KELIME = re.compile(r"\bsaat\s*(\d{1,2})(?![\d:.])")
_SAAT_EKLI = re.compile(r"(?<![\w:.])(\d{1,2})\s*'?\s*(?:da|de|ta|te)\b")
_SAAT_DILIMLI = re.compile(r"\b(sabah|ogleden sonra|aksam|gece)\s+(?:saat\s*)?(\d{1,2})(?!\d)")


def saat_bul(soru: str) -> int:
    """Sorudaki saat (0-23). Veri saatlik olduğu için dakika 00 olmalı."""
    metin = sadelestir(soru)
    dakika = 0
    if e := _SAAT_DAKIKA.search(metin):
        saat, dakika = int(e.group(1)), int(e.group(2))
    elif e := (_SAAT_KELIME.search(metin) or _SAAT_DILIMLI.search(metin) or _SAAT_EKLI.search(metin)):
        saat = int(e.group(e.lastindex))
    elif re.search(r"\bgece\s*yarisi", metin):
        return 0
    elif re.search(r"\b(?:oglen|ogle\s*vakti|ogle)\b", metin):
        return 12
    else:
        raise SoruCozumlenemedi("Soruda saat yok (ör. \"saat 10:00'da\")")
    dilim = _SAAT_DILIMLI.search(metin)
    if dilim and int(dilim.group(2)) == saat:
        if dilim.group(1) in ("ogleden sonra", "aksam") and 1 <= saat < 12:
            saat += 12
        elif dilim.group(1) == "gece" and 6 <= saat <= 12:
            saat = (saat + 12) % 24
    if saat > 23 or dakika > 59:
        raise SoruCozumlenemedi(f"Geçersiz saat: {saat:02d}:{dakika:02d} (0-23 arası olmalı)")
    if dakika:
        raise SoruCozumlenemedi(f"Hava verisi saatlik; {saat:02d}:{dakika:02d} yerine {saat:02d}:00 "
                                f"ya da {(saat + 1) % 24:02d}:00 için sorun")
    return saat


# ---------- araç ----------

_DORT_CEKER = re.compile(r"\b(?:ambulans\w*|4\s*x\s*4|dort\s*ceker|4\s*ceker|arazi\s*arac\w*|cip\w*|jip\w*)")
_STANDART = re.compile(r"\b(?:standart|normal\s*arac\w*|sivil\s*arac\w*|binek\w*|otomobil\w*|araba\w*|taksi\w*"
                       r"|minibus\w*|otobus\w*)")


def arac_bul(soru: str) -> tuple[str, list[str]]:
    """Ambulans / 4x4 / arazi aracı -> "4x4"; araba / standart -> "standart"; hiçbiri yoksa standart (varsayılan)."""
    metin = sadelestir(soru)
    dort, standart = bool(_DORT_CEKER.search(metin)), bool(_STANDART.search(metin))
    if dort and standart:
        raise SoruCozumlenemedi("Soruda hem 4x4 (ambulans) hem standart araç geçiyor; birini belirtin")
    if dort:
        return "4x4", []
    if standart:
        return "standart", []
    return "standart", ["araç belirtilmedi, standart araç varsayıldı"]


def coz(soru: str, yerlesimler: list[dict]) -> Sorgu:
    yer, yer_notu = yer_bul(soru, yerlesimler)
    arac, arac_notu = arac_bul(soru)
    return Sorgu(kaynak=yer["id"], kaynak_ad=yer["ad"], saat=saat_bul(soru), arac=arac,
                 varsayimlar=yer_notu + arac_notu)
