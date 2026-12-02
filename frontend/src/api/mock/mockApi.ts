import type { NovaApi } from '../client';
import { ApiError } from '../errors';
import { parseSseStream } from '../sse';
import type {
  ApiErrorBody,
  Chat,
  ChatDetail,
  CreateChatRequest,
  LimitLevel,
  Message,
  SseEvent,
  StreamMessageRequest,
  UsageResponse,
} from '../types';
import { moneyToUnits, unitsToMoney } from '@/lib/money';
import { isoNow } from '@/lib/utils';
import { makeUsage, mockMe, mockModels, mockReplies, seedChats } from './data';
import { getMockScenario } from './scenario';

/**
 * Мок-адаптер API (эквивалент AI_PROVIDER_MODE=mock на клиенте).
 * Никаких сетевых запросов: данные хранятся в памяти вкладки, формы ответов — строго по api-contracts.md.
 */

const store = seedChats();
/** Потрачено в текущей сессии мок-стенда, в десятитысячных рубля. */
const sessionSpent = { user: 0, global: 0, workspace: new Map<string, number>() };
let replyCursor = 0;
let idCounter = 1000;

const nextId = (prefix: string) => `${prefix}-${(idCounter++).toString(36)}`;
const requestId = () => `req_${Math.random().toString(16).slice(2, 10)}`;

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(new DOMException('Aborted', 'AbortError'));
    const t = setTimeout(resolve, ms);
    signal?.addEventListener(
      'abort',
      () => {
        clearTimeout(t);
        reject(new DOMException('Aborted', 'AbortError'));
      },
      { once: true },
    );
  });
}

function latency(): Promise<void> {
  return sleep(getMockScenario() === 'slow' ? 2500 : 350 + Math.random() * 250);
}

function networkError(): ApiError {
  return new ApiError({
    status: 0,
    code: 'NETWORK_ERROR',
    message: 'Не удалось связаться с сервером. Проверьте соединение и повторите попытку.',
    retryable: true,
  });
}

function errorBody(code: ApiErrorBody['error']['code'], message: string, details?: ApiErrorBody['error']['details']): ApiErrorBody {
  return { error: { code, message, details, request_id: requestId() } };
}

function workspaceChats(workspaceId: string) {
  const list = store.get(workspaceId);
  if (!list) {
    throw ApiError.fromBody(403, errorBody('FORBIDDEN_WORKSPACE', 'Нет доступа к рабочему пространству.'));
  }
  return list;
}

function usageFor(workspaceId: string): UsageResponse {
  const base = makeUsage(workspaceId);
  const q = { ...base.quotas };
  const apply = (limitKey: keyof typeof q, spentKey: keyof typeof q, remKey: keyof typeof q, extra: number) => {
    const limit = moneyToUnits(q[limitKey]);
    const spent = Math.min(limit, moneyToUnits(q[spentKey]) + extra);
    q[spentKey] = unitsToMoney(spent);
    q[remKey] = unitsToMoney(limit - spent);
  };
  apply('user_daily_limit_rub', 'user_daily_spent_rub', 'user_daily_remaining_rub', sessionSpent.user);
  apply(
    'workspace_monthly_limit_rub',
    'workspace_monthly_spent_rub',
    'workspace_monthly_remaining_rub',
    sessionSpent.workspace.get(workspaceId) ?? 0,
  );
  apply('global_budget_cap_rub', 'global_spent_rub', 'global_remaining_rub', sessionSpent.global);

  // Сценарии Circuit Breaker: соответствующий уровень показан исчерпанным.
  const exhaust = (limitKey: keyof typeof q, spentKey: keyof typeof q, remKey: keyof typeof q) => {
    q[spentKey] = q[limitKey];
    q[remKey] = '0.0000';
  };
  const scenario = getMockScenario();
  if (scenario === 'limit_user') exhaust('user_daily_limit_rub', 'user_daily_spent_rub', 'user_daily_remaining_rub');
  if (scenario === 'limit_workspace')
    exhaust('workspace_monthly_limit_rub', 'workspace_monthly_spent_rub', 'workspace_monthly_remaining_rub');
  if (scenario === 'limit_global') exhaust('global_budget_cap_rub', 'global_spent_rub', 'global_remaining_rub');

  return { ...base, quotas: q };
}

