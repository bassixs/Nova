# Контракты API NOVA LAB (Альфа 0.1)

- **Базовый префикс:** `/api/v1`
- **Основание:** [ADR-001](./adr/ADR-001-tech-stack.md), [db-schema.md](./db-schema.md), [prd-alpha-0.1.md](../product/prd-alpha-0.1.md)
- **Принцип Contract-First:** любые изменения эндпоинтов, полей и кодов ошибок сначала фиксируются здесь ролью `00`.

---

## 1. Общие соглашения

- **Аутентификация:** непрозрачная серверная сессия в `HttpOnly; SameSite=Lax` cookie `novalab_session` (`Secure=true` в проде).
- **Формат времени:** ISO-8601 UTC (`"2026-12-02T10:30:00Z"`).
- **Формат денежных значений:** строка с фиксированной точностью в рублях (₽), например `"2500.0000"` или `"12.4500"` (без потерь точности float).
- **Пагинация списков:** параметры `?limit=20&offset=0` (`limit` от 1 до 100); ответ: `{"items": [...], "total": 42, "limit": 20, "offset": 0}`.
- **Изоляция пространств:** на **каждом** маршруте `/workspaces/{workspace_id}/...` backend обязан проверить, что текущий пользователь состоит в `workspace_members` для данного `workspace_id`. При отсутствии членства возвращается `403 FORBIDDEN_WORKSPACE` (либо `404`, не раскрывающий чужие данные, если сущность не найдена в пределах разрешённого `workspace_id`).
- **Идемпотентность платных операций:** для `POST .../messages/stream`, `POST .../scenarios/{scenario_code}/run` и `POST .../images/generate` поддерживается опциональный заголовок `Idempotency-Key` (до 128 символов) для защиты от повторного списания при ретраях. При совпадении ключа с другими параметрами запроса возвращается `409 IDEMPOTENCY_CONFLICT`.

### 1.1. Единый формат ошибок
Любой ответ со статусом `4xx` / `5xx` имеет вид:
```json
{
  "error": {
    "code": "LIMIT_EXCEEDED_WORKSPACE",
    "message": "Месячный лимит рабочего пространства исчерпан.",
    "details": {
      "level": "workspace",
      "limit_rub": "500.0000",
      "spent_rub": "500.0000"
    },
    "request_id": "req_8f91a2c3"
  }
}
```

### 1.2. Реестр кодов ошибок
| HTTP | `error.code` | Когда возвращается |
| :---: | :--- | :--- |
| `400` | `VALIDATION_ERROR` | Невалидный JSON или параметры запроса |
| `400` | `UNSUPPORTED_FILE_TYPE` | Загружен файл, отличный от `.txt` / `.md`, или невалидный UTF-8 |
| `400` | `FILE_TOO_LARGE` | Размер `.txt`/`.md` файла превышает 512 KB (524 288 байт) |
| `401` | `UNAUTHORIZED` | Отсутствует или истекла/отозвана сессия `novalab_session` |
| `401` | `INVALID_CREDENTIALS` | Неверный логин или пароль |
| `403` | `REGISTRATION_INVITE_REQUIRED` | В режиме `invite_only` не передан `invite_token` или `alpha_invite_code` |
| `403` | `INVITE_INVALID` | Инвайт-токен или `alpha_invite_code` недействителен / отозван |
| `403` | `INVITE_EXPIRED` | Срок действия инвайта истёк или исчерпан `max_uses` |
| `403` | `FORBIDDEN_WORKSPACE` | Пользователь не является участником указанного `workspace_id` |
| `403` | `FORBIDDEN_ROLE` | Требуется роль `admin` (или `is_superadmin`) |
| `403` | `FEATURE_DISABLED` | Попытка вызова отключённой модели или закрытого Stretch Goal |
| `404` | `NOT_FOUND` | Сущность не найдена (в рамках доступного пространства) |
| `409` | `CONFLICT` | Логин уже занят или конфликт состояния |
| `409` | `IDEMPOTENCY_CONFLICT` | Повторный `Idempotency-Key` с отличающимися параметрами или параллельной незавершённой операцией |
| `429` | `LIMIT_EXCEEDED_USER` | Превышен дневной лимит пользователя (`Circuit Breaker`) |
| `429` | `LIMIT_EXCEEDED_WORKSPACE` | Превышена месячная квота пространства (`Circuit Breaker`) |
| `429` | `LIMIT_EXCEEDED_GLOBAL` | Достигнут глобальный потолок платформы (`global_budget_cap_rub`) |
| `503` | `EMERGENCY_STOP_ACTIVE` | Активирован рубильник `system_limits.emergency_stop` |
| `502` | `AI_PROVIDER_ERROR` | Ошибка провайдера AITunnel (при подтверждённом отказе до генерации — `released`; при сетевом разрыве/таймауте — `unknown_outcome` с удержанием резерва) |

