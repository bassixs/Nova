import { ApiError, isApiError, limitLevelOf } from '@/api/errors';
import { formatRub } from '@/lib/money';

export interface ErrorDescription {
  title: string;
  description: string;
  code: string | null;
  requestId: string | null;
  /** Можно ли повторить тот же запрос без смены условий. */
  retryable: boolean;
  kind: 'limit' | 'stop' | 'provider' | 'network' | 'access' | 'generic';
}

/** Человекочитаемое описание ошибок по реестру api-contracts.md §1.2. */
export function describeError(e: unknown): ErrorDescription {
  if (!isApiError(e)) {
    return {
      title: 'Что-то пошло не так',
      description: 'Произошла непредвиденная ошибка. Повторите попытку.',
      code: null,
      requestId: null,
      retryable: true,
      kind: 'generic',
    };
  }
  const base = { code: e.code, requestId: e.requestId };
  const level = limitLevelOf(e.code);
  if (level) {
    const amounts = spentOfLimit(e);
    const map = {
      user: {
        title: 'Дневной лимит исчерпан',
        description: `Ваш персональный лимит на сегодня израсходован${amounts}. Он обновится в начале следующих суток.`,
      },
      workspace: {
        title: 'Квота пространства исчерпана',
        description: `Месячная квота текущего рабочего пространства израсходована${amounts}. Обратитесь к администратору пространства или переключитесь в другое.`,
      },
      global: {
        title: 'Достигнут общий лимит платформы',
        description: `Общий бюджет Альфа-стенда на генерацию исчерпан${amounts}. Генерация временно недоступна для всех пользователей.`,
      },
    } as const;
    return { ...base, ...map[level], retryable: false, kind: 'limit' };
  }
  switch (e.code) {
    case 'EMERGENCY_STOP_ACTIVE':
      return {
        ...base,
        title: 'Генерация приостановлена',
        description: 'Администратор платформы временно остановил генерацию. История диалогов доступна для просмотра.',
        retryable: false,
        kind: 'stop',
      };
    case 'AI_PROVIDER_ERROR':
      return {
        ...base,
        title: 'Провайдер моделей недоступен',
        description: 'Ответ не был сформирован. Средства за незавершённый запрос не списываются. Повторите попытку или выберите другую модель.',
        retryable: true,
        kind: 'provider',
      };
    case 'NETWORK_ERROR':
      return { ...base, title: 'Нет связи с сервером', description: e.message, retryable: true, kind: 'network' };
    case 'FORBIDDEN_WORKSPACE':
    case 'FORBIDDEN_ROLE':
    case 'NOT_FOUND':
      return { ...base, title: 'Нет доступа', description: e.message, retryable: false, kind: 'access' };
    default:
      return { ...base, title: 'Ошибка запроса', description: e.message, retryable: e.retryable, kind: 'generic' };
  }
}

function spentOfLimit(e: ApiError): string {
  const { spent_rub, limit_rub } = e.details ?? {};
  if (typeof spent_rub === 'string' && typeof limit_rub === 'string') {
    return ` (${formatRub(spent_rub)} из ${formatRub(limit_rub)})`;
  }
  return '';
}
