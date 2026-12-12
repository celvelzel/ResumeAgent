/**
 * Task store behaviour: atomic versioned writes, per-task serialization and the
 * idempotency ledger the HTTP layer relies on for safe retries.
 */
import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm, writeFile, mkdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { test } from 'node:test';
import { Logger } from '../dist/logger.js';
import { WorkspaceLayout } from '../dist/workspace/paths.js';
import { TaskStore, emptyStages, emptyReview, slugify } from '../dist/workspace/store.js';

const logger = new Logger(false);

async function workspace() {
  const root = await mkdtemp(join(tmpdir(), 'ra-store-'));
  const layout = new WorkspaceLayout({ workspaceRoot: join(root, 'workspace'), repoRoot: root });
  return { root, layout, store: new TaskStore(layout, logger) };
}

function task(slug = 'sample-task') {
  const now = new Date().toISOString();
  return {
    schemaVersion: 1,
    taskId: slug,
    slug,
    intent: 'job',
    title: 'Sample',
    company: null,
    status: 'draft',
    stage: 'evidence',
    stages: emptyStages(),
    version: 1,
    versions: [],
    createdAt: now,
    updatedAt: now,
    sourceIds: [],
    jdSourceId: null,
    waiting: null,
    review: emptyReview(),
    exports: [],
    nextActions: [],
    lastSeq: 0,
    archived: false,
    runtime: { threadId: null, turnId: null, model: null, lastError: null, unsettledTurnId: null },
    run: { id: null, status: 'none', refreshedAt: null, inputHashes: {} },
    messages: [],
    sources: [],
    operations: {},
    approvals: {},
  };
}

test('creates, loads and refuses to overwrite a task', async (t) => {
  const { root, store } = await workspace();
  t.after(() => rm(root, { recursive: true, force: true }));
  await store.create(task());
  const loaded = await store.load('sample-task');
  assert.equal(loaded.status, 'draft');
  await assert.rejects(store.create(task()), (error) => error.code === 'conflict');
});

test('unknown task ids are not found and invalid ids never touch the disk', async (t) => {
  const { root, store } = await workspace();
  t.after(() => rm(root, { recursive: true, force: true }));
  await assert.rejects(store.load('missing-task'), (error) => error.code === 'not_found');
  await assert.rejects(store.load('../escape'), (error) => error.code === 'not_found');
  assert.equal(await store.loadByTaskId('../escape'), null);
});

test('serializes concurrent updates so no write is lost', async (t) => {
  const { root, store } = await workspace();
  t.after(() => rm(root, { recursive: true, force: true }));
  await store.create(task());
  await Promise.all(
    Array.from({ length: 12 }, (_, index) =>
      store.update('sample-task', (stored) => {
        stored.messages.push({ messageId: String(index), taskId: 'sample-task', role: 'user', text: 'x', createdAt: '', turnId: null, streaming: false });
      }),
    ),
  );
  const loaded = await store.load('sample-task');
  assert.equal(loaded.messages.length, 12);
  // Every save goes through a temp file plus rename, so no temp remains.
  const raw = await readFile(join(root, 'workspace', 'outputs', 'sample-task', '.bridge', 'task.json'), 'utf8');
  assert.equal(JSON.parse(raw).messages.length, 12);
});

test('replays an identical operation and rejects a changed body', async (t) => {
  const { root, store } = await workspace();
  t.after(() => rm(root, { recursive: true, force: true }));
  await store.create(task());
  const body = { operationId: 'op-1', text: 'hello' };
  await store.update('sample-task', (stored) => {
    store.recordOperation(stored, 'op-1', body, 'completed', { accepted: true, turnId: 't-1' });
  });
  const loaded = await store.load('sample-task');
  assert.deepEqual(store.replay(loaded, 'op-1', { text: 'hello', operationId: 'op-1' }), {
    result: { accepted: true, turnId: 't-1' },
  });
  assert.throws(
    () => store.replay(loaded, 'op-1', { operationId: 'op-1', text: 'different' }),
    (error) => error.code === 'conflict',
  );
  assert.equal(store.replay(loaded, 'op-new', body), null);
});

