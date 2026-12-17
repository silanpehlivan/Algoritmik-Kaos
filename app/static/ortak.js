// Ortak sabitler ve yardımcılar: API çağrısı, HTML elemanı üretme, biçimlendirme.

const DURUM = { acik: "Açık", riskli: "Riskli", kapali: "Kapalı" };
const TIP = { asfalt: "Asfalt", stabilize: "Stabilize", toprak: "Toprak" };

// id -> yerleşim. Yollarda yalnızca id var; ad ve koordinat buradan bulunur.
const yerlesimler = new Map();

// id -> yolun haritada gösterilen saatteki risk kaydı (/api/risk). durum: o saatteki nihai durum.
// manuel_durum: veritabanında elle verilmiş durum. Ekranda ikisi hep ayrı adla gösterilir.
const riskler = new Map();

const $ = (secici) => document.querySelector(secici);
const sayi = (n) => Number(n).toLocaleString("tr-TR");
const yerAdi = (id) => yerlesimler.get(id)?.ad ?? id;
const yolAdi = (yol) => `${yerAdi(yol.baslangic)} – ${yerAdi(yol.bitis)}`;

// Metinler textContent ile yazılır; kullanıcının girdiği gerekçe HTML olarak çalışamaz.
function el(etiket, ozellikler = {}, ...cocuklar) {
  const e = Object.assign(document.createElement(etiket), ozellikler);
  e.append(...cocuklar);
  return e;
}

async function api(adres, secenekler) {
  let yanit;
  try {
    yanit = await fetch("/api" + adres, secenekler);
  } catch {
    throw new Error("Sunucuya ulaşılamadı.");
  }
  const veri = await yanit.json().catch(() => null);
  if (!yanit.ok) throw new Error(veri?.hata ?? `Sunucu hatası (${yanit.status})`);
  return veri;
}

const bilgiler = (ciftler) => el("dl", {}, ...ciftler.flatMap(([ad, deger]) =>
  [el("dt", { textContent: ad }), el("dd", { textContent: deger })]));

const rozet = (durum) => el("span", { className: "rozet " + durum, textContent: DURUM[durum] });

function listeSatiri(baslik, aciklama, tikla, sag) {
  const dugme = el("button", { type: "button", className: "satir", onclick: tikla },
    el("span", {}, baslik, el("small", { textContent: aciklama })));
  if (sag) dugme.append(sag);
  return el("li", {}, dugme);
}

// Hata mesajı + "Tekrar dene" düğmesi.
function hataKutusu(hata, tekrar) {
  const kutu = el("div", { className: "mesaj hata" }, hata.message + " ",
    el("button", { type: "button", className: "ikincil", textContent: "Tekrar dene", onclick: tekrar }));
  kutu.setAttribute("role", "alert");
  return kutu;
}
