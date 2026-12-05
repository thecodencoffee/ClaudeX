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
COPY app.py README.md ./
COPY tools ./tools
COPY static ./static
RUN mkdir -p /data && chmod 700 /data
EXPOSE 8765
CMD ["python", "app.py"]
