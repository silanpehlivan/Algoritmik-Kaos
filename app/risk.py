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
"""
from app.hava import hava, saat_coz

TIP_PUANI = {"asfalt": 0, "stabilize": 1, "toprak": 2}
SIRA = {"acik": 0, "riskli": 1, "kapali": 2}
YOL_ALANLARI = ("id", "baslangic", "bitis", "uzunluk_km", "tip", "en_yuksek_rakim_m", "hava_bolgesi")


def kar_puani(kar_cm: float) -> int:
    return 3 if kar_cm >= 50 else 2 if kar_cm >= 30 else 1 if kar_cm >= 10 else 0


def ruzgar_puani(ruzgar_kmh: float) -> int:
    return 2 if ruzgar_kmh >= 60 else 1 if ruzgar_kmh >= 40 else 0


def rakim_puani(en_yuksek_rakim_m: float) -> int:
    return 1 if en_yuksek_rakim_m >= 1800 else 0


def buzlanma_puani(sicaklik_c: float) -> int:
    return 1 if sicaklik_c <= -10 else 0


def etkenler(yol: dict, kayit: dict) -> dict[str, int]:
    """Skorun etken etken dökümü."""
    return {
        "yol_tipi": TIP_PUANI[yol["tip"]],
        "kar": kar_puani(kayit["kar_cm"]),
        "ruzgar": ruzgar_puani(kayit["ruzgar_kmh"]),
        "rakim": rakim_puani(yol["en_yuksek_rakim_m"]),
        "buzlanma": buzlanma_puani(kayit["sicaklik_c"]),
    }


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


def yol_riski(yol: dict, saat: int) -> dict:
    """Bir yolun verilen saatteki skoru ve durumu. `yol` yollar tablosundan bir satır."""
    kayit = hava(yol["hava_bolgesi"], saat)
    dokum = etkenler(yol, kayit)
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


def tum_yollarin_riski(conn, saat: str | int) -> list[dict]:
    """Veritabanındaki tüm yollar için `yol_riski`. Saat '07', '7', '07:00' ya da 7 olabilir."""
    s = saat_coz(saat)
    return [yol_riski(dict(y), s) for y in conn.execute("SELECT * FROM yollar ORDER BY id")]


def yol_durumlari(conn, saat: str | int) -> dict[str, str]:
    """Rota (2.3) için: {yol_id: o saatteki son durum}."""
    return {r["id"]: r["durum"] for r in tum_yollarin_riski(conn, saat)}
