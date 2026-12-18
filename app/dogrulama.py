"""S5: kirli veriye karşı içe aktarma doğrulaması.

Elle girilen veride tekrar eden kayıt, eksik alan, geçersiz değer ve mantıksal tutarsızlık
olabilir. `dogrula` kayıtları veritabanına yazmadan önce denetler: bozuk kaydı atlar ve
raporlar, böylece içe aktarma çökmez. Sağlam kayıtlar aktarılır.

Rapordaki her satır: {"id", "seviye", "sorun"}
    hata    kayıt aktarılmadı
    uyari   kayıt aktarıldı ama şüpheli (yolun en yüksek noktası uçlarından alçak ya da yol
            iki ucu arasındaki kuş uçuşu mesafeden kısa)
    atlandi kaydın kendisi sağlam ama bağlı olduğu yerleşim reddedildiği için aktarılmadı
"""

import math

TURLER = {"merkezler": "merkez", "koyler": "koy"}
YERLESIM_ALANLARI = ("id", "ad", "ilce", "rakim_m", "lat", "lon")
YOL_ALANLARI = ("id", "baslangic", "bitis", "uzunluk_km", "tip", "en_yuksek_rakim_m", "hava_bolgesi", "durum")
TIPLER = {"asfalt", "stabilize", "toprak"}
DURUMLAR = {"acik", "riskli", "kapali"}


