// Erişilebilirlik menüsü ve görünüm tercihleri.
// Yalnızca ekran tercihleri bu tarayıcıda saklanır; kullanıcı hakkında bilgi tutulmaz.

const Erisim = (() => {
  const ANAHTAR = "kis-kalkani-gorunum";
  const BOYUTLAR = [100, 125, 150, 175, 200];
  const kok = document.documentElement;
  const ucCerceve = $("#uc-cerceve");

  // uc: harita panelinde 3D arazi görünümü; internet istediği için varsayılan değildir. metin seçiliyse o önce gelir.
  const tercih = { ses: true, kontrast: matchMedia("(prefers-contrast: more)").matches, metin: false, uc: false, yazi: 100 };
  try {
    const kayitli = JSON.parse(localStorage.getItem(ANAHTAR)) ?? {};
    for (const ad of ["ses", "kontrast", "metin", "uc"]) if (typeof kayitli[ad] === "boolean") tercih[ad] = kayitli[ad];
    if (BOYUTLAR.includes(kayitli.yazi)) tercih.yazi = kayitli.yazi;
  } catch { /* depolama kapalı ya da bozuk: varsayılanlarla devam */ }

  // Dar yerleşim (mobil düzen): liste ile detay yan yana 720 piksel tutar, haritaya yer kalmayan
  // genişliklerde ve yan tutulan telefonda kullanılır. Yazı boyutu da hesaba katılır: yazı %200 iken
  // geniş ekran da "dar" sayılır.
  const dar = () => {
    const olcek = tercih.yazi / 100;
    return innerWidth / olcek <= 1000 || innerHeight / olcek <= 480;
  };
  function duzen() {
    if (kok.classList.contains("dar") === dar()) return;
    kok.classList.toggle("dar", dar());
    document.dispatchEvent(new Event("duzen-degisti")); // haritadaki işaretler yeni düzene göre çizilir
  }

  function uygula() {
    kok.classList.toggle("kontrast", tercih.kontrast);
    kok.classList.toggle("ses-kapali", !tercih.ses);
    kok.style.fontSize = tercih.yazi + "%";
    duzen();
    $("#tercih-ses").checked = tercih.ses;
    $("#tercih-kontrast").checked = tercih.kontrast;
    $("#tercih-metin").checked = tercih.metin;
    $("#yazi-deger").textContent = "%" + tercih.yazi;
    const gorunum = tercih.metin ? "metin" : tercih.uc ? "uc" : "gorsel";
    $("#uc-harita").hidden = gorunum !== "uc";
    if (gorunum === "uc" && !ucCerceve.src) ucCerceve.src = ucCerceve.dataset.src; // ilk açılışta yüklenir
    $("#gorsel-harita").hidden = gorunum !== "gorsel";
    $("#metin-harita").hidden = gorunum !== "metin";
    for (const d of document.querySelectorAll("[data-gorunum]")) {
      d.setAttribute("aria-pressed", d.dataset.gorunum === gorunum);
    }
  }

  function degistir(ad, deger, ek = {}) {
    tercih[ad] = deger;
    Object.assign(tercih, ek);
    uygula();
    try { localStorage.setItem(ANAHTAR, JSON.stringify(tercih)); } catch { /* kaydedilemezse bu oturumda geçerli */ }
  }

  // ---------- menü ----------

  const menu = $("#erisim-menu");
  const dugme = $("#erisim-dugme");

  function menuAcKapat(acik) {
    menu.hidden = !acik;
    dugme.setAttribute("aria-expanded", acik);
  }

  // Menü açıktıysa kapatır ve true döner; odak menüdeyse düğmeye geri verilir.
  function menuKapat() {
    if (menu.hidden) return false;
    const odakMenude = menu.contains(document.activeElement);
    menuAcKapat(false);
    if (odakMenude) dugme.focus();
    return true;
  }

  dugme.onclick = () => menuAcKapat(menu.hidden);
  document.addEventListener("pointerdown", (olay) => {
    if (!menu.contains(olay.target) && !dugme.contains(olay.target)) menuAcKapat(false);
  });

  // Tab ile menüden çıkılınca menü kapanır; odaktaki öğe menünün altında kalmaz.
  menu.addEventListener("focusout", (olay) => {
    if (olay.relatedTarget && !menu.contains(olay.relatedTarget) && olay.relatedTarget !== dugme) menuAcKapat(false);
  });

  $("#tercih-ses").onchange = (o) => { degistir("ses", o.target.checked); if (!o.target.checked) Ses.durdur(); };
  $("#tercih-kontrast").onchange = (o) => degistir("kontrast", o.target.checked);
  $("#tercih-metin").onchange = (o) => degistir("metin", o.target.checked);
  $("#ses-durdur").onclick = () => { Ses.durdur(); duyur("Sesli okuma durduruldu."); };

  function yaziDegistir(adim) {
    const sira = Math.min(BOYUTLAR.length - 1, Math.max(0, BOYUTLAR.indexOf(tercih.yazi) + adim));
    degistir("yazi", BOYUTLAR[sira]);
    duyur(`Yazı boyutu yüzde ${BOYUTLAR[sira]}.`);
  }
  $("#yazi-kucult").onclick = () => yaziDegistir(-1);
  $("#yazi-buyut").onclick = () => yaziDegistir(1);

  for (const d of document.querySelectorAll("[data-gorunum]")) {
    d.onclick = () => degistir("metin", d.dataset.gorunum === "metin",
      d.dataset.gorunum === "metin" ? {} : { uc: d.dataset.gorunum === "uc" });
  }

  // 3D çerçeve aynı saati gösterir: saat ya da bir yolun durumu değişince ona haber verilir.
  const ucGuncelle = () => { if (ucCerceve.src) ucCerceve.contentWindow.postMessage({ saat: Saat.secili() }, location.origin); };
  ucCerceve.addEventListener("load", ucGuncelle);
  document.addEventListener("saat-degisti", ucGuncelle);
  document.addEventListener("yol-degisti", ucGuncelle);

  addEventListener("resize", duzen);
  uygula();
  return { dar, menuKapat };
})();
