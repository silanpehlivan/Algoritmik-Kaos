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

from app import depo
from app.hava import saat_coz
from app.risk import etken_aciklamalari, yol_durumlari

ULASILAMAZ = "ULAŞILAMAZ"
ULASILDI = "ULAŞILDI"

KULLANILABILIR = {"standart": {"acik"}, "4x4": {"acik", "riskli"}}
RISKLI_CARPAN = 1.5


class BilinmeyenArac(ValueError):
    pass


def yol_maliyeti(uzunluk_km: float, durum: str) -> float:
    return uzunluk_km * (RISKLI_CARPAN if durum == "riskli" else 1)


def hissedilen_uzaklik(uzunluk_km: float, durum: str) -> float | None:
    """Yol bilgi kartındaki "hissedilen uzaklık": rotanın bu yola verdiği ağırlık (km cinsinden).

    Açık yolda gerçek uzunluk, riskli yolda ×1,5 (yavaş ve dikkatli sürüş), kapalı yolda None
    (geçilemez). Dijkstra'nın kullandığı `yol_maliyeti` ile aynı kuraldır; kart ile rota çelişmez.
    """
    return None if durum == "kapali" else round(yol_maliyeti(uzunluk_km, durum), 2)


def yol_karti(r: dict) -> dict:
    """Risk sonucuna yol bilgi kartı alanlarını ekler (ek geliştirme; /api/risk ve /ic/risk).

    hissedilen_km  rotanın bu yola verdiği ağırlık: açıkta gerçek km, riskli ×1,5, kapalıda None
    aciklamalar    puan getiren etkenlerin okunur hali ("Toprak yol (+2)", "Buzlanma: −11 °C (+1)")
    """
    return {**r, "hissedilen_km": hissedilen_uzaklik(r["uzunluk_km"], r["durum"]),
            "aciklamalar": etken_aciklamalari(r)}


def en_yakin_hastane(yerlesimler: list[dict], yollar: list[dict], durumlar: dict[str, str],
                     kaynak: str, arac: str) -> dict:
    """Saf fonksiyon (veritabanı yok).

    yerlesimler: {id, hastane} içeren satırlar; yollar: {id, baslangic, bitis, uzunluk_km};
    durumlar: {yol_id: acik|riskli|kapali} (o saatteki son durum).

    Algoritma: tek kaynaklı Dijkstra, ilk hastanede erken çıkış. Kenar ağırlıkları negatif
    olmadığı için kuyruktan bir düğüm çıktığında ona giden en ucuz yol kesinleşmiştir; bu yüzden
    kuyruktan çıkan ilk hastane en ucuz (en yakın) hastanedir, diğerlerine bakmaya gerek yoktur.
    Karmaşıklık O((V + E) log V); V = 23 yerleşim, E = 30 yol.
    """
    if arac not in KULLANILABILIR:
        raise BilinmeyenArac(f"Geçersiz araç: {arac} (standart ya da 4x4)")
    izinli = KULLANILABILIR[arac]
    hastaneler = {y["id"] for y in yerlesimler if y["hastane"]}

    # Komşuluk listesi yalnızca aracın kullanabileceği yollarla kurulur: kapalı yol (ve standart
    # araç için riskli yol) grafa hiç girmez. Böylece arama sırasında ayrıca kontrol gerekmez.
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
        # Tembel silme: heapq'da "önceliği azalt" yok. Daha ucuz yol bulununca düğüm yeniden
        # eklenir; eski (pahalı) kayıt kuyruktan çıktığında burada atlanır.
        if maliyet > en_iyi[dugum]:
            continue
        if dugum in hastaneler:
            return _sonuc(kaynak, dugum, maliyet, onceki)
        for komsu, m, kenar in komsular.get(dugum, ()):
            yeni = maliyet + m
            if yeni < en_iyi.get(komsu, float("inf")):   # gevşetme (relaxation)
                en_iyi[komsu] = yeni
                onceki[komsu] = (dugum, kenar)              # yolu sonradan geriye izlemek için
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


