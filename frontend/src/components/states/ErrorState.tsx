import type { ReactNode } from 'react';
import { AlertCircle, Ban, CircleSlash, WifiOff } from 'lucide-react';
import { describeError, type ErrorDescription } from '@/lib/errorText';
import { cn } from '@/lib/utils';

const icons: Record<ErrorDescription['kind'], typeof AlertCircle> = {
  limit: CircleSlash,
  stop: Ban,
  provider: AlertCircle,
  network: WifiOff,
  access: Ban,
  generic: AlertCircle,
};

/**
 * Состояние `error`: понятный текст, код ошибки и безопасное действие восстановления.
 * variant="block" — по центру области; variant="inline" — компактный блок над полем ввода / в списке.
 */
export function ErrorState({
  error,
  actions,
  variant = 'block',
  className,
}: {
  error: unknown;
  actions?: ReactNode;
  variant?: 'block' | 'inline';
  className?: string;
}) {
  const d = describeError(error);
  const Icon = icons[d.kind];

  if (variant === 'inline') {
    return (
      <div
        role="alert"
        className={cn('flex gap-3 rounded-lg border border-danger/30 bg-danger-soft px-3.5 py-3', className)}
      >
        <Icon className="mt-0.5 size-4 shrink-0 text-danger" strokeWidth={1.75} />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-fg">{d.title}</p>
          <p className="mt-0.5 text-sm text-fg-muted">{d.description}</p>
          <ErrorMeta d={d} />
          {actions && <div className="mt-2.5 flex flex-wrap gap-2">{actions}</div>}
        </div>
      </div>
    );
  }

  return (
    <div role="alert" className={cn('flex flex-col items-center px-6 py-10 text-center', className)}>
      <div className="flex size-10 items-center justify-center rounded-lg border border-danger/30 bg-danger-soft">
        <Icon className="size-5 text-danger" strokeWidth={1.75} />
      </div>
      <p className="mt-4 text-md font-medium text-fg">{d.title}</p>
      <p className="mt-1 max-w-sm text-sm text-fg-muted">{d.description}</p>
      <ErrorMeta d={d} />
      {actions && <div className="mt-4 flex flex-wrap justify-center gap-2">{actions}</div>}
    </div>
  );
}

function ErrorMeta({ d }: { d: ErrorDescription }) {
  if (!d.code) return null;
  return (
    <p className="mt-1.5 font-mono text-xs text-fg-subtle">
      {d.code}
      {d.requestId ? ` · ${d.requestId}` : ''}
    </p>
  );
}
