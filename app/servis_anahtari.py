"""İster 3.1: servisler arası paylaşılan anahtar.

Ajan servisi çekirdeğin iç API'sini (/ic/*) çağırırken anahtarı `X-Servis-Anahtari`
başlığında gönderir. Anahtar repoda durmaz; ortamdan şu sırayla okunur:

    SERVIS_ANAHTARI          anahtarın kendisi
    SERVIS_ANAHTARI_DOSYASI  anahtarı içeren dosya (docker compose ilk açılışta rastgele üretir)

Anahtar tanımlı değilse iç API kapalıdır (503): anahtarsız çalışan bir iç API açık kalmaz.
"""
import hmac
import os
import secrets
import sys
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
    # Sabit süreli karşılaştırma: yanlış anahtarın kaç karakteri tuttuğu süreden anlaşılmaz
    # (zamanlama saldırısı). Düz `==` ilk farklı karakterde durur ve bunu sızdırır.
    if not gelen or not hmac.compare_digest(gelen.encode("utf-8"), beklenen.encode("utf-8")):
        raise HTTPException(401, f"Geçersiz ya da eksik servis anahtarı ({BASLIK} başlığı)")


# ---------- Operatör anahtarı: dış API'de yazan uç noktalar ----------
#
# Yol durumunu değiştirmek (PATCH /api/yollar/{id}/durum) ve AKOM kapatma listesini uygulamak
# (POST /api/kapatmalar) sahadaki kararları değiştirir. OPERATOR_ANAHTARI tanımlıysa bu uç noktalar
# `X-Operator-Anahtari` başlığını ister (yoksa ya da yanlışsa 401); okuma uç noktaları açık kalır.
# Tanımlı değilse (yerel geliştirme, yarışma demosu) yazma da açıktır.

OPERATOR_BASLIGI = "X-Operator-Anahtari"

_operator_basligi = APIKeyHeader(
    name=OPERATOR_BASLIGI,
    auto_error=False,
    scheme_name="OperatorAnahtari",
    description="Yol durumunu değiştiren uç noktalar için operatör anahtarı (OPERATOR_ANAHTARI tanımlıysa)",
)


def operator_anahtari() -> str | None:
    return os.environ.get("OPERATOR_ANAHTARI", "").strip() or None


def operator_dogrula(gelen: str | None = Security(_operator_basligi)) -> None:
    """FastAPI bağımlılığı: OPERATOR_ANAHTARI tanımlıysa başlıktaki anahtar onunla aynı olmalı, yoksa 401."""
    beklenen = operator_anahtari()
    if beklenen is None:
        return
    if not gelen or not hmac.compare_digest(gelen.encode("utf-8"), beklenen.encode("utf-8")):
        raise HTTPException(401, f"Bu işlem için operatör anahtarı gerekli ({OPERATOR_BASLIGI} başlığı)")


def anahtar_dosyasi_uret(yol: Path) -> bool:
    """Dosya yoksa rastgele bir anahtar yazar (yalnızca sahibi okuyabilir). Yazdıysa True.

    docker compose'daki `anahtar` servisi bunu ilk açılışta bir kez çalıştırır; anahtar
    paylaşılan hacimde kalır, çekirdek, hava ve ajan servisleri aynı dosyayı okur.
    """
    if yol.exists() and yol.read_text(encoding="utf-8").strip():
        return False
    yol.parent.mkdir(parents=True, exist_ok=True)
    tanitici = os.open(yol, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(tanitici, "w", encoding="utf-8") as f:
        f.write(secrets.token_hex(32))
    return True


if __name__ == "__main__":
    # python -m app.servis_anahtari /anahtar/servis_anahtari
    hedef = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SERVIS_ANAHTARI_DOSYASI", ""))
    if not str(hedef):
        sys.exit("Kullanım: python -m app.servis_anahtari <anahtar dosyası>")
    print(f"{hedef}: yeni servis anahtarı üretildi" if anahtar_dosyasi_uret(hedef)
          else f"{hedef}: servis anahtarı zaten var")
