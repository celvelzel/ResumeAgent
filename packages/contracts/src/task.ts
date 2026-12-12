/**
 * Task, version, review and export shapes returned by the bridge.
 *
 * These mirror what the Python business layer already records; the bridge only
 * projects them. No field ever carries raw candidate material.
 */
import type { Stage, StageState, TaskIntent, TaskStatus, Timestamp } from './common.js';

export interface TaskStage {
  state: StageState;
  updatedAt: Timestamp | null;
  /** Workspace-relative artifact names this stage produced. */
  artifacts: string[];
  /** Why the stage is invalidated or failed, in user-facing words. */
  reason: string | null;
}

export interface TaskVersion {
  version: number;
  draftId: string;
  contentSha256: string;
  createdAt: Timestamp;
  /** Workspace-relative path, resolved by the bridge on read. */
  artifactId: string;
  /** True once the draft was saved by a user edit rather than an agent turn. */
  origin: 'agent' | 'user';
}

export interface ReviewSummary {
  status: 'none' | 'pending' | 'authorized' | 'passed' | 'failed' | 'invalidated';
  /** Authorization is a per-task, per-version decision; this records the last one. */
  authorization: {
    authorizedAt: Timestamp;
    version: number;
    draftId: string;
    scope: string;
    consumedAt: Timestamp | null;
    revokedAt: Timestamp | null;
  } | null;
  verdict: 'PASS' | 'FAIL' | 'PENDING' | null;
  reviewedAt: Timestamp | null;
  version: number | null;
  contentSha256: string | null;
  /** True when the receipt no longer matches the current draft or evidence. */
  stale: boolean;
  findings: ReviewFinding[];
  reason: string | null;
}

export interface ReviewFinding {
  id: string;
  severity: 'CRITICAL' | 'MAJOR' | 'MINOR' | 'INFO';
  claimId: string | null;
  message: string;
}

export type ExportFormat = 'pdf' | 'docx';

export interface ExportRecord {
  exportId: string;
  version: number;
  templateId: string;
  templateVersion: number;
  preview: boolean;
  status: 'PREVIEW' | 'FINAL_EXPORT';
  createdAt: Timestamp;
  /** Workspace-relative directory holding the rendered files. */
  artifactId: string;
  /** File names inside `artifactId`, so the page can link each one. */
  rendered: string[];
  files: Partial<Record<ExportFormat, ExportFile>>;
  /** Per-format visual acceptance, recorded separately from content review. */
  acceptance: Partial<Record<ExportFormat, FormatAcceptance>>;
  deliveryReady: boolean;
  warnings: string[];
}

export interface ExportFile {
  name: string;
  sha256: string;
  pages: number;
  /** Structural status from the renderer, e.g. STRUCTURE_VERIFIED. */
  status: string;
  /**
   * Visual QA status from the renderer. A DOCX stays UNVERIFIED when no
   * converter is installed, so its pages can never be checked; structural
   * success is not enough to accept it.
   */
  visualQa: string;
  /** True when this format has a rendered page image set. */
  hasPageImages: boolean;
}

export interface FormatAcceptance {
  acceptedAt: Timestamp;
  checkedPages: number;
  fileSha256: string;
  acceptedBy: 'user';
}

export interface TaskWaiting {
  kind: 'fact_confirmation' | 'approval' | 'review_authorization' | 'export_acceptance' | 'recovery';
  message: string;
  approvalId: string | null;
}

export interface ApprovalQuestionOption {
  label: string;
  description: string;
}

/**
 * One question the runtime asked the user mid-turn.
 *
 * `isSecret` answers are typed into a password field and never echoed back into
 * the page; `isOther` means the runtime accepts a free-form answer in addition
 * to the listed options.
 */
export interface ApprovalQuestion {
  id: string;
  header: string;
  question: string;
  options: ApprovalQuestionOption[];
  isOther: boolean;
  isSecret: boolean;
}

