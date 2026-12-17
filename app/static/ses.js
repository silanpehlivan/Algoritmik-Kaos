// Türkçe sesli okuma: tarayıcının yerleşik speechSynthesis özelliği, harici servis yok.
//
// Metin cümle cümle okunur ve kaçıncı cümlede olduğumuz tutulur. "Duraklat" okumayı keser,
// "Devam et" yarım kalan cümlenin başından sürdürür. Tarayıcının kendi pause() özelliği
// Android'de güvenilir çalışmadığı için kullanılmadı.

const Ses = (() => {
  const motor = window.speechSynthesis;
  const destek = Boolean(motor && window.SpeechSynthesisUtterance);

  let cumleler = [];
  let sira = 0;
  let durum = "bos"; // bos | okuyor | durakladi
  let etkin = null; // okumayı başlatan denetimin ekranını güncelleyen fonksiyon
  let oturum = 0; // iptal edilen cümlenin geç gelen olayları yok sayılsın
  let sozce; // referans tutulmazsa bazı tarayıcılar okumayı yarıda kesebiliyor
  let bekci; // ses hiç başlamazsa kullanıcıya haber veren zamanlayıcı

  if (destek) motor.getVoices(); // ses listesi geç yüklenir, baştan istenir
  const turkceSes = () => motor.getVoices().find((s) => /^tr\b/i.test(s.lang.replace("_", "-")));

  function gecis(yeni, mesaj = "") {
    durum = yeni;
    etkin?.(mesaj);
  }

  function kes() {
    oturum++;
    clearTimeout(bekci);
    if (destek) motor.cancel();
  }

  function oku() {
    if (sira >= cumleler.length) return gecis("bos", "Okuma tamamlandı.");
    const buOturum = oturum;
    const gecerli = (islem) => (olay) => { if (buOturum === oturum) islem(olay); };
    sozce = new SpeechSynthesisUtterance(cumleler[sira]);
    sozce.lang = "tr-TR";
    const ses = turkceSes();
    if (ses) sozce.voice = ses;
    sozce.onstart = gecerli(() => clearTimeout(bekci));
    sozce.onend = gecerli(() => { sira++; oku(); });
    sozce.onerror = gecerli(() => basarisiz());
    clearTimeout(bekci);
    bekci = setTimeout(gecerli(basarisiz), 5000);
    motor.speak(sozce);
  }

  function basarisiz() {
    kes();
    gecis("bos", "Ses başlatılamadı. Bilgileri bu ekrandaki metinden okuyabilirsiniz.");
  }

  function durdur() {
    kes();
    if (durum !== "bos") gecis("bos", "Okuma durduruldu.");
  }

  function baslat(metin, ekran) {
    durdur();
    etkin = ekran;
    cumleler = metin;
    sira = 0;
    gecis("okuyor", turkceSes() ? "Okunuyor…" : "Okunuyor… Bu cihazda Türkçe ses görünmüyor, telaffuz farklı olabilir.");
    oku();
  }

  function duraklatDevam() {
    if (durum === "okuyor") {
      kes();
      gecis("durakladi", "Duraklatıldı.");
    } else if (durum === "durakladi") {
      gecis("okuyor", "Okunuyor…");
      oku();
    }
  }

  // Panellere eklenen düğme grubu. metinUret: okunacak cümleleri döndüren fonksiyon.
  function denetim(metinUret) {
    const kutu = el("div", { className: "ses-denetim" });
    kutu.setAttribute("role", "group");
    kutu.setAttribute("aria-label", "Sesli okuma");
    if (!destek) {
      kutu.append(el("p", { className: "soluk", textContent: "Tarayıcınız sesli okumayı desteklemiyor. Bilgilerin tamamı metin olarak burada." }));
      return kutu;
    }
    const bilgi = el("small");
    const basla = el("button", { type: "button", className: "ikincil", textContent: "Bilgileri Sesli Oku" });
    const ara = el("button", { type: "button", className: "ikincil", hidden: true, onclick: duraklatDevam });
    const dur = el("button", { type: "button", className: "ikincil", textContent: "Durdur", hidden: true, onclick: durdur });
    const ekran = (mesaj) => {
      const odakGizlenecek = durum === "bos" && [ara, dur].includes(document.activeElement);
      ara.textContent = durum === "durakladi" ? "Devam et" : "Duraklat";
      ara.hidden = dur.hidden = durum === "bos";
      bilgi.textContent = mesaj;
      if (odakGizlenecek) basla.focus();
    };
    basla.onclick = () => baslat(metinUret(), ekran);
    kutu.append(basla, ara, dur, bilgi);
    return kutu;
  }

  addEventListener("pagehide", kes);
  return { denetim, durdur };
})();
