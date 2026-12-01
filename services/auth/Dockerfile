# Contesto di build: radice del repository (vedi docker-compose.yml)
FROM python:3.12-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /venv
ENV PATH=/venv/bin:$PATH
COPY libs/common /build/libs/common
RUN pip install "/build/libs/common[db]"
COPY services/auth/pyproject.toml /build/svc/pyproject.toml
COPY services/auth/app /build/svc/app
RUN pip install "/build/svc[dev]"

FROM python:3.12-slim
RUN useradd --system --uid 10001 --create-home app
COPY --from=builder /venv /venv
ENV PATH=/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY services/auth/pyproject.toml services/auth/alembic.ini /app/
COPY services/auth/alembic /app/alembic
COPY services/auth/app /app/app
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1
# Le migrazioni vengono applicate a ogni avvio (idempotenti)
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
