"""İster 3.3 (Merve): sayıları yalnızca çekirdekten alan gerekçe.

Gerekçe rotanın hangi yollardan geçtiğini ve yolların neden açık, riskli ya da kapalı olduğunu
söyler, ör.
    "Y12 kapalı (skor 6: kar 55 cm +3, rüzgâr 64 km/sa +2, yol tipi toprak +1)"
Bütün sayılar çekirdeğin cevabından olduğu gibi gelir: `riskler` (skor, etkenler, hava, durum,
manuel_durum, hesaplanan_durum, tip, uzunluk_km) ve `rota` (sonuc, hedef_ad, maliyet, yollar,
adimlar). Burada hiçbir sayı hesaplanmaz, yuvarlanmaz ya da tahmin edilmez; yolun son durumu
risk kaydındaki `durum` alanıdır.

Yapay zekâ isteğe bağlıdır: `gerekce_yaz(rota, riskler, yazici=...)` ile verilen yazıcının
metni `gerekce_dogrula` ile iddia iddia denetlenir. Bilinmeyen yol, yanlış hastane ya da bir
sayının yanlış yola veya yanlış bilgiye bağlanması gibi tek bir uyuşmazlık bile varsa şablon
metin döner. Yazıcı verilmezse (yapay zekâ anahtarı yoksa) yalnızca şablon kullanılır.
"""
import math
import re
from collections.abc import Callable

ULASILAMAZ = "ULAŞILAMAZ"  # çekirdeğin rota cevabındaki sonuç değeri
DURUM = {"acik": "açık", "riskli": "riskli", "kapali": "kapalı"}
ARAC = {"standart": "standart araç", "4x4": "4x4 / ambulans"}
# Çekirdeğin rota kuralı (İster 2.3): araç hangi durumdaki yoldan geçebilir.
KULLANILABILIR = {"standart": {"acik"}, "4x4": {"acik", "riskli"}}
ETKEN_SIRASI = ("yol_tipi", "kar", "ruzgar", "rakim", "buzlanma", "gece", "camur")  # gece, çamur: S4 Valilik

Yazici = Callable[[dict, list, list], "str | list[str]"]


# ---------- şablon gerekçe ----------

def gerekce_yaz(rota: dict, riskler: list[dict], *, yazici: Yazici | None = None) -> list[str]:
    """`rota`: cekirdek.rota(...) cevabı; `riskler`: cekirdek.riskler(...) cevabı (tüm yollar).

    Önce çekirdeğin verisinden şablon gerekçe yazılır. `yazici(rota, riskler, sablon)` verilirse
    onun metni kullanılır, ama yalnızca `gerekce_dogrula` hiçbir sorun bulmazsa.
    """
    sablon = sablon_gerekce(rota, riskler)
    if yazici is None:
        return sablon
    try:
        aday = _satirlar(yazici(rota, riskler, list(sablon)))
    except Exception:  # yapay zekâ servisi hata verirse gerekçe yine çıkar
        return sablon
    aday = list(dict.fromkeys(aday))
    if not aday or gerekce_dogrula(aday, rota, riskler):
        return sablon
    return aday


def sablon_gerekce(rota: dict, riskler: list[dict]) -> list[str]:
    """Çekirdeğin verisinden, tekrarsız ve sıralı gerekçe cümleleri."""
    riskler = [r for r in riskler or [] if isinstance(r, dict) and r.get("id")]
    yollar = {r["id"]: r for r in riskler}
    satirlar = [_rota_ozeti(rota)]
    if rota.get("sonuc") == ULASILAMAZ:
        satirlar += _kopuk_bolge(rota, riskler)
    else:
        for adim in rota.get("adimlar") or []:
            satirlar.append(_adim_cumlesi(adim, yollar.get(adim.get("id"))))
        satirlar += _kullanilmayan_komsular(rota, riskler)
    return list(dict.fromkeys(satirlar))  # sırayı koruyarak tekrarları atar


