# Схема базы данных NOVA LAB (Альфа 0.1)

- **СУБД:** PostgreSQL 16 (миграции через Alembic в `backend/alembic/`)
- **Основание:** [ADR-001](./adr/ADR-001-tech-stack.md)

## 1. Общие соглашения
- **Первичные ключи:** `UUID` (кроме singleton `system_limits` с `SMALLINT id = 1`). Исключает перебор ID (IDOR).
- **Время:** `TIMESTAMPTZ` в UTC (`DEFAULT NOW()`).
- **Денежные суммы:** `NUMERIC(12, 4)` (или `NUMERIC(12, 6)` для тарифов за 1M токенов) строго в рублях (₽). Использование `FLOAT` для денег запрещено.
- **Перечисления:** `VARCHAR(...)` с явным `CHECK (...)` (вместо нативных PostgreSQL `ENUM`), чтобы избежать сложных миграций типов в Alembic.

---

## 2. Таблицы (10 основных + `user_sessions`)

### 2.1. `users`
| Поле | Тип и ограничения | Назначение |
| :--- | :--- | :--- |
| `id` | `UUID PRIMARY KEY` | Идентификатор пользователя |
| `login` | `VARCHAR(64) NOT NULL UNIQUE` | Уникальный обезличенный логин (регистр-нормализованный `lower`) |
| `display_name` | `VARCHAR(100) NOT NULL` | Отображаемое имя / псевдоним в интерфейсе |
| `password_hash` | `TEXT NOT NULL` | Хеш пароля (`Argon2id`) |
| `is_superadmin` | `BOOLEAN NOT NULL DEFAULT FALSE` | Флаг первого/системного администратора (создаётся CLI seed-скриптом) |
| `is_active` | `BOOLEAN NOT NULL DEFAULT TRUE` | Активность учётной записи |
| `daily_limit_rub` | `NUMERIC(12, 4) NULL` | Персональный дневной лимит (если `NULL`, берётся `system_limits.default_user_daily_limit_rub`) |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Дата создания |
| `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Дата обновления |

### 2.2. `user_sessions` (служебная таблица сессий)
| Поле | Тип и ограничения | Назначение |
| :--- | :--- | :--- |
| `id` | `UUID PRIMARY KEY` | Идентификатор сессии |
| `user_id` | `UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE` | Владелец сессии |
| `token_hash` | `CHAR(64) NOT NULL UNIQUE` | SHA-256 от случайного непрозрачного токена cookie `novalab_session` |
| `expires_at` | `TIMESTAMPTZ NOT NULL` | Срок истечения сессии |
| `revoked_at` | `TIMESTAMPTZ NULL` | Время принудительного отзыва (logout) |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Дата входа |
- **Индексы:** `(user_id, expires_at)`.

### 2.3. `workspaces`
| Поле | Тип и ограничения | Назначение |
| :--- | :--- | :--- |
| `id` | `UUID PRIMARY KEY` | Идентификатор рабочего пространства |
| `name` | `VARCHAR(120) NOT NULL` | Название пространства |
| `type` | `VARCHAR(20) NOT NULL CHECK (type IN ('personal', 'organization'))` | Тип пространства |
| `owner_user_id` | `UUID NOT NULL REFERENCES users(id)` | Владелец-создатель |
| `monthly_limit_rub` | `NUMERIC(12, 4) NULL` | Месячная квота пространства (`NULL` = `system_limits.default_workspace_monthly_limit_rub`) |
| `is_active` | `BOOLEAN NOT NULL DEFAULT TRUE` | Активность пространства |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Дата создания |
| `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Дата обновления |

