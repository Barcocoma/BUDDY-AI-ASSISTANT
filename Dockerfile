FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System deps for psycopg/vector + scientific stack
RUN apt-get update && \
    apt-get install -y --no-install-recommends build-essential libpq-dev && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY memory_api ./memory_api
COPY README.md .

EXPOSE 8000

CMD ["uvicorn", "memory_api.app:app", "--host", "0.0.0.0", "--port", "8000"]
