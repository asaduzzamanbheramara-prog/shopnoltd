FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY platform/mail-provisioner-agent/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin agent
COPY platform/mail-provisioner-agent/app /app/app
USER 10001
EXPOSE 8081
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8081/healthz').read()"
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8081","--no-access-log"]
