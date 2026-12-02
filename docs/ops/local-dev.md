# Локальный запуск и проверка стенда NOVA LAB (Альфа 0.1)

Документ описывает локальное развёртывание инфраструктуры `Docker Compose + PostgreSQL 16 + FastAPI + Nginx` и запуск базового каркаса E2E-проверок в соответствии с [ADR-001](../architecture/adr/ADR-001-tech-stack.md) и [api-contracts.md](../architecture/api-contracts.md).

---

## 1. Подготовка переменных окружения

Скопируйте шаблон `.env.example` в локальный `.env` в корне репозитория (файл `.env` исключён из Git):

```bash
cp .env.example .env
```

Базовые инварианты безопасности для локальной разработки и автотестов:
- `AI_PROVIDER_MODE=mock` — **обязательный** режим для всех автотестов и браузерных проверок (0 ₽ расходов на AITunnel).
- `REGISTRATION_MODE=invite_only` — закрытая регистрация только по `invite_token` или `ALPHA_INVITE_CODE`.
- `COOKIE_SECURE=false` — работа серверной cookie `novalab_session` по локальному HTTP (`http://localhost`).
- `MEDIA_ROOT=/data/media` — внутренний Docker-том медиафайлов, отдаваемый через `X-Accel-Redirect`.

---

## 2. Валидация конфигураций без подъёма контейнеров

Проверка синтаксиса и итоговой спецификации `Docker Compose`:

```bash
docker compose -f infra/docker-compose.yml config
```

Автономная проверка синтаксиса `Nginx` (`default.conf` использует встроенный Docker DNS `127.0.0.11`, поэтому проходит `nginx -t` даже без запущенного `backend`):

```bash
docker run --rm \
  -v "$(pwd)/infra/nginx/default.conf:/etc/nginx/conf.d/default.conf:ro" \
  nginx:1.27-alpine nginx -t
```

*(В PowerShell на Windows замените `$(pwd)` на `${PWD}`.)*

---

## 3. Поднятие локального стенда

Сборка образов и запуск всех сервисов (`postgres`, `backend`, `nginx`):

```bash
docker compose -f infra/docker-compose.yml up -d --build
```

Накатка миграций Alembic и идемпотентный первичный seed (после слияния `TASK-002`):

```bash
docker compose -f infra/docker-compose.yml exec backend alembic upgrade head
docker compose -f infra/docker-compose.yml exec backend python -m app.cli.seed
```

Проверка состояния стенда:

```bash
docker compose -f infra/docker-compose.yml ps
curl -sS http://localhost/api/v1/health
```

Ожидаемый ответ `GET /api/v1/health`:
```json
{
  "status": "ok",
  "db": "ok",
  "ai_provider_mode": "mock",
  "registration_mode": "invite_only",
  "version": "0.1.0"
}
```

Проверка закрытости внутреннего медиа-маршрута (`X-Accel-Redirect`):
```bash
curl -i http://localhost/internal-media/probe.png
# Ожидается HTTP/1.1 404 Not Found
```

Остановка стенда:
```bash
docker compose -f infra/docker-compose.yml down
```

---

## 4. Запуск каркаса E2E (`tests/e2e/`)

Установка зависимостей и браузера Chromium:

```bash
cd tests/e2e
npm install
npx playwright install chromium
```

Проверка защитного блокировщика `AI_PROVIDER_MODE=mock` (не требует запущенного Docker):

```bash
npm run test:guard
```

Запуск smoke-проверок против поднятого локального стенда (`E2E_BASE_URL=http://localhost`):

```bash
npm run test:smoke
```

> **Защита бюджета:** если в окружении или в целевом `/api/v1/health` обнаружен режим, отличный от `AI_PROVIDER_MODE=mock`, раннер `Playwright` и `global-setup.ts` аварийно завершают выполнение до отправки любых пользовательских запросов.