def yol_gerekcesi(r: dict) -> str:
    """Bir yolun son durumu ve nedeni. Durum `durum` alanından; skor ve etkenler risk kaydından."""
    durum, hesap, manuel = r["durum"], r.get("hesaplanan_durum"), r.get("manuel_durum", "acik")
    ad, skor = f"{r['id']} {_durum(durum)}", _skor_metni(r)
    if manuel == "kapali" and durum == "kapali":
        if hesap == "kapali":
            return f"{ad}: elle kapatıldı, havaya göre de kapalı ({skor})"
        return f"{ad}: hava nedeniyle değil, elle kapatıldığı için (havaya göre hesaplanan durum {_durum(hesap)}, {skor})"
    if manuel == "riskli" and durum == "riskli" and hesap == "acik":
        return f"{ad}: hava nedeniyle değil, elle riskli işaretlendiği için (havaya göre hesaplanan durum açık, {skor})"
    if manuel == "riskli" and durum == "riskli":
        return f"{ad} ({skor}); ayrıca elle riskli işaretli"
    if manuel == "riskli" and durum == "kapali":
        return f"{ad} ({skor}): elle riskli işaretli ama havaya göre kapalı"
    if manuel != "acik":  # beklenmeyen birleşim: yorum katmadan olduğu gibi yazılır
        return f"{ad} ({skor}); elle verilen durum {_durum(manuel)}, havaya göre hesaplanan durum {_durum(hesap)}"
    return f"{ad} ({skor})"


def _rota_ozeti(rota: dict) -> str:
    kaynak = rota.get("kaynak_ad") or rota.get("kaynak") or "Başlangıç"
    saat = f"Saat {rota['saat']}: " if rota.get("saat") else ""
    if rota.get("sonuc") == ULASILAMAZ:
        arac = ARAC.get(rota.get("arac"), "bu araç")
        return f"{saat}{kaynak} çıkışlı {arac} için ulaşılabilir hastane yok (çekirdek sonucu: {ULASILAMAZ})."
    hedef = rota.get("hedef_ad") or rota.get("hedef")
    if rota.get("maliyet") is None or not hedef:
        return f"{saat}rota sonucu eksik geldi; hedef hastane ve maliyet açıklanamıyor."
    if not rota.get("yollar"):
        return f"{saat}hastane başlangıç yerleşiminde ({hedef}); yola çıkmak gerekmiyor, toplam maliyet {_sayi(rota['maliyet'])}."
    yollar = " → ".join(rota["yollar"])
    return (f"{saat}{kaynak} çıkışlı rota {hedef} hastanesine {yollar} üzerinden gider; "
            f"toplam maliyet {_sayi(rota['maliyet'])} (çekirdek hesabı).")


def _adim_cumlesi(adim: dict, r: dict | None) -> str:
    olcu = f"{_sayi(adim['uzunluk_km'])} km, maliyet {_sayi(adim['maliyet'])}"
    if r is None:
        return (f"Rotada {adim['id']} {_durum(adim.get('durum'))} ({olcu}); bu yolun risk kaydı alınamadı, "
                "skoru ve etkenleri açıklanamıyor.")
    cumle = f"Rotada {yol_gerekcesi(r)}; {olcu}"
    if adim.get("durum") and adim["durum"] != r["durum"]:
        cumle += f"; rota hesabındaki durum {_durum(adim['durum'])}"
    return cumle + "."


