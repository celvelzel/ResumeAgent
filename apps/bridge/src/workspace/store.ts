/**
 * Task metadata persistence.
 *
 * One versioned JSON file per task lives inside the task's own output folder
 * (`workspace/outputs/<slug>/.bridge/task.json`). Writes are serialized per
 * task and published atomically through a temp file, so a crash can leave the
 * previous version intact but never a half-written one.
 *
 * This file is a projection and a correlation record. Drafts, reviews, run
 * manifests and rendered files stay where the Python business layer put them;
 * Codex owns the conversation itself.
 */
import { createHash, randomUUID } from 'node:crypto';
import { mkdir, readdir, readFile, rename, writeFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import type {
  ApprovalQuestion,
  ExportRecord,
  MessageRecord,
  ReviewSummary,
  SourceRecord,
  Stage,
  TaskIntent,
  TaskStatus,
  TaskVersion,
  Timestamp,
} from '@resumeagent/contracts';
import { STAGES } from '@resumeagent/contracts';
import { BridgeError, conflict, notFound } from '../errors.js';
import type { Logger } from '../logger.js';
import { WorkspaceLayout, assertTaskId } from './paths.js';

export interface StoredStage {
  state: 'PENDING' | 'IN_PROGRESS' | 'COMPLETE' | 'INVALIDATED' | 'FAILED';
  updatedAt: Timestamp | null;
  artifacts: string[];
  reason: string | null;
}

export interface StoredReview extends ReviewSummary {}

export interface StoredTask {
  schemaVersion: 1;
  taskId: string;
  slug: string;
  intent: TaskIntent;
  title: string;
  company: string | null;
  status: TaskStatus;
  stage: Stage;
  stages: Record<Stage, StoredStage>;
  version: number;
  versions: TaskVersion[];
  createdAt: Timestamp;
  updatedAt: Timestamp;
  sourceIds: string[];
  jdSourceId: string | null;
  waiting: {
    kind: 'fact_confirmation' | 'approval' | 'review_authorization' | 'export_acceptance' | 'recovery';
    message: string;
    approvalId: string | null;
  } | null;
  review: StoredReview;
  exports: ExportRecord[];
  nextActions: string[];
  lastSeq: number;
  archived: boolean;
  /** Codex correlation; the conversation itself lives in Codex history. */
  runtime: {
    threadId: string | null;
    turnId: string | null;
    model: string | null;
    lastError: string | null;
    /** A turn was accepted but its completion was never observed. */
    unsettledTurnId: string | null;
  };
  run: {
    id: string | null;
    status: 'none' | 'active' | 'invalidated' | 'failed';
    refreshedAt: Timestamp | null;
    /** Input fingerprints the run last reported, for source-integrity checks. */
    inputHashes: Record<string, string>;
  };
  messages: MessageRecord[];
  sources: SourceRecord[];
  /** Idempotency ledger: operationId → request fingerprint and stored result. */
  operations: Record<
    string,
    { at: Timestamp; bodyHash: string; status: 'completed' | 'failed'; result: unknown }
  >;
  /** Approvals this task is currently waiting on, keyed by bridge approval id. */
  approvals: Record<
    string,
    {
      requestId: number | string;
      turnId: string | null;
      kind: 'command' | 'fileChange' | 'permissions' | 'userInput';
      summary: string;
      requestedAt: Timestamp;
      expiresAt: Timestamp | null;
      decision: string | null;
      /**
       * Questions carried by a `userInput` request. Kept with the record so a
       * page opened after the request still knows what was asked; approvals of
       * other kinds have none.
       */
      questions?: ApprovalQuestion[];
    }
  >;
}

export function emptyStages(): Record<Stage, StoredStage> {
  const stages = {} as Record<Stage, StoredStage>;
  for (const stage of STAGES) {
    stages[stage] = { state: 'PENDING', updatedAt: null, artifacts: [], reason: null };
  }
  return stages;
}

export function emptyReview(): StoredReview {
  return {
    status: 'none',
    authorization: null,
    verdict: null,
    reviewedAt: null,
    version: null,
    contentSha256: null,
    stale: false,
    findings: [],
    reason: null,
  };
}

export function bodyHash(body: unknown): string {
  return createHash('sha256').update(stableStringify(body)).digest('hex');
}

function stableStringify(value: unknown): string {
  if (value === null || typeof value !== 'object') return JSON.stringify(value) ?? 'null';
  if (Array.isArray(value)) return '[' + value.map(stableStringify).join(',') + ']';
  const entries = Object.entries(value as Record<string, unknown>)
    .filter(([, item]) => item !== undefined)
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  return '{' + entries.map(([key, item]) => JSON.stringify(key) + ':' + stableStringify(item)).join(',') + '}';
}

const SLUG_FROM_TITLE = /[^a-z0-9]+/g;

export function slugify(title: string, intent: TaskIntent): string {
  // Slugs become folder names and are re-checked by `assertSlug`, so anything
  // outside [a-z0-9-] is dropped. A title in a non-Latin script keeps only its
  // Latin parts and falls back to the intent name when nothing is left.
  // Digits alone do not name a task: "导入检查 20261212" would otherwise become
  // the folder "20261212-20261212", which says nothing about what is inside.
  const ascii = title
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(SLUG_FROM_TITLE, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 48)
    .replace(/-+$/g, '');
  const base = /[a-z]/.test(ascii) ? ascii : intent === 'refinement' ? 'experience' : 'resume';
  return `${base}-${new Date().toISOString().slice(0, 10).replace(/-/g, '')}`;
}

export class TaskStore {
  private readonly queues = new Map<string, Promise<unknown>>();

  constructor(
    private readonly layout: WorkspaceLayout,
    private readonly logger: Logger,
  ) {}

  private file(slug: string): string {
    return resolve(this.layout.task(slug).meta, 'task.json');
  }

  async list(): Promise<StoredTask[]> {
    let names: string[];
    try {
      names = await readdir(this.layout.outputs, { withFileTypes: true }).then((entries) =>
        entries.filter((entry) => entry.isDirectory()).map((entry) => entry.name),
      );
    } catch {
      return [];
    }
    const tasks: StoredTask[] = [];
    for (const name of names) {
      if (name.startsWith('.')) continue;
      try {
        tasks.push(await this.load(name));
      } catch (error) {
        if (error instanceof BridgeError && error.code === 'not_found') continue;
        this.logger.warn('task.unreadable', { slug: name, reason: (error as Error).message.slice(0, 120) });
      }
    }
    tasks.sort((a, b) => (a.updatedAt < b.updatedAt ? 1 : a.updatedAt > b.updatedAt ? -1 : 0));
    return tasks;
  }

  async load(slug: string): Promise<StoredTask> {
    assertTaskId(slug);
    let raw: string;
    try {
      raw = await readFile(this.file(slug), 'utf8');
    } catch {
      throw notFound('That task');
    }
    let parsed: StoredTask;
    try {
      parsed = JSON.parse(raw) as StoredTask;
    } catch {
      throw new BridgeError('internal', 'This task record is unreadable.', false, { slug });
    }
    return normalize(parsed);
  }

  /**
   * Looks a task up by its public id. Task ids are the folder slug, so this is
   * a direct read; it returns null instead of throwing for unknown threads.
   */
  async loadByTaskId(taskId: string): Promise<StoredTask | null> {
    try {
      return await this.load(taskId);
    } catch {
      return null;
    }
  }

  /** Serializes all mutations for one task, then publishes atomically. */
  async update<T>(slug: string, mutate: (task: StoredTask) => T | Promise<T>): Promise<T> {
    const previous = this.queues.get(slug) ?? Promise.resolve();
    const run = previous.then(async () => {
      const task = await this.load(slug);
      const result = await mutate(task);
      task.updatedAt = new Date().toISOString();
      await this.save(task);
      return result;
    });
    this.queues.set(
      slug,
      run.catch(() => undefined),
    );
    try {
      return await run;
    } finally {
      if (this.queues.get(slug) === run || this.queues.get(slug) === undefined) {
        this.queues.delete(slug);
      }
    }
  }

  async create(task: StoredTask): Promise<StoredTask> {
    const paths = this.layout.task(task.slug);
    await mkdir(paths.meta, { recursive: true });
    const existing = await readFile(this.file(task.slug), 'utf8').catch(() => null);
    if (existing !== null) {
      throw conflict('A task with this name already exists.', { slug: task.slug });
    }
    await this.save(task);
    return task;
  }

  async save(task: StoredTask): Promise<void> {
    const file = this.file(task.slug);
    await mkdir(dirname(file), { recursive: true });
    const temp = `${file}.${randomUUID()}.tmp`;
    await writeFile(temp, JSON.stringify(task, null, 2) + '\n', { encoding: 'utf8' });
    await renameWithRetry(temp, file);
  }

  /**
   * Replays a stored operation result, or reports that the id was reused with a
   * different body. Returns `null` when the id is new.
   */
  replay(task: StoredTask, operationId: string, body: unknown): { result: unknown } | null {
    const stored = task.operations[operationId];
    if (!stored) return null;
    if (stored.bodyHash !== bodyHash(body)) {
      throw conflict('This operation id was already used with a different request.', { operationId });
    }
    if (stored.status === 'failed') {
      const error = stored.result as { code?: string; message?: string } | undefined;
      throw new BridgeError(
        (error?.code as never) ?? 'conflict',
        error?.message ?? 'That operation previously failed.',
        false,
        { operationId, replayed: true },
      );
    }
    return { result: stored.result };
  }

  recordOperation(
    task: StoredTask,
    operationId: string,
    body: unknown,
    status: 'completed' | 'failed',
    result: unknown,
  ): void {
    const ledger = task.operations;
    ledger[operationId] = { at: new Date().toISOString(), bodyHash: bodyHash(body), status, result };
    const keys = Object.keys(ledger);
    if (keys.length > 400) {
      const drop = keys.slice(0, keys.length - 400);
      for (const key of drop) delete ledger[key];
    }
  }
}

/**
 * Renames a finished temp file over its target, retrying briefly on Windows.
 *
 * Windows refuses the rename while another handle is open on either file —
 * typically an antivirus or indexer reading the file that was just written —
 * and the handle closes within milliseconds. Without the retry that transient
 * lock becomes a lost state write, which is exactly how a task ends up
 * disagreeing with what the page was told.
 */
async function renameWithRetry(from: string, to: string): Promise<void> {
  for (let attempt = 0; ; attempt += 1) {
    try {
      await rename(from, to);
      return;
    } catch (error) {
      const code = (error as NodeJS.ErrnoException).code;
      if ((code !== 'EPERM' && code !== 'EACCES' && code !== 'EBUSY') || attempt >= 9) {
        // Leave the temp file behind only as the last resort: the previous
        // version is still intact and the caller sees the real error.
        throw error;
      }
      await new Promise((done) => setTimeout(done, 20 * (attempt + 1)));
    }
  }
}

function normalize(task: StoredTask): StoredTask {
  task.stages = task.stages ?? emptyStages();
  for (const stage of STAGES) {
    if (!task.stages[stage]) {
      task.stages[stage] = { state: 'PENDING', updatedAt: null, artifacts: [], reason: null };
    }
  }
  task.versions ??= [];
  for (const version of task.versions) {
    // Early records stored the run folder without its `runs/` segment, so the
    // id they produced addressed nothing. The file always lived under `runs/`;
    // normalizing on read keeps those versions linkable without rewriting them.
    if (version.artifactId && !version.artifactId.startsWith('runs/') && !version.artifactId.startsWith('exports/')) {
      version.artifactId = `runs/${version.artifactId}`;
    }
  }
  task.exports ??= [];
  task.messages ??= [];
  task.sources ??= [];
  task.operations ??= {};
  task.approvals ??= {};
  task.nextActions ??= [];
  task.review ??= emptyReview();
  task.runtime ??= { threadId: null, turnId: null, model: null, lastError: null, unsettledTurnId: null };
  task.run ??= { id: null, status: 'none', refreshedAt: null, inputHashes: {} };
  return task;
}
