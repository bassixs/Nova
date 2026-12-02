import { AlertCircle, CircleStop } from 'lucide-react';
import type { Message, Model } from '@/api/types';
import { Skeleton } from '@/components/ui/Skeleton';
import { cn, formatTime } from '@/lib/utils';
import type { PendingTurn } from './useChatStream';

export function MessageListSkeleton() {
  return (
    <div className="mx-auto w-full max-w-190 space-y-8 px-6 py-8" aria-label="Загрузка диалога">
      <div className="flex justify-end">
        <Skeleton className="h-10 w-2/5 rounded-lg" />
      </div>
      <div className="space-y-2">
        <Skeleton className="h-3 w-28" />
        <Skeleton className="h-3.5 w-full" />
        <Skeleton className="h-3.5 w-11/12" />
        <Skeleton className="h-3.5 w-3/5" />
      </div>
      <div className="flex justify-end">
        <Skeleton className="h-10 w-1/3 rounded-lg" />
      </div>
      <div className="space-y-2">
        <Skeleton className="h-3 w-28" />
        <Skeleton className="h-3.5 w-10/12" />
        <Skeleton className="h-3.5 w-2/3" />
      </div>
    </div>
  );
}

function UserBubble({ content, time }: { content: string; time?: string }) {
  return (
    <div className="flex flex-col items-end" data-role="user">
      <div className="max-w-[85%] rounded-lg bg-elevated px-3.5 py-2.5 text-base whitespace-pre-wrap text-fg">{content}</div>
      {time && <span className="mt-1 text-xs text-fg-subtle tabular-nums">{time}</span>}
    </div>
  );
}

function AssistantBlock({
  content,
  modelName,
  time,
  status,
  tokens,
}: {
  content: string;
  modelName: string;
  time?: string;
  status: Message['status'] | 'waiting';
  tokens?: number | null;
}) {
  return (
    <div data-role="assistant" data-status={status}>
      <p className="mb-1.5 flex items-center gap-1.5 text-xs text-fg-subtle">
        <span className="font-medium text-fg-muted">{modelName}</span>
        {time && (
          <>
            <span>·</span>
            <span className="tabular-nums">{time}</span>
          </>
        )}
        {tokens != null && status === 'completed' && (
          <>
            <span>·</span>
            <span className="tabular-nums">{tokens} ток.</span>
          </>
        )}
      </p>

      {status === 'waiting' ? (
        <div className="flex h-6 items-center gap-2 text-sm text-fg-subtle" role="status">
          <span className="flex gap-1" aria-hidden>
            {[0, 1, 2].map((i) => (
              <span
                key={i}
                className="size-1.5 animate-dot rounded-full bg-fg-subtle"
                style={{ animationDelay: `${i * 0.15}s` }}
              />
            ))}
          </span>
          Модель готовит ответ…
        </div>
      ) : (
        <div className="text-base whitespace-pre-wrap text-fg">
          {content}
          {status === 'streaming' && (
            <span aria-hidden className="ml-0.5 inline-block h-4 w-0.5 translate-y-0.5 animate-blink bg-accent" />
          )}
        </div>
      )}

      {status === 'aborted' && (
        <p className="mt-2 flex items-center gap-1.5 text-xs text-fg-subtle">
          <CircleStop className="size-3.5" strokeWidth={1.75} />
          Генерация остановлена
        </p>
      )}
      {status === 'error' && (
        <p className="mt-2 flex items-center gap-1.5 text-xs text-danger">
          <AlertCircle className="size-3.5" strokeWidth={1.75} />
          Ответ прерван из-за ошибки провайдера
        </p>
      )}
    </div>
  );
}

export function MessageList({
  messages,
  pending,
  models,
  className,
}: {
  messages: Message[];
  pending: PendingTurn | null;
  models: Model[];
  className?: string;
}) {
  const nameOf = (code: string | null) => models.find((m) => m.code === code)?.display_name ?? code ?? 'Модель';
  const hiddenIds = new Set([pending?.meta?.user_message_id, pending?.meta?.assistant_message_id].filter(Boolean));
  const visible = messages.filter((m) => m.role !== 'system' && !hiddenIds.has(m.id));

  return (
    <div className={cn('mx-auto w-full max-w-190 space-y-7 px-6 py-8', className)} data-testid="message-list">
      {visible.map((m) =>
        m.role === 'user' ? (
          <UserBubble key={m.id} content={m.content} time={formatTime(m.created_at)} />
        ) : (
          <AssistantBlock
            key={m.id}
            content={m.content}
            modelName={nameOf(m.model_code)}
            time={formatTime(m.created_at)}
            status={m.status}
            tokens={m.completion_tokens}
          />
        ),
      )}
      {pending && (
        <>
          <UserBubble content={pending.userContent} />
          <AssistantBlock
            content={pending.assistantText}
            modelName={nameOf(pending.modelCode)}
            status={pending.status}
          />
        </>
      )}
    </div>
  );
}
