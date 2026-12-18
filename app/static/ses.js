// Türkçe sesli okuma: tarayıcının yerleşik speechSynthesis özelliği, harici servis yok.
//
// Metin cümle cümle okunur ve kaçıncı cümlede olduğumuz tutulur. "Duraklat" okumayı keser,
// "Devam et" yarım kalan cümlenin başından sürdürür. Tarayıcının kendi pause() özelliği
// Android'de güvenilir çalışmadığı için kullanılmadı.

const Ses = (() => {
  const motor = window.speechSynthesis;
  const destek = Boolean(motor && window.SpeechSynthesisUtterance);

  let etkin = null; // okumayı başlatan denetim: { kutu, metinUret, ekran }
  let durum = "bos"; // bos | okuyor | durakladi
  let mesaj = ""; // düğmelerin altındaki yazı
  let basarisizMi = false; // mesaj bir uyarıysa göze çarpacak biçimde gösterilir
  let ilkMetin = []; // okuma başladığındaki metin: "Bilgi değişti" notu buna göre çıkar
  let cumleler = []; // metnin güncel hâli
  let sira = 0; // cumleler içinde kaçıncıdayız
  let uyarilar = []; // bilgi değişince sıradaki cümleden önce okunacak cümleler
  let oturum = 0; // iptal edilen cümlenin geç gelen olayları yok sayılsın
  let sozce; // referans tutulmazsa bazı tarayıcılar okumayı yarıda kesebiliyor
  let bekci; // ses hiç başlamazsa kullanıcıya haber veren zamanlayıcı

  const turkceSes = () => motor.getVoices().find((s) => /^tr\b/i.test(s.lang.replace("_", "-")));
  const fark = (yeni, eski) => yeni.filter((cumle, i) => cumle !== eski[i]);

  // "Türkçe ses yok" uyarısı her denetimde hazır durur; <html>'deki bu sınıf onu görünür yapar.
  // Ses listesi sonradan yüklenebildiği için her değişiklikte yeniden bakılır.
  function sesleriDenetle() {
    document.documentElement.classList.toggle("turkce-ses-yok", motor.getVoices().length > 0 && !turkceSes());
  }
  if (destek) {
    sesleriDenetle();
    motor.addEventListener?.("voiceschanged", sesleriDenetle);
  }

  function gecis(yeniDurum, yeniMesaj, basarisiz = false) {
    durum = yeniDurum;
    mesaj = yeniMesaj;
    basarisizMi = basarisiz;
    etkin?.ekran();
  }

  function kes() {
    oturum++;
    clearTimeout(bekci);
    if (destek) motor.cancel();
  }

  function oku() {
    const uyariMi = uyarilar.length > 0;
    const cumle = uyariMi ? uyarilar[0] : cumleler[sira];
    if (!cumle) {
      gecis("bos", "Okuma tamamlandı.");
      return;
    }
    const buOturum = oturum;
    const gecerli = (islem) => () => { if (buOturum === oturum) islem(); };
    let basladi = false;
    sozce = new SpeechSynthesisUtterance(cumle);
    sozce.lang = "tr-TR";
    sozce.voice = turkceSes() ?? null;
    sozce.onstart = gecerli(() => {
      basladi = true;
      clearTimeout(bekci);
      gecis("okuyor", "Okunuyor…");
    });
    sozce.onend = gecerli(() => {
      // Ses çalamayan tarayıcı cümleyi hiç başlatmadan "bitti" diyebiliyor. Bunu okunmuş saymak,
      // tek kelime duyulmadan "Okuma tamamlandı" yazmak olurdu.
      if (!basladi) {
        sesCikmadi();
        return;
      }
      if (uyariMi) uyarilar.shift();
      else sira++;
      oku();
    });
    sozce.onerror = gecerli(sesCikmadi);
    clearTimeout(bekci);
    bekci = setTimeout(gecerli(sesCikmadi), 8000);
    motor.speak(sozce);
  }

  // Sayfa arka plandaysa (ör. telefonda ekran kapandıysa) tarayıcı sesi kısmıştır: kalınan yer
  // korunur, kullanıcı dönünce "Devam et" der. Değilse bu cihaz ya da tarayıcı ses veremiyordur.
  function sesCikmadi() {
    kes();
    if (document.hidden) {
      gecis("durakladi", "Sayfa arka plandayken okuma duraklatıldı.");
    } else {
      gecis("bos", "Ses çalınamadı. Bilgilerin tamamı bu ekranda yazılı.", true);
      duyur(mesaj);
    }
  }

  function baslat(denetim) {
    durdur();
    etkin = denetim;
    ilkMetin = cumleler = denetim.metinUret();
    sira = 0;
    uyarilar = [];
    gecis("okuyor", "Ses hazırlanıyor…");
    oku();
  }

  // kapsam verilirse yalnızca o bölümden başlatılmış okuma durur (ör. kapanan detay paneli).
  function durdur(kapsam) {
    if (kapsam && !kapsam.contains(etkin?.kutu ?? null)) return;
    kes();
    if (durum !== "bos") gecis("bos", "Okuma durduruldu.");
  }

  function duraklatDevam() {
    if (durum === "okuyor") {
      kes();
      gecis("durakladi", "Duraklatıldı.");
    } else if (durum === "durakladi") {
      gecis("okuyor", "Ses hazırlanıyor…");
      oku();
    }
  }

  // Ekrandaki veri arka planda yenilendi. Okunan bilgi aynıysa hiçbir şey olmaz, okuma sürer.
  // Değiştiyse cümle yine yarıda kesilmez: hemen ardından neyin değiştiği söylenir, kalan cümleler
  // güncel hâliyle okunur ve ekranda "Güncel Bilgileri Dinle" düğmesi çıkar.
  // Okuma bitmişse yalnızca ekran güncellenir; ses kendiliğinden başlamaz.
  function bilgiYenilendi() {
    if (!etkin?.kutu.isConnected) return;
    const yeni = etkin.metinUret();
    const degisen = fark(yeni, cumleler);
    cumleler = yeni;
    if (!degisen.length) return;
    if (durum !== "bos") uyarilar.push("Dikkat, bilgi değişti.", ...degisen);
    etkin.ekran();
  }

  // Panellere eklenen düğme grubu. metinUret: okunacak güncel cümleleri döndüren fonksiyon.
  function denetim(metinUret) {
    const kutu = el("div", { className: "ses-denetim" });
    kutu.setAttribute("role", "group");
    kutu.setAttribute("aria-label", "Sesli okuma");
    kutu.dataset.koru = "evet"; // arka plan yenilemesi düğmelere ve süren okumaya dokunmasın
    if (!destek) {
      kutu.append(el("p", { className: "uyari-kutusu", textContent: "Tarayıcınız sesli okumayı desteklemiyor. Bilgilerin tamamı bu ekranda yazılı." }));
      return kutu;
    }
    sesleriDenetle();
    const turkceYok = el("p", { className: "uyari-kutusu turkce-ses-uyarisi", textContent:
      "Bu cihazda Türkçe ses yüklü değil. Okuma başka bir dilin sesiyle yapılır ve zor anlaşılabilir. "
      + "Bilgilerin tamamı bu ekranda yazılı. Türkçe sesi cihazınızın konuşma ayarlarından ekleyebilirsiniz." });
    const degisim = el("p", { className: "uyari-kutusu", hidden: true });
    const basla = el("button", { type: "button", className: "ikincil", textContent: "Bilgileri Sesli Oku" });
    const ara = el("button", { type: "button", className: "ikincil", hidden: true, onclick: duraklatDevam });
    const dur = el("button", { type: "button", className: "ikincil", textContent: "Durdur", hidden: true, onclick: () => durdur() });
    const bilgi = el("p");
    const ekran = () => {
      const odakGizlenecek = durum === "bos" && [ara, dur].includes(document.activeElement);
      const degisen = fark(cumleler, ilkMetin);
      basla.textContent = degisen.length ? "Güncel Bilgileri Dinle" : "Bilgileri Sesli Oku";
      ara.textContent = durum === "durakladi" ? "Devam et" : "Duraklat";
      ara.hidden = dur.hidden = durum === "bos";
      degisim.hidden = !degisen.length;
      degisim.textContent = "Bilgi değişti: " + degisen.join(" ");
      bilgi.className = basarisizMi ? "uyari-kutusu" : "";
      bilgi.textContent = mesaj;
      if (odakGizlenecek) basla.focus();
    };
    basla.onclick = () => baslat({ kutu, metinUret, ekran });
    kutu.append(turkceYok, degisim, basla, ara, dur, bilgi);
    otomatikPlanla();
    return kutu;
  }

  // ---------- Sesli mod (sesli-mod.js açar) ----------
  // Açıkken yeni gösterilen içerik (detay paneli, rota sonucu, seçilen yerleşim) düğmeye basılmadan
  // okunur. Yalnızca ekranda görünen ve sayfaya yeni eklenen denetim okunur: arka plan yenilemesinin
  // ürettiği ama sayfaya konmayan kopyalar ve gizli sekmedeki eşi sessiz kalır.
  let sesliMod = false;
  const okunanKutular = new WeakSet();
  let otomatikBekliyor = false;

  function otomatikOku() {
    otomatikBekliyor = false;
    if (!sesliMod || !destek) return;
    const kutu = [...document.querySelectorAll(".ses-denetim")]
      .find((k) => !okunanKutular.has(k) && k.offsetParent !== null);
    for (const k of document.querySelectorAll(".ses-denetim")) okunanKutular.add(k);
    // Süren bir komut yanıtı yeni içeriğe yer açar; bir panelin okunması ise yarıda kesilmez.
    if (kutu && (durum === "bos" || etkin?.kutu === document.body)) kutu.querySelector("button")?.click();
  }

  function otomatikPlanla() {
    if (!sesliMod || otomatikBekliyor) return;
    otomatikBekliyor = true;
    setTimeout(otomatikOku, 0);
  }

  function sesliModAyarla(acik) {
    sesliMod = acik;
    // Açılış anında ekranda olan içerik "yeni" sayılmasın; yalnızca bundan sonra gelenler okunur.
    for (const k of document.querySelectorAll(".ses-denetim")) okunanKutular.add(k);
  }

  // Bir panele bağlı olmayan kısa sesli bildirim (komut yanıtı, yardım). Okuma sürüyorsa keser.
  function soyle(...metinler) {
    if (!destek) return false;
    baslat({ kutu: document.body, metinUret: () => metinler, ekran: () => {} });
    return true;
  }

  // İlk görünür paneli baştan okur; okunacak bir şey yoksa false döner.
  function gorunenOku() {
    const kutu = [...document.querySelectorAll(".ses-denetim")].find((k) => k.offsetParent !== null);
    const dugme = kutu?.querySelector("button");
    if (!dugme) return false;
    dugme.click();
    return true;
  }

  addEventListener("pagehide", kes);
  return {
    denetim, durdur, bilgiYenilendi, duraklatDevam, soyle, gorunenOku, sesliModAyarla, destek,
    durum: () => durum,
  };
})();
