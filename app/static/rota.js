// Rota rehberi: ileride hesaplanacak rotayı metin ve ses olarak sunar.
// Bu dosya rota HESAPLAMAZ. Sonuç gelmediği sürece bunu açıkça yazar.
//
// Rota modülü hazır olunca Rota.goster(sonuc) çağrılır. Beklenen biçim (kesinleşince uyarlanacak):
//   { duraklar: ["K01", "M"],       ilk durak başlangıç, son durak hedef hastane
//     yollar: [yol, ...],           /api/yollar ile aynı alanlar, sırayla
//     toplam_km: 8, risk: "...",    risk isteğe bağlı, açıklama metni
//     alternatifler: [sonuc, ...] } isteğe bağlı

const Rota = (() => {
  const UYARI = "Bu bir yarışma prototipidir; gerçek yolculukta yetkililerin duyurularını esas alın.";

  function metin(r) {
    return [
      `Başlangıç: ${yerAdi(r.duraklar[0])}. Hedef hastane: ${yerAdi(r.duraklar.at(-1))}.`,
      `Geçilecek yerleşimler: ${r.duraklar.map(yerAdi).join(", ")}.`,
      `Toplam mesafe: ${olcu(r.toplam_km)} kilometre.`,
      ...r.yollar.map((y, i) => `${i + 1}. adım, ${yolCumlesi(y, `${yerAdi(r.duraklar[i])} - ${yerAdi(r.duraklar[i + 1])}`)}`),
      r.risk ? `Risk: ${r.risk}` : "Risk bilgisi verilmedi.",
    ];
  }

  const paragraflar = (cumleler) => cumleler.map((c) => el("p", { textContent: c }));

  function goster(sonuc) {
    if (!sonuc) {
      $("#rota").replaceChildren(el("p", {
        className: "soluk", textContent: "Henüz hesaplanmış rota yok. Rota hesaplama bu sürümde bulunmuyor.",
      }));
      return;
    }
    const alternatifler = sonuc.alternatifler ?? [];
    const hepsi = [
      ...metin(sonuc),
      ...alternatifler.flatMap((a, i) => [`Alternatif ${i + 1}.`, ...metin(a)]),
      UYARI,
    ];
    $("#rota").replaceChildren(Ses.denetim(() => hepsi), ...paragraflar(hepsi));
  }

  goster(null);
  return { goster };
})();
