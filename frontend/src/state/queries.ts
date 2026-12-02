import { useQuery } from '@tanstack/react-query';
import { api } from '@/api';

export const queryKeys = {
  me: ['auth', 'me'] as const,
  models: ['models'] as const,
  usage: (workspaceId: string) => ['workspaces', workspaceId, 'usage'] as const,
  chats: (workspaceId: string) => ['workspaces', workspaceId, 'chats'] as const,
  chat: (workspaceId: string, chatId: string) => ['workspaces', workspaceId, 'chats', chatId] as const,
};

export function useMe() {
  return useQuery({ queryKey: queryKeys.me, queryFn: () => api.getMe(), staleTime: Infinity });
}

export function useModels() {
  return useQuery({ queryKey: queryKeys.models, queryFn: () => api.getModels(), staleTime: Infinity });
}

export function useUsage(workspaceId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.usage(workspaceId ?? ''),
    queryFn: () => api.getUsage(workspaceId!),
    enabled: !!workspaceId,
  });
}

export function useChats(workspaceId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.chats(workspaceId ?? ''),
    queryFn: () => api.listChats(workspaceId!, { limit: 50, offset: 0 }),
    enabled: !!workspaceId,
  });
}

export function useChat(workspaceId: string | undefined, chatId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.chat(workspaceId ?? '', chatId ?? ''),
    queryFn: () => api.getChat(workspaceId!, chatId!),
    enabled: !!workspaceId && !!chatId,
  });
}
