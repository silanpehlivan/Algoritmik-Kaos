# Ajan servisi. Yalnızca ajan/ klasörünü içerir: çekirdeğin kodu ve verisi bu imajda yok,
# bütün sayılar çekirdekten HTTP ile gelir. Derleme bağlamı repo kökü (docker-compose.yml).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv
COPY ajan/requirements.txt ajan/requirements.txt
RUN pip install --no-cache-dir -r ajan/requirements.txt

COPY ajan/ ajan/

RUN useradd --system --uid 10001 --no-create-home servis \
    && mkdir -p /anahtar && chown servis /anahtar
USER servis

EXPOSE 8001
CMD ["uvicorn", "ajan.main:app", "--host", "0.0.0.0", "--port", "8001"]