def _kullanilmayan_komsular(rota: dict, riskler: list[dict]) -> list[str]:
    """Rotanın geçtiği yerleşimlere (hedef hariç) bağlı, bu araçla kullanılamayan yollar.

    Bu yolların rotayı değiştirdiği iddia edilmez; yalnızca neden kullanılamadıkları yazılır.
    """
    izinli = KULLANILABILIR.get(rota.get("arac"))
    adimlar = rota.get("adimlar") or []
    if izinli is None or not adimlar:
        return []
    dugumler = {rota.get("kaynak")} | {a.get("nereye") for a in adimlar[:-1]}
    rotadaki = set(rota.get("yollar") or [])
    satirlar = []
    for r in sorted(riskler, key=lambda r: r["id"]):
        if r["id"] in rotadaki or r["durum"] in izinli or not {r.get("baslangic"), r.get("bitis")} & dugumler:
            continue
        satirlar.append(f"{yol_gerekcesi(r)}; rotada kullanılmadı, {_kullanilamaz(r, rota.get('arac'))}.")
    return satirlar


def _kopuk_bolge(rota: dict, riskler: list[dict]) -> list[str]:
    """ULAŞILAMAZ: kaynaktan bu araçla ulaşılabilen yerleşimler ve onları çevreden ayıran yollar.

    Sınırdaki yolların hepsi bu araçla kullanılamaz (kullanılabilseydi öbür uçları da ulaşılırdı);
    yazılan her şey risk kayıtlarının kendisidir.
    """
    arac, kaynak = rota.get("arac"), rota.get("kaynak")
    izinli = KULLANILABILIR.get(arac)
    kaynak_ad = rota.get("kaynak_ad") or kaynak
    bagli = [r for r in riskler if kaynak in (r.get("baslangic"), r.get("bitis"))]
    if izinli is None or not bagli:
        return ["Yol risk kayıtları eksik; ULAŞILAMAZ sonucunun nedeni bu verilerden açıklanamıyor."]
    komsu: dict[str, set[str]] = {}
    for r in riskler:
        if r["durum"] in izinli:
            komsu.setdefault(r["baslangic"], set()).add(r["bitis"])
            komsu.setdefault(r["bitis"], set()).add(r["baslangic"])
    ulasilan, kuyruk = {kaynak}, [kaynak]
    while kuyruk:
        for diger in komsu.get(kuyruk.pop(), ()):
            if diger not in ulasilan:
                ulasilan.add(diger)
                kuyruk.append(diger)
    sinir = sorted((r for r in riskler if (r.get("baslangic") in ulasilan) != (r.get("bitis") in ulasilan)),
                   key=lambda r: r["id"])
    if len(ulasilan) == 1:
        satirlar = [f"{kaynak_ad} çıkışlı yolların hiçbiri {ARAC[arac]} ile kullanılamıyor."]
    else:
        satirlar = [f"{ARAC[arac]} ile {kaynak_ad} çıkışlı ulaşılabilen yerleşimler: {', '.join(sorted(ulasilan))}; "
                    "buralardan çıkan yolların hiçbiri bu araçla kullanılamıyor."]
    return satirlar + [f"{yol_gerekcesi(r)}; {_kullanilamaz(r, arac)}." for r in sinir]


def _kullanilamaz(r: dict, arac: str) -> str:
    return "kapalı yoldan hiçbir araç geçmez" if r["durum"] == "kapali" else f"{ARAC[arac]} riskli yoldan geçmez"


def _skor_metni(r: dict) -> str:
    etkenler = r.get("etkenler") or {}
    puanli = sorted(((ad, p) for ad, p in etkenler.items() if p),
                    key=lambda e: (-e[1], ETKEN_SIRASI.index(e[0]) if e[0] in ETKEN_SIRASI else len(ETKEN_SIRASI)))
    parcalar = ", ".join(_etken(ad, p, r) for ad, p in puanli)
    return f"skor {_sayi(r['skor'])}" + (f": {parcalar}" if parcalar else "")