### 2.4. `workspace_members`
| Поле | Тип и ограничения | Назначение |
| :--- | :--- | :--- |
| `id` | `UUID PRIMARY KEY` | Идентификатор членства |
| `workspace_id` | `UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE` | Рабочее пространство |
| `user_id` | `UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE` | Пользователь |
| `role` | `VARCHAR(20) NOT NULL CHECK (role IN ('admin', 'member'))` | Роль в пространстве |
| `user_limit_override_rub` | `NUMERIC(12, 4) NULL` | Переопределение дневного лимита участника внутри данного пространства |
| `joined_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Дата вступления |
- **Ограничения / Индексы:** `UNIQUE (workspace_id, user_id)`, индекс `(user_id)`.

### 2.5. `invites`
| Поле | Тип и ограничения | Назначение |
| :--- | :--- | :--- |
| `id` | `UUID PRIMARY KEY` | Идентификатор инвайта |
| `workspace_id` | `UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE` | Целевое `Organization`-пространство |
| `created_by_user_id` | `UUID NOT NULL REFERENCES users(id)` | Администратор, создавший инвайт |
| `token_hash` | `CHAR(64) NOT NULL UNIQUE` | SHA-256 от токена приглашения |
| `role` | `VARCHAR(20) NOT NULL DEFAULT 'member' CHECK (role IN ('admin', 'member'))` | Назначаемая роль при принятии |
| `max_uses` | `INTEGER NOT NULL DEFAULT 1 CHECK (max_uses >= 1)` | Максимум использований |
| `used_count` | `INTEGER NOT NULL DEFAULT 0 CHECK (used_count >= 0)` | Счётчик использований |
| `expires_at` | `TIMESTAMPTZ NOT NULL` | Срок действия |
| `revoked_at` | `TIMESTAMPTZ NULL` | Отметка отзыва |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Дата создания |
- **Индексы:** `(workspace_id, revoked_at, expires_at)`.

### 2.6. `models` (Model Registry)
| Поле | Тип и ограничения | Назначение |
| :--- | :--- | :--- |
| `id` | `UUID PRIMARY KEY` | Идентификатор модели в реестре |
| `code` | `VARCHAR(64) NOT NULL UNIQUE` | Внутренний код модели (для API и UI) |
| `display_name` | `VARCHAR(120) NOT NULL` | Человекочитаемое имя в интерфейсе |
| `provider` | `VARCHAR(32) NOT NULL DEFAULT 'aitunnel'` | Имя провайдера (`aitunnel`) |
| `provider_model_id` | `VARCHAR(128) NOT NULL` | Идентификатор модели на стороне провайдера |
| `modality` | `VARCHAR(16) NOT NULL CHECK (modality IN ('text', 'image', 'video'))` | Модальность модели |
| `input_price_per_1m_rub` | `NUMERIC(12, 6) NOT NULL DEFAULT 0` | Тариф входных токенов (для `text`) |
| `output_price_per_1m_rub` | `NUMERIC(12, 6) NOT NULL DEFAULT 0` | Тариф выходных токенов (для `text`) |
| `unit_price_rub` | `NUMERIC(12, 4) NOT NULL DEFAULT 0` | Фиксированная цена за единицу (для `image` / `video`) |
| `max_context_tokens` | `INTEGER NOT NULL DEFAULT 32768` | Лимит контекста |
| `is_enabled` | `BOOLEAN NOT NULL DEFAULT TRUE` | Доступна ли модель для запуска |
| `is_stretch_goal` | `BOOLEAN NOT NULL DEFAULT FALSE` | Признак Stretch Goal (для видео: `is_enabled=FALSE` до разблокировки PO) |
| `sort_order` | `INTEGER NOT NULL DEFAULT 100` | Порядок сортировки в селекторе |

### 2.7. `chats`
| Поле | Тип и ограничения | Назначение |
| :--- | :--- | :--- |
| `id` | `UUID PRIMARY KEY` | Идентификатор диалога |
| `workspace_id` | `UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE` | Привязка к пространству |
| `user_id` | `UUID NOT NULL REFERENCES users(id)` | Автор диалога |
| `model_id` | `UUID NOT NULL REFERENCES models(id)` | Активная текстовая модель |
| `scenario_code` | `VARCHAR(32) NULL` | Код сценария (если чат создан из сценария, иначе `NULL`) |
| `title` | `VARCHAR(200) NOT NULL` | Заголовок диалога |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Дата создания |
| `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Время последнего сообщения |
- **Индексы:** `(workspace_id, updated_at DESC)`.

