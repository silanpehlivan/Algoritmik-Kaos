"""İster 3.2: soruyu yapay zekayla çözümleme (isteğe bağlı).

`ANTHROPIC_API_KEY` tanımlıysa ve `anthropic` paketi kuruluysa soru Claude'a çözümletilir:
model yalnızca yer id'sini, saati ve araç tipini seçer (yapılandırılmış çıktı). Hiçbir sayı
(maliyet, skor, durum) hesaplatılmaz: onlar çekirdekten gelir (İster 3.3).

Anahtar yoksa, paket yoksa, çağrı başarısız olursa, model reddederse ya da seçtiği değerler
geçersizse `None` döner ve ajan kural tabanlı çözümleyiciye (ajan/cozumleme.py) geçer.
Anahtar repoya girmez; .env ya da ortam değişkeninden okunur ve loga yazılmaz.

    ANTHROPIC_API_KEY   yapay zeka anahtarı (yoksa yalnızca kural tabanlı çözümleme)
    YZ_MODELI           model (varsayılan claude-opus-5-5)
    YZ_ZAMAN_ASIMI_SN   çağrı zaman sınırı (varsayılan 20)
"""
import os
import time
from typing import Literal

from pydantic import BaseModel, Field

from ajan.cozumleme import Sorgu
from ajan.gunluk import AdimGunlugu

VARSAYILAN_MODEL = "claude-opus-5-5"

SISTEM = """Bitlis kış yolları karar destek sisteminin soru çözümleyicisisin.
Kullanıcının Türkçe sorusundan yalnızca üç bilgiyi çıkar; hiçbir hesap yapma, rota ya da hastane önerme.
- kaynak_id: yolculuğun başladığı yerleşimin id'si, yalnızca aşağıdaki listeden. Soruda birden çok yer
  varsa "-dan/-den" ekli olanı seç. Emin değilsen null.
- saat: 0-23 arası tam saat ("akşam 8" = 20, "gece 2" = 2). Saat yoksa null. dakika: dakikası (yoksa 0).
- arac: ambulans, 4x4, arazi aracı, dört çeker -> "4x4"; araba, otomobil, standart araç -> "standart";
  belirtilmemişse null.
Yerleşimler:
{liste}"""


class YzCozumu(BaseModel):
    kaynak_id: str | None = Field(description="Başlangıç yerleşiminin id'si (listeden) ya da null")
    saat: int | None = Field(description="0-23 arası saat ya da null")
    dakika: int = Field(default=0, description="Dakika; soruda yoksa 0")
    arac: Literal["standart", "4x4"] | None = Field(description="Araç tipi ya da null")


def yz_ile_coz(soru: str, yerlesimler: list[dict], gunluk: AdimGunlugu, istemci=None) -> Sorgu | None:
    """Claude ile çözümleme; olmazsa None (ajan kural tabanlı çözümlemeye geçer). `istemci` testler içindir."""
    if istemci is None:
        if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
            return None
        try:
            import anthropic
        except ImportError:
            gunluk.adim("yapay_zeka_atlandi", neden="anthropic paketi kurulu değil")
            return None
        istemci = anthropic.Anthropic(timeout=float(os.environ.get("YZ_ZAMAN_ASIMI_SN", "20")), max_retries=1)

    model = os.environ.get("YZ_MODELI", "").strip() or VARSAYILAN_MODEL
    liste = "\n".join(f"{y['id']}: {y['ad']} ({y['ilce']}, {'ilçe merkezi' if y['tur'] == 'merkez' else 'köy'})"
                      for y in yerlesimler)
    baslangic = time.perf_counter()
    try:
        cevap = istemci.messages.parse(
            model=model,
            max_tokens=4096,
            system=SISTEM.format(liste=liste),
            messages=[{"role": "user", "content": soru}],
            output_config={"effort": "low"},
            output_format=YzCozumu,
        )
    except Exception as e:  # ağ, kimlik, kota...: ajan çökmez, kurallara geçer
        gunluk.adim("yapay_zeka_hatasi", model=model, hata=type(e).__name__, cagri_ms=_ms(baslangic))
        return None
    cozum = getattr(cevap, "parsed_output", None)
    gunluk.adim("yapay_zeka_cagrisi", model=model, durdurma=getattr(cevap, "stop_reason", None),
                cagri_ms=_ms(baslangic), cozum=cozum.model_dump() if cozum else None)
    if getattr(cevap, "stop_reason", None) == "refusal" or cozum is None:
        return None

    # Model yalnızca seçer; seçtikleri burada denetlenir, geçersizse kurallara geçilir.
    yer = next((y for y in yerlesimler if y["id"] == cozum.kaynak_id), None)
    if yer is None or cozum.saat is None or not 0 <= cozum.saat <= 23 or cozum.dakika:
        gunluk.adim("yapay_zeka_reddedildi", neden="geçersiz ya da eksik çözüm")
        return None
    varsayimlar = [] if cozum.arac else ["araç belirtilmedi, standart araç varsayıldı"]
    return Sorgu(kaynak=yer["id"], kaynak_ad=yer["ad"], saat=cozum.saat, arac=cozum.arac or "standart",
                 yontem="yapay_zeka", varsayimlar=varsayimlar)


def _ms(baslangic: float) -> float:
    return round((time.perf_counter() - baslangic) * 1000, 1)
