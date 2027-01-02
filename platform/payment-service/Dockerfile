# syntax=docker/dockerfile:1.7
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN groupadd -g 10001 shopno && \
    useradd -u 10001 -g shopno -d /app -s /sbin/nologin shopno

WORKDIR /app

COPY platform/payment-service/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY platform/payment-service/app/ /app/app/
# Include the canonical Alembic chain in the same immutable image so a
# separately authorized migration job can run `alembic upgrade head`.
COPY platform/payment-service/alembic.ini /app/alembic.ini
COPY platform/payment-service/migrations/ /app/migrations/
COPY shared/libraries/python/shopno_core /app/shopno_core

USER shopno
EXPOSE 8080
HEALTHCHECK --interval=45s --timeout=15s --start-period=60s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz').read()"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--forwarded-allow-ips", "*"]
