// Başlangıç, sekmeler ve listeler (İster 1.2 ve 1.3 API'lerinin ekranları).

const doluAlanlar = (form) => [...new FormData(form)].filter(([, deger]) => deger);

// Formdaki dolu alanları ?ilce=Tatvan&sirala=rakim biçimine çevirir.
function sorgu(form) {
  const dolu = doluAlanlar(form);
  return dolu.length ? "?" + new URLSearchParams(dolu) : "";
}

// Filtre formu + kayıtları getiren işlev + satır çizici -> kendini yenileyen liste.
function listeKur({ getir, form, liste, satir, bosMesaj }) {
  let sonIstek = 0;
  async function yenile() {
    const istek = ++sonIstek;
    const yaz = (...icerik) => odagiKoru($(liste), () => $(liste).replaceChildren(...icerik));
    if (!$(liste).children.length) yaz(el("li", { className: "mesaj", textContent: "Yükleniyor…" }));
    try {
      const kayitlar = await getir($(form));
      if (istek !== sonIstek) return;
      yaz(...(kayitlar.length ? kayitlar.map(satir) : [el("li", { className: "mesaj", textContent: bosMesaj })]));
      return kayitlar.length;
    } catch (hata) {
      if (istek === sonIstek) yaz(el("li", {}, hataKutusu(hata, yenile)));
    }
  }
  $(form).addEventListener("change", async () => {
    const adet = await yenile();
    if (adet != null) duyur(`${adet} kayıt listelendi.`);
  });
  $(form).addEventListener("submit", (olay) => olay.preventDefault());
  return yenile;
}

const yerlesimListesi = listeKur({
  getir: (form) => api("/yerlesimler" + sorgu(form)), form: "#yerlesim-filtre", liste: "#yerlesim-liste",
  bosMesaj: "Bu filtreye uyan yerleşim yok.",
  satir: (y) => listeSatiri(y.ad,
    `${y.ilce}, rakım ${sayi(y.rakim_m)} m` + (y.nufus == null ? "" : `, nüfus ${sayi(y.nufus)}`),
    () => Detay.yerlesim(y.id),
    el("small", { className: "hastane-yazi", textContent: y.hastane ? "✚ Hastane" : "" }), "yer:" + y.id),
});

// Yollar haritadaki risk kayıtlarından süzülür: liste ve harita hep aynı saatin nihai durumunu gösterir.
// Süzgeç alanlarının adı kayıttaki alan adıyla aynıdır (durum, tip, hava_bolgesi).
async function yollariSuz(form) {
  if (!riskler.size) throw new Error("Yol verisi henüz alınamadı.");
  return [...riskler.values()].filter((y) => doluAlanlar(form).every(([alan, deger]) => y[alan] === deger));
}

const yolListesi = listeKur({
  getir: yollariSuz, form: "#yol-filtre", liste: "#yol-liste",
  bosMesaj: "Bu filtreye uyan yol yok.",
  satir: (y) => listeSatiri(yolAdi(y), `${sayi(y.uzunluk_km)} km, ${TIP[y.tip]}, hava: ${y.hava_bolgesi}`
    + (y.manuel_durum === "acik" ? "" : `, elle ${DURUM[y.manuel_durum].toLowerCase()}`),
    () => Detay.yol(y.id), rozet(y.durum), "yol:" + y.id),
});

// Yön yalnızca bir sıralama seçiliyken anlamlı.
$("#yerlesim-filtre [name=sirala]").addEventListener("change", (olay) => {
  $("#yerlesim-filtre [name=yon]").disabled = !olay.target.value;
});

const sekmeler = document.querySelectorAll("[data-sekme]");
for (const dugme of sekmeler) {
  dugme.onclick = () => {
    for (const d of sekmeler) {
      d.setAttribute("aria-pressed", d === dugme);
      $("#sekme-" + d.dataset.sekme).hidden = d !== dugme;
    }
  };
}

function secenekleriYaz(secici, degerler) {
  const sirali = [...new Set(degerler)].sort((a, b) => a.localeCompare(b, "tr"));
  const tumu = $(secici).options[0];
  $(secici).replaceChildren(tumu, ...sirali.map((d) => el("option", { value: d, textContent: d })));
}

const durumSay = (yollar, durum) => yollar.filter((y) => y.durum === durum).length;

// Üst paneldeki özet kartları her zaman API'den gelen kayıtlardan hesaplanır:
// yerleşim ve hastane /yerlesimler'den, yollar seçili saatin /risk cevabından, S1 kartı /analiz raporundan.
let s1Ozeti = null; // s1.js son başarılı raporu buraya yazar; S1 saatten bağımsızdır

function s1Karti() {
  const kart = el("li", { id: "ozet-s1", className: "ozet-s1" });
  if (!s1Ozeti) return kart;
  kart.append(el("strong", { textContent: s1Ozeti.koy_sayisi }), " köy hastaneye ulaşamıyor",
    el("small", { textContent: `${sayi(s1Ozeti.toplam_nufus)} kişi · S1, saatten bağımsız` }));
  return kart;
}

function ozetYaz(yollar, saat) {
  if (!yollar.length) {
    $("#ozet").textContent = "Veri yok. Önce şu komutu çalıştırın: python -m app.seed";
    return;
  }
  const hastane = [...yerlesimler.values()].filter((y) => y.hastane).length;
  $("#ozet").replaceChildren(el("ul", {},
    el("li", {}, el("strong", { textContent: yerlesimler.size }), " yerleşim"),
    el("li", {}, el("strong", { textContent: hastane }), " hastane"),
    el("li", { className: "ozet-saat", textContent: `${saat}:00 itibarıyla` }),
    el("li", {}, el("strong", { textContent: yollar.length }), " yol"),
    ...Object.keys(DURUM).map((d) => el("li", { className: "ozet-durum " + d },
      rozet(d, ""), el("strong", { textContent: durumSay(yollar, d) }), " " + DURUM[d].toLowerCase())),
    s1Karti()));
}