---

## 2. System & Auth

### `GET /api/v1/health`
Публичный healthcheck без секретов.
```json
{
  "status": "ok",
  "db": "ok",
  "ai_provider_mode": "mock",
  "registration_mode": "invite_only",
  "version": "0.1.0"
}
```

### `POST /api/v1/auth/register`
Работает строго по `REGISTRATION_MODE=invite_only`: должен быть передан **хотя бы один** из параметров — `invite_token` (инвайт в `Organization`) **или** `alpha_invite_code` (системный инвайт-код из окружения). При успешной регистрации автоматически создаётся `Personal` workspace пользователя, а при передаче `invite_token` пользователь также добавляется в соответствующую `Organization`. Ставит cookie `novalab_session`.

**Request (`201 Created`):**
```json
{
  "login": "kaluga_analyst_01",
  "display_name": "Аналитик 01",
  "password": "strong-password-here",
  "alpha_invite_code": "NOVA-ALPHA-2026",
  "invite_token": null
}
```
**Response (`201 Created`):** структура идентична `GET /api/v1/auth/me`.

### `POST /api/v1/auth/login`
**Request:** `{"login": "kaluga_analyst_01", "password": "strong-password-here"}`
**Response (`200 OK`):** ставит cookie `novalab_session`, возвращает объект из `GET /api/v1/auth/me`.

### `POST /api/v1/auth/logout`
**Response (`204 No Content`):** отзывает текущую сессию в `user_sessions` и очищает cookie.

### `GET /api/v1/auth/me`
**Response (`200 OK`):**
```json
{
  "user": {
    "id": "2c8b2c4e-8f12-4c11-9b3e-111111111111",
    "login": "kaluga_analyst_01",
    "display_name": "Аналитик 01",
    "is_superadmin": false
  },
  "workspaces": [
    {
      "id": "7b1d4e8a-0000-4000-8000-222222222222",
      "name": "Personal",
      "type": "personal",
      "role": "admin"
    }
  ],
  "limits_summary": {
    "provider_mode": "mock",
    "user_daily_limit_rub": "100.0000",
    "user_daily_spent_rub": "4.2500",
    "global_budget_cap_rub": "2500.0000",
    "global_spent_rub": "18.9000",
    "emergency_stop": false
  }
}
```

---

## 3. Workspaces & Admin

### `GET /api/v1/workspaces`
Возвращает список пространств текущего пользователя (`{"items": [...]}`).

### `POST /api/v1/workspaces`
Создаёт новое пространство типа `organization` (создатель получает роль `admin`).
**Request:** `{"name": "Минцифры Калуга — Пилот"}`
**Response (`201 Created`):**
```json
{
  "id": "9a4c1d2e-1111-4111-8111-333333333333",
  "name": "Минцифры Калуга — Пилот",
  "type": "organization",
  "role": "admin",
  "monthly_limit_rub": "500.0000",
  "created_at": "2026-12-02T10:30:00Z"
}
```

### `GET /api/v1/workspaces/{workspace_id}/members`
Доступно участнику пространства (`admin` / `member`). Возвращает `items` с `user_id`, `login`, `display_name`, `role`, `user_limit_override_rub`, `joined_at`.

### `PATCH /api/v1/workspaces/{workspace_id}/members/{user_id}` *(Admin)*
**Request:** `{"role": "admin", "user_limit_override_rub": "150.0000"}` -> **Response (`200 OK`)**.

### `DELETE /api/v1/workspaces/{workspace_id}/members/{user_id}` *(Admin)*
Удаляет участника из `organization` (нельзя удалить единственного `admin`). **Response (`204 No Content`)**.

### `POST /api/v1/workspaces/{workspace_id}/invites` *(Admin, только `organization`)*
**Request:** `{"role": "member", "max_uses": 5, "expires_in_hours": 72}`
**Response (`201 Created`):**
```json
{
  "id": "4d9a2222-2222-4222-8222-444444444444",
  "invite_token": "inv_live_random_opaque_token",
  "role": "member",
  "max_uses": 5,
  "used_count": 0,
  "expires_at": "2026-12-05T10:30:00Z"
}
```