def rota(conn, kaynak: str, arac: str, saat: str | int,
         hava_kayitlari: dict[str, dict] | None = None) -> dict:
    """Veritabanındaki yerleşim ve yollarla, verilen saatteki durumlara göre en yakın hastane.

    /api/rota ve /ic/rota (ajan) aynı fonksiyonu kullanır. `hava_kayitlari` ({ilçe: kayıt})
    verilirse durumlar o havayla hesaplanır (İster 3.5); eksik ilçe varsa EksikHava.
    """
    s = saat_coz(saat)  # geçersizse GecersizSaat
    durumlar = yol_durumlari(conn, s, hava_kayitlari)
    yerlesimler, yollar = depo.graf(conn)
    sonuc = en_yakin_hastane(yerlesimler, yollar, durumlar, kaynak, arac)
    adlar = {y["id"]: y["ad"] for y in yerlesimler}
    return {
        "kaynak": kaynak,
        "kaynak_ad": adlar.get(kaynak),
        "arac": arac,
        "saat": f"{s:02d}:00",
        **sonuc,
        "hedef_ad": adlar.get(sonuc["hedef"]),
    }


def kalkis_saatleri(conn, kaynak: str, arac: str, baslangic: str | int = 0) -> dict:
    """Ek geliştirme: en güvenli kalkış saati. Gün boyu her saat için `rota` hesaplanır.

    Karar desteği sorusu: "Bu köyden ne zaman çıkarsak hastaneye ulaşırız, en ucuz ne zaman?"
    Sayılar yine risk motoru (2.2) ve Dijkstra'dan (2.3) gelir; burada yalnızca 24 sonuç karşılaştırılır.

        en_erken  `baslangic` saatinden (dahil) itibaren ulaşılabilen ilk saat
        en_ucuz   gün içinde maliyeti en düşük saat; eşitlikte erken olan
    Ulaşılabilen saat yoksa ikisi de None, `oneri` bunu söyler.
    """
    bas = saat_coz(baslangic)
    saatler = []
    for s in range(24):
        r = rota(conn, kaynak, arac, s)
        saatler.append({k: r[k] for k in ("saat", "sonuc", "hedef", "hedef_ad", "maliyet", "yollar")})
    ulasilan = [x for x in saatler if x["sonuc"] == ULASILDI]
    en_erken = next((x for x in ulasilan if int(x["saat"][:2]) >= bas), None)
    en_ucuz = min(ulasilan, key=lambda x: (x["maliyet"], x["saat"]), default=None)
    return {
        "kaynak": kaynak,
        "kaynak_ad": (depo.yerlesim(conn, kaynak) or {}).get("ad"),
        "arac": arac,
        "baslangic": f"{bas:02d}:00",
        "en_erken": en_erken,
        "en_ucuz": en_ucuz,
        "ulasilabilir_saat": len(ulasilan),
        "saatler": saatler,
    }


def _sayi(x: float) -> str:
    return f"{x:g}".replace(".", ",")


def kalkis_onerisi_metni(s: dict) -> str:
    """Kalkış saati sonucunun tek cümlelik özeti (arayüz ve sesli okuma için).

    Yer adına ek getirilmez ("Sarıçiçek'ten" / "Mutki'den" ünlü uyumu gerektirir); ad başa yazılır.
    """
    ad = s["kaynak_ad"] or s["kaynak"]
    arac = "4x4 ambulans" if s["arac"] == "4x4" else "standart araç"
    e, u = s["en_erken"], s["en_ucuz"]
    if u is None:
        return f"{ad}, {arac}: gün boyunca hiçbir saatte hastaneye ulaşılamıyor."
    if u["hedef"] == s["kaynak"]:
        return f"{ad}: hastane bu yerleşimde, yola çıkmaya gerek yok."
    if e is None:
        return (f"{ad}, {arac}: {s['baslangic']} ve sonrasında ulaşım yok. Gün içinde en ucuz saat "
                f"{u['saat']} ({u['hedef_ad']}, maliyet {_sayi(u['maliyet'])}).")
    metin = f"{ad}, {arac}: en erken kalkış saati {e['saat']} ({e['hedef_ad']}, maliyet {_sayi(e['maliyet'])})."
    if u["saat"] != e["saat"]:
        metin += f" En ucuz saat {u['saat']} ({u['hedef_ad']}, maliyet {_sayi(u['maliyet'])})."
    return metin