const LIMIT_MESSAGES: Record<LimitLevel, { code: ApiErrorBody['error']['code']; message: string }> = {
  user: { code: 'LIMIT_EXCEEDED_USER', message: 'Дневной лимит пользователя исчерпан.' },
  workspace: { code: 'LIMIT_EXCEEDED_WORKSPACE', message: 'Месячный лимит рабочего пространства исчерпан.' },
  global: { code: 'LIMIT_EXCEEDED_GLOBAL', message: 'Достигнут общий лимит платформы.' },
};

function preflight(workspaceId: string): void {
  const scenario = getMockScenario();
  const q = usageFor(workspaceId).quotas;
  const levels: [LimitLevel, string, string][] = [
    ['user', q.user_daily_limit_rub, q.user_daily_spent_rub],
    ['workspace', q.workspace_monthly_limit_rub, q.workspace_monthly_spent_rub],
    ['global', q.global_budget_cap_rub, q.global_spent_rub],
  ];
  if (scenario === 'emergency_stop') {
    throw ApiError.fromBody(
      503,
      errorBody('EMERGENCY_STOP_ACTIVE', 'Генерация временно остановлена администратором платформы.'),
    );
  }
  for (const [level, limit, spent] of levels) {
    if (moneyToUnits(spent) >= moneyToUnits(limit)) {
      const { code, message } = LIMIT_MESSAGES[level];
      throw ApiError.fromBody(429, errorBody(code, message, { level, limit_rub: limit, spent_rub: spent }));
    }
  }
}

function frame(e: SseEvent): string {
  return `event: ${e.event}\ndata: ${JSON.stringify(e.data)}\n\n`;
}

function chunkText(text: string): string[] {
  // Фрагменты по 1–3 слова с сохранением пробелов и переносов — как у реального провайдера.
  const tokens = text.match(/\S+\s*/g) ?? [];
  const out: string[] = [];
  for (let i = 0; i < tokens.length; ) {
    const n = 1 + Math.floor(Math.random() * 3);
    out.push(tokens.slice(i, i + n).join(''));
    i += n;
  }
  return out;
}

