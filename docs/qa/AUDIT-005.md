# AUDIT-005: Независимая приёмка финансовой безопасности (`TASK-005`)

- **Задача:** [TASK-005](../management/tasks/TASK-005.md) — Финансовое усиление `Circuit Breaker` (консервативный резерв, идемпотентность, `unknown_outcome` и сверка)
- **Проверяемая ветка:** `feat/be-TASK-005` (базовый `main`: `c4346a4`)
- **Проверенные коммиты:**
  - `0142920` — `feat(be/TASK-005): harden Circuit Breaker with idempotency, unknown_outcome, and migration 0002`
  - `fc21b19` — `docs(task): fill execution report for TASK-005`
- **Аудитор:** роль `40` (QA / Безопасность / Аудит / DevOps)
- **Дата аудита:** `2026-12-02`
- **Среда и режим:** изолированный `git worktree`, Python `3.12.7`, реальная PostgreSQL 16 (`pgserver`), строго `AI_PROVIDER_MODE=mock` (`AITUNNEL_API_KEY=""`, `0` реальных сетевых вызовов AITunnel)
- **Итоговый вердикт:** **`FAIL`** — ветка возвращается агенту `10` на исправление 4 блокирующих дефектов (`BUG-001`..`BUG-004`).

---

## 1. Проверка ветки, границ владения и базовых прогонов

- **Доступность коммитов и дифф (`git diff --name-status c4346a4...feat/be-TASK-005`):** оба коммита (`0142920`, `fc21b19`) доступны на `feat/be-TASK-005` поверх `main` `c4346a4`. Изменены 7 файлов строго в `backend/**` и секция 6 в `docs/management/tasks/TASK-005.md`. Правки в чужих папках и реальные вызовы AITunnel отсутствуют.
- **`ruff check .`** (по всему `backend/`, включая `alembic/` и `tests/`): **`All checks passed!`** (`0` ошибок).
- **`AI_PROVIDER_MODE=mock pytest -v`**: **`21 passed in 17.80s`** (`0` failed, `0` skipped).
- **Миграция `0002` (на чистой БД и с существующими данными):** `upgrade 0001 -> 0002` сохраняет существующие записи `usage_ledger`; чистый цикл `downgrade 0002 -> 0001 -> upgrade 0002` проходит без ошибок.

---

## 2. Матрица результатов 15 обязательных проверок

