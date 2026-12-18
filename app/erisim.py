"""S1: Hastaneye ulaşımı kalmayan köyler.

Kural (görev metni): kapalı yol geçilemez, açık ve riskli yollar geçilebilir.
Tüm ilçe merkezlerinde hastane var (yerlesimler.hastane = 1). Hastaneli
yerleşimlerden aynı anda başlayan bir BFS ile ulaşılabilen yerleşimler bulunur;
ulaşılamayan köyler hastanesiz kalmıştır. Hava verisi kullanılmaz.
"""
from collections import deque

from app import depo

GECILEMEZ = {"kapali"}


def hastaneye_ulasamayan_koyler(yerlesimler: list[dict], yollar: list[dict]) -> list[dict]:
    """Çok kaynaklı BFS: bütün hastanelerden aynı anda başlanır.

    Yollar çift yönlü olduğundan "köyden bir hastaneye yol var mı?" sorusu "bir hastaneden köye
    ulaşılıyor mu?" ile aynıdır. Her köy için ayrı arama (16 arama) yerine tek geçişte cevap
    bulunur: O(V + E). Mesafe sorulmadığı için Dijkstra gerekmez; ulaşılabilirlik yeterli.
    """
    komsular: dict[str, list[str]] = {}
    for yol in yollar:
        if yol["durum"] in GECILEMEZ:
            continue
        komsular.setdefault(yol["baslangic"], []).append(yol["bitis"])
        komsular.setdefault(yol["bitis"], []).append(yol["baslangic"])

    kaynaklar = [y["id"] for y in yerlesimler if y["hastane"]]
    ulasilan = set(kaynaklar)          # kuyruğa eklenirken işaretlenir: her düğüm en çok bir kez işlenir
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
    yerlesimler, yollar = depo.graf(conn)
    koyler = hastaneye_ulasamayan_koyler(yerlesimler, yollar)
    return {
        "koyler": [{"id": k["id"], "ad": k["ad"], "ilce": k["ilce"], "nufus": k["nufus"]} for k in koyler],
        "koy_sayisi": len(koyler),
        "toplam_nufus": sum(k["nufus"] or 0 for k in koyler),
    }