### `GET /api/v1/workspaces/{workspace_id}/invites` *(Admin)*
Возвращает список инвайтов (без открытого `invite_token`, только `id`, `role`, `max_uses`, `used_count`, `expires_at`, `revoked_at`).

### `DELETE /api/v1/workspaces/{workspace_id}/invites/{invite_id}` *(Admin)*
Отзывает инвайт (`revoked_at = NOW()`). **Response (`204 No Content`)**.

### `POST /api/v1/invites/{token}/accept`
Добавляет аутентифицированного пользователя в `Organization`. **Response (`200 OK`):** объект пространства с назначенной ролью.

### `GET /api/v1/workspaces/{workspace_id}/usage`
Дашборд расходов пространства (учитывает текущий `provider_mode`, допускается query-параметр `?period=current_month`).
**Response (`200 OK`):**
```json
{
  "workspace_id": "9a4c1d2e-1111-4111-8111-333333333333",
  "provider_mode": "mock",
  "period": "current_month",
  "quotas": {
    "user_daily_limit_rub": "100.0000",
    "user_daily_spent_rub": "4.2500",
    "user_daily_remaining_rub": "95.7500",
    "workspace_monthly_limit_rub": "500.0000",
    "workspace_monthly_spent_rub": "42.1000",
    "workspace_monthly_remaining_rub": "457.9000",
    "global_budget_cap_rub": "2500.0000",
    "global_spent_rub": "65.0000",
    "global_remaining_rub": "2435.0000"
  },
  "by_model": [
    {"model_code": "gpt-4o-mini", "display_name": "GPT-4o mini", "requests": 14, "cost_rub": "12.4000"}
  ],
  "by_member": [
    {"user_id": "2c8b2c4e-8f12-4c11-9b3e-111111111111", "display_name": "Аналитик 01", "requests": 14, "cost_rub": "12.4000"}
  ]
}
```

### `PATCH /api/v1/workspaces/{workspace_id}/limits` *(Admin)*
**Request:** `{"monthly_limit_rub": "600.0000"}` (не может превышать `system_limits.global_budget_cap_rub`). **Response (`200 OK`)**.

---

## 4. Models, Chat & SSE-стриминг

### `GET /api/v1/models`
Возвращает включённые модели из `models` (`is_enabled = true`, видеомодель Stretch Goal не отдаётся пока `video_feature_enabled = false`).
```json
{
  "items": [
    {
      "id": "11111111-aaaa-4aaa-8aaa-111111111111",
      "code": "gpt-4o-mini",
      "display_name": "GPT-4o mini",
      "modality": "text",
      "max_context_tokens": 128000,
      "input_price_per_1m_rub": "15.000000",
      "output_price_per_1m_rub": "60.000000",
      "unit_price_rub": "0.0000"
    }
  ]
}
```

### `GET /api/v1/workspaces/{workspace_id}/chats`
Возвращает историю чатов пространства (пагинация `limit`/`offset`), отсортированную по `updated_at DESC`.

### `POST /api/v1/workspaces/{workspace_id}/chats`
**Request:** `{"model_code": "gpt-4o-mini", "title": "Новый диалог"}`
**Response (`201 Created`):** объект чата (`id`, `workspace_id`, `model_code`, `scenario_code`, `title`, `created_at`, `updated_at`).

### `GET /api/v1/workspaces/{workspace_id}/chats/{chat_id}`
Возвращает метаданные чата и массив `messages` (`id`, `role`, `content`, `attachment_name`, `model_code`, `prompt_tokens`, `completion_tokens`, `status`, `created_at`).

### `DELETE /api/v1/workspaces/{workspace_id}/chats/{chat_id}`
**Response (`204 No Content`)**.

### `POST /api/v1/workspaces/{workspace_id}/chats/{chat_id}/messages/stream`
Отправка пользовательского сообщения с потоковым ответом **SSE** (`fetch` + `ReadableStream` на клиенте).
**Request:**
```json
{
  "content": "Составь структуру аналитической записки по внедрению ИИ.",
  "model_code": "gpt-4o-mini"
}
```
- **Pre-flight ошибки (до старта SSE-потока):** возвращаются обычным JSON со статусами `403`, `404`, `429` (`LIMIT_EXCEEDED_*`), `503` (`EMERGENCY_STOP_ACTIVE`).
- **Заголовки SSE-ответа (`200 OK`):**
  - `Content-Type: text/event-stream; charset=utf-8`
  - `Cache-Control: no-cache, no-transform`
  - `X-Accel-Buffering: no`
- **Keepalive:** комментарий `: ping\n\n` каждые 15 секунд при ожидании первого токена.

