import * as Popover from '@radix-ui/react-popover';
import { ChevronDown, RotateCw } from 'lucide-react';
import { useWorkspace } from '@/state/workspace';
import { useUsage } from '@/state/queries';
import { formatRub, formatRubShort, quotaTone, remainingRatio, type QuotaTone } from '@/lib/money';
import { cn } from '@/lib/utils';
import { Skeleton } from '@/components/ui/Skeleton';
import { Tooltip } from '@/components/ui/Tooltip';
import { describeError } from '@/lib/errorText';

const toneText: Record<QuotaTone, string> = {
  success: 'text-fg',
  warning: 'text-warning',
  danger: 'text-danger',
};
const toneBar: Record<QuotaTone, string> = {
  success: 'bg-success',
  warning: 'bg-warning',
  danger: 'bg-danger',
};

function Bar({ ratio, className }: { ratio: number; className?: string }) {
  const tone = quotaTone(ratio);
  return (
    <div className={cn('h-1 overflow-hidden rounded-full bg-active', className)}>
      <div className={cn('h-full rounded-full transition-[width] duration-300', toneBar[tone])} style={{ width: `${ratio * 100}%` }} />
    </div>
  );
}

/**
 * Индикатор остатка лимита (правило 04 §4). Кратко — дневной лимит пользователя,
 * подробно — 3 уровня Circuit Breaker (user → workspace → global).
 * Минимальный из уровней определяет, сколько реально доступно.
 */
export function QuotaIndicator() {
  const { current } = useWorkspace();
  const usage = useUsage(current?.id);

  if (usage.isPending) {
    return (
      <div className="flex w-44 flex-col gap-1.5" aria-label="Загрузка лимита">
        <Skeleton className="h-3 w-32" />
        <Skeleton className="h-1 w-full" />
      </div>
    );
  }

  if (usage.isError) {
    const d = describeError(usage.error);
    return (
      <Tooltip content={`${d.title}. ${d.description}`}>
        <button
          type="button"
          onClick={() => usage.refetch()}
          className="flex h-8 items-center gap-1.5 rounded-md border border-danger/30 bg-danger-soft px-2.5 text-xs text-danger hover:border-danger/50"
        >
          <RotateCw className="size-3.5" strokeWidth={1.75} />
          Лимит недоступен · повторить
        </button>
      </Tooltip>
    );
  }

  const q = usage.data.quotas;
  const levels = [
    {
      key: 'user',
      label: 'Ваш лимит на сегодня',
      remaining: q.user_daily_remaining_rub,
      limit: q.user_daily_limit_rub,
      spent: q.user_daily_spent_rub,
    },
    {
      key: 'workspace',
      label: 'Квота пространства за месяц',
      remaining: q.workspace_monthly_remaining_rub,
      limit: q.workspace_monthly_limit_rub,
      spent: q.workspace_monthly_spent_rub,
    },
    {
      key: 'global',
      label: 'Общий бюджет платформы',
      remaining: q.global_remaining_rub,
      limit: q.global_budget_cap_rub,
      spent: q.global_spent_rub,
    },
  ].map((l) => ({ ...l, ratio: remainingRatio(l.remaining, l.limit) }));

  const user = levels[0]!;
  const bottleneck = levels.reduce((min, l) => (l.ratio < min.ratio ? l : min), user);
  const tone = quotaTone(bottleneck.ratio);

  return (
    <Popover.Root>
      <Popover.Trigger
        data-testid="quota-indicator"
        className="group flex h-9 items-center gap-3 rounded-md px-2.5 transition-colors hover:bg-hover data-[state=open]:bg-hover"
      >
        <div className="w-40 text-left">
          <p className="flex items-baseline justify-between gap-2 text-xs">
            <span className="text-fg-subtle">{bottleneck.key === 'user' ? 'Лимит на сегодня' : 'Доступно'}</span>
            <span className={cn('font-medium tabular-nums', toneText[tone])}>
              {formatRub(bottleneck.remaining)}
            </span>
          </p>
          <Bar ratio={bottleneck.ratio} className="mt-1" />
        </div>
        <ChevronDown className="size-3.5 text-fg-subtle transition-transform group-data-[state=open]:rotate-180" strokeWidth={1.75} />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={6}
          className="z-50 w-80 rounded-lg border border-line bg-elevated p-4 shadow-popover"
        >
          <p className="text-sm font-medium text-fg">Остаток лимитов</p>
          <p className="mt-0.5 text-xs text-fg-subtle">
            Запрос выполняется, только если не исчерпан ни один из уровней.
          </p>
          <ul className="mt-3 space-y-3.5">
            {levels.map((l) => {
              const t = quotaTone(l.ratio);
              return (
                <li key={l.key}>
                  <div className="flex items-baseline justify-between gap-2 text-xs">
                    <span className="text-fg-muted">{l.label}</span>
                    <span className={cn('font-medium tabular-nums', toneText[t])}>{formatRub(l.remaining)}</span>
                  </div>
                  <Bar ratio={l.ratio} className="mt-1.5" />
                  <p className="mt-1 text-xs text-fg-subtle tabular-nums">
                    Израсходовано {formatRub(l.spent)} из {formatRubShort(l.limit)}
                    {t === 'danger' && <span className="text-danger"> · исчерпан</span>}
                  </p>
                </li>
              );
            })}
          </ul>
          <p className="mt-4 border-t border-line pt-3 text-xs text-fg-subtle">
            Режим провайдера: <span className="font-mono text-warning">{usage.data.provider_mode}</span> — расходы
            тестовые и не списываются с реального бюджета.
          </p>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
