/**
 * Сценарии мок-стенда для демонстрации 4 обязательных состояний и срабатывания Circuit Breaker.
 * Переключаются через query-параметр `?mock=<сценарий>` или панель «Стенд» в верхней панели.
 * Значение хранится в sessionStorage, чтобы переживать навигацию внутри SPA.
 */
export const MOCK_SCENARIOS = [
  { id: 'default', label: 'Штатный режим', hint: 'Данные, стриминг ответа' },
  { id: 'slow', label: 'Медленная сеть', hint: 'Скелетоны загрузки ~2.5 с' },
  { id: 'empty', label: 'Пустое пространство', hint: 'История чатов пуста' },
  { id: 'error', label: 'Сервер недоступен', hint: 'Ошибка загрузки данных' },
  { id: 'stream_error', label: 'Сбой провайдера', hint: 'event: error в середине потока' },
  { id: 'limit_user', label: 'Лимит пользователя', hint: '429 LIMIT_EXCEEDED_USER' },
  { id: 'limit_workspace', label: 'Квота пространства', hint: '429 LIMIT_EXCEEDED_WORKSPACE' },
  { id: 'limit_global', label: 'Глобальный потолок', hint: '429 LIMIT_EXCEEDED_GLOBAL' },
  { id: 'emergency_stop', label: 'Аварийная остановка', hint: '503 EMERGENCY_STOP_ACTIVE' },
] as const;

export type MockScenario = (typeof MOCK_SCENARIOS)[number]['id'];

const STORAGE_KEY = 'novalab.mockScenario';
const listeners = new Set<() => void>();

function isScenario(v: string | null): v is MockScenario {
  return !!v && MOCK_SCENARIOS.some((s) => s.id === v);
}

function readInitial(): MockScenario {
  const fromUrl = new URLSearchParams(window.location.search).get('mock');
  if (isScenario(fromUrl)) {
    sessionStorage.setItem(STORAGE_KEY, fromUrl);
    return fromUrl;
  }
  const stored = sessionStorage.getItem(STORAGE_KEY);
  return isScenario(stored) ? stored : 'default';
}

let current: MockScenario = readInitial();

export function getMockScenario(): MockScenario {
  return current;
}

export function setMockScenario(next: MockScenario): void {
  current = next;
  sessionStorage.setItem(STORAGE_KEY, next);
  const url = new URL(window.location.href);
  if (next === 'default') url.searchParams.delete('mock');
  else url.searchParams.set('mock', next);
  window.history.replaceState(window.history.state, '', url);
  listeners.forEach((l) => l());
}

export function subscribeMockScenario(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
