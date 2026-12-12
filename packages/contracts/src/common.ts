/**
 * Shared identifiers and error vocabulary for the ResumeAgent local bridge.
 *
 * These types are the single source of truth for the HTTP/WS contract. The web
 * UI and the bridge both import from this package; nothing here touches the
 * filesystem, the Codex runtime, or private workspace data.
 */

/** A task is one resume effort: either a job application or an experience refinement. */
export type TaskIntent = 'job' | 'refinement';

/** Business stages mirror `scripts/run_state.py` exactly. */
export const STAGES = [
  'evidence',
  'discovery',
  'draft',
  'quality',
  'review',
  'presentation',
  'persist',
] as const;

export type Stage = (typeof STAGES)[number];

export type StageState = 'PENDING' | 'IN_PROGRESS' | 'COMPLETE' | 'INVALIDATED' | 'FAILED';

/**
 * What the task is waiting on, in user-facing terms. `running` means the agent
 * is working; `waiting_user` means the page must ask the user something.
 */
export type TaskStatus =
  | 'draft'
  | 'running'
  | 'waiting_user'
  | 'needs_revalidation'
  | 'recoverable'
  | 'failed'
  | 'completed'
  | 'archived';

/** Stable error codes. Never replaced by free text; the message explains, the code routes. */
export type ErrorCode =
  | 'invalid_request'
  | 'not_found'
  | 'conflict'
  | 'stale_version'
  | 'operation_conflict'
  | 'approval_expired'
  | 'approval_unknown'
  | 'unauthorized'
  | 'forbidden_origin'
  | 'forbidden_path'
  | 'capability_unavailable'
  | 'review_not_authorized'
  | 'review_binding_invalid'
  | 'persist_not_authorized'
  | 'persist_blocked'
  | 'export_not_ready'
  | 'artifact_unavailable'
  | 'runtime_unavailable'
  | 'runtime_busy'
  | 'interrupted'
  | 'internal';

export interface ApiError {
  error: {
    code: ErrorCode;
    message: string;
    retryable: boolean;
    /** Correlation id echoed in diagnostics; never contains private content. */
    requestId: string;
    details?: Record<string, unknown>;
  };
}

/** Result of a long-running acceptance: the bridge accepted the operation and returns a handle. */
export interface Accepted {
  operationId: string;
  taskId: string;
  acceptedAt: string;
}

export interface Page<T> {
  items: T[];
  /** Opaque cursor for the next page, or null at the end. */
  nextCursor: string | null;
}

/** ISO-8601 UTC timestamp with millisecond precision. */
export type Timestamp = string;

export interface OperationReceipt {
  operationId: string;
  taskId: string;
  /** Monotonic per task. Clients compare to detect gaps. */
  seq: number;
  at: Timestamp;
  status: 'completed' | 'failed';
  error?: ApiError['error'];
}
