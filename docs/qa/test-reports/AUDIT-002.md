# AUDIT-002: Независимый QA / ИБ / Биллинг-аудит задачи `TASK-002`

- **Задача:** [TASK-002](../../management/tasks/TASK-002.md) — Каркас Backend, БД/миграции, Auth (`invite_only`) и ядро `Circuit Breaker`
- **Проверяемая ветка:** `feat/be-TASK-002` (коммиты исполнителя `10`: `a9e2c0c`, `a908a6c`)
- **Аудитор:** роль `40` (QA / Безопасность / Аудит / DevOps)
- **Дата аудита:** `2026-12-02`
- **Режим провайдера при проверке:** строго `AI_PROVIDER_MODE=mock` (`AITUNNEL_API_KEY=""`, 0 сетевых обращений к AITunnel)
- **Итоговый статус:** **`PASS`**

---

## 1. Проверка границ владения и диффа (`AGENTS.md`, `03-git-and-ownership.md`)

Команда:
```bash
git diff --name-status main...feat/be-TASK-002
```

Результат:
- 42 добавленных файла находятся строго внутри `backend/**`.
- Единственный изменённый файл вне `backend/` — секция 6 отчёта исполнителя в `docs/management/tasks/TASK-002.md` (разрешено правилом `03-git-and-ownership.md` §1).
- Правки в `frontend/`, `infra/`, `tests/e2e/`, `docs/architecture/`, `docs/design/`, `.env.example` **отсутствуют**.
- Реальных API-ключей, токенов или паролей в истории коммитов не обнаружено.

---

## 2. Независимый запуск статического анализа, миграций и автотестов

Проверки выполнены в изолированном виртуальном окружении Python `3.12.7` поверх реального экземпляра **PostgreSQL 16** (`pgserver`) при принудительном `AI_PROVIDER_MODE=mock`:

| Проверка | Команда | Результат |
| :--- | :--- | :--- |
| Линтер кода приложения и тестов | `ruff check app tests` | **`All checks passed!`** (0 ошибок) |
| Полный набор unit/integration-тестов | `AI_PROVIDER_MODE=mock pytest -v` | **`16 passed in 16.28s`** (0 failed, 0 skipped) |
| Обратимость миграций БД | `alembic upgrade head -> downgrade base -> upgrade head` | **`PASS`** (все 11 таблиц создаются, откатываются и пересоздаются без ошибок) |
| Адверсариальные ИБ-пробы от `40` | Редакция логов, гонка `max_uses=1` (5 конкурентных запросов), пробельный обход инвайта, non-echo секретов в `400` | **`4/4 PASS`** |

> **Некритичное замечание (`Low`, не блокирует `PASS`):** при запуске `ruff check` по директории `alembic/` срабатывают 2 предупреждения сортировки импортов `I001` (из-за совпадения имени локальной папки `backend/alembic/` и пакета `alembic`) и 1 строка длиной 102 символа (`E501`) в `backend/alembic/versions/20261202_0001_initial_schema.py:264`. Рекомендуется добавить `known-third-party = ["alembic"]` в `[tool.ruff.lint.isort]` в следующей backend-задаче.

---

## 3. Аудит критических узлов безопасности и биллинга

### 3.1. Закрытая регистрация `REGISTRATION_MODE=invite_only` — **`PASS`**
- В `backend/app/core/config.py` по умолчанию установлено `registration_mode = "invite_only"`, `alpha_invite_code = ""`.
- В `backend/app/services/auth.py` (`register_user`):
  - При отсутствии `alpha_invite_code` и `invite_token` (включая строки из пробелов `"   "`) возвращается `403 REGISTRATION_INVITE_REQUIRED`.
  - Сравнение `alpha_invite_code` выполняется за константное время через `hmac.compare_digest` (`constant_time_equals`); при пустом `settings.alpha_invite_code` код гарантированно отклоняется (`403 INVITE_INVALID`, fail-closed).
  - При регистрации или принятии приглашения по `invite_token` запись `invites` блокируется через `SELECT ... FOR UPDATE`, проверяются `revoked_at IS NULL`, `expires_at > now`, `used_count < max_uses` и `workspace.is_active == True`. Независимая гонка из 5 параллельных запросов на инвайт с `max_uses=1` дала строго **1 × `201 Created`** и **4 × `403 INVITE_EXPIRED`**.
  - Пароли хешируются `Argon2id`; сессионный токен хранится в `user_sessions` только как `HMAC-SHA256` (`token_hash`), cookie `novalab_session` выставляется с `HttpOnly; SameSite=Lax` и `Secure=settings.cookie_secure`. Самоназначение `is_superadmin` через HTTP невозможно (`is_superadmin=False` жёстко задаётся в сервисе; супер-администратор создаётся идемпотентным CLI `python -m app.cli.seed`).

