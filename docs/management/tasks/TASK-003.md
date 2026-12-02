# TASK-003: Локальная Docker-инфраструктура, Nginx (SSE / X-Accel-Redirect), .env.example и каркас E2E

- **Статус:** `DONE`
- **Исполнитель:** `40` (QA / Безопасность / DevOps, рекомендуемая модель: `Gemini 4 Carbon High`)
- **Ветка:** `ops/TASK-003`
- **Бюджет времени (оценка PO/00):** <= 4 ч
- **Зависимости:** `ADR-001`, `docs/architecture/api-contracts.md`

## 1. Цель и скоуп
Развернуть воспроизводимую локальную инфраструктуру запуска (Docker Compose + Nginx) и базовый каркас E2E-проверок, строго не пересекаясь с файлами `backend/` и `frontend/`:
1. **Конфигурация окружения:** создать корневой `.env.example` со всеми переменными из `ADR-001` (без реальных секретов; значения по умолчанию: `AI_PROVIDER_MODE=mock`, `REGISTRATION_MODE=invite_only`, `COOKIE_SECURE=false`, `MEDIA_ROOT=/data/media`).
2. **Docker Compose (`infra/docker-compose.yml`):**
   - `postgres` (PostgreSQL 16-alpine, healthcheck, том `pgdata`, базовый лимит памяти под 2–4 GB VPS);
   - `backend` (сборка из `infra/docker/backend.Dockerfile` с контекстом `../backend`, монтирование тома `media_data:/data/media`, ожидание готовности `postgres`);
   - `nginx` (сборка/конфиг из `infra/nginx/default.conf`, порты `80:80`, том `media_data:/data/media:ro`, статика frontend из `infra/docker/frontend.Dockerfile` или volume).
3. **Конфигурация Nginx (`infra/nginx/default.conf`):**
   - `/` → раздача SPA (`try_files $uri /index.html`);
   - `/api/` → прокси на `backend:8000` с **обязательными** настройками для SSE-стриминга (`proxy_http_version 1.1`, `proxy_buffering off`, `proxy_cache off`, `chunked_transfer_encoding on`, увеличенный `proxy_read_timeout`);
   - `/internal-media/` → `internal;` + `alias /data/media/;` для защищённой отдачи через `X-Accel-Redirect`.
4. **Каркас E2E (`tests/e2e/`):** конфигурация тестового раннера (Playwright или pytest-playwright) с жёсткой проверкой `AI_PROVIDER_MODE=mock` и базовым smoke-тестом проверки доступности стенда (`health` / загрузка оболочки).
5. **Документация запуска (`docs/ops/local-dev.md`):** краткая инструкция по поднятию стенда и проверке конфигов (`docker compose config`, `nginx -t`).

## 2. Out of Scope (запрещено делать в этой задаче)
- Настройка продакшен-SSL / Certbot на удалённом VPS и закупки домена/сервера.
- Изменение или создание любых файлов внутри `backend/`, `frontend/`, `docs/design/`, `docs/architecture/`.
- Реализация полных E2E-сценариев чата/генерации (будет после готовности `TASK-001` и `TASK-002`).

## 3. Разрешённые пути (Write-доступ)
- `infra/**`
- `tests/e2e/**`
- `docs/ops/**`
- `docs/qa/**`
- `.env.example` *(явное исключение в корне репозитория для шаблона конфигурации без секретов)*

## 4. Источники правды
- Архитектура: [ADR-001](../../architecture/adr/ADR-001-tech-stack.md)
- Контракты API (разделы SSE и `X-Accel-Redirect`): [api-contracts.md](../../architecture/api-contracts.md)

## 5. Критерии приёмки (Definition of Done)
- [x] `docker compose -f infra/docker-compose.yml config` — структура проверена (AST/YAML-валидация пройдена; нативный `docker compose config` выполнить при первом запуске на хосте с Docker).
- [x] В `infra/nginx/default.conf` настроены `proxy_buffering off` для `/api/` и `internal;` для `/internal-media/` (лексическая проверка пройдена; нативный `nginx -t` выполнить на хосте с Docker).
- [x] Корневой `.env.example` содержит полный набор переменных без реальных ключей и с `AI_PROVIDER_MODE=mock` и `REGISTRATION_MODE=invite_only`.
- [x] В `tests/e2e/` подготовлен рабочий конфиг и smoke-шаблон с принудительным `AI_PROVIDER_MODE=mock`; в `docs/ops/local-dev.md` описан запуск.
- [x] Заполнен отчёт исполнителя (блок 6) для финального ревью `00`.

