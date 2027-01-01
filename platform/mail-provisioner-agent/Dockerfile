FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY platform/mail-provisioner-agent/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY platform/mail-provisioner-agent/app /app/app
USER 0
EXPOSE 8443
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 CMD python -c "import ssl,urllib.request; c=ssl._create_unverified_context(); urllib.request.urlopen('https://127.0.0.1:8443/healthz',context=c).read()"
CMD ["sh","-ec","test -r \"$TLS_CERT_FILE\" && test -r \"$TLS_KEY_FILE\" && exec uvicorn app.main:app --host 0.0.0.0 --port 8443 --ssl-certfile \"$TLS_CERT_FILE\" --ssl-keyfile \"$TLS_KEY_FILE\" --no-access-log"]