| № | Обязательная проверка | Статус | Фактический результат (по коду и adversarial-пробам) |
| :-: | :--- | :---: | :--- |
| 1 | Одновременное резервирование несколькими запросами | **`PASS`** | 15 параллельных `reserve()` по `3.3333 ₽` при лимите `10.0000 ₽`: ровно 3 `ok`, 12 `LIMIT_EXCEEDED_USER`. `pg_advisory_xact_lock` в порядке `global → workspace → user` исключает гонку. |
| 2 | Попытка превышения глобального, командного и пользовательского лимитов | **`PASS`** | Точная граница `0.0001 ₽` соблюдена (`spent + est == limit` пропускается, `+ 0.0001` отклоняется с `429 LIMIT_EXCEEDED_USER` / `WORKSPACE` / `GLOBAL` при `2500.0000`). |
| 3 | Повторный запрос с одинаковым `idempotency_key` | **`PARTIAL`** | Новая строка в БД не создаётся (частичный индекс `uq_usage_ledger_idempotency` работает), однако возвращается голый `UsageLedger` без флага `is_replayed` (см. `BUG-001`). |
| 4 | Повторный запрос с одинаковым ключом, но изменёнными параметрами | **`PARTIAL`** | Смена `model_id`, `operation_type`, `max_output_tokens`, `reserved_cost_rub`, `provider_mode` даёт `409 IDEMPOTENCY_CONFLICT`. Однако смена `estimated_prompt_tokens` (`10` vs `12`), округлившаяся через `ROUND_CEILING` к той же сумме `0.0602 ₽`, не вызывает `409 IDEMPOTENCY_CONFLICT` (остаточный риск `Medium`). |
| 5 | Недопущение повторного платного вызова провайдера по идемпотентности | **`FAIL`** | **`BUG-001` (Critical):** при повторном `reserve()` с тем же `idempotency_key`, пока первая операция ещё в `status='reserved'` (in-flight), возвращается тот же `UsageLedger(status='reserved')` без `409 IDEMPOTENCY_CONFLICT` и без флага `created/replayed`. Вызывающий код не отличает дубликат от новой брони и повторно вызовет платного провайдера. |
| 6 | Одновременное выполнение `settle()`, `sweep_stale_reservations()` и `reconcile_release()` | **`FAIL`** | `settle()` vs `reconcile_release()` сериализуются корректно (`['settled', 'CONFLICT']`). **Однако** воспроизведён **`BUG-003` (Critical):** AB-BA deadlock в PostgreSQL между `settle()` в `live` (блокирует строку `usage_ledger FOR UPDATE`, затем берёт `pg_advisory_xact_lock(1, 1)`) и `reserve()` в `live` (`pg_advisory_xact_lock(1, 1)`, затем `sweep_stale_reservations()` → `UPDATE usage_ledger`). |
| 7 | Поздний ответ провайдера после истечения TTL | **`PASS`** | После `expires_at < now` sweep переводит бронь в `unknown_outcome` с сохранением `reserved_cost_rub`, а последующий `settle()` успешно финализирует её в `settled`. |
| 8 | Неизвестный результат операции после сетевой ошибки | **`PASS`** | `mark_unknown_outcome()` переводит в `unknown_outcome`, `settled_at` остаётся `NULL`, `reserved_cost_rub` удерживается во всех лимитах, `release()` запрещён (`409 CONFLICT`). |
| 9 | Превышение фактической стоимости над зарезервированной | **`PASS`** | `settle()` корректно вычисляет `overage_rub = MAX(actual_cost_rub - reserved_cost_rub, 0)` и учитывает полную `actual_cost_rub` в дальнейших расчётах. |
| 10 | Сохранение `emergency_stop` после завершения или отката транзакции | **`FAIL`** | При `auto_commit=True` флаг сохраняется. **Однако** воспроизведён **`BUG-004` (High):** при `settle(..., auto_commit=False)` внутри составной транзакции её `rollback()` откатывает `system_limits.emergency_stop` обратно в `False`. |
| 11 | Изоляция расходов `mock` и `live` | **`PASS`** | Все выборки, sweep, `emergency_stop` и дашборд `/usage` строго изолированы по `provider_mode`. Достижение `2500.0000 ₽` в `mock` не влияет на `live` и не включает `emergency_stop`. |
| 12 | Невозможность повторного списания или неправомерного освобождения | **`PASS`** | Повторные `settle`/`release`/`reconcile_release` из `settled` или `released`, `release` из `unknown_outcome`, `reconcile_release` из `reserved` или с пустым `reconciliation_note` корректно отклоняются (`409`/`400`). |
| 13 | Корректность миграции `0002`, включая существующие данные | **`PASS`** | `upgrade 0001 -> 0002` сохраняет существующие строки `usage_ledger` (`overage_rub=0`, `expires_at=NULL`, `sweep` обрабатывает `expires_at IS NULL`). При наличии строк `unknown_outcome` `downgrade` безопасно блокируется `CHECK`-ограничением (`IntegrityError`), не допуская тихой потери удержаний. |
| 14 | Соответствие статуса `unknown_outcome` документации и API-контрактам | **`PASS`** | `VARCHAR(32)` + `CHECK` в БД/модели, удержание в `_effective_cost_expr()` и `GET /api/v1/workspaces/{id}/usage` (`quotas.*_spent_rub`) соответствуют `db-schema.md` и `api-contracts.md`. |
| 15 | Расчёт стоимости при ошибочных, отрицательных и предельных значениях | **`FAIL`** | **`BUG-002` (Critical):** `calculate_actual_cost_rub()` и `settle()` принимают отрицательные `prompt_tokens`/`completion_tokens`/`units` и записывают отрицательную `actual_cost_rub` (`-75.0000`, `-15.0000`), уменьшая учтённый расход (обход бюджета!). Кроме того, `Decimal('NaN')` / `Decimal('Infinity')` обходят проверку `< Decimal('0')` и вызывают необработанный `decimal.InvalidOperation`. |

