FROM python:3.11-slim AS base

WORKDIR /app

RUN groupadd -r sentinelflow && useradd -r -g sentinelflow sentinelflow

COPY pyproject.toml README.md ./
COPY sentinelflow/ sentinelflow/

RUN pip install --no-cache-dir ".[dev]"

COPY config.yaml ./
COPY tests/ tests/
COPY docs/ docs/

RUN mkdir -p logs data models && chown -R sentinelflow:sentinelflow /app

USER sentinelflow

CMD ["python", "-m", "sentinelflow"]
