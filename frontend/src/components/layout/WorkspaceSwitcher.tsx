import * as DropdownMenu from '@radix-ui/react-dropdown-menu';
import { Building2, Check, ChevronsUpDown, User } from 'lucide-react';
import { useNavigate } from 'react-router';
import { useWorkspace } from '@/state/workspace';
import { useMe } from '@/state/queries';
import type { WorkspaceSummary } from '@/api/types';
import { Skeleton } from '@/components/ui/Skeleton';
import { cn } from '@/lib/utils';

export const typeLabel = (t: WorkspaceSummary['type']) => (t === 'personal' ? 'Personal' : 'Organization');
export const roleLabel = (r: WorkspaceSummary['role']) => (r === 'admin' ? 'Admin' : 'Member');

function WsIcon({ type, className }: { type: WorkspaceSummary['type']; className?: string }) {
  const Icon = type === 'personal' ? User : Building2;
  return <Icon className={cn('size-4 shrink-0', className)} strokeWidth={1.75} />;
}

export function WorkspaceSwitcher() {
  const me = useMe();
  const { workspaces, current, setCurrentId } = useWorkspace();
  const navigate = useNavigate();

  if (me.isPending || !current) {
    return <Skeleton className="h-11 w-full rounded-lg" />;
  }

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger
        data-testid="workspace-switcher"
        className="flex w-full items-center gap-2.5 rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-left transition-colors hover:border-line-strong data-[state=open]:border-line-strong"
      >
        <div className="flex size-7 items-center justify-center rounded-md bg-elevated text-fg-muted">
          <WsIcon type={current.type} />
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-fg">{current.name}</p>
          <p className="text-xs text-fg-subtle">
            {typeLabel(current.type)} · {roleLabel(current.role)}
          </p>
        </div>
        <ChevronsUpDown className="size-4 shrink-0 text-fg-subtle" strokeWidth={1.75} />
      </DropdownMenu.Trigger>

      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="start"
          sideOffset={6}
          className="z-50 w-(--radix-dropdown-menu-trigger-width) rounded-lg border border-line bg-elevated p-1 shadow-popover"
        >
          <DropdownMenu.Label className="px-2 py-1.5 text-xs text-fg-subtle">Рабочие пространства</DropdownMenu.Label>
          {workspaces.map((ws) => (
            <DropdownMenu.Item
              key={ws.id}
              onSelect={() => {
                if (ws.id !== current.id) {
                  setCurrentId(ws.id);
                  navigate('/chat');
                }
              }}
              className="flex cursor-default items-center gap-2.5 rounded-md px-2 py-1.5 text-sm text-fg outline-none data-highlighted:bg-hover"
            >
              <WsIcon type={ws.type} className="text-fg-subtle" />
              <div className="min-w-0 flex-1">
                <p className="truncate">{ws.name}</p>
                <p className="text-xs text-fg-subtle">
                  {typeLabel(ws.type)} · {roleLabel(ws.role)}
                </p>
              </div>
              {ws.id === current.id && <Check className="size-4 text-accent" strokeWidth={2} />}
            </DropdownMenu.Item>
          ))}
          <DropdownMenu.Separator className="my-1 h-px bg-line" />
          <DropdownMenu.Item
            disabled
            className="flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm text-fg-disabled outline-none"
          >
            Создать организацию
            <span className="ml-auto text-xs">скоро</span>
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
