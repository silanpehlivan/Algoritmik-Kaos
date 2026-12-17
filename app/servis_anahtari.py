"""İster 3.1: servisler arası paylaşılan anahtar.

Ajan servisi çekirdeğin iç API'sini (/ic/*) çağırırken anahtarı `X-Servis-Anahtari`
başlığında gönderir. Anahtar repoda durmaz; ortamdan şu sırayla okunur:

    SERVIS_ANAHTARI          anahtarın kendisi
    SERVIS_ANAHTARI_DOSYASI  anahtarı içeren dosya (docker compose ilk açılışta rastgele üretir)

Anahtar tanımlı değilse iç API kapalıdır (503): anahtarsız çalışan bir iç API açık kalmaz.
"""
import hmac
import os
from pathlib import Path

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

BASLIK = "X-Servis-Anahtari"

_baslik = APIKeyHeader(
    name=BASLIK,
    auto_error=False,
    scheme_name="ServisAnahtari",
    description="Servisler arası paylaşılan anahtar (SERVIS_ANAHTARI)",
)


def anahtar() -> str | None:
    """Tanımlı anahtar; yoksa None. Her çağrıda yeniden okunur (dosya sonradan oluşabilir)."""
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


def servis_anahtari_dogrula(gelen: str | None = Security(_baslik)) -> None:
    """FastAPI bağımlılığı: başlıktaki anahtar tanımlı anahtarla aynı değilse 401."""
    beklenen = anahtar()
    if beklenen is None:
        raise HTTPException(503, "Servis anahtarı tanımlı değil: SERVIS_ANAHTARI ya da SERVIS_ANAHTARI_DOSYASI ayarlanmalı")
    # Sabit süreli karşılaştırma: yanlış anahtarın kaç karakteri tuttuğu süreden anlaşılmaz.
    if not gelen or not hmac.compare_digest(gelen.encode("utf-8"), beklenen.encode("utf-8")):
        raise HTTPException(401, f"Geçersiz ya da eksik servis anahtarı ({BASLIK} başlığı)")