export const mockApi: NovaApi = {
  async getMe() {
    await latency();
    return structuredClone(mockMe);
  },

  async getModels() {
    await latency();
    return { items: structuredClone(mockModels) };
  },

  async getUsage(workspaceId) {
    await latency();
    if (getMockScenario() === 'error') throw networkError();
    workspaceChats(workspaceId);
    return usageFor(workspaceId);
  },

  async listChats(workspaceId, params) {
    await latency();
    if (getMockScenario() === 'error') throw networkError();
    const limit = params?.limit ?? 20;
    const offset = params?.offset ?? 0;
    const all = getMockScenario() === 'empty' ? [] : workspaceChats(workspaceId);
    const sorted = [...all].map((c) => c.chat).sort((a, b) => b.updated_at.localeCompare(a.updated_at));
    return { items: structuredClone(sorted.slice(offset, offset + limit)), total: sorted.length, limit, offset };
  },

  async getChat(workspaceId, chatId) {
    await latency();
    if (getMockScenario() === 'error') throw networkError();
    const found = workspaceChats(workspaceId).find((c) => c.chat.id === chatId);
    if (!found) throw ApiError.fromBody(404, errorBody('NOT_FOUND', 'Диалог не найден.'));
    return structuredClone<ChatDetail>({ ...found.chat, messages: found.messages });
  },

  async createChat(workspaceId, body: CreateChatRequest) {
    await sleep(200);
    if (getMockScenario() === 'error') throw networkError();
    const now = isoNow();
    const chat: Chat = {
      id: nextId('c'),
      workspace_id: workspaceId,
      model_code: body.model_code,
      scenario_code: null,
      title: body.title,
      created_at: now,
      updated_at: now,
    };
    workspaceChats(workspaceId).unshift({ chat, messages: [] });
    return structuredClone(chat);
  },

  async deleteChat(workspaceId, chatId) {
    await latency();
    const list = workspaceChats(workspaceId);
    const idx = list.findIndex((c) => c.chat.id === chatId);
    if (idx === -1) throw ApiError.fromBody(404, errorBody('NOT_FOUND', 'Диалог не найден.'));
    list.splice(idx, 1);
  },

  async streamMessage(workspaceId, chatId, body: StreamMessageRequest, signal) {
    await sleep(getMockScenario() === 'slow' ? 1200 : 300, signal);
    const entry = workspaceChats(workspaceId).find((c) => c.chat.id === chatId);
    if (!entry) throw ApiError.fromBody(404, errorBody('NOT_FOUND', 'Диалог не найден.'));
    preflight(workspaceId);

    const model = mockModels.find((m) => m.code === body.model_code && m.modality === 'text');
    if (!model) throw ApiError.fromBody(403, errorBody('FEATURE_DISABLED', 'Модель недоступна.'));

    const scenario = getMockScenario();
    const reply = mockReplies[replyCursor++ % mockReplies.length] ?? '';
    const chunks = chunkText(reply);
    const failAt = scenario === 'stream_error' ? Math.floor(chunks.length * 0.4) : -1;

    const now = isoNow();
    const userMsg: Message = {
      id: nextId('m'),
      role: 'user',
      content: body.content,
      attachment_name: null,
      model_code: null,
      prompt_tokens: null,
      completion_tokens: null,
      status: 'completed',
      created_at: now,
    };
    const assistantMsg: Message = {
      id: nextId('m'),
      role: 'assistant',
      content: '',
      attachment_name: null,
      model_code: model.code,
      prompt_tokens: null,
      completion_tokens: null,
      status: 'streaming',
      created_at: now,
    };
    entry.messages.push(userMsg, assistantMsg);
    entry.chat.updated_at = now;
    entry.chat.model_code = model.code;

    const encoder = new TextEncoder();
    let cancelled = false;

    const stream = new ReadableStream<Uint8Array>({
      async start(controller) {
        const send = (e: SseEvent) => controller.enqueue(encoder.encode(frame(e)));
        try {
          send({
            event: 'meta',
            data: {
              chat_id: chatId,
              user_message_id: userMsg.id,
              assistant_message_id: assistantMsg.id,
              model_code: model.code,
              provider_mode: 'mock',
            },
          });
          await sleep(scenario === 'slow' ? 2000 : 700);
          controller.enqueue(encoder.encode(': ping\n\n'));

          for (let i = 0; i < chunks.length; i++) {
            if (cancelled) return;
            if (i === failAt) {
              assistantMsg.status = 'error';
              send({
                event: 'error',
                data: { code: 'AI_PROVIDER_ERROR', message: 'Провайдер временно недоступен.', retryable: true },
              });
              controller.close();
              return;
            }
            const text = chunks[i] ?? '';
            assistantMsg.content += text;
            send({ event: 'delta', data: { text } });
            await sleep(25 + Math.random() * 45);
          }
          if (cancelled) return;

          const promptTokens = Math.ceil(body.content.length / 3) + 40;
          const completionTokens = Math.ceil(reply.length / 3);
          const cost = Math.round(
            (promptTokens * moneyToUnits(model.input_price_per_1m_rub) +
              completionTokens * moneyToUnits(model.output_price_per_1m_rub)) /
              1_000_000,
          );
          sessionSpent.user += cost;
          sessionSpent.global += cost;
          sessionSpent.workspace.set(workspaceId, (sessionSpent.workspace.get(workspaceId) ?? 0) + cost);
          const q = usageFor(workspaceId).quotas;

          assistantMsg.status = 'completed';
          assistantMsg.prompt_tokens = promptTokens;
          assistantMsg.completion_tokens = completionTokens;

          send({
            event: 'usage',
            data: {
              prompt_tokens: promptTokens,
              completion_tokens: completionTokens,
              cost_rub: unitsToMoney(cost),
              user_daily_remaining_rub: q.user_daily_remaining_rub,
              workspace_monthly_remaining_rub: q.workspace_monthly_remaining_rub,
            },
          });
          send({ event: 'done', data: { assistant_message_id: assistantMsg.id, status: 'completed' } });
          controller.close();
        } catch {
          // Поток отменён клиентом.
        }
      },
      cancel() {
        cancelled = true;
        // Контракт: при закрытии клиента сообщение фиксируется как aborted.
        if (assistantMsg.status === 'streaming') assistantMsg.status = 'aborted';
      },
    });

    return parseSseStream(stream, signal);
  },
};
