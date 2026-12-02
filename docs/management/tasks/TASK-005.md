# TASK-005: Финансовое усиление Circuit Breaker (консервативный резерв, идемпотентность, `unknown_outcome` и сверка)

- **Статус:** `TODO`
- **Исполнитель:** `10` (Backend, рекомендуемая модель: `Claude Sonnet 5.5 Thinking`)
- **Ветка:** `feat/be-TASK-005` *(работать строго в отдельном `git worktree` от актуального `main`)*
- **Бюджет времени (оценка PO/00):** <= 5 ч
- **Зависимости:** `TASK-004` (`DONE`), `docs/architecture/db-schema.md`, `docs/architecture/api-contracts.md`

## 1. Цель и скоуп
Устранить выявленные финансовые риски `Circuit Breaker` и `Usage Ledger` на уровне БД, сервиса и автотестов до подключения каких-либо платных генераций:
1. **Миграция Alembic (`0002`):** привести таблицу `usage_ledger` в соответствие с обновлённой [db-schema.md](../../architecture/db-schema.md):
   - добавить поля `idempotency_key (VARCHAR(128) NULL)`, `max_output_tokens (INTEGER NULL)`, `expires_at (TIMESTAMPTZ NULL)`, `overage_rub (NUMERIC(12, 4) NOT NULL DEFAULT 0)`, `reconciliation_note (TEXT NULL)`;
   - расширить `CHECK` по `status` на `'reserved' | 'settled' | 'released' | 'unknown_outcome'`;
   - создать частичный уникальный индекс `uq_usage_ledger_idempotency` по `(workspace_id, user_id, idempotency_key) WHERE idempotency_key IS NOT NULL`;
   - проверить обратимость (`alembic upgrade head -> downgrade 20261202_0001 -> upgrade head`).
2. **Консервативное резервирование (`reserve`):**
   - добавить хелпер расчёта максимально допустимой стоимости операции (`estimate_max_cost_rub`) по входным токенам + жёсткому `max_output_tokens` (для текста) либо по `unit_price_rub` (для image/video);
   - фиксировать `expires_at = created_at + timedelta(minutes=stale_minutes)`.
3. **Идемпотентность и защита от повторного списания:**
   - при передаче `idempotency_key` в `reserve()` в рамках `(workspace_id, user_id)` возвращать существующую запись `UsageLedger`, если параметры (`model_id`, `operation_type`, `max_output_tokens`, `reserved_cost_rub`) совпадают, либо `409 IDEMPOTENCY_CONFLICT` при расхождении параметров;
   - гарантировать однократность финального списания (`settle` / `release` под `SELECT ... FOR UPDATE` допустимы только из `reserved` или `unknown_outcome`, повторный вызов даёт `409 CONFLICT`).
4. **Обработка неизвестного результата (`unknown_outcome`) и сверка:**
   - просроченные активные брони (`expires_at < now`, `settled_at IS NULL`) переводятся в **`unknown_outcome`** (а **НЕ** в `released`!), продолжая удерживать `reserved_cost_rub` в лимитах;
   - добавить метод `mark_unknown_outcome()` (для сетевых ошибок / разрыва / HTTP-таймаута — HTTP-таймаут не считается доказательством прекращения генерации на стороне провайдера) и метод `reconcile_release()` (для явной административной/верифицированной сверки, если подтверждено отсутствие расхода у провайдера);
   - `settle()` должен принимать как `reserved`, так и `unknown_outcome` (поздний ответ провайдера), списывать фактическую стоимость, фиксировать `overage_rub = MAX(actual_cost_rub - reserved_cost_rub, 0)` и при достижении `global_budget_cap_rub` в `provider_mode='live'` включать `system_limits.emergency_stop = True` в качестве **дополнительной** страховки.
5. **Раздельный учёт `mock` и `live`:** все расчёты, sweep и `GET /api/v1/workspaces/{workspace_id}/usage` фильтруются строго по `provider_mode` и учитывают `reserved` + `unknown_outcome` в активном удержании квоты.
6. **Техдолг из `AUDIT-002` (`Low`):** добавить `known-third-party = ["alembic"]` в `backend/pyproject.toml` (`[tool.ruff.lint.isort]`) и поправить перенос строки > 100 символов в `alembic/versions/20261202_0001_initial_schema.py`, чтобы `ruff check .` проходил полностью.
7. **Автотесты (`pytest`, строго `AI_PROVIDER_MODE=mock`):**
   - консервативный расчёт макс. резерва;
   - идемпотентность (`idempotency_key` повтор с теми же параметрами и `409 IDEMPOTENCY_CONFLICT` при разных);
   - просрочка TTL -> `unknown_outcome` (резерв НЕ обнуляется и продолжает блокировать лимит);
   - `mark_unknown_outcome()` + поздний `settle()` с фиксацией `overage_rub`;
   - автоматический `emergency_stop = True` при достижении `global_budget_cap_rub` в `live` (через mock-тест уровня сервиса без сетевых запросов);
   - защита от повторного `settle`/`release` и строгая изоляция `mock` от `live`.

