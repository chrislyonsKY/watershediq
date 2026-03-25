# syntax=docker/dockerfile:1
FROM python:3.12-slim AS builder

RUN pip install --no-cache-dir uv

WORKDIR /app
COPY pyproject.toml .
RUN uv sync --no-dev --frozen

FROM python:3.12-slim AS runtime

RUN groupadd -r watershediq && useradd -r -g watershediq watershediq
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgdal-dev \
    && rm -rf /var/lib/apt/lists/*

# WhiteboxTools binary (optional advanced engine)
# TODO: Download and install WhiteboxTools binary

WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY src/ src/

ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app/src"

USER watershediq

CMD ["celery", "-A", "celeryapp", "worker", "--loglevel=info", "--concurrency=2"]