#### Формат SSE-событий (`meta | delta | usage | done | error`)
Каждое событие передаётся строго в виде:
```text
event: <имя_события>
data: <однострочный JSON>

```

1. **`meta`** (отправляется первым сразу после создания сообщений и резерва в `usage_ledger`):
```json
{"chat_id":"...","user_message_id":"...","assistant_message_id":"...","model_code":"gpt-4o-mini","provider_mode":"mock"}
```
2. **`delta`** (поток фрагментов текста):
```json
{"text":"1. Цель и предпосылки\n"}
```
3. **`usage`** (финализация расчёта и остатки лимитов после `Settle`):
```json
{"prompt_tokens":120,"completion_tokens":340,"cost_rub":"0.0222","user_daily_remaining_rub":"95.7278","workspace_monthly_remaining_rub":"457.8778"}
```
4. **`done`** (успешное завершение потока):
```json
{"assistant_message_id":"...","status":"completed"}
```
5. **`error`** (сбой во время открытого потока; при закрытии клиента соединение прерывается и сообщение фиксируется как `aborted`):
```json
{"code":"AI_PROVIDER_ERROR","message":"Провайдер временно недоступен.","retryable":true}
```

---

## 5. Scenarios (6 готовых сценариев)

### `GET /api/v1/scenarios`
Возвращает каталог из **6 сценариев**:
- `text_edit` — «Тексты и редактура» (JSON -> SSE)
- `social_post` — «Посты для соцсетей» (JSON -> SSE)
- `image_card` — «Генерация изображений и карточек» (JSON -> Image JSON)
- `video_script` — «Сценарий видеоролика» (JSON -> SSE)
- `doc_analysis` — «Анализ текста и документов (.txt / .md)» (`multipart/form-data` -> SSE)
- `business_email` — «Деловое письмо» (JSON -> SSE)

### `POST /api/v1/workspaces/{workspace_id}/scenarios/{scenario_code}/run`
- Для `text_edit`, `social_post`, `video_script`, `business_email`: `application/json` с полями `model_code`, `inputs` (ключ-значение полей формы сценария). Возвращает **SSE-поток** (`meta | delta | usage | done | error`) и сохраняет результат в `chats` с `scenario_code`.
- Для `doc_analysis`: `multipart/form-data` с полями `model_code`, `task_prompt` и опциональным файлом `file` (**строго `.txt` или `.md`**, размер **<= 524 288 байт**, валидный UTF-8; любые другие расширения возвращают `400 UNSUPPORTED_FILE_TYPE`). Возвращает **SSE-поток**.
- Для `image_card`: `application/json` (`model_code`, `inputs`) -> запускает image-генерацию и возвращает `201 Created` с объектом изображения (см. раздел 6).

---

## 6. Images (генерация и галерея)

### `GET /api/v1/workspaces/{workspace_id}/images`
Галерея пространства (`limit`/`offset`). Каждый элемент содержит `id`, `model_code`, `scenario_code`, `prompt`, `content_url` (`/api/v1/workspaces/{workspace_id}/images/{id}/content`), `width`, `height`, `status`, `created_at`.

### `POST /api/v1/workspaces/{workspace_id}/images/generate`
**Request:** `{"model_code": "flux-schnell", "prompt": "Минималистичная тёмная 3D-иллюстрация...", "size": "1024x1024"}`
**Response (`201 Created`):** объект изображения + обновлённый `usage_summary` (`cost_rub`, остатки квот). При срабатывании Circuit Breaker — `429 LIMIT_EXCEEDED_*`.

### `GET /api/v1/workspaces/{workspace_id}/images/{image_id}/content`
Backend проверяет сессию и принадлежность к `workspace_id`, затем отвечает пустым телом `200 OK` с заголовками:
- `Content-Type: image/png` (или фактический `mime_type`)
- `X-Accel-Redirect: /internal-media/workspaces/{workspace_id}/{image_id}.png`
- `Cache-Control: private, max-age=3600`

### `DELETE /api/v1/workspaces/{workspace_id}/images/{image_id}`
Удаляет запись из `images` и файл из `MEDIA_ROOT`. **Response (`204 No Content`)**.

---

## 7. Academy v0.1

