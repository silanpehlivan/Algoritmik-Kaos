"""İster 2.3: bir yerleşimden en yakın hastaneye rota.

Kurallar:
    Standart araç yalnızca açık yolları kullanır.
    4x4 araç (ambulanslar 4x4'tür) açık ve riskli yolları kullanır; kapalı yol kullanılamaz.
    Rota maliyeti = yol uzunluklarının toplamı; riskli yolda uzunluk ×1,5 sayılır.
    En yakın hastane = maliyeti en düşük hastaneye giden rota.
    Hiçbir hastaneye yol yoksa sonuç ULAŞILAMAZ.

Yolların o saatteki durumu risk motorundan (2.2) gelir: `app.risk.yol_durumlari`.
Arama Dijkstra'dır: kaynaktan başlar, ilk çıkan hastane en ucuz olandır.
"""
import heapq

from app.hava import saat_coz
from app.risk import yol_durumlari

ULASILAMAZ = "ULAŞILAMAZ"
ULASILDI = "ULAŞILDI"

KULLANILABILIR = {"standart": {"acik"}, "4x4": {"acik", "riskli"}}
RISKLI_CARPAN = 1.5


class BilinmeyenArac(ValueError):
    pass


def yol_maliyeti(uzunluk_km: float, durum: str) -> float:
    return uzunluk_km * (RISKLI_CARPAN if durum == "riskli" else 1)


def en_yakin_hastane(yerlesimler: list[dict], yollar: list[dict], durumlar: dict[str, str],
                     kaynak: str, arac: str) -> dict:
    """Saf fonksiyon (veritabanı yok).

    yerlesimler: {id, hastane} içeren satırlar; yollar: {id, baslangic, bitis, uzunluk_km};
    durumlar: {yol_id: acik|riskli|kapali} (o saatteki son durum).
    """
    if arac not in KULLANILABILIR:
        raise BilinmeyenArac(f"Geçersiz araç: {arac} (standart ya da 4x4)")
    izinli = KULLANILABILIR[arac]
    hastaneler = {y["id"] for y in yerlesimler if y["hastane"]}

    komsular: dict[str, list[tuple[str, float, dict]]] = {}
    for yol in yollar:
        durum = durumlar[yol["id"]]
        if durum not in izinli:
            continue
        m = yol_maliyeti(yol["uzunluk_km"], durum)
        kenar = {"id": yol["id"], "durum": durum, "uzunluk_km": yol["uzunluk_km"], "maliyet": m}
        # Yollar çift yönlü.
        komsular.setdefault(yol["baslangic"], []).append((yol["bitis"], m, kenar))
        komsular.setdefault(yol["bitis"], []).append((yol["baslangic"], m, kenar))

    # (maliyet, yerleşim id) sırası: eşit maliyette id'ye göre kararlı sonuç.
    kuyruk = [(0.0, kaynak)]
    en_iyi = {kaynak: 0.0}
    onceki: dict[str, tuple[str, dict]] = {}
    while kuyruk:
        maliyet, dugum = heapq.heappop(kuyruk)
        if maliyet > en_iyi[dugum]:
            continue
        if dugum in hastaneler:
            return _sonuc(kaynak, dugum, maliyet, onceki)
        for komsu, m, kenar in komsular.get(dugum, ()):
            yeni = maliyet + m
            if yeni < en_iyi.get(komsu, float("inf")):
                en_iyi[komsu] = yeni
                onceki[komsu] = (dugum, kenar)
                heapq.heappush(kuyruk, (yeni, komsu))

    return {"sonuc": ULASILAMAZ, "hedef": None, "maliyet": None, "yollar": [], "adimlar": []}


def _sonuc(kaynak: str, hedef: str, maliyet: float, onceki: dict) -> dict:
    adimlar = []
    dugum = hedef
    while dugum != kaynak:
        onceki_dugum, kenar = onceki[dugum]
        adimlar.append({**kenar, "nereden": onceki_dugum, "nereye": dugum})
        dugum = onceki_dugum
    adimlar.reverse()
    return {
        "sonuc": ULASILDI,
        "hedef": hedef,
        "maliyet": round(maliyet, 2),
        "yollar": [a["id"] for a in adimlar],
        "adimlar": adimlar,
    }


def rota(conn, kaynak: str, arac: str, saat: str | int, valilik: bool = False) -> dict:
    """Veritabanındaki yerleşim ve yollarla, verilen saatteki durumlara göre en yakın hastane.

    `valilik` açıksa yol durumları S4'ün gece ve çamur kurallarıyla hesaplanır (app/risk.py).
    """
    s = saat_coz(saat)  # geçersizse GecersizSaat
    yerlesimler = [dict(r) for r in conn.execute("SELECT id, ad, hastane FROM yerlesimler")]
    yollar = [dict(r) for r in conn.execute("SELECT id, baslangic, bitis, uzunluk_km FROM yollar")]
    sonuc = en_yakin_hastane(yerlesimler, yollar, yol_durumlari(conn, s, valilik=valilik), kaynak, arac)
    adlar = {y["id"]: y["ad"] for y in yerlesimler}
    return {
        "kaynak": kaynak,
        "kaynak_ad": adlar.get(kaynak),
        "arac": arac,
        "saat": f"{s:02d}:00",
        **sonuc,
        "hedef_ad": adlar.get(sonuc["hedef"]),
    }
