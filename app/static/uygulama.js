// Başlangıç, sekmeler ve listeler (İster 1.2 ve 1.3 API'lerinin ekranları).

// Formdaki dolu alanları ?ilce=Tatvan&sirala=rakim biçimine çevirir.
function sorgu(form) {
  const dolu = [...new FormData(form)].filter(([, deger]) => deger);
  return dolu.length ? "?" + new URLSearchParams(dolu) : "";
}

// Filtre formu + API adresi + satır çizici -> kendini yenileyen liste.
function listeKur({ adres, form, liste, satir, bosMesaj }) {
  let sonIstek = 0;
  async function yenile() {
    const istek = ++sonIstek;
    const yaz = (...icerik) => odagiKoru($(liste), () => $(liste).replaceChildren(...icerik));
    if (!$(liste).children.length) yaz(el("li", { className: "mesaj", textContent: "Yükleniyor…" }));
    try {
      const kayitlar = await api(adres + sorgu($(form)));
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
  adres: "/yerlesimler", form: "#yerlesim-filtre", liste: "#yerlesim-liste",
  bosMesaj: "Bu filtreye uyan yerleşim yok.",
  satir: (y) => listeSatiri(y.ad,
    `${y.ilce}, rakım ${sayi(y.rakim_m)} m` + (y.nufus == null ? "" : `, nüfus ${sayi(y.nufus)}`),
    () => Detay.yerlesim(y.id),
    el("small", { className: "hastane-yazi", textContent: y.hastane ? "✚ Hastane" : "" }), "yer:" + y.id),
});

const yolListesi = listeKur({
  adres: "/yollar", form: "#yol-filtre", liste: "#yol-liste",
  bosMesaj: "Bu filtreye uyan yol yok.",
  satir: (y) => listeSatiri(yolAdi(y), `${sayi(y.uzunluk_km)} km, ${TIP[y.tip]}, hava: ${y.hava_bolgesi}`,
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

// Üst paneldeki sayılar her zaman API'den gelen yollardan hesaplanır.
function ozetYaz(yollar) {
  if (!yollar.length) {
    $("#ozet").textContent = "Veri yok. Önce şu komutu çalıştırın: python -m app.seed";
    return;
  }
  $("#ozet").replaceChildren(el("ul", {},
    el("li", {}, el("strong", { textContent: yollar.length }), " yol"),
    ...Object.keys(DURUM).map((d) => el("li", {},
      rozet(d, ""), el("strong", { textContent: yollar.filter((y) => y.durum === d).length }), " " + DURUM[d].toLowerCase()))));
}

// Tüm yolları okur, haritadaki renkleri ve özeti günceller.
let sonDurumlar = new Map(); // yol id -> durum
let sonYolIstegi = 0;
async function yollariYenile() {
  const istek = ++sonYolIstegi;
  const yollar = await api("/yollar");
  // Beklerken daha yeni bir istek başladıysa bu yanıt eski olabilir: haritaya yazma.
  if (istek !== sonYolIstegi) return yollar;
  Harita.yollariCiz(yollar, Detay.yol);
  ozetYaz(yollar);
  const degisen = yollar.filter((y) => sonDurumlar.get(y.id) !== y.durum);
  const ilkYukleme = sonDurumlar.size === 0;
  sonDurumlar = new Map(yollar.map((y) => [y.id, y.durum]));
  if (degisen.length || ilkYukleme) { // liste ve metinsel harita yalnızca gerçekten değişince yenilenir
    yolListesi();
    MetinHarita.yollariYaz(yollar);
  }
  if (degisen.length && !ilkYukleme) {
    duyur(degisen.length > 3 ? `${degisen.length} yolun durumu değişti.`
      : degisen.map((y) => `${yolAdi(y)} yolu artık ${DURUM[y.durum].toLowerCase()}.`).join(" "));
  }
  // Açık ayrıntılar her seferinde yenilenir: durum aynı kalsa da geçmişe yeni kayıt eklenmiş olabilir.
  Detay.yenile();
  MetinHarita.yenile();
  return yollar;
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
    const yollar = await yollariYenile();
    secenekleriYaz("#yol-filtre [name=hava_bolgesi]", yollar.map((y) => y.hava_bolgesi));
    yerlesimListesi();
  } catch (hata) {
    $("#ozet").replaceChildren(hataKutusu(hata, baslat));
  }
}

const sessizYenile = () => yollariYenile().catch(() => {}); // geçici hata: eldeki harita kalsın
document.addEventListener("yol-degisti", sessizYenile);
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
