FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libreoffice-writer libreoffice-java-common- tesseract-ocr fonts-noto-core fonts-noto-ui-core fonts-amiri fonts-kacst fonts-liberation fonts-dejavu-core curl ca-certificates && rm -rf /var/lib/apt/lists/*
RUN mkdir -p /app/tessdata && curl -sL -o /app/tessdata/ara.traineddata https://github.com/tesseract-ocr/tessdata_best/raw/main/ara.traineddata && curl -sL -o /app/tessdata/eng.traineddata https://github.com/tesseract-ocr/tessdata_fast/raw/main/eng.traineddata
ENV TESSDATA_PREFIX=/app/tessdata
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["sh","-c","uvicorn app:app --host 0.0.0.0 --port ${PORT:-10000}"]
