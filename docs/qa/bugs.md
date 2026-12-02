# Реестр дефектов (`bugs.md`)

> Ведёт роль `40` (QA / Безопасность / Аудит). При статусе `FAIL` в `AUDIT-XXX.md` каждый найденный дефект фиксируется здесь с идентификатором `BUG-XXX` и передаётся ответственной роли в ветку `fix/BUG-XXX`.

## Классификация Severity
- **Critical (Blocker):** утечка секретов, обход `workspace_id`/ролей, сбой Circuit Breaker, платные вызовы AITunnel в тестах, потеря данных, падение ключевого сценария.
- **High:** нарушение контракта `api-contracts.md`, отсутствие одного из 4 состояний UI или баннера ПДн, серьёзный сбой в `/browser`.
- **Medium:** некритичные визуальные отклонения от `design-system.md` или edge-case без блокировки сценария.
- **Low:** косметические правки текста/отступов.

## Сводная таблица дефектов

| ID | Связанная задача / Аудит | Severity | Модуль / Роль | Краткое описание | Статус | Ветка фикса |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `BUG-001` | `TASK-005` / `AUDIT-005` | `Critical` | `backend` / `10` | Повторный `reserve()` с активным `idempotency_key` (`reserved`) не возвращает `409 IDEMPOTENCY_CONFLICT` и не отличает replay от новой брони (риск двойного платного вызова) | `OPEN` | `feat/be-TASK-005` |
| `BUG-002` | `TASK-005` / `AUDIT-005` | `Critical` | `backend` / `10` | Отрицательные `prompt_tokens`/`completion_tokens`/`units` в `settle()` записывают отрицательную `actual_cost_rub` (обход лимитов); `Decimal('NaN')` обходит проверку `< 0` | `OPEN` | `feat/be-TASK-005` |
| `BUG-003` | `TASK-005` / `AUDIT-005` | `Critical` | `backend` / `10` | AB-BA deadlock в PostgreSQL между `settle(live)` и `reserve(live)` / `sweep_stale_reservations()` из-за обратного порядка блокировок | `OPEN` | `feat/be-TASK-005` |
| `BUG-004` | `TASK-005` / `AUDIT-005` | `High` | `backend` / `10` | При `settle(..., auto_commit=False)` и rollback внешней транзакции откатывается `system_limits.emergency_stop = True` | `OPEN` | `feat/be-TASK-005` |

---

## Зарегистрированные дефекты

### BUG-001: Повторный `reserve()` с активным `idempotency_key` допускает двойной платный вызов провайдера
- **Задача / Аудит:** `TASK-005` / `AUDIT-005`
- **Severity:** `Critical`
- **Ответственная роль:** `10`
- **Статус:** `OPEN`
- **Файл / строки:** `backend/app/services/circuit_breaker.py:237-255, 350-379`
- **Шаги воспроизведения:**
  1. Вызвать `circuit_breaker.reserve(..., idempotency_key="inflight-key-1")` — создаётся запись со статусом `reserved`.
  2. Пока запись в статусе `reserved` (операция выполняется), повторно вызвать `reserve(..., idempotency_key="inflight-key-1")` с теми же параметрами.
- **Ожидаемый результат:** возврат `409 IDEMPOTENCY_CONFLICT` для параллельной незавершённой операции (`api-contracts.md` §1.2) либо явный признак replay, исключающий повторный вызов провайдера.
- **Фактический результат:** возвращается тот же объект `UsageLedger(status='reserved')`, неотличимый от новой брони (`indistinguishable_from_new=True`).

### BUG-002: Отрицательные токены/единицы в `settle()` записывают отрицательную стоимость; `NaN`/`Infinity` ломают валидацию
- **Задача / Аудит:** `TASK-005` / `AUDIT-005`
- **Severity:** `Critical`
- **Ответственная роль:** `10`
- **Статус:** `OPEN`
- **Файл / строки:** `backend/app/services/circuit_breaker.py:97-112, 273, 553-579`
- **Шаги воспроизведения:**
  1. Зарезервировать `10.0000 ₽` и вызвать `settle(session, ledger.id, prompt_tokens=-1_000_000, completion_tokens=-1_000_000)` (или `units=-10` для image).
  2. Передать `estimated_cost_rub=Decimal("NaN")` в `reserve()`.
- **Ожидаемый результат:** `400 VALIDATION_ERROR` на любые отрицательные токены/единицы и нечисловые (`NaN`/`Infinity`) суммы.
- **Фактический результат:** `settle()` успешно фиксирует `actual_cost_rub=-75.0000` (`-15.0000` для image), уменьшая суммарный учтённый расход; `Decimal("NaN")` вызывает необработанный `decimal.InvalidOperation`.

### BUG-003: AB-BA Deadlock между `settle(live)` и `reserve(live)` / `sweep_stale_reservations()`
- **Задача / Аудит:** `TASK-005` / `AUDIT-005`
- **Severity:** `Critical`
- **Ответственная роль:** `10`
- **Статус:** `OPEN`
- **Файл / строки:** `backend/app/services/circuit_breaker.py:283, 381, 539-592`
- **Шаги воспроизведения:**
  1. Иметь просроченную запись `usage_ledger` в `provider_mode='live'` (`status='reserved'`, `expires_at < now`).
  2. Одновременно запустить `settle(live)` по этой записи (берёт `FOR UPDATE` на `usage_ledger`, затем `pg_advisory_xact_lock(1, 1)`) и `reserve(live)` (берёт `pg_advisory_xact_lock(1, 1)`, затем `sweep_stale_reservations()` → `UPDATE usage_ledger`).
- **Ожидаемый результат:** единый порядок блокировок без взаимной блокировки.
- **Фактический результат:** воспроизведён `DBAPIError: deadlock detected` на PostgreSQL 16.

### BUG-004: Откат `system_limits.emergency_stop` при rollback внешней транзакции (`auto_commit=False`)
- **Задача / Аудит:** `TASK-005` / `AUDIT-005`
- **Severity:** `High`
- **Ответственная роль:** `10`
- **Статус:** `OPEN`
- **Файл / строки:** `backend/app/services/circuit_breaker.py:588-614`
- **Шаги воспроизведения:**
  1. Вызвать `settle(..., actual_cost_rub=Decimal("2500.0000"), auto_commit=False)` для `provider_mode='live'`.
  2. Выполнить `await session.rollback()` (имитация ошибки внешней бизнес-транзакции).
- **Ожидаемый результат:** срабатывание `emergency_stop = True` сохраняется в БД независимо от отката внешней транзакции.
- **Фактический результат:** `system_limits.emergency_stop` откатывается в `False`.

## Шаблон карточки дефекта

```markdown
### BUG-XXX: <Краткое название>
- **Задача / Аудит:** `TASK-XXX` / `AUDIT-XXX`
- **Severity:** `Critical` | `High` | `Medium` | `Low`
- **Ответственная роль:** `10` | `20` | `40`
- **Статус:** `OPEN` | `IN_PROGRESS` | `FIXED` | `VERIFIED`
- **Шаги воспроизведения:**
  1. ...
  2. ...
- **Ожидаемый результат:** ...
- **Фактический результат:** ...
- **Доказательства (логи / консоль / скриншот):** ...
```
