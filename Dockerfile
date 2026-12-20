FROM node:22-slim AS web
WORKDIR /src
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web/ ./
COPY apps/api/rowproof/export/replay.py /api/rowproof/export/replay.py
RUN npm run build

FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 \
    DATA_DIR=/app/data WEB_DIR=/app/web STATE_DIR=/tmp/rowproof PORT=8000
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY apps/api ./apps/api
COPY data ./data
RUN uv sync --frozen --no-dev
COPY --from=web /src/dist ./web
RUN useradd --create-home --uid 10001 rowproof
USER rowproof
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s CMD ["/app/.venv/bin/python", "-c", "import os,urllib.request as u; u.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/v1/healthz', timeout=2)"]
# One worker on purpose: live runs and event streams are held in this process.
CMD ["sh", "-c", "exec /app/.venv/bin/uvicorn rowproof.main:create_app --factory --host 0.0.0.0 --port \"$PORT\" --workers 1 --no-access-log --timeout-graceful-shutdown 5"]
