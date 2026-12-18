"""İster 2.2: risk motoru.

Her yolun riski, yolun hava_bolgesi ilçesinin o saatteki havasıyla hesaplanır.
Puanlar toplanır:

    Yol tipi   asfalt / stabilize / toprak            0 / 1 / 2
    Kar        10–29 / 30–49 / 50 cm ve üzeri         +1 / +2 / +3
    Rüzgâr     40–59 / 60 km/s ve üzeri               +1 / +2
    Rakım      yolun en yüksek noktası 1800 m ve üzeri +1
    Buzlanma   sıcaklık −10 °C ve altı                +1

Skor 0–2 açık, 3–4 riskli, 5 ve üzeri kapalı.
Manuel durum (yollar.durum): elle kapalı yapılan yol hava ne olursa olsun kapalı;
elle riskli işaretlenen yol skoru ne olursa olsun en az riskli.

S4 (Bitlis Valiliği kararı): `valilik=True` verilince iki kural daha eklenir. Varsayılan
kapalıdır; böylece Modül 2'nin organizatör örnekleri (data/ornek_testler.json) değişmez.

    Gece       22:00–06:00 arası (22:00 dahil, 06:00 hariç), en yüksek nokta 1800 m ve üzeri  +1
    Çamur      toprak yolda sıcaklık 0 °C'nin üzerinde                                         +1

Hava normalde data/hava.json'dan okunur. İster 3.5 için hava kayıtları dışarıdan da
verilebilir (ajanın elindeki son bilinen hava): `hava_kayitlari` = {ilçe: kayıt}.
Puanlar ve durumlar yine burada, aynı kurallarla hesaplanır.
"""
from app.hava import hava, saat_coz

TIP_PUANI = {"asfalt": 0, "stabilize": 1, "toprak": 2}
SIRA = {"acik": 0, "riskli": 1, "kapali": 2}
YOL_ALANLARI = ("id", "baslangic", "bitis", "uzunluk_km", "tip", "en_yuksek_rakim_m", "hava_bolgesi")


class EksikHava(ValueError):
    """Dışarıdan verilen hava kayıtlarında bazı yolların ilçesi yok."""


def kar_puani(kar_cm: float) -> int:
    return 3 if kar_cm >= 50 else 2 if kar_cm >= 30 else 1 if kar_cm >= 10 else 0


def ruzgar_puani(ruzgar_kmh: float) -> int:
    return 2 if ruzgar_kmh >= 60 else 1 if ruzgar_kmh >= 40 else 0


def rakim_puani(en_yuksek_rakim_m: float) -> int:
    return 1 if en_yuksek_rakim_m >= 1800 else 0


def buzlanma_puani(sicaklik_c: float) -> int:
    return 1 if sicaklik_c <= -10 else 0


def gece_puani(en_yuksek_rakim_m: float, saat: int) -> int:
    """S4: 22:00–06:00 arası (22 dahil, 6 hariç) yüksek (1800 m ve üzeri) yollara +1."""
    return 1 if (saat >= 22 or saat < 6) and en_yuksek_rakim_m >= 1800 else 0


def camur_puani(tip: str, sicaklik_c: float) -> int:
    """S4: toprak yolda sıcaklık 0 °C'nin üzerindeyse +1."""
    return 1 if tip == "toprak" and sicaklik_c > 0 else 0


def etkenler(yol: dict, kayit: dict, saat: int | None = None, valilik: bool = False) -> dict[str, int]:
    """Skorun etken etken dökümü. `valilik` açıksa S4'ün gece ve çamur kuralları da eklenir."""
    dokum = {
        "yol_tipi": TIP_PUANI[yol["tip"]],
        "kar": kar_puani(kayit["kar_cm"]),
        "ruzgar": ruzgar_puani(kayit["ruzgar_kmh"]),
        "rakim": rakim_puani(yol["en_yuksek_rakim_m"]),
        "buzlanma": buzlanma_puani(kayit["sicaklik_c"]),
    }
    if valilik:
        if saat is None:
            raise ValueError("Valilik kuralları için saat gerekli")
        dokum["gece"] = gece_puani(yol["en_yuksek_rakim_m"], saat)
        dokum["camur"] = camur_puani(yol["tip"], kayit["sicaklik_c"])
    return dokum


def risk_skoru(yol: dict, kayit: dict) -> int:
    return sum(etkenler(yol, kayit).values())


def skordan_durum(skor: int) -> str:
    return "acik" if skor <= 2 else "riskli" if skor <= 4 else "kapali"


def son_durum(hesaplanan: str, manuel: str) -> str:
    """Manuel kapalı her zaman kapalı; manuel riskli en az riskli; manuel açık hesabı değiştirmez."""
    if manuel == "kapali":
        return "kapali"
    if manuel == "riskli":
        return max(hesaplanan, "riskli", key=SIRA.__getitem__)
    return hesaplanan


def yol_riski(yol: dict, saat: int, kayit: dict | None = None, valilik: bool = False) -> dict:
    """Bir yolun verilen saatteki skoru ve durumu. `yol` yollar tablosundan bir satır.

    `kayit` verilirse (kar_cm, ruzgar_kmh, sicaklik_c) hava.json yerine o kullanılır.
    """
    if kayit is None:
        kayit = hava(yol["hava_bolgesi"], saat)
    dokum = etkenler(yol, kayit, saat, valilik)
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
        "valilik_karari": valilik,
    }


def tum_yollarin_riski(conn, saat: str | int, hava_kayitlari: dict[str, dict] | None = None,
                       valilik: bool = False) -> list[dict]:
    """Veritabanındaki tüm yollar için `yol_riski`. Saat '07', '7', '07:00' ya da 7 olabilir.

    `hava_kayitlari` ({ilçe: kayıt}) verilirse hava.json yerine o kullanılır; her yolun
    ilçesi bulunmalıdır, eksikse EksikHava.
    """
    s = saat_coz(saat)
    yollar = [dict(y) for y in conn.execute("SELECT * FROM yollar ORDER BY id")]
    if hava_kayitlari is None:
        return [yol_riski(y, s, valilik=valilik) for y in yollar]
    eksik = sorted({y["hava_bolgesi"] for y in yollar} - set(hava_kayitlari))
    if eksik:
        raise EksikHava(f"Hava kaydı eksik ilçe: {', '.join(eksik)}")
    return [yol_riski(y, s, hava_kayitlari[y["hava_bolgesi"]], valilik) for y in yollar]


def yol_durumlari(conn, saat: str | int, hava_kayitlari: dict[str, dict] | None = None,
                  valilik: bool = False) -> dict[str, str]:
    """Rota (2.3) için: {yol_id: o saatteki son durum}."""
    return {r["id"]: r["durum"] for r in tum_yollarin_riski(conn, saat, hava_kayitlari, valilik)}
