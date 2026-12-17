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

`python -m app.seed` her çalıştığında veritabanını JSON'dan baştan kurar; elle yapılan durum değişiklikleri ve geçmiş silinir.

## Testler

```bash
python -m pytest -q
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

### Hava verisi (2.1)

| Metot | Adres | Açıklama |
|---|---|---|
| GET | `/hava?ilce=Hizan&saat=05` | İlçe ve saat filtreleri isteğe bağlı; saat `5`, `05` ya da `05:00` yazılabilir. Aynı uç nokta `/api/hava` adresinde de var. |

Bilinmeyen ilçe ya da geçersiz saat (`24`, `5:30`) 400 döner. Gece 23:00 ve 01:00 gibi saatler aynı günün kayıtlarından okunur.
