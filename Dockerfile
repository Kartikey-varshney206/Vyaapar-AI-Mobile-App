FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-hin \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 vyapaar

WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY backend/clover_web ./clover_web
COPY datasets/aligned /app/datasets/aligned
COPY datasets/demo-collections /app/datasets/demo-collections

RUN install -d -o vyapaar -g vyapaar /app/backend/state
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 VYAPAAR_STATE_DIR=/app/backend/state PORT=8080
USER vyapaar
EXPOSE 8080
CMD ["sh", "-c", "exec python -m uvicorn app.clover_portal:app --host 0.0.0.0 --port \"$PORT\""]
