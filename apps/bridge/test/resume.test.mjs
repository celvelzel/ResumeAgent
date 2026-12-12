/**
 * Reopening a task after the browser closed mid-turn.
 *
 * A turn's completion event is delivered once. If the page was closed when it
 * arrived, the record still says the task is running. `resume` reconciles that
 * against the runtime's own record so reopening continues from the truth, and
 * it must never touch a turn this process still owns.
 */
import assert from 'node:assert/strict';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { TaskService } from '../dist/service.js';
import { TaskStore, emptyReview, emptyStages } from '../dist/workspace/store.js';
import { WorkspaceLayout } from '../dist/workspace/paths.js';
import { Logger } from '../dist/logger.js';

const logger = new Logger(false);

function stored(overrides = {}) {
  return {
    schemaVersion: 1,
    taskId: 'sample-task',
    slug: 'sample-task',
    intent: 'job',
    title: 'Sample Task',
    company: null,
    status: 'running',
    stage: 'evidence',
    stages: emptyStages(),
    version: 1,
    versions: [],
    createdAt: '2026-01-01T00:00:00.000Z',
    updatedAt: '2026-01-01T00:00:00.000Z',
    sourceIds: [],
    jdSourceId: null,
    waiting: null,
    review: emptyReview(),
    exports: [],
    nextActions: [],
    lastSeq: 0,
    archived: false,
    runtime: { threadId: 'thread-1', turnId: 'turn-1', model: 'test-model', lastError: null, unsettledTurnId: 'turn-1' },
    run: { id: 'run-1', status: 'active', refreshedAt: null, inputHashes: {} },
    messages: [],
    sources: [],
    operations: {},
    approvals: {},
    ...overrides,
  };
}

function projection() {
  return {
    runId: 'run-1',
    runStatus: 'active',
    stage: 'evidence',
    stages: emptyStages(),
    inputHashes: {},
    refreshedAt: null,
    artifacts: { draft: null, catalog: null, evidenceMap: null, jdAnalysis: null, review: null },
  };
}

/** A task folder plus a service whose runtime answers from a fixed verdict. */
async function fixture(t, task, verdict) {
  const root = await mkdtemp(join(tmpdir(), 'ra-resume-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const layout = new WorkspaceLayout({ workspaceRoot: join(root, 'workspace'), repoRoot: root });
  const store = new TaskStore(layout, logger);
  const paths = layout.task(task.slug);
  await mkdir(paths.meta, { recursive: true });
  await writeFile(join(paths.meta, 'task.json'), JSON.stringify(task));
  const resynced = [];
  const service = new TaskService({
    config: {},
    layout,
    store,
    bus: { publish() {}, lastSeq: () => 0, resyncAll: (taskId, reason) => resynced.push({ taskId, reason }) },
    python: {},
    runs: { project: async () => projection() },
    experiences: {},
    capabilities: {},
    logger,
    runtime: () => ({
      client: {},
      session: {
        ensureThread: async (item) => ({ threadId: item.runtime.threadId ?? 'thread-new', replaced: false }),
        settledTurn: async () => verdict,
      },
    }),
  });
  return { service, store, resynced };
}

test('a turn that finished while the page was closed reopens as a finished task', async (t) => {
  const { service, store, resynced } = await fixture(t, stored(), {
    kind: 'settled',
    turnId: 'turn-1',
    state: 'completed',
    message: null,
  });
  const snapshot = await service.resume('sample-task');
  assert.equal(snapshot.status, 'draft');
  assert.equal(snapshot.waiting, null);
  assert.equal((await store.load('sample-task')).runtime.unsettledTurnId, null);
  assert.deepEqual(resynced, [{ taskId: 'sample-task', reason: 'runtime_restarted' }]);
});

test('a turn that failed while the page was closed reopens on recovery, not a spinner', async (t) => {
  const { service, store } = await fixture(t, stored(), {
    kind: 'settled',
    turnId: 'turn-1',
    state: 'failed',
    message: 'output cap reached',
  });
  const snapshot = await service.resume('sample-task');
  assert.equal(snapshot.status, 'recoverable');
  assert.equal(snapshot.waiting?.kind, 'recovery');
  assert.match(snapshot.waiting?.message ?? '', /output cap reached/);
  const reloaded = await store.load('sample-task');
  assert.equal(reloaded.runtime.lastError, 'output cap reached');
  assert.equal(reloaded.runtime.turnId, null);
});

test('a turn this process still owns is left running', async (t) => {
  const { service, store } = await fixture(t, stored(), { kind: 'live' });
  const snapshot = await service.resume('sample-task');
  assert.equal(snapshot.status, 'running');
  assert.equal(snapshot.waiting, null);
  // The live turn's own event settles it; reconciliation must not clear it.
  assert.equal((await store.load('sample-task')).runtime.unsettledTurnId, 'turn-1');
});

test('an unsettled turn the runtime cannot describe keeps the recovery gate', async (t) => {
  const { service } = await fixture(t, stored({ waiting: null }), { kind: 'unknown' });
  const snapshot = await service.resume('sample-task');
  assert.equal(snapshot.status, 'recoverable');
  assert.equal(snapshot.waiting?.kind, 'recovery');
});
