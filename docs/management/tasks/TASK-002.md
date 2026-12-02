# TASK-002: Каркас Backend, БД/миграции, Auth (invite-only) и ядро Circuit Breaker

- **Статус:** `TODO`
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
- [ ] `alembic upgrade head` накатывается с нуля на чистую PostgreSQL 16; seed-скрипт идемпотентен.
- [ ] `POST /api/v1/auth/register` отклоняет запросы без `invite_token`/`alpha_invite_code` с кодом `REGISTRATION_INVITE_REQUIRED`.
- [ ] Каждый `/workspaces/{workspace_id}/...` эндпоинт проверяет членство и роль на backend; перекрёстный доступ возвращает `403 FORBIDDEN_WORKSPACE`.
- [ ] `Circuit Breaker` использует `global_budget_cap_rub = 2500.00`, блокирует превышение на уровнях `user`, `workspace`, `global` до вызова провайдера и разделяет `mock` и `live`.
- [ ] `pytest` проходит полностью в режиме `AI_PROVIDER_MODE=mock` (0 реальных вызовов AITunnel); заполнен отчёт исполнителя (блок 6).

## 6. Отчёт исполнителя (заполняется перед передачей в 40)
- **Ветка и коммиты:**
- **Изменённые файлы:**
- **Результаты тестов / проверки в `/browser`:**
- **Открытые вопросы / ограничения:**