### 3.2. Трёхуровневый `Circuit Breaker` (`Reserve → Settle / Release`) и изоляция `mock` / `live` — **`PASS`**
- **Глобальный потолок 2 500 ₽:** в `SystemLimits` (`CHECK (id = 1)`), миграции `20261202_0001_initial_schema.py` и `seed_database` зафиксирован `global_budget_cap_rub = 2500.0000` (буфер 500 ₽ до потолка сметы AITunnel в 3 000 ₽) и `video_feature_enabled = false`.
- **Защита от гонок и deadlock:** `reserve()` берёт транзакционные блокировки `pg_advisory_xact_lock` в изолированных пространствах ключей строго в порядке `global (1, 1) -> workspace (2, hashtext(workspace_id)) -> user (3, hashtext(user_id))`. В тесте конкурентной гонки (10 параллельных корутин по `3.0000 ₽` при лимите `10.0000 ₽`) зафиксировано ровно **3 резерва (`9.0000 ₽`)** и **7 отказов `429 LIMIT_EXCEEDED_USER`**.
- **Полнота проверок до вызова провайдера:**
  - `emergency_stop == True` (или отсутствие строки `system_limits`) → `503 EMERGENCY_STOP_ACTIVE` (fail-closed);
  - отключённые модели и видеомодель Stretch Goal при `video_feature_enabled == False` → `403 FEATURE_DISABLED`;
  - ленивый sweep зависших броней (`status = 'reserved'` старше 10 минут → `released`, `actual_cost_rub = 0.0000`);
  - расчёт эффективного расхода учитывает `actual_cost_rub` для `settled` и `reserved_cost_rub` для активных `reserved`, блокируя превышение по уровням `user` (сутки UTC, приоритет `user_limit_override_rub -> daily_limit_rub -> default 100.0000`), `workspace` (месяц UTC, `monthly_limit_rub -> default 500.0000`) и `global` (`2500.0000`);
  - отрицательная оценка/стоимость отклоняется с `400 VALIDATION_ERROR`; повторный `settle`/`release` блокируется через `SELECT ... FOR UPDATE` с `409 CONFLICT`; вся денежная арифметика выполнена на `Decimal` / `NUMERIC(12, 4)` без `float`.
- **Изоляция `mock` от `live`:** все запросы в `sweep_stale_reservations`, `_compute_spent_rub`, `get_user_limits_summary` и `get_workspace_usage_dashboard` фильтруют `usage_ledger` строго по `UsageLedger.provider_mode == provider_mode`. Исчерпание лимита `2500.0000 ₽` в `live` не влияет на `mock` и наоборот.

### 3.3. Изоляция `workspace_id` и ролей (отсутствие IDOR) — **`PASS`**
- Все маршруты `/api/v1/workspaces/{workspace_id}/...` защищены зависимостями `require_workspace_member` / `require_workspace_admin` (`backend/app/api/deps.py`), проверяющими членство в активном пространстве на стороне БД (`403 FORBIDDEN_WORKSPACE` для не-участников, `403 FORBIDDEN_ROLE` для роли `member` на административных операциях).
- Вложенные операции (`PATCH/DELETE .../members/{user_id}`, `DELETE .../invites/{invite_id}`) дополнительно фильтруют целевую запись по `workspace_id == ctx.workspace.id`, исключая перекрёстное изменение/отзыв объектов чужого пространства.
- Защищены бизнес-инварианты: запрет удаления/понижения единственного `admin` (`409 CONFLICT`), запрет инвайтов и удаления участников в `Personal`-пространстве (`409 CONFLICT`), запрет установки `monthly_limit_rub > global_budget_cap_rub` (`400 VALIDATION_ERROR`), сокрытие `invite_token` и `token_hash` в `GET /api/v1/workspaces/{workspace_id}/invites`.

### 3.4. Защита секретов, токенов и промптов в логах и ответах об ошибках — **`PASS`**
- Стандартный `uvicorn.access` отключён; HTTP-middleware логирует только `method`, `path`, `status_code`, `duration_ms`, `request_id`.
- `RedactingFilter` и `JsonFormatter` (`backend/app/core/logging.py`) рекурсивно маскируют поля `password*`, `*secret*`, `*token*`, `*cookie*`, `*api_key*`, `prompt`, `content`, а также строковые паттерны `Bearer ...`, `novalab_session=...`, `inv_...` (включая токен в URL `/api/v1/invites/inv_.../accept`) и `sk-...` значением `[REDACTED]`.
- Обработчик `RequestValidationError` (`backend/app/core/errors.py`) удаляет сырой пользовательский ввод (`input`) из ошибок валидации Pydantic, исключая эхо-утечку паролей, инвайт-кодов и промптов в ответах `400 VALIDATION_ERROR`. Необработанные исключения возвращают клиенту обезличенный конверт `500 INTERNAL_ERROR` без стектрейсов и параметров БД.

---

## 4. Вердикт

Замечаний уровня `Critical`, `High` или `Medium` **не обнаружено**. Реализация `TASK-002` полностью соответствует `ADR-001`, `db-schema.md`, `api-contracts.md` и правилам безопасности/бюджета.

- **Статус приёмки `40`:** **`PASS`** — ветка `feat/be-TASK-002` рекомендована роли `00` к архитектурному ревью и `squash merge` в `main`.
