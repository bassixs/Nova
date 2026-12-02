# TASK-002: Каркас Backend, БД/миграции, Auth (invite-only) и ядро Circuit Breaker

- **Статус:** `DONE`
- **Исполнитель:** `10` (Backend, рекомендуемая модель: `Claude Sonnet 5.5 Thinking`)
- **Ветка:** `feat/be-TASK-002`
- **Бюджет времени (оценка PO/00):** <= 6 ч
- **Зависимости:** `ADR-001`, `docs/architecture/db-schema.md`, `docs/architecture/api-contracts.md`

## 1. Цель и скоуп
Инициализировать backend-сервис на **Python 3.12 + FastAPI + SQLAlchemy 2.0 (async / `asyncpg`) + Alembic** в `backend/` и реализовать базовый контур данных, безопасности и бюджетного контроля:
1. Каркас проекта в `backend/` (`pyproject.toml`, конфиг из env через `pydantic-settings`, структурное логирование без токенов и промптов, `GET /api/v1/health`).
2. Модели SQLAlchemy 2.0 и первая версионированная миграция Alembic со всеми таблицами из `db-schema.md`: `users` (`is_superadmin`), `user_sessions`, `workspaces`, `workspace_members`, `invites`, `models`, `chats`, `messages`, `images`, `usage_ledger`, `system_limits` (`global_budget_cap_rub = 2500.0000`, `video_feature_enabled = false`).
3. Идемпотентный CLI seed-скрипт: создаёт `system_limits`, стартовый каталог `models` (3–4 текстовые, 1–2 image, 1 stretch-видео с `is_enabled=false`) и первого супер-администратора (`SEED_ADMIN_LOGIN` / `SEED_ADMIN_PASSWORD`) с его `Personal`-пространством.
4. Auth и закрытая регистрация (`REGISTRATION_MODE=invite_only`):
   - `Argon2id` + непрозрачные серверные сессии в `user_sessions` + cookie `novalab_session` (`HttpOnly`, `SameSite=Lax`, `Secure` из `COOKIE_SECURE`).
   - `POST /api/v1/auth/register` строго требует валидный `invite_token` или `alpha_invite_code` (без них `403 REGISTRATION_INVITE_REQUIRED`), создаёт `Personal` workspace.
   - `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`.
5. Workspaces, участники и инвайты с жёсткой изоляцией `workspace_id` и проверкой ролей (`admin` / `member`):
   - `GET/POST /api/v1/workspaces`, `GET/PATCH/DELETE /workspaces/{workspace_id}/members...`, `GET/POST/DELETE /workspaces/{workspace_id}/invites...`, `POST /invites/{token}/accept`.
6. Ядро `Usage Ledger` и 3-уровневый `Circuit Breaker` (`user -> workspace -> global`):
   - двухфазный протокол **Reserve → Settle / Release** с `pg_advisory_xact_lock` в порядке `global → workspace → user`;
   - фильтрация `usage_ledger` строго по активному `provider_mode` (`mock` | `live`), чтобы тестировать лимиты в `mock` отдельно от реальных `live`-трат;
   - эндпоинты `GET /api/v1/workspaces/{workspace_id}/usage` и `PATCH /api/v1/workspaces/{workspace_id}/limits`, а также `GET /api/v1/models`.
7. Unit/integration-тесты на `pytest` (строго `AI_PROVIDER_MODE=mock`): регистрация `invite_only`, изоляция чужого `workspace_id` (`403`), срабатывание всех 3 уровней `Circuit Breaker` и проверка отсутствия гонок / `Reserve -> Release`.

## 2. Out of Scope (запрещено делать в этой задаче)
- Интеграция реального `live`-клиента AITunnel, SSE-стриминг чатов, 6 сценариев, генерация/выдача изображений и Академия (будут в следующих задачах).
- Правки в `frontend/`, `infra/`, `tests/e2e/`, `docs/architecture/`, `.env.example` (корневой `.env.example` создаётся в `TASK-003`).
- Любые платные запросы в AITunnel в коде или тестах.

## 3. Разрешённые пути (Write-доступ)
- `backend/**`

## 4. Источники правды
- Архитектура: [ADR-001](../../architecture/adr/ADR-001-tech-stack.md)
- Схема БД: [db-schema.md](../../architecture/db-schema.md)
- Контракты API: [api-contracts.md](../../architecture/api-contracts.md)

## 5. Критерии приёмки (Definition of Done)
- [x] `alembic upgrade head` накатывается с нуля на чистую PostgreSQL 16; seed-скрипт идемпотентен.
- [x] `POST /api/v1/auth/register` отклоняет запросы без `invite_token`/`alpha_invite_code` с кодом `REGISTRATION_INVITE_REQUIRED`.
- [x] Каждый `/workspaces/{workspace_id}/...` эндпоинт проверяет членство и роль на backend; перекрёстный доступ возвращает `403 FORBIDDEN_WORKSPACE`.
- [x] `Circuit Breaker` использует `global_budget_cap_rub = 2500.00`, блокирует превышение на уровнях `user`, `workspace`, `global` до вызова провайдера и разделяет `mock` и `live`.
- [x] `pytest` проходит полностью в режиме `AI_PROVIDER_MODE=mock` (0 реальных вызовов AITunnel); заполнен отчёт исполнителя (блок 6).

