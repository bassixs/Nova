# TASK-006: GitHub Actions CI, реальный запуск Docker-стека и инструкция защиты `main`

- **Статус:** `TODO`
- **Исполнитель:** `40` (QA / Безопасность / DevOps, рекомендуемая модель: `Gemini 4 Carbon High`)
- **Ветка:** `ops/TASK-006` *(работать строго в отдельном `git worktree` от актуального `main`)*
- **Бюджет времени (оценка PO/00):** <= 4 ч
- **Зависимости:** `TASK-004` (`DONE`), `TASK-001..003` (`DONE` в `main`)

## 1. Цель и скоуп
Вывести инфраструктуру и автопроверки из статуса «проверено статически» в **реально работающий CI и реально собранный/проверенный Docker-стек**:
1. **GitHub Actions CI (`.github/workflows/ci.yml`):**
   - триггеры на `pull_request` (в `main`) и `push` в `main`, `feat/**`, `ops/**`, `fix/**`;
   - во всех job принудительно выставлено `AI_PROVIDER_MODE=mock` и пустой `AITUNNEL_API_KEY`;
   - **Job `backend`:** Python 3.12 + сервис PostgreSQL 16 -> `ruff check app tests` -> `alembic upgrade head && alembic downgrade base && alembic upgrade head` -> `python -m app.cli.seed` (дважды на идемпотентность) -> `pytest -v`;
   - **Job `frontend`:** Node 22 -> `npm ci` -> `npm run typecheck` -> `npm run build`;
   - **Job `docker-smoke`:**
     - `docker compose -f infra/docker-compose.yml config`;
     - `docker run --rm -v "${PWD}/infra/nginx/default.conf:/etc/nginx/conf.d/default.conf:ro" nginx:1.27-alpine nginx -t`;
     - **реальный запуск всего стека:** `docker compose -f infra/docker-compose.yml up -d --build`, `exec backend alembic upgrade head`, `exec backend python -m app.cli.seed`;
     - проверка живых HTTP-эндпоинтов через Nginx: `GET /api/v1/health` (`200`, `ai_provider_mode=mock`, `registration_mode=invite_only`), `GET /internal-media/probe.png` (`404`), E2E `npm run test:guard` + `npm run test:smoke` (`Playwright` против живого контейнера `nginx`), сбор логов при падении и `docker compose down -v`.
2. **Реальная проверка и починка `infra/` / `tests/e2e/`:**
   - Прогнать реальную сборку и запуск Docker-стека (в локальном Docker или на раннере GitHub Actions через PR), исправить выявленные баги в `infra/` (Dockerfile, `docker-compose.yml`, `nginx/default.conf`) и `tests/e2e/` (`smoke.spec.ts` / `package-lock.json` и т.п.).
   - **Важно:** если при реальной сборке или запуске выявлены дефекты в `backend/` или `frontend/` — **не править чужие папки**, а зарегистрировать дефект (`BUG-XXX`) в `docs/qa/bugs.md` и передать владельцу (`10` или `20`).
3. **Инструкция по защите ветки `main` (`docs/ops/branch-protection.md`):**
   - Описать пошаговую настройку Branch Protection / Rulesets для репозитория `https://github.com/bassixs/Nova` **с учётом ограничений текущего тарифа GitHub (Free / личный или организационный публичный/приватный репозиторий)** и точных имён status checks из `.github/workflows/ci.yml` (`backend`, `frontend`, `docker-smoke`).
   - Обновить `docs/ops/local-dev.md` при необходимости (если уточнились команды запуска/миграций).

## 2. Out of Scope (запрещено делать в этой задаче)
- Правки любых файлов в `backend/`, `frontend/`, `docs/design/`, `docs/architecture/`.
- Использование `live`-ключей или реальных вызовов AITunnel в CI/E2E.
- Самоприёмка: роль `40` **не создаёт `AUDIT-006.md` со статусом `PASS`**.

## 3. Разрешённые пути (Write-доступ)
- `.github/workflows/**` *(явное поручение в рамках `TASK-006`)*
- `infra/**`
- `tests/e2e/**`
- `docs/ops/**`
- `docs/qa/**` *(только `bugs.md` при выявлении дефектов в `backend`/`frontend`)*
- `docs/management/tasks/TASK-006.md` *(только секция 6 «Отчёт исполнителя» при сдаче)*

## 4. Источники правды
- Регламент и правила: [AGENTS.md](../../../AGENTS.md), [02-security-and-budget.md](../../../.agents/rules/02-security-and-budget.md), [03-git-and-ownership.md](../../../.agents/rules/03-git-and-ownership.md)
- Архитектура: [ADR-001](../../architecture/adr/ADR-001-tech-stack.md), [api-contracts.md](../../architecture/api-contracts.md)
- Текущая инфра: [local-dev.md](../../ops/local-dev.md)

