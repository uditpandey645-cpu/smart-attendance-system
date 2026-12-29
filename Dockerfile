FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    AI_MODELS_DIR=/app/models \
    LOCAL_DATA_DIR=/app/local_data \
    PORT=8000

WORKDIR /app

# Minimal runtime system libraries for headless OpenCV & ONNX Runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libgomp1 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install production Python dependencies (opencv-python-headless + onnxruntime)
COPY backend/requirements-prod.txt /app/backend/requirements-prod.txt
RUN pip install --upgrade pip && pip install -r /app/backend/requirements-prod.txt

# Copy backend API and decoupled AI engine
COPY backend /app/backend
COPY ai_engine /app/ai_engine

# Create runtime directories and download open-licensed YuNet + SFace ONNX weights
RUN mkdir -p /app/models /app/local_data/cache /app/local_data/logs /app/local_data/temporary /app/local_data/models \
    && python /app/backend/scripts/download_models.py

WORKDIR /app/backend

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/api/v1/health', timeout=5)"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
