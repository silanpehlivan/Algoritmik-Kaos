"""İster 3.2 (Fırat): ajanın akışı. Ajan anlar, motor hesaplar, ajan açıklar.

`POST /api/sor` her soruda `cevapla(soru, cekirdek, gunluk)` fonksiyonunu çağırır
(bkz. ajan/main.py). Dönen sözlük olduğu gibi JSON cevap olur. Beklenen biçim:

    {
      "soru": "Saat 10:00'da Taşlıyamaç'tan ambulans çıkarsa...",
      "cevap": "<hastane>, <maliyet> birim maliyetle ulaşılır.",
      "rota": ["<yol id>", "<yol id>"],
      "gerekce": ["<yol id> riskli (skor <n>), ...", "..."],
      "hava_verisi": "güncel",
      "sonuc": "ULAŞILDI", "hedef": "MUT", "hedef_ad": "Mutki", "maliyet": 17.0,
      "sorgu": {"kaynak": "K06", "kaynak_ad": "Taşlıyamaç", "saat": "10:00", "arac": "4x4",
                "cozumleme": "kural" | "yapay_zeka", "varsayimlar": []}
    }

Akış: 1) soru çözümlenir (ajan/yapay_zeka.py, anahtar yoksa ajan/cozumleme.py kuralları),
2) hava alınır, 3) çekirdeğin rota ve risk araçları çağrılır, 4) gerekçe yazılır.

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
from ajan import gerekce, hava_yedegi
from ajan.cekirdek import CekirdekIstemcisi
from ajan.cozumleme import Sorgu, coz
from ajan.gunluk import AdimGunlugu
from ajan.yapay_zeka import yz_ile_coz

DURUM = {"acik": "açık", "riskli": "riskli", "kapali": "kapalı"}
KULLANILABILIR = {"standart": {"acik"}, "4x4": {"acik", "riskli"}}  # gerekçe metni için; rotayı çekirdek hesaplar


def cevapla(soru: str, cekirdek: CekirdekIstemcisi, gunluk: AdimGunlugu) -> dict:
    # 1) Soruyu çözümle: yer, saat, araç. Yapay zeka varsa o, yoksa ya da olmazsa kurallar.
    yerlesimler = cekirdek.yerlesimler()
    sorgu = yz_ile_coz(soru, yerlesimler, gunluk) or coz(soru, yerlesimler)
    gunluk.adim("soru_cozumlendi", kaynak=sorgu.kaynak, saat=sorgu.saat, arac=sorgu.arac,
                yontem=sorgu.yontem, varsayimlar=sorgu.varsayimlar)

    # 2) Hava (3.5: alınamazsa son bilinen), sonra çekirdeğin rota ve risk araçları.
    hava, hava_metni = hava_yedegi.hava_al(cekirdek, sorgu.saat)
    gunluk.adim("hava_alindi", hava_verisi=hava_metni, kayit=len(hava))
    rota = cekirdek.rota(sorgu.kaynak, sorgu.arac, sorgu.saat, hava_kayitlari=hava)
    riskler = cekirdek.riskler(sorgu.saat, hava_kayitlari=hava)
    gunluk.adim("rota_bulundu", sonuc=rota["sonuc"], hedef=rota.get("hedef"), maliyet=rota.get("maliyet"),
                yollar=rota.get("yollar"))

    # 3) Gerekçe (3.3). Henüz yazılmadıysa ya da boş dönerse çekirdeğin sayılarıyla temel gerekçe.
    gerekceler = gerekce.gerekce_yaz(rota, riskler)
    kaynak = "gerekce_yaz"
    if not gerekceler:
        gerekceler, kaynak = temel_gerekce(rota, riskler, sorgu), "temel"
    gunluk.adim("gerekce_yazildi", kaynak=kaynak, adet=len(gerekceler))

    return {
        "soru": soru,
        "cevap": cevap_metni(rota, sorgu),
        "rota": rota.get("yollar", []),
        "gerekce": gerekceler,
        "hava_verisi": hava_metni,
        "sonuc": rota["sonuc"],
        "hedef": rota.get("hedef"),
        "hedef_ad": rota.get("hedef_ad"),
        "maliyet": rota.get("maliyet"),
        "sorgu": {
            "kaynak": sorgu.kaynak,
            "kaynak_ad": sorgu.kaynak_ad,
            "saat": f"{sorgu.saat:02d}:00",
            "arac": sorgu.arac,
            "cozumleme": sorgu.yontem,
            "varsayimlar": sorgu.varsayimlar,
        },
    }


def sayi(x) -> str:
    """17.0 -> "17", 13.5 -> "13,5" (sayının kendisi çekirdekten gelir, yalnızca yazılışı değişir)."""
    return f"{x:g}".replace(".", ",") if isinstance(x, (int, float)) else str(x)


def cevap_metni(rota: dict, sorgu: Sorgu) -> str:
    arac = "4x4 (ambulans)" if sorgu.arac == "4x4" else "standart araç"
    if rota["sonuc"] != "ULAŞILDI":
        return (f"{sorgu.kaynak_ad}: saat {sorgu.saat:02d}:00 için {arac} ile hiçbir hastaneye "
                "ulaşılamıyor; kullanılabilir yol yok.")
    if not rota.get("yollar"):
        return f"{sorgu.kaynak_ad} yerleşiminde hastane var; yola çıkmaya gerek yok."
    return f"{rota['hedef_ad']}, {sayi(rota['maliyet'])} birim maliyetle ulaşılır."


def temel_gerekce(rota: dict, riskler: list[dict], sorgu: Sorgu) -> list[str]:
    """Rotadaki her yol ve kaynaktan çıkıp araca kapalı olan yollar için birer cümle.

    Bütün sayılar çekirdeğin cevabından alınır (skor, etkenler, durum, maliyet); burada hesap yapılmaz.
    """
    risk = {r["id"]: r for r in riskler}
    satirlar = []
    for a in rota.get("adimlar", []):
        r = risk.get(a["id"], {})
        satir = f"{a['id']} {DURUM.get(a['durum'], a['durum'])} (skor {r.get('skor', '?')}{etken_metni(r)})"
        if a["durum"] == "riskli":
            satir += f": {sayi(a['uzunluk_km'])} km x 1,5 = {sayi(a['maliyet'])} birim"
        else:
            satir += f": {sayi(a['maliyet'])} birim"
        satirlar.append(satir)
    kullanilan = set(rota.get("yollar", []))
    for r in riskler:
        if sorgu.kaynak not in (r.get("baslangic"), r.get("bitis")) or r["id"] in kullanilan:
            continue
        if r["durum"] not in KULLANILABILIR[sorgu.arac]:
            satirlar.append(f"{r['id']} {DURUM.get(r['durum'], r['durum'])} (skor {r['skor']}{etken_metni(r)})"
                            f"{manuel_notu(r)}: {'4x4' if sorgu.arac == '4x4' else 'standart araç'} kullanamaz")
    return satirlar


_ETKEN = {"yol_tipi": "yol tipi", "kar": "kar", "ruzgar": "rüzgâr", "rakim": "rakım", "buzlanma": "buzlanma"}


def etken_metni(r: dict) -> str:
    parcalar = [f"{_ETKEN.get(k, k)} +{v}" for k, v in (r.get("etkenler") or {}).items() if v]
    return f": {', '.join(parcalar)}" if parcalar else ""


def manuel_notu(r: dict) -> str:
    m = r.get("manuel_durum")
    return f", elle {DURUM[m]} işaretli" if m in ("riskli", "kapali") and m == r["durum"] else ""
