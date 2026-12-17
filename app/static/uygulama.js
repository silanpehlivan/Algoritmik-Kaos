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
    const yaz = (...icerik) => { if (istek === sonIstek) $(liste).replaceChildren(...icerik); };
    if (!$(liste).children.length) yaz(el("li", { className: "mesaj", textContent: "Yükleniyor…" }));
    try {
      const kayitlar = await api(adres + sorgu($(form)));
      yaz(...(kayitlar.length ? kayitlar.map(satir) : [el("li", { className: "mesaj", textContent: bosMesaj })]));
    } catch (hata) {
      yaz(el("li", {}, hataKutusu(hata, yenile)));
    }
  }
  $(form).addEventListener("change", yenile);
  $(form).addEventListener("submit", (olay) => olay.preventDefault());
  return yenile;
}

const yerlesimListesi = listeKur({
  adres: "/yerlesimler", form: "#yerlesim-filtre", liste: "#yerlesim-liste",
  bosMesaj: "Bu filtreye uyan yerleşim yok.",
  satir: (y) => listeSatiri(y.ad,
    `${y.ilce}, rakım ${sayi(y.rakim_m)} m` + (y.nufus == null ? "" : `, nüfus ${sayi(y.nufus)}`),
    () => Detay.yerlesim(y.id),
    el("small", { textContent: y.hastane ? "Hastane" : "" })),
});

const yolListesi = listeKur({
  adres: "/yollar", form: "#yol-filtre", liste: "#yol-liste",
  bosMesaj: "Bu filtreye uyan yol yok.",
  satir: (y) => listeSatiri(yolAdi(y), `${sayi(y.uzunluk_km)} km, ${TIP[y.tip]}, hava: ${y.hava_bolgesi}`,
    () => Detay.yol(y.id), rozet(y.durum)),
});

// Yön yalnızca bir sıralama seçiliyken anlamlı.
$("#yerlesim-filtre [name=sirala]").addEventListener("change", (olay) => {
  $("#yerlesim-filtre [name=yon]").disabled = !olay.target.value;
});

for (const dugme of document.querySelectorAll("nav button")) {
  dugme.onclick = () => {
    for (const d of document.querySelectorAll("nav button")) {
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

// Tüm yolları okur, haritadaki renkleri ve özeti günceller.
let sonDurumlar = "";
let sonYolIstegi = 0;
async function yollariYenile() {
  const istek = ++sonYolIstegi;
  const yollar = await api("/yollar");
  // Beklerken daha yeni bir istek başladıysa bu yanıt eski olabilir: haritaya yazma.
  if (istek !== sonYolIstegi) return yollar;
  Harita.yollariCiz(yollar, Detay.yol);
  const say = (d) => yollar.filter((y) => y.durum === d).length;
  $("#ozet").textContent = yollar.length
    ? `${yollar.length} yol: ${say("acik")} açık, ${say("riskli")} riskli, ${say("kapali")} kapalı`
    : "Veri yok. Önce şu komutu çalıştırın: python -m app.seed";
  const durumlar = yollar.map((y) => y.id + y.durum).join();
  if (durumlar !== sonDurumlar) yolListesi(); // liste yalnızca gerçekten değişince yenilenir
  sonDurumlar = durumlar;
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
    const yollar = await yollariYenile();
    secenekleriYaz("#yol-filtre [name=hava_bolgesi]", yollar.map((y) => y.hava_bolgesi));
    yerlesimListesi();
  } catch (hata) {
    $("#ozet").replaceChildren(hataKutusu(hata, baslat));
  }
}

const sessizYenile = () => yollariYenile().catch(() => {}); // geçici hata: eldeki harita kalsın
document.addEventListener("yol-degisti", sessizYenile);
// Başka bir yetkilinin yaptığı değişiklik de haritaya yansısın.
setInterval(() => { if (!document.hidden && yerlesimler.size) sessizYenile(); }, 15000);

baslat();
