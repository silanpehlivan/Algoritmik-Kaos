// İster 1.6: yerleşim detay paneli. Yola tıklanınca yol bilgisi ve durum formu (1.5 API'si).

const Detay = (() => {
  const panel = $("#detay");
  let sonIstek = 0; // hızlı tıklamalarda geç gelen eski yanıt yenisinin üzerine yazmasın
  let acan = null; // paneli açan düğme: kapanınca odak ona döner

  function kapat() {
    if (panel.hidden) return;
    sonIstek++;
    Ses.durdur();
    const odakPanelde = panel.contains(document.activeElement);
    panel.hidden = true;
    if (!odakPanelde) return;
    // Liste bu arada yenilendiyse eski düğme yok olmuştur; aynı kaydın yeni düğmesini bul.
    const yeni = acan?.isConnected ? acan
      : [...document.querySelectorAll("main [data-anahtar]")].find((d) => d.dataset.anahtar === acan?.dataset.anahtar);
    (yeni?.offsetParent ? yeni : $("#listeler [aria-pressed=true]")).focus();
  }

  function goster(...icerik) {
    const odakPanelde = panel.contains(document.activeElement);
    const dugme = el("button", { type: "button", className: "kapat", textContent: "×", onclick: kapat });
    dugme.setAttribute("aria-label", "Paneli kapat");
    panel.replaceChildren(dugme, ...icerik);
    panel.hidden = false;
    panel.scrollTop = 0;
    if (odakPanelde) odakla(); // yüklenirken kullanıcı başka yere geçtiyse odağı çalma
  }

  // Odak başlığa geçer; ekran okuyucu yeni başlığı okur.
  function odakla() {
    const baslik = panel.querySelector("h2");
    if (baslik) baslik.tabIndex = -1;
    (baslik ?? panel).focus({ preventScroll: true });
  }

  // Yükleniyor -> içerik ya da hata akışı iki panel türünde de aynı.
  async function ac(yukle, ciz, tekrar) {
    const istek = ++sonIstek;
    Ses.durdur();
    const odak = document.activeElement;
    if (odak !== document.body && !panel.contains(odak)) acan = odak;
    goster(el("p", { className: "mesaj", textContent: "Yükleniyor…" }));
    odakla();
    try {
      const veri = await yukle();
      if (istek === sonIstek) ciz(veri);
    } catch (hata) {
      if (istek === sonIstek) goster(hataKutusu(hata, tekrar));
    }
  }

  const bilgiler = (ciftler) => el("dl", {}, ...ciftler.flatMap(([ad, deger]) =>
    [el("dt", { textContent: ad }), el("dd", { textContent: deger })]));

  const bolum = (baslik, satirlar, bosMesaj) => [
    el("h3", { textContent: baslik }),
    satirlar.length ? el("ul", { className: "liste" }, ...satirlar) : el("p", { className: "soluk", textContent: bosMesaj }),
  ];

  // ---------- yerleşim ----------

  const yerlesim = (id) => ac(
    () => api("/yerlesimler/" + encodeURIComponent(id)),
    (y) => {
      goster(
        el("h2", { textContent: y.ad }),
        Ses.denetim(() => yerlesimMetni(y)),
        bilgiler([
          ["Tür", y.tur === "merkez" ? "İlçe merkezi" : "Köy"],
          ["İlçe", y.ilce],
          ["Rakım", sayi(y.rakim_m) + " m"],
          ["Konum", `${y.lat}, ${y.lon}`],
          ...(y.nufus == null ? [] : [["Nüfus", sayi(y.nufus)]]),
          ["Hastane", y.hastane ? "Var" : "Yok"],
        ]),
        ...bolum(`Bağlı yollar (${y.bagli_yollar.length})`, y.bagli_yollar.map((r) => listeSatiri(
          `${r.komsu_ad} yolu`, `${sayi(r.uzunluk_km)} km, ${TIP[r.tip]}`, () => yol(r.id), rozet(r.durum))),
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

  function durumFormu(y) {
    const hata = el("p", { className: "hata", hidden: true });
    hata.setAttribute("role", "alert");
    const dugme = el("button", { className: "birincil", textContent: "Durumu değiştir" });
    const form = el("form", {},
      el("label", {}, "Yeni durum", el("select", { name: "yeni_durum" },
        ...Object.keys(DURUM).filter((d) => d !== y.durum).map((d) => el("option", { value: d, textContent: DURUM[d] })))),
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
        duyur(`${yolAdi(y)} yolunun durumu değiştirildi.`);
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
      const adres = "/yollar/" + encodeURIComponent(id);
      // Geçmiş alınamazsa yol bilgisi yine gösterilir.
      return Promise.all([api(adres), api(adres + "/gecmis").catch(() => null)]);
    },
    ([y, gecmis]) => {
      goster(
        el("h2", { textContent: yolAdi(y) }), rozet(y.durum),
        Ses.denetim(() => yolMetni(y)),
        bilgiler([
          ["Yol no", y.id],
          ["Uzunluk", sayi(y.uzunluk_km) + " km"],
          ["Tip", TIP[y.tip]],
          ["En yüksek nokta", sayi(y.en_yuksek_rakim_m) + " m"],
          ["Hava bölgesi", y.hava_bolgesi],
        ]),
        ...bolum("Uçlar", [y.baslangic, y.bitis].map((u) => listeSatiri(yerAdi(u), "Detayı aç", () => yerlesim(u))), ""),
        el("h3", { textContent: "Durumu değiştir" }), durumFormu(y),
        ...bolum("Durum geçmişi", (gecmis ?? []).map(gecmisSatiri).reverse(),
          gecmis ? "Henüz değişiklik yok." : "Geçmiş alınamadı."));
      Harita.gorunurYap(y.baslangic, y.bitis);
    },
    () => yol(id));

  return { yerlesim, yol, kapat };
})();
