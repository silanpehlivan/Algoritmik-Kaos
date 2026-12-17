"""Ajanın hata türleri. Her biri bir HTTP koduna karşılık gelir; ajan hiçbirinde çökmez,
hepsini {"hata": "...", "istek_id": "..."} biçiminde döner (bkz. ajan/main.py)."""


class AjanHatasi(Exception):
    durum_kodu = 500


class SoruCozumlenemedi(AjanHatasi):
    """Soruda yer, saat ya da araç anlaşılamadı (İster 3.2). -> 400"""
    durum_kodu = 400


class CekirdekErisilemiyor(AjanHatasi):
    """Çekirdek servise bağlanılamadı ya da zaman aşımı. -> 503"""
    durum_kodu = 503


class HavaAlinamadi(AjanHatasi):
    """Hava kaynağından veri alınamadı (İster 3.5 bunu yakalayıp son bilinen veriye döner). -> 503"""
    durum_kodu = 503


class CekirdekHatasi(AjanHatasi):
    """Çekirdek hata kodu döndü. 400/404 olduğu gibi iletilir; 401 (anahtar) ve 5xx -> 502."""

    def __init__(self, cekirdek_kodu: int, mesaj: str, arac: str):
        super().__init__(f"Çekirdek servis hatası ({arac}, {cekirdek_kodu}): {mesaj}")
        self.cekirdek_kodu = cekirdek_kodu
        self.arac = arac
        self.durum_kodu = cekirdek_kodu if cekirdek_kodu in (400, 404) else 502
