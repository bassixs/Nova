import { useSyncExternalStore } from 'react';
import * as DropdownMenu from '@radix-ui/react-dropdown-menu';
import { useQueryClient } from '@tanstack/react-query';
import { Check, FlaskConical } from 'lucide-react';
import {
  MOCK_SCENARIOS,
  getMockScenario,
  setMockScenario,
  subscribeMockScenario,
  type MockScenario,
} from '@/api/mock/scenario';
import { cn } from '@/lib/utils';

export function useMockScenario(): MockScenario {
  return useSyncExternalStore(subscribeMockScenario, getMockScenario);
}

/**
 * Панель «Стенд» — только для мок-режима: переключает сценарии мок-адаптера, чтобы PO и `40`
 * могли проверить состояния loading / empty / error и срабатывание Circuit Breaker без backend.
 */
export function MockPanel() {
  const scenario = useMockScenario();
  const queryClient = useQueryClient();
  const active = MOCK_SCENARIOS.find((s) => s.id === scenario);

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger
        data-testid="mock-panel"
        className={cn(
          'flex h-7 items-center gap-1.5 rounded-sm border px-2 text-xs font-medium transition-colors',
          scenario === 'default'
            ? 'border-transparent bg-warning-soft text-warning hover:border-warning/30'
            : 'border-warning/40 bg-warning-soft text-warning',
        )}
      >
        <FlaskConical className="size-3.5" strokeWidth={1.75} />
        mock
        {scenario !== 'default' && <span className="font-normal text-fg-muted">· {active?.label}</span>}
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={6}
          className="z-50 w-72 rounded-lg border border-line bg-elevated p-1 shadow-popover"
        >
          <DropdownMenu.Label className="px-2 pt-1.5 pb-1 text-xs text-fg-subtle">
            Стенд: AI_PROVIDER_MODE=mock. Сценарий мок-адаптера
          </DropdownMenu.Label>
          {MOCK_SCENARIOS.map((s) => (
            <DropdownMenu.Item
              key={s.id}
              onSelect={() => {
                setMockScenario(s.id);
                void queryClient.resetQueries({ predicate: (q) => q.queryKey[0] === 'workspaces' });
              }}
              className="flex cursor-default items-start gap-2 rounded-md px-2 py-1.5 outline-none data-highlighted:bg-hover"
            >
              <Check
                className={cn('mt-0.5 size-3.5 shrink-0', s.id === scenario ? 'text-accent' : 'text-transparent')}
                strokeWidth={2}
              />
              <div>
                <p className="text-sm text-fg">{s.label}</p>
                <p className="font-mono text-xs text-fg-subtle">{s.hint}</p>
              </div>
            </DropdownMenu.Item>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
