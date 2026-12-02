---
name: backend-feature
description: "Использовать роли 10 при реализации любой backend-задачи в backend/: проверка контракта, git worktree, миграции Alembic, изоляция workspace_id, AITunnel Adapter + Circuit Breaker и mock-тесты."
---

# Навык `backend-feature` (для роли `10`)

## Предусловия
- На руках есть утверждённый `docs/management/tasks/TASK-XXX.md` с исполнителем `10`.
- Целевой стек утверждён в `docs/architecture/adr/ADR-001-tech-stack.md`, схема БД — в `docs/architecture/db-schema.md`, контракты — в `docs/architecture/api-contracts.md`.

## Чек-лист выполнения
1. **Изоляция ветки (`git worktree`):** работать в отдельном `git worktree` и ветке `feat/be-TASK-XXX` (или `fix/BUG-XXX`) от актуального `main`. Работать **только** внутри `backend/` (и блока 6 `TASK-XXX.md` при сдаче).
2. **Contract-First:** сверить эндпоинты, схемы запросов/ответов, заголовки (`Idempotency-Key`), коды ошибок и стриминг с `docs/architecture/api-contracts.md`. При несогласованности — остановиться и запросить обновление контракта у `00`.
3. **Схема БД и миграции:** оформить все изменения схемы строго через версионированную миграцию Alembic; проверить обратимость (`alembic upgrade head -> downgrade ... -> upgrade head`).
4. **Безопасность и изоляция:**
   - Секреты читать только из `.env` / окружения; при добавлении переменных запросить обновление `.env.example`.
   - На **каждом** защищённом эндпоинте проверять аутентификацию, принадлежность к `workspace_id` и роль (`Admin` / `Member`).
5. **Интеграция с AITunnel и финансовые инварианты бюджета:**
   - Вызывать модели строго через слой `Adapter Pattern` + `Model Registry` (без прямых вызовов SDK/HTTP из хендлеров).
   - Встроить проверку 3-уровневого Circuit Breaker (`user -> workspace -> global`) с консервативным резервированием макс. стоимости, идемпотентностью, сохранением резерва в `unknown_outcome` при сетевых ошибках/таймаутах и раздельным учётом `mock` vs `live`.
   - До независимой приёмки `TASK-005` и разрешения PO/CTO любые реальные `live`-генерации запрещены.
6. **Тестирование и отчёт:**
   - Написать unit/integration-тесты на позитивные сценарии, отказ доступа (`workspace_id` / роль), идемпотентность, `unknown_outcome` и срабатывание Circuit Breaker.
   - Прогнать `ruff check app tests` и `pytest` строго с `AI_PROVIDER_MODE=mock` (0 реальных запросов к AITunnel).
   - Передать `00` / заполнить блок 6 в `TASK-XXX.md`: ветка, список файлов, миграции, вывод тестов. Самостоятельно в `main` не мержить.