### 2.8. `messages`
| Поле | Тип и ограничения | Назначение |
| :--- | :--- | :--- |
| `id` | `UUID PRIMARY KEY` | Идентификатор сообщения |
| `chat_id` | `UUID NOT NULL REFERENCES chats(id) ON DELETE CASCADE` | Родительский чат |
| `workspace_id` | `UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE` | Денормализованный `workspace_id` для быстрой проверки изоляции |
| `role` | `VARCHAR(16) NOT NULL CHECK (role IN ('system', 'user', 'assistant'))` | Роль сообщения |
| `content` | `TEXT NOT NULL` | Текст сообщения |
| `attachment_name` | `VARCHAR(255) NULL` | Имя загруженного файла (строго `.txt` / `.md`) |
| `attachment_size_bytes` | `INTEGER NULL` | Размер загруженного файла (<= 524 288 байт) |
| `model_id` | `UUID NULL REFERENCES models(id)` | Модель, сгенерировавшая ответ |
| `prompt_tokens` | `INTEGER NOT NULL DEFAULT 0` | Токены запроса |
| `completion_tokens` | `INTEGER NOT NULL DEFAULT 0` | Токены ответа |
| `status` | `VARCHAR(16) NOT NULL DEFAULT 'completed' CHECK (status IN ('streaming', 'completed', 'error', 'aborted'))` | Состояние генерации |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Время создания |
- **Индексы:** `(chat_id, created_at ASC)`.

### 2.9. `images`
| Поле | Тип и ограничения | Назначение |
| :--- | :--- | :--- |
| `id` | `UUID PRIMARY KEY` | Идентификатор изображения |
| `workspace_id` | `UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE` | Пространство-владелец |
| `user_id` | `UUID NOT NULL REFERENCES users(id)` | Автор генерации |
| `model_id` | `UUID NOT NULL REFERENCES models(id)` | Image-модель |
| `scenario_code` | `VARCHAR(32) NULL` | Код сценария (`image_card` или `NULL`) |
| `prompt` | `TEXT NOT NULL` | Промпт генерации |
| `storage_path` | `VARCHAR(500) NOT NULL` | Относительный путь внутри `MEDIA_ROOT` (`workspaces/{workspace_id}/{id}.png`) |
| `mime_type` | `VARCHAR(64) NOT NULL DEFAULT 'image/png'` | MIME-тип файла |
| `width` | `INTEGER NULL` | Ширина в px |
| `height` | `INTEGER NULL` | Высота в px |
| `file_size_bytes` | `INTEGER NULL` | Размер файла в байтах |
| `status` | `VARCHAR(16) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'ready', 'failed'))` | Статус генерации |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Дата создания |
- **Индексы:** `(workspace_id, created_at DESC)`.

