import type { ApiErrorBody, ApiErrorCode, LimitLevel } from './types';

/** Клиентский код для сбоев, не дошедших до backend (сеть, обрыв). Не является кодом API. */
export type ClientErrorCode = 'NETWORK_ERROR';

export class ApiError extends Error {
  readonly status: number;
  readonly code: ApiErrorCode | ClientErrorCode;
  readonly details: ApiErrorBody['error']['details'];
  readonly requestId: string | null;
  readonly retryable: boolean;

  constructor(params: {
    status: number;
    code: ApiErrorCode | ClientErrorCode;
    message: string;
    details?: ApiErrorBody['error']['details'];
    requestId?: string | null;
    retryable?: boolean;
  }) {
    super(params.message);
    this.name = 'ApiError';
    this.status = params.status;
    this.code = params.code;
    this.details = params.details;
    this.requestId = params.requestId ?? null;
    this.retryable = params.retryable ?? false;
  }

  static fromBody(status: number, body: ApiErrorBody): ApiError {
    return new ApiError({
      status,
      code: body.error.code,
      message: body.error.message,
      details: body.error.details,
      requestId: body.error.request_id,
      retryable: status >= 500,
    });
  }
}

export function isApiError(e: unknown): e is ApiError {
  return e instanceof ApiError;
}

export function isLimitError(e: unknown): e is ApiError {
  return (
    isApiError(e) &&
    (e.code === 'LIMIT_EXCEEDED_USER' ||
      e.code === 'LIMIT_EXCEEDED_WORKSPACE' ||
      e.code === 'LIMIT_EXCEEDED_GLOBAL')
  );
}

export function limitLevelOf(code: string): LimitLevel | null {
  switch (code) {
    case 'LIMIT_EXCEEDED_USER':
      return 'user';
    case 'LIMIT_EXCEEDED_WORKSPACE':
      return 'workspace';
    case 'LIMIT_EXCEEDED_GLOBAL':
      return 'global';
    default:
      return null;
  }
}

/** Блокирующие ошибки, при которых повторная отправка бессмысленна до смены условий. */
export function isBlockingError(e: unknown): boolean {
  return isLimitError(e) || (isApiError(e) && e.code === 'EMERGENCY_STOP_ACTIVE');
}