test('a recorded failure replays as an error, never as success', async (t) => {
  const { root, store } = await workspace();
  t.after(() => rm(root, { recursive: true, force: true }));
  await store.create(task());
  const body = { operationId: 'op-fail' };
  await store.update('sample-task', (stored) => {
    store.recordOperation(stored, 'op-fail', body, 'failed', { code: 'runtime_unavailable', message: 'down' });
  });
  const loaded = await store.load('sample-task');
  assert.throws(
    () => store.replay(loaded, 'op-fail', body),
    (error) => error.code === 'runtime_unavailable' && error.details?.replayed === true,
  );
});

test('keeps the ledger bounded', async (t) => {
  const { root, store } = await workspace();
  t.after(() => rm(root, { recursive: true, force: true }));
  await store.create(task());
  await store.update('sample-task', (stored) => {
    for (let index = 0; index < 450; index += 1) {
      store.recordOperation(stored, `op-${index}`, { index }, 'completed', { index });
    }
  });
  const loaded = await store.load('sample-task');
  const keys = Object.keys(loaded.operations);
  assert.equal(keys.length, 400);
  assert.equal(loaded.operations['op-449'] !== undefined, true);
  assert.equal(loaded.operations['op-0'], undefined);
});

test('repairs a partial record instead of failing the read', async (t) => {
  const { root, layout, store } = await workspace();
  t.after(() => rm(root, { recursive: true, force: true }));
  const meta = join(layout.outputs, 'partial-task', '.bridge');
  await mkdir(meta, { recursive: true });
  await writeFile(join(meta, 'task.json'), JSON.stringify({ ...task('partial-task'), operations: undefined, messages: undefined }));
  const loaded = await store.load('partial-task');
  assert.deepEqual(loaded.messages, []);
  assert.deepEqual(loaded.operations, {});
  assert.equal(loaded.stages.review.state, 'PENDING');
});

test('repairs a version whose artifact id predates the runs segment', async (t) => {
  const { root, layout, store } = await workspace();
  t.after(() => rm(root, { recursive: true, force: true }));
  const meta = join(layout.outputs, 'legacy-task', '.bridge');
  await mkdir(meta, { recursive: true });
  const legacy = {
    ...task('legacy-task'),
    versions: [
      { version: 1, draftId: 'r01', contentSha256: 'a'.repeat(64), createdAt: '', artifactId: '20260101T000000000000Z-abcdef01/resume-draft-r01.json', origin: 'agent' },
      { version: 2, draftId: 'r02', contentSha256: 'b'.repeat(64), createdAt: '', artifactId: 'runs/20260101T000000000000Z-abcdef01/draft-v2.json', origin: 'user' },
    ],
  };
  await writeFile(join(meta, 'task.json'), JSON.stringify(legacy));
  const loaded = await store.load('legacy-task');
  assert.equal(loaded.versions[0].artifactId, 'runs/20260101T000000000000Z-abcdef01/resume-draft-r01.json');
  // A version that already names its run is left exactly as recorded.
  assert.equal(loaded.versions[1].artifactId, 'runs/20260101T000000000000Z-abcdef01/draft-v2.json');
});

test('slugify keeps names path-safe and unique per day', () => {
  const slug = slugify('Senior 后端 Engineer / Résumé', 'job');
  assert.match(slug, /^[a-z0-9][a-z0-9-]*$/);
  assert.match(slug, /-\d{8}$/);
  assert.match(slugify('!!!', 'refinement'), /^experience-\d{8}$/);
  // A title that is only digits in Latin script must not become the name.
  assert.match(slugify('导入检查 20261212', 'refinement'), /^experience-\d{8}$/);
});

test('lists tasks newest first and skips unreadable folders', async (t) => {
  const { root, layout, store } = await workspace();
  t.after(() => rm(root, { recursive: true, force: true }));
  await store.create({ ...task('older-task'), updatedAt: '2026-01-01T00:00:00.000Z' });
  await store.create({ ...task('newer-task'), updatedAt: '2026-02-01T00:00:00.000Z' });
  await mkdir(resolve(layout.outputs, 'broken-task', '.bridge'), { recursive: true });
  await writeFile(resolve(layout.outputs, 'broken-task', '.bridge', 'task.json'), '{not json');
  const items = await store.list();
  assert.deepEqual(items.map((item) => item.taskId), ['newer-task', 'older-task']);
});
