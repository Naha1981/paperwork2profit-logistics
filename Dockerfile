FROM python:3.12-slim

# docling/rapidocr native deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 libgl1 libgomp1 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ app/
COPY static/ static/
COPY seed_data/ seed_data/

# model artifacts volume (optional — docling self-downloads from HuggingFace
# on first run when empty; mount a pre-fetched copy for air-gapped deploys)
VOLUME ["/models", "/srv/data"]
ENV DOCLING_ARTIFACTS_PATH=/models P2P_DATA_DIR=/srv/data

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8000/api/health')" || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