def _etken(ad: str, puan, r: dict) -> str:
    """Etkenin okunur adı, çekirdeğin verdiği ölçümü ve puanı: "kar 36 cm +2"."""
    hava = r.get("hava") or {}
    adi, deger, birim = {
        "yol_tipi": ("yol tipi", r.get("tip"), ""),
        "kar": ("kar", hava.get("kar_cm"), " cm"),
        "ruzgar": ("rüzgâr", hava.get("ruzgar_kmh"), " km/sa"),
        "rakim": ("rakım", r.get("en_yuksek_rakim_m"), " m"),
        "buzlanma": ("buzlanma", hava.get("sicaklik_c"), " °C"),
        "gece": ("gece", r.get("saat"), ""),                 # S4: gece saati, yüksek rakım
        "camur": ("çamur", hava.get("sicaklik_c"), " °C"),   # S4: toprak yol, 0 °C üstü
    }.get(ad, (ad, None, ""))
    olcum = "" if deger is None else f" {deger if isinstance(deger, str) else _sayi(deger)}{birim}"
    return f"{adi}{olcum} +{_sayi(puan)}"


def _durum(kod) -> str:
    return DURUM.get(kod, str(kod))


def _sayi(deger) -> str:
    """Çekirdeğin sayısı olduğu gibi: 17.0 -> 17, 13.5 -> 13,5 (yuvarlama yok)."""
    sayi = float(deger)
    return str(int(sayi)) if sayi.is_integer() else repr(sayi).replace(".", ",")


def _satirlar(metin) -> list[str]:
    if isinstance(metin, str):
        metin = metin.splitlines()
    return [s.strip() for s in metin if isinstance(s, str) and s.strip()]


# ---------- yapay zekâ metninin denetimi ----------

_YOL = re.compile(r"\bY\d+\b")
_SAYI = r"[-−]?\d+(?:[.,]\d+)?"
# "Y18 ve Y17", "Y18, Y17", "Y18 → Y17", "Y18'in ve Y17'nin": aynı iddia hepsine birden yapılır.
_BAGLAC = re.compile(r"(?:['’]\w+)?\s*(?:,|ve|ile|veya|ya da|→|-)?\s*")
_DURUM_KELIMESI = re.compile(r"\b(açık|açıktır|riskli|risklidir|kapalı|kapalıdır|kapatıldı|kapatılmış)\b")
_KELIME_DURUMU = {"açık": "acik", "açıktır": "acik", "riskli": "riskli", "risklidir": "riskli",
                  "kapalı": "kapali", "kapalıdır": "kapali", "kapatıldı": "kapali", "kapatılmış": "kapali"}
_ETKEN_ADI = {"yol tipi": "yol_tipi", "kar": "kar", "rüzgâr": "ruzgar", "rüzgar": "ruzgar", "rakım": "rakim",
              "rakim": "rakim", "buzlanma": "buzlanma", "gece": "gece", "çamur": "camur", "camur": "camur"}
_ETKEN_ADLARI = r"(yol tipi|kar|rüzgâr|rüzgar|rakım|rakim|buzlanma|gece|çamur|camur)"
_HASTANE_TURU = {"devlet", "şehir", "bölge", "eğitim", "araştırma", "ve", "üniversite", "entegre", "ilçe", "toplum"}
_GENEL_KELIME = {"En", "Bir", "Hiçbir", "Bu", "O", "Şu", "Yakın", "Uygun", "Hedef", "Ambulans", "Rota"}
_ARAC_KELIMESI = {"standart": re.compile(r"\bstandart\b", re.IGNORECASE),
                  "4x4": re.compile(r"\b(4x4|ambulans)", re.IGNORECASE)}
