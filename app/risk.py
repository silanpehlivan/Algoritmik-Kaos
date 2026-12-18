"""İster 2.2: risk motoru.

Her yolun riski, yolun hava_bolgesi ilçesinin o saatteki havasıyla hesaplanır.
Puanlar toplanır:

    Yol tipi   asfalt / stabilize / toprak            0 / 1 / 2
    Kar        10–29 / 30–49 / 50 cm ve üzeri         +1 / +2 / +3
    Rüzgâr     40–59 / 60 km/s ve üzeri               +1 / +2
    Rakım      yolun en yüksek noktası 1800 m ve üzeri +1
    Buzlanma   sıcaklık −10 °C ve altı                +1

S4, Valilik kararı (iki ek kural; diğer kurallar aynen geçerli):
    Gece       22:00–06:00 (22:00 dahil, 06:00 hariç), en yüksek rakım 1800 m ve üzeri +1
    Çamur      toprak yolda sıcaklık 0 °C'nin üzerinde                     +1
VALILIK_KURALLARI=0 ortam değişkeni bu iki kuralı kapatır (Modül 2 örnekleri karardan önceki
kurallarla hesaplanmıştır; testleri bu ayarla doğrulanır).

Skor 0–2 açık, 3–4 riskli, 5 ve üzeri kapalı.
Manuel durum (yollar.durum): elle kapalı yapılan yol hava ne olursa olsun kapalı;
elle riskli işaretlenen yol skoru ne olursa olsun en az riskli.

Hava normalde data/hava.json'dan okunur. İster 3.5 için hava kayıtları dışarıdan da
verilebilir (ajanın elindeki son bilinen hava): `hava_kayitlari` = {ilçe: kayıt}.
Puanlar ve durumlar yine burada, aynı kurallarla hesaplanır.
"""
import os

from app import depo
from app.hava import hava, saat_coz

TIP_PUANI = {"asfalt": 0, "stabilize": 1, "toprak": 2}
SIRA = {"acik": 0, "riskli": 1, "kapali": 2}
YOL_ALANLARI = ("id", "baslangic", "bitis", "uzunluk_km", "tip", "en_yuksek_rakim_m", "hava_bolgesi")


class EksikHava(ValueError):
    """Dışarıdan verilen hava kayıtlarında bazı yolların ilçesi yok."""


# Eşikler büyükten küçüğe denetlenir: önce ">= 50" bakılmazsa 60 cm kar ">= 10" koşuluna takılıp
# +1 alır (S3'teki hatalardan biri buydu). Sınır değerler dahildir: tam 30 cm +2 alır.
def kar_puani(kar_cm: float) -> int:
    return 3 if kar_cm >= 50 else 2 if kar_cm >= 30 else 1 if kar_cm >= 10 else 0


def ruzgar_puani(ruzgar_kmh: float) -> int:
    return 2 if ruzgar_kmh >= 60 else 1 if ruzgar_kmh >= 40 else 0


def rakim_puani(en_yuksek_rakim_m: float) -> int:
    return 1 if en_yuksek_rakim_m >= 1800 else 0


def buzlanma_puani(sicaklik_c: float) -> int:
    return 1 if sicaklik_c <= -10 else 0


def valilik_kurallari_acik() -> bool:
    """S4: gece ve çamur kuralları yürürlükte mi? Varsayılan evet; VALILIK_KURALLARI=0 kapatır."""
    return os.environ.get("VALILIK_KURALLARI", "1").strip() != "0"


def gece_saati_mi(saat: int) -> bool:
    """22:00 dahil, 06:00 hariç: 22, 23, 0, 1, 2, 3, 4, 5."""
    return saat >= 22 or saat < 6


def gece_puani(saat: int, en_yuksek_rakim_m: float) -> int:
    """S4 gece kuralı: gece saatinde en yüksek rakımı 1800 m ve üzeri olan yola +1."""
    return 1 if gece_saati_mi(saat) and en_yuksek_rakim_m >= 1800 else 0


def camur_puani(tip: str, sicaklik_c: float) -> int:
    """S4 çamur kuralı: toprak yolda sıcaklık 0 °C'nin üzerindeyse (0 dahil değil) +1."""
    return 1 if tip == "toprak" and sicaklik_c > 0 else 0


def etkenler(yol: dict, kayit: dict, saat: int | None = None) -> dict[str, int]:
    """Skorun etken etken dökümü. Gece kuralı için `saat` gerekir (verilmezse gece puanı 0)."""
    valilik = valilik_kurallari_acik()
    return {
        "yol_tipi": TIP_PUANI[yol["tip"]],
        "kar": kar_puani(kayit["kar_cm"]),
        "ruzgar": ruzgar_puani(kayit["ruzgar_kmh"]),
        "rakim": rakim_puani(yol["en_yuksek_rakim_m"]),
        "buzlanma": buzlanma_puani(kayit["sicaklik_c"]),
        "gece": gece_puani(saat, yol["en_yuksek_rakim_m"]) if valilik and saat is not None else 0,
        "camur": camur_puani(yol["tip"], kayit["sicaklik_c"]) if valilik else 0,
    }


