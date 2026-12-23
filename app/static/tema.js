// Tema: açık, koyu ya da sistem (işletim sisteminin tercihi). Seçim localStorage'da kalır.
// Yalnızca <html>'e data-tema yazılır: harita, saat ve rota yeniden çizilmez, hiçbiri sıfırlanmaz.
// Yüksek kontrast modu (erisim.js, .kontrast) açıkken onun renkleri geçerlidir (stil.css).
// <head>'de yüklenir; sayfa ilk boyandığında tema doğru olur.

const Tema = (() => {
  const ANAHTAR = "kis-kalkani-tema";
  const SECENEKLER = ["acik", "koyu", "sistem"];
  const sistemKoyu = matchMedia("(prefers-color-scheme: dark)");
  let secim = "sistem";
  try {
    const kayitli = localStorage.getItem(ANAHTAR);
    if (SECENEKLER.includes(kayitli)) secim = kayitli;
  } catch { /* depolama kapalıysa sistem teması */ }

  const uygulanan = () => (secim === "sistem" ? (sistemKoyu.matches ? "koyu" : "acik") : secim);

  function uygula() {
    document.documentElement.dataset.tema = uygulanan();
    for (const dugme of document.querySelectorAll("[data-tema-secim]")) {
      dugme.setAttribute("aria-pressed", dugme.dataset.temaSecim === secim);
    }
  }

  function sec(yeni) {
    if (!SECENEKLER.includes(yeni)) return;
    secim = yeni;
    try { localStorage.setItem(ANAHTAR, yeni); } catch { /* kaydedilemezse bu oturumda geçerli */ }
    uygula();
  }

  sistemKoyu.addEventListener("change", () => { if (secim === "sistem") uygula(); });
  uygula();
  document.addEventListener("DOMContentLoaded", () => {
    for (const dugme of document.querySelectorAll("[data-tema-secim]")) dugme.onclick = () => sec(dugme.dataset.temaSecim);
    uygula();
  });

  return { sec, secim: () => secim, uygulanan };
})();
