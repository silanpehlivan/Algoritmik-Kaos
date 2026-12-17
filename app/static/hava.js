// Hava durumu (2.1): yerleşimin ilçesi ya da yolun hava bölgesi için, haritada gösterilen saatte.
// Değerler /api/hava yanıtından olduğu gibi yazılır; yanıt gelmezse bu söylenir, yerine değer konmaz.

async function havaGetir(ilce) {
  const sorgu = new URLSearchParams({ ilce, saat: Saat.gosterilen() ?? Saat.secili() });
  return api("/hava?" + sorgu).then(([kayit]) => kayit, () => null);
}

function havaBolumu(ilce, hava) {
  return el("div", {},
    el("h3", { textContent: `Hava durumu, ${ilce} ilçesi` }),
    el("p", { className: "soluk", textContent: hava
      ? new Date(hava.zaman).toLocaleString("tr-TR", { dateStyle: "long", timeStyle: "short" })
      : "Hava bilgisi alınamadı." }),
    ...(hava ? [bilgiler([
      ["Kar kalınlığı", sayi(hava.kar_cm) + " cm"],
      ["Rüzgâr hızı", sayi(hava.ruzgar_kmh) + " km/sa"],
      ["Sıcaklık", sayi(hava.sicaklik_c) + " °C"],
    ])] : []));
}

// Aynı bilginin metinsel harita ve sesli okuma için cümle hâli.
const havaCumlesi = (hava) => hava
  ? `Hava, saat ${hava.saat}: kar kalınlığı ${olcu(hava.kar_cm)} santimetre, rüzgâr saatte ${olcu(hava.ruzgar_kmh)} kilometre, sıcaklık ${derece(hava.sicaklik_c)} derece.`
  : "Hava bilgisi alınamadı.";
