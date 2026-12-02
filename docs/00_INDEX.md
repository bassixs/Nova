# NOVA LAB — Индекс проекта (`00_INDEX`)

- **Продукт:** NOVA LAB (Альфа 0.1) — универсальная ИИ-платформа (B2C / B2B / B2G, приоритет GovDigital, старт валидации — Калужская область).
- **Репозиторий:** `https://github.com/bassixs/Nova.git`
- **Дедлайн Альфы 0.1:** 31 декабря 2026 года.
- **Бюджет:** <= 5 000 ₽ (глобальный потолок AITunnel в `system_limits`: **2 500 ₽**) | **Ресурс основателя:** ~2 ч/день (~14 ч/неделю).

## Текущий статус
- **Этап:** Спринт 1 — `ADR-001` утверждён PO, спецификации БД и API-контрактов зафиксированы; открыты 3 параллельные задачи (`TASK-001`, `TASK-002`, `TASK-003`).
- **Следующий шаг / ожидание:** запуск ролей `20` (`TASK-001`), `10` (`TASK-002`) и `40` (`TASK-003`) в изолированных ветках.

## Активные задачи Спринта 1 (без пересечения путей)

| Задача | Исполнитель / Модель | Ветка | Разрешённые пути | Статус |
| :--- | :--- | :--- | :--- | :---: |
| [TASK-001](./management/tasks/TASK-001.md) | `20` (Claude Opus 5.5 Thinking) | `feat/fe-TASK-001` | `docs/design/`, `frontend/` | `TODO` |
| [TASK-002](./management/tasks/TASK-002.md) | `10` (Claude Sonnet 5.5 Thinking) | `feat/be-TASK-002` | `backend/` | `TODO` |
| [TASK-003](./management/tasks/TASK-003.md) | `40` (Gemini 4 Carbon High) | `ops/TASK-003` | `infra/`, `tests/e2e/`, `docs/ops/`, `docs/qa/`, `.env.example` | `TODO` |

## Карта ключевых документов
| Документ | Назначение | Владелец |
| :--- | :--- | :--- |
| [AGENTS.md](../AGENTS.md) | Регламент отдела, роли, владение папками, матрица полномочий | `00` |
| [decision-log.md](./product/decision-log.md) | Утверждённые решения PO (`D-01..D-11`) и смета 5 000 ₽ | PO / `00` |
| [prd-alpha-0.1.md](./product/prd-alpha-0.1.md) | Скоуп Альфы 0.1, Stretch Goal, Out of Scope, 7 критериев приёмки | `00` |
| [ADR-001-tech-stack.md](./architecture/adr/ADR-001-tech-stack.md) | Утверждённый стек, `invite_only`, `global_budget_cap_rub = 2500.00` | `00` |
| [db-schema.md](./architecture/db-schema.md) | Схема PostgreSQL 16 (11 таблиц) и протокол `Circuit Breaker` | `00` |
| [api-contracts.md](./architecture/api-contracts.md) | Контракты `/api/v1`, коды ошибок и спецификация SSE | `00` |
| [risks.md](./management/risks.md) | Реестр ключевых рисков и меры митигации | `00` |
| [bugs.md](./qa/bugs.md) | Реестр дефектов | `40` |
| `docs/design/design-system.md` | Дизайн-система Dark Theme (создаётся в `TASK-001`) | `20` |

## Состав инженерного отдела
- `00` — Главный инженер / Системный архитектор (`AGENTS.md`, `.agents/`, `docs/00_INDEX.md`, `docs/architecture/`, `docs/management/`, `docs/product/`)
- `10` — Backend, БД, AITunnel, Биллинг (`backend/`)
- `20` — Frontend, UX/UI, Дизайн-система (`frontend/`, `docs/design/`)
- `40` — QA, Безопасность, Аудит, DevOps (`tests/e2e/`, `infra/`, `docs/qa/`, `docs/ops/`)
