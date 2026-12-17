# Algoritmik Kaos · Kış Kalkanı

Bitlis'in köylerini ve yollarını tanıyan, havaya göre yolların riskini hesaplayan ve bir köyden en yakın hastaneye güvenli rotayı bulan karar destek sistemi. CodeNight 2026 için geliştirildi.

**Teknoloji:** Python, FastAPI, SQLite, Leaflet

## Kurulum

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

- Ön yüz: http://localhost:8000 (harita, yerleşim ve yol listeleri, durum değiştirme, geçmiş)
- API belgesi (Swagger): http://localhost:8000/docs

Gerçek veri dosyaları `data/yerlesimler.json` ve `data/yollar.json` olarak konursa içe aktarma onları kullanır. Yoksa `data/ornek/` altındaki örnek veri kullanılır (aynı alanlar, uydurma köyler ve yollar).

## Testler

```bash
python -m pytest -q
```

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
| GET | `/api/gecmis?limit=50` | Tüm yolların son değişiklikleri | 400 |
| GET | `/api/ilceler` | İlçe adları (filtre seçenekleri için) | |

`PATCH` isteği aynı duruma geçişi (ör. `acik` → `acik`) ve boş `degistiren` / `gerekce` alanlarını 400 ile reddeder.

Geçerli değerler: `durum` = `acik` / `riskli` / `kapali`, `tip` = `asfalt` / `stabilize` / `toprak`.

## Veritabanı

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
  static/       ön yüz: Leaflet haritası, listeler, durum formu (Leaflet yerelde, CDN gerekmez)
data/ornek/     örnek veri
tests/          API testleri
```

## Görev dağılımı (Modül 1)

| İster | Sorumlu |
|---|---|
| 1.1 Veri içe aktarma, 1.7 API ve hata kodları, 1.8 README | @silanpehlivan |
| 1.2 Yerleşim listesi, 1.3 Yol filtreleri, 1.5 Durum değiştirme ve geçmiş | @F1ratbl |
| 1.4 Harita, 1.6 Yerleşim detayı, ön yüz ekranları | @Barisik-Merve |
