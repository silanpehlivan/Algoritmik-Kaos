"""Ajan servisinin ayarları. Hepsi ortam değişkeninden okunur; repoda gizli değer yoktur.

    CEKIRDEK_URL             çekirdek servisin adresi (varsayılan http://localhost:8000)
    HAVA_URL                 hava kaynağının adresi (varsayılan {CEKIRDEK_URL}/ic/hava)
    SERVIS_ANAHTARI          servisler arası paylaşılan anahtar
    SERVIS_ANAHTARI_DOSYASI  ya da anahtarı içeren dosya (docker compose üretir)
    ZAMAN_ASIMI_SN           çekirdek ve hava çağrılarında bekleme sınırı (varsayılan 5)
"""
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Ayarlar:
    cekirdek_url: str
    hava_url: str
    servis_anahtari: str | None
    zaman_asimi_sn: float


def servis_anahtari() -> str | None:
    deger = os.environ.get("SERVIS_ANAHTARI", "").strip()
    if deger:
        return deger
    dosya = os.environ.get("SERVIS_ANAHTARI_DOSYASI", "").strip()
    if dosya:
        try:
            return Path(dosya).read_text(encoding="utf-8").strip() or None
        except OSError:
            return None
    return None


def ayarlari_oku() -> Ayarlar:
    cekirdek = os.environ.get("CEKIRDEK_URL", "http://localhost:8000").strip().rstrip("/")
    return Ayarlar(
        cekirdek_url=cekirdek,
        hava_url=os.environ.get("HAVA_URL", "").strip() or f"{cekirdek}/ic/hava",
        servis_anahtari=servis_anahtari(),
        zaman_asimi_sn=float(os.environ.get("ZAMAN_ASIMI_SN", "5")),
    )
