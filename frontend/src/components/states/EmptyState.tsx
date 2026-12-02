import type { ReactNode } from 'react';
import type { LucideIcon } from 'lucide-react';
import { cn } from '@/lib/utils';

/** Состояние `empty`: заголовок, одна строка пояснения и одно понятное следующее действие. */
export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  className,
  size = 'md',
}: {
  icon?: LucideIcon;
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
  size?: 'sm' | 'md';
}) {
  return (
    <div className={cn('flex flex-col items-center text-center', size === 'md' ? 'px-6 py-10' : 'px-4 py-6', className)}>
      {Icon && (
        <div className="flex size-10 items-center justify-center rounded-lg border border-line bg-surface">
          <Icon className="size-5 text-fg-subtle" strokeWidth={1.5} />
        </div>
      )}
      <p className={cn('font-medium text-fg', Icon && 'mt-4', size === 'md' ? 'text-lg font-semibold' : 'text-sm')}>
        {title}
      </p>
      {description && (
        <p className={cn('mt-1 max-w-sm text-fg-muted', size === 'md' ? 'text-sm' : 'text-xs')}>{description}</p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
