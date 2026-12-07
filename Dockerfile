FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CLAUDEX_HOST=0.0.0.0 \
    CLAUDEX_APP_DIR=/app \
    CLAUDEX_DATA_DIR=/data \
    CLAUDEX_ENV_FILE=/data/.env
WORKDIR /app
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py ./
COPY tools ./tools
COPY static ./static
RUN mkdir -p /data && chown -R 10001:10001 /data
USER 10001:10001
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/healthz', timeout=3)" || exit 1
CMD ["python", "app.py"]
