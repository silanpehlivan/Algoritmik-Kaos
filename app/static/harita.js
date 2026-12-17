// İster 1.4: Leaflet haritası.
// Her veri türü kendi katmanında durur; sonraki modüller yeni katman ekleyebilir.

const Harita = (() => {
  // Renge ek olarak çizgi deseni de farklı: renk körü kullanıcılar da ayırt edebilsin.
  const YOL_STILI = {
    acik: { color: "#1f8a4c", dashArray: null },
    riskli: { color: "#e07b00", dashArray: "11 8" },
    kapali: { color: "#d02c2c", dashArray: "2 9" },
  };

  // zoomSnap küçük olunca başlangıç görünümü ekrana daha sıkı oturur.
  const harita = L.map("harita", { zoomSnap: 0.25 }).setView([38.5, 42.3], 9);
  const yolKatmani = L.layerGroup().addTo(harita);
  const yerlesimKatmani = L.layerGroup().addTo(harita);
  const cizgiler = new Map(); // yol id -> haritadaki çizgi

  // Altlık internetten gelir. Gelmezse yalnızca uyarı çıkar, diğer katmanlar çalışır.
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18, attribution: "© OpenStreetMap katkıcıları",
  })
    .on("tileerror", () => { $("#altlik-uyari").hidden = false; })
    .on("tileload", () => { $("#altlik-uyari").hidden = true; })
    .addTo(harita);

  const konum = (id) => { const y = yerlesimler.get(id); return y && [y.lat, y.lon]; };

  function yerlesimleriCiz(tiklaninca) {
    yerlesimKatmani.clearLayers();
    // Dar ekranda merkez adları üst üste biner; orada ad yalnızca dokununca görünür.
    const genis = matchMedia("(min-width: 801px)").matches;
    for (const y of yerlesimler.values()) {
      const boyut = y.tur === "merkez" ? (genis ? 24 : 20) : (genis ? 15 : 12);
      L.marker([y.lat, y.lon], {
        icon: L.divIcon({
          className: `isaret ${y.tur}${y.hastane ? " hastane" : ""}`, iconSize: [boyut, boyut],
        }),
        title: y.ad, alt: y.ad, zIndexOffset: y.tur === "merkez" ? 1000 : 0,
      })
        .bindTooltip(el("span", { textContent: y.ad }),
          { permanent: genis && y.tur === "merkez", direction: "top", offset: [0, -boyut / 2] })
        .on("click", () => tiklaninca(y.id))
        .addTo(yerlesimKatmani);
    }
    const noktalar = [...yerlesimler.keys()].map(konum);
    if (noktalar.length) harita.fitBounds(noktalar, {
      paddingTopLeft: genis ? [45, 55] : [22, 25],
      paddingBottomRight: genis ? [45, 85] : [22, 90], // altta renk göstergesi var
    });
  }

  // Aynı fonksiyon hem ilk çizimi hem durum değişince yenilemeyi yapar.
  function yollariCiz(yollar, tiklaninca) {
    for (const yol of yollar) {
      const cizgi = cizgiler.get(yol.id);
      const etiket = el("span", { textContent: `${yolAdi(yol)}, ${yol.saat}: ${DURUM[yol.durum]}` });
      if (cizgi) { // zaten çizili: yalnızca renk ve etiket değişir
        cizgi.gorunen.setStyle(YOL_STILI[yol.durum]);
        cizgi.tiklanan.setTooltipContent(etiket);
        continue;
      }
      const uclar = [konum(yol.baslangic), konum(yol.bitis)];
      if (!uclar[0] || !uclar[1]) {
        console.warn("Ucu bilinmeyen yol çizilmedi:", yol.id);
        continue;
      }
      cizgiler.set(yol.id, {
        gorunen: L.polyline(uclar, { weight: 5, interactive: false, ...YOL_STILI[yol.durum] }).addTo(yolKatmani),
        // Üstteki saydam kalın çizgi, ince yola tıklamayı (özellikle telefonda) kolaylaştırır.
        tiklanan: L.polyline(uclar, { weight: 20, opacity: 0 })
          .bindTooltip(etiket, { sticky: true })
          .on("click", () => tiklaninca(yol.id))
          .addTo(yolKatmani),
      });
    }
  }

  // Seçilen yerleşimler detay panelinin altında kalıyorsa haritayı kaydırır.
  function gorunurYap(...idler) {
    const panel = $("#detay").getBoundingClientRect();
    const genis = matchMedia("(min-width: 801px)").matches;
    for (const id of idler) {
      if (konum(id)) harita.panInside(konum(id), {
        paddingTopLeft: [40, 60], paddingBottomRight: [genis ? panel.width + 50 : 40, 40],
      });
    }
  }

  // Pencere ya da üstteki saat uyarısı haritanın boyutunu değiştirince harita aynı yere bakmayı sürdürür.
  new ResizeObserver(() => harita.invalidateSize()).observe($("#harita"));
  return { yerlesimleriCiz, yollariCiz, gorunurYap };
})();
