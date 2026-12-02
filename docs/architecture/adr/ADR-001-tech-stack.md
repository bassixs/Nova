# ADR-001: Технический стек и базовая архитектура NOVA LAB (Альфа 0.1)

- **Статус:** `ACCEPTED` (утверждено PO с двумя обязательными правками)
- **Дата утверждения:** 2026-12-02
- **Владелец документа:** `00` (Системный архитектор)

## 1. Контекст и ограничения
- **Сроки и ресурс:** 4 недели активной разработки до 31 декабря 2026 года, ~14 ч/неделю, параллельная работа ИИ-агентов (`10` — Backend, `20` — Frontend, `40` — QA/DevOps).
- **Инфраструктура и бюджет:** один российский VPS до 900 ₽/мес (ориентир: 2 vCPU, 2–4 GB RAM, SSD), деплой через Docker Compose + Nginx + Let's Encrypt; без платных внешних SaaS; бюджет AITunnel <= 3 000 ₽.
- **Разделение владения:** жёсткая изоляция `/backend` (`10`) и `/frontend` (`20`) на уровне директорий и контрактов.
- **Обезличенность:** Альфа 0.1 работает без сбора и обработки ПДн.

## 2. Принятые архитектурные решения

| Слой | Утверждённый выбор | Обоснование |
| :--- | :--- | :--- |
| **Backend** | **Python 3.12 + FastAPI + Pydantic v2 + `httpx` (async) + `pytest`** | Малое потребление RAM (~100–150 MB), нативный async SSE-стриминг (`StreamingResponse`), автогенерация OpenAPI, чистый `AIProvider` (`AITunnelProvider` / `MockAIProvider`). |
| **БД и миграции** | **PostgreSQL 16 + SQLAlchemy 2.0 (async / `asyncpg`) + Alembic** | Полноценный ACID и `pg_advisory_xact_lock` для защиты от гонок в `Circuit Breaker` без Redis (экономия RAM на VPS). Тюнинг `shared_buffers=128MB`. Версионированные миграции через Alembic. |
| **Frontend** | **React 19 + Vite + TypeScript + React Router + TanStack Query + Tailwind CSS + Radix UI** | Сборка в статический SPA (0 MB RAM под Node.js в проде). Чёткая изоляция в `/frontend`, предсказуемая работа с CSS-токенами Dark Theme (`docs/design/design-system.md`). |
| **Auth и регистрация** | **`Argon2id` + серверные сессии (`user_sessions`) в `HttpOnly; Secure; SameSite=Lax` cookie (`novalab_session`)** | 0 ₽ внешних SaaS, мгновенный отзыв сессий, автоматическая передача cookie для защищённого `<img>`. |
| **Хранение медиа** | **Docker-том `/data/media` + проверка `workspace_id` на backend + Nginx `X-Accel-Redirect`** | 0 MB лишней RAM (в отличие от MinIO/S3), простая защита доступа к файлам пространства и простые бэкапы. |
| **Docker / Proxy** | **Docker Compose (`postgres`, `backend`, `nginx`) + Certbot (Let's Encrypt)** | Суммарно ~350–500 MB RAM в работе. Единый домен: `/` → SPA, `/api/*` → FastAPI (`proxy_buffering off` для SSE), `/internal-media/*` → internal volume. |

## 3. Обязательные правки PO (включены в базовую архитектуру)

### Правка PO #1: Закрытая регистрация (`REGISTRATION_MODE=invite_only`)
- `POST /api/v1/auth/register` работает строго в режиме `REGISTRATION_MODE=invite_only`.
- Открытая саморегистрация запрещена: для создания аккаунта обязателен либо валидный `invite_token` (приглашение в `Organization`), либо системный `alpha_invite_code` (сверяемый с `ALPHA_INVITE_CODE` из окружения).
- Первый супер-администратор (`is_superadmin = true`) создаётся отдельным воспроизводимым CLI seed-скриптом на backend (используя `SEED_ADMIN_LOGIN` / `SEED_ADMIN_PASSWORD`), а не через открытый HTTP-эндпоинт.

### Правка PO #2: Глобальный лимит 2 500 ₽ и разделение `mock` / `live` в Circuit Breaker
- В singleton-таблице `system_limits` устанавливается `global_budget_cap_rub = 2500.00` (страховой буфер **500 ₽** до потолка сметы AITunnel в 3 000 ₽).
- `Circuit Breaker` работает по двухфазной схеме **Reserve → Settle / Release** в PostgreSQL с `pg_advisory_xact_lock` в строго фиксированном порядке `global → workspace → user` (исключает deadlock и race conditions без Redis).
- Каждая запись `usage_ledger` маркируется полем `provider_mode` (`live` | `mock`), а предпроверка и агрегация `Circuit Breaker` фильтруют записи **строго по текущему активному `AI_PROVIDER_MODE`**. Это позволяет полноценно тестировать срабатывание всех 3 уровней лимитов (`user`, `workspace`, `global`) в режиме `mock`, не загрязняя и не смешивая реальные `live`-траты.

## 4. Отклонённая альтернатива
- **Next.js (App Router) + Prisma + PostgreSQL:** отклонено из-за смешения backend и frontend в одной кодовой базе (ломает владение `/backend` и `/frontend`), более высокого потребления RAM на 2–4 GB VPS при SSR и повышенного риска багов вокруг RSC/SSE-буферизации в сжатые сроки 4 недель.

## 5. Обязательные переменные окружения (без реальных секретов в Git)
- `DATABASE_URL` — строка подключения PostgreSQL (`postgresql+asyncpg://...`)
- `AI_PROVIDER_MODE` — `mock` | `live` (в тестах строго `mock`)
- `AITUNNEL_API_KEY` — ключ доступа к AITunnel (только для `live`)
- `AITUNNEL_BASE_URL` — базовый URL API AITunnel
- `REGISTRATION_MODE` — `invite_only` (по умолчанию для Альфы 0.1)
- `ALPHA_INVITE_CODE` — системный инвайт-код для закрытого входа в Альфу 0.1
- `SESSION_SECRET` — секрет для подписи/хеширования токенов сессий
- `COOKIE_SECURE` — `true` в HTTPS-проде, `false` для локального HTTP `localhost`
- `MEDIA_ROOT` — путь хранения медиа внутри контейнера (по умолчанию `/data/media`)
- `SEED_ADMIN_LOGIN`, `SEED_ADMIN_PASSWORD` — учётные данные первичного администратора для CLI seed-скрипта
