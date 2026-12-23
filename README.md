# Algoritmik Kaos · Kış Kalkanı

Bitlis'in köylerini ve yollarını tanıyan, havaya göre yolların riskini hesaplayan ve bir köyden en yakın hastaneye güvenli rotayı bulan karar destek sistemi. CodeNight 2026 için geliştirildi.

**Teknoloji:** Python, FastAPI, SQLite, Leaflet

## In English

**Kış Kalkanı ("Winter Shield")** is a decision-support system for the winter roads of Bitlis, Turkey. It models 23 settlements (7 district centres with hospitals and 16 villages) and 30 roads. Given the hour's weather, it computes the risk of every road and finds the safest route from a village to the nearest hospital. It was built for CodeNight 2026.

**Architecture.** The project is one codebase with two services (Module 3):

- **Core service** (`app/`, port 8000): REST API, risk engine, routing and the web map. It has three one-way layers:
  - **API:** `main.py`, `ic_api.py`.
  - **Business logic:** `risk.py`, `rota.py`, `erisim.py`, `kapatma.py`. The algorithms are pure functions.
  - **Data access:** `depo.py` holds every SQL query, `db.py` the schema and connections, `seed.py` the import, `dogrulama.py` the import validation.
- **Agent service** (`ajan/`, port 8001): answers natural-language questions ("From Taşlıyamaç at 10:00, which hospital can an ambulance reach?"). It parses the question, calls the core's internal API as a tool and explains the answer. All numbers (risk scores, costs, routes) come from the core; the agent never computes them. Short form: *the agent understands, the engine computes, the agent explains*.
- **Weather service** (`app/hava_servisi.py`, port 8002): stands in for an external weather provider.

**Key algorithms.**

- **Risk score:** points for road type, snow, wind, altitude and ice, plus the S4 night and mud rules. The status follows from the total: 0–2 open, 3–4 risky, 5 or more closed. A road an operator closed manually always stays closed.
- **Routing:** Dijkstra with early exit. Standard vehicles use open roads only; 4x4 vehicles (ambulances) also use risky roads, at 1.5× cost. The first hospital popped from the priority queue is the nearest one. If no hospital can be reached, the answer is `ULAŞILAMAZ` (unreachable).
- **Cut-off villages (S1):** a multi-source BFS from all hospitals over the roads that are not closed. Villages it cannot reach have no way to a hospital.

**Reliability and security.**

- **Transactions:** a status change, its check and its history record are written in one `BEGIN IMMEDIATE` transaction. SQLite runs in WAL mode with one connection per thread.
- **Persistent database:** in Docker the database sits in a persistent volume, so operator changes and history survive restarts (`seed --bos-ise`).
- **Import validation:** dirty data is validated on import. Bad records are skipped and reported, and the import never crashes (S5).
- **Keys:**
  - Services authenticate each other with a shared key (`X-Servis-Anahtari`). It is generated on first start, compared in constant time and never stored in the repository.
  - An optional operator key (`OPERATOR_ANAHTARI`) protects the endpoints that change road status.
- **Agent fault tolerance:** the agent never crashes. If the weather service is down it answers with the last known weather (3.5), and every step is logged with a request id.

**Extra features.**

- **Safest departure time** (`GET /api/kalkis-saati?kaynak=K08&arac=4x4`): runs the route for all 24 hours and reports the earliest reachable hour and the cheapest one, e.g. *"Sarıçiçek, 4x4: earliest departure 06:00 (Mutki, cost 33); cheapest 07:00 (Mutki, cost 29)"*. In the route panel each hour is a button that switches the map to that hour.
- **3D terrain map** ("3D Harita" tab of the map panel, full screen at `/3d`): MapLibre GL with open elevation tiles, synced with the hour picker; roads are drawn on the mountains in their risk colour for the chosen hour, so the passes above 1800 m (altitude rule) are visible at a glance. It needs internet access; the main 2D map does not depend on it.

**Run it.**

```bash
docker compose up --build        # core :8000, agent :8001, weather :8002
# or locally:
pip install -r requirements.txt
python -m app.seed && uvicorn app.main:app --reload
python -m pytest -q              # about 400 tests; CI runs them on Python 3.10 and 3.13 on every push
```

The requirement table at the end of this file maps every requirement (1.1–3.5, S1–S5) to its file and endpoint. The rest of this README is in Turkish.

## Kurulum

Gereksinim: Python 3.10 veya üstü.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Çalıştırma

```bash
python -m app.seed               # JSON verisini kis_kalkani.db'ye aktarır
uvicorn app.main:app --reload    # http://localhost:8000
```

- Ön yüz: http://localhost:8000
- API belgesi (Swagger): http://localhost:8000/docs

Yarışma verisi `data/yerlesimler.json` (7 ilçe merkezi, 16 köy) ve `data/yollar.json` (30 yol) içe aktarılır. Bu dosyalar yoksa `data/ornek/` altındaki örnek veri kullanılır. Başka bir klasör için: `python -m app.seed --veri <klasör>`.

Harita altlığı (OpenStreetMap) internetten gelir. Gelmezse uyarı çıkar, yerleşimler ve yollar yine çizilir.

`python -m app.seed` veritabanını JSON'dan baştan kurar; elle yapılan durum değişiklikleri ve geçmiş silinir. `python -m app.seed --bos-ise` yalnızca veritabanı boşsa aktarır, doluysa dokunmaz. Docker açılışta bunu kullanır ve veritabanı kalıcı hacimde (`veritabani`) durur: yeniden başlatmada operatörün değişiklikleri ve geçmiş korunur.

İçe aktarma kayıtları önce doğrular (`app/dogrulama.py`): bozuk kayıt atlanır ve raporlanır, içe aktarma çökmez (bkz. S5).

## Erişilebilirlik