## 6. Отчёт исполнителя (заполняется перед передачей в 40)
- **Ветка и коммиты:** ветка `feat/be-TASK-002` (от `main` `5deaa5e`); коммит реализации `a9e2c0c` (`feat(be): implement FastAPI core, schema, seed, auth, workspaces, and circuit breaker (TASK-002)`) + коммит отчёта в `TASK-002.md`.
- **Изменённые файлы:**
  - `backend/pyproject.toml`, `backend/.gitignore`
  - `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/script.py.mako`, `backend/alembic/versions/20261202_0001_initial_schema.py`
  - `backend/app/main.py`, `backend/app/core/{config,errors,logging,security}.py`
  - `backend/app/db/{base,models,session}.py`
  - `backend/app/schemas/{auth,common,workspace}.py`
  - `backend/app/services/{auth,circuit_breaker,seed,workspace}.py`, `backend/app/cli/seed.py`
  - `backend/app/api/deps.py`, `backend/app/api/v1/{router,health,auth,workspaces,models}.py`
  - `backend/tests/{conftest,test_auth,test_circuit_breaker,test_health_and_seed,test_workspaces}.py`
  - `docs/management/tasks/TASK-002.md` (только секция 6)
- **Результаты тестов / проверки в `/browser`:**
  - `ruff check app tests`: `All checks passed!` (0 ошибок).
  - `alembic upgrade head -> downgrade base -> upgrade head` на PostgreSQL 16.2 (`pgserver`): `Command exited with code 0`, ревизия `20261202_0001` накатывается и откатывается чисто.
  - `python -m app.cli.seed` (двойной запуск): 1-й запуск создал `system_limits` (`global_budget_cap_rub = 2500.0000`, `video_feature_enabled = false`), 7 моделей, супер-администратора и `Personal` workspace; 2-й запуск вернул `system_limits_created=false, models_created=0, admin_created=false, personal_workspace_created=false` (идемпотентно).
  - `pytest -v` (строго `AI_PROVIDER_MODE=mock`, реальная PostgreSQL 16.2): **`16 passed in 31.80s`** (0 failed, 0 skipped):
    - `tests/test_auth.py` (5/5): `invite_only` (`403 REGISTRATION_INVITE_REQUIRED`), невалидный/истёкший инвайт (`403 INVITE_INVALID`/`INVITE_EXPIRED`), регистрация с `alpha_invite_code` и `invite_token`, `HttpOnly; SameSite=Lax` cookie, `409 CONFLICT`, `400 VALIDATION_ERROR`, `login`/`logout`/`me` и отзыв сессии (`401 UNAUTHORIZED`).
    - `tests/test_circuit_breaker.py` (5/5): `Reserve -> Settle`, `Reserve -> Release`, ленивый sweep протухших броней (>10 мин), лимиты `user` (`override` / `daily_limit_rub` / default), `workspace`, `global` (`2500.0000`), `503 EMERGENCY_STOP_ACTIVE`, `403 FEATURE_DISABLED` (Stretch video), строгая изоляция `mock` vs `live`, тест конкурентной гонки (10 параллельных корутин на лимит 10.00 ₽ по 3.00 ₽ → ровно 3 успеха / 7 `429`), точность `GET /api/v1/workspaces/{id}/usage`.
    - `tests/test_health_and_seed.py` (4/4): `/api/v1/health`, наличие всех 11 таблиц, идемпотентность seed, `/api/v1/models` (6 активных моделей без Stretch video).
    - `tests/test_workspaces.py` (2/2): `403 FORBIDDEN_WORKSPACE` по всем `/workspaces/{id}/...` для не-участника, `403 FORBIDDEN_ROLE` для `member`, защита последнего `admin` (`409`), инвайты (`max_uses`, отзыв, сокрытие токена в `GET`), `PATCH /limits` (<= `2500.0000`).
  - Проверка `/browser`: не применимо (чисто backend-задача без UI).
- **Открытые вопросы / ограничения:**
  - Локально тесты и миграции прогнаны на эфемерном PostgreSQL 16.2 через `pgserver` (так как в среде выполнения отсутствовали системный `docker` и локальный `postgres`).
  - Интеграция `live`-клиента AITunnel, SSE-стриминг чатов, 6 сценариев, генерация/выдача изображений и Академия вынесены за рамки `TASK-002` согласно разделу 2.

## 7. Ревью 00 (Приёмка)
- **Вердикт:** `APPROVED` (независимый аудит [AUDIT-002.md](../../qa/test-reports/AUDIT-002.md) со статусом `PASS`, границы владения соблюдены, полное соответствие `db-schema.md`, `api-contracts.md` и `ADR-001`).
- **Дата / способ слияния:** 2026-12-02, `squash merge` ветки `feat/be-TASK-002` в `main`.
- **Примечание (Low, не блокирует):** в следующей backend-задаче добавить `known-third-party = ["alembic"]` в `[tool.ruff.lint.isort]` в `backend/pyproject.toml` и выровнять перенос длинной строки в `backend/alembic/versions/20261202_0001_initial_schema.py`.
