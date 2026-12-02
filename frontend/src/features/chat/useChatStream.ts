import { useCallback, useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api } from '@/api';
import { ApiError, isApiError } from '@/api/errors';
import type { SseEvent, SseMeta, UsageResponse } from '@/api/types';
import { moneyToUnits, unitsToMoney } from '@/lib/money';
import { queryKeys } from '@/state/queries';

export type TurnStatus = 'waiting' | 'streaming' | 'error' | 'aborted';

/** Текущий (ещё не сохранённый в кеше истории) обмен репликами. */
export interface PendingTurn {
  chatId: string;
  userContent: string;
  modelCode: string;
  assistantText: string;
  status: TurnStatus;
  meta: SseMeta | null;
  startedAt: string;
}

/** Ошибка последней отправки: pre-flight (лимиты, остановка) или event: error из потока. */
export interface SendError {
  error: unknown;
  content: string;
  chatId: string;
  phase: 'preflight' | 'stream';
}

export function useChatStream(workspaceId: string | undefined) {
  const queryClient = useQueryClient();
  const [pending, setPending] = useState<PendingTurn | null>(null);
  const [sendError, setSendError] = useState<SendError | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  // Смена пространства или размонтирование — обрываем поток.
  useEffect(() => {
    return () => abortRef.current?.abort();
  }, [workspaceId]);

  const applyUsage = useCallback(
    (wsId: string, userRemaining: string, wsRemaining: string) => {
      queryClient.setQueryData<UsageResponse>(queryKeys.usage(wsId), (old) => {
        if (!old) return old;
        const q = old.quotas;
        return {
          ...old,
          quotas: {
            ...q,
            user_daily_remaining_rub: userRemaining,
            user_daily_spent_rub: unitsToMoney(moneyToUnits(q.user_daily_limit_rub) - moneyToUnits(userRemaining)),
            workspace_monthly_remaining_rub: wsRemaining,
            workspace_monthly_spent_rub: unitsToMoney(
              moneyToUnits(q.workspace_monthly_limit_rub) - moneyToUnits(wsRemaining),
            ),
          },
        };
      });
    },
    [queryClient],
  );

  const finalize = useCallback(
    async (wsId: string, chatId: string) => {
      // Сначала дожидаемся актуальной истории с сервера, затем убираем временный обмен — без мерцания.
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.chat(wsId, chatId), exact: true }),
        queryClient.invalidateQueries({ queryKey: queryKeys.chats(wsId), exact: true }),
        queryClient.invalidateQueries({ queryKey: queryKeys.usage(wsId) }),
      ]);
      setPending(null);
    },
    [queryClient],
  );

  const send = useCallback(
    async (chatId: string, content: string, modelCode: string): Promise<'ok' | 'preflight_error'> => {
      if (!workspaceId) return 'preflight_error';
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setSendError(null);
      setPending({
        chatId,
        userContent: content,
        modelCode,
        assistantText: '',
        status: 'waiting',
        meta: null,
        startedAt: new Date().toISOString(),
      });

      let events: AsyncGenerator<SseEvent>;
      try {
        events = await api.streamMessage(workspaceId, chatId, { content, model_code: modelCode }, controller.signal);
      } catch (e) {
        setPending(null);
        if (controller.signal.aborted) return 'ok';
        setSendError({ error: e, content, chatId, phase: 'preflight' });
        void queryClient.invalidateQueries({ queryKey: queryKeys.usage(workspaceId) });
        return 'preflight_error';
      }

      let finished = false;
      try {
        for await (const ev of events) {
          switch (ev.event) {
            case 'meta':
              setPending((p) => (p ? { ...p, meta: ev.data, status: 'streaming' } : p));
              break;
            case 'delta':
              setPending((p) => (p ? { ...p, status: 'streaming', assistantText: p.assistantText + ev.data.text } : p));
              break;
            case 'usage':
              applyUsage(workspaceId, ev.data.user_daily_remaining_rub, ev.data.workspace_monthly_remaining_rub);
              break;
            case 'done':
              finished = true;
              break;
            case 'error':
              finished = true;
              setPending((p) => (p ? { ...p, status: 'error' } : p));
              setSendError({
                error: new ApiError({
                  status: 200,
                  code: ev.data.code,
                  message: ev.data.message,
                  retryable: ev.data.retryable,
                }),
                content,
                chatId,
                phase: 'stream',
              });
              break;
          }
        }
      } catch (e) {
        if (!controller.signal.aborted) {
          finished = true;
          setPending((p) => (p ? { ...p, status: 'error' } : p));
          setSendError({
            error: isApiError(e)
              ? e
              : new ApiError({ status: 0, code: 'NETWORK_ERROR', message: 'Соединение прервано.', retryable: true }),
            content,
            chatId,
            phase: 'stream',
          });
        }
      }

      if (controller.signal.aborted && !finished) {
        setPending((p) => (p ? { ...p, status: 'aborted' } : p));
      }
      if (abortRef.current === controller) abortRef.current = null;
      await finalize(workspaceId, chatId);
      return 'ok';
    },
    [workspaceId, queryClient, applyUsage, finalize],
  );

  const stop = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const clearError = useCallback(() => setSendError(null), []);

  return { pending, sendError, send, stop, clearError };
}
