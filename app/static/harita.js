// İster 1.4: Leaflet haritası.
// Her veri türü kendi katmanında durur; sonraki modüller yeni katman ekleyebilir.

const Harita = (() => {
  // Renge ek olarak çizgi deseni de farklı: renk körü kullanıcılar da ayırt edebilsin.
  const YOL_STILI = {
    acik: { color: "#1f8a4c", dashArray: null },
    riskli: { color: "#e07b00", dashArray: "11 8" },
    kapali: { color: "#d02c2c", dashArray: "2 9" },
  };

  // zoomSnap küçük olunca başlangıç görünümü ekrana daha sıkı oturur.
  const hareketli = !matchMedia("(prefers-reduced-motion: reduce)").matches;
  const harita = L.map("harita", {
    zoomControl: false, zoomSnap: 0.25, zoomAnimation: hareketli, fadeAnimation: hareketli, markerZoomAnimation: hareketli,
  }).setView([38.5, 42.3], 9);
  L.control.zoom({ zoomInTitle: "Yakınlaştır", zoomOutTitle: "Uzaklaştır" }).addTo(harita);
  // Üst paneldeki özet kartları ya da haritanın altındaki açıklama şeridi yükseklik değiştirince
  // harita kutusu küçülür ya da büyür; Leaflet yalnızca pencere boyutunu izlediği için burada yeniden ölçülür.
  if (window.ResizeObserver) new ResizeObserver(() => harita.invalidateSize({ animate: false })).observe(harita.getContainer());
  const yolKatmani = L.layerGroup().addTo(harita);
  const yerlesimKatmani = L.layerGroup().addTo(harita);
  // Rota bandı yolların altında, uç ve sıra işaretleri yerleşimlerin üstünde durur (yollar 400, yerleşimler 600).
  harita.createPane("rota").style.zIndex = 390;
  harita.createPane("rota-isaret").style.zIndex = 620;
  const rotaKatmani = L.layerGroup().addTo(harita);
  const cizgiler = new Map(); // yol id -> haritadaki çizgi

  // Altlık (OpenStreetMap) internetten gelir. Gelmezse yalnızca uyarı çıkar; yerleşimler ve yollar
  // altlıktan bağımsız çizilir. referrerPolicy: OpenStreetMap, hangi siteden geldiğini bildirmeyen
  // istekleri engelleyebiliyor (osm.wiki/Blocked), bu yüzden açıkça istenir.
  const altlik = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18, referrerPolicy: "strict-origin-when-cross-origin",
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> katkıcıları',
  })
    .on("tileerror", () => {
      if ($("#harita .leaflet-tile-loaded")) return; // bir kısmı geldiyse altlık çalışıyor demektir
      const neden = navigator.onLine ? "OpenStreetMap sunucusuna ulaşılamadı" : "internet bağlantısı yok";
      const metin = `Harita altlığı yüklenemedi: ${neden}. Yerleşimler ve yollar kullanılabilir.`;
      if ($("#altlik-uyari").textContent !== metin) $("#altlik-uyari").textContent = metin;
      $("#altlik-uyari").hidden = false;
    })
    .on("tileload", () => { $("#altlik-uyari").hidden = true; })
    .addTo(harita);
  // Bağlantı dönünce altlık kendiliğinden gelsin. Katman çıkarılıp yeniden eklenir, çünkü
  // redraw() kesirli yakınlaştırmada (zoomSnap) geçersiz karo adresi istiyor.
  addEventListener("online", () => altlik.remove().addTo(harita));

  const konum = (id) => { const y = yerlesimler.get(id); return y && [y.lat, y.lon]; };

  function yerlesimleriCiz(tiklaninca) {
    yerlesimKatmani.clearLayers();
    // Dar ekranda merkez adları üst üste biner; orada ad yalnızca dokununca görünür.
    const genis = !Erisim.dar();
    for (const y of yerlesimler.values()) {
      const boyut = y.tur === "merkez" ? (genis ? 24 : 20) : (genis ? 15 : 12);
      const isaret = L.marker([y.lat, y.lon], {
        icon: L.divIcon({
          className: `isaret ${y.tur}${y.hastane ? " hastane" : ""}`, iconSize: [boyut, boyut],
        }),
        title: y.ad, alt: y.ad, zIndexOffset: y.tur === "merkez" ? 1000 : 0,
      })
        .bindTooltip(el("span", { textContent: y.ad }),
          { permanent: genis && y.tur === "merkez", direction: "top", offset: [0, -boyut / 2] })
        .on("click", () => haritadanSec(tiklaninca, y.id))
        .addTo(yerlesimKatmani);
      // Ekran okuyucu adı; klavyede Enter ve Boşluk (Leaflet işaretleri klavyeyle açmıyor).
      const e = isaret.getElement();
      e.setAttribute("aria-label", `${y.ad}, ${y.tur === "merkez" ? "ilçe merkezi" : "köy"}${y.hastane ? ", hastane var" : ""}`);
      e.addEventListener("keydown", (olay) => {
        if (olay.key !== "Enter" && olay.key !== " ") return;
        olay.preventDefault();
        haritadanSec(tiklaninca, y.id);
      });
    }
    sigdirildi = false;
    sigdir();
  }

  // Tüm yerleşimleri ekrana sığdırır. Harita gizliyken boyutu 0'dır; o zaman görünene kadar bekler.
  let sigdirildi = true;
  function sigdir() {
    const noktalar = [...yerlesimler.keys()].map(konum);
    if (sigdirildi || !noktalar.length || !$("#harita").clientWidth) return;
    const genis = !Erisim.dar();
    const alt = $("#gosterge").offsetHeight + (genis ? 65 : 35); // altta renk göstergesi var; panel açılınca bir satır büyüyebilir
    harita.fitBounds(noktalar, {
      paddingTopLeft: genis ? [45, 55] : [22, 25], paddingBottomRight: [genis ? 45 : 22, alt],
      ...(secilenler.length ? { animate: false } : {}), // ardından seçime kayılacaksa iki hareket çakışmasın
    });
    sigdirildi = true;
  }

  // Aynı fonksiyon hem ilk çizimi hem durum değişince yenilemeyi yapar.
  function yollariCiz(yollar, tiklaninca) {
    for (const yol of yollar) {
      const cizgi = cizgiler.get(yol.id);
      const etiket = el("span", { textContent: `${yolAdi(yol)}, ${yol.saat}: ${DURUM[yol.durum]}` });
      if (cizgi) { // zaten çizili: yalnızca renk ve etiket değişir
        cizgi.gorunen.setStyle(YOL_STILI[yol.durum]);
        cizgi.tiklanan.setTooltipContent(etiket);
        continue;
      }
      const uclar = [konum(yol.baslangic), konum(yol.bitis)];
      if (!uclar[0] || !uclar[1]) {
        console.warn("Ucu bilinmeyen yol çizilmedi:", yol.id);
        continue;
      }
      const gorunen = L.polyline(uclar, { weight: 5, interactive: false, ...YOL_STILI[yol.durum] }).addTo(yolKatmani);
      // Üstteki saydam kalın çizgi, ince yola tıklamayı (özellikle telefonda) kolaylaştırır.
      const tiklanan = L.polyline(uclar, { weight: 20, opacity: 0 })
        .bindTooltip(etiket, { sticky: true })
        .on("click", () => haritadanSec(tiklaninca, yol.id))
        .addTo(yolKatmani);
      // Leaflet, ipucu bağlanan çizgiyi adsız bir Tab durağı yapıyor: 30 yol, 30 boş durak.
      // Yollara klavyeyle Yollar listesinden ve Erişilebilir Harita'dan ulaşılır.
      tiklanan.getElement().setAttribute("tabindex", "-1");
      cizgiler.set(yol.id, { gorunen, tiklanan });
    }
  }

  // ---------- hastane rotası ----------

  let rotaDuraklari = []; // çizili rotanın uğradığı yerlerin konumu, sırayla

  const rotaIsareti = (yer, sinif, metin) => L.marker(yer, {
    pane: "rota-isaret", interactive: false, keyboard: false,
    icon: L.divIcon({ className: sinif, html: el("span", { textContent: metin }), iconSize: [0, 0] }),
  }).addTo(rotaKatmani);

  // Uçtaki halka ve yazı. Yazı, rotanın geldiği yönün tersine (altına ya da üstüne) konur ki yolu örtmesin.
  function ucIsareti(id, komsuDurak, gorev) {
    const ust = komsuDurak && konum(id)[0] > komsuDurak[0];
    rotaIsareti(konum(id), `rota-uc${ust ? " ust" : ""}${yerlesimler.get(id).tur === "merkez" ? " merkez-uc" : ""}`, `${gorev}: ${yerAdi(id)}`);
  }

  // rota: /api/rota yanıtı. Yolların risk rengi ve deseni, altlarındaki kalın bandın üstünde görünür kalır.
  // yeniRota: kullanıcı istedi, harita rotaya yakınlaşır. Kendiliğinden yenilenen rotada harita,
  // yalnızca güzergâh değiştiyse ve görünmüyorsa kayar.
  function rotaCiz(rota, yeniRota) {
    const eskiDuraklar = String(rotaDuraklari);
    rotaKatmani.clearLayers();
    rotaDuraklari = [rota.kaynak, ...rota.adimlar.map((a) => a.nereye)].map(konum).filter(Boolean);
    $("#gosterge-rota").hidden = rotaDuraklari.length < 2;
    if (rotaDuraklari.length > 1) {
      L.polyline(rotaDuraklari, { pane: "rota", className: "rota-bant", weight: 18, interactive: false }).addTo(rotaKatmani);
      for (let i = 1; i < rotaDuraklari.length; i++) {
        rotaIsareti(L.latLngBounds(rotaDuraklari[i - 1], rotaDuraklari[i]).getCenter(), "rota-sira", i);
      }
    }
    const hastaneBurada = rota.hedef === rota.kaynak;
    ucIsareti(rota.kaynak, rotaDuraklari[1], hastaneBurada ? "Başlangıç ve hastane" : "Başlangıç");
    if (rota.hedef && !hastaneBurada) ucIsareti(rota.hedef, rotaDuraklari.at(-2), "Hastane");
    if (!yeniRota && String(rotaDuraklari) === eskiDuraklar) return;
    secilenler = rotaDuraklari;
    if (yeniRota) geriDonus = null;
    secilenleriGoster(yeniRota);
  }

  function rotaTemizle() {
    rotaKatmani.clearLayers();
    $("#gosterge-rota").hidden = true;
    if (String(secilenler) === String(rotaDuraklari)) secilenler = [];
    rotaDuraklari = [];
  }

  // Rota yeniden hesaplanırken ya da hesaplanamadıysa bant soluklaşır: güncel olmayabilir.
  const rotaSoluk = (soluk) => {
    for (const ad of ["rota", "rota-isaret"]) harita.getPane(ad).classList.toggle("soluk-rota", soluk);
  };

  function rotayaGit() {
    if (!$("#harita").clientWidth) $("[data-gorunum=gorsel]").click(); // metinsel görünümdeyiz
    if (Erisim.dar()) $("#harita-alani").scrollIntoView();
    secilenler = rotaDuraklari;
    secilenleriGoster(true);
  }

  function tumunuGoster() {
    sigdirildi = false;
    sigdir();
  }

  // Açılışta ilk sığdırmadan sonra özet kartları gelir ve haritayı kısaltır; görünüm yeni boyuta göre
  // bir kez daha sığdırılır. Kullanıcı bu arada haritaya dokunduysa ya da bir yer seçtiyse dokunulmaz.
  let dokunuldu = false;
  for (const olay of ["pointerdown", "wheel", "keydown"]) {
    harita.getContainer().addEventListener(olay, () => { dokunuldu = true; }, { capture: true, passive: true });
  }
  function acilistaSigdir() {
    if (dokunuldu || secilenler.length) return;
    if (yakinlasiyor) { // Leaflet animasyon sürerken gelen hareket isteğini yok sayıyor; bitince yapılır
      harita.once("zoomend", acilistaSigdir);
      return;
    }
    harita.invalidateSize({ animate: false });
    tumunuGoster();
  }

  // Mobil ve geniş düzen arasında geçildi (pencere ya da yazı boyutu değişti): işaretlerin boyu ve
  // adları değişir, görünüm baştan sığdırılır. Çizili rota varsa harita yine ona yakınlaşır.
  function duzenDegisti(tiklaninca) {
    harita.invalidateSize({ animate: false });
    yerlesimleriCiz(tiklaninca);
    if (secilenler.length) secilenleriGoster(String(secilenler) === String(rotaDuraklari));
  }

  // ---------- seçilen yerleşimi ya da yolun iki ucunu görünür tutma ----------

  let secilenler = []; // detay panelinde açık olan yerlerin konumu
  let haritadanSecildi = false;
  let geriDonus = null; // haritadan seçildiyse önceki görünüm: { solUst, yakinlik, sonYakinlik }
  let yakinlasiyor = false;
  harita.on("zoomstart", () => { yakinlasiyor = true; }).on("zoomend", () => { yakinlasiyor = false; });

  const ustKenar = (secici) => $(secici).getBoundingClientRect().top;

  // Haritanın üst kenarı ekranda `tepe` konumundayken görünen dikey aralığı (haritanın kendi pikselleriyle).
  // Altta renk göstergesi durur; telefonda detay paneli de haritanın üstüne açılır.
  function gorunenAralik(tepe) {
    const engeller = [$("#gosterge").offsetTop, innerHeight - tepe];
    if (Erisim.dar() && !$("#detay").hidden) engeller.push(ustKenar("#detay") - tepe);
    return { ust: Math.max(0, -tepe), alt: Math.min(...engeller) };
  }

  function haritadanSec(tiklaninca, id) {
    haritadanSecildi = true;
    // Panel açılmadan önceki görünüm; kapanınca buraya dönülür.
    geriDonus ??= { solUst: harita.containerPointToLatLng([0, 0]), yakinlik: harita.getZoom(), sonYakinlik: harita.getZoom() };
    tiklaninca(id);
  }

  // Detay paneli açılınca çağrılır.
  function gorunurYap(...idler) {
    secilenler = idler.map(konum).filter(Boolean);
    if (haritadanSecildi && Erisim.dar()) { // telefonda panel haritaya az yer bırakır; harita ekranın tepesine alınır
      const { ust, alt } = gorunenAralik(ustKenar("#harita"));
      if (alt - ust < 200) $("#harita-alani").scrollIntoView();
    }
    haritadanSecildi = false;
    secilenleriGoster(false);
  }

  // Detay paneli kapanınca çağrılır. Haritadan seçilmişse ve kullanıcı bu arada haritayı kendisi
  // oynatmadıysa harita seçimden önceki yerine döner.
  function secimiBirak() {
    if (geriDonus && harita.getZoom() === geriDonus.sonYakinlik) {
      harita.invalidateSize({ animate: false }); // panel kapanınca harita genişler
      harita.setZoom(geriDonus.yakinlik, { animate: false });
      harita.panBy(harita.latLngToContainerPoint(geriDonus.solUst), { animate: false });
    }
    secilenler = [];
    geriDonus = null;
    haritadanSecildi = false;
  }

  // yakinlas: görünüyor olsa bile harita seçilenlere sığacak kadar yakınlaşır (yeni hesaplanan rota).
  let yakinlasmaBekliyor = false; // rota metinsel görünümdeyken hesaplandı: harita açılınca yakınlaşılır
  function secilenleriGoster(yakinlas = yakinlasmaBekliyor) {
    if (!$("#harita").clientWidth) yakinlasmaBekliyor = yakinlas;
    if (!secilenler.length || !$("#harita").clientWidth) return; // seçim yok ya da metinsel görünümdeyiz
    yakinlasmaBekliyor = false;
    if (yakinlasiyor) { // Leaflet bu sırada gelen hareket isteğini yok sayıyor; bitince yapılır
      harita.once("zoomend", () => secilenleriGoster(yakinlas));
      return;
    }
    harita.invalidateSize({ animate: false }); // detay paneli açılınca harita daralır
    let { ust, alt } = gorunenAralik(ustKenar("#harita"));
    if (alt - ust < 80) { // telefonda listeden seçildi, harita ekranın dışında: tepeye kaydırılınca görünecek yer esas alınır
      ({ ust, alt } = gorunenAralik(ustKenar("#harita") - ustKenar("#harita-alani")));
    }
    const boyut = harita.getSize();
    // Solda yakınlaştırma düğmeleri var (yazı büyüyünce onlar da büyür); geniş ekranda işaretin üstünde adı da yazar.
    const dugmeler = $("#harita .leaflet-control-zoom");
    const sol = dugmeler.offsetLeft + dugmeler.offsetWidth + 15;
    const rotaPayi = secilenler.length && String(secilenler) === String(rotaDuraklari) ? 40 : 0; // uçlarda adları yazar
    const bolge = L.bounds([sol + rotaPayi, ust + (Erisim.dar() ? 20 : 60)], [boyut.x - 40 - rotaPayi, alt - 20 - rotaPayi]);
    if (!yakinlas && secilenler.every((yer) => bolge.contains(harita.latLngToContainerPoint(yer)))) return;
    // Hepsi tek harekette sığdırılır: iki uç ayrı ayrı kaydırılınca ikincisi ilkini yarıda kesiyordu.
    // Sığmıyorsa uzaklaşılır; seçim için harita kendiliğinden yakınlaşmaz, yalnızca yeni rotada yakınlaşır.
    const solUst = bolge.min;
    const sagAlt = boyut.subtract(bolge.max);
    const enYakin = !yakinlas ? harita.getZoom() : secilenler.length > 1 ? 12.5 : 11;
    const yakinlik = Math.min(enYakin, harita.getBoundsZoom(secilenler, false, solUst.add(sagAlt)));
    if (geriDonus) geriDonus.sonYakinlik = yakinlik;
    harita.fitBounds(secilenler, {
      paddingTopLeft: solUst, paddingBottomRight: sagAlt, maxZoom: yakinlik,
      ...(hareketli ? {} : { animate: false }),
    });
  }

  // Haritayı kullanıcı taşıdıysa artık onun seçtiği görünüm geçerlidir.
  harita.on("dragstart", () => {
    secilenler = [];
    geriDonus = null;
  });

  // Pencere, panel veya yazı boyutu değişince harita yeni boyutuna uyar, seçim görünür kalır.
  new ResizeObserver(() => {
    harita.invalidateSize({ animate: false });
    sigdir();
    secilenleriGoster();
  }).observe($("#harita"));

  return { harita, yerlesimleriCiz, yollariCiz, gorunurYap, secimiBirak, rotaCiz, rotaTemizle, rotaSoluk, rotayaGit, tumunuGoster, acilistaSigdir, duzenDegisti };
})();
