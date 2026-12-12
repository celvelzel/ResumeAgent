/**
 * Experience library shapes.
 *
 * `GET /api/v1/experiences` returns only metadata the UI needs to list and
 * select sources. Full text lives behind the task-scoped artifact endpoint so
 * that read access stays tied to a task.
 */
import type { Timestamp } from './common.js';

export type FactStatus = 'CONFIRMED' | 'UNCONFIRMED' | 'CONFLICT' | 'UNKNOWN';

export interface ExperienceSummary {
  experienceId: string;
  name: string;
  organization: string;
  dates: string;
  /** True when a reviewed, hash-bound asset pair exists in refined-experiences. */
  refined: boolean;
  /** True when the refined asset still validates against its receipt. */
  refinedValid: boolean;
  /** Why an existing refined asset is unusable, if it is. */
  invalidReason: string | null;
  confirmationStatus: 'COMPLETE' | 'PENDING' | 'UNKNOWN';
  factStatus: FactStatus;
  technologies: string[];
  updatedAt: Timestamp | null;
}

export interface ExperienceDetail extends ExperienceSummary {
  summary: string | null;
  bullets: string[];
  unresolvedItems: string[];
  contentSha256: string | null;
  /** Raw evidence entries, already reviewed for release. */
  evidence: { id: string; text: string }[];
}

export interface SourceRecord {
  sourceId: string;
  kind: 'job-description' | 'experience-note' | 'resume' | 'pasted';
  label: string;
  /** Workspace-relative path for registered files; null for pasted text. */
  path: string | null;
  sha256: string;
  registeredAt: Timestamp;
  readOnly: boolean;
}

/**
 * One working refinement under `workspace/outputs/refinements/<slug>/`.
 *
 * Listing reads the pair's own fields only. `valid` is filled by the validated
 * detail call, which re-runs the shared refinement validator.
 */
export interface RefinementCandidate {
  experienceId: string;
  name: string;
  organization: string | null;
  dates: string | null;
  confirmationStatus: 'COMPLETE' | 'HAS_OPEN_ITEMS' | 'UNKNOWN';
  /** Open items the shared validator would treat as blocking. */
  blockingItems: number;
  reviewVerdict: string | null;
  reviewedAt: Timestamp | null;
  contentSha256: string | null;
  /** True when the canonical reusable pair already holds this exact content. */
  persisted: boolean;
  /** True when the canonical pair exists with different content. */
  replacesExisting: boolean;
  /** Shared-validator result; null until the detail call has run. */
  valid: boolean | null;
  errors: string[];
}
