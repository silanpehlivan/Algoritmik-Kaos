// Kış Kalkanı ön yüzü: harita (1.4), listeler (1.2, 1.3), durum değiştirme ve geçmiş (1.5), detay (1.6)
"use strict";

const RENK = { acik: "#2e9e44", riskli: "#f08c00", kapali: "#d6336c" };
const DURUM_ADI = { acik: "Açık", riskli: "Riskli", kapali: "Kapalı" };
const $ = (s) => document.querySelector(s);

let yerlesimler = {};   // id -> yerleşim
let yolCizgileri = {};  // id -> Leaflet polyline
let isaretler = {};     // id -> Leaflet circleMarker

// ---------- Yardımcılar ----------

async function api(yol, secenek = {}) {
  const r = await fetch(yol, { headers: { "Content-Type": "application/json" }, ...secenek });
  const veri = await r.json().catch(() => ({}));
  if (!r.ok) {
    const detay = (veri.detay || []).map((d) => `${d.alan}: ${d.mesaj}`).join(", ");
    throw new Error(`${r.status} ${veri.hata || "Hata"}${detay ? " (" + detay + ")" : ""}`);
  }
  return veri;
}

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const rozet = (d) => `<span class="rozet ${d}">${DURUM_ADI[d] || esc(d)}</span>`;
const ad = (id) => (yerlesimler[id] ? yerlesimler[id].ad : id);
const sayi = (n) => (n == null ? "–" : n.toLocaleString("tr-TR"));
const zaman = (iso) => new Date(iso).toLocaleString("tr-TR");
const sorgu = (o) => new URLSearchParams(Object.entries(o).filter(([, v]) => v)).toString();

// ---------- Harita (1.4) ----------

const harita = L.map("harita", { zoomSnap: 0.25 }).setView([38.5, 42.3], 9);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 15,
  attribution: "&copy; OpenStreetMap katkıcıları",
}).addTo(harita);
const yolKatmani = L.layerGroup().addTo(harita);
const yerlesimKatmani = L.layerGroup().addTo(harita);

function haritayiCiz(yerList, yolList) {
  yolKatmani.clearLayers();
  yerlesimKatmani.clearLayers();
  yolCizgileri = {};
  isaretler = {};

  for (const yol of yolList) {
    const a = yerlesimler[yol.baslangic], b = yerlesimler[yol.bitis];
    if (!a || !b) continue;
    const cizgi = L.polyline([[a.lat, a.lon], [b.lat, b.lon]], {
      color: RENK[yol.durum], weight: 5, opacity: 0.85,
      dashArray: yol.durum === "kapali" ? "8 6" : null,
    })
      .bindTooltip(`${esc(yol.id)}: ${esc(a.ad)} – ${esc(b.ad)} · ${DURUM_ADI[yol.durum]}`, { sticky: true })
      .on("click", () => yolDetayi(yol.id))
      .addTo(yolKatmani);
    yolCizgileri[yol.id] = cizgi;
  }

  for (const y of yerList) {
    const merkez = y.tur === "merkez";
    const m = L.circleMarker([y.lat, y.lon], {
      radius: merkez ? 9 : 6, color: "#1c4e80", weight: 2,
      fillColor: merkez ? "#1c4e80" : "#fff", fillOpacity: 1,
    })
      .bindTooltip(`${esc(y.ad)}${merkez ? " (hastane)" : ""}`, { direction: "top" })
      .on("click", () => yerlesimDetayi(y.id))
      .addTo(yerlesimKatmani);
    isaretler[y.id] = m;
  }
}

// ---------- Listeler ----------

async function yerlesimListesi() {
  const liste = await api("/api/yerlesimler?" + sorgu({
    ilce: $("#f-ilce").value, sirala: $("#f-sirala").value, yon: $("#f-yon").value,
  }));
  $("#yerlesim-tablo").innerHTML = liste.map((y) => `
    <tr data-id="${esc(y.id)}">
      <td>${y.tur === "merkez" ? "🏥 " : ""}${esc(y.ad)}</td><td>${esc(y.ilce)}</td>
      <td class="sayi">${sayi(y.rakim_m)} m</td><td class="sayi">${sayi(y.nufus)}</td>
    </tr>`).join("") || `<tr><td colspan="4" class="bos">Sonuç yok</td></tr>`;
}