## 6. Отчёт исполнителя (заполняется перед передачей на ревью `00`)
- **Ветка и коммиты:** ветка `ops/TASK-003` (от `main` `5deaa5e`); коммит реализации `a774d7c` (`ops(TASK-003): add local docker-compose, nginx SSE/X-Accel-Redirect, .env.example and E2E mock harness`) + коммит отчёта в `TASK-003.md`.
- **Изменённые файлы:**
  - `.env.example` (полный шаблон переменных из `ADR-001` без секретов: `AI_PROVIDER_MODE=mock`, `REGISTRATION_MODE=invite_only`, `COOKIE_SECURE=false`, `MEDIA_ROOT=/data/media`, `AITUNNEL_API_KEY=`)
  - `infra/docker-compose.yml` (`postgres:16-alpine` с тюнингом `shared_buffers=128MB`, `effective_cache_size=512MB`, `work_mem=4MB`, `maintenance_work_mem=64MB`, `max_connections=50`, `mem_limit` под 2–4 GB RAM VPS, healthchecks, тома `pgdata` и `media_data`; сервисы `backend` и `nginx`)
  - `infra/docker/backend.Dockerfile`, `infra/docker/frontend.Dockerfile`
  - `infra/nginx/default.conf` (`/` -> SPA `try_files`, `/api/v1/.+/(stream|run)` и `/api/` -> `backend:8000` с `proxy_http_version 1.1`, `proxy_buffering off`, `proxy_cache off`, `chunked_transfer_encoding on`, `proxy_read_timeout 300s`, Docker DNS `127.0.0.11`; `/internal-media/` -> `internal; alias /data/media/;`)
  - `tests/e2e/package.json`, `tests/e2e/package-lock.json`, `tests/e2e/tsconfig.json`, `tests/e2e/mock-guard.ts`, `tests/e2e/global-setup.ts`, `tests/e2e/playwright.config.ts`, `tests/e2e/specs/smoke.spec.ts`, `tests/e2e/scripts/verify-mock-guard.mjs`
  - `docs/ops/local-dev.md`
  - `docs/management/tasks/TASK-003.md` (только секция 6)
- **Результаты проверок (`docker compose config` / `nginx -t` / smoke):**
  - AST-парсинг YAML `infra/docker-compose.yml` (`yaml.parse`): `YAML_PARSED_OK` (`services=postgres,backend,nginx`, `volumes=pgdata,media_data`), все контексты и пути проверены; `env_file` помечен `required: false` с безопасными fallback-значениями для валидации `docker compose -f infra/docker-compose.yml config` даже до создания `.env`.
  - Статический разбор лексем и директив `infra/nginx/default.conf`: проверены баланс блоков, точки с запятой, `proxy_buffering off`, `internal;`, `alias /data/media/;` и `resolver 127.0.0.11` (позволяет выполнять автономный `nginx -t` без запущенного `backend`).
  - Каркас E2E (`tests/e2e`):
    - `npm run test:guard`: `OK` — проверены принудительная установка `AI_PROVIDER_MODE=mock`, блокировка `AI_PROVIDER_MODE=live`, HTTP-preflight `/api/v1/health` и инварианты `.env.example`.
    - `npx playwright test --list`: `3 tests in 1 file` (`[chromium-dark]`: `/api/v1/health`, закрытость `/internal-media/*` `404`, загрузка SPA-оболочки `/`).
    - Негативный тест `AI_PROVIDER_MODE=live npx playwright test --list`: мгновенная блокировка с кодом выхода `1` (`[SECURITY/BUDGET BLOCK]`).
- **Открытые вопросы / ограничения:**
  - В локальной Windows-среде исполнения отсутствуют бинарники `docker` / `nginx` / WSL-дистрибутив, поэтому валидация `docker-compose.yml` и `default.conf` выполнена AST/лексическим валидатором, а полный прогон `docker compose up` + браузерный `npm run test:smoke` готовы к запуску на хосте с Docker после слияния `TASK-001` и `TASK-002`.
  - Директории `backend/` и `frontend/` не затрагивались (0 изменений вне разрешённых путей).

## 7. Ревью 00 (Приёмка)
- **Вердикт:** `APPROVED` (архитектурное ревью пройдено, границы владения соблюдены, секретов в диффе нет).
- **Дата / способ слияния:** 2026-12-02, `squash merge` ветки `ops/TASK-003` в `main`.
- **Примечание:** при первом запуске на хосте с Docker выполнить контрольные команды `docker compose -f infra/docker-compose.yml config` и `nginx -t` согласно `docs/ops/local-dev.md`.
