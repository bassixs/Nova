import type {
  Chat,
  ChatDetail,
  CreateChatRequest,
  ListResponse,
  MeResponse,
  Model,
  PaginatedResponse,
  SseEvent,
  StreamMessageRequest,
  UsageResponse,
} from './types';

/**
 * Клиентский интерфейс API NOVA LAB (подмножество /api/v1, нужное оболочке и свободному чату).
 * Реализации: mock (TASK-001) и HTTP (подключается после готовности backend, TASK-002+).
 */
export interface NovaApi {
  getMe(): Promise<MeResponse>;
  getModels(): Promise<ListResponse<Model>>;
  getUsage(workspaceId: string): Promise<UsageResponse>;
  listChats(workspaceId: string, params?: { limit?: number; offset?: number }): Promise<PaginatedResponse<Chat>>;
  getChat(workspaceId: string, chatId: string): Promise<ChatDetail>;
  createChat(workspaceId: string, body: CreateChatRequest): Promise<Chat>;
  deleteChat(workspaceId: string, chatId: string): Promise<void>;
  /**
   * Pre-flight ошибки (403/404/429/503) выбрасываются как ApiError ДО первого события.
   * Далее — поток событий meta | delta | usage | done | error.
   */
  streamMessage(
    workspaceId: string,
    chatId: string,
    body: StreamMessageRequest,
    signal: AbortSignal,
  ): Promise<AsyncGenerator<SseEvent>>;
}