_ULASILAMAZ = re.compile(r"ulaşılamaz|ulaşılamıyor|ulaşılamadı|ulaşılabilir hastane yok", re.IGNORECASE)
# Türü belli sayılar: (desen, sayının grubu, yolun hangi bilgisine ait olduğu). Sıra önemli:
# km/sa, km'den; etken puanı, düz puandan önce gelir.
_OLCULER = [
    (re.compile(rf"({_SAYI})\s*cm\b"), 1, lambda r, a: [(r.get("hava") or {}).get("kar_cm")]),
    (re.compile(rf"({_SAYI})\s*km\s*/\s*s(?:a|aat)?\b"), 1, lambda r, a: [(r.get("hava") or {}).get("ruzgar_kmh")]),
    (re.compile(rf"({_SAYI})\s*°\s*C\b"), 1, lambda r, a: [(r.get("hava") or {}).get("sicaklik_c")]),
    (re.compile(rf"({_SAYI})\s*km\b"), 1, lambda r, a: [r.get("uzunluk_km"), (a or {}).get("uzunluk_km")]),
    (re.compile(rf"({_SAYI})\s*m(?:etre)?\b"), 1, lambda r, a: [r.get("en_yuksek_rakim_m")]),
    (re.compile(rf"\bskor(?:u)?\s*[:=]?\s*({_SAYI})"), 1, lambda r, a: [r.get("skor")]),
]
_ETKEN_PUANI = [re.compile(rf"\b{_ETKEN_ADLARI}\b([^,;()+]*?)\+\s*({_SAYI})"),
                re.compile(rf"\b{_ETKEN_ADLARI}\b([^,;()+]{{0,25}}?)\b({_SAYI})\s*puan")]
_PUAN = re.compile(rf"({_SAYI})\s*puan")
_MALIYET = [re.compile(rf"\b(toplam\s+)?maliyet\w*\s*[:=]?\s*({_SAYI})"),
            re.compile(rf"\b(toplam\s+)?({_SAYI})\s*birim")]
_SAAT = [re.compile(r"\b(\d{1,2}):(\d{2})\b"), re.compile(r"\bsaat\s+(\d{1,2})()\b", re.IGNORECASE)]


def gerekce_dogrula(cumleler: list[str], rota: dict, riskler: list[dict]) -> list[str]:
    """Metindeki her iddiayı çekirdeğin verisiyle karşılaştırır; bulunan sorunları döner (boşsa geçerli).

    Yalnızca sayının metinde geçmesine bakılmaz: her sayı yazıldığı yere göre bir yola ve bir bilgiye
    bağlanır (ör. "Y29 ... skor 4" -> Y29'un skoru) ve o değerle karşılaştırılır. Türü belirsiz sayı
    (birimi ya da adı olmayan) kabul edilmez.
    """
    riskler = [r for r in riskler or [] if isinstance(r, dict) and r.get("id")]
    yollar = {r["id"]: r for r in riskler}
    adimlar = {a["id"]: a for a in rota.get("adimlar") or [] if isinstance(a, dict) and a.get("id")}
    rota_yollari = list(rota.get("yollar") or [])
    bilinen = set(yollar) | set(adimlar) | set(rota_yollari)
    ulasildi = rota.get("sonuc") != ULASILAMAZ
    saatler = {rota.get("saat")} | {r.get("saat") for r in riskler}
    sorunlar = []
    metin = "\n".join(cumleler)
    if ulasildi:
        if _ULASILAMAZ.search(metin):
            sorunlar.append("rota bulunduğu halde ulaşılamaz deniyor")
        anilmayan = [y for y in rota_yollari if not re.search(rf"\b{y}\b", metin)]
        if anilmayan:
            sorunlar.append(f"rotadaki yol anılmamış: {', '.join(anilmayan)}")
    elif not _ULASILAMAZ.search(metin):
        sorunlar.append("ULAŞILAMAZ sonucu yazılmamış")
    for diger, desen in _ARAC_KELIMESI.items():
        if rota.get("arac") in _ARAC_KELIMESI and diger != rota.get("arac") and desen.search(metin):
            sorunlar.append(f"doğrulanamayan araç iddiası: {desen.search(metin).group()}")
    for cumle in cumleler:
        gruplar = _gruplar(cumle)
        anilan = [m.group() for g in gruplar for m in g]
        sorunlar += [f"bilinmeyen yol: {y}" for y in anilan if y not in bilinen]
        if "üzerinden" in cumle:
            rotadaki = [y for y in anilan if y in rota_yollari]
            if not ulasildi or rotadaki != anilan or rotadaki != [y for y in rota_yollari if y in rotadaki]:
                sorunlar.append(f"rotayla uyuşmayan güzergâh: {cumle}")
        sorunlar += _hastane_sorunlari(cumle, rota, ulasildi)
        sorunlar += _durum_sorunlari(cumle, gruplar, yollar, adimlar)
        sorunlar += _sayi_sorunlari(cumle, gruplar, yollar, adimlar, rota, saatler)
    return list(dict.fromkeys(sorunlar))


