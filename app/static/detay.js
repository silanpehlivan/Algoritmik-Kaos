// İster 1.6: yerleşim detay paneli. Yola tıklanınca yol bilgisi ve durum formu (1.5 API'si).

const Detay = (() => {
  const panel = $("#detay");
  let sonIstek = 0; // hızlı tıklamalarda geç gelen eski yanıt yenisinin üzerine yazmasın
  let saatliler = []; // panelde seçili saate bağlı parçalar: { dugum, uret }

  function kapat() {
    sonIstek++;
    saatliler = [];
    panel.hidden = true;
  }

  // Saat değişince yalnızca bu parçalar yeniden çizilir; formda yazılanlar ve kaydırma yeri korunur.
  function saatli(uret) {
    const parca = { dugum: uret(), uret };
    saatliler.push(parca);
    return parca.dugum;
  }

  // uygulama.js, yeni risk verisi gelince çağırır.
  function yenile() {
    for (const parca of saatliler) {
      const yeni = parca.uret();
      if (parca.dugum.isEqualNode(yeni)) continue;
      parca.dugum.replaceWith(yeni);
      parca.dugum = yeni;
    }
  }

  function goster(...icerik) {
    const dugme = el("button", { type: "button", className: "kapat", textContent: "×", onclick: kapat });
    dugme.setAttribute("aria-label", "Paneli kapat");
    panel.replaceChildren(dugme, ...icerik);
    panel.hidden = false;
  }

  // Yükleniyor -> içerik ya da hata akışı iki panel türünde de aynı.
  async function ac(yukle, ciz, tekrar) {
    const istek = ++sonIstek;
    saatliler = [];
    goster(el("p", { className: "mesaj", textContent: "Yükleniyor…" }));
    try {
      const veri = await yukle();
      if (istek === sonIstek) ciz(veri);
    } catch (hata) {
      if (istek === sonIstek) goster(hataKutusu(hata, tekrar));
    }
  }

  const bolum = (baslik, satirlar, bosMesaj) => [
    el("h3", {}, ...[baslik].flat()),
    satirlar.length ? el("ul", { className: "liste" }, ...satirlar) : el("p", { className: "soluk", textContent: bosMesaj }),
  ];

  const saatYazisi = () => saatli(() =>
    el("span", { textContent: Saat.gosterilen() ? `, saat ${Saat.gosterilen()}:00` : "" }));

  // ---------- yerleşim ----------

  const yerlesim = (id) => ac(
    () => api("/yerlesimler/" + encodeURIComponent(id)),
    (y) => {
      goster(
        el("h2", { textContent: y.ad }),
        bilgiler([
          ["Tür", y.tur === "merkez" ? "İlçe merkezi" : "Köy"],
          ["İlçe", y.ilce],
          ["Rakım", sayi(y.rakim_m) + " m"],
          ["Konum", `${y.lat}, ${y.lon}`],
          ...(y.nufus == null ? [] : [["Nüfus", sayi(y.nufus)]]),
          ["Hastane", y.hastane ? "Var" : "Yok"],
        ]),
        // r.durum elle verilen durumdur; rozet, haritadaki çizgiyle aynı olsun diye risk kaydından gelir.
        ...bolum([`Bağlı yollar (${y.bagli_yollar.length})`, saatYazisi()], y.bagli_yollar.map((r) => listeSatiri(
          `${r.komsu_ad} yolu`, `${sayi(r.uzunluk_km)} km, ${TIP[r.tip]}`, () => yol(r.id),
          saatli(() => riskler.has(r.id) ? rozet(riskler.get(r.id).durum) : el("span")))),
          "Bu yerleşime bağlı yol yok."),
        ...bolum(`Komşu yerleşimler (${y.komsular.length})`, y.komsular.map((k) => listeSatiri(
          k.ad, `${k.ilce}, rakım ${sayi(k.rakim_m)} m`, () => yerlesim(k.id))),
          "Komşu yerleşim yok."));
      Harita.gorunurYap(y.id);
    },
    () => yerlesim(id));

  // ---------- yol ----------

  const gecmisSatiri = (k) => el("li", { className: "kayit" },
    `${DURUM[k.eski_durum]} → ${DURUM[k.yeni_durum]}: ${k.gerekce}`,
    el("small", { textContent: `${k.degistiren}, ${new Date(k.zaman).toLocaleString("tr-TR")}` }));

  // Form yalnızca elle verilen durumu değiştirir; saate göre hesaplanan durum veritabanına yazılmaz.
  function durumFormu(y, risk) {
    const hata = el("p", { className: "hata", hidden: true });
    hata.setAttribute("role", "alert");
    const dugme = el("button", { className: "birincil", textContent: "Durumu değiştir" });
    const form = el("form", {},
      saatli(() => el("p", { className: "soluk", textContent:
        `Şu anki manuel durum: ${DURUM[risk().manuel_durum]}. Buradaki seçim, havaya göre hesaplanan durumu değiştirmez.` })),
      el("label", {}, "Yeni manuel durum", el("select", { name: "yeni_durum" },
        ...Object.keys(DURUM).filter((d) => d !== y.manuel_durum).map((d) => el("option", { value: d, textContent: DURUM[d] })))),
      el("label", {}, "Değiştiren", el("input", { name: "degistiren", required: true, placeholder: "Ad soyad" })),
      el("label", {}, "Gerekçe", el("input", { name: "gerekce", required: true, placeholder: "Örn. tipi, görüş yok" })),
      hata, dugme);
    form.onsubmit = async (olay) => {
      olay.preventDefault();
      dugme.disabled = true;
      hata.hidden = true;
      try {
        await api(`/yollar/${encodeURIComponent(y.id)}/durum`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(Object.fromEntries(new FormData(form))),
        });
        yol(y.id);
        document.dispatchEvent(new Event("yol-degisti")); // harita ve listeyi yeniler (uygulama.js)
      } catch (h) {
        hata.textContent = h.message;
        hata.hidden = false;
        dugme.disabled = false;
      }
    };
    return form;
  }

  const yol = (id) => ac(
    () => {
      const kimlik = encodeURIComponent(id);
      return Promise.all([
        api(`/risk/${kimlik}?saat=${Saat.gosterilen() ?? Saat.secili()}`), // haritadaki saatle aynı
        api(`/yollar/${kimlik}/gecmis`).catch(() => null), // geçmiş alınamazsa yol bilgisi yine gösterilir
        riskler.get(id),
      ]);
    },
    ([y, gecmis, onceki]) => {
      // Beklerken harita yenilendiyse (ör. saat değişti) ondaki kayıt daha günceldir, bu yanıt yazılmaz.
      if (onceki && riskler.get(id) === onceki) riskler.set(id, y);
      const risk = () => riskler.get(id) ?? y;
      goster(
        el("h2", { textContent: yolAdi(y) }), saatli(() => rozet(risk().durum)),
        bilgiler([
          ["Yol no", y.id],
          ["Uzunluk", sayi(y.uzunluk_km) + " km"],
          ["Tip", TIP[y.tip]],
          ["En yüksek nokta", sayi(y.en_yuksek_rakim_m) + " m"],
          ["Hava bölgesi", y.hava_bolgesi],
        ]),
        saatli(() => riskBolumu(risk())),
        ...bolum("Uçlar", [y.baslangic, y.bitis].map((u) => listeSatiri(yerAdi(u), "Detayı aç", () => yerlesim(u))), ""),
        el("h3", { textContent: "Manuel durumu değiştir" }), durumFormu(y, risk),
        ...bolum("Durum geçmişi", (gecmis ?? []).map(gecmisSatiri).reverse(),
          gecmis ? "Henüz değişiklik yok." : "Geçmiş alınamadı."));
      Harita.gorunurYap(y.baslangic, y.bitis);
    },
    () => yol(id));

  addEventListener("keydown", (olay) => { if (olay.key === "Escape") kapat(); });
  return { yerlesim, yol, yenile };
})();