### 2.10. `usage_ledger`
| Поле | Тип и ограничения | Назначение |
| :--- | :--- | :--- |
| `id` | `UUID PRIMARY KEY` | Идентификатор транзакции расхода |
| `workspace_id` | `UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE` | Пространство |
| `user_id` | `UUID NOT NULL REFERENCES users(id)` | Пользователь |
| `model_id` | `UUID NOT NULL REFERENCES models(id)` | Модель |
| `operation_type` | `VARCHAR(16) NOT NULL CHECK (operation_type IN ('chat', 'scenario', 'image', 'video'))` | Тип операции |
| `reference_id` | `UUID NULL` | ID связанного сообщения или изображения |
| `idempotency_key` | `VARCHAR(128) NULL` | Ключ идемпотентности клиентской операции (защита от повторного списания) |
| `provider_mode` | `VARCHAR(8) NOT NULL CHECK (provider_mode IN ('live', 'mock'))` | Режим провайдера (для изоляции mock-тестов от live-бюджета) |
| `status` | `VARCHAR(32) NOT NULL CHECK (status IN ('reserved', 'settled', 'released', 'unknown_outcome'))` | Состояние резервирования / сверки |
| `max_output_tokens` | `INTEGER NULL` | Жёсткий потолок выходных токенов, по которому рассчитан консервативный резерв |
| `prompt_tokens` | `INTEGER NOT NULL DEFAULT 0` | Фактические входные токены |
| `completion_tokens` | `INTEGER NOT NULL DEFAULT 0` | Фактические выходные токены |
| `units` | `INTEGER NOT NULL DEFAULT 0` | Кол-во единиц (для `image` / `video`) |
| `reserved_cost_rub` | `NUMERIC(12, 4) NOT NULL DEFAULT 0` | Зарезервированная консервативная верхняя оценка (₽) |
| `actual_cost_rub` | `NUMERIC(12, 4) NOT NULL DEFAULT 0` | Итоговая списанная сумма (₽) |
| `overage_rub` | `NUMERIC(12, 4) NOT NULL DEFAULT 0` | Превышение `MAX(actual_cost_rub - reserved_cost_rub, 0)` для аудита и алертов |
| `reconciliation_note` | `TEXT NULL` | Причина перехода в `unknown_outcome` или результат сверки |
| `expires_at` | `TIMESTAMPTZ NULL` | Плановый TTL активной брони (по умолчанию `created_at + 10 min`) |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Время резервирования |
| `settled_at` | `TIMESTAMPTZ NULL` | Время окончательного закрытия (`settled` / `released`) |
- **Индексы:** `(provider_mode, status, created_at)`, `(provider_mode, workspace_id, created_at)`, `(provider_mode, user_id, created_at)`, частичный `UNIQUE (workspace_id, user_id, idempotency_key) WHERE idempotency_key IS NOT NULL`.

