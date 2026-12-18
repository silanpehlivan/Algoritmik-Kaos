"""İster 3.5 (Merve): hava verisi alınamazsa son bilinen veriyle devam. Bu dosya iskelettir.

Şimdilik yalnızca güncel veriyi alır; hava kaynağına ulaşılamazsa `cekirdek.hava` HavaAlinamadi
fırlatır ve ajan 503 döner. 3.5 burada son başarılı hava verisini saklayıp kesintide onu
dönecek ve ikinci değeri "son bilinen (...)" yapacak. Çekirdek riski ve rotayı bu kayıtlarla
hesaplar: cekirdek.rota(..., hava_kayitlari=kayitlar), cekirdek.riskler(..., hava_kayitlari=kayitlar).
"""
from ajan.cekirdek import CekirdekIstemcisi

GUNCEL = "güncel"


def hava_al(cekirdek: CekirdekIstemcisi, saat: str | int) -> tuple[list[dict], str]:
    """(hava kayıtları, cevaptaki `hava_verisi` metni)."""
    return cekirdek.hava(saat), GUNCEL