async function yolListesi() {
  const liste = await api("/api/yollar?" + sorgu({
    durum: $("#f-durum").value, tip: $("#f-tip").value, hava_bolgesi: $("#f-hava").value,
  }));
  $("#yol-tablo").innerHTML = liste.map((r) => `
    <tr data-id="${esc(r.id)}">
      <td>${esc(r.id)}</td><td>${esc(ad(r.baslangic))} – ${esc(ad(r.bitis))}</td>
      <td class="sayi">${r.uzunluk_km}</td><td>${esc(r.tip)}</td><td>${rozet(r.durum)}</td>
    </tr>`).join("") || `<tr><td colspan="5" class="bos">Sonuç yok</td></tr>`;
  // Filtre dışında kalan yolları haritada soluklaştır
  const gorunen = new Set(liste.map((r) => r.id));
  for (const [id, c] of Object.entries(yolCizgileri)) c.setStyle({ opacity: gorunen.has(id) ? 0.85 : 0.12 });
}

async function gecmisListesi() {
  const liste = await api("/api/gecmis?limit=200");
  $("#gecmis-tablo").innerHTML = liste.map((g) => `
    <tr data-id="${esc(g.yol_id)}">
      <td>${zaman(g.zaman)}</td><td>${esc(g.yol_id)}</td>
      <td>${rozet(g.eski_durum)} → ${rozet(g.yeni_durum)}</td>
      <td>${esc(g.degistiren)}</td><td>${esc(g.gerekce)}</td>
    </tr>`).join("") || `<tr><td colspan="5" class="bos">Henüz değişiklik yok</td></tr>`;
}

// ---------- Detay panelleri ----------

