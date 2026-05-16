FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml /app/
RUN uv venv && uv pip install --system -e .

COPY mtg_deckbuilder /app/mtg_deckbuilder

RUN useradd --create-home appuser
USER appuser

ENV SQLITE_PATH=/data/mtg.db
VOLUME ["/data"]

ENTRYPOINT ["python", "-m", "mtg_deckbuilder.cli"]
