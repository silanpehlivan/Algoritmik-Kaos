// Erişilebilir Harita: görsel haritadaki bilgilerin tamamı, metin ve düğme olarak.
// Görsel haritayla aynı verileri kullanır; yol durumu değişince ikisi birlikte yenilenir.

const MetinHarita = (() => {
  const form = $("#metin-filtre");
  const kutu = $("#metin-secilen");
  let secilenId = null; // listede işaretli yerleşim
  let secilen = null; // ekranda ayrıntısı duran yerleşimin verisi
  let sonIstek = 0; // geç gelen eski yanıt yenisinin üzerine yazmasın
  let sonYenileme = 0; // aynı koruma, arka plan yenilemesi için

  // "tasliyamac" yazınca da "Taşlıyamaç" bulunsun.
  const sade = (s) => s.toLocaleLowerCase("tr").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replaceAll("ı", "i");

  function ara() {
    const aranan = sade(form.ara.value.trim());
    const bulunan = [...yerlesimler.values()].filter((y) =>
      sade(y.ad).includes(aranan) && (!form.ilce.value || y.ilce === form.ilce.value) && (!form.hastane.checked || y.hastane));
    $("#metin-sonuclar").replaceChildren(...bulunan.map((y) => {
      const li = listeSatiri(y.ad, `${y.tur === "merkez" ? "İlçe merkezi" : "Köy"}, ${y.ilce}${y.hastane ? ", hastane var" : ""}`,
        () => sec(y.id), null, "metin:" + y.id);
      li.firstChild.setAttribute("aria-pressed", y.id === secilenId);
      return li;
    }));
    if (!bulunan.length) $("#metin-sonuclar").append(el("li", { className: "mesaj", textContent: "Bu aramaya uyan yerleşim yok." }));
    $("#metin-sonuc-baslik").textContent = `Yerleşimler (${bulunan.length})`;
    return bulunan.length;
  }

  let bekle;
  form.addEventListener("input", () => {
    const adet = ara();
    clearTimeout(bekle); // her harfte değil, yazma durunca bildir
    bekle = setTimeout(() => duyur(`${adet} yerleşim bulundu.`), 600);
  });
  form.addEventListener("submit", (olay) => olay.preventDefault());

  const icerik = (y) => [
    el("h3", { textContent: `Seçilen yerleşim: ${y.ad}`, tabIndex: -1 }),
    Ses.denetim(() => yerlesimMetni(secilen)),
    el("p", {}, ...[
      `Tür: ${y.tur === "merkez" ? "İlçe merkezi" : "Köy"}`, `İlçe: ${y.ilce}`, `Rakım: ${olcu(y.rakim_m)} metre`,
      ...(y.nufus == null ? [] : [`Nüfus: ${y.nufus}`]),
      `Konum: ${olcu(y.lat)} kuzey, ${olcu(y.lon)} doğu`, `Hastane: ${y.hastane ? "Var" : "Yok"}`,
    ].flatMap((satir) => [satir, el("br")])),
    el("p", { textContent: havaCumlesi(y.hava) }),
    el("h4", { textContent: `Bağlı yollar (${y.bagli_yollar.length}), saat ${Saat.gosterilen()}:00` }),
    el("ul", { className: "liste cerceve" }, ...y.bagli_yollar.map((r) =>
      listeSatiri(yolCumlesi(r, r.komsu_ad), "Yol detayını aç", () => Detay.yol(r.id), null, "metin-yol:" + r.id))),
    el("h4", { textContent: `Komşu yerleşimler (${y.komsular.length})` }),
    el("ul", { className: "liste cerceve" }, ...y.komsular.map((k) =>
      listeSatiri(k.ad, k.hastane ? "Hastane var. Bu yerleşimi seç" : "Bu yerleşimi seç", () => sec(k.id), null, "metin-komsu:" + k.id))),
  ];

  // Kullanıcı bir yerleşim seçti: ayrıntı baştan çizilir, odak başlığa gider.
  async function sec(id) {
    const istek = ++sonIstek;
    secilenId = id;
    for (const d of document.querySelectorAll("#metin-sonuclar button")) {
      d.setAttribute("aria-pressed", d.dataset.anahtar === "metin:" + id);
    }
    Ses.durdur();
    try {
      const y = await yerlesimGetir(id);
      if (istek !== sonIstek) return;
      secilen = y;
      kutu.replaceChildren(...icerik(y));
      kutu.querySelector("h3").focus();
    } catch (hata) {
      if (istek !== sonIstek) return;
      secilen = null;
      kutu.replaceChildren(hataKutusu(hata, () => sec(id)));
    }
  }

  // Arka plan yenilemesi (uygulama.js çağırır): odak yerinde kalır, süren okuma kesilmez.
  async function yenile() {
    const onceki = secilen;
    const istek = ++sonYenileme;
    if (!onceki) return;
    const y = await yerlesimGetir(onceki.id).catch(() => null);
    // Alınamadıysa eldeki bilgi kalır. Bu arada başka yerleşim seçildiyse yanıt artık eskidir.
    if (!y || onceki !== secilen || istek !== sonYenileme) return;
    secilen = y;
    yerindeYenile(kutu, icerik(y));
    Ses.bilgiYenilendi();
  }

  // Bütün yollar, duruma göre gruplanmış. Saat ya da yol durumları değişince uygulama.js çağırır.
  function yollariYaz(yollar) {
    $("#metin-yol-baslik").textContent = `Yolların durumu, saat ${Saat.gosterilen()}:00`;
    const gruplar = ["kapali", "riskli", "acik"].flatMap((d) => {
      const grup = yollar.filter((y) => y.durum === d);
      return [
        el("h4", { textContent: `${DURUM[d]} yollar (${grup.length})` }),
        grup.length
          ? el("ul", { className: "liste cerceve" }, ...grup.map((y) =>
            listeSatiri(yolCumlesi(y, yolAdi(y)), "Yol detayını aç", () => Detay.yol(y.id), null, "metin-durum:" + y.id)))
          : el("p", { className: "soluk", textContent: "Yok." }),
      ];
    });
    odagiKoru($("#metin-yollar"), () => $("#metin-yollar").replaceChildren(...gruplar));
  }

  return { ara, yenile, yollariYaz };
})();