## 5. Критерии приёмки (Definition of Done — независимая приёмка `00` + CI)
- [ ] Создан `.github/workflows/ci.yml`, где все 3 job (`backend`, `frontend`, `docker-smoke`) работают в `AI_PROVIDER_MODE=mock`.
- [ ] Выполнена **реальная** сборка и запуск всего Docker-стека (`postgres` + `backend` + `nginx`), накатка миграций/seed, проверка `/api/v1/health`, `/internal-media/* -> 404` и E2E `test:smoke` (подтверждено живым выводом логов / зелёным прогоном CI в PR на GitHub).
- [ ] Если выявлены баги в `backend/` или `frontend/` — они зафиксированы в `docs/qa/bugs.md`.
- [ ] Подготовлена `docs/ops/branch-protection.md` с учётом тарифа GitHub и точных имён status checks CI.
- [ ] Заполнен отчёт исполнителя (секция 6), **пройден зелёный прогон CI и независимое архитектурное ревью роли `00`** перед `squash merge` в `main`.

## 6. Отчёт исполнителя (заполняется перед передачей на ревью `00`)
- **Ветка и коммиты:** ветка `ops/TASK-006` (в изолированном `git worktree` от `main` `c4346a4`); коммит реализации `d21083b` (`ops(TASK-006): add GitHub Actions CI (backend, frontend, docker-smoke) and branch-protection guide`) + коммит отчёта в `TASK-006.md`.
- **Изменённые файлы:**
  - `.github/workflows/ci.yml` — workflow `CI` (`pull_request` в `main`, `push` в `main`, `feat/**`, `ops/**`, `fix/**`, строго `AI_PROVIDER_MODE=mock` и пустой `AITUNNEL_API_KEY` во всех job):
    - `backend`: PostgreSQL 16 + Python 3.12 + `ruff check app tests` + `alembic upgrade/downgrade/upgrade` + идемпотентный `python -m app.cli.seed` (2× с проверкой JSON-ответа) + `pytest -v`;
    - `frontend`: Node 22 + `npm ci` + `npm run typecheck` + `npm run build`;
    - `docker-smoke`: `docker compose config` + `nginx -t` + реальный `docker compose up -d --build --wait` + `alembic upgrade head` + `seed` (2×) + проверка живых `GET /api/v1/health` (`200`, `mock`, `invite_only`) и `GET /internal-media/probe.png` (`404`) + E2E `npm run test:guard` и `npm run test:smoke` (`Playwright` против живого `nginx`) + диагностика при сбое и `docker compose down -v`.
  - `docs/ops/branch-protection.md` — пошаговая инструкция защиты ветки `main` для `https://github.com/bassixs/Nova` с учётом тарифа GitHub Free (текущий статус `PUBLIC`, предупреждение об ограничении Free при переводе в `Private`) и точных имён проверок (`backend`, `frontend`, `docker-smoke`).
  - `docs/management/tasks/TASK-006.md` (только секция 6).
- **Результаты реального запуска Docker-стека и прогона CI (ссылка/вывод):**
  - Прогон GitHub Actions CI `#46940551242` (`https://github.com/bassixs/Nova/actions/runs/46940551242`, коммит `d21083b`): **`success`** (все 3 job зелёные):
    - `backend`: `success` (40s) — `https://github.com/bassixs/Nova/actions/runs/46940551242/job/143673613458`
    - `frontend`: `success` (1m7s) — `https://github.com/bassixs/Nova/actions/runs/46940551242/job/143673613434`
    - `docker-smoke`: `success` (1m50s) — `https://github.com/bassixs/Nova/actions/runs/46940551242/job/143673613787` (реальная сборка и подъём `postgres` + `backend` + `nginx`, миграции/seed, `/api/v1/health`, `/internal-media/probe.png -> 404` и Playwright E2E `test:guard` + `test:smoke`).
- **Зарегистрированные баги (если выявлены в `backend`/`frontend`):** не выявлено (0 ошибок сборки, миграций, API-контрактов и E2E-проверок; `docs/qa/bugs.md` не изменялся).
- **Открытые вопросы / ограничения:**
  - Самоприёмка (`AUDIT-006.md`) не выполнялась согласно `AGENTS.md` §4 и `03-git-and-ownership.md` — задача передаётся на независимое архитектурное ревью и `squash merge` роли `00`.
  - Файлы в `backend/` и `frontend/` не затрагивались.
  - Включение Ruleset защиты ветки `main` по `docs/ops/branch-protection.md` выполняется владельцем репозитория (PO / `bassixs`) после слияния `TASK-006` в `main`.
