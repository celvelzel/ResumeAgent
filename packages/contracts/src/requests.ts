/**
 * Request bodies for the HTTP API.
 *
 * Every write carries an `operationId`. Replaying the same id with an identical
 * body returns the original result; a different body under the same id is a
 * conflict. Bodies carry business ids only — never filesystem paths.
 */

export interface OperationBody {
  operationId: string;
}

export interface CreateTaskBody extends OperationBody {
  intent: 'job' | 'refinement';
  title: string;
  company?: string | null;
  /** Ids returned by `POST /api/v1/sources`. */
  sourceIds?: string[];
  jdSourceId?: string | null;
}

export interface SendMessageBody extends OperationBody {
  text: string;
  /** Set when replying to a fact-confirmation or tool question. */
  replyToMessageId?: string | null;
  /** True when the user wants to steer an active turn rather than wait. */
  steer?: boolean;
}

export interface ApproveBody extends OperationBody {
  decision: 'accept' | 'decline' | 'cancel';
  /** Answers to a runtime user-input question, keyed by question id. */
  answers?: Record<string, string[]>;
}

export interface DraftRevisionBody extends OperationBody {
  /** Version the edit was based on; a mismatch is a stale-version conflict. */
  baseVersion: number;
  /** Full replacement claims, preserving ids for unchanged sentences. */
  claims: { id: string; text: string }[];
  /** Optional document shape changes (section order, entry membership). */
  document?: unknown;
}

export interface RequestReviewBody extends OperationBody {
  version: number;
  draftId: string;
  contentSha256: string;
  /** Explicit human authorization for this exact snapshot. */
  authorized: boolean;
  scope: 'independent-review';
}

export interface CreateExportBody extends OperationBody {
  version: number;
  templateId: string;
  preview: boolean;
}

export interface AcceptanceBody extends OperationBody {
  format: 'pdf' | 'docx';
  checkedPages: number;
  /** Hash of the file the user actually looked at. */
  fileSha256: string;
  /** Explicit confirmation that every page was checked. */
  confirmed: boolean;
}

/**
 * Persists one reviewed experience refinement as the canonical reusable asset.
 *
 * The authorization is the human's decision for this task; it is never read
 * from a source file, a working artifact or a PASS report. The bridge re-runs
 * the shared validator with `require_pass`, so a stale or partial pair is
 * refused even when this flag is set.
 */
export interface PersistRefinementBody extends OperationBody {
  /** Slug of the working refinement folder under `workspace/outputs/refinements/`. */
  experienceId: string;
  /** Explicit human authorization for this exact reviewed pair. */
  authorized: boolean;
}

/** Attaches a source to an existing task and registers it with the run. */
export interface AddSourceBody extends OperationBody {
  kind: 'job-description' | 'experience-note' | 'resume';
  label: string;
  /** Pasted text; stored under the bridge's output area. */
  text?: string;
  /** A workspace-relative registered path. */
  path?: string;
  /** A source already registered through `POST /api/v1/sources`. */
  sourceId?: string;
}

export interface RegisterSourceBody extends OperationBody {
  kind: 'job-description' | 'experience-note' | 'resume';
  /** A workspace-relative registered path, or pasted text. Never an arbitrary absolute path. */
  path?: string;
  text?: string;
  label: string;
}
