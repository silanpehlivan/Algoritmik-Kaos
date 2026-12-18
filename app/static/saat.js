// İster 2.4: saat seçici. Seçilen saatin risk verisini uygulama.js alır; bu dosya saati ve uyarısını yönetir.
// Rota ekranı da aynı saati kullanabilir: Saat.secili() "07" biçiminde verir, değişince "saat-degisti" olayı gelir.

const Saat = (() => {
  const secim = $("#saat");
  const adimlar = document.querySelectorAll("#saat-secici [data-adim]");
  const uyari = $("#saat-uyari");
  const yazi = (saat) => `15 Ocak 2027, ${saat}`; // senaryo günü (data/hava.json); saat "07:00" biçiminde
  let gosterilen = null; // haritadaki verinin saati; yeni saat alınamazsa seçilenden farklı kalır

  for (let saat = 0; saat < 24; saat++) {
    const deger = String(saat).padStart(2, "0");
    secim.append(el("option", { value: deger, textContent: deger + ":00" }));
  }
  secim.value = "07";

  secim.addEventListener("change", () => {
    for (const dugme of adimlar) {
      const sonda = !secim.options[secim.selectedIndex + Number(dugme.dataset.adim)];
      if (sonda && dugme === document.activeElement) secim.focus(); // kapanan düğmede klavye odağı kaybolmasın
      dugme.disabled = sonda;
    }
    document.dispatchEvent(new Event("saat-degisti"));
  });
  for (const dugme of adimlar) {
    dugme.onclick = () => {
      secim.selectedIndex += Number(dugme.dataset.adim);
      secim.dispatchEvent(new Event("change"));
    };
  }

  function uyariyiKaldir() {
    if (uyari.contains(document.activeElement)) secim.focus();
    uyari.replaceChildren();
  }

  function veriGeldi(saat) {
    gosterilen = saat;
    uyariyiKaldir();
  }

  // Harita son başarılı saatte kalır; kullanıcı ekranda hangi saatin verisi olduğunu okur.
  function veriGelmedi(hata, tekrar) {
    const neden = hata.message.replace(/\.?$/, ".");
    const metin = secim.value === gosterilen
      ? `${gosterilen}:00 verisi yenilenemedi. ${neden} Haritada son alınan veri gösteriliyor.`
      : `${secim.value}:00 verisi alınamadı. ${neden} Haritada ${gosterilen}:00 verisi gösteriliyor.`;
    if (uyari.textContent.startsWith(metin)) return; // arka plan yenilemesi aynı uyarıyı yeniden okutmasın
    uyari.replaceChildren(hataKutusu(new Error(metin), () => {
      uyariyiKaldir();
      tekrar();
    }));
  }

  // Başka bir ekrandan saat seçmek için (ör. kalkış saati şeridi): seçici aynı "change" yolundan geçer.
  function sec(saat) {
    secim.value = String(saat).slice(0, 2).padStart(2, "0");
    secim.dispatchEvent(new Event("change"));
  }

  return { secili: () => secim.value, gosterilen: () => gosterilen, yazi, veriGeldi, veriGelmedi, sec };
})();
