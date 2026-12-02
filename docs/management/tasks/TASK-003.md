# TASK-003: Локальная Docker-инфраструктура, Nginx (SSE / X-Accel-Redirect), .env.example и каркас E2E

- **Статус:** `TODO`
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
- [ ] `docker compose -f infra/docker-compose.yml config` проходит валидацию без ошибок.
- [ ] В `infra/nginx/default.conf` настроены `proxy_buffering off` для `/api/` и `internal;` для `/internal-media/` (проверено через `nginx -t` в контейнере или валидаторе).
- [ ] Корневой `.env.example` содержит полный набор переменных без реальных ключей и с `AI_PROVIDER_MODE=mock` и `REGISTRATION_MODE=invite_only`.
- [ ] В `tests/e2e/` подготовлен рабочий конфиг и smoke-шаблон с принудительным `AI_PROVIDER_MODE=mock`; в `docs/ops/local-dev.md` описан запуск.
- [ ] Заполнен отчёт исполнителя (блок 6) для финального ревью `00`.

## 6. Отчёт исполнителя (заполняется перед передачей на ревью `00`)
- **Ветка и коммиты:**
- **Изменённые файлы:**
- **Результаты проверок (`docker compose config` / `nginx -t` / smoke):**
- **Открытые вопросы / ограничения:**
