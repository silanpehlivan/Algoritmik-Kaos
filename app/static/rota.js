// En yakın hastaneye rota ekranı. Rotayı /api/rota hesaplar (app/rota.py); bu dosya formu, sonucu,
// haritadaki çizimi ve metin / ses anlatımını yönetir, kendisi yol aramaz.
//
// Seçili saat ya da bir yolun durumu değişince ekrandaki rota "güncel değil" diye işaretlenir ve
// kendiliğinden yeniden hesaplanır. Yeni yanıt gelmezse uyarı ekranda kalır.

const Rota = (() => {
  const ARAC = { standart: "Standart araç", "4x4": "4x4 / Ambulans" };
  const BULUNAMADI = "Seçilen saat ve araç tipi için ulaşılabilir hastane bulunamadı.";
  const UYARI = "Bu bir yarışma prototipidir; gerçek yolculukta yetkililerin duyurularını esas alın.";

  const form = $("#rota-form");
  const panel = $("#rota-sonuc"); // Hastane Rotası sekmesi
  const metinPanel = $("#rota-metin"); // Erişilebilir Harita'daki metin karşılığı
  let istek = null; // son istenen rota: { kaynak, arac }
  let sonuc = null; // ekrandaki rota: /api/rota yanıtı
  let bekliyor = false;
  let hata = null;
  let sonIstek = 0; // geç gelen eski yanıt yenisinin üzerine yazmasın
  let kalkis = null; // /api/kalkis-saati yanıtı: aynı başlangıç ve araçla gün boyu 24 saat

  const ulasildi = (r) => r.sonuc === "ULAŞILDI";
  const adimAdi = (a) => `${yerAdi(a.nereden)} – ${yerAdi(a.nereye)}`;
  // Gerçek yol uzunluğu. API'deki maliyet ayrı bir ölçüdür: riskli yolu 1,5 katı sayar, kilometre değildir.
  const mesafe = (r) => Math.round(r.adimlar.reduce((toplam, a) => toplam + a.uzunluk_km, 0) * 100) / 100;

  // ---------- hesaplatma ----------

  // yeniIstek verilmezse ekrandaki rota aynı başlangıç ve araçla güncellenir.
  async function hesapla(yeniIstek) {
    if (yeniIstek) {
      istek = yeniIstek;
      Ses.durdur(panel);
      Ses.durdur(metinPanel);
      kalkisGetir();
    }
    if (!istek) return;
    const no = ++sonIstek;
    bekliyor = true;
    hata = null;
    Harita.rotaSoluk(true);
    ciz();
    const yanit = await api("/rota?" + new URLSearchParams({ ...istek, saat: Saat.secili() })).catch((h) => h);
    if (no !== sonIstek) return;
    bekliyor = false;
    if (yanit instanceof Error) {
      hata = yanit;
      // Ekrandaki rota başka bir başlangıç ya da araç içinse artık anlamı yok.
      if (sonuc && (sonuc.kaynak !== istek.kaynak || sonuc.arac !== istek.arac)) temizleEkran();
      ciz();
      return;
    }
    const izi = (r) => r && JSON.stringify([r.sonuc, r.yollar, r.maliyet]);
    const degisti = izi(yanit) !== izi(sonuc);
    sonuc = yanit;
    Harita.rotaSoluk(false);
    Harita.rotaCiz(yanit, Boolean(yeniIstek));
    if (yeniIstek) { // yeni rota: sesli okuma düğmeleri de baştan kurulsun
      panel.replaceChildren();
      metinPanel.replaceChildren();
    }
    ciz();
    if (yeniIstek) panel.scrollIntoView({ block: "nearest" });
    Ses.bilgiYenilendi();
    if (yeniIstek || degisti) duyur(ulasildi(yanit)
      ? `Rota hazır: ${yerAdi(yanit.kaynak)} – ${yerAdi(yanit.hedef)}, ${olcu(mesafe(yanit))} kilometre.` : BULUNAMADI);
  }

  // Ek geliştirme: en güvenli kalkış saati. Saatten bağımsızdır (24 saatin hepsi), bu yüzden yalnızca
  // başlangıç, araç ya da bir yolun elle verilen durumu değişince yeniden alınır.
  async function kalkisGetir() {
    const bu = istek;
    kalkis = null;
    if (!bu) return;
    const yanit = await api("/kalkis-saati?" + new URLSearchParams(bu)).catch(() => null);
    if (bu !== istek) return; // bu arada başka bir rota istendi
    kalkis = yanit;
    ciz();
  }

  function kalkisKutusu() {
    if (!kalkis) return el("p", { className: "soluk", textContent: "Kalkış saati önerisi hesaplanıyor…" });
    const ozel = (x) => [x.saat === kalkis.en_erken?.saat && "en erken", x.saat === kalkis.en_ucuz?.saat && "en ucuz"]
      .filter(Boolean).join(", ");
    const serit = el("div", { className: "kalkis-saatleri" }, ...kalkis.saatler.map((x) => {
      const var_ = x.sonuc === "ULAŞILDI";
      const aciklama = `${x.saat}: ${var_ ? `${yerAdi(x.hedef)}, maliyet ${sayi(x.maliyet)}` : "ulaşılamaz"}`
        + (ozel(x) ? ` (${ozel(x)})` : "");
      const dugme = el("button", {
        type: "button",
        className: ["kalkis-saat", var_ ? "var" : "yok", ozel(x) && "onerilen", x.saat === sonuc?.saat && "secili"]
          .filter(Boolean).join(" "),
        textContent: x.saat.slice(0, 2) + (var_ ? "" : " ✕"),
        title: aciklama,
        onclick: () => Saat.sec(x.saat),
      });
      dugme.setAttribute("aria-label", aciklama);
      if (x.saat === sonuc?.saat) dugme.setAttribute("aria-current", "true");
      return dugme;
    }));
    const kutu = el("section", { className: "kalkis" },
      el("h3", { textContent: "En güvenli kalkış saati" }),
      el("p", { className: "kalkis-oneri", textContent: kalkis.oneri }),
      serit,
      el("p", { className: "soluk", textContent:
        `Gün içinde ${kalkis.ulasilabilir_saat} saatte ulaşım var. Bir saate tıklayınca harita ve rota o saate geçer.` }));
    kutu.setAttribute("aria-label", "En güvenli kalkış saati");
    return kutu;
  }

  function temizleEkran() {
    sonuc = null;
    Harita.rotaTemizle();
  }

  function temizle() {
    sonIstek++; // yoldaki yanıt temizlenen rotayı geri getirmesin
    istek = hata = kalkis = null;
    bekliyor = false;
    Ses.durdur(panel);
    Ses.durdur(metinPanel);
    temizleEkran();
    ciz();
    Harita.tumunuGoster();
    form.kaynak.focus();
  }

  // ---------- ekran ----------

  function durumSatiri() {
    if (hata) {
      const neden = hata.message.replace(/\.?$/, ".");
      return hataKutusu(new Error(sonuc
        ? `Rota yeniden hesaplanamadı. ${neden} Ekrandaki rota ${sonuc.saat} içindir, güncel olmayabilir.`
        : `Rota hesaplanamadı. ${neden}`), () => hesapla());
    }
    const metin = !bekliyor ? `${Saat.yazi(sonuc.saat)} için güncel.`
      : sonuc ? `Güncel değil (${sonuc.saat}), yeniden hesaplanıyor…` : "Rota hesaplanıyor…";
    return el("p", { className: "rota-durum" + (bekliyor ? " uyari-kutusu" : ""), textContent: metin });
  }

  function ayrinti(r) {
    const kutu = el("div", {});
    if (!ulasildi(r)) {
      kutu.append(
        el("p", { className: "rota-yok", textContent: BULUNAMADI }),
        bilgiler([["Başlangıç", yerAdi(r.kaynak)], ["Araç", ARAC[r.arac]], ["Tarih ve saat", Saat.yazi(r.saat)]]));
      if (r.arac === "standart") kutu.append(el("p", { className: "soluk", textContent:
        "Standart araç yalnızca açık yollardan geçer. 4x4 / Ambulans ile yeniden deneyebilirsiniz." }));
      return kutu;
    }
    kutu.append(
      bilgiler([
        ["Başlangıç", yerAdi(r.kaynak)],
        ["Hedef hastane", yerAdi(r.hedef)],
        ["Araç", ARAC[r.arac]],
        ["Tarih ve saat", Saat.yazi(r.saat)],
        ["Gerçek mesafe", sayi(mesafe(r)) + " km"],
        ["Ağırlıklı maliyet", sayi(r.maliyet)],
        ["Kullanılan yollar", r.yollar.join(", ") || "Yok"],
      ]));
    if (!r.adimlar.length) {
      kutu.append(el("p", { textContent: "Başlangıç yerleşiminde hastane var, yola çıkmaya gerek yok." }));
      return kutu;
    }
    kutu.append(
      el("p", { className: "soluk", textContent: "Ağırlıklı maliyet kilometre değildir: riskli yolun uzunluğu 1,5 ile çarpılır." }),
      el("h3", { textContent: "Rota adımları" }),
      el("ol", { className: "liste cerceve rota-adimlar" }, ...r.adimlar.map((a) => listeSatiri(
        `${yerAdi(a.nereden)} → ${yerAdi(a.nereye)}`, `${a.id}, ${sayi(a.uzunluk_km)} km, maliyet ${sayi(a.maliyet)}`,
        () => Detay.yol(a.id), rozet(a.durum), "rota-yol:" + a.id))));
    return kutu;
  }

  // Sesli okuma ve metinsel harita için aynı rotanın cümleleri.
  function metin(r) {
    const bas = `Başlangıç: ${yerAdi(r.kaynak)}. Araç: ${r.arac === "4x4" ? "4x4 ambulans" : "standart araç"}. Saat ${r.saat}.`;
    if (!ulasildi(r)) return [bas, BULUNAMADI, UYARI];
    if (!r.adimlar.length) return [bas, `Hedef hastane: ${yerAdi(r.hedef)}. Hastane başlangıç yerleşiminde, yola çıkmaya gerek yok.`, UYARI];
    const riskliler = r.adimlar.filter((a) => a.durum === "riskli");
    return [
      bas,
      `Hedef hastane: ${yerAdi(r.hedef)}.`,
      `Gerçek mesafe: ${olcu(mesafe(r))} kilometre. Ağırlıklı maliyet: ${olcu(r.maliyet)}.`,
      riskliler.length ? `Rotada ${riskliler.length} riskli yol var: ${riskliler.map(adimAdi).join(", ")}.` : "Rotada riskli yol yok.",
      ...r.adimlar.map((a, i) => `${i + 1}. adım, ${adimAdi(a)}: ${olcu(a.uzunluk_km)} kilometre, ${DURUM[a.durum].toLowerCase()}.`),
      UYARI,
    ];
  }

  const sesDenetimi = () => Ses.denetim(() => metin(sonuc));

  function ciz() {
    odagiKoru(panel, () => yerindeYenile(panel, !istek ? [] : !sonuc ? [durumSatiri()] : [
      durumSatiri(), ayrinti(sonuc), kalkisKutusu(), sesDenetimi(),
      el("div", { className: "rota-islem" },
        el("button", { type: "button", className: "ikincil", textContent: "Haritada göster", onclick: Harita.rotayaGit }),
        el("button", { type: "button", className: "ikincil", textContent: "Rotayı temizle", onclick: temizle })),
    ]));
    yerindeYenile(metinPanel, sonuc
      ? [durumSatiri(), sesDenetimi(), el("div", {}, ...metin(sonuc).map((cumle) => el("p", { textContent: cumle })))]
      : [
        el("p", { className: "soluk", textContent: "Henüz hesaplanmış rota yok." }),
        el("button", { type: "button", className: "ikincil", textContent: "Hastane rotası hesapla", onclick: ac }),
      ]);
  }

  // ---------- form ----------

  function ac() {
    $("[data-sekme=rota]").click();
    $("#listeler").scrollIntoView({ block: "nearest" });
    form.kaynak.focus();
  }

  // Yerleşim detayındaki düğme: başlangıcı doldurur ve hesaplar.
  function buradan(id) {
    if (Erisim.dar()) Detay.kapat(); // telefonda panel sonucun üstünü örterdi
    ac();
    form.kaynak.value = id;
    form.requestSubmit();
  }

  function yerlesimleriYaz() {
    const ilceler = [...new Set([...yerlesimler.values()].map((y) => y.ilce))].sort((a, b) => a.localeCompare(b, "tr"));
    form.kaynak.replaceChildren(form.kaynak.options[0], ...ilceler.map((ilce) => {
      const grup = el("optgroup", { label: ilce });
      grup.append(...[...yerlesimler.values()].filter((y) => y.ilce === ilce)
        .sort((a, b) => a.ad.localeCompare(b.ad, "tr")).map((y) => el("option", { value: y.id, textContent: y.ad })));
      return grup;
    }));
  }

  const saatiYaz = () => { $("#rota-saat").textContent = Saat.yazi(Saat.secili() + ":00"); };

  form.addEventListener("submit", (olay) => {
    olay.preventDefault();
    hesapla({ kaynak: form.kaynak.value, arac: form.arac.value });
  });
  document.addEventListener("saat-degisti", () => {
    saatiYaz();
    hesapla();
  });
  document.addEventListener("yol-degisti", () => {
    kalkisGetir();
    hesapla();
  });

  // uygulama.js her yenilemede çağırır. degisti: başka bir yetkili bir yolun durumunu değiştirdi.
  // Değişiklik yoksa yalnızca hata vermiş hesap yeniden denenir.
  function yenile(degisti) {
    if (degisti || hata) hesapla();
  }

  saatiYaz();
  ciz();
  return { yerlesimleriYaz, yenile, buradan };
})();
