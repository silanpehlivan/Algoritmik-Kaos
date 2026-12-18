// İster 1.6: yerleşim detay paneli. Yola tıklanınca yol bilgisi ve durum formu (1.5 API'si).
// Panel açıkken veri arka planda yenilenir; kullanıcının odağı, formu ve dinlediği metin bozulmaz.

const Detay = (() => {
  const panel = $("#detay");
  let acik = null; // ekrandaki kayıt: { tur, veri }
  let acan = null; // paneli açan düğme: kapanınca odak ona döner
  let sonIstek = 0; // hızlı tıklamalarda geç gelen eski yanıt yenisinin üzerine yazmasın
  let sonYenileme = 0; // aynı koruma, arka plan yenilemesi için
  let gecikenYenileme = false; // panel yüklenirken veri yenilendi (ör. saat değişti)

  // ---------- açma, yenileme, kapama ----------

  function kapatDugmesi() {
    const dugme = el("button", { type: "button", className: "kapat", textContent: "×", onclick: kapat });
    dugme.setAttribute("aria-label", "Paneli kapat");
    return dugme;
  }

  function goster(...icerik) {
    const odakPanelde = panel.contains(document.activeElement);
    panel.replaceChildren(kapatDugmesi(), ...icerik);
    panel.hidden = false;
    panel.scrollTop = 0;
    if (odakPanelde) odakla(); // yüklenirken kullanıcı başka yere geçtiyse odağı çalma
  }

  // Odak başlığa geçer; ekran okuyucu yeni başlığı okur.
  function odakla() {
    (panel.querySelector("h2") ?? panel).focus({ preventScroll: true });
  }

  async function ac(tur, id) {
    const istek = ++sonIstek;
    acik = null;
    gecikenYenileme = false;
    Ses.durdur();
    const odak = document.activeElement;
    if (odak !== document.body && !panel.contains(odak)) acan = odak;
    goster(el("p", { className: "mesaj", textContent: "Yükleniyor…" }));
    odakla();
    try {
      const veri = await TURLER[tur].al(id);
      if (istek !== sonIstek) return;
      acik = { tur, veri };
      goster(...TURLER[tur].icerik(veri));
      Harita.gorunurYap(...TURLER[tur].noktalar(veri));
      if (gecikenYenileme) yenile(); // gösterilen veri, beklerken eskidi
    } catch (hata) {
      if (istek === sonIstek) goster(hataKutusu(hata, () => ac(tur, id)));
    }
  }

  // Arka plan yenilemesi (uygulama.js çağırır): yalnızca değişen yerler yeniden yazılır.
  async function yenile() {
    const kayit = acik;
    const istek = ++sonYenileme;
    if (!kayit) {
      gecikenYenileme = true;
      return;
    }
    const veri = await TURLER[kayit.tur].al(kayit.veri.id).catch(() => null);
    // Alınamadıysa eldeki bilgi kalır. Bu arada panel ya da istek değiştiyse yanıt artık eskidir.
    if (!veri || kayit !== acik || istek !== sonYenileme) return;
    veri.gecmis ??= kayit.veri.gecmis;
    const manuelDegisti = veri.manuel_durum !== kayit.veri.manuel_durum; // yerleşimde bu alan yoktur: hep aynı
    kayit.veri = veri;
    yerindeYenile(panel, [kapatDugmesi(), ...TURLER[kayit.tur].icerik(veri)]);
    if (manuelDegisti) formuGuncelle(veri);
    Ses.bilgiYenilendi();
  }

  function kapat() {
    if (panel.hidden) return;
    sonIstek++;
    acik = null;
    Ses.durdur(panel);
    const odakPanelde = panel.contains(document.activeElement);
    panel.hidden = true;
    panel.replaceChildren();
    Harita.secimiBirak();
    if (!odakPanelde) return;
    // Liste bu arada yenilendiyse eski düğme yok olmuştur; aynı kaydın yeni düğmesini bul.
    const yeni = acan?.isConnected ? acan
      : [...document.querySelectorAll("main [data-anahtar]")].find((d) => d.dataset.anahtar === acan?.dataset.anahtar);
    (yeni?.offsetParent ? yeni : $("#listeler [aria-pressed=true]")).focus();
  }

  // ---------- içerik ----------

  const baslik = (metin) => el("h2", { textContent: metin, tabIndex: -1 });
  const sesDenetimi = () => Ses.denetim(() => TURLER[acik.tur].metin(acik.veri));

  const bolum = (ad, satirlar, bosMesaj) => [
    el("h3", { textContent: ad }),
    satirlar.length ? el("ul", { className: "liste" }, ...satirlar) : el("p", { className: "soluk", textContent: bosMesaj }),
  ];

  const gecmisSatiri = (k) => el("li", { className: "kayit" },
    `${DURUM[k.eski_durum]} → ${DURUM[k.yeni_durum]}: ${k.gerekce}`,
    el("small", { textContent: `${k.degistiren}, ${new Date(k.zaman).toLocaleString("tr-TR")}` }));

  // İki panel türü. al: API'den veri, icerik: ekran, metin: sesli okuma, noktalar: haritada görünecek yerler.
  const TURLER = {
    yerlesim: {
      al: yerlesimGetir,
      metin: yerlesimMetni,
      noktalar: (y) => [y.id],
      icerik: (y) => [
        baslik(y.ad),
        sesDenetimi(),
        bilgiler([
          ["Tür", y.tur === "merkez" ? "İlçe merkezi" : "Köy"],
          ["İlçe", y.ilce],
          ["Rakım", sayi(y.rakim_m) + " m"],
          ["Konum", `${y.lat}, ${y.lon}`],
          ...(y.nufus == null ? [] : [["Nüfus", sayi(y.nufus)]]),
          ["Hastane", y.hastane ? "Var" : "Yok"],
        ]),
        el("div", { className: "rota-islem" },
          el("button", { type: "button", className: "ikincil", textContent: "En yakın hastaneye rota", onclick: () => Rota.buradan(y.id) })),
        havaBolumu(y.ilce, y.hava),
        ...bolum(`Bağlı yollar (${y.bagli_yollar.length}), saat ${Saat.gosterilen()}:00`, y.bagli_yollar.map((r) => listeSatiri(
          `${r.komsu_ad} yolu`, `${sayi(r.uzunluk_km)} km, ${TIP[r.tip]}`, () => ac("yol", r.id), rozet(r.durum), "detay-yol:" + r.id)),
          "Bu yerleşime bağlı yol yok."),
        ...bolum(`Komşu yerleşimler (${y.komsular.length})`, y.komsular.map((k) => listeSatiri(
          k.ad, `${k.ilce}, rakım ${sayi(k.rakim_m)} m`, () => ac("yerlesim", k.id), null, "detay-yer:" + k.id)),
          "Komşu yerleşim yok."),
      ],
    },
    yol: {
      al: async (id) => {
        const kimlik = encodeURIComponent(id);
        const [yol, hava, gecmis] = await Promise.all([
          api(`/risk/${kimlik}?saat=${Saat.gosterilen() ?? Saat.secili()}`), // haritadaki saatle aynı
          havaGetir(riskler.get(id)?.hava_bolgesi),
          api(`/yollar/${kimlik}/gecmis`).catch(() => null), // geçmiş alınamazsa yol bilgisi yine gösterilir
        ]);
        return { ...yol, hava_kaydi: hava, gecmis };
      },
      metin: yolMetni,
      noktalar: (y) => [y.baslangic, y.bitis],
      icerik: (y) => [
        baslik(yolAdi(y)),
        rozet(y.durum),
        sesDenetimi(),
        bilgiler([
          ["Yol no", y.id],
          ["Uzunluk", sayi(y.uzunluk_km) + " km"],
          // Ek geliştirme: rotanın bu yola verdiği ağırlık (riskli ×1,5, kapalı geçilemez); API'den gelir.
          ["Hissedilen uzaklık", y.hissedilen_km == null ? "Geçilemez (yol kapalı)"
            : sayi(y.hissedilen_km) + " km" + (y.durum === "riskli" ? " (riskli yol 1,5 kat sayılır)" : "")],
          ["Tip", TIP[y.tip]],
          ["En yüksek nokta", sayi(y.en_yuksek_rakim_m) + " m"],
          ["Hava bölgesi", y.hava_bolgesi],
        ]),
        havaBolumu(y.hava_bolgesi, y.hava_kaydi),
        riskBolumu(y),
        ...bolum("Uçlar", [y.baslangic, y.bitis].map((u) =>
          listeSatiri(yerAdi(u), "Detayı aç", () => ac("yerlesim", u), null, "detay-yer:" + u)), ""),
        el("h3", { textContent: "Manuel durumu değiştir" }),
        durumFormu(y),
        ...bolum("Durum geçmişi", (y.gecmis ?? []).map(gecmisSatiri).reverse(),
          y.gecmis ? "Henüz değişiklik yok." : "Geçmiş alınamadı."),
      ],
    },
  };

  // ---------- durum değiştirme formu ----------

  const durumSecenekleri = (simdiki) => Object.keys(DURUM).filter((d) => d !== simdiki)
    .map((d) => el("option", { value: d, textContent: DURUM[d] }));

  const manuelDurumYazisi = (y) =>
    `Şu anki manuel durum: ${DURUM[y.manuel_durum]}. Buradaki seçim, havaya göre hesaplanan durumu değiştirmez.`;

  // Form yalnızca elle verilen durumu değiştirir; saate göre hesaplanan durum veritabanına yazılmaz.
  function durumFormu(y) {
    const baskasiDegistirdi = el("p", { className: "uyari-kutusu", hidden: true });
    const hata = el("p", { className: "hata", hidden: true });
    hata.setAttribute("role", "alert");
    const dugme = el("button", { className: "birincil", textContent: "Durumu değiştir" });
    const form = el("form", {},
      baskasiDegistirdi,
      el("p", { className: "soluk", textContent: manuelDurumYazisi(y) }),
      el("label", {}, "Yeni manuel durum", el("select", { name: "yeni_durum", required: true }, ...durumSecenekleri(y.manuel_durum))),
      el("label", {}, "Değiştiren", el("input", { name: "degistiren", required: true, placeholder: "Ad soyad" })),
      el("label", {}, "Gerekçe", el("input", { name: "gerekce", required: true, placeholder: "Örn. tipi, görüş yok" })),
      hata, dugme);
    form.dataset.koru = "evet"; // arka plan yenilemesi yazılanlara dokunmasın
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
        duyur("Değişiklik kaydedildi.");
        ac("yol", y.id);
        document.dispatchEvent(new Event("yol-degisti")); // harita ve listeyi yeniler (uygulama.js)
      } catch (h) {
        hata.textContent = h.message;
        hata.hidden = false;
        dugme.disabled = false;
      }
    };
    return form;
  }

  // Yolun manuel durumunu bu arada başkası değiştirdi. Yazılanlar kalır, yalnızca seçenekler yenilenir.
  // Seçili durum artık yolun kendi durumuysa seçim boşaltılır; sessizce başka bir duruma kaysaydı
  // kullanıcı istemediği bir değişikliği gönderebilirdi.
  function formuGuncelle(yol) {
    const form = panel.querySelector("form");
    if (form.querySelector(".birincil").disabled) return; // gönderiliyor: değişiklik kullanıcının kendisinin
    const secim = form.yeni_durum;
    const secilen = secim.value === yol.manuel_durum ? "" : secim.value;
    secim.replaceChildren(
      ...(secilen ? [] : [el("option", { value: "", textContent: "Yeniden seçin" })]),
      ...durumSecenekleri(yol.manuel_durum));
    secim.value = secilen;
    form.querySelector(".soluk").textContent = manuelDurumYazisi(yol);
    const not = form.querySelector(".uyari-kutusu");
    not.textContent = `Bu yolun manuel durumu az önce ${DURUM[yol.manuel_durum]} olarak değiştirildi.`
      + (secilen ? "" : " Yeni durumu yeniden seçin.");
    not.hidden = false;
    if (!secilen) duyur("Formdaki durum seçimi boşaltıldı, yeniden seçin.");
  }

  return { yerlesim: (id) => ac("yerlesim", id), yol: (id) => ac("yol", id), yenile, kapat };
})();