def risk_skoru(yol: dict, kayit: dict, saat: int | None = None) -> int:
    return sum(etkenler(yol, kayit, saat).values())


def skordan_durum(skor: int) -> str:
    return "acik" if skor <= 2 else "riskli" if skor <= 4 else "kapali"


def son_durum(hesaplanan: str, manuel: str) -> str:
    """Manuel kapalı her zaman kapalı; manuel riskli en az riskli; manuel açık hesabı değiştirmez."""
    if manuel == "kapali":
        return "kapali"
    if manuel == "riskli":
        return max(hesaplanan, "riskli", key=SIRA.__getitem__)
    return hesaplanan


def yol_riski(yol: dict, saat: int, kayit: dict | None = None) -> dict:
    """Bir yolun verilen saatteki skoru ve durumu. `yol` yollar tablosundan bir satır.

    `kayit` verilirse (kar_cm, ruzgar_kmh, sicaklik_c) hava.json yerine o kullanılır.
    """
    if kayit is None:
        kayit = hava(yol["hava_bolgesi"], saat)
    dokum = etkenler(yol, kayit, saat)
    skor = sum(dokum.values())
    hesaplanan = skordan_durum(skor)
    return {
        **{alan: yol[alan] for alan in YOL_ALANLARI},
        "saat": f"{saat:02d}:00",
        "hava": {k: kayit[k] for k in ("kar_cm", "ruzgar_kmh", "sicaklik_c")},
        "etkenler": dokum,
        "skor": skor,
        "hesaplanan_durum": hesaplanan,
        "manuel_durum": yol["durum"],
        "durum": son_durum(hesaplanan, yol["durum"]),
    }


def tum_yollarin_riski(conn, saat: str | int, hava_kayitlari: dict[str, dict] | None = None) -> list[dict]:
    """Veritabanındaki tüm yollar için `yol_riski`. Saat '07', '7', '07:00' ya da 7 olabilir.

    `hava_kayitlari` ({ilçe: kayıt}) verilirse hava.json yerine o kullanılır; her yolun
    ilçesi bulunmalıdır, eksikse EksikHava.
    """
    s = saat_coz(saat)
    yollar = depo.risk_icin_yollar(conn)
    if hava_kayitlari is None:
        return [yol_riski(y, s) for y in yollar]
    eksik = sorted({y["hava_bolgesi"] for y in yollar} - set(hava_kayitlari))
    if eksik:
        raise EksikHava(f"Hava kaydı eksik ilçe: {', '.join(eksik)}")
    return [yol_riski(y, s, hava_kayitlari[y["hava_bolgesi"]]) for y in yollar]


def yol_durumlari(conn, saat: str | int, hava_kayitlari: dict[str, dict] | None = None) -> dict[str, str]:
    """Rota (2.3) için: {yol_id: o saatteki son durum}."""
    return {r["id"]: r["durum"] for r in tum_yollarin_riski(conn, saat, hava_kayitlari)}


TIP_ADI = {"asfalt": "Asfalt", "stabilize": "Stabilize", "toprak": "Toprak"}


def etken_aciklamalari(r: dict) -> list[str]:
    """`yol_riski` sonucunu insanın okuyacağı maddelere çevirir (yol bilgi kartı için).

    Yalnızca puan getiren etkenler yazılır; her madde hangi ölçümden geldiğini söyler.
    Örnek: ["Toprak yol (+2)", "Kar 29 cm (+1)", "Buzlanma: −11 °C (+1)", ...]
    """
    e, h = r["etkenler"], r["hava"]
    maddeler = [f"{TIP_ADI.get(r['tip'], r['tip'])} yol" + (f" (+{e['yol_tipi']})" if e["yol_tipi"] else "")]
    if e["kar"]:
        maddeler.append(f"Kar {h['kar_cm']:g} cm (+{e['kar']})")
    if e["ruzgar"]:
        maddeler.append(f"Rüzgâr {h['ruzgar_kmh']:g} km/s (+{e['ruzgar']})")
    if e["rakim"]:
        maddeler.append(f"Yüksek geçit: {r['en_yuksek_rakim_m']} m (+{e['rakim']})")
    if e["buzlanma"]:
        maddeler.append(f"Buzlanma: {h['sicaklik_c']:g} °C (+{e['buzlanma']})".replace("-", "−"))
    if e.get("gece"):
        maddeler.append(f"Gece kuralı, Valilik kararı (+{e['gece']})")
    if e.get("camur"):
        maddeler.append(f"Çamur: toprak yol, {h['sicaklik_c']:g} °C (+{e['camur']})")
    if r["manuel_durum"] != "acik":
        maddeler.append(f"Operatör kararı: {r['manuel_durum']}")
    return maddeler