/** A runtime request the turn is blocked on until the user answers it. */
export interface ApprovalRequest {
  approvalId: string;
  kind: 'command' | 'fileChange' | 'permissions' | 'userInput';
  summary: string;
  requestedAt: Timestamp;
  questions: ApprovalQuestion[];
}

/** A registered source as the page may see it: never a filesystem path. */
export interface SourceSummary {
  sourceId: string;
  kind: 'job-description' | 'experience-note' | 'resume' | 'pasted';
  label: string;
  sha256: string;
  registeredAt: Timestamp;
  readOnly: true;
}

export interface TaskSnapshot {
  taskId: string;
  slug: string;
  intent: TaskIntent;
  title: string;
  company: string | null;
  status: TaskStatus;
  stage: Stage;
  stages: Record<Stage, TaskStage>;
  version: number;
  versions: TaskVersion[];
  createdAt: Timestamp;
  updatedAt: Timestamp;
  /** Registered source ids; the bridge resolves them to workspace paths. */
  sourceIds: string[];
  /** Source metadata for the page; `path` stays in the bridge. */
  sources: SourceSummary[];
  jdSourceId: string | null;
  waiting: TaskWaiting | null;
  review: ReviewSummary;
  exports: ExportRecord[];
  nextActions: string[];
  /** True once the runtime has been asked to work on this task. */
  started: boolean;
  /** Event cursor the snapshot is current as of. */
  lastSeq: number;
  runId: string | null;
  runStatus: 'none' | 'active' | 'invalidated' | 'failed';
  archived: boolean;
}

export interface TaskListItem {
  taskId: string;
  slug: string;
  intent: TaskIntent;
  title: string;
  company: string | null;
  status: TaskStatus;
  stage: Stage;
  version: number;
  updatedAt: Timestamp;
  waiting: TaskWaiting | null;
  archived: boolean;
}

export interface MessageRecord {
  messageId: string;
  taskId: string;
  /** `system` marks a bridge notice, such as a runtime thread that was replaced. */
  role: 'user' | 'assistant' | 'system';
  text: string;
  createdAt: Timestamp;
  turnId: string | null;
  /** True while the assistant message is still streaming. */
  streaming: boolean;
}

export interface DraftClaim {
  id: string;
  text: string;
}

/**
 * One catalog fact as the page may show it. The bridge reads the catalog from
 * the run folder; raw candidate files are never served.
 */
export interface EvidenceFact {
  id: string;
  status: string;
  sourceType: string;
  fact: string;
}

/** One job requirement with the support the map recorded for it. */
export interface RequirementSupport {
  requirementId: string;
  text: string;
  kind: string;
  /** DIRECT / TRANSFERABLE / NEEDS_USER_CONFIRMATION / GAP, when a map exists. */
  status: string | null;
  evidenceIds: string[];
}

/** Reading-order view of the current draft, resolved from claim ids. */
export interface DraftOutlineEntry {
  id: string;
  sectionKind: string;
  title: string | null;
  date: string | null;
  context: string | null;
  bullets: { claimId: string; text: string; evidenceIds: string[] }[];
  detail: string[];
}

export interface DraftOutline {
  language: 'zh-CN' | 'en';
  name: string | null;
  subtitle: string | null;
  contacts: string[];
  sections: { id: string; kind: string; entries: DraftOutlineEntry[] }[];
}

/** Text of one registered source, for the evidence panel. */
export interface SourceText {
  sourceId: string;
  kind: 'job-description' | 'experience-note' | 'resume' | 'pasted';
  label: string;
  sha256: string;
  /** The source's own bytes as text; never a path. */
  text: string;
  /** True when the file on disk no longer matches the hash it was registered with. */
  changed: boolean;
}

export interface DraftDocument {
  language: 'zh-CN' | 'en';
  [key: string]: unknown;
}

export interface DraftSnapshot {
  taskId: string;
  version: number;
  draftId: string;
  contentSha256: string;
  language: 'zh-CN' | 'en';
  claims: DraftClaim[];
  document: DraftDocument;
  /** Evidence catalog entries the draft may reference. */
  catalog: unknown;
}