## 2. Out of Scope (запрещено делать в этой задаче)
- **Реальные платные генерации (`live`) и подключение реального клиента AITunnel** (до независимой приёмки `TASK-005` запрещено).
- Реализация детерминированного роутера `router/classify`, SSE-чатов, 6 сценариев, Images и Академии (это `TASK-008`).
- Правки в `frontend/`, `infra/`, `tests/e2e/`, `docs/architecture/`, `.github/`.

## 3. Разрешённые пути (Write-доступ)
- `backend/**`
- `docs/management/tasks/TASK-005.md` *(только секция 6 «Отчёт исполнителя» при сдаче)*

## 4. Источники правды
- Решения: [decision-log.md](../../product/decision-log.md) (`D-06`, `D-11`, `D-15`)
- Схема БД: [db-schema.md](../../architecture/db-schema.md) (разделы 2.10 и 3)
- Контракты API: [api-contracts.md](../../architecture/api-contracts.md) (разделы 1, 1.2)

## 5. Критерии приёмки (Definition of Done)
- [ ] Миграция `0002` чисто накатывается и откатывается (`alembic upgrade head -> downgrade ... -> upgrade head`) на PostgreSQL 16.
- [ ] `Circuit Breaker` реализует консервативный расчёт, `idempotency_key`, `unknown_outcome` при таймаутах/просрочке, поздний `settle()` с `overage_rub`, доп. страховку `emergency_stop` в `live` и раздельный учёт `mock`/`live`.
- [ ] `ruff check .` (по всему `backend/`, включая `alembic/`) и `AI_PROVIDER_MODE=mock pytest -v` проходят полностью без единой ошибки или пропуска.
- [ ] Реальные вызовы AITunnel отсутствуют (`0` сетевых обращений).
- [ ] Заполнен отчёт исполнителя (секция 6), получен `AUDIT-005.md` (`PASS`) от `40` и проведено ревью `00`.

## 6. Отчёт исполнителя (заполняется перед передачей в `40`)
- **Ветка и коммиты:** ветка `feat/be-TASK-005` (от `main` `c4346a4`); коммит реализации `0142920` (`feat(be/TASK-005): harden Circuit Breaker with idempotency, unknown_outcome, and migration 0002`) + коммит отчёта в `TASK-005.md`.
- **Изменённые файлы:**
  - `backend/pyproject.toml` (`[tool.ruff.lint.isort] known-third-party = ["alembic"]`)
  - `backend/alembic/versions/20261202_0001_initial_schema.py` (перенос строки <= 100 символов)
  - `backend/alembic/versions/20261202_0002_usage_ledger_hardening.py` (миграция `0002`: `idempotency_key`, `max_output_tokens`, `overage_rub`, `reconciliation_note`, `expires_at`, расширение `status` на `unknown_outcome`, частичный `UNIQUE` индекс `uq_usage_ledger_idempotency`)
  - `backend/app/db/models.py` (обновление модели `UsageLedger`)
  - `backend/app/services/circuit_breaker.py` (`estimate_max_cost_rub`, идемпотентность + `409 IDEMPOTENCY_CONFLICT`, `sweep_stale_reservations` -> `unknown_outcome`, `mark_unknown_outcome`, `reconcile_release`, поздний `settle` из `reserved`/`unknown_outcome` с `overage_rub` и авто-`emergency_stop` при достижении `global_budget_cap_rub` в `live`, удержание `unknown_outcome` в лимитах и раздельном учёте `mock`/`live`)
  - `backend/tests/conftest.py` (порядок импортов `alembic` под `isort`)
  - `backend/tests/test_circuit_breaker.py` (обновлён тест TTL-просрочки + добавлены 5 новых тестов)
  - `docs/management/tasks/TASK-005.md` (только секция 6)
- **Результаты тестов (`ruff check .`, миграции, `pytest` в `mock`):**
  - `ruff check .` (по всему `backend/`, включая `alembic/` и `tests/`): `All checks passed!` (0 ошибок).
  - Миграции на PostgreSQL 16.2 (`pgserver`): `alembic upgrade head` -> `alembic downgrade 20261202_0001` -> `alembic upgrade head` — все переходы `Command exited with code 0`.
  - `AI_PROVIDER_MODE=mock pytest -v` (0 реальных обращений к AITunnel): **`21 passed in 38.76s`** (0 failed, 0 skipped), включая тесты консервативного расчёта и `expires_at`, идемпотентности и `409 IDEMPOTENCY_CONFLICT`, просрочки TTL -> `unknown_outcome` и удержания квоты, `mark_unknown_outcome()` + позднего `settle()` с `overage_rub`, запрета повторного `settle`/`release`/`reconcile_release`, авто-`emergency_stop` только в `live` (без сети), и дашборда `GET /api/v1/workspaces/{id}/usage`.
