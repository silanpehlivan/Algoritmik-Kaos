"""İster 2.1: senaryo günü (15 Ocak 2027) hava verisi.

data/hava.json: 7 ilçe × 24 saat; her kayıtta kar_cm, ruzgar_kmh, sicaklik_c.
Gece 23:00 ve 01:00 gibi saatler de bu günün aynı saat kayıtlarından okunur.
Risk motoru (2.2) bir yolun havasını `hava(ilce, saat)` ile alır.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

HAVA_DOSYASI = Path(__file__).resolve().parent.parent / "data" / "hava.json"
_SAAT = re.compile(r"^(\d{1,2})(?::00)?$")


class GecersizSaat(ValueError):
    pass


class BilinmeyenIlce(ValueError):
    pass


def saat_coz(deger: str | int) -> int:
    """'5', '05', '05:00' ya da 5 -> 5. 0–23 dışı ya da dakikalı saat GecersizSaat verir."""
    if isinstance(deger, int):
        saat = deger
    else:
        m = _SAAT.match(str(deger).strip())
        if m is None:
            raise GecersizSaat(f"Geçersiz saat: {deger} (ör. 05 ya da 05:00)")
        saat = int(m.group(1))
    if not 0 <= saat <= 23:
        raise GecersizSaat(f"Geçersiz saat: {deger} (00–23 arası olmalı)")
    return saat


@lru_cache(maxsize=1)
def _kayitlar() -> dict[tuple[str, int], dict]:
    kayitlar = {}
    for k in json.loads(HAVA_DOSYASI.read_text(encoding="utf-8")):
        saat = int(k["zaman"][11:13])
        kayitlar[(k["ilce"], saat)] = {
            "ilce": k["ilce"],
            "saat": f"{saat:02d}:00",
            "zaman": k["zaman"],
            "kar_cm": k["kar_cm"],
            "ruzgar_kmh": k["ruzgar_kmh"],
            "sicaklik_c": k["sicaklik_c"],
        }
    return kayitlar


def ilceler() -> list[str]:
    return sorted({ilce for ilce, _ in _kayitlar()})


def ilce_coz(ad: str) -> str:
    """Büyük/küçük harf farkını yok sayar: 'hizan' -> 'Hizan'."""
    eslesme = {i.casefold(): i for i in ilceler()}.get(ad.strip().casefold())
    if eslesme is None:
        raise BilinmeyenIlce(f"Bilinmeyen ilçe: {ad} (geçerli: {', '.join(ilceler())})")
    return eslesme


def hava(ilce: str, saat: int) -> dict:
    """Bir ilçenin o saatteki kaydı."""
    return _kayitlar()[(ilce, saat)]


def hava_listesi(ilce: str | None = None, saat: str | int | None = None) -> list[dict]:
    ilce = ilce_coz(ilce) if ilce is not None else None
    saat = saat_coz(saat) if saat is not None else None
    return [
        kayit
        for (i, s), kayit in sorted(_kayitlar().items())
        if (ilce is None or i == ilce) and (saat is None or s == saat)
    ]
