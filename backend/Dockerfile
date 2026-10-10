FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.10.9 /uv /usr/local/bin/uv
WORKDIR /app

# Dependencies first so this layer is cached until uv.lock changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
ENV PATH="/app/.venv/bin:$PATH"

# The CI runner downloads the DuckDB file into data/ before the build (FR-BE-41).
# A wrong checksum fails the build, so a bad file never reaches an image.
COPY data/ data/
RUN cd data && sha256sum -c transfermarkt.sha256

COPY app app

USER nobody

# Cloud Run sets PORT. `exec` makes uvicorn PID 1 so it receives SIGTERM on shutdown.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
