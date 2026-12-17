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
    const yaz = (...icerik) => { if (istek === sonIstek) $(liste).replaceChildren(...icerik); };
    if (!$(liste).children.length) yaz(el("li", { className: "mesaj", textContent: "Yükleniyor…" }));
    try {
      const kayitlar = await getir($(form));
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
  getir: (form) => api("/yerlesimler" + sorgu(form)), form: "#yerlesim-filtre", liste: "#yerlesim-liste",
  bosMesaj: "Bu filtreye uyan yerleşim yok.",
  satir: (y) => listeSatiri(y.ad,
    `${y.ilce}, rakım ${sayi(y.rakim_m)} m` + (y.nufus == null ? "" : `, nüfus ${sayi(y.nufus)}`),
    () => Detay.yerlesim(y.id),
    el("small", { textContent: y.hastane ? "Hastane" : "" })),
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

function ozetYaz(yollar, saat) {
  const say = (d) => yollar.filter((y) => y.durum === d).length;
  const metin = yollar.length
    ? `${saat}:00 itibarıyla ${yollar.length} yol: ${say("acik")} açık, ${say("riskli")} riskli, ${say("kapali")} kapalı`
    : "Veri yok. Önce şu komutu çalıştırın: python -m app.seed";
  if ($("#ozet").textContent !== metin) $("#ozet").textContent = metin; // ekran okuyucu yalnızca değişince okusun
}

// Seçili saatin risk verisini alır; harita, özet, yol listesi ve açık detay birlikte güncellenir.
let sonDurumlar = "";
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
    riskler.clear();
    for (const y of yollar) riskler.set(y.id, y);
    Saat.veriGeldi(saat);
    Harita.yollariCiz(yollar, Detay.yol);
    ozetYaz(yollar, saat);
    Detay.yenile();
    if (!sonDurumlar) secenekleriYaz("#yol-filtre [name=hava_bolgesi]", yollar.map((y) => y.hava_bolgesi));
    const durumlar = yollar.map((y) => y.id + y.durum + y.manuel_durum).join();
    if (durumlar !== sonDurumlar) yolListesi(); // liste yalnızca gerçekten değişince yenilenir
    sonDurumlar = durumlar;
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
    yerlesimListesi();
    await yollariYenile();
  } catch (hata) {
    $("#ozet").replaceChildren(hataKutusu(hata, baslat));
  }
}

const sessizYenile = () => yollariYenile().catch(() => {}); // açılış hatasının uyarısı zaten ekranda
document.addEventListener("saat-degisti", sessizYenile);
document.addEventListener("yol-degisti", sessizYenile);
// Başka bir yetkilinin yaptığı değişiklik de haritaya yansısın.
setInterval(() => { if (!document.hidden && yerlesimler.size) sessizYenile(); }, 15000);

baslat();
