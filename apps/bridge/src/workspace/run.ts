/**
 * Read-only projection of a task's run folder.
 *
 * The Python business layer owns run manifests, drafts, catalogs and review
 * receipts. This module never writes them: it lists what exists, reads the
 * manifest through `run_state status`, and classifies JSON artifacts by shape so
 * the UI can show the current version, the evidence catalog and the last review.
 */
import { readdir, readFile, stat } from 'node:fs/promises';
import { resolve } from 'node:path';
import type { Stage, StageState } from '@resumeagent/contracts';
import { STAGES } from '@resumeagent/contracts';
import type { PythonRunner } from '../python.js';
import type { Logger } from '../logger.js';
import { isInside } from './paths.js';

export interface RunManifestStage {
  state?: string;
  artifacts?: Record<string, unknown>;
  completed_at?: string;
}

export interface RunManifest {
  run_id?: string;
  intent?: string;
  created_at?: string;
  inputs?: Record<string, { sha256?: string }>;
  stages?: Record<string, RunManifestStage>;
  events?: { at?: string; event?: string; stage?: string }[];
}

export interface RunProjection {
  runId: string | null;
  runStatus: 'none' | 'active' | 'invalidated' | 'failed';
  stage: Stage;
  stages: Record<Stage, { state: StageState; updatedAt: string | null; artifacts: string[]; reason: string | null }>;
  inputHashes: Record<string, string>;
  refreshedAt: string | null;
  /** Run-relative paths of recognised artifacts. */
  artifacts: {
    draft: string | null;
    catalog: string | null;
    evidenceMap: string | null;
    jdAnalysis: string | null;
    review: string | null;
  };
}

const STAGE_MAP: Record<string, StageState> = {
  PENDING: 'PENDING',
  IN_PROGRESS: 'IN_PROGRESS',
  COMPLETE: 'COMPLETE',
  INVALIDATED: 'INVALIDATED',
  FAILED: 'FAILED',
};

export class RunReader {
  constructor(
    private readonly python: PythonRunner,
    private readonly logger: Logger,
  ) {}

  /** Newest run folder by modification time, or null when there is none. */
  async newestRun(runRoot: string): Promise<string | null> {
    let entries: string[];
    try {
      entries = await readdir(runRoot);
    } catch {
      return null;
    }
    let best: { path: string; at: number } | null = null;
    for (const name of entries) {
      if (name.startsWith('.')) continue;
      const path = resolve(runRoot, name);
      try {
        const info = await stat(path);
        if (!info.isDirectory()) continue;
        if (!best || info.mtimeMs > best.at) best = { path, at: info.mtimeMs };
      } catch {
        continue;
      }
    }
    return best?.path ?? null;
  }

  async project(runRoot: string): Promise<RunProjection> {
    const empty = this.empty();
    const runDir = await this.newestRun(runRoot);
    if (!runDir) return empty;

    let manifest: RunManifest | null = null;
    try {
      manifest = await this.python.json<RunManifest>('run_state.py', ['status', '--run-dir', runDir, '--refresh'], 60_000);
    } catch (error) {
      this.logger.warn('run.status_failed', { reason: (error as Error).message.slice(0, 120) });
      return { ...empty, runId: runDir.split(/[\\/]/).pop() ?? null, runStatus: 'failed' };
    }

    const stages = empty.stages;
    for (const stage of STAGES) {
      const item = manifest.stages?.[stage];
      if (!item) continue;
      stages[stage] = {
        state: STAGE_MAP[item.state ?? 'PENDING'] ?? 'PENDING',
        updatedAt: item.completed_at ?? null,
        artifacts: Object.keys(item.artifacts ?? {}),
        reason: null,
      };
    }

    // The current stage is the first stage that is not COMPLETE.
    let current: Stage = 'evidence';
    for (const stage of STAGES) {
      if (stages[stage].state !== 'COMPLETE') {
        current = stage;
        break;
      }
      current = stage;
    }

    const anyInvalidated = STAGES.some((stage) => stages[stage].state === 'INVALIDATED');
    const anyFailed = STAGES.some((stage) => stages[stage].state === 'FAILED');

    const artifacts = await this.classify(runDir);
    const inputHashes: Record<string, string> = {};
    for (const [path, snapshot] of Object.entries(manifest.inputs ?? {})) {
      if (snapshot?.sha256) inputHashes[path] = snapshot.sha256;
    }

    return {
      runId: manifest.run_id ?? (runDir.split(/[\\/]/).pop() ?? null),
      runStatus: anyFailed ? 'failed' : anyInvalidated ? 'invalidated' : 'active',
      stage: current,
      stages,
      inputHashes,
      refreshedAt: new Date().toISOString(),
      artifacts,
    };
  }

  /** Reads one artifact by run-relative path, refusing anything outside the run. */
  async read(runDir: string, relative: string): Promise<unknown> {
    const path = resolve(runDir, relative);
    if (!isInside(runDir, path)) throw new Error('Artifact escapes the run folder.');
    return JSON.parse(await readFile(path, 'utf8'));
  }

  private async classify(runDir: string): Promise<RunProjection['artifacts']> {
    const result: RunProjection['artifacts'] = {
      draft: null,
      catalog: null,
      evidenceMap: null,
      jdAnalysis: null,
      review: null,
    };
    let entries: string[];
    try {
      entries = await readdir(runDir);
    } catch {
      return result;
    }
    // Newest draft wins, so a later rewrite supersedes an earlier one.
    const candidates: { name: string; at: number }[] = [];
    for (const name of entries) {
      if (!name.endsWith('.json')) continue;
      try {
        const info = await stat(resolve(runDir, name));
        candidates.push({ name, at: info.mtimeMs });
      } catch {
        continue;
      }
    }
    candidates.sort((a, b) => b.at - a.at);
    for (const { name } of candidates) {
      try {
        const value = JSON.parse(await readFile(resolve(runDir, name), 'utf8')) as Record<string, unknown>;
        const kind = classifyJson(value);
        if (kind && result[kind] === null) result[kind] = name;
      } catch {
        continue;
      }
    }
    return result;
  }

  private empty(): RunProjection {
    const stages = {} as RunProjection['stages'];
    for (const stage of STAGES) {
      stages[stage] = { state: 'PENDING', updatedAt: null, artifacts: [], reason: null };
    }
    return {
      runId: null,
      runStatus: 'none',
      stage: 'evidence',
      stages,
      inputHashes: {},
      refreshedAt: null,
      artifacts: { draft: null, catalog: null, evidenceMap: null, jdAnalysis: null, review: null },
    };
  }
}

function classifyJson(value: Record<string, unknown>): keyof RunProjection['artifacts'] | null {
  if (Array.isArray(value['claims']) && typeof value['draft_id'] === 'string') return 'draft';
  if (Array.isArray(value['evidence']) && !('claims' in value)) return 'catalog';
  if (Array.isArray(value['requirements'])) return 'jdAnalysis';
  // Only `mappings` identifies an evidence map. The quality plan and the
  // content-quality report also carry an `entries` array, so keying on that
  // name would hand the renderer and the validator a quality report as the map.
  if (Array.isArray(value['mappings'])) return 'evidenceMap';
  if (typeof value['verdict'] === 'string' && Array.isArray(value['findings'])) return 'review';
  return null;
}