def kus_ucusu_km(a: dict, b: dict) -> float:
    """İki yerleşim arası büyük daire (haversine) mesafesi, km."""
    r = 6371.0
    f1, f2 = math.radians(a["lat"]), math.radians(b["lat"])
    df, dl = f2 - f1, math.radians(b["lon"] - a["lon"])
    h = math.sin(df / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _sayi_mi(deger) -> bool:
    """bool Python'da int sayılır; True/False rakım olamaz. "1.680" gibi metinler de sayı değil."""
    return isinstance(deger, (int, float)) and not isinstance(deger, bool)


def _eksik(kayit: dict, alanlar) -> list[str]:
    return [a for a in alanlar if a not in kayit or kayit[a] is None or kayit[a] == ""]


def _yerlesim_sorunlari(y: dict, tur: str) -> list[str]:
    alanlar = YERLESIM_ALANLARI + (("nufus",) if tur == "koy" else ())
    eksik = _eksik(y, alanlar)
    if eksik:
        return [f"Eksik alan: {', '.join(eksik)}"]
    sorunlar = []
    if not isinstance(y["ad"], str) or not y["ad"].strip():
        sorunlar.append("Geçersiz ad")
    if not _sayi_mi(y["rakim_m"]):
        sorunlar.append(f"Geçersiz değer: rakim_m sayı değil ({y['rakim_m']!r})")
    elif y["rakim_m"] < 0:
        sorunlar.append(f"Geçersiz değer: rakim_m negatif ({y['rakim_m']})")
    if not _sayi_mi(y["lat"]) or not -90 <= y["lat"] <= 90:
        sorunlar.append(f"Geçersiz değer: lat ({y['lat']!r})")
    if not _sayi_mi(y["lon"]) or not -180 <= y["lon"] <= 180:
        sorunlar.append(f"Geçersiz değer: lon ({y['lon']!r})")
    if tur == "koy" and (not _sayi_mi(y["nufus"]) or y["nufus"] < 0 or y["nufus"] != int(y["nufus"])):
        sorunlar.append(f"Geçersiz değer: nufus ({y['nufus']!r})")
    return sorunlar


def _yol_sorunlari(r: dict, bilinen_ilceler: set[str]) -> list[str]:
    eksik = _eksik(r, YOL_ALANLARI)
    if eksik:
        return [f"Eksik alan: {', '.join(eksik)}"]
    sorunlar = []
    if r["tip"] not in TIPLER:
        sorunlar.append(f"Geçersiz tip: {r['tip']!r} (asfalt, stabilize ya da toprak)")
    if r["durum"] not in DURUMLAR:
        sorunlar.append(f"Geçersiz durum: {r['durum']!r} (acik, riskli ya da kapali)")
    if not _sayi_mi(r["uzunluk_km"]) or r["uzunluk_km"] <= 0:
        sorunlar.append(f"Geçersiz değer: uzunluk_km sıfırdan büyük olmalı ({r['uzunluk_km']!r})")
    if not _sayi_mi(r["en_yuksek_rakim_m"]) or r["en_yuksek_rakim_m"] < 0:
        sorunlar.append(f"Geçersiz değer: en_yuksek_rakim_m ({r['en_yuksek_rakim_m']!r})")
    if bilinen_ilceler and r["hava_bolgesi"] not in bilinen_ilceler:
        sorunlar.append(f"Geçersiz hava_bolgesi: {r['hava_bolgesi']!r}")
    if r["baslangic"] == r["bitis"]:
        sorunlar.append(f"Mantıksal tutarsızlık: başlangıç ve bitiş aynı ({r['baslangic']})")
    return sorunlar


def dogrula(yerlesim_verisi: dict, yollar: list[dict]) -> tuple[list[tuple[str, dict]], list[dict], list[dict]]:
    """(aktarılacak (tur, yerleşim) listesi, aktarılacak yollar, rapor). Hiçbir zaman hata fırlatmaz."""
    rapor: list[dict] = []

    def ekle(kayit_id, seviye, sorun):
        rapor.append({"id": str(kayit_id), "seviye": seviye, "sorun": sorun})

    gecerli_yerlesimler: list[tuple[str, dict]] = []
    dosyadaki_idler: set[str] = set()   # bozuk olsa da dosyada geçen yerleşimler
    gorulen: set[str] = set()
    for anahtar, tur in TURLER.items():
        liste = yerlesim_verisi.get(anahtar, []) if isinstance(yerlesim_verisi, dict) else []
        for y in liste:
            if not isinstance(y, dict) or _eksik(y, ("id",)):
                ekle("?", "hata", f"Kimliksiz {tur} kaydı")
                continue
            yid = str(y["id"])
            dosyadaki_idler.add(yid)
            if yid in gorulen:
                ekle(yid, "hata", f"Tekrar eden kayıt (ikinci kopya, ad: {y.get('ad')!r}); ilki kullanıldı")
                continue
            gorulen.add(yid)
            sorunlar = _yerlesim_sorunlari(y, tur)
            if sorunlar:
                for s in sorunlar:
                    ekle(yid, "hata", s)
                continue
            gecerli_yerlesimler.append((tur, y))

    gecerli_idler = {str(y["id"]) for _, y in gecerli_yerlesimler}
    rakim = {str(y["id"]): y["rakim_m"] for _, y in gecerli_yerlesimler}
    konum = {str(y["id"]): y for _, y in gecerli_yerlesimler}
    ilceler = {y["ilce"] for _, y in gecerli_yerlesimler}

    gecerli_yollar: list[dict] = []
    gorulen_yol: set[str] = set()
    for r in yollar if isinstance(yollar, list) else []:
        if not isinstance(r, dict) or _eksik(r, ("id",)):
            ekle("?", "hata", "Kimliksiz yol kaydı")
            continue
        rid = str(r["id"])
        if rid in gorulen_yol:
            ekle(rid, "hata", "Tekrar eden kayıt (ikinci kopya); ilki kullanıldı")
            continue
        gorulen_yol.add(rid)
        sorunlar = _yol_sorunlari(r, ilceler)
        for uc in ("baslangic", "bitis"):
            if uc in r and str(r[uc]) not in dosyadaki_idler:
                sorunlar.append(f"Mantıksal tutarsızlık: {uc} {r[uc]} diye bir yerleşim yok")
        if sorunlar:
            for s in sorunlar:
                ekle(rid, "hata", s)
            continue
        reddedilen_uclar = [str(r[u]) for u in ("baslangic", "bitis") if str(r[u]) not in gecerli_idler]
        if reddedilen_uclar:
            ekle(rid, "atlandi", f"Bağlı yerleşim reddedildi: {', '.join(reddedilen_uclar)}")
            continue
        en_yuksek_uc = max(rakim[str(r["baslangic"])], rakim[str(r["bitis"])])
        if r["en_yuksek_rakim_m"] < en_yuksek_uc:
            ekle(rid, "uyari", f"Mantıksal tutarsızlık: en yüksek rakım {r['en_yuksek_rakim_m']} m, "
                               f"uçtaki yerleşimin rakımından ({en_yuksek_uc} m) düşük")
        kus = kus_ucusu_km(konum[str(r["baslangic"])], konum[str(r["bitis"])])
        if r["uzunluk_km"] < kus:
            ekle(rid, "uyari", f"Mantıksal tutarsızlık: yol {r['uzunluk_km']} km, iki uç arası kuş uçuşu "
                               f"{kus:.1f} km (yol kuş uçuşundan kısa olamaz)")
        gecerli_yollar.append(r)

    return gecerli_yerlesimler, gecerli_yollar, rapor


def rapor_metni(rapor: list[dict]) -> str:
    if not rapor:
        return "Veri temiz: sorun bulunmadı."
    return "\n".join(f"  [{r['seviye']}] {r['id']}: {r['sorun']}" for r in rapor)
