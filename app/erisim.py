"""S1: Hastaneye ulaşımı kalmayan köyler.

Kural (görev metni): kapalı yol geçilemez, açık ve riskli yollar geçilebilir.
Tüm ilçe merkezlerinde hastane var (yerlesimler.hastane = 1). Hastaneli
yerleşimlerden aynı anda başlayan bir BFS ile ulaşılabilen yerleşimler bulunur;
ulaşılamayan köyler hastanesiz kalmıştır. Hava verisi kullanılmaz.
"""
from collections import deque

GECILEMEZ = {"kapali"}


def hastaneye_ulasamayan_koyler(yerlesimler: list[dict], yollar: list[dict]) -> list[dict]:
    komsular: dict[str, list[str]] = {}
    for yol in yollar:
        if yol["durum"] in GECILEMEZ:
            continue
        komsular.setdefault(yol["baslangic"], []).append(yol["bitis"])
        komsular.setdefault(yol["bitis"], []).append(yol["baslangic"])

    kaynaklar = [y["id"] for y in yerlesimler if y["hastane"]]
    ulasilan = set(kaynaklar)
    kuyruk = deque(kaynaklar)
    while kuyruk:
        for komsu in komsular.get(kuyruk.popleft(), ()):
            if komsu not in ulasilan:
                ulasilan.add(komsu)
                kuyruk.append(komsu)

    return sorted(
        (y for y in yerlesimler if y["tur"] == "koy" and y["id"] not in ulasilan),
        key=lambda y: y["id"],
    )


def rapor(conn) -> dict:
    """Veritabanındaki güncel yol durumlarına göre S1 raporu."""
    yerlesimler = [dict(r) for r in conn.execute("SELECT id, ad, ilce, tur, hastane, nufus FROM yerlesimler")]
    yollar = [dict(r) for r in conn.execute("SELECT id, baslangic, bitis, durum FROM yollar")]
    koyler = hastaneye_ulasamayan_koyler(yerlesimler, yollar)
    return {
        "koyler": [{"id": k["id"], "ad": k["ad"], "ilce": k["ilce"], "nufus": k["nufus"]} for k in koyler],
        "koy_sayisi": len(koyler),
        "toplam_nufus": sum(k["nufus"] or 0 for k in koyler),
    }