def _gruplar(cumle: str) -> list[list[re.Match]]:
    gruplar: list[list[re.Match]] = []
    for m in _YOL.finditer(cumle):
        if gruplar and _BAGLAC.fullmatch(cumle[gruplar[-1][-1].end():m.start()]):
            gruplar[-1].append(m)
        else:
            gruplar.append([m])
    return gruplar


def _hastane_sorunlari(cumle: str, rota: dict, ulasildi: bool) -> list[str]:
    """"X hastanesi", "X Devlet Hastanesi'ne", "hastane X": X rotanın hedefi olmalı."""
    hedef = {w.casefold() for w in str(rota.get("hedef_ad") or "").split()} | {str(rota.get("hedef") or "").casefold()}
    sorunlar = []
    for m in re.finditer(r"hastane", cumle, re.IGNORECASE):
        onceki = [_kelime(w) for w in cumle[:m.start()].split()]
        while onceki and onceki[-1].casefold() in _HASTANE_TURU:
            onceki.pop()
        adaylar = onceki[-1:]
        sonraki = re.match(r"\w*\s+([A-ZÇĞİÖŞÜ]\w*)", cumle[m.end():])
        if sonraki and not _YOL.fullmatch(sonraki.group(1)):
            adaylar.append(sonraki.group(1))
        for kelime in adaylar:
            if not kelime or not kelime[0].isupper() or kelime in _GENEL_KELIME:
                continue
            if not ulasildi or kelime.casefold() not in hedef:
                sorunlar.append(f"yanlış hastane: {kelime}")
    return sorunlar


def _kelime(w: str) -> str:
    return re.split(r"['’]", w.strip("()[]\"“”,;:."))[0]


def _durum_sorunlari(cumle, gruplar, yollar, adimlar) -> list[str]:
    """Yoldan sonra yazılan durum kelimeleri o yolun durumuyla aynı mı; son durum (`durum`) yazılmış mı?"""
    sorunlar = []
    for i, grup in enumerate(gruplar):
        bolum = cumle[grup[-1].end(): gruplar[i + 1][0].start() if i + 1 < len(gruplar) else len(cumle)]
        kelimeler = [k.group() for k in _DURUM_KELIMESI.finditer(bolum)]
        if not kelimeler:
            continue
        for m in grup:
            r, adim = yollar.get(m.group()), adimlar.get(m.group())
            if r is None and adim is None:
                continue  # bilinmeyen yol ayrıca raporlanır
            izinli = {r["durum"]} if r else set()
            if adim:
                izinli.add(adim.get("durum"))
            if r and re.search(r"\b(elle|manuel)", bolum):
                izinli.add(r.get("manuel_durum"))
            if r and re.search(r"hava|hesaplan", bolum):
                izinli.add(r.get("hesaplanan_durum"))
            yanlis = [k for k in kelimeler if _KELIME_DURUMU[k] not in izinli]
            sorunlar += [f"{m.group()} için yanlış durum: {k}" for k in yanlis]
            son_durum = r["durum"] if r else adim.get("durum")
            if not yanlis and son_durum not in {_KELIME_DURUMU[k] for k in kelimeler}:
                sorunlar.append(f"{m.group()} için son durum ({_durum(son_durum)}) yazılmamış")
    return sorunlar