### `GET /api/v1/academy/cards`
Возвращает **6 практических карточек** (ровно по 1 на каждый из 6 сценариев):
```json
{
  "items": [
    {
      "id": "academy-doc-analysis",
      "scenario_code": "doc_analysis",
      "title": "Быстрый разбор регламента (.txt/.md)",
      "summary": "Выделение ключевых рисков, сроков и тезисов из текстового документа.",
      "prompt_tip": "Укажите аудиторию отчёта и формат вывода (таблица или 5 буллитов).",
      "recommended_model_code": "gpt-4o-mini",
      "preset_payload": {
        "task_prompt": "Сделай краткую выжимку документа: цели, риски, сроки и ответственные."
      }
    }
  ]
}
```

---

## 8. Deterministic Task Router («Интеллектуальный ввод»)

### `POST /api/v1/workspaces/{workspace_id}/router/classify`
Детерминированный backend-классификатор пользовательской задачи (без платных обращений к LLM; **0 ₽**, не создаёт записей в `usage_ledger`). Доступен участникам `workspace_id`.

**Инварианты:**
1. Классификатор **никогда не запускает** генерацию (особенно изображения/платные вызовы) автоматически (`auto_execute` всегда `false`).
2. При неоднозначном запросе возвращается `decision_status = "ambiguous"` с массивом `alternatives` (2–3 варианта) для выбора пользователем.
3. Пользователь на клиенте всегда может вручную переопределить предложенный режим (`NOVA LAB` сценарий или `NOVA PRO`).
4. Контракт стабилен и позволяет в будущем заменить реализацию `router_engine` с `"deterministic_v1"` на LLM Router на backend без изменения клиентского кода.
5. Текст `explanation` формулируется честно, без ложных заявлений об «интеллектуальном ИИ-агенте».

**Request (`200 OK`):**
```json
{
  "query": "Нужно сделать обложку и короткий пост про запуск пилота в Калужской области",
  "has_text_attachment": false,
  "attachment_extension": null
}
```
- Ограничения: `query` — строка от 1 до 4 000 символов (после `trim()`). Если `has_text_attachment = true`, `attachment_extension` допускает только `".txt"` или `".md"` (иначе `400 UNSUPPORTED_FILE_TYPE`).

**Response (`200 OK`):**
```json
{
  "router_engine": "deterministic_v1",
  "decision_status": "ambiguous",
  "confidence": 0.62,
  "recommended_mode": "lab",
  "recommended_tool": "scenario",
  "recommended_scenario_code": "social_post",
  "suggested_model_code": "gpt-4o-mini",
  "requires_confirmation": true,
  "auto_execute": false,
  "estimated_cost_tier": "low",
  "explanation": "Запрос содержит признаки сразу двух задач: подготовка поста (текстовый сценарий) и создание обложки (генерация изображения). Выберите подходящий инструмент перед запуском.",
  "alternatives": [
    {
      "mode": "lab",
      "tool": "scenario",
      "scenario_code": "social_post",
      "suggested_model_code": "gpt-4o-mini",
      "title": "Посты для соцсетей",
      "requires_confirmation": true,
      "estimated_cost_tier": "low"
    },
    {
      "mode": "lab",
      "tool": "scenario",
      "scenario_code": "image_card",
      "suggested_model_code": "flux-schnell",
      "title": "Генерация изображений и карточек",
      "requires_confirmation": true,
      "estimated_cost_tier": "medium"
    },
    {
      "mode": "pro",
      "tool": "chat",
      "scenario_code": null,
      "suggested_model_code": "gpt-4o-mini",
      "title": "Свободный диалог (NOVA PRO)",
      "requires_confirmation": true,
      "estimated_cost_tier": "low"
    }
  ]
}
```

#### Допустимые значения полей ответа
- `router_engine`: `"deterministic_v1"` *(в будущих версиях может меняться на `"llm_v1"` без изменения схемы ответа)*.
- `decision_status`:
  - `"matched"` — однозначно определена категория задачи и один основной инструмент (`recommended_*`);
  - `"ambiguous"` — найдено >= 2 равновероятных категорий; требуется выбор из `alternatives`;
  - `"fallback_chat"` — совпадений со специализированными сценариями недостаточно; предлагается свободный диалог в `NOVA PRO` (`recommended_mode = "pro"`, `recommended_tool = "chat"`, `recommended_scenario_code = null`).
- `recommended_mode`: `"lab"` | `"pro"`.
- `recommended_tool`: `"scenario"` | `"chat"` | `"image"`.
- `recommended_scenario_code`: один из 6 кодов (`"text_edit"`, `"social_post"`, `"image_card"`, `"video_script"`, `"doc_analysis"`, `"business_email"`) или `null`.
- `estimated_cost_tier`: `"low"` | `"medium"` (ориентир до запуска; для генерации изображений всегда `"medium"` и `requires_confirmation: true`).
