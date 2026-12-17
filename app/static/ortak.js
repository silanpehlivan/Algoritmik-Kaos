// Ortak sabitler ve yardımcılar: API çağrısı, HTML elemanı üretme, biçimlendirme.

const DURUM = { acik: "Açık", riskli: "Riskli", kapali: "Kapalı" };
const TIP = { asfalt: "Asfalt", stabilize: "Stabilize", toprak: "Toprak" };

// id -> yerleşim. Yollarda yalnızca id var; ad ve koordinat buradan bulunur.
const yerlesimler = new Map();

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

// Durum renk + simge + yazı ile anlatılır; renk tek başına bilgi taşımaz.
const SIMGE = { acik: "✓", riskli: "!", kapali: "✕" };
function rozet(durum, metin = DURUM[durum]) {
  const simge = el("span", { textContent: SIMGE[durum] + " " });
  simge.setAttribute("aria-hidden", "true");
  return el("span", { className: "rozet " + durum }, simge, metin);
}

// Ekran okuyucuya kısa bildirim (aria-live alanı). Önce boşaltılır ki aynı metin de yeniden okunsun.
function duyur(metin) {
  $("#duyuru").textContent = "";
  setTimeout(() => { $("#duyuru").textContent = metin; }, 100);
}

// ---------- Metin anlatımı: detay paneli, metinsel harita ve sesli okuma aynı cümleleri kullanır ----------

const olcu = (n) => String(n).replace(".", ",");
const yolCumlesi = (yol, ad) =>
  `${ad}: ${olcu(yol.uzunluk_km)} kilometre, ${TIP[yol.tip].toLowerCase()}, ${DURUM[yol.durum].toLowerCase()}.`;

function yerlesimMetni(y) {
  return [
    `Seçilen yerleşim: ${y.ad}.`,
    `Tür: ${y.tur === "merkez" ? "İlçe merkezi" : "Köy"}. İlçe: ${y.ilce}.`,
    `Rakım: ${olcu(y.rakim_m)} metre.`,
    ...(y.nufus == null ? [] : [`Nüfus: ${y.nufus}.`]),
    `Hastane: ${y.hastane ? "Var" : "Yok"}.`,
    `Bağlı yollar: ${y.bagli_yollar.length}.`,
    ...y.bagli_yollar.map((r) => yolCumlesi(r, r.komsu_ad)),
    `Komşu yerleşimler: ${y.komsular.map((k) => k.ad).join(", ") || "yok"}.`,
  ];
}

function yolMetni(yol) {
  return [
    `Seçilen yol: ${yerAdi(yol.baslangic)} ile ${yerAdi(yol.bitis)} arası.`,
    `Durum: ${DURUM[yol.durum]}.`,
    `Uzunluk: ${olcu(yol.uzunluk_km)} kilometre. Tip: ${TIP[yol.tip]}.`,
    `En yüksek nokta: ${olcu(yol.en_yuksek_rakim_m)} metre. Hava bölgesi: ${yol.hava_bolgesi}.`,
  ];
}

// anahtar: liste yenilense de odağın aynı satıra dönebilmesi için kalıcı kimlik (ör. "yol:Y01").
function listeSatiri(baslik, aciklama, tikla, sag, anahtar) {
  const dugme = el("button", { type: "button", className: "satir", onclick: tikla },
    el("span", {}, baslik, el("small", { textContent: aciklama })));
  if (sag) dugme.append(sag);
  if (anahtar) dugme.dataset.anahtar = anahtar;
  return el("li", {}, dugme);
}

// Hata mesajı + "Tekrar dene" düğmesi.
function hataKutusu(hata, tekrar) {
  const kutu = el("div", { className: "mesaj hata" }, hata.message + " ",
    el("button", { type: "button", className: "ikincil", textContent: "Tekrar dene", onclick: tekrar }));
  kutu.setAttribute("role", "alert");
  return kutu;
}