function detayGoster(html) {
  const d = $("#detay");
  d.innerHTML = `<button class="kapat" title="Kapat">×</button>` + html;
  d.hidden = false;
  d.querySelector(".kapat").onclick = () => { d.hidden = true; };
  d.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

// 1.6 Yerleşim detayı: bağlı yollar ve komşular
async function yerlesimDetayi(id) {
  const y = await api(`/api/yerlesimler/${encodeURIComponent(id)}`);
  harita.panTo([y.lat, y.lon]);
  detayGoster(`
    <h2>${esc(y.ad)}</h2>
    <dl>
      <dt>Tür</dt><dd>${y.tur === "merkez" ? "İlçe merkezi" : "Köy"}</dd>
      <dt>İlçe</dt><dd>${esc(y.ilce)}</dd>
      <dt>Rakım</dt><dd>${sayi(y.rakim_m)} m</dd>
      ${y.nufus != null ? `<dt>Nüfus</dt><dd>${sayi(y.nufus)}</dd>` : ""}
      <dt>Hastane</dt><dd>${y.hastane ? "Var" : "Yok"}</dd>
    </dl>
    <h3>Bağlı yollar (${y.bagli_yollar.length})</h3>
    <table><thead><tr><th>Yol</th><th>Gidilen yer</th><th>km</th><th>Tip</th><th>Durum</th></tr></thead><tbody>
    ${y.bagli_yollar.map((r) => `
      <tr data-yol="${esc(r.id)}"><td>${esc(r.id)}</td><td>${esc(r.komsu.ad)}</td>
      <td class="sayi">${r.uzunluk_km}</td><td>${esc(r.tip)}</td><td>${rozet(r.durum)}</td></tr>`).join("")
      || `<tr><td colspan="5" class="bos">Bağlı yol yok</td></tr>`}
    </tbody></table>
    <h3>Komşu yerleşimler (${y.komsular.length})</h3>
    <table><tbody>
    ${y.komsular.map((k) => `
      <tr data-yer="${esc(k.id)}"><td>${k.tur === "merkez" ? "🏥 " : ""}${esc(k.ad)}</td>
      <td>${esc(k.ilce)}</td><td>${k.yollar.map(esc).join(", ")}</td></tr>`).join("")
      || `<tr><td class="bos">Komşu yok</td></tr>`}
    </tbody></table>`);
  $("#detay").querySelectorAll("tr[data-yol]").forEach((tr) => tr.onclick = () => yolDetayi(tr.dataset.yol));
  $("#detay").querySelectorAll("tr[data-yer]").forEach((tr) => tr.onclick = () => yerlesimDetayi(tr.dataset.yer));
}

// 1.5 Yol detayı, durum değiştirme formu ve geçmiş
async function yolDetayi(id) {
  const [yol, gecmis] = await Promise.all([
    api(`/api/yollar/${encodeURIComponent(id)}`),
    api(`/api/yollar/${encodeURIComponent(id)}/gecmis`),
  ]);
  const c = yolCizgileri[id];
  if (c) harita.fitBounds(c.getBounds(), { maxZoom: 11, padding: [60, 60] });
  detayGoster(`
    <h2>${esc(yol.id)}: ${esc(ad(yol.baslangic))} – ${esc(ad(yol.bitis))}</h2>
    <dl>
      <dt>Durum</dt><dd>${rozet(yol.durum)}</dd>
      <dt>Uzunluk</dt><dd>${yol.uzunluk_km} km</dd>
      <dt>Tip</dt><dd>${esc(yol.tip)}</dd>
      <dt>En yüksek nokta</dt><dd>${sayi(yol.en_yuksek_rakim_m)} m</dd>
      <dt>Hava bölgesi</dt><dd>${esc(yol.hava_bolgesi)}</dd>
    </dl>
    <h3>Durumu değiştir</h3>
    <form class="durum-formu">
      <select name="yeni_durum" required>
        ${Object.entries(DURUM_ADI).map(([k, v]) =>
          `<option value="${k}" ${k === yol.durum ? "disabled" : ""}>${v}${k === yol.durum ? " (şu an)" : ""}</option>`).join("")}
      </select>
      <input name="degistiren" placeholder="Adınız" required value="${esc(localStorage.getItem("kk_ad") || "")}">
      <textarea name="gerekce" placeholder="Gerekçe (ör. tipi nedeniyle görüş sıfır)" rows="2" required></textarea>
      <button type="submit">Kaydet</button>
      <div class="mesaj"></div>
    </form>
    <h3>Değişiklik geçmişi</h3>
    <table><thead><tr><th>Zaman</th><th>Değişiklik</th><th>Kim</th><th>Gerekçe</th></tr></thead><tbody>
    ${gecmis.map((g) => `<tr><td>${zaman(g.zaman)}</td><td>${rozet(g.eski_durum)} → ${rozet(g.yeni_durum)}</td>
      <td>${esc(g.degistiren)}</td><td>${esc(g.gerekce)}</td></tr>`).join("")
      || `<tr><td colspan="4" class="bos">Henüz değişiklik yok</td></tr>`}
    </tbody></table>`);

  const form = $("#detay form");
  const secilebilir = form.yeni_durum.querySelector("option:not([disabled])");
  if (secilebilir) form.yeni_durum.value = secilebilir.value;
  form.onsubmit = async (e) => {
    e.preventDefault();
    const mesaj = form.querySelector(".mesaj");
    const govde = Object.fromEntries(new FormData(form));
    localStorage.setItem("kk_ad", govde.degistiren);
    try {
      await api(`/api/yollar/${encodeURIComponent(id)}/durum`, { method: "PATCH", body: JSON.stringify(govde) });
      await yenile();
      await yolDetayi(id);
      $("#detay .durum-formu .mesaj").innerHTML = `<span class="basari">Kaydedildi.</span>`;
    } catch (err) {
      mesaj.innerHTML = `<span class="hata">${esc(err.message)}</span>`;
    }
  };
}

// ---------- Başlatma ----------

async function yenile() {
  const [yerList, yolList] = await Promise.all([api("/api/yerlesimler"), api("/api/yollar")]);
  yerlesimler = Object.fromEntries(yerList.map((y) => [y.id, y]));
  haritayiCiz(yerList, yolList);
  await Promise.all([yerlesimListesi(), yolListesi(), gecmisListesi()]);
  return yerList;
}

async function baslat() {
  const yerList = await yenile();
  if (yerList.length) harita.fitBounds(yerList.map((y) => [y.lat, y.lon]), { padding: [30, 30] });

  const ilceler = await api("/api/ilceler");
  const secenekler = ilceler.map((i) => `<option>${esc(i)}</option>`).join("");
  $("#f-ilce").insertAdjacentHTML("beforeend", secenekler);
  $("#f-hava").insertAdjacentHTML("beforeend", secenekler);

  ["#f-ilce", "#f-sirala", "#f-yon"].forEach((s) => $(s).onchange = yerlesimListesi);
  ["#f-durum", "#f-tip", "#f-hava"].forEach((s) => $(s).onchange = yolListesi);

  $("#yerlesim-tablo").onclick = (e) => { const tr = e.target.closest("tr[data-id]"); if (tr) yerlesimDetayi(tr.dataset.id); };
  $("#yol-tablo").onclick = (e) => { const tr = e.target.closest("tr[data-id]"); if (tr) yolDetayi(tr.dataset.id); };
  $("#gecmis-tablo").onclick = (e) => { const tr = e.target.closest("tr[data-id]"); if (tr) yolDetayi(tr.dataset.id); };

  document.querySelectorAll(".sekmeler button").forEach((b) => b.onclick = () => {
    document.querySelectorAll(".sekmeler button, .sekme").forEach((x) => x.classList.remove("aktif"));
    b.classList.add("aktif");
    $("#sekme-" + b.dataset.sekme).classList.add("aktif");
  });
}

baslat().catch((e) => {
  document.body.insertAdjacentHTML("afterbegin", `<p class="hata" style="padding:8px">Veri yüklenemedi: ${esc(e.message)}</p>`);
});
