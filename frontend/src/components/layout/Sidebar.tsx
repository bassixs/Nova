import { NavLink } from 'react-router';
import { NAV } from '@/app/navigation';
import { useMe } from '@/state/queries';
import { cn } from '@/lib/utils';
import { Skeleton } from '@/components/ui/Skeleton';
import { WorkspaceSwitcher } from './WorkspaceSwitcher';

export function Sidebar() {
  const me = useMe();

  return (
    <aside className="flex w-62 shrink-0 flex-col border-r border-line bg-surface">
      <div className="flex h-13 items-center gap-2.5 border-b border-line px-4">
        <Logo />
        <span className="text-sm font-semibold tracking-wide text-fg">NOVA LAB</span>
        <span className="ml-auto rounded-sm border border-line px-1.5 text-xs text-fg-subtle">α 0.1</span>
      </div>

      <div className="px-3 pt-3">
        <WorkspaceSwitcher />
      </div>

      <nav aria-label="Основная навигация" className="flex-1 overflow-y-auto px-3 pt-3 pb-4">
        {NAV.map((group, gi) => (
          <div key={group.label ?? gi} className={cn(gi > 0 && 'mt-5')}>
            {group.label && <p className="mb-1 px-2 text-xs font-medium text-fg-subtle">{group.label}</p>}
            <ul className="space-y-px">
              {group.items.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    className={({ isActive }) =>
                      cn(
                        'group relative flex h-8 items-center gap-2.5 rounded-md px-2 text-sm transition-colors duration-150',
                        isActive ? 'bg-active text-fg' : 'text-fg-muted hover:bg-hover hover:text-fg',
                      )
                    }
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && (
                          <span aria-hidden className="absolute top-1.5 bottom-1.5 left-0 w-0.5 rounded-full bg-accent" />
                        )}
                        <item.icon
                          className={cn('size-4 shrink-0', isActive ? 'text-fg' : 'text-fg-subtle group-hover:text-fg-muted')}
                          strokeWidth={1.75}
                        />
                        <span className="truncate">{item.label}</span>
                        {item.soon && <span className="ml-auto text-xs text-fg-disabled">скоро</span>}
                      </>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      <div className="flex items-center gap-2.5 border-t border-line px-4 py-3">
        {me.isPending ? (
          <>
            <Skeleton className="size-7 rounded-full" />
            <div className="flex-1 space-y-1.5">
              <Skeleton className="h-3 w-24" />
              <Skeleton className="h-2.5 w-16" />
            </div>
          </>
        ) : me.data ? (
          <>
            <div className="flex size-7 items-center justify-center rounded-full bg-active text-xs font-medium text-fg-muted">
              {me.data.user.display_name.slice(0, 1)}
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm text-fg">{me.data.user.display_name}</p>
              <p className="truncate font-mono text-xs text-fg-subtle">{me.data.user.login}</p>
            </div>
          </>
        ) : null}
      </div>
    </aside>
  );
}

function Logo() {
  return (
    <svg viewBox="0 0 32 32" className="size-6" aria-hidden>
      <rect width="32" height="32" rx="7" className="fill-elevated" />
      <path
        d="M10 22V10l12 12V10"
        fill="none"
        className="stroke-fg"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
