import { NavLink } from 'react-router';
import { MessagesSquare, Plus, RotateCw } from 'lucide-react';
import type { Chat } from '@/api/types';
import { Button } from '@/components/ui/Button';
import { Skeleton } from '@/components/ui/Skeleton';
import { EmptyState } from '@/components/states/EmptyState';
import { ErrorState } from '@/components/states/ErrorState';
import { cn, formatRelative } from '@/lib/utils';

export function ChatHistory({
  chats,
  isPending,
  error,
  onRetry,
  onNew,
}: {
  chats: Chat[] | undefined;
  isPending: boolean;
  error: unknown;
  onRetry: () => void;
  onNew: () => void;
}) {
  return (
    <aside
      aria-label="История диалогов"
      className="hidden w-70 shrink-0 flex-col border-r border-line min-[1100px]:flex"
    >
      <div className="flex h-12 items-center justify-between px-4">
        <p className="text-sm font-medium text-fg">История</p>
        <Button size="sm" variant="ghost" onClick={onNew} data-testid="new-chat">
          <Plus className="size-3.5" strokeWidth={2} />
          Новый
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {isPending ? (
          <ul className="space-y-1 px-2 pt-1" aria-label="Загрузка истории">
            {Array.from({ length: 6 }, (_, i) => (
              <li key={i} className="space-y-1.5 py-2">
                <Skeleton className="h-3.5" style={{ width: `${85 - (i % 3) * 15}%` }} />
                <Skeleton className="h-2.5 w-16" />
              </li>
            ))}
          </ul>
        ) : error ? (
          <ErrorState
            variant="inline"
            error={error}
            className="mx-1"
            actions={
              <Button size="sm" onClick={onRetry}>
                <RotateCw className="size-3.5" strokeWidth={1.75} />
                Повторить
              </Button>
            }
          />
        ) : !chats?.length ? (
          <EmptyState
            size="sm"
            icon={MessagesSquare}
            title="Диалогов пока нет"
            description="Здесь появятся диалоги текущего пространства."
          />
        ) : (
          <ul className="space-y-px" data-testid="chat-history">
            {chats.map((c) => (
              <li key={c.id}>
                <NavLink
                  to={`/chat/${c.id}`}
                  className={({ isActive }) =>
                    cn(
                      'block rounded-md px-2.5 py-2 transition-colors',
                      isActive ? 'bg-active' : 'hover:bg-hover',
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      <p className={cn('truncate text-sm', isActive ? 'text-fg' : 'text-fg-muted')}>{c.title}</p>
                      <p className="mt-0.5 flex gap-1.5 text-xs text-fg-subtle">
                        <span className="tabular-nums">{formatRelative(c.updated_at)}</span>
                        <span>·</span>
                        <span className="truncate font-mono">{c.model_code}</span>
                      </p>
                    </>
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        )}
      </div>
    </aside>
  );
}
