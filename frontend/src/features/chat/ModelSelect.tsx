import * as Select from '@radix-ui/react-select';
import { Check, ChevronDown, Cpu } from 'lucide-react';
import type { Model } from '@/api/types';
import { Skeleton } from '@/components/ui/Skeleton';

function contextLabel(tokens: number): string {
  return tokens >= 1_000_000 ? `${tokens / 1_000_000}M` : `${Math.round(tokens / 1000)}K`;
}

/** Выбор активной текстовой модели из Model Registry (GET /api/v1/models, modality = text). */
export function ModelSelect({
  models,
  value,
  onChange,
  loading,
  disabled,
}: {
  models: Model[];
  value: string | undefined;
  onChange: (code: string) => void;
  loading?: boolean;
  disabled?: boolean;
}) {
  if (loading) return <Skeleton className="h-8 w-44" />;
  const active = models.find((m) => m.code === value);

  return (
    <Select.Root value={value} onValueChange={onChange} disabled={disabled}>
      <Select.Trigger
        data-testid="model-select"
        aria-label="Активная модель"
        className="flex h-8 items-center gap-2 rounded-md border border-line-strong bg-surface px-2.5 text-sm text-fg outline-none transition-colors hover:bg-hover disabled:cursor-not-allowed disabled:text-fg-subtle data-[state=open]:border-accent"
      >
        <Cpu className="size-4 text-fg-subtle" strokeWidth={1.75} />
        <span className="text-fg-subtle">Модель:</span>
        <Select.Value placeholder="Выберите модель">{active?.display_name}</Select.Value>
        <Select.Icon>
          <ChevronDown className="size-3.5 text-fg-subtle" strokeWidth={1.75} />
        </Select.Icon>
      </Select.Trigger>
      <Select.Portal>
        <Select.Content
          position="popper"
          sideOffset={6}
          align="end"
          className="z-50 min-w-(--radix-select-trigger-width) w-72 rounded-lg border border-line bg-elevated p-1 shadow-popover"
        >
          <Select.Viewport>
            <Select.Group>
              <Select.Label className="px-2 py-1.5 text-xs text-fg-subtle">Текстовые модели · AITunnel</Select.Label>
              {models.map((m) => (
                <Select.Item
                  key={m.code}
                  value={m.code}
                  className="flex cursor-default items-center gap-2 rounded-md px-2 py-1.5 text-sm text-fg outline-none select-none data-highlighted:bg-hover"
                >
                  <div className="min-w-0 flex-1">
                    <Select.ItemText>{m.display_name}</Select.ItemText>
                    <p className="font-mono text-xs text-fg-subtle">
                      {m.code} · контекст {contextLabel(m.max_context_tokens)}
                    </p>
                  </div>
                  <Select.ItemIndicator>
                    <Check className="size-4 text-accent" strokeWidth={2} />
                  </Select.ItemIndicator>
                </Select.Item>
              ))}
            </Select.Group>
          </Select.Viewport>
        </Select.Content>
      </Select.Portal>
    </Select.Root>
  );
}