- **Открытые вопросы / ограничения:**
  - Локально тесты и цикл миграции `0002` проверены на эфемерном PostgreSQL 16.2 через `pgserver`.
  - Реальный `live`-клиент AITunnel не подключался (согласно разделу 2 `Out of Scope` до приёмки `TASK-005`).

### Повторная итерация (исправления по `AUDIT-005`, коммит `b2024d1` → передача в `AUDIT-005-R2`)
- **Ветка и коммиты (R2):** ветка `feat/be-TASK-005`; коммит исправлений `3dbe46c` (`fix(be/TASK-005): resolve AUDIT-005 blockers BUG-001..004 and hardening remarks`) + коммит обновления отчёта в `TASK-005.md`.
- **Исправленные дефекты и замечания:**
  - **`BUG-001` (`Critical`) + коллизия округления:** `reserve()` возвращает `ReserveResult(ledger, is_replayed, can_execute)` и хранит SHA-256 `request_fingerprint` по полному нормализованному набору параметров (`provider_mode`, `model_id`, `operation_type`, `estimated_prompt_tokens`, `max_output_tokens`, `units`, `estimated_cost_rub`, `request_payload_hash`). При `idempotency_key` в `reserved` или `unknown_outcome` возвращается `409 IDEMPOTENCY_CONFLICT` (`operation_in_progress` / `operation_outcome_unknown`), при расхождении параметров (включая одинаковую округлённую цену `10` vs `12` токенов) — `409 IDEMPOTENCY_CONFLICT` (`parameters_mismatch`), для завершённых (`settled`/`released`) — `ReserveResult(is_replayed=True, can_execute=False)`.
  - **`BUG-002` (`Critical`):** строгая валидация `prompt_tokens`, `completion_tokens`, `units`, `max_output_tokens`, `estimated_cost_rub`, `actual_cost_rub` (запрет `< 0`, `bool`, `NaN`, `Infinity`, `-Infinity`, переполнений `MAX_INT32` / `MAX_RUB_AMOUNT` → `400 VALIDATION_ERROR`) в `estimate_max_cost_rub()`, `calculate_actual_cost_rub()`, `reserve()` и `settle()`, а также 7 `CHECK`-ограничений в `UsageLedger` и миграции `0002`. При некорректных данных провайдера в `settle()` резерв остаётся удержанным (`status='reserved'`).
  - **`BUG-003` (`Critical`):** зафиксирован и задокументирован единый глобальный порядок блокировок (`pg_advisory_xact_lock(1, 1)` → `workspace` → `user` → `usage_ledger FOR UPDATE` → `system_limits FOR UPDATE`) во всех мутирующих функциях (`reserve`, `settle`, `release`, `mark_unknown_outcome`, `reconcile_release`, `sweep_stale_reservations`).
  - **`BUG-004` (`High`):** все мутирующие финансовые операции работают через `_autonomous_financial_session()` в независимой транзакции; `settle()` атомарно фиксирует расход и `system_limits.emergency_stop = True` (в `live`), сохраняя их даже при `rollback()` внешней бизнес-транзакции.
  - **Доп. замечания:** удалён побочный вызов `sweep_stale_reservations()` из read-only `GET`-методов (`get_user_limits_summary`, `get_workspace_usage_dashboard`); в `downgrade()` миграции `0002` добавлен явный fail-closed guard (`RuntimeError` при наличии строк `unknown_outcome`).
- **Результаты проверок (R2, `AI_PROVIDER_MODE=mock`, PostgreSQL 16.2 через `pgserver`):**
  - `ruff check .` (по всему `backend/`): `All checks passed!` (`0` ошибок).
  - Миграции `0001` → seed + существующая запись → `0002` → guard при `unknown_outcome` (`DOWNGRADE_GUARD_OK`) → сверка → `downgrade 20261202_0001` → `upgrade head` (`MIGRATION_0002_EXISTING_DATA_CYCLE_OK`): успешно.
  - `AI_PROVIDER_MODE=mock pytest -v`: **`24 passed in 16.47s`** (`0` failed, `0` skipped, `0` предупреждений, включая постоянные регрессионные тесты для `BUG-001`..`BUG-004`).
