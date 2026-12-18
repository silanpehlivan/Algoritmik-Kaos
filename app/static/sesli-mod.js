// Sesli mod: görme engelli kullanıcı için ekrana bakmadan kullanım.
//
// - Üst çubuktaki "Sesli mod" düğmesi (kısayol Alt+Shift+S) açar ve kapatır; tercih bu tarayıcıda saklanır.
// - Açıkken yeni gelen içerik (rota sonucu, yerleşim ya da yol ayrıntısı) düğmeye basılmadan okunur.
// - Tarayıcı destekliyorsa sesli komut dinlenir ("yardım" deyince komutlar okunur).
// Ücretli ya da anahtar isteyen bir servis yoktur: okuma tarayıcının speechSynthesis'i, dinleme
// tarayıcının SpeechRecognition özelliğidir. (Chrome ve Edge bu dinlemeyi kendi sunucularında yapar.)

const SesliMod = (() => {
  const ANAHTAR = "kis-kalkani-sesli-mod";
  const dugme = $("#sesli-mod");
  const durumYazi = $("#sesli-mod-durum");
  const Tanima = window.SpeechRecognition || window.webkitSpeechRecognition;
  let acik = false;
  let dinleyici = null;
  let dinlemeIzni = true; // mikrofon reddedilirse yeniden sorulmaz

  const YARDIM = [
    "Sesli komutlar:",
    "Oku: ekrandaki bilgiyi baştan okur.",
    "Dur: okumayı durdurur. Duraklat ve devam et de kullanılabilir.",
    "Rota, ardından yerleşim adı: örneğin rota Tatvan. O yerleşimden en yakın hastaneye rotayı bulur.",
    "Yerleşim adı tek başına: o yerleşimin ayrıntısını açar ve okur.",
    "Özet: yolların genel durumunu okur.",
    "Yardım: bu listeyi okur. Sesli modu kapat: sesli modu kapatır.",
  ];

  // "Tatvan'dan", "tatvan için" gibi ekleri tolere etmek için ad başta aranır.
  const kucuk = (metin) => metin.toLocaleLowerCase("tr").replace(/[.,!?'’]/g, " ").replace(/\s+/g, " ").trim();
  function yerlesimBul(metin) {
    const aranan = kucuk(metin);
    const adaylar = [...yerlesimler.values()].sort((a, b) => b.ad.length - a.ad.length); // uzun ad önce
    return adaylar.find((y) => aranan.includes(kucuk(y.ad)));
  }

  function bildir(...metinler) {
    duyur(metinler.join(" "));
    Ses.soyle(...metinler);
  }

  function ekran() {
    dugme.setAttribute("aria-pressed", acik);
    // Ad sabit kalır (ekran okuyucu "basılı / basılı değil" der); gözle görene yazı da durumu söyler.
    dugme.querySelector("span").textContent = acik ? " (açık)" : "";
    document.documentElement.classList.toggle("sesli-mod", acik);
    durumYazi.hidden = !acik;
  }

  // ---------- komutlar ----------

  function komut(soz) {
    const s = kucuk(soz);
    const var_ = (...kelimeler) => kelimeler.some((k) => new RegExp(`(^| )${k}( |$)`).test(s));
    durumYazi.textContent = `Duyulan: “${soz.trim()}”`;

    // Okuma sürerken mikrofon kendi sesimizi de duyar: yalnızca susturan komutlar geçerlidir.
    if (Ses.durum() === "okuyor") {
      if (var_("dur", "durdur", "sus", "yeter", "kes")) Ses.durdur();
      else if (var_("duraklat", "bekle")) Ses.duraklatDevam();
      return;
    }
    if (var_("kapat") && var_("sesli", "mod", "modu")) return degistir(false);
    if (var_("yardım", "komutlar", "komut")) return bildir(...YARDIM);
    if (var_("devam")) return Ses.duraklatDevam();
    if (var_("dur", "durdur", "sus")) return Ses.durdur();
    if (var_("özet", "durum")) return bildir($("#ozet").textContent);
    if (var_("oku", "tekrar", "tekrarla")) {
      if (!Ses.gorunenOku()) bildir("Okunacak bir bilgi açık değil. Bir yerleşim adı ya da rota diyebilirsiniz.");
      return;
    }
    const yer = yerlesimBul(s);
    if (var_("rota", "hastane", "hastaneye", "ambulans")) {
      if (!yer) return bildir("Hangi yerleşimden? Örneğin: rota Tatvan.");
      if (var_("ambulans", "4x4", "dörtlü", "arazi")) $("#rota-form [name=arac][value='4x4']").checked = true;
      bildir(`${yer.ad} için en yakın hastane aranıyor.`);
      return Rota.buradan(yer.id);
    }
    if (yer) {
      bildir(`${yer.ad} açılıyor.`);
      return Detay.yerlesim(yer.id);
    }
    bildir("Komut anlaşılamadı. Komutları duymak için yardım deyin.");
  }

  // ---------- dinleme ----------

  function dinle() {
    if (!Tanima || !dinlemeIzni || dinleyici) return;
    dinleyici = new Tanima();
    dinleyici.lang = "tr-TR";
    dinleyici.continuous = true;
    dinleyici.interimResults = false;
    dinleyici.onresult = (olay) => {
      const sonuc = olay.results[olay.results.length - 1];
      if (sonuc.isFinal) komut(sonuc[0].transcript);
    };
    dinleyici.onerror = (olay) => {
      if (olay.error === "not-allowed" || olay.error === "service-not-allowed") {
        dinlemeIzni = false;
        bildir("Mikrofon izni verilmedi. Sesli komut kapalı; okuma ve klavye ile kullanım sürer.");
      }
    };
    // Tarayıcı bir süre sessizlikten sonra dinlemeyi bitirir; mod açıksa yeniden başlatılır.
    dinleyici.onend = () => {
      dinleyici = null;
      if (acik && dinlemeIzni && !document.hidden) setTimeout(dinle, 300);
    };
    try { dinleyici.start(); } catch { dinleyici = null; }
  }

  function dinlemeyiBirak() {
    const d = dinleyici;
    dinleyici = null;
    if (d) { d.onend = null; d.abort(); }
  }

  // ---------- aç / kapat ----------

  function degistir(yeni, sessiz = false) {
    acik = yeni;
    Ses.sesliModAyarla(acik);
    try { localStorage.setItem(ANAHTAR, acik ? "1" : "0"); } catch { /* bu oturumda geçerli */ }
    if (acik) {
      if ($("#tercih-ses").checked === false) $("#tercih-ses").click(); // okuma düğmeleri görünsün
      dinle();
      if (!sessiz) {
        bildir("Sesli mod açık. Yeni bilgiler kendiliğinden okunur.",
          Tanima ? "Sesli komut verebilirsiniz; komutlar için yardım deyin." : "Bu tarayıcı sesli komutu desteklemiyor; klavye ile devam edebilirsiniz.",
          "Kapatmak için Alt, Shift ve S tuşlarına basın.");
      }
    } else {
      dinlemeyiBirak();
      Ses.durdur();
      if (!sessiz) { duyur("Sesli mod kapalı."); Ses.soyle("Sesli mod kapalı."); }
    }
    ekran();
  }

  dugme.addEventListener("click", () => degistir(!acik));
  document.addEventListener("keydown", (olay) => {
    if (olay.altKey && olay.shiftKey && !olay.ctrlKey && !olay.metaKey && olay.code === "KeyS") {
      olay.preventDefault();
      degistir(!acik);
      dugme.focus();
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (!acik) return;
    if (document.hidden) dinlemeyiBirak();
    else dinle();
  });

  let kayitli = false;
  try { kayitli = localStorage.getItem(ANAHTAR) === "1"; } catch { /* depolama kapalı */ }
  if (kayitli) degistir(true, true);
  else ekran();

  return { degistir, komut, acik: () => acik };
})();
