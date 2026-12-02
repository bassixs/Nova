import { useLocation } from 'react-router';
import { sectionTitle } from '@/app/navigation';
import { useWorkspace } from '@/state/workspace';
import { API_MODE } from '@/api';
import { QuotaIndicator } from './QuotaIndicator';
import { MockPanel } from './MockPanel';

export function Topbar() {
  const { pathname } = useLocation();
  const { current } = useWorkspace();

  return (
    <header className="flex h-13 shrink-0 items-center gap-4 border-b border-line bg-canvas px-5">
      <div className="flex min-w-0 items-center gap-2 text-sm">
        <span className="truncate text-fg-subtle">{current?.name ?? '…'}</span>
        <span className="text-fg-disabled">/</span>
        <span className="truncate font-medium text-fg">{sectionTitle(pathname)}</span>
      </div>
      <div className="ml-auto flex items-center gap-3">
        <QuotaIndicator />
        {API_MODE === 'mock' && <MockPanel />}
      </div>
    </header>
  );
}
