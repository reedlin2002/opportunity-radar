FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /uvx /bin/
WORKDIR /app

# Dependencies first for layer caching.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev \
    && useradd --create-home --uid 10001 radar \
    && mkdir -p /data/models \
    && chown -R radar /data /app

ENV PATH="/app/.venv/bin:$PATH" \
    RADAR_MODEL_CACHE_DIR=/data/models \
    RADAR_LOG_JSON=true
USER radar
EXPOSE 8000
CMD ["radar", "serve", "--host", "0.0.0.0", "--port", "8000"]