---

## 3. Выявленные дефекты (зарегистрированы в `docs/qa/bugs.md`)

### `BUG-001` — `Critical` (Blocker): Повторный `reserve()` с активным `idempotency_key` допускает двойной платный вызов провайдера
- **Файл и строки:** `backend/app/services/circuit_breaker.py:237-255`, `backend/app/services/circuit_breaker.py:350-379`
- **Суть:** `reserve()` возвращает голый объект `UsageLedger` и при совпадении параметров для уже существующей записи в `status == 'reserved'` (или `unknown_outcome`) просто возвращает ту же запись, не выбрасывая `409 IDEMPOTENCY_CONFLICT` (в нарушение `api-contracts.md` §1.2, строка 51: *«или параллельной незавершённой операцией»*) и не сообщая вызывающему коду, создана ли бронь заново.
- **Воспроизведение:** два вызова `reserve(..., idempotency_key='inflight-key-1')` подряд/параллельно оба возвращают `UsageLedger(status='reserved')` (`indistinguishable_from_new=True`).
- **Рекомендация к исправлению:** для `existing.status in ('reserved', 'unknown_outcome')` возвращать `409 IDEMPOTENCY_CONFLICT` (согласно `api-contracts.md`), а для остальных сценариев возвращать структуру `ReserveResult(ledger, is_replayed)` (или явный контракт запрета повторного вызова провайдера).

### `BUG-002` — `Critical` (Blocker): Отрицательные токены/единицы в `settle()` приводят к отрицательной `actual_cost_rub` и обходу лимитов; `NaN`/`Infinity` ломают валидацию
- **Файл и строки:** `backend/app/services/circuit_breaker.py:97-112` (`calculate_actual_cost_rub`), `backend/app/services/circuit_breaker.py:273`, `backend/app/services/circuit_breaker.py:553-579` (`settle`)
- **Суть:** при `actual_cost_rub=None` `settle()` вызывает `calculate_actual_cost_rub()` без проверки `prompt_tokens >= 0`, `completion_tokens >= 0`, `units >= 0`. Передача `prompt_tokens=-1_000_000, completion_tokens=-1_000_000` записала в БД `actual_cost_rub = -75.0000`, а `units=-10` — `actual_cost_rub = -15.0000`, что уменьшает сумму `_effective_cost_expr()`. Передача `Decimal('NaN')` обходит `< Decimal('0')` и вызывает необработанный `InvalidOperation`.
- **Рекомендация к исправлению:** добавить строгую валидацию (`>= 0`, `is_finite()`, верхняя граница `Numeric(12, 4)`) в `estimate_max_cost_rub`, `calculate_actual_cost_rub`, `reserve` и `settle`, плюс DB `CHECK`-ограничения `>= 0` на `reserved_cost_rub`, `actual_cost_rub`, `overage_rub`, `prompt_tokens`, `completion_tokens`, `units`.

