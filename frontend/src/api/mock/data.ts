import type { Chat, Message, MeResponse, Model, UsageResponse } from '../types';

/** Фиктивные обезличенные данные. Никаких ПДн: логины и имена — технические. */

export const WS_PERSONAL = '7b1d4e8a-0000-4000-8000-222222222222';
export const WS_ORG = '9a4c1d2e-1111-4111-8111-333333333333';
export const USER_ID = '2c8b2c4e-8f12-4c11-9b3e-111111111111';

export const mockMe: MeResponse = {
  user: {
    id: USER_ID,
    login: 'kaluga_analyst_01',
    display_name: 'Аналитик 01',
    is_superadmin: false,
  },
  workspaces: [
    { id: WS_PERSONAL, name: 'Personal', type: 'personal', role: 'admin' },
    { id: WS_ORG, name: 'Минцифры Калуга — Пилот', type: 'organization', role: 'member' },
  ],
  limits_summary: {
    provider_mode: 'mock',
    user_daily_limit_rub: '100.0000',
    user_daily_spent_rub: '4.2500',
    global_budget_cap_rub: '2500.0000',
    global_spent_rub: '18.9000',
    emergency_stop: false,
  },
};

export const mockModels: Model[] = [
  {
    id: '11111111-aaaa-4aaa-8aaa-111111111111',
    code: 'gpt-4o-mini',
    display_name: 'GPT-4o mini',
    modality: 'text',
    max_context_tokens: 128000,
    input_price_per_1m_rub: '15.000000',
    output_price_per_1m_rub: '60.000000',
    unit_price_rub: '0.0000',
  },
  {
    id: '22222222-aaaa-4aaa-8aaa-222222222222',
    code: 'claude-3-5-haiku',
    display_name: 'Claude 3.5 Haiku',
    modality: 'text',
    max_context_tokens: 200000,
    input_price_per_1m_rub: '80.000000',
    output_price_per_1m_rub: '400.000000',
    unit_price_rub: '0.0000',
  },
  {
    id: '33333333-aaaa-4aaa-8aaa-333333333333',
    code: 'gemini-2.0-flash',
    display_name: 'Gemini 2.0 Flash',
    modality: 'text',
    max_context_tokens: 1000000,
    input_price_per_1m_rub: '10.000000',
    output_price_per_1m_rub: '40.000000',
    unit_price_rub: '0.0000',
  },
  {
    id: '44444444-aaaa-4aaa-8aaa-444444444444',
    code: 'deepseek-chat',
    display_name: 'DeepSeek V3',
    modality: 'text',
    max_context_tokens: 64000,
    input_price_per_1m_rub: '27.000000',
    output_price_per_1m_rub: '110.000000',
    unit_price_rub: '0.0000',
  },
  {
    id: '55555555-aaaa-4aaa-8aaa-555555555555',
    code: 'flux-schnell',
    display_name: 'FLUX.1 schnell',
    modality: 'image',
    max_context_tokens: 0,
    input_price_per_1m_rub: '0.000000',
    output_price_per_1m_rub: '0.000000',
    unit_price_rub: '0.3000',
  },
];

export function makeUsage(workspaceId: string): UsageResponse {
  const isOrg = workspaceId === WS_ORG;
  return {
    workspace_id: workspaceId,
    provider_mode: 'mock',
    period: 'current_month',
    quotas: {
      user_daily_limit_rub: '100.0000',
      user_daily_spent_rub: '4.2500',
      user_daily_remaining_rub: '95.7500',
      workspace_monthly_limit_rub: isOrg ? '500.0000' : '300.0000',
      workspace_monthly_spent_rub: isOrg ? '442.1000' : '42.1000',
      workspace_monthly_remaining_rub: isOrg ? '57.9000' : '257.9000',
      global_budget_cap_rub: '2500.0000',
      global_spent_rub: '65.0000',
      global_remaining_rub: '2435.0000',
    },
    by_model: [{ model_code: 'gpt-4o-mini', display_name: 'GPT-4o mini', requests: 14, cost_rub: '12.4000' }],
    by_member: [{ user_id: USER_ID, display_name: 'Аналитик 01', requests: 14, cost_rub: '12.4000' }],
  };
}

const iso = (minutesAgo: number) => new Date(Date.now() - minutesAgo * 60_000).toISOString().replace(/\.\d{3}Z$/, 'Z');

interface SeedChat {
  chat: Chat;
  messages: Message[];
}

