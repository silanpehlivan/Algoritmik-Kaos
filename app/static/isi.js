// Isı haritası katmanları (Leaflet.heat). Veriler yalnızca API'den gelir: risk skorları /api/risk,
// hava /api/hava. Yollar, yerleşimler ve rota üstte görünür kalır; katman tıklamayı engellemez (stil.css).
// Hava ilçe başına tek ölçümdür: yalnızca ilçe merkezinde bir nokta çizilir ve "tahmini görselleştirme" yazılır.

const Isi = (() => {
  const secim = $("#katman");
  const gosterge = $("#isi-gosterge");
  const RISK_RENK = { 0.3: "#1f8a4c", 0.55: "#e6c700", 0.75: "#e07b00", 1: "#d02c2c" };
  const HAVA = {
    kar: { alan: "kar_cm", ad: "Kar kalınlığı", birim: "cm", renk: { 0.3: "#bfe3ff", 0.7: "#4f9be8", 1: "#123c8c" } },
    sicaklik: { alan: "sicaklik_c", ad: "Sıcaklık", birim: "°C", renk: { 0.3: "#2b5fd9", 0.65: "#f2d34b", 1: "#d0402c" } },
    ruzgar: { alan: "ruzgar_kmh", ad: "Rüzgâr hızı", birim: "km/sa", renk: { 0.3: "#d9c2ff", 0.7: "#8a52d9", 1: "#4a148c" } },
  };
  let katman = null;
  let sonIstek = 0;

  function kaldir() {
    if (katman) Harita.harita.removeLayer(katman);
    katman = null;
  }

  function ilceKonumu(ilce) {
    const yerler = [...yerlesimler.values()].filter((y) => y.ilce === ilce);
    const merkez = yerler.find((y) => y.tur === "merkez") ?? yerler[0];
    return merkez && [merkez.lat, merkez.lon];
  }

  async function ciz() {
    const istek = ++sonIstek;
    const tur = secim.value;
    const saat = Saat.secili();
    if (tur === "yol") { kaldir(); gosterge.hidden = true; return; }
    try {
      let noktalar, metin, renk, yaricap;
      if (tur === "risk") {
        const yollar = await api("/risk?saat=" + saat);
        const skorlar = yollar.map((y) => y.skor);
        const tavan = Math.max(8, ...skorlar);
        noktalar = yollar.flatMap((y) => {
          const a = yerlesimler.get(y.baslangic), b = yerlesimler.get(y.bitis);
          if (!a || !b) return [];
          return Array.from({ length: 9 }, (_, i) => [a.lat + (b.lat - a.lat) * i / 8, a.lon + (b.lon - a.lon) * i / 8, y.skor / tavan]);
        });
        renk = RISK_RENK; yaricap = 22;
        metin = `Risk ısı haritası, ${saat}:00. Yollar boyunca örnek noktalar gerçek risk skoruyla ağırlıklı. `
          + `Bu saatte skorlar ${Math.min(...skorlar)} ile ${Math.max(...skorlar)} arasında. `
          + "Yeşil: düşük (skor 0–2), sarı: orta (3–4), turuncu: yüksek (5–6), kırmızı: kritik (7 ve üzeri). Renk yoğunluğu yakın yollarda birikir.";
      } else {
        const t = HAVA[tur];
        const kayitlar = (await api("/hava?saat=" + saat)).filter((k) => ilceKonumu(k.ilce));
        const degerler = kayitlar.map((k) => k[t.alan]);
        const enaz = Math.min(...degerler), encok = Math.max(...degerler);
        noktalar = kayitlar.map((k) => [...ilceKonumu(k.ilce), 0.25 + 0.75 * (encok === enaz ? 1 : (k[t.alan] - enaz) / (encok - enaz))]);
        renk = t.renk; yaricap = 45;
        metin = `${t.ad}, ${saat}:00: ${sayi(enaz)} ${t.birim} ile ${sayi(encok)} ${t.birim} arası (${kayitlar.map((k) => `${k.ilce} ${sayi(k[t.alan])}`).join(", ")}). `
          + "Tahmini görselleştirme: değerler yalnızca ilçe başına tek ölçümdür; ilçe merkezinde gösterilir, aradaki noktalar için ölçüm yoktur.";
      }
      if (istek !== sonIstek) return;
      kaldir();
      katman = L.heatLayer(noktalar, { radius: yaricap, blur: yaricap * 0.8, max: 1, minOpacity: 0.25, gradient: renk }).addTo(Harita.harita);
      gosterge.textContent = metin;
      gosterge.hidden = false;
    } catch (hata) {
      if (istek !== sonIstek) return;
      kaldir();
      gosterge.textContent = "Isı haritası verisi alınamadı: " + hata.message;
      gosterge.hidden = false;
    }
  }

  secim.addEventListener("change", ciz);
  document.addEventListener("saat-degisti", () => { if (secim.value !== "yol") ciz(); });
  return { ciz };
})();
