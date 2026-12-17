"""İster 3.2 (Fırat): ajanın akışı. Bu dosya iskelettir; içini 3.2 dolduracak.

`POST /api/sor` her soruda `cevapla(soru, cekirdek, gunluk)` fonksiyonunu çağırır
(bkz. ajan/main.py). Dönen sözlük olduğu gibi JSON cevap olur. Beklenen biçim:

    {
      "soru": "Saat 10:00'da Taşlıyamaç'tan ambulans çıkarsa...",
      "cevap": "<hastane>, <maliyet> birim maliyetle ulaşılır.",
      "rota": ["<yol id>", "<yol id>"],
      "gerekce": ["<yol id> riskli (skor <n>), ...", "..."],
      "hava_verisi": "güncel"
    }

Kullanılabilecek araçlar (ajan/cekirdek.py, anahtar ve log otomatik):
    cekirdek.yerlesimler()                               -> yer adı -> id (ör. Taşlıyamaç -> K06)
    cekirdek.rota(kaynak, arac, saat, hava_kayitlari)    -> hedef, hedef_ad, maliyet, yollar, adimlar
    cekirdek.riskler(saat, hava_kayitlari, yollar=None)  -> her yolun skoru, etkenleri, durumu
Ekip arayüzü:
    ajan/hava_yedegi.py  hava_al(cekirdek, saat) -> (hava kayıtları, "güncel" | "son bilinen ...")  (Merve, 3.5)
    ajan/gerekce.py      gerekce_yaz(rota, riskler) -> ["...", ...]                                 (Merve, 3.3)
Hata: soru anlaşılmazsa `raise SoruCozumlenemedi("...")` (400 döner, ajan çökmez).
Log: `gunluk.adim("soru_cozumlendi", kaynak=..., saat=..., arac=...)` gibi her adımı yazın.
Sayılar (maliyet, skor, durum) yalnızca çekirdekten gelir; yapay zeka sayı üretmez (İster 3.3).
"""
from ajan.cekirdek import CekirdekIstemcisi
from ajan.gunluk import AdimGunlugu


def cevapla(soru: str, cekirdek: CekirdekIstemcisi, gunluk: AdimGunlugu) -> dict:
    raise NotImplementedError("İster 3.2: ajan akışı henüz yazılmadı (ajan/akis.py, cevapla)")