function seed(
  workspaceId: string,
  id: string,
  title: string,
  model: string,
  minutesAgo: number,
  dialog: [string, string][],
): SeedChat {
  const messages: Message[] = [];
  dialog.forEach(([q, a], i) => {
    const t = minutesAgo + (dialog.length - i) * 2;
    messages.push({
      id: `${id}-u${i}`,
      role: 'user',
      content: q,
      attachment_name: null,
      model_code: null,
      prompt_tokens: null,
      completion_tokens: null,
      status: 'completed',
      created_at: iso(t),
    });
    messages.push({
      id: `${id}-a${i}`,
      role: 'assistant',
      content: a,
      attachment_name: null,
      model_code: model,
      prompt_tokens: 120 + i * 40,
      completion_tokens: 260 + i * 30,
      status: 'completed',
      created_at: iso(t - 1),
    });
  });
  return {
    chat: {
      id,
      workspace_id: workspaceId,
      model_code: model,
      scenario_code: null,
      title,
      created_at: iso(minutesAgo + dialog.length * 2 + 1),
      updated_at: iso(minutesAgo),
    },
    messages,
  };
}

export function seedChats(): Map<string, SeedChat[]> {
  return new Map([
    [
      WS_PERSONAL,
      [
        seed(WS_PERSONAL, 'c-0001', 'Структура аналитической записки', 'gpt-4o-mini', 12, [
          [
            'Составь структуру аналитической записки по внедрению ИИ в работу МФЦ.',
            'Предлагаю следующую структуру записки:\n\n1. Цель и предпосылки\n   — текущая нагрузка на операторов, типовые обращения.\n2. Сценарии применения\n   — классификация обращений, подготовка черновиков ответов, подсказки оператору.\n3. Ограничения\n   — обезличенность данных, ручная проверка ответов, отсутствие ПДн во входных данных.\n4. Пилот\n   — 1–2 офиса, 6 недель, метрики: время обработки, доля доработок.\n5. Бюджет и риски\n6. Решение и следующие шаги',
          ],
          [
            'Сократи до 4 разделов.',
            'Сокращённый вариант:\n\n1. Цель и предпосылки\n2. Сценарии и ограничения\n3. Пилот и метрики\n4. Бюджет, риски и решение',
          ],
        ]),
        seed(WS_PERSONAL, 'c-0002', 'Тезисы к совещанию по цифровизации', 'claude-3-5-haiku', 180, [
          [
            'Дай 5 тезисов к совещанию о цифровизации сельских поселений.',
            '1. Связность — приоритет: без устойчивого интернета цифровые сервисы не работают.\n2. Один вход для жителя: госуслуги + местные сервисы в одном окне.\n3. Цифровые помощники в администрациях поселений.\n4. Обучение специалистов на местах, а не только в райцентре.\n5. Измеримые цели: доля обращений онлайн и время ответа.',
          ],
        ]),
        seed(WS_PERSONAL, 'c-0003', 'Редактура пресс-релиза', 'gemini-2.0-flash', 1500, [
          [
            'Сделай текст короче и нейтральнее: «Уникальный и революционный проект впервые в истории региона…»',
            '«В регионе стартовал пилотный проект…» — без оценочных эпитетов, с фактом в первой фразе.',
          ],
        ]),
      ],
    ],
    [
      WS_ORG,
      [
        seed(WS_ORG, 'c-0101', 'План пилота на 6 недель', 'gpt-4o-mini', 45, [
          [
            'Разбей пилот на этапы по неделям.',
            'Неделя 1 — подготовка и обучение.\nНедели 2–4 — работа в пилотных офисах.\nНеделя 5 — сбор метрик.\nНеделя 6 — отчёт и решение о масштабировании.',
          ],
        ]),
      ],
    ],
  ]);
}

/** Шаблонные ответы мок-провайдера (имитация стриминга). */
export const mockReplies: string[] = [
  'Ниже — рабочий черновик.\n\n1. Контекст\n   Кратко опишите исходную ситуацию и почему вопрос актуален сейчас.\n2. Ключевые тезисы\n   — что предлагается;\n   — какие ресурсы нужны;\n   — какой ожидается результат.\n3. Риски и ограничения\n   Укажите 2–3 основных риска и меры по их снижению.\n4. Следующие шаги\n   Ответственные и сроки.\n\nЕсли нужно, могу переписать в формате служебной записки или сократить до одного абзаца.',
  'Коротко по сути:\n\n— Цель: сократить время подготовки типовых документов.\n— Подход: шаблоны + проверка специалистом.\n— Метрика: среднее время подготовки документа до и после.\n\nУточните аудиторию, и я адаптирую стиль изложения.',
  'Вариант формулировки:\n\n«По итогам обсуждения предлагается провести пилот в двух подразделениях в течение шести недель с последующей оценкой результатов по согласованным метрикам».\n\nМогу подготовить ещё два варианта — более формальный и более краткий.',
];
