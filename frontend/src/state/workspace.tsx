import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import type { WorkspaceSummary } from '@/api/types';
import { useMe } from './queries';

const STORAGE_KEY = 'novalab.workspaceId';

interface WorkspaceContextValue {
  workspaces: WorkspaceSummary[];
  current: WorkspaceSummary | null;
  setCurrentId: (id: string) => void;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const me = useMe();
  const workspaces = useMemo(() => me.data?.workspaces ?? [], [me.data]);
  const [currentId, setCurrentIdState] = useState<string | null>(() => localStorage.getItem(STORAGE_KEY));

  // Если сохранённое пространство недоступно пользователю — откатываемся на Personal / первое доступное.
  useEffect(() => {
    if (!workspaces.length) return;
    if (!currentId || !workspaces.some((w) => w.id === currentId)) {
      const fallback = workspaces.find((w) => w.type === 'personal') ?? workspaces[0];
      if (fallback) setCurrentIdState(fallback.id);
    }
  }, [workspaces, currentId]);

  const setCurrentId = useCallback((id: string) => {
    localStorage.setItem(STORAGE_KEY, id);
    setCurrentIdState(id);
  }, []);

  const current = workspaces.find((w) => w.id === currentId) ?? null;

  const value = useMemo(() => ({ workspaces, current, setCurrentId }), [workspaces, current, setCurrentId]);
  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace(): WorkspaceContextValue {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error('useWorkspace must be used inside WorkspaceProvider');
  return ctx;
}
