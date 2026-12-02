/**
 * Типы данных строго по docs/architecture/api-contracts.md (префикс /api/v1).
 * Денежные значения — строки с фиксированной точностью (₽), время — ISO-8601 UTC.
 */

export type Money = string;
export type IsoDateTime = string;
export type ProviderMode = 'mock' | 'live';

// ---------- 1.1 Единый формат ошибок ----------

export type ApiErrorCode =
  | 'VALIDATION_ERROR'
  | 'UNSUPPORTED_FILE_TYPE'
  | 'FILE_TOO_LARGE'
  | 'UNAUTHORIZED'
  | 'INVALID_CREDENTIALS'
  | 'REGISTRATION_INVITE_REQUIRED'
  | 'INVITE_INVALID'
  | 'INVITE_EXPIRED'
  | 'FORBIDDEN_WORKSPACE'
  | 'FORBIDDEN_ROLE'
  | 'FEATURE_DISABLED'
  | 'NOT_FOUND'
  | 'CONFLICT'
  | 'LIMIT_EXCEEDED_USER'
  | 'LIMIT_EXCEEDED_WORKSPACE'
  | 'LIMIT_EXCEEDED_GLOBAL'
  | 'EMERGENCY_STOP_ACTIVE'
  | 'AI_PROVIDER_ERROR';

export type LimitLevel = 'user' | 'workspace' | 'global';

export interface ApiErrorBody {
  error: {
    code: ApiErrorCode;
    message: string;
    details?: {
      level?: LimitLevel;
      limit_rub?: Money;
      spent_rub?: Money;
      [key: string]: unknown;
    };
    request_id: string;
  };
}

// ---------- 2. Auth ----------

export type WorkspaceType = 'personal' | 'organization';
export type WorkspaceRole = 'admin' | 'member';

export interface User {
  id: string;
  login: string;
  display_name: string;
  is_superadmin: boolean;
}

export interface WorkspaceSummary {
  id: string;
  name: string;
  type: WorkspaceType;
  role: WorkspaceRole;
}

export interface LimitsSummary {
  provider_mode: ProviderMode;
  user_daily_limit_rub: Money;
  user_daily_spent_rub: Money;
  global_budget_cap_rub: Money;
  global_spent_rub: Money;
  emergency_stop: boolean;
}

/** GET /api/v1/auth/me */
export interface MeResponse {
  user: User;
  workspaces: WorkspaceSummary[];
  limits_summary: LimitsSummary;
}

// ---------- 3. Usage ----------

export interface UsageQuotas {
  user_daily_limit_rub: Money;
  user_daily_spent_rub: Money;
  user_daily_remaining_rub: Money;
  workspace_monthly_limit_rub: Money;
  workspace_monthly_spent_rub: Money;
  workspace_monthly_remaining_rub: Money;
  global_budget_cap_rub: Money;
  global_spent_rub: Money;
  global_remaining_rub: Money;
}

/** GET /api/v1/workspaces/{workspace_id}/usage */
export interface UsageResponse {
  workspace_id: string;
  provider_mode: ProviderMode;
  period: 'current_month';
  quotas: UsageQuotas;
  by_model: { model_code: string; display_name: string; requests: number; cost_rub: Money }[];
  by_member: { user_id: string; display_name: string; requests: number; cost_rub: Money }[];
}

// ---------- 4. Models & Chat ----------

export type Modality = 'text' | 'image' | 'video';

export interface Model {
  id: string;
  code: string;
  display_name: string;
  modality: Modality;
  max_context_tokens: number;
  input_price_per_1m_rub: Money;
  output_price_per_1m_rub: Money;
  unit_price_rub: Money;
}

export interface ListResponse<T> {
  items: T[];
}

export interface PaginatedResponse<T> extends ListResponse<T> {
  total: number;
  limit: number;
  offset: number;
}

export interface Chat {
  id: string;
  workspace_id: string;
  model_code: string;
  scenario_code: string | null;
  title: string;
  created_at: IsoDateTime;
  updated_at: IsoDateTime;
}

export type MessageRole = 'system' | 'user' | 'assistant';
export type MessageStatus = 'streaming' | 'completed' | 'error' | 'aborted';

export interface Message {
  id: string;
  role: MessageRole;
  content: string;
  attachment_name: string | null;
  model_code: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  status: MessageStatus;
  created_at: IsoDateTime;
}

/** GET /api/v1/workspaces/{workspace_id}/chats/{chat_id} */
export interface ChatDetail extends Chat {
  messages: Message[];
}

/** POST /api/v1/workspaces/{workspace_id}/chats */
export interface CreateChatRequest {
  model_code: string;
  title: string;
}

/** POST /api/v1/workspaces/{workspace_id}/chats/{chat_id}/messages/stream */
export interface StreamMessageRequest {
  content: string;
  model_code: string;
}

// ---------- SSE-события (meta | delta | usage | done | error) ----------

export interface SseMeta {
  chat_id: string;
  user_message_id: string;
  assistant_message_id: string;
  model_code: string;
  provider_mode: ProviderMode;
}
export interface SseDelta {
  text: string;
}
export interface SseUsage {
  prompt_tokens: number;
  completion_tokens: number;
  cost_rub: Money;
  user_daily_remaining_rub: Money;
  workspace_monthly_remaining_rub: Money;
}
export interface SseDone {
  assistant_message_id: string;
  status: 'completed';
}
export interface SseError {
  code: ApiErrorCode;
  message: string;
  retryable: boolean;
}

export type SseEvent =
  | { event: 'meta'; data: SseMeta }
  | { event: 'delta'; data: SseDelta }
  | { event: 'usage'; data: SseUsage }
  | { event: 'done'; data: SseDone }
  | { event: 'error'; data: SseError };
