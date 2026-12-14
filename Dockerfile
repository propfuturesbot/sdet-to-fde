# Helios Support: the course's customer system, one FastAPI process on port 8000.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /usr/local/bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    HELIOS_DATA_DIR=/data

RUN useradd --create-home --uid 1000 helios \
    && mkdir -p /app /data \
    && chown helios:helios /app /data

WORKDIR /app
USER helios

# Dependencies first, so editing the code does not reinstall them.
COPY --chown=helios:helios pyproject.toml uv.lock ./
COPY --chown=helios:helios helios/pyproject.toml helios/pyproject.toml
RUN uv sync --frozen --all-packages --no-dev --no-install-workspace

COPY --chown=helios:helios . .
RUN uv sync --frozen --all-packages --no-dev

VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=5s --timeout=3s --start-period=20s --retries=10 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"

CMD ["helios", "serve", "--host", "0.0.0.0"]
