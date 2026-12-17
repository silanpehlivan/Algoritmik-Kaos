// Erişilebilir Harita: görsel haritadaki bilgilerin tamamı, metin ve düğme olarak.
// Görsel haritayla aynı verileri kullanır; yol durumu değişince ikisi birlikte yenilenir.

const MetinHarita = (() => {
  const form = $("#metin-filtre");
  let secili = null; // seçili yerleşimin id'si
  let sonIstek = 0;

  // "tasliyamac" yazınca da "Taşlıyamaç" bulunsun.
  const sade = (s) => s.toLocaleLowerCase("tr").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replaceAll("ı", "i");

  function ara() {
    const aranan = sade(form.ara.value.trim());
    const bulunan = [...yerlesimler.values()].filter((y) =>
      sade(y.ad).includes(aranan) && (!form.ilce.value || y.ilce === form.ilce.value) && (!form.hastane.checked || y.hastane));
    $("#metin-sonuclar").replaceChildren(...bulunan.map((y) => {
      const li = listeSatiri(y.ad, `${y.tur === "merkez" ? "İlçe merkezi" : "Köy"}, ${y.ilce}${y.hastane ? ", hastane var" : ""}`,
        () => sec(y.id), null, "metin:" + y.id);
      li.firstChild.setAttribute("aria-pressed", y.id === secili);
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

  function sec(id) {
    secili = id;
    for (const d of document.querySelectorAll("#metin-sonuclar button")) {
      d.setAttribute("aria-pressed", d.dataset.anahtar === "metin:" + id);
    }
    return yukle(true);
  }

  // odakla: kullanıcı seçtiyse odak başlığa gider; arka plandaki yenilemede odak yerinde kalır.
  async function yukle(odakla) {
    const istek = ++sonIstek;
    const kutu = $("#metin-secilen");
    Ses.durdur();
    try {
      const y = await api("/yerlesimler/" + encodeURIComponent(secili));
      if (istek !== sonIstek) return;
      const odak = kutu.contains(document.activeElement) ? document.activeElement.dataset.anahtar : null;
      const baslik = el("h3", { textContent: `Seçilen yerleşim: ${y.ad}`, tabIndex: -1 });
      kutu.replaceChildren(
        baslik,
        Ses.denetim(() => yerlesimMetni(y)),
        el("p", {}, ...[
          `Tür: ${y.tur === "merkez" ? "İlçe merkezi" : "Köy"}`, `İlçe: ${y.ilce}`, `Rakım: ${olcu(y.rakim_m)} metre`,
          ...(y.nufus == null ? [] : [`Nüfus: ${y.nufus}`]),
          `Konum: ${olcu(y.lat)} kuzey, ${olcu(y.lon)} doğu`, `Hastane: ${y.hastane ? "Var" : "Yok"}`,
        ].flatMap((satir) => [satir, el("br")])),
        el("h4", { textContent: `Bağlı yollar (${y.bagli_yollar.length})` }),
        el("ul", { className: "liste cerceve" }, ...y.bagli_yollar.map((r) =>
          listeSatiri(yolCumlesi(r, r.komsu_ad), "Yol detayını aç", () => Detay.yol(r.id), null, "metin-yol:" + r.id))),
        el("h4", { textContent: `Komşu yerleşimler (${y.komsular.length})` }),
        el("ul", { className: "liste cerceve" }, ...y.komsular.map((k) =>
          listeSatiri(k.ad, k.hastane ? "Hastane var. Bu yerleşimi seç" : "Bu yerleşimi seç", () => sec(k.id), null, "metin-komsu:" + k.id))));
      if (odakla) baslik.focus();
      else if (odak) [...kutu.querySelectorAll("button")].find((d) => d.dataset.anahtar === odak)?.focus();
    } catch (hata) {
      if (istek === sonIstek) kutu.replaceChildren(hataKutusu(hata, () => yukle(odakla)));
    }
  }

  // Yol durumları değişince uygulama.js çağırır.
  function yenile(yollar) {
    const kutu = $("#metin-yollar");
    const odak = kutu.contains(document.activeElement) ? document.activeElement.dataset.anahtar : null;
    kutu.replaceChildren(...["kapali", "riskli", "acik"].flatMap((d) => {
      const grup = yollar.filter((y) => y.durum === d);
      return [
        el("h4", { textContent: `${DURUM[d]} yollar (${grup.length})` }),
        grup.length
          ? el("ul", { className: "liste cerceve" }, ...grup.map((y) =>
            listeSatiri(yolCumlesi(y, yolAdi(y)), "Yol detayını aç", () => Detay.yol(y.id), null, "metin-durum:" + y.id)))
          : el("p", { className: "soluk", textContent: "Yok." }),
      ];
    }));
    if (odak) [...kutu.querySelectorAll("button")].find((b) => b.dataset.anahtar === odak)?.focus();
    if (secili) yukle(false);
  }

  return { ara, yenile };
})();
