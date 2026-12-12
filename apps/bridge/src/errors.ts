/**
 * Stable error helpers.
 *
 * Every response the UI sees uses this shape, so routing on `code` never breaks
 * when wording changes. Messages are short and user-facing, and the page is
 * Chinese, so they are written in Chinese; the `code` is the contract.
 */
import type { ApiError, ErrorCode } from '@resumeagent/contracts';

export class BridgeError extends Error {
  constructor(
    readonly code: ErrorCode,
    message: string,
    readonly retryable = false,
    readonly details?: Record<string, unknown>,
    readonly httpStatus = statusFor(code),
  ) {
    super(message);
    this.name = 'BridgeError';
  }

  toBody(requestId: string): ApiError {
    const error: ApiError['error'] = {
      code: this.code,
      message: this.message,
      retryable: this.retryable,
      requestId,
    };
    if (this.details) error.details = this.details;
    return { error };
  }
}

export function statusFor(code: ErrorCode): number {
  switch (code) {
    case 'invalid_request':
      return 400;
    case 'unauthorized':
      return 401;
    case 'forbidden_origin':
    case 'forbidden_path':
    case 'review_not_authorized':
    case 'persist_not_authorized':
      return 403;
    case 'not_found':
      return 404;
    case 'conflict':
    case 'stale_version':
    case 'operation_conflict':
    case 'approval_expired':
    case 'approval_unknown':
    case 'runtime_busy':
      return 409;
    case 'capability_unavailable':
    case 'review_binding_invalid':
    case 'export_not_ready':
    case 'persist_blocked':
    case 'artifact_unavailable':
      return 422;
    case 'runtime_unavailable':
      return 503;
    default:
      return 500;
  }
}

export function notFound(what: string): BridgeError {
  return new BridgeError('not_found', `${what}不存在。`, false);
}

export function invalid(message: string, details?: Record<string, unknown>): BridgeError {
  return new BridgeError('invalid_request', message, false, details);
}

export function conflict(message: string, details?: Record<string, unknown>): BridgeError {
  return new BridgeError('conflict', message, false, details);
}
