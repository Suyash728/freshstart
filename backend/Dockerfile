# Build context: repo root (compose `context: .`, Render `dockerContext: .`),
# so the image ships the demo fixtures and needs no volume mount to run.
FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY backend/pyproject.toml backend/uv.lock* ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/app ./app
COPY fixtures ./fixtures

# Run as an unprivileged user; only the data dir (SQLite + lock file) is writable.
RUN useradd --system --uid 10001 --no-create-home freshstart \
    && mkdir -p /app/data && chown freshstart /app/data

USER freshstart

# Hosts like Render inject PORT; locally it defaults to 8787.
ENV PORT=8787
EXPOSE 8787

CMD ["sh", "-c", "exec /app/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\""]
