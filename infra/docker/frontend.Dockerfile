# syntax=docker/dockerfile:1
FROM node:22-alpine AS frontend-builder

WORKDIR /build
COPY frontend/ ./

RUN if [ -f package.json ]; then \
      if [ -f package-lock.json ]; then npm ci; else npm install; fi && \
      npm run build; \
    else \
      mkdir -p dist && \
      printf '<!doctype html><html lang="ru" class="dark"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>NOVA LAB</title></head><body style="margin:0;background:#0b0d10;color:#e6edf3;font-family:system-ui,sans-serif"><div id="root">NOVA LAB</div></body></html>\n' > dist/index.html; \
    fi

FROM nginx:1.27-alpine

RUN rm -f /etc/nginx/conf.d/default.conf
COPY infra/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=frontend-builder /build/dist /usr/share/nginx/html

EXPOSE 80
