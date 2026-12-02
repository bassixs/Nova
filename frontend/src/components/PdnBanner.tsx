import { ShieldAlert } from 'lucide-react';
import { cn } from '@/lib/utils';

/**
 * Баннер-запрет ввода ПДн (D-09, правило 02 §5). Обязателен на всех экранах ввода
 * (свободный чат, сценарии, загрузка .txt/.md). Не скрывается пользователем.
 */
export function PdnBanner({ className }: { className?: string }) {
  return (
    <div
      role="note"
      aria-label="Предупреждение о персональных данных"
      data-testid="pdn-banner"
      className={cn(
        'flex items-start gap-2.5 rounded-lg border border-warning/25 bg-warning-soft px-3 py-2 text-xs text-fg-muted',
        className,
      )}
    >
      <ShieldAlert className="mt-px size-4 shrink-0 text-warning" strokeWidth={1.75} />
      <p>
        <span className="font-medium text-fg">Не вводите персональные данные.</span> Альфа-стенд работает в обезличенном
        режиме: запрещено указывать ФИО, телефоны, адреса, паспортные данные, пароли, коммерческую и иную охраняемую
        тайну.
      </p>
    </div>
  );
}
