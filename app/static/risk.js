// Yol detayındaki risk analizi. Skor, puanlar ve durumlar /api/risk yanıtından olduğu gibi yazılır;
// risk motoru app/risk.py'dedir, burada hesap yapılmaz.

// Skor düşükken yolun neden hâlâ kapalı ya da riskli göründüğünü açıklar.
const MANUEL_NOT = {
  kapali: "Bu yol elle kapatıldı. Hava düzelse de her saatte kapalı görünür.",
  riskli: "Bu yol elle riskli işaretlendi. Hiçbir saatte açık görünmez.",
};

// Aynı bilginin sesli okunan hâli.
function riskMetni(y) {
  const derece = (n) => (n < 0 ? "eksi " : "") + olcu(Math.abs(n));
  const p = y.etkenler;
  return [
    `Risk skoru: ${y.skor}. Hesaplanan durum: ${DURUM[y.hesaplanan_durum]}. Manuel durum: ${DURUM[y.manuel_durum]}.`,
    ...(MANUEL_NOT[y.manuel_durum] ? [MANUEL_NOT[y.manuel_durum]] : []),
    `Kar kalınlığı ${olcu(y.hava.kar_cm)} santimetre, ${p.kar} puan. Rüzgâr hızı saatte ${olcu(y.hava.ruzgar_kmh)} kilometre, ${p.ruzgar} puan.`,
    `Sıcaklık ${derece(y.hava.sicaklik_c)} derece, buzlanma ${p.buzlanma} puan. Yol tipi ${p.yol_tipi} puan, rakım ${p.rakim} puan.`,
  ];
}

function riskBolumu(y) {
  const etkenler = [
    ["Yol tipi", TIP[y.tip], y.etkenler.yol_tipi],
    ["Kar kalınlığı", sayi(y.hava.kar_cm) + " cm", y.etkenler.kar],
    ["Rüzgâr hızı", sayi(y.hava.ruzgar_kmh) + " km/sa", y.etkenler.ruzgar],
    ["En yüksek nokta", sayi(y.en_yuksek_rakim_m) + " m", y.etkenler.rakim],
    ["Sıcaklık (buzlanma)", sayi(y.hava.sicaklik_c) + " °C", y.etkenler.buzlanma],
  ];
  const baslikHucresi = (metin, scope) => el("th", { textContent: metin, scope });
  const hucre = (metin) => el("td", { textContent: metin });
  return el("div", { className: "risk" },
    el("h3", { textContent: `Risk analizi, ${y.saat}` }),
    bilgiler([
      ["Nihai durum", DURUM[y.durum]],
      ["Hesaplanan durum", DURUM[y.hesaplanan_durum]],
      ["Manuel durum", DURUM[y.manuel_durum]],
      ["Risk skoru", y.skor],
    ]),
    ...(MANUEL_NOT[y.manuel_durum] ? [el("p", { className: "soluk", textContent: MANUEL_NOT[y.manuel_durum] })] : []),
    el("table", {},
      el("thead", {}, el("tr", {}, ...["Etken", "Değer", "Puan"].map((ad) => baslikHucresi(ad, "col")))),
      el("tbody", {}, ...etkenler.map(([ad, deger, puan]) => el("tr", {}, baslikHucresi(ad, "row"), hucre(deger), hucre(puan)))),
      el("tfoot", {}, el("tr", {}, baslikHucresi("Toplam", "row"), hucre(""), hucre(y.skor)))));
}
