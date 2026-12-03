FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    SICODE_ROOT=/data SICODE_POPPLER_PATH=/usr/bin

# OCR (tesseract + español), PDF a imagen (poppler) y librerias de OpenCV
RUN apt-get update && apt-get install -y --no-install-recommends \
      tesseract-ocr tesseract-ocr-spa poppler-utils libglib2.0-0 libgl1 fonts-dejavu-core curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY deploy/requirements-server.txt .
RUN pip install -r requirements-server.txt

COPY app ./app
COPY deploy/migrar_sqlite_a_postgres.py ./deploy/migrar_sqlite_a_postgres.py
RUN touch deploy/__init__.py
RUN useradd -m -u 1000 sicode && mkdir -p /data && chown sicode /data
USER sicode

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
