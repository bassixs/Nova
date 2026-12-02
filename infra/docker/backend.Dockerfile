# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    BACKEND_APP_MODULE=app.main:app

WORKDIR /app

RUN groupadd --gid 10001 novalab && \
    useradd --uid 10001 --gid novalab --create-home --shell /usr/sbin/nologin novalab && \
    mkdir -p /data/media && \
    chown -R novalab:novalab /app /data/media

COPY --chown=novalab:novalab . /app

RUN if [ -f pyproject.toml ]; then \
      pip install . ; \
    elif [ -f requirements.txt ]; then \
      pip install -r requirements.txt ; \
    fi

USER novalab

EXPOSE 8000

CMD ["sh", "-c", "exec uvicorn ${BACKEND_APP_MODULE} --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
