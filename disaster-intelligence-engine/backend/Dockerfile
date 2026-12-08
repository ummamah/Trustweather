# Python is pinned to 3.11 (not "latest") because the Phase 3+ ML stack
# (torch, transformers, sentence-transformers) has reliable wheels there.
# See docs/decisions.md (D-003).
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# curl is used by the compose healthcheck. psycopg[binary] ships its own libpq,
# so no build toolchain or libpq-dev is needed here.
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY . .

# Archive volume mount point (append-only raw API responses).
RUN mkdir -p /data/archive

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
