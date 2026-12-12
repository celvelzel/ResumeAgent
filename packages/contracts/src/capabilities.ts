/**
 * Capability diagnostics.
 *
 * One probe answers "can this machine do the thing?" for each gate the UI shows.
 * Every entry carries a stable `status` and a short, user-facing reason. Probes
 * never return file contents, credentials or raw command output.
 */
import type { Timestamp } from './common.js';

export type CapabilityStatus = 'AVAILABLE' | 'UNAVAILABLE' | 'BLOCKED' | 'UNKNOWN';

export interface CapabilityEntry {
  status: CapabilityStatus;
  /** Short user-facing sentence. No paths beyond the workspace root, no tokens. */
  reason: string | null;
  /** Non-sensitive machine facts used for diagnostics, e.g. a version string. */
  detail?: Record<string, string | number | boolean | null>;
}

export interface Capabilities {
  checkedAt: Timestamp;
  /** The bridge is running and can answer requests at all. */
  bridge: CapabilityEntry;
  /** The selected `codex` executable starts and completes `initialize`. */
  codex: CapabilityEntry;
  /** Codex has a usable account session. */
  authentication: CapabilityEntry;
  /** The project config is trusted and AGENTS.md / Skills load. */
  project: CapabilityEntry;
  /** A normal (single-agent) conversation can stream a turn. */
  conversation: CapabilityEntry;
  /** An independent review can actually be dispatched. */
  independentReview: CapabilityEntry;
  /** The Python interpreter and its packages can validate and hash artifacts. */
  python: CapabilityEntry;
  /** PDF pages can be rendered. */
  pdfRender: CapabilityEntry;
  /** DOCX pages can be rendered through a configured converter. */
  docxRender: CapabilityEntry;
  /** Model used for connectivity and normal turns. */
  model: string;
  /** Model ids the runtime reports as usable, when it answered. */
  models: string[];
  skills: string[];
  agents: string[];
  /** Actions the UI must disable, with the reason shown on hover. */
  blockedActions: { action: string; reason: string }[];
}