- **Erişilebilir Harita:** haritadaki bütün bilgiler metin ve düğme olarak; arama, ilçe ve hastane süzgeci.
- **Sesli okuma:** tarayıcının yerleşik Türkçe sesi; yalnızca düğmeye basınca başlar, duraklatılıp durdurulabilir. Cihazda Türkçe ses yoksa uyarı çıkar (Windows'ta Konuşma ayarları > Sesleri yönet > Ses ekle).
- **Sesli mod (görme engelliler için):** üst çubuktaki “Sesli mod” düğmesi ya da <kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>S</kbd>. Açıkken açılan ayrıntı ve rota sonucu düğmeye basılmadan okunur; sesli komut verilebilir (“yardım”, “oku”, “dur”, “rota Tatvan”, “Ahlat”, “özet”, “sesli modu kapat”). Ücretli servis yok: tarayıcının konuşma sentezi ve konuşma tanıması kullanılır (Chrome/Edge tanımayı kendi sunucularında yapar; desteklemeyen tarayıcıda yalnızca okuma çalışır).
- **Canlı güncelleme:** ekranlar 15 saniyede bir ve sekmeye dönünce yenilenir. Açık panel güncellenirken klavye odağı, yazılmakta olan form ve süren sesli okuma korunur; okunan bilgi değiştiyse kullanıcıya bildirilir.
- **Erişilebilirlik menüsü:** yüksek kontrast, %200'e kadar yazı boyutu, klavye yardımı. Tercihler yalnızca tarayıcıda saklanır.
- WCAG 2.2 AA hedeflenir; uyumluluk belgesi değildir.

## Testler

```bash
python -m pytest -q
```

Arayüz testleri (`tests/arayuz`) gerçek bir tarayıcıda çalışır ve ek paket ister; kurulu değilse atlanır:

```bash
pip install -r requirements-arayuz-test.txt
python -m playwright install chromium    # bilgisayarda Chrome ya da Edge varsa gerekmez
python -m pytest tests/arayuz -q
```

Testler geçici bir veritabanı kullanır, `kis_kalkani.db`'ye dokunmaz. `tests/test_eszamanlilik.py` aynı anda gelen okuma ve yazmaları, `tests/test_durum_atomik.py` aynı yolun aynı anda değiştirilmesini sınar.

CI (2.7): `.github/workflows/testler.yml` her push'ta ve her Pull Request'te testleri GitHub Actions üzerinde Python 3.10 ve 3.13 ile çalıştırır. Sonuçlar repodaki Actions sekmesinde görünür.

## API

Hatalar her zaman `{"hata": "..."}` biçimindedir.

| Metot | Yol | Açıklama | Hatalar |
|---|---|---|---|
| GET | `/api/yerlesimler?ilce=&sirala=rakim\|nufus&yon=asc\|desc` | Yerleşim listesi (1.2) | 400 |
| GET | `/api/yerlesimler/{id}` | Yerleşim detayı, bağlı yollar, komşular (1.6) | 404 |
| GET | `/api/yollar?durum=&tip=&hava_bolgesi=` | Yol listesi (1.3) | 400 |
| GET | `/api/yollar/{id}` | Tek yol | 404 |
| PATCH | `/api/yollar/{id}/durum` | Durum değiştir, gövde: `{"yeni_durum", "degistiren", "gerekce"}` (1.5) | 404, 400 |
| GET | `/api/yollar/{id}/gecmis` | Durum değişikliği geçmişi (1.5) | 404 |

Geçerli değerler: `durum` = `acik` / `riskli` / `kapali`, `tip` = `asfalt` / `stabilize` / `toprak`.

`PATCH` başarılı yanıtı: `{"yol": {...güncel yol}, "degisiklik": {...geçmiş kaydı}}`. Yol zaten istenen durumdaysa 400 döner, geçmişe kayıt yazılmaz.

**Operatör anahtarı.** `OPERATOR_ANAHTARI` ortam değişkeni tanımlıysa sahadaki kararı değiştiren iki uç nokta, `PATCH /api/yollar/{id}/durum` ve `POST /api/kapatmalar`, `X-Operator-Anahtari` başlığını ister; yoksa ya da yanlışsa 401 döner ve hiçbir şey yazılmaz. Okuma uç noktaları açık kalır. Arayüz anahtarı ilk yazma işleminde bir kez sorar ve yalnızca o sekmede tutar. Tanımlı değilse (yerel geliştirme, demo) yazma da açıktır. Karşılaştırma sabit sürelidir (`hmac.compare_digest`).

## Veritabanı

SQLite, WAL modunda. Her sunucu thread'i kendi bağlantısını kullanır (`app/db.py`), böylece aynı anda gelen istekler birbirinin sorgusunu bozmaz. Çekirdekteki bütün SQL tek bir veri erişim katmanındadır (`app/depo.py`): API (`main.py`, `ic_api.py`) ve iş mantığı (`risk.py`, `rota.py`, `erisim.py`, `kapatma.py`) veritabanına yalnızca bu fonksiyonlarla erişir; kullanıcı girdisi SQL'e yalnızca `?` parametresiyle girer. `/api/rota` ve ajanın kullandığı `/ic/rota` aynı `app/rota.py` `rota()` fonksiyonundan beslenir. Durum değişikliği (eski durumu okuma, kontrol, güncelleme, geçmiş kaydı) tek bir `BEGIN IMMEDIATE` işlemidir: aynı yolu aynı anda değiştiren istekler sıraya girer, geçmişteki eski → yeni zinciri bozulmaz.

| Tablo | İçerik |
|---|---|
| `yerlesimler` | Merkezler ve köyler (`tur` = `merkez` / `koy`), rakım, konum, hastane, nüfus |
| `yollar` | 30 çift yönlü yol, tip, en yüksek rakım, hava bölgesi, durum |
| `yol_durum_gecmisi` | Her durum değişikliği: kim, ne zaman, eski → yeni, gerekçe |

## Proje yapısı

Üç modül tek projedir. Ayrı klasör yalnızca Modül 3'ün iki servisi için var: çekirdek `app/`, ajan `ajan/`.

```
app/                    ÇEKİRDEK SERVİS (port 8000)
  main.py               REST API (/api/*), hata kodları, /health                  API katmanı
  ic_api.py             ajan için iç API (/ic/*, paylaşılan anahtar)              API katmanı
  servis_anahtari.py    servisler arası anahtar (401/503) ve operatör anahtarı
  risk.py               risk motoru: puanlar, durum, S4 gece ve çamur kuralları   iş mantığı
  rota.py               en yakın hastane (Dijkstra), en güvenli kalkış saati      iş mantığı
  erisim.py             S1: hastaneye ulaşamayan köyler (çok kaynaklı BFS)        iş mantığı
  kapatma.py            S1: AKOM kapatma listesini uygular                         iş mantığı
  hava.py               data/hava.json okuma, saat çözümleme                      veri
  depo.py               bütün SQL sorguları (veri erişim katmanı)                 veri
  db.py                 şema ve thread başına SQLite bağlantısı                   veri
  seed.py               JSON -> SQLite içe aktarma (--bos-ise)                    veri
  dogrulama.py          S5: içe aktarmada kirli veri denetimi                     veri
  hava_servisi.py       ayrı hava kaynağı servisi (port 8002)
  static/               ön yüz: harita, listeler, detay, saat seçici, erişilebilirlik;
                        uc-boyut.html: 3D arazi haritası (/3d)
ajan/                   AJAN SERVİSİ (port 8001): çekirdeği HTTP ile çağırır, app/ paketini kullanmaz
  main.py               POST /api/sor, /health, /api/gunluk
  akis.py               anla -> çekirdeğe sor -> açıkla
  cozumleme.py          soruyu kurallarla çözümleme
  yapay_zeka.py         isteğe bağlı yapay zekâ ile çözümleme
  cekirdek.py           çekirdeğin /ic uç noktalarını anahtarla çağıran istemci
  gerekce.py            gerekçe metni (sayılar çekirdekten)
  hava_yedegi.py        son bilinen hava önbelleği (3.5)
  gunluk.py             adım logu
  hatalar.py, ayarlar.py
data/                   yarışma verisi (yerlesimler.json, yollar.json, hava.json, S1 listesi)
data/ornek/             örnek veri (yarışma verisi yoksa kullanılır)
tests/                  API, algoritma ve servis testleri
tests/veri/s5/          S5 kirli veri dosyaları
tests/arayuz/           tarayıcı testleri (harita, erişilebilirlik, ses, canlı güncelleme)
```

Katmanlar tek yönlü bağımlıdır: API -> iş mantığı -> veri. İş mantığındaki algoritmalar (`en_yakin_hastane`, `hastaneye_ulasamayan_koyler`, puan fonksiyonları) veritabanı olmadan çalışan saf fonksiyonlardır.

## Veri notları

Yarışma verisi olduğu gibi kullanılır, hiçbir değer değiştirilmedi. Kontrolde iki tutarsızlık görüldü (organizatöre sorulmadan düzeltilmeyecek):

- **Y11** (Hizan – Yaylakonak): yolun en yüksek noktası 1.950 m, ama Yaylakonak'ın rakımı 2.050 m.
- **Y14** (Karapınar – Kuşkonağı): yol uzunluğu 12 km, iki yerleşim arası kuş uçuşu mesafe yaklaşık 17,2 km.

## Görev dağılımı (Modül 1)

| İster | Sorumlu |
|---|---|
| 1.1 Veri içe aktarma, 1.7 API ve hata kodları, 1.8 README | @silanpehlivan |
| 1.2 Yerleşim listesi, 1.3 Yol filtreleri, 1.5 Durum değiştirme ve geçmiş | @F1ratbl |
| 1.4 Harita, 1.6 Yerleşim detayı, ön yüz ekranları | @Barisik-Merve |

## S1: Fırtına uyarısı (AKOM 2027/03)

`data/S1_kapatma_listesi.json` içindeki 7 yol (Y08, Y11, Y14, Y19, Y20, Y22, Y27) sisteme aktarılır:

```bash
python -m app.kapatma        # yolları kapatır, her biri için geçmişe AKOM kaydı düşer, raporu yazar
```

- API: `POST /api/kapatmalar` (gövde: kapatma listesi JSON'u olduğu gibi) ve `GET /api/analiz/hastaneye-ulasamayan-koyler`.
- Kural: kapalı yol geçilemez, riskli yol geçilebilir, tüm ilçe merkezlerinde hastane var; hava verisi kullanılmaz.
- Komut iki kez çalışsa da geçmiş çoğalmaz; listede bilinmeyen yol varsa hiçbir yol değişmez.
- Sonuç: K03 Çatakbaşı, K04 Yaylakonak, K05 Dereboyu, K08 Sarıçiçek hastaneye ulaşamıyor; toplam nüfus **915**.

## Modül 2: Risk motoru ve rota

Senaryo günü 15 Ocak 2027. Hava verisi `data/hava.json` dosyasında: 7 ilçe × 24 saat için `kar_cm`, `ruzgar_kmh`, `sicaklik_c`.

### Haritada saat seçici (2.4)

Haritanın üstündeki saat seçici 00:00–23:00 arasındaki 24 saati sunar; sayfa 07:00 ile açılır. Saat listeden ya da ‹ › düğmeleriyle değişir, klavyeyle ve telefonda da kullanılır.

Saat seçilince ön yüz `GET /api/risk?saat=HH` ister. Harita çizgileri, ipuçları, üstteki açık / riskli / kapalı sayıları, yol listesi ve açık detay paneli bu tek yanıttan güncellenir; sayfa yenilenmez, haritanın yeri ve yakınlığı değişmez.

- **Renkler** yanıttaki nihai `durum` alanından gelir: elle kapatılan yol hiçbir saatte açık görünmez, elle riskli yol en az riskli görünür. Yol listesinin Durum süzgeci de seçili saatin nihai durumuna bakar.
- **Yol detayındaki "Risk analizi"** nihai, hesaplanan ve manuel durumu ayrı ayrı, skoru etken puanları ve hava değerleriyle yazar. Formdaki değişiklik yalnızca manuel durumu etkiler, hesaplanan durum veritabanına yazılmaz.
- **Veri alınamazsa** harita son başarılı saatte kalır, hangi saatin gösterildiği yazılır ve "Tekrar dene" düğmesi çıkar. Hızlı saat değişikliklerinde geç gelen eski yanıt yok sayılır. 15 saniyelik yenileme seçili saati korur.
- **Detay panelindeki hava durumu** (`/api/hava`) yerleşimin ilçesi ya da yolun hava bölgesi için, aynı saatte gösterilir.
- **Başka ekranlar** aynı saati `Saat.secili()` ile okur; saat değişince `document` üzerinde `saat-degisti` olayı yayılır. Hastane rotası böyle güncellenir.

### Hava verisi (2.1)

| Metot | Adres | Açıklama |
|---|---|---|
| GET | `/hava?ilce=Hizan&saat=05` | İlçe ve saat filtreleri isteğe bağlı; saat `5`, `05` ya da `05:00` yazılabilir. Aynı uç nokta `/api/hava` adresinde de var. |

Bilinmeyen ilçe ya da geçersiz saat (`24`, `5:30`) 400 döner. Gece 23:00 ve 01:00 gibi saatler aynı günün kayıtlarından okunur.

### Risk motoru (2.2)

Her yolun riski, yolun `hava_bolgesi` ilçesinin o saatteki havasıyla hesaplanır (`app/risk.py`). Puanlar toplanır:

| Etken | Koşul | Puan |
|---|---|---|
| Yol tipi | asfalt / stabilize / toprak | 0 / 1 / 2 |
| Kar | 10–29 / 30–49 / 50 cm ve üzeri | +1 / +2 / +3 |
| Rüzgâr | 40–59 / 60 km/s ve üzeri | +1 / +2 |
| Rakım | yolun en yüksek noktası 1800 m ve üzeri | +1 |
| Buzlanma | sıcaklık −10 °C ve altı | +1 |

**S4, Valilik kararı** (diğer kurallar aynen geçerli):

| Etken | Koşul | Puan |
|---|---|---|
| Gece | 22:00–06:00 (22:00 dahil, 06:00 hariç) ve yolun en yüksek noktası 1800 m ve üzeri | +1 |
| Çamur | toprak yolda sıcaklık 0 °C'nin üzerinde | +1 |

Karar varsayılan olarak yürürlüktedir; `etkenler` dökümünde `gece` ve `camur` olarak görünür. `VALILIK_KURALLARI=0` ortam değişkeni bu iki kuralı kapatır. Organizatörün Modül 2 örnekleri karardan önceki kurallarla hesaplandığı için testleri bu ayarla doğrulanır. S4 sorguları `tests/test_s4_valilik.py` dosyasında: K15 05:00 ULAŞILAMAZ; K15 06:00 GUR, 19,5, Y29 + Y28; K10 01:00 AHL, 30, Y24 + Y23; K12 23:00 ADC, 25, Y26 + Y25; Y22 12:00 skor 5, kapalı.

Skor 0–2 açık, 3–4 riskli, 5 ve üzeri kapalı. Manuel durum `yollar.durum` sütunundan gelir: elle kapalı yapılan yol hava ne olursa olsun kapalı, elle riskli işaretlenen yol en az riskli sayılır.

| Metot | Adres | Açıklama |
|---|---|---|
| GET | `/api/risk?saat=07` | Tüm yollar: skor, etken dökümü, hava, hesaplanan durum, manuel durum ve son `durum`. `&durum=riskli` ile süzülebilir. |
| GET | `/api/risk/{yol_id}?saat=07` | Tek yol. Olmayan yol 404, geçersiz saat 400. |

Rota (2.3) için `app.risk.yol_durumlari(conn, saat)` her yolun o saatteki son durumunu `{yol_id: durum}` olarak verir.

`data/ornek_testler.json` içindeki 5 yol sonucu `tests/test_risk.py` ile doğrulanıyor (Y01 07:00 açık 2, Y09 12:00 riskli 3, Y14 07:00 riskli 3, Y26 01:00 riskli 4, Y29 03:00 kapalı 6). Örnekler `yollar.json`'daki ilk durumlara göre hesaplanır. S1 kapatma listesi içe aktarılmış bir veritabanında Y14 elle kapatıldığı için kapalı görünür.

### Rota (2.3)

Bir yerleşimden en yakın hastaneye rota (`app/rota.py`). Yolların o saatteki durumu risk motorundan gelir.

- Standart araç yalnızca açık yolları, 4x4 (ambulans) açık ve riskli yolları kullanır. Kapalı yol hiçbir araca açık değildir.
- Maliyet yol uzunluklarının toplamıdır; riskli yolda uzunluk ×1,5 sayılır.
- En yakın hastane, maliyeti en düşük olandır (Dijkstra). Hiçbir hastaneye yol yoksa `sonuc` = `ULAŞILAMAZ`.

| Metot | Adres | Açıklama |
|---|---|---|
| GET | `/api/rota?kaynak=K06&arac=4x4&saat=07` | `sonuc` (`ULAŞILDI` / `ULAŞILAMAZ`), `hedef`, `maliyet`, `yollar` (sırayla yol id'leri) ve `adimlar` (her yolun yönü, durumu, maliyeti). `arac` = `standart` (varsayılan) / `4x4`. Olmayan yerleşim 404; geçersiz saat ya da araç 400. `ULAŞILAMAZ` bir hata değil, cevaptır: 200 döner. |

`data/ornek_testler.json` içindeki 2 rota sorgusu `tests/test_rota.py` ile doğrulanıyor (K06 4x4 07:00 → MUT, 17, Y18 + Y17; K09 standart 07:00 → TAT, 9, Y21). Aynı dosyada küçük, elle kurulmuş bir harita üzerinde rota birim testleri var (2.5).

### Hastane Rotası ekranı

Sol paneldeki **Hastane Rotası** sekmesinde başlangıç yerleşimi ve araç tipi seçilir; saat, haritanın üstündeki seçiciden gelir. Sonucu `/api/rota` hesaplar, ön yüz yol aramaz.

- **Gerçek mesafe** adımların `uzunluk_km` toplamıdır. **Ağırlıklı maliyet** API'nin `maliyet` alanıdır; riskli yolu 1,5 katı saydığı için kilometre değildir.
- **Haritada** rota, yolların altına çizilen mavi bir banttır; risk renkleri ve desenleri üstünde görünür. Başlangıç ve hastane halkayla, adımlar sıra numarasıyla işaretlenir.
- **Yeniden hesaplama:** saat ya da bir yolun durumu değişince rota "güncel değil" diye işaretlenir ve kendiliğinden yenilenir. Yanıt gelmezse uyarı ve "Tekrar dene" kalır.
- **Erişilebilirlik:** aynı rota Erişilebilir Harita'da metin olarak durur ve düğmeyle sesli okunur.
- Aynı sekmedeki **Hastaneye ulaşamayan köyler** S1 raporudur (`/api/analiz/hastaneye-ulasamayan-koyler`): yalnızca elle kapatılan yollara bakar, saate ve havaya bağlı değildir.

## Modül 3: Karar ajanı ve servisler

İki ayrı servis var. Ajan, çekirdeğin koduna ya da veritabanına erişmez; çekirdeği yalnızca HTTP üzerinden, paylaşılan anahtarla çağırır. Maliyet, skor ve durumları çekirdek hesaplar.

| Servis | Kod | Port | İçerik |
|---|---|---|---|
| Çekirdek | `app/` | 8000 | Veri + risk + rota; arayüz ve `/api/*` aynen; ajan için `/ic/*` |
| Ajan | `ajan/` | 8001 | `POST /api/sor`: doğal dildeki soru → gerekçeli JSON |
| Hava | `app/hava_servisi.py` | 8002 | Hava kaynağı: `GET /hava?saat=` (gerçekte dış kaynak; ajan havayı buradan alır) |

### Tek komutla çalıştırma (3.4)

Gereksinim: Docker ve Docker Compose v2.

```bash
docker compose up --build
```

- Arayüz: http://localhost:8000, çekirdek API belgesi: http://localhost:8000/docs
- Ajan: http://localhost:8001/docs (`POST /api/sor`)
- Her serviste `GET /health`: http://localhost:8000/health, http://localhost:8001/health, http://localhost:8002/health

İlk açılışta `anahtar` servisi rastgele bir servis anahtarı üretip paylaşılan bir Docker hacmine yazar ve kapanır; çekirdek, hava ve ajan anahtarı oradan okur. Anahtar repoda ya da imajda yoktur. Kendi anahtarınızı vermek ya da yapay zeka anahtarı eklemek için `.env.example` dosyasını `.env` olarak kopyalayıp doldurun (`.env` repoya girmez). Çekirdek her açılışta JSON verisini veritabanına baştan aktarır.

```bash
docker compose logs -f ajan     # ajanın adım logu (her satır bir JSON)
docker compose stop hava        # hava kaynağı kesintisi (3.5 denemesi); geri açmak için: docker compose start hava
docker compose down -v          # kapat ve anahtar hacmini sil
```

Ajan açılışta 24 saatin havasını hava servisinden bir kez alıp önbelleğe yazar. Bu yüzden hava servisi ajana hiç soru sorulmadan durdurulsa da cevap `"hava_verisi": "son bilinen (10:00 verisi)"` ile gelir (3.5). Hava servisi açılışta da hiç cevap vermediyse ajan açıklamalı 503 döner ve çalışmaya devam eder.

İmajlar root olmadan çalışır. Ajan imajında yalnızca `ajan/` klasörü vardır: çekirdeğin kodu ve verisi o imajda yoktur. CI'daki `docker compose` işi her push'ta servisleri kurar, `/health` uç noktalarını, anahtarsız isteğin 401 aldığını, ajanın çekirdeği anahtarla çağırabildiğini ve hava servisi durunca ajanın çökmediğini dener.

### Servisler arası kimlik doğrulama (3.1)

Ajan çekirdeğin iç API'sini çağırırken anahtarı `X-Servis-Anahtari` başlığında gönderir. Anahtar repoda yoktur; iki servis de onu `SERVIS_ANAHTARI` (ya da dosyadan okumak için `SERVIS_ANAHTARI_DOSYASI`) ortam değişkeninden okur. Başlık yoksa ya da yanlışsa çekirdek 401 döner; çekirdekte anahtar tanımlı değilse iç API kapalıdır (503). Tarayıcı arayüzünün kullandığı `/api/*` anahtar istemez.

| Metot | Adres | Açıklama |
|---|---|---|
| GET | `/ic/yerlesimler` | Yerleşimler (ajan sorudaki yer adını buradan çözer) |
| GET | `/ic/hava?saat=10` | O saatin hava kayıtları |
| POST | `/ic/risk` | Gövde `{"saat": "10", "hava": [...]?, "yollar": ["Y17"]?}`: yolların skoru, etkenleri, durumu |
| POST | `/ic/rota` | Gövde `{"kaynak": "K06", "arac": "4x4", "saat": "10", "hava": [...]?}`: `/api/rota` ile aynı cevap |

Gövdede `hava` (her ilçe için `kar_cm`, `ruzgar_kmh`, `sicaklik_c`) verilirse risk ve rota o kayıtlarla hesaplanır; hava kaynağına ulaşılamadığında ajan son bilinen havayı böyle kullanır (3.5). Verilmezse `data/hava.json` kullanılır.

### Yerelde iki servisi çalıştırma

```bash
export SERVIS_ANAHTARI=$(python -c "import secrets; print(secrets.token_hex(32))")
python -m app.seed
uvicorn app.main:app --port 8000                                  # 1. terminal
CEKIRDEK_URL=http://localhost:8000 uvicorn ajan.main:app --port 8001   # 2. terminal (aynı SERVIS_ANAHTARI ile)
curl -X POST localhost:8001/api/sor -H "Content-Type: application/json" \
  -d '{"soru": "Saat 10:00\u0027da Taşlıyamaç\u0027tan ambulans çıkarsa hangi hastaneye gider, hangi yoldan?"}'
```

Swagger: çekirdek http://localhost:8000/docs (iç API için sağ üstteki **Authorize** ile anahtar girilir), ajan http://localhost:8001/docs.

### Ajan servisi

| Metot | Adres | Açıklama |
|---|---|---|
| POST | `/api/sor` | `{"soru": "..."}` → `soru`, `cevap`, `rota`, `gerekce`, `hava_verisi`. Cevap başlığında `X-Istek-Id`. |
| GET | `/api/gunluk/{istek_id}` | O isteğin adım adım logu |
| GET | `/health` | Ajan ayakta mı, çekirdeğe ulaşıyor mu (çekirdek kapalıyken de 200) |

Ajan hiçbir hatada çökmez; hatalar `{"hata": "...", "istek_id": "..."}` döner: anlaşılmayan soru 400, çekirdeğe ulaşılamazsa 503, anahtar reddedilirse 502.

Ajanın kodu: `ajan/cekirdek.py` çekirdek istemcisi (anahtarı ekler, her çağrıyı loglar), `ajan/akis.py` akış (3.2), `ajan/cozumleme.py` kural tabanlı soru çözümleyici, `ajan/yapay_zeka.py` isteğe bağlı yapay zeka çözümleyici, `ajan/gerekce.py` gerekçe metni (3.3), `ajan/hava_yedegi.py` son bilinen hava (3.5), `ajan/gunluk.py` adım logu (3.4).

### Soru sorma (3.2)

Ajan anlar, motor hesaplar, ajan açıklar (`ajan/akis.py`):

1. **Çözümleme:** sorudan kaynak yerleşim, saat ve araç tipi çıkarılır. Örnek: "Saat 10:00'da Taşlıyamaç'tan ambulans çıkarsa…" → `K06`, `10`, `4x4`.
2. **Araç çağrıları:** çekirdeğe sırayla `yerlesimler`, `hava`, `rota` (`POST /ic/rota`) ve `riskler` (`POST /ic/risk`) çağrıları yapılır. Her çağrı anahtarla gider ve loglanır.
3. **Cevap:** hedef, maliyet, yollar ve skorlar olduğu gibi çekirdekten alınır, ajan sayı üretmez. Gerekçe `ajan/gerekce.py` (3.3) ile yazılır. O fonksiyon boş dönerse rotadaki her yol ve kaynaktan çıkıp araca kapalı olan yollar, çekirdeğin skor ve etkenleriyle yazılır.

```bash
curl -X POST localhost:8001/api/sor -H "Content-Type: application/json" \
  -d '{"soru": "Saat 10:00\u0027da Taşlıyamaç\u0027tan ambulans çıkarsa hangi hastaneye gider, hangi yoldan?"}'
```

```json
{
  "soru": "Saat 10:00'da Taşlıyamaç'tan ambulans çıkarsa hangi hastaneye gider, hangi yoldan?",
  "cevap": "Mutki, 17 birim maliyetle ulaşılır.",
  "rota": ["Y18", "Y17"],
  "gerekce": ["Y18 açık (skor 2: yol tipi stabilize +1, kar 24 cm +1); rotada 10 km, maliyet 10.", "Y17 açık (skor 1: kar 24 cm +1); rotada 7 km, maliyet 7."],
  "hava_verisi": "güncel",
  "sonuc": "ULAŞILDI", "hedef": "MUT", "hedef_ad": "Mutki", "maliyet": 17.0,
  "sorgu": {"kaynak": "K06", "kaynak_ad": "Taşlıyamaç", "saat": "10:00", "arac": "4x4", "cozumleme": "kural", "varsayimlar": []}
}
```

- **Çözümleme yolları:**
  - `ANTHROPIC_API_KEY` tanımlıysa soru Claude ile çözümlenir (`ajan/yapay_zeka.py`, varsayılan model `claude-opus-5-5`, `YZ_MODELI` ile değişir). Model yalnızca listedeki bir yer id'sini, saati ve aracı seçer. Seçimi ajan denetler.
  - Anahtar yoksa ya da yapay zeka çağrısı başarısız olursa, reddedilirse veya geçersiz bir seçim dönerse ajan kural tabanlı çözümleyiciyle çalışır (`ajan/cozumleme.py`). Hangi yolun kullanıldığı cevaptaki `sorgu.cozumleme` alanında yazar.
- **Kural tabanlı çözümleyicinin anladıkları:**
  - **Yer:** yerleşim adı ya da `K06` gibi bir id. Türkçe harf ve büyük/küçük harf farkı önemsizdir. Soruda birden çok yer geçiyorsa "-dan/-den" ekli olan kaynak sayılır.
  - **Saat:** `10:00`, `10.00`, "saat 10", "10'da", "akşam 8" (20), "gece yarısı" (0), "öğlen" (12).
  - **Araç:** ambulans, 4x4, dört çeker, arazi aracı, cip → `4x4`; araba, otomobil, standart → `standart`. Araç belirtilmezse standart sayılır ve bu, `sorgu.varsayimlar` içinde yazar.
- **Anlaşılmayan soru 400 döner ve ajan çökmez:** bilinmeyen yer, saat yok, `07:30` gibi dakikalı saat (veri saatlik), iki kaynak adayı, hem ambulans hem araba. Hata metni neyin eksik olduğunu söyler.
- **Hiçbir hastaneye yol yoksa** cevap yine 200 döner: `sonuc` = `ULAŞILAMAZ` olur ve gerekçede kaynaktan çıkan yolların neden kapalı olduğu yazar.

### Adım logu (3.4)

Ajanın her adımı stdout'a tek satır JSON olarak yazılır ve `GET /api/gunluk/{istek_id}` ile de okunur: soru alındı, her araç çağrısı (araç, HTTP kodu, süre), cevap ya da hata. Anahtar loga yazılmaz.

```json
{"zaman": "2027-01-15T07:00:00.120+00:00", "servis": "ajan", "istek_id": "3f2a9c1b", "adim": "arac_cagrisi", "sure_ms": 12.4, "arac": "rota", "metot": "POST", "url": "http://cekirdek:8000/ic/rota", "durum_kodu": 200, "cagri_ms": 8.1}
```

## Ek geliştirmeler

### En güvenli kalkış saati

`GET /api/kalkis-saati?kaynak=K08&arac=4x4&baslangic=00` aynı başlangıç ve araç için 24 saatin hepsinde rotayı hesaplar (`app/rota.py` `kalkis_saatleri()`). Yeni bir hesap yoktur; sayılar risk motorundan (2.2) ve Dijkstra'dan (2.3) gelir, burada yalnızca 24 sonuç karşılaştırılır.

- `en_erken`: `baslangic` saatinden (dahil) itibaren ulaşılabilen ilk saat.
- `en_ucuz`: gün içinde maliyeti en düşük saat; eşitlikte erken olan.
- `oneri`: tek cümlelik özet. Örnek: *"Sarıçiçek, 4x4 ambulans: en erken kalkış saati 06:00 (Mutki, maliyet 33). En ucuz saat 07:00 (Mutki, maliyet 29)."* Bu sonuç S6 görevinin cevaplarıyla aynıdır.
- `saatler`: 24 saatin sonucu, hedefi, maliyeti ve yolları.

Hastane Rotası ekranında rota hesaplanınca altında "En güvenli kalkış saati" kutusu çıkar: öneri cümlesi ve 24 saatlik şerit. Ulaşım olmayan saatler ✕ ile işaretlidir (renk tek başına bilgi taşımaz), önerilen saatler çerçevelidir. Bir saate tıklanınca harita ve rota o saate geçer. Test: `tests/test_kalkis_saati.py`.

### 3D arazi haritası

Ana ekranda harita panelinin **3D Harita** sekmesindedir; varsayılan görünüm internetsiz de çalışan "Görsel Harita"dır (2D, Leaflet), seçim tarayıcıda hatırlanır. 3D sayfa, sekme ilk açılınca yüklenir. 3D görünüm üstteki saat seçiciyle eşlenir, bir yolun durumu elle değişince de güncellenir. Tam ekran için `/3d` adresi kullanılabilir. Bitlis MapLibre GL ile üç boyutlu gösterilir. Yükseklik verisi açık kaynaktır (Mapzen Terrain Tiles, AWS Open Data) ve API anahtarı gerektirmez. Dağlar 2,2 kat abartılır, rölyef gölgesi eklenir. Yollar seçilen saatteki risk durumuna göre renklendirilir (`/api/risk`); 1800 m üstündeki geçitler, yani rakım kuralının +1 verdiği yollar, tek bakışta görünür. Yola ya da yerleşime tıklayınca durum, skor ve rakım çıkar.

3D görünüm internet ister; kütüphane ya da yükseklik verisi gelmezse uyarı gösterir. Hastane rotası 2D haritada çizilir: "Haritada göster" düğmesi Görsel Harita'ya geçer. 2D harita 3D'ye bağlı değildir, internetsiz de çalışır.

### Isı haritası

3D haritada köy noktaları, seçilen saatte 4x4 ile en yakın hastaneye maliyetine göre renklenir: yeşil ≤15, sarı ≤30, turuncu ≤45, kırmızı 45+, gri ✕ ulaşılamaz. Hangi köyün o saatte tehlikede olduğu tek bakışta görülür; saat değişince renkler de değişir. Veri `GET /api/erisim-haritasi?saat=05&arac=4x4` (`app/rota.py` `erisim_haritasi()`: her yerleşim için Dijkstra rotası). Test: `tests/test_isi_haritasi.py`.

## S5: Kirli veri

İçe aktarma kayıtları veritabanına yazmadan önce `app/dogrulama.py` `dogrula()` ile denetler. Bozuk kayıt atlanır ve raporlanır; sağlam kayıtlar aktarılır, sistem çökmez.

| Seviye | Anlamı | Denetimler |
|---|---|---|
| `hata` | Kayıt aktarılmadı | tekrar eden id, eksik alan, sayı olmayan ya da negatif rakım/nüfus, geçersiz tip/durum, sıfır ya da negatif uzunluk, başlangıç = bitiş, olmayan yerleşime bağlanan yol |
| `uyari` | Kayıt aktarıldı, şüpheli | yolun en yüksek noktası uçtaki yerleşimden alçak; yol iki ucu arasındaki kuş uçuşu mesafeden kısa |
| `atlandi` | Kayıt sağlam, bağlı olduğu yerleşim reddedildi | |

```bash
python -m app.seed --veri tests/veri/s5 --db /tmp/s5.db
# 19 yerleşim, 20 yol aktarıldı.
# Doğrulama: 14 kayıtta sorun (K06, K07, K09, K12, K14, Y03, Y05, Y10, Y11, Y14, Y18, Y21, Y24, Y29)
```

Yarışma verisinde (`data/`) her kayıt aktarılır; yalnızca "Veri notları"ndaki Y11 ve Y14 uyarı olarak raporlanır. Testler: `tests/test_s5_kirli_veri.py`.

## Arayüz: tema ve görünüm

- **Tema:** Üst paneldeki "Tema" grubunda Açık, Koyu ve Sistem (işletim sisteminin tercihi) seçenekleri var. Seçim tarayıcıda saklanır (`localStorage`, `kis-kalkani-tema`).
  - Tema yalnızca renkleri değiştirir: seçili saat, hesaplanan rota ve haritanın konumu korunur.
  - Yüksek kontrast modu açıkken onun renkleri geçerlidir.
  - Koyu temada yol renkleri daha açık tonlarla çizilir; çizgi desenleri aynı kalır (açık düz, riskli kesikli, kapalı noktalı).
- **Özet kartları:** Hiçbir değer sabit yazılmaz; saat değişince kartlar güncellenir.
  - Toplam yerleşim ve hastane: `GET /api/yerlesimler`.
  - Seçili saatteki yol sayıları (açık, riskli, kapalı): `GET /api/risk?saat=`.
  - S1 kartı, hastaneye ulaşamayan köy ve nüfus: `GET /api/analiz/hastaneye-ulasamayan-koyler`. Bu rapor saatten bağımsızdır ve kartta bu yazılıdır.
- **Tam ekran harita:** "Tam ekran" düğmesi haritayı, saat seçiciyi, göstergeyi ve detay panelini ekranı kaplayacak biçimde açar; Esc ile çıkılır.
- **Hesaplanan rota:** Haritada daha belirgin bir bantla gösterilir.
- **Isı haritası katmanları (Leaflet.heat):** Haritanın üstündeki "Katman" seçicisinden açılır; "Yol durumları" seçilince kapanır.
  - Risk ısı haritası: yollar boyunca örnek noktalar, `GET /api/risk?saat=` skorlarıyla ağırlıklı.
  - Kar, sıcaklık, rüzgâr: `GET /api/hava?saat=`. İlçe başına tek ölçüm olduğu için yalnızca ilçe merkezinde gösterilir ve "tahmini görselleştirme" olarak etiketlenir.
  - Saat değişince güncellenir; haritanın altında gerçek değerler ve birimler yazar. Yollar, yerleşimler ve rota görünür kalır.
- **Testler:** `tests/arayuz/test_tema.py`.

## İster tablosu

Her isterin kodda nerede olduğu. Üç modül tek projedir; modüller ayrı klasörlere bölünmedi. Ayrı klasör yalnızca Modül 3'teki iki servis için var: çekirdek servis `app/`, ajan servisi `ajan/`. Uç noktalar çekirdekte (port 8000) çalışır; `/api/sor` ve `/api/gunluk` ajandadır (port 8001). Durum sütunu bu tablonun yazıldığı andaki `dev` dalına göredir.

### Modül 1

| # | İster | Dosya / uç nokta | Durum |
|---|---|---|---|
| 1.1 | JSON verisi içe aktarılır, veritabanına yazılır | `app/seed.py` `aktar()` (`python -m app.seed`, açılışta `--bos-ise`); kayıtlar önce `app/dogrulama.py` ile denetlenir; sorgular `app/depo.py`; şema `app/db.py` `SCHEMA`; veri `data/yerlesimler.json`, `data/yollar.json`; SQLite dosyası `kis_kalkani.db` | Tamam |
| 1.2 | Yerleşim listesi: ilçe filtresi, rakım ve nüfus sıralaması | `GET /api/yerlesimler?ilce=Hizan&sirala=rakim&yon=desc` (`app/main.py` `yerlesim_listesi`; `sirala` `rakim` ya da `nufus`) | Tamam |
| 1.3 | Yol listesi: durum, tip ve hava bölgesi filtresi | `GET /api/yollar?durum=riskli&tip=toprak&hava_bolgesi=Hizan` (`yol_listesi`) | Tamam |
| 1.4 | Harita, yollar duruma göre renkli | Arayüz `GET /`; `app/static/harita.js` (`yerlesimleriCiz`, `yollariCiz`): açık yeşil, riskli turuncu, kapalı kırmızı | Tamam |
| 1.5 | Durum elle değişir, her değişiklik geçmişe yazılır | `PATCH /api/yollar/{yol_id}/durum` (`yol_durumu_degistir` -> `app/depo.py` `durum_degistir`; okuma, yazma ve geçmiş kaydı `BEGIN IMMEDIATE` ile tek işlemde; `OPERATOR_ANAHTARI` tanımlıysa `X-Operator-Anahtari` ister); `GET /api/yollar/{yol_id}/gecmis` (`yol_gecmisi`); tablo `yol_durum_gecmisi` (kim, ne zaman, eski, yeni, gerekçe); arayüzde `app/static/detay.js` `durumFormu` | Tamam |
| 1.6 | Yerleşim detayı: bağlı yollar ve komşular | `GET /api/yerlesimler/{yerlesim_id}` (`yerlesim_detayi`); arayüzde `app/static/detay.js` | Tamam |
| 1.7 | REST API, anlamlı hata kodları | `app/main.py`: olmayan yol ya da yerleşim 404, geçersiz durum 400, gövde `{"hata": ...}`; Swagger `/docs`; testler `tests/test_api.py`, `tests/test_swagger.py` | Tamam |
| 1.8 | README | Bu dosya: Kurulum, Çalıştırma ve Testler bölümleri | Tamam |

### Modül 2

| # | İster | Dosya / uç nokta | Durum |
|---|---|---|---|
| 2.1 | `hava.json` bir uç noktadan sunulur | `GET /hava?ilce=Hizan&saat=05` (aynısı `GET /api/hava`); `app/hava.py` `hava_listesi`; veri `data/hava.json` | Tamam |
| 2.2 | Risk motoru, manuel durum kuralları, 5 örnek | `app/risk.py` (`risk_skoru`, `skordan_durum`, `son_durum`, `tum_yollarin_riski`); `GET /api/risk?saat=07`, `GET /api/risk/{yol_id}?saat=07`; 5 örnek `tests/test_risk.py` | Tamam |
| 2.3 | Rota: en yakın hastane, maliyet, yollar ya da ULAŞILAMAZ | `app/rota.py` (`en_yakin_hastane`: Dijkstra, `rota`); `GET /api/rota?kaynak=K06&arac=4x4&saat=07`; 2 örnek `tests/test_rota.py` | Tamam |
| 2.4 | Haritada saat seçici | `app/static/saat.js` (`saat-degisti` olayı) → `app/static/uygulama.js` `yollariYenile` → `GET /api/risk?saat=HH` → `app/static/harita.js` `yollariCiz`; test `tests/arayuz/test_saat_secici.py` | Tamam |
| 2.5 | Testler: risk için en az 3, rota için en az 2 | `tests/test_risk.py` (51 test), `tests/test_rota.py` (18 test); `python -m pytest -q` | Tamam |
| 2.6 | Git: `main` + `dev` + feature dalları, PR ile birleştirme | Dallar `main`, `dev`, `feature/*`; işler PR ile `dev`'e, `dev` PR ile `main`'e birleşir (#29, #30, #41) | Tamam |
| 2.7 | CI: her push'ta testler çalışır | `.github/workflows/testler.yml`: her push ve PR'da `pytest` (Python 3.10 ve 3.13) ve `docker` işi | Tamam |

### Modül 3

| # | İster | Dosya / uç nokta | Durum |
|---|---|---|---|
| 3.1 | İki ayrı servis, paylaşılan anahtarla kimlik doğrulama | Çekirdek `app/` (port 8000), ajan `ajan/` (port 8001); anahtar kontrolü `app/servis_anahtari.py` `servis_anahtari_dogrula` (başlık `X-Servis-Anahtari`, yoksa ya da yanlışsa 401); iç API `app/ic_api.py`: `GET /ic/yerlesimler`, `GET /ic/hava`, `POST /ic/risk`, `POST /ic/rota`; ajanın istemcisi `ajan/cekirdek.py`; test `tests/test_ic_api.py` | Tamam |
| 3.2 | Ajan soruyu çözümler, çekirdeği araç olarak çağırır, JSON döner | Ajanda `POST /api/sor` (`ajan/main.py` `sor`); akış `ajan/akis.py` `cevapla`; kural tabanlı çözümleyici `ajan/cozumleme.py` `coz`, `ANTHROPIC_API_KEY` varsa yapay zekâ ile çözümleme `ajan/yapay_zeka.py` `yz_ile_coz`; çekirdek araçları `ajan/cekirdek.py` (`yerlesimler`, `hava`, `rota`, `riskler`); cevapta `soru`, `cevap`, `rota`, `gerekce`, `hava_verisi`; test `tests/test_ajan_akis.py` | Tamam |
| 3.3 | Sayıları yapay zeka uydurmaz | Maliyet, skor ve durum yalnızca çekirdekte hesaplanır (`app/risk.py`, `app/rota.py`) ve ajana `POST /ic/risk`, `POST /ic/rota` ile gelir; `ajan/` çekirdeğin kodunu içe aktarmaz (`tests/test_ajan_servisi.py` `test_ajan_cekirdegin_kodunu_kullanmaz`). Gerekçe `ajan/gerekce.py` `gerekce_yaz`: sayılar çekirdeğin cevabından olduğu gibi alınır, akış şablon gerekçeyi kullanır; isteğe bağlı yapay zekâ metni `gerekce_dogrula` ile denetlenir, tek uyuşmazlıkta şablona dönülür; test `tests/test_gerekce.py` | Tamam |
| 3.4 | `docker compose up`, her serviste `/health`, adım logu | `docker-compose.yml` (anahtar, cekirdek, hava, ajan; veritabanı kalıcı `veritabani` hacminde), `Dockerfile`, `ajan/Dockerfile`; `GET /health`: `app/main.py`, `ajan/main.py`, `app/hava_servisi.py`; adım logu `ajan/gunluk.py` `AdimGunlugu.adim`, `GET /api/gunluk/{istek_id}`; CI `docker` işi | Tamam |
| 3.5 | Hava alınamazsa ajan çökmez, son bilinen veriyle cevap verir | `ajan/hava_yedegi.py` `hava_al` ve `HavaOnbellegi`: her başarılı alım saklanır; ajan açılışta 24 saatin havasını önbelleğe alır (`onbellegi_doldur`, `ajan/main.py` `havayi_onceden_al`), böylece hava kaynağı ilk sorudan önce kesilse de son bilinen veri hazırdır; hava kaynağına ulaşılamazsa son bilinen kayıtlarla cevap verilir ve `hava_verisi` "son bilinen (10:00 verisi)" olur; kaynağa açılışta da hiç ulaşılamadıysa açıklamalı 503 döner, ajan çalışmaya devam eder. Risk ve rotayı çekirdek bu kayıtlarla `POST /ic/risk` ve `POST /ic/rota` üzerinden hesaplar. Logda `hava_kesintisi`, `son_bilinen_hava_kullanildi`, `hava_yedegi_yok`; denemek için `docker compose stop hava`; test `tests/test_hava_yedegi.py`, `tests/test_hava_on_yukleme.py`; CI `docker` işi | Tamam |

### Sürpriz görevler

| # | Görev | Dosya / uç nokta | Durum |
|---|---|---|---|
| S1 | Fırtına uyarısı: kapanışlar ve hastaneye ulaşamayan köyler | `data/S1_kapatma_listesi.json`; `app/kapatma.py` `kapatmalari_uygula` (`python -m app.kapatma`), `POST /api/kapatmalar`; `app/erisim.py` `hastaneye_ulasamayan_koyler` (BFS), `GET /api/analiz/hastaneye-ulasamayan-koyler`; arayüz `app/static/s1.js`; test `tests/test_s1_kapatma.py`. Sonuç: K03, K04, K05, K08, toplam nüfus 915 | Tamam |
| S2 | Kâğıt görevi | Cihazsız, kâğıt üzerinde yapıldı | Repoda karşılığı yok |
| S3 | Hata avı | Cevaplar ve düzeltilmiş kod panodaki formda; aynı kurallar `app/risk.py` içinde (`kar_puani`, `rakim_puani`, `buzlanma_puani`) | Repoda ayrı dosya yok |
| S4 | Valilik kararı: gece ve çamur kuralı | `app/risk.py` (`gece_saati_mi`, `gece_puani`, `camur_puani`; `etkenler` içinde `gece` ve `camur`); varsayılan açık, `VALILIK_KURALLARI=0` kapatır; 5 sorgu `tests/test_s4_valilik.py` | Tamam |
| S5 | Kirli veri: içe aktarma çökmez, bozuk kayıtları raporlar | `app/dogrulama.py` `dogrula()`, `app/seed.py` `aktar()` (`python -m app.seed --veri tests/veri/s5`); veri `tests/veri/s5/`; test `tests/test_s5_kirli_veri.py`. S5 dosyalarında 14 sorunlu kayıt raporlanır, sistem çökmez | Tamam |
| K1 | Kâğıt kontrolü | Cihazsız, kâğıt üzerinde yapıldı | Repoda karşılığı yok |
| S6 | Son çağrı: K08'den 4x4 ile 05:00, 06:00, 07:00 rotaları | `GET /api/kalkis-saati?kaynak=K08&arac=4x4` aynı üç saati verir: 05:00 ULAŞILAMAZ, 06:00 Mutki 33 (Y20), 07:00 Mutki 29 (Y19, Y18, Y17); test `tests/test_kalkis_saati.py` | Tamam |

### Ek geliştirmeler

| # | İster | Dosya / uç nokta | Durum |
|---|---|---|---|
| E1 | En güvenli kalkış saati | `GET /api/kalkis-saati`, `app/rota.py` `kalkis_saatleri()`, Hastane Rotası ekranında 24 saatlik şerit (`app/static/rota.js`) | Tamam |
| E2 | 3D arazi haritası | Ana ekranda harita panelinin "3D Harita" sekmesi (`app/static/index.html` `#uc-harita`, saat eşlemesi `app/static/erisim.js`); tam ekran `/3d`, `app/static/uc-boyut.html` (MapLibre GL, açık yükseklik verisi) | Tamam |
| E3 | Isı haritası: köyler hastaneye maliyetine göre renkli | `GET /api/erisim-haritasi`, `app/rota.py` `erisim_haritasi()`; 3D haritada `app/static/uc-boyut.html` `isiHaritasi()` | Tamam |
