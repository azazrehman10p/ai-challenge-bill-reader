FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home app \
    && mkdir /data && chown app /data

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

ARG OCR_MODEL=medium
COPY billreader/__init__.py billreader/models.py billreader/ocr.py ./billreader/
RUN python -c "from billreader.ocr import OcrEngine; OcrEngine('${OCR_MODEL}').load()"
COPY billreader ./billreader

USER app
EXPOSE 8000
CMD ["uvicorn", "billreader.api:app", "--host", "0.0.0.0", "--port", "8000"]
