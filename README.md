# Algoritmik Kaos · Kış Kalkanı

Bitlis'in köylerini ve yollarını tanıyan, havaya göre yolların riskini hesaplayan ve bir köyden en yakın hastaneye güvenli rotayı bulan karar destek sistemi. CodeNight 2026 için geliştirildi.

**Teknoloji:** Python, FastAPI, SQLite, Leaflet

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

`python -m app.seed` her çalıştığında veritabanını JSON'dan baştan kurar; elle yapılan durum değişiklikleri ve geçmiş silinir.

## Erişilebilirlik

- **Erişilebilir Harita:** haritadaki bütün bilgiler metin ve düğme olarak; arama, ilçe ve hastane süzgeci.
- **Sesli okuma:** tarayıcının yerleşik Türkçe sesi; yalnızca düğmeye basınca başlar, duraklatılıp durdurulabilir. Cihazda Türkçe ses yoksa uyarı çıkar (Windows'ta Konuşma ayarları > Sesleri yönet > Ses ekle).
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

## Canlı demo (Render)

İnternetten açılan demo, Render'da ücretsiz bir web servisi (Web Service, Python 3, Free) olarak çalışır.

- **Build command:** `pip install -r requirements.txt`
- **Start command:** `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`

| Ortam değişkeni | Değer | Neden |
|---|---|---|
| `KK_DEMO` | `1` | Demo modu (`app/demo.py`) |
| `KK_DB` | `/tmp/kis_kalkani_demo.db` | Ayrı demo veritabanı; adında `demo` geçmeli |
| `PYTHON_VERSION` | `3.13.18` | CI'ın sınadığı sürüm; Render'ın varsayılanı 3.14 |
| `WEB_CONCURRENCY` | `1` | Demo veritabanını tek süreç kurar |

Demo modunda:

- Demo veritabanı her açılışta silinir, yarışma verisi ve S1 kapatma listesiyle yeniden kurulur. Sonuç `python -m app.seed` ve `python -m app.kapatma` ile aynıdır. Gerçek `kis_kalkani.db` repoda yoktur, demoya yüklenmez.
- API salt okunurdur: veriyi değiştiren istekler (PATCH, POST, PUT, DELETE) 403 döner. Manuel durum değiştirme yalnızca yerel kurulumda çalışır.
- Render her serviste `RENDER=true` verir. `KK_DEMO` unutulsa da demo modu açılır; yazılabilir bir sunucu için `KK_DEMO=0` gerekir.

Ücretsiz servis 15 dakika istek almazsa uyur; sonraki ilk açılış yaklaşık bir dakika sürer.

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

## Veritabanı

SQLite, WAL modunda. Her sunucu thread'i kendi bağlantısını kullanır (`app/db.py`), böylece aynı anda gelen istekler birbirinin sorgusunu bozmaz. Durum değişikliği (eski durumu okuma, kontrol, güncelleme, geçmiş kaydı) tek bir `BEGIN IMMEDIATE` işlemidir: aynı yolu aynı anda değiştiren istekler sıraya girer, geçmişteki eski → yeni zinciri bozulmaz.

| Tablo | İçerik |
|---|---|
| `yerlesimler` | Merkezler ve köyler (`tur` = `merkez` / `koy`), rakım, konum, hastane, nüfus |
| `yollar` | 30 çift yönlü yol, tip, en yüksek rakım, hava bölgesi, durum |
| `yol_durum_gecmisi` | Her durum değişikliği: kim, ne zaman, eski → yeni, gerekçe |

## Proje yapısı

```
app/
  db.py         şema ve bağlantı
  seed.py       JSON -> SQLite içe aktarma
  main.py       REST API ve hata kodları
  static/       ön yüz (harita)
data/           yarışma verisi (yerlesimler.json, yollar.json)
data/ornek/     örnek veri (yarışma verisi yoksa kullanılır)
tests/          API testleri
tests/arayuz/   tarayıcı testleri (harita, erişilebilirlik, ses, canlı güncelleme)
```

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