def _sayi_sorunlari(cumle, gruplar, yollar, adimlar, rota, saatler) -> list[str]:
    sorunlar, kullanilan = [], []

    def grup(konum):  # sayıdan önce anılan son yol grubu
        onceki = [g for g in gruplar if g[0].start() < konum]
        return [m.group() for m in onceki[-1]] if onceki else None

    def denetle(eslesme, deger_grubu, dogru_mu, ne):
        """Sayıyı okur; `dogru_mu(sayı)` çekirdeğin verisiyle tutmuyorsa sorun yazar."""
        kullanilan.append(eslesme.span())
        if not dogru_mu(_deger(eslesme.group(deger_grubu))):
            sorunlar.append(f"{ne} uyuşmuyor: {eslesme.group(0).strip()}")

    def yol_bilgisi_tutar(alan, deger, grup_yollari):  # gruptaki her yolun o bilgisi bu sayı mı?
        return all(any(_esit(deger, b) for b in alan(yollar.get(y) or {}, adimlar.get(y))) for y in grup_yollari)

    for desen in _SAAT:
        for m in desen.finditer(cumle):
            if _icinde(m.span(), kullanilan):
                continue
            kullanilan.append(m.span())
            if f"{int(m.group(1)):02d}:{m.group(2) or '00'}" not in saatler:
                sorunlar.append(f"saat uyuşmuyor: {m.group(0)}")
    for desen, no, alan in _OLCULER:
        for m in desen.finditer(cumle):
            if _icinde(m.span(), kullanilan):
                continue
            g = grup(m.start())
            if not g:
                kullanilan.append(m.span())
                sorunlar.append(f"yola bağlanamayan sayı: {m.group(0).strip()}")
                continue
            denetle(m, no, lambda d, g=g, alan=alan: yol_bilgisi_tutar(alan, d, g), f"{'/'.join(g)} bilgisi")
    for desen in _ETKEN_PUANI:
        for m in desen.finditer(cumle):
            if _icinde(m.span(), kullanilan):
                continue
            g, etken = grup(m.start()), _ETKEN_ADI[m.group(1)]
            if not g:
                kullanilan.append(m.span())
                sorunlar.append(f"yola bağlanamayan etken puanı: {m.group(0).strip()}")
                continue
            denetle(m, 3, lambda d, g=g, e=etken: all(
                _esit(d, ((yollar.get(y) or {}).get("etkenler") or {}).get(e)) for y in g), f"{'/'.join(g)} etken puanı")
    for m in _PUAN.finditer(cumle):
        if _icinde(m.span(), kullanilan):
            continue
        g = grup(m.start())
        denetle(m, 1, lambda d, g=g: bool(g) and all(_esit(d, (yollar.get(y) or {}).get("skor")) for y in g),
                f"{'/'.join(g or ['?'])} skoru")
    for desen in _MALIYET:
        for m in desen.finditer(cumle):
            if _icinde(m.span(), kullanilan):
                continue
            g = grup(m.start())
            if m.group(1) or not g or g == list(rota.get("yollar") or []):  # rotanın tamamı: toplam maliyet
                denetle(m, 2, lambda d: _esit(d, rota.get("maliyet")), "toplam maliyet")
            else:
                denetle(m, 2, lambda d, g=g: all(_esit(d, (adimlar.get(y) or {}).get("maliyet")) for y in g),
                        f"{'/'.join(g)} maliyeti")
    for m in re.finditer(rf"(?<![\w.,]){_SAYI}(?![\w])", cumle):  # türü belirsiz kalan sayı kabul edilmez
        if not _icinde(m.span(), kullanilan):
            sorunlar.append(f"kaynağı belirsiz sayı: {m.group()}")
    return sorunlar


def _icinde(aralik, araliklar) -> bool:
    return any(a <= aralik[0] and aralik[1] <= b for a, b in araliklar)


def _deger(metin: str) -> float:
    return float(metin.replace("−", "-").replace(",", "."))


def _esit(a: float, b) -> bool:
    try:
        return math.isclose(a, float(b), abs_tol=1e-6)
    except (TypeError, ValueError):
        return False