### `BUG-003` — `Critical` (Blocker): AB-BA Deadlock между `settle(live)` и `reserve(live)` / `sweep_stale_reservations()`
- **Файл и строки:** `backend/app/services/circuit_breaker.py:283, 381` vs `backend/app/services/circuit_breaker.py:539-592`
- **Суть:** в `reserve()` сначала берётся `pg_advisory_xact_lock(1, 1)` (строка 283), затем `sweep_stale_reservations()` обновляет просроченные строки `usage_ledger` (строка 381). В `settle()` при `provider_mode='live'` сначала берётся строчная блокировка `SELECT ... FROM usage_ledger ... FOR UPDATE` (строка 541), а затем `pg_advisory_xact_lock(1, 1)` (строка 589).
- **Воспроизведение:** на реальной PostgreSQL 16 воспроизведён `DBAPIError: deadlock detected` (`deadlock_detected=True`), приводящий к откату `settle()` и потере фиксации фактического расхода/`emergency_stop`.
- **Рекомендация к исправлению:** соблюдать единый глобальный порядок блокировок во всех функциях (`pg_advisory_xact_lock(LOCK_NS_GLOBAL, 1)` **до** `SELECT ... FROM usage_ledger ... FOR UPDATE` в `settle()`).

### `BUG-004` — `High` (Blocker): Откат `system_limits.emergency_stop` при rollback транзакции с `settle(..., auto_commit=False)`
- **Файл и строки:** `backend/app/services/circuit_breaker.py:588-614`
- **Суть:** `limits.emergency_stop = True` записывается в ту же `AsyncSession`, что и вызывающая транзакция. При вызове `settle(..., auto_commit=False)` и последующем откате внешней транзакции `system_limits.emergency_stop` возвращается в `False` (воспроизведено на PostgreSQL 16).
- **Рекомендация к исправлению:** фиксировать `system_limits.emergency_stop = True` в отдельной автономной транзакции (через отдельное соединение/сессию) либо запретить `auto_commit=False` для `settle()` и гарантировать независимую запись аварийного рубильника.

---

## 4. Проверка невозможности обхода `Circuit Breaker` будущей интеграцией AITunnel

- В текущей ветке `feat/be-TASK-005` клиент `AITunnelProvider` и генерационные эндпоинты (`messages/stream`, `scenarios/*/run`, `images/generate`) **отсутствуют** (по скоупу они реализуются в `TASK-008`).
- Следовательно, на этапе `TASK-005` **невозможно технически доказать**, что будущий адаптер AITunnel не сможет обойти `Circuit Breaker`.
- **Обязательное условие допуска к `live`:** после реализации `TASK-008` и **строго до активации `AI_PROVIDER_MODE=live`** требуется повторный независимый аудит (`AUDIT-008` / pre-live security gate) с проверкой архитектурного инварианта: ни один вызов `AITunnelProvider` невозможен без предварительного токена/резерва из `Circuit Breaker` и обработки `Idempotency-Key` + `unknown_outcome`.

---

## 5. Остаточные риски (неблокирующие замечания)

1. **`Medium` — Коллизия параметров при одинаковом `ROUND_CEILING` (`circuit_breaker.py:363-369`):** `same_params` не проверяет `estimated_prompt_tokens`, `units` или хеш параметров запроса; два разных запроса с близким числом токенов (`10` и `12`) округляются к одной цене `0.0602 ₽` и проходят без `409 IDEMPOTENCY_CONFLICT`.
2. **`Low` — Некоммитящий `UPDATE` в read-only `GET`-эндпоинтах (`circuit_breaker.py:717, 758`):** `get_user_limits_summary()` и `get_workspace_usage_dashboard()` вызывают `sweep_stale_reservations()` без `commit()`, создавая кратковременную блокировку строк `usage_ledger` с последующим откатом.
3. **`Low` — Откат миграции `0002` при наличии `unknown_outcome`:** `alembic downgrade 20261202_0001` завершается `IntegrityError`, если в БД есть записи `unknown_outcome` (безопасное fail-closed поведение, рекомендуется зафиксировать в runbook).

---

## 6. Итоговый вердикт и дальнейшие действия

- **Вердикт:** **`FAIL`**
- **Действие:** вернуть `TASK-005` агенту **`10`** на устранение `BUG-001`, `BUG-002`, `BUG-003` и `BUG-004` с добавлением регрессионных тестов, после чего провести повторный аудит `40`.
- Ветка в `main` не вливалась, статус `DONE` не присваивался. Отчёт передаётся главному инженеру **`00`** и **CTO**.
