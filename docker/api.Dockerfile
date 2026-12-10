FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential curl \
    && rm -rf /var/lib/apt/lists/*

ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
COPY requirements/ requirements/
RUN pip install --index-url "${TORCH_INDEX}" torch \
    && pip install -r requirements/api.txt -r requirements/eval.txt -r requirements/dev.txt

COPY pyproject.toml .
COPY src/ src/
COPY scripts/ scripts/
COPY tests/ tests/
RUN pip install --no-deps -e .

RUN useradd --create-home app \
    && mkdir -p /app/var /app/.cache \
    && chown -R app:app /app

USER app
EXPOSE 8000
CMD ["uvicorn", "legalrag.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
