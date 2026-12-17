// Yol detayındaki risk analizi. Skor, puanlar ve durumlar /api/risk yanıtından olduğu gibi yazılır;
// risk motoru app/risk.py'dedir, burada hesap yapılmaz.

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
    el("table", {},
      el("thead", {}, el("tr", {}, ...["Etken", "Değer", "Puan"].map((ad) => baslikHucresi(ad, "col")))),
      el("tbody", {}, ...etkenler.map(([ad, deger, puan]) => el("tr", {}, baslikHucresi(ad, "row"), hucre(deger), hucre(puan)))),
      el("tfoot", {}, el("tr", {}, baslikHucresi("Toplam", "row"), hucre(""), hucre(y.skor)))));
}
