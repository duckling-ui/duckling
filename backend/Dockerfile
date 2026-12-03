# Duckling Backend Dockerfile
# Multi-stage build for optimized production image

ARG PYTHON_BASE_IMAGE=python:3.11-slim-bookworm
FROM ${PYTHON_BASE_IMAGE} AS base

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
  PYTHONUNBUFFERED=1 \
  PIP_NO_CACHE_DIR=1 \
  PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install system dependencies
# Note: libgl1-mesa-glx replaced with libgl1 for newer Debian versions
# Upgrade base image OS packages (openssl, gnutls, etc.) for Trivy publish gates.
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
  && apt-get install -y --no-install-recommends \
  build-essential \
  libgl1 \
  libglib2.0-0 \
  libsm6 \
  libxext6 \
  libxrender1 \
  libgomp1 \
  poppler-utils \
  tesseract-ocr \
  # Font substitutes for MuPDF prerender of PDFs with non-embedded fonts (issue #68)
  fonts-liberation \
  fonts-dejavu-core \
  && rm -rf /var/lib/apt/lists/*

# Python dependencies for production; drop compilers after pip to reduce CI disk use.
FROM base AS python-deps
COPY requirements.txt .
COPY scripts/harden_python_packages.py scripts/harden_python_packages.py
RUN pip install -r requirements.txt \
  && python scripts/harden_python_packages.py \
  && apt-get purge -y --auto-remove build-essential \
  && rm -rf /var/lib/apt/lists/* /tmp/* /root/.cache

# Development stage
FROM base AS development

COPY requirements.txt .
COPY scripts/harden_python_packages.py scripts/harden_python_packages.py
RUN pip install -r requirements.txt \
  && python scripts/harden_python_packages.py

COPY . .

# Create directories
RUN mkdir -p /app/uploads /app/outputs /app/data

EXPOSE 5001

CMD ["python", "duckling.py"]

# Production stage (reuses python-deps; no second pip install)
FROM python-deps AS production

# Model and library caches live on the data volume: the container's root
# filesystem is read-only in the prebuilt and production compose files, and the
# default (~/.cache) is not writable there, which failed every conversion.
ENV XDG_CACHE_HOME=/app/data/cache \
  HF_HOME=/app/data/cache/huggingface \
  DOCLING_CACHE_DIR=/app/data/cache/docling \
  EASYOCR_MODULE_PATH=/app/data/cache/easyocr \
  MPLCONFIGDIR=/app/data/cache/matplotlib

# Copy application code
COPY . .

# Create directories with proper permissions
RUN mkdir -p /app/uploads /app/outputs /app/data \
  && chmod -R 755 /app/uploads /app/outputs /app/data \
  && chmod +x /app/entrypoint.sh

# Create non-root user for security
RUN useradd --create-home --shell /bin/bash appuser \
  && chown -R appuser:appuser /app
USER appuser

EXPOSE 5001
# Health check without extra runtime tools
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
  CMD python -c "import sys, urllib.request; urllib.request.urlopen('http://localhost:5001/api/health', timeout=5); sys.exit(0)" || exit 1
# Run with Gunicorn for production. The entrypoint uses one worker for the local
# in-memory engine and several for rq/ray (issue #67). CMD, not ENTRYPOINT, so
# compose can still override it for the RQ worker.
CMD ["/app/entrypoint.sh"]
