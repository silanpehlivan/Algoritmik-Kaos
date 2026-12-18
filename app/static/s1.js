// S1: elle kapatılan yollar yüzünden hastaneye ulaşımı kalmayan köyler (app/erisim.py).
// Görevin kuralı gereği hava ve saat hesaba katılmaz; seçilen saatteki rota sonucu bu yüzden farklı olabilir.

const S1 = (() => {
  const kutu = $("#s1");
  let sonIstek = 0;
  let hatali = false;

  const icerik = (r) => r.koy_sayisi
    ? [
      el("p", {}, el("strong", { textContent: `${r.koy_sayisi} köy, toplam ${sayi(r.toplam_nufus)} kişi` })),
      el("ul", { className: "liste cerceve" }, ...r.koyler.map((k) =>
        listeSatiri(k.ad, `${k.ilce}, nüfus ${sayi(k.nufus)}`, () => Detay.yerlesim(k.id), null, "s1:" + k.id))),
    ]
    : [el("p", { textContent: "Elle kapatılan yollar hiçbir köyün hastane yolunu kesmiyor." })];

  // degisti: elle verilen bir yol durumu değişti. Değişmediyse yalnızca önceki hata yeniden denenir.
  async function yenile(degisti = true) {
    if (!degisti && !hatali) return;
    const istek = ++sonIstek;
    const rapor = await api("/analiz/hastaneye-ulasamayan-koyler").catch((hata) => hata);
    if (istek !== sonIstek) return;
    hatali = rapor instanceof Error;
    odagiKoru(kutu, () => kutu.replaceChildren(...(hatali ? [hataKutusu(rapor, () => yenile())] : icerik(rapor))));
    s1Ozeti = hatali ? null : rapor; // üst paneldeki S1 kartı (uygulama.js)
    $("#ozet-s1")?.replaceWith(s1Karti());
  }

  return { yenile };
})();
