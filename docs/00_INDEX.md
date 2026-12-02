# NOVA LAB — Индекс проекта (`00_INDEX`)

- **Продукт:** NOVA LAB (Альфа 0.1) — универсальная ИИ-платформа (B2C / B2B / B2G, приоритет GovDigital, старт валидации — Калужская область).
- **Репозиторий:** `https://github.com/bassixs/Nova.git`
- **Руководство:** **PO** (Основатель) + **CTO / Главный продюсер** (ChatGPT); **Главный инженер (`00`):** Antigravity.
- **Дедлайн Альфы 0.1:** 31 декабря 2026 года.
- **Бюджет:** <= 5 000 ₽ (глобальный потолок AITunnel в `system_limits`: **2 500 ₽**, `live`-генерации запрещены до приёмки `TASK-005`) | **Ресурс основателя:** ~2 ч/день (~14 ч/неделю).

## Текущий статус
- **Этап:** Спринт 2 — синхронизация регламента и контрактов (`TASK-004`) завершена; открыты параллельные задачи `TASK-005` (`10`) и `TASK-006` (`40`) в отдельных `git worktree`.
- **Ограничение:** `TASK-007` (`20`) в статусе **`BLOCKED`** — ожидает подробного визуального задания от CTO и PO; масштабная переработка Frontend до визуального согласования запрещена.

## Реестр задач

### Спринт 1 (базовый контур — закрыт)
| Задача | Исполнитель | Ветка | Статус | Примечание |
| :--- | :---: | :--- | :---: | :--- |
| [TASK-001](./management/tasks/TASK-001.md) | `20` | `feat/fe-TASK-001` | `DONE` | Технически сохранено ([AUDIT-001](./qa/test-reports/AUDIT-001.md) `PASS`, слой `api/state/lib` переиспользуется); визуал v0.1 отклонён PO (`D-12`). |
| [TASK-002](./management/tasks/TASK-002.md) | `10` | `feat/be-TASK-002` | `DONE` | Backend-ядро, БД, `invite_only`, `Circuit Breaker` ([AUDIT-002](./qa/test-reports/AUDIT-002.md) `PASS`). |
| [TASK-003](./management/tasks/TASK-003.md) | `40` | `ops/TASK-003` | `DONE` | Базовый Docker Compose, Nginx, `.env.example`, каркас E2E. |

### Спринт 2 (активные и запланированные задачи)
| Задача | Исполнитель / Модель | Ветка (`worktree`) | Разрешённые пути | Зависимости | Статус |
| :--- | :--- | :--- | :--- | :--- | :---: |
| [TASK-004](./management/tasks/TASK-004.md) | `00` | `docs/TASK-004` | `AGENTS.md`, `.agents/`, `docs/` | Решение PO/CTO | `DONE` |
| [TASK-005](./management/tasks/TASK-005.md) | `10` (Claude Sonnet 5.5 Thinking) | `feat/be-TASK-005` | `backend/**` (+ блок 6 `TASK-005.md`) | `TASK-004` | `TODO` |
| [TASK-006](./management/tasks/TASK-006.md) | `40` (Gemini 4 Carbon High) | `ops/TASK-006` | `.github/workflows/**`, `infra/**`, `tests/e2e/**`, `docs/ops/**`, `docs/qa/bugs.md` (+ блок 6 `TASK-006.md`) | `TASK-004` | `TODO` |
| [TASK-007](./management/tasks/TASK-007.md) | `20` (Claude Opus 5.5 Thinking) | `feat/fe-TASK-007` | `docs/design/**` (+ блок 6 `TASK-007.md`) | `TASK-004` + визуальное задание PO/CTO | `BLOCKED` |

*(Волна 2 — в проекте после гейтов Волны 1: `TASK-008` для `10` после `TASK-005`; `TASK-009` для `20` после визуального `APPROVE` по `TASK-007`.)*

## Карта ключевых документов
| Документ | Назначение | Владелец |
| :--- | :--- | :--- |
| [AGENTS.md](../AGENTS.md) | Регламент отдела, матрица полномочий (PO/CTO/`00`/`10`/`20`/`40`), разделённая приёмка | `00` |
| [decision-log.md](./product/decision-log.md) | Утверждённые решения PO/CTO (`D-01..D-15`) и смета 5 000 ₽ | PO / CTO / `00` |
| [prd-alpha-0.1.md](./product/prd-alpha-0.1.md) | Скоуп Альфы 0.1, 3 режима, навигация, Stretch Goal, 7 критериев приёмки | `00` |
| [ADR-001-tech-stack.md](./architecture/adr/ADR-001-tech-stack.md) | Утверждённый стек, `invite_only`, `global_budget_cap_rub = 2500.00` | `00` |
| [db-schema.md](./architecture/db-schema.md) | Схема PostgreSQL 16 (11 таблиц) и усиленный протокол `Circuit Breaker` | `00` |
| [api-contracts.md](./architecture/api-contracts.md) | Контракты `/api/v1`, `Idempotency-Key`, SSE и детерминированный роутер (`router/classify`) | `00` |
| [risks.md](./management/risks.md) | Реестр ключевых рисков (`R-01..R-11`) и меры митигации | `00` |
| [bugs.md](./qa/bugs.md) | Реестр дефектов | `40` |
| [design-system.md](./design/design-system.md) | `DEPRECATED` — визуал v0.1 (`TASK-001`) отклонён PO; история сохранена | `20` |
| `docs/design/ux-architecture-2.0.md`, `design-system-2.0.md` | Новая UX/UI система 2.0 (Plumar + Mirage) — создаётся в `TASK-007` | `20` |

## Состав инженерного отдела
- `00` — Главный инженер / Системный архитектор (`AGENTS.md`, `.agents/`, `docs/00_INDEX.md`, `docs/architecture/`, `docs/management/`, `docs/product/`)
- `10` — Backend, БД, AITunnel, Биллинг (`backend/`)
- `20` — Frontend, UX/UI, Дизайн-система (`frontend/`, `docs/design/`)
- `40` — QA, Безопасность, Аудит, DevOps (`tests/e2e/`, `infra/`, `docs/qa/`, `docs/ops/`, `.github/workflows/` по `TASK-006`)