// Seçili saatin risk verisini alır; harita, özet, listeler ve açık ayrıntılar birlikte güncellenir.
let sonYolIstegi = 0;
async function yollariYenile() {
  const istek = ++sonYolIstegi;
  const saat = Saat.secili();
  // Yeni saat gecikirse yollar soluklaşır (stil.css): görünen renkler hâlâ önceki saatindir.
  $("#harita").setAttribute("aria-busy", saat !== Saat.gosterilen());
  try {
    const yollar = await api("/risk?saat=" + saat);
    // Beklerken başka saat seçildiyse ya da daha yeni bir istek başladıysa bu yanıt eskidir: ekrana yazma.
    if (istek !== sonYolIstegi) return;
    const ilkYukleme = !riskler.size;
    const saatDegisti = saat !== Saat.gosterilen();
    const degisen = yollar.filter((y) => riskler.get(y.id)?.durum !== y.durum);
    const elleDegisti = yollar.some((y) => riskler.get(y.id)?.manuel_durum !== y.manuel_durum);
    riskler.clear();
    for (const y of yollar) riskler.set(y.id, y);
    Saat.veriGeldi(saat);
    Harita.yollariCiz(yollar, Detay.yol);
    ozetYaz(yollar, saat);
    if (ilkYukleme) Harita.acilistaSigdir();
    if (ilkYukleme) secenekleriYaz("#yol-filtre [name=hava_bolgesi]", yollar.map((y) => y.hava_bolgesi));
    if (saatDegisti || elleDegisti) { // liste ve metinsel harita yalnızca gerçekten değişince yenilenir
      yolListesi();
      MetinHarita.yollariYaz(yollar);
    }
    S1.yenile(elleDegisti);
    Rota.yenile(elleDegisti && !ilkYukleme);
    if (!ilkYukleme && saatDegisti) {
      duyur(`Saat ${saat}:00. ${Object.keys(DURUM).map((d) => `${durumSay(yollar, d)} ${DURUM[d].toLowerCase()}`).join(", ")} yol.`);
    } else if (!ilkYukleme && degisen.length) {
      duyur(degisen.length > 3 ? `${degisen.length} yolun durumu değişti.`
        : degisen.map((y) => `${yolAdi(y)} yolu artık ${DURUM[y.durum].toLowerCase()}.`).join(" "));
    }
    // Açık ayrıntılar her seferinde yenilenir: durum aynı kalsa da geçmişe yeni kayıt eklenmiş olabilir.
    Detay.yenile();
    MetinHarita.yenile();
  } catch (hata) {
    if (istek !== sonYolIstegi) return;
    if (!riskler.size) throw hata; // açılışta veri hiç gelmedi: uyarıyı baslat() gösterir
    Saat.veriGelmedi(hata, yollariYenile); // son başarılı harita ekranda kalır
  } finally {
    if (istek === sonYolIstegi) $("#harita").setAttribute("aria-busy", false);
  }
}

async function baslat() {
  $("#ozet").textContent = "Yükleniyor…";
  try {
    const liste = await api("/yerlesimler");
    yerlesimler.clear();
    for (const y of liste) yerlesimler.set(y.id, y);
    Harita.yerlesimleriCiz(Detay.yerlesim);
    secenekleriYaz("#yerlesim-filtre [name=ilce]", liste.map((y) => y.ilce));
    secenekleriYaz("#metin-filtre [name=ilce]", liste.map((y) => y.ilce));
    MetinHarita.ara();
    Rota.yerlesimleriYaz();
    yerlesimListesi();
    await yollariYenile();
  } catch (hata) {
    $("#ozet").replaceChildren(hataKutusu(hata, baslat));
  }
}

// Tam ekran harita: harita, saat seçici, gösterge ve detay paneli ekranı kaplar (liste gizlenir).
// Leaflet pencere boyutu değişince haritayı kendisi yeniden ölçer.
(() => {
  const dugme = $("#tam-ekran");
  const alan = $("#ana");
  if (!document.fullscreenEnabled || !alan.requestFullscreen) return;
  dugme.hidden = false;
  dugme.onclick = () => (document.fullscreenElement ? document.exitFullscreen() : alan.requestFullscreen());
  document.addEventListener("fullscreenchange", () => {
    const acik = document.fullscreenElement === alan;
    dugme.setAttribute("aria-pressed", acik);
    dugme.textContent = acik ? "Tam ekrandan çık" : "Tam ekran";
  });
})();

const sessizYenile = () => yollariYenile().catch(() => {}); // açılış hatasının uyarısı zaten ekranda
document.addEventListener("saat-degisti", sessizYenile);
document.addEventListener("yol-degisti", sessizYenile);
document.addEventListener("duzen-degisti", () => { if (yerlesimler.size) Harita.duzenDegisti(Detay.yerlesim); });
// Başka bir yetkilinin yaptığı değişiklik de ekrana yansısın: 15 saniyede bir ve sekmeye dönünce.
const arkaPlanYenile = () => { if (!document.hidden && yerlesimler.size) sessizYenile(); };
setInterval(arkaPlanYenile, 15000);
document.addEventListener("visibilitychange", arkaPlanYenile);

// Escape en üstteki katmanı kapatır: önce erişilebilirlik menüsü, sonra detay paneli.
addEventListener("keydown", (olay) => {
  if (olay.key !== "Escape") return;
  if (!Erisim.menuKapat()) Detay.kapat();
});

baslat();
