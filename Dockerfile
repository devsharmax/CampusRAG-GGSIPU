FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CAMPUS_HOME=/var/lib/campusrag OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
WORKDIR /app
RUN --mount=type=secret,id=ca --mount=type=bind,source=requirements.txt,target=/requirements.txt \
    set -eu; if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; \
    apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng && rm -rf /var/lib/apt/lists/* && \
    pip install --no-cache-dir -r /requirements.txt && useradd -m -u 10001 campus && mkdir -p /var/lib/campusrag && chown campus /var/lib/campusrag
COPY --chown=10001:10001 . .
USER campus
EXPOSE 8317
CMD ["python","-m","uvicorn","api:app","--host","0.0.0.0","--port","8317","--no-access-log"]
