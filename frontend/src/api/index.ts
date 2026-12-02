import type { NovaApi } from './client';
import { mockApi } from './mock/mockApi';

/**
 * Точка выбора реализации API. В TASK-001 доступен только мок-адаптер (VITE_API_MODE=mock).
 * HTTP-клиент к /api/v1 подключается отдельной задачей после готовности backend (TASK-002).
 */
export const API_MODE: 'mock' = 'mock';

export const api: NovaApi = mockApi;
