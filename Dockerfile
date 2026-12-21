FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface \
    TOKENIZERS_PARALLELISM=false

WORKDIR /app

# System dependencies required for audio processing and ML libraries.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgomp1 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies separately for better build caching.
COPY requirements.txt .

RUN python -m pip install --upgrade pip \
    && python -m pip install \
        --index-url https://download.pytorch.org/whl/cpu \
        "torch==2.11.0+cpu" \
        "torchaudio==2.11.0+cpu" \
    && python -m pip install -r requirements.txt

# Restore audioop removed from Python 3.13.
RUN python -m pip install audioop-lts

# Copy application source code.
COPY app/ ./app/
COPY core/ ./core/
COPY utils/ ./utils/
COPY frontend/ ./frontend/
COPY pipeline.py .

EXPOSE 8000

# One worker is required for the current in-memory job architecture.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
