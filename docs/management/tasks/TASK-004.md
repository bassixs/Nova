# TASK-004: Актуализация регламентов, контрактов Спринта 2 и постановка задач (`TASK-005..007`)

- **Статус:** `DONE`
- **Исполнитель:** `00` (Главный инженер / Архитектор)
- **Ветка:** `docs/TASK-004`
- **Бюджет времени (оценка PO/00):** <= 2 ч
- **Зависимости:** Утверждённый PO и CTO план Спринта 2 (`2026-12-02`)

## 1. Цель и скоуп
Синхронизировать всю нормативную, продуктовую и архитектурную документацию перед параллельным запуском Спринта 2:
1. Устранить противоречия между `AGENTS.md`, `.agents/rules/*` и утверждённым `ADR-001`.
2. Зафиксировать в `decision-log.md` (`D-12..D-15`) и `prd-alpha-0.1.md` новую визуальную концепцию (**Plumar + Mirage**, собственный визуальный язык NOVA LAB), 3 режима (`Интеллектуальный ввод`, `NOVA LAB`, `NOVA PRO`), руководство PO + CTO (ChatGPT), разделение визуальной и технической приёмки и запрет самоприёмки для `ops/infra`-задач `40`.
3. Пометить `docs/design/design-system.md` (v0.1) как **`DEPRECATED`** (по прямому поручению PO/CTO) с полным сохранением истории `TASK-001`, кода и `AUDIT-001.md`.
4. Закрепить в `db-schema.md` и `api-contracts.md` финансовое усиление `Circuit Breaker` (консервативное резервирование, `Idempotency-Key`, `unknown_outcome`, `overage_rub`, раздельный учёт `mock`/`live`) и контракт детерминированного роутера `POST /api/v1/workspaces/{workspace_id}/router/classify`.
5. Оформить задачи `TASK-005` (`10`), `TASK-006` (`40`) и `TASK-007` (`20`, статус `BLOCKED` до визуального задания PO/CTO) и обновить `docs/00_INDEX.md` и `docs/management/risks.md`.

## 2. Out of Scope
- Любые правки кода в `backend/`, `frontend/`, `infra/`, `tests/e2e/`.
- Запуск `live`-генераций AITunnel или самостоятельное проектирование макетов UI 2.0.

## 3. Разрешённые пути (Write-доступ)
- `AGENTS.md`, `.agents/**`, `docs/00_INDEX.md`, `docs/product/**`, `docs/architecture/**`, `docs/management/**`
- `docs/design/design-system.md` *(точечная вставка заголовка `DEPRECATED` по прямому поручению PO/CTO)*

## 4. Источники правды
- Постановление PO и CTO по плану Спринта 2 (`2026-12-02`).
- [ADR-001](../../architecture/adr/ADR-001-tech-stack.md)

## 5. Критерии приёмки (Definition of Done)
- [x] Противоречия `AGENTS.md` / правил с `ADR-001` сняты.
- [x] `design-system.md` помечен `DEPRECATED` без удаления истории `TASK-001`.
- [x] `db-schema.md` и `api-contracts.md` обновлены (усиление `Circuit Breaker` и контракт `router/classify`).
- [x] `TASK-005`, `TASK-006`, `TASK-007`, `risks.md` и `00_INDEX.md` оформлены и актуализированы.
- [x] Все `.agents/rules/*.md` и `.agents/skills/*/SKILL.md` прошли проверку валидности YAML frontmatter.

## 6. Отчёт исполнителя (`00`)
- **Ветка и коммиты:** `docs/TASK-004` → `squash merge` в `main`.
- **Изменённые файлы:** `AGENTS.md`, `.agents/rules/01..04`, `.agents/skills/{backend-feature,frontend-ui,qa-browser-audit}/SKILL.md`, `docs/design/design-system.md` (только шапка `DEPRECATED`), `docs/product/{decision-log,prd-alpha-0.1}.md`, `docs/architecture/{db-schema,api-contracts}.md`, `docs/management/{risks.md,tasks/TASK-004..007.md}`, `docs/00_INDEX.md`.
- **Результаты проверок:** валидация YAML frontmatter `4/4 rules` + `5/5 skills` (`VALID=True`), `git diff` подтверждает отсутствие изменений в `backend/`, `frontend/`, `infra/`, `tests/e2e/`.
