FROM python:3.12-slim

LABEL org.opencontainers.image.title="Agrimart Backend" \
      org.opencontainers.image.description="Agrimart FastAPI Agricultural Market Access API" \
      org.opencontainers.image.vendor="Agrimart"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    WEB_CONCURRENCY=2 \
    NO_PROXY=localhost,127.0.0.1,postgres,redis,backend,frontend \
    no_proxy=localhost,127.0.0.1,postgres,redis,backend,frontend

WORKDIR /app

RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --create-home --shell /usr/sbin/nologin appuser

COPY requirements.txt ./requirements.txt
RUN pip install --upgrade "pip>=26.3" \
    && pip install -r requirements.txt \
    && python -m pip check

COPY --chown=appuser:appgroup alembic.ini ./alembic.ini
COPY --chown=appuser:appgroup alembic ./alembic
COPY --chown=appuser:appgroup main.py ./main.py
COPY --chown=appuser:appgroup app ./app

RUN mkdir -p /app/uploads/crops && chown -R appuser:appgroup /app/uploads

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; opener = urllib.request.build_opener(urllib.request.ProxyHandler({})); opener.open('http://127.0.0.1:8000/api/v1/health/live', timeout=3)"]

STOPSIGNAL SIGTERM

CMD ["sh", "-c", "if [ -n \"${TRUSTED_PROXY_CIDRS:-}\" ]; then exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --proxy-headers --forwarded-allow-ips \"${TRUSTED_PROXY_CIDRS}\"; else exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --no-proxy-headers; fi"]
