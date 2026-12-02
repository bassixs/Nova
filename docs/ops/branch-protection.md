# Защита ветки `main` в GitHub (`bassixs/Nova`)

Документ описывает пошаговую настройку защиты ветки `main` в репозитории `https://github.com/bassixs/Nova` с учётом текущего тарифа GitHub и точных имён проверок из [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml).

---

## 1. Учёт тарифа и видимости репозитория

- **Текущий статус репозитория:** личный **публичный** репозиторий `bassixs/Nova` (`visibility: PUBLIC`, тариф **GitHub Free**).
- **Что доступно бесплатно (0 ₽, вписывается в бюджет Альфы 0.1 `<= 5 000 ₽`):**
  - **Repository Rulesets** и классические **Branch Protection Rules** для ветки `main`.
  - Стандартные Linux-раннеры GitHub Actions (`ubuntu-latest`) без расхода платных минут.
- **Важное ограничение при переводе в `Private`:** на тарифе **GitHub Free** для личных **приватных** репозиториев правила защиты веток (Branch Protection / Rulesets) недоступны (требуется GitHub Pro или организация на платном тарифе). Чтобы сохранить защиту `main` и 0 ₽ затрат на CI:
  - держите репозиторий `PUBLIC` (без секретов, `.env` и реальных ключей в Git — см. правило `02-security-and-budget.md`), **либо** при вынужденном переводе в `Private` фиксируйте соблюдение PR + CI организационно на стороне `00` / PO до перехода на GitHub Pro.

---

## 2. Точные имена обязательных проверок CI (`status checks`)

Все 3 проверки определены в `.github/workflows/ci.yml` (строго в режиме `AI_PROVIDER_MODE=mock` и без реальных ключей AITunnel):

1. `backend` — PostgreSQL 16 + `ruff check app tests` + `alembic upgrade/downgrade/upgrade` + идемпотентный `seed` (2×) + `pytest -v`.
2. `frontend` — Node 22 + `npm ci` + `npm run typecheck` + `npm run build`.
3. `docker-smoke` — `docker compose config` + `nginx -t` + реальный `docker compose up -d --build --wait` + миграции/seed + `GET /api/v1/health` + `GET /internal-media/probe.png -> 404` + E2E `npm run test:guard` и `npm run test:smoke`.

> **Предусловие:** чтобы GitHub показал эти проверки в списке поиска Rulesets, `.github/workflows/ci.yml` должен хотя бы один раз успешно выполниться в репозитории (после пуша ветки `ops/TASK-006` или слияния в `main`).

---

## 3. Пошаговая настройка через GitHub UI (рекомендуется: Repository Rulesets)

Выполняет владелец репозитория (**PO**, аккаунт `bassixs`):

1. Откройте `https://github.com/bassixs/Nova/settings/rules` → нажмите **New ruleset** → **New branch ruleset**.
2. **Ruleset Name:** `Protect main (Alpha 0.1)`.
3. **Enforcement status:** `Active`.
4. **Target branches:** нажмите **Add target** → выберите **Include default branch** (`main`).
5. **Branch rules (отметьте галочки):**
   - [x] **Restrict deletions** — запрет удаления ветки `main`.
   - [x] **Block force pushes** — запрет `git push --force` в `main`.
   - [x] **Require a pull request before merging**:
     - **Required approvals:** `0` для одиночного аккаунта владельца `bassixs` (GitHub запрещает self-approve собственного PR; если в репозиторий добавлен второй аккаунт ревьюера — выставьте `1`).
     - **Allowed merge methods:** оставьте **Squash** (соответствует `AGENTS.md` §4 — `squash merge`).
     - [x] **Dismiss stale pull request approvals when new commits are pushed** (при `approvals >= 1`).
   - [x] **Require status checks to pass**:
     - [x] **Require branches to be up to date before merging**.
     - Нажмите **Add checks** и добавьте ровно 3 проверки (источник `GitHub Actions`):
       - `backend`
       - `frontend`
       - `docker-smoke`
6. **Bypass list:** оставьте **пустым** (чтобы даже владелец случайно не запушил напрямую в `main` в обход CI и `squash merge`).
7. Нажмите **Create**.

### Дополнительно: настройки Merge в репозитории
Откройте `https://github.com/bassixs/Nova/settings` → раздел **Pull Requests**:
- [x] **Allow squash merging** (рекомендуемое значение по умолчанию).
- [ ] Снимите **Allow merge commits** и **Allow rebase merging** (опционально, для чистой линейной истории `main`).
- [x] **Automatically delete head branches** — автоматическая очистка смерженных веток задач.

---

## 4. Проверка после включения защиты

1. Попытка прямого пуша в `main` (`git push origin main`) должна отклоняться сервером GitHub (`GH013: Repository rule violations found`).
2. Кнопка **Squash and merge** в Pull Request разблокируется только после зелёного статуса всех трёх проверок: `backend`, `frontend`, `docker-smoke`.
