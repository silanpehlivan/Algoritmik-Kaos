# Çekirdek servis (veri + risk + rota). Aynı imaj docker compose'da hava servisini ve
# servis anahtarı üreticisini de çalıştırır. Ajanın imajı ayrı: ajan/Dockerfile.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    KK_DB=/var/lib/kis-kalkani/kis_kalkani.db

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ app/
COPY data/ data/

# Root olmadan çalışır. /anahtar: paylaşılan anahtar hacmi, /var/lib/kis-kalkani: SQLite.
RUN useradd --system --uid 10001 --no-create-home servis \
    && mkdir -p /anahtar /var/lib/kis-kalkani \
    && chown servis /anahtar /var/lib/kis-kalkani
USER servis

EXPOSE 8000
# Veritabanı boşsa (ilk açılış) JSON verisi aktarılır, sonra API başlar. Veritabanı compose'da
# kalıcı hacimdedir: yeniden başlatmada elle yapılan durum değişiklikleri ve geçmiş korunur.
CMD ["sh", "-c", "python -m app.seed --bos-ise && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