### 2.11. `system_limits` (singleton `id = 1`)
| Поле | Тип и ограничения | Назначение |
| :--- | :--- | :--- |
| `id` | `SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1)` | Гарантирует единственную строку конфигурации |
| `global_budget_cap_rub` | `NUMERIC(12, 4) NOT NULL DEFAULT 2500.0000` | Глобальный аварийный потолок платформы (2 500 ₽ с буфером 500 ₽ до сметы 3 000 ₽) |
| `default_workspace_monthly_limit_rub` | `NUMERIC(12, 4) NOT NULL DEFAULT 500.0000` | Месячная квота пространства по умолчанию |
| `default_user_daily_limit_rub` | `NUMERIC(12, 4) NOT NULL DEFAULT 100.0000` | Дневной лимит пользователя по умолчанию |
| `video_max_generations` | `INTEGER NOT NULL DEFAULT 10` | Потолок видеогенераций для Stretch Goal |
| `video_feature_enabled` | `BOOLEAN NOT NULL DEFAULT FALSE` | Разблокировка Stretch Goal (закрыто до 24.12.2026) |
| `emergency_stop` | `BOOLEAN NOT NULL DEFAULT FALSE` | Аварийный рубильник остановки всех платных вызовов |
| `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Дата обновления |

---

## 3. Усиленный протокол `Circuit Breaker` (`Reserve → Settle / Release / Unknown Outcome`)

1. **Изоляция режимов (`mock` vs `live`):** все расчёты сумм и ленивые переходы в `Circuit Breaker` фильтруют `usage_ledger` строго по `provider_mode = <текущий AI_PROVIDER_MODE>`. Это позволяет тестировать все пороги в `AI_PROVIDER_MODE=mock` отдельно от реальных `live`-расходов.
2. **Порядок блокировок (без deadlock):** в короткой транзакции до обращения к провайдеру берутся `pg_advisory_xact_lock` в строго фиксированном порядке:
   1. `global` (фиксированный ключ);
   2. `workspace` (`hashtext(workspace_id::text)`);
   3. `user` (`hashtext(user_id::text)`).
3. **Идемпотентность и защита от повторного списания:**
   - При передаче `idempotency_key` повторный запрос с тем же ключом (в рамках `workspace_id`, `user_id`) **не создаёт новую бронь** и возвращает существующую запись (либо `409 IDEMPOTENCY_CONFLICT`, если параметры операции/модели отличаются).
   - Переход в `settled` или `released` возможен **ровно один раз** под `SELECT ... FOR UPDATE` (из `reserved` или `unknown_outcome`). Повторный `settle()` / `release()` запрещён (`409 CONFLICT`).
4. **Консервативное резервирование (Reserve):**
   - Для текстовых операций оценка рассчитывается по фактическим/оценочным входным токенам + жёсткому `max_output_tokens` (ограничиваемому на уровне запроса к адаптеру), для изображений/видео — по `unit_price_rub`.
   - Просроченные `reserved` (где `expires_at < NOW()` и `settled_at IS NULL`) **не обнуляются в `released`**, а переводятся в **`unknown_outcome`** с сохранением `reserved_cost_rub`, так как HTTP-таймаут или потеря соединения не доказывают прекращение генерации на стороне провайдера.
   - Считается `effective_cost = CASE WHEN status = 'settled' THEN actual_cost_rub WHEN status IN ('reserved', 'unknown_outcome') THEN reserved_cost_rub ELSE 0 END`.
   - Проверяются 3 окна (`user` сутки UTC, `workspace` месяц UTC, `global` накопительно для `provider_mode`). При превышении — отказ `429` (`LIMIT_EXCEEDED_*`) или `503 EMERGENCY_STOP_ACTIVE` до вызова провайдера.
5. **Финализация и сверка (Settle / Unknown Outcome / Release):**
   - **Успешное завершение (включая поздний ответ провайдера после таймаута):** `settle()` принимает записи в статусах **`reserved` ИЛИ `unknown_outcome`**, фиксирует `actual_cost_rub`, рассчитывает `overage_rub = MAX(actual_cost_rub - reserved_cost_rub, 0)` и переводит запись в `settled`. Если при `provider_mode = 'live'` суммарный глобальный расход достиг или превысил `global_budget_cap_rub`, в качестве **дополнительной страховки** (не заменяющей корректное резервирование!) автоматически устанавливается `system_limits.emergency_stop = TRUE`.
   - **Подтверждённый отказ ДО генерации** (валидация, явный `4xx` от провайдера до биллинга): `release()` переводит в `released` (`actual_cost_rub = 0`).
   - **Сетевая ошибка / разрыв соединения / HTTP-таймаут (неизвестный результат):** `mark_unknown_outcome()` переводит запись в `unknown_outcome`, сохраняя удержание `reserved_cost_rub` в лимитах до явной сверки (`reconcile`) или позднего `settle()`.

## 4. Требования к CLI Seed-скрипту
- Идемпотентный запуск (повторный вызов не падает и не дублирует записи):
  1. Создаёт/проверяет `system_limits` (`id = 1`, `global_budget_cap_rub = 2500.0000`, `video_feature_enabled = FALSE`).
  2. Заполняет стартовый каталог `models` (3–4 текстовые модели, 1–2 image-модели; видеомодель с `is_stretch_goal = TRUE`, `is_enabled = FALSE`).
  3. Создаёт первого супер-администратора (`users.is_superadmin = TRUE`) из `SEED_ADMIN_LOGIN` / `SEED_ADMIN_PASSWORD` + его `Personal`-пространство (`workspaces` + `workspace_members` с ролью `admin`).
