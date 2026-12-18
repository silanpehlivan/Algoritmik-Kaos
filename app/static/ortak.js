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

// Yazan istekler (PATCH, POST) sunucuda OPERATOR_ANAHTARI tanımlıysa X-Operator-Anahtari ister.
// Anahtar bir kez sorulur ve yalnızca bu sekmede (sessionStorage) tutulur; yanlışsa yeniden sorulur.
const OPERATOR = "operatorAnahtari";

async function api(adres, secenekler = {}, yeniden = true) {
  const yazan = (secenekler.method ?? "GET").toUpperCase() !== "GET";
  const basliklar = { ...(secenekler.headers ?? {}) };
  const anahtar = sessionStorage.getItem(OPERATOR);
  if (yazan && anahtar) basliklar["X-Operator-Anahtari"] = anahtar;
  let yanit;
  try {
    yanit = await fetch("/api" + adres, { ...secenekler, headers: basliklar });
  } catch {
    throw new Error("Sunucuya ulaşılamadı.");
  }
  const veri = await yanit.json().catch(() => null);
  if (yanit.status === 401 && yazan && yeniden) {
    const girilen = window.prompt("Bu işlem için operatör anahtarı gerekli:");
    if (girilen) {
      sessionStorage.setItem(OPERATOR, girilen.trim());
      return api(adres, secenekler, false);
    }
  }
  if (yanit.status === 401 && yazan) sessionStorage.removeItem(OPERATOR);
  if (!yanit.ok) throw new Error(veri?.hata ?? `Sunucu hatası (${yanit.status})`);
  return veri;
}

// Yerleşim, bağlı yolları ve ilçesinin havası. API'deki yol durumu elle verilen durumdur; haritadaki
// çizgiyle aynı görünsün diye yerine gösterilen saatin nihai durumu yazılır.
async function yerlesimGetir(id) {
  const [y, hava] = await Promise.all([
    api("/yerlesimler/" + encodeURIComponent(id)), havaGetir(yerlesimler.get(id)?.ilce)]);
  return { ...y, hava, bagli_yollar: y.bagli_yollar.map((r) => ({ ...r, durum: riskler.get(r.id)?.durum ?? r.durum })) };
}

const bilgiler = (ciftler) => el("dl", {}, ...ciftler.flatMap(([ad, deger]) =>
  [el("dt", { textContent: ad }), el("dd", { textContent: deger })]));

// Durum renk + simge + yazı ile anlatılır; renk tek başına bilgi taşımaz.
const SIMGE = { acik: "✓", riskli: "!", kapali: "✕" };
function rozet(durum, metin = DURUM[durum]) {
  const simge = el("span", { textContent: SIMGE[durum] + " " });
  simge.setAttribute("aria-hidden", "true");
  return el("span", { className: "rozet " + durum }, simge, metin);
}

// Ekran okuyucuya kısa bildirim. Her ileti aria-live alanına ayrı satır olarak eklenir:
// art arda gelen bildirimler birbirini silmez, aynı metin yeniden eklenince yeniden okunur.
function duyur(metin) {
  const ileti = el("p", { textContent: metin });
  $("#duyuru").append(ileti);
  setTimeout(() => ileti.remove(), 10000);
}

// ---------- Arka plan yenilemesi: kullanıcının yaptığı iş bozulmadan ekranı güncelleme ----------

// Kutunun içini yeni düğümlere göre günceller ama aynı kalanlara dokunmaz. Böylece klavye odağı,
// kaydırma konumu ve data-koru taşıyan parçalar (form, ses düğmeleri) olduğu gibi kalır.
// Satırların data-anahtar değeri farklıysa düğüm bütünüyle değişir; eski satırın tıklama işlevi kalmaz.
function yerindeYenile(kutu, yeniler) {
  const eskiler = [...kutu.childNodes];
  if (eskiler.length !== yeniler.length) {
    kutu.replaceChildren(...yeniler);
    return;
  }
  eskiler.forEach((eski, i) => {
    const yeni = yeniler[i];
    if (eski.isEqualNode(yeni) || eski.dataset?.koru) return;
    const yalnizIciFarkli = yeni.childNodes.length && eski.cloneNode().isEqualNode(yeni.cloneNode());
    if (yalnizIciFarkli) yerindeYenile(eski, [...yeni.childNodes]);
    else eski.replaceWith(yeni);
  });
}

// Liste baştan çizilirken odağı aynı kayıtta (data-anahtar) tutar. Kayıt artık listede yoksa
// (ör. süzgece uymuyorsa) odak aynı sıradaki kayda geçer, sayfanın başına düşmez.
function odagiKoru(kutu, ciz) {
  const kayitlar = () => [...kutu.querySelectorAll("[data-anahtar]")];
  const odak = document.activeElement;
  const sira = kayitlar().indexOf(odak);
  ciz();
  if (sira < 0) return;
  const yeni = kayitlar();
  const hedef = yeni.find((d) => d.dataset.anahtar === odak.dataset.anahtar) ?? yeni[Math.min(sira, yeni.length - 1)];
  hedef?.focus({ preventScroll: true });
}

// ---------- Metin anlatımı: detay paneli, metinsel harita ve sesli okuma aynı cümleleri kullanır ----------

const olcu = (n) => String(n).replace(".", ",");
const derece = (n) => (n < 0 ? "eksi " : "") + olcu(Math.abs(n));
const yolCumlesi = (yol, ad) =>
  `${ad}: ${olcu(yol.uzunluk_km)} kilometre, ${TIP[yol.tip].toLowerCase()}, ${DURUM[yol.durum].toLowerCase()}.`;

function yerlesimMetni(y) {
  return [
    `Seçilen yerleşim: ${y.ad}.`,
    `Tür: ${y.tur === "merkez" ? "İlçe merkezi" : "Köy"}. İlçe: ${y.ilce}.`,
    `Rakım: ${olcu(y.rakim_m)} metre.`,
    ...(y.nufus == null ? [] : [`Nüfus: ${y.nufus}.`]),
    `Hastane: ${y.hastane ? "Var" : "Yok"}.`,
    havaCumlesi(y.hava),
    `Bağlı yollar: ${y.bagli_yollar.length}. Durumları saat ${Saat.gosterilen()}:00 için.`,
    ...y.bagli_yollar.map((r) => yolCumlesi(r, r.komsu_ad)),
    `Komşu yerleşimler: ${y.komsular.map((k) => k.ad).join(", ") || "yok"}.`,
  ];
}

function yolMetni(yol) {
  return [
    `Seçilen yol: ${yerAdi(yol.baslangic)} ile ${yerAdi(yol.bitis)} arası.`,
    `Saat ${yol.saat} durumu: ${DURUM[yol.durum]}.`,
    `Uzunluk: ${olcu(yol.uzunluk_km)} kilometre. Tip: ${TIP[yol.tip]}.`,
    `En yüksek nokta: ${olcu(yol.en_yuksek_rakim_m)} metre. Hava bölgesi: ${yol.hava_bolgesi}.`,
    ...riskMetni(yol),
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
