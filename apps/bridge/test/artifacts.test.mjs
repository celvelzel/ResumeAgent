/**
 * Delivery gating for export files.
 *
 * Opening a file to inspect its pages and saving it as the deliverable are two
 * different permissions. The page may show any rendered file for inspection,
 * but a delivery download must be covered by a recorded per-format acceptance
 * on a non-preview export, checked against the exact file the record names.
 */
import assert from 'node:assert/strict';
import { mkdir, mkdtemp, realpath, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { TaskService } from '../dist/service.js';
import { TaskStore } from '../dist/workspace/store.js';
import { WorkspaceLayout } from '../dist/workspace/paths.js';
import { Logger } from '../dist/logger.js';

const logger = new Logger(false);

const FILE = { name: 'resume.pdf', sha256: 'a'.repeat(64), pages: 1, status: 'AUTOMATED_CHECKS_PASSED', visualQa: 'UNVERIFIED', hasPageImages: true };

function record(overrides = {}) {
  return {
    exportId: 'export-one',
    version: 1,
    templateId: 'en-classic',
    templateVersion: 1,
    preview: false,
    status: 'FINAL_EXPORT',
    createdAt: '2026-01-01T00:00:00.000Z',
    artifactId: 'exports/export-one',
    rendered: ['resume.pdf'],
    files: { pdf: { ...FILE } },
    acceptance: {},
    deliveryReady: false,
    warnings: [],
    ...overrides,
  };
}

/** A task folder with one export file on disk and a chosen stored record. */
async function fixture(t, stored) {
  const root = await mkdtemp(join(tmpdir(), 'ra-artifact-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  // The bridge answers with resolved paths, so a Windows 8.3 short name in the
  // temporary root would never match a test expectation built from `root`.
  const real = await realpath(root);
  const layout = new WorkspaceLayout({ workspaceRoot: join(real, 'workspace'), repoRoot: real });
  const store = new TaskStore(layout, logger);
  const task = {
    schemaVersion: 1,
    taskId: 'sample-task',
    slug: 'sample-task',
    intent: 'job',
    title: 'Sample Task',
    company: null,
    status: 'waiting_user',
    stage: 'presentation',
    stages: {},
    version: 1,
    versions: [],
    createdAt: '2026-01-01T00:00:00.000Z',
    updatedAt: '2026-01-01T00:00:00.000Z',
    sourceIds: [],
    jdSourceId: null,
    waiting: null,
    review: {},
    exports: [stored],
    nextActions: [],
    lastSeq: 0,
    archived: false,
    runtime: { threadId: null, turnId: null, model: null, lastError: null, unsettledTurnId: null },
  };
  const paths = layout.task(task.slug);
  await mkdir(join(paths.meta), { recursive: true });
  await writeFile(join(paths.meta, 'task.json'), JSON.stringify(task));
  await mkdir(join(paths.root, 'exports', 'export-one'), { recursive: true });
  await writeFile(join(paths.root, 'exports', 'export-one', 'resume.pdf'), '%PDF-1.4\n');
  const service = new TaskService({
    config: {},
    layout,
    store,
    bus: { publish() {} },
    python: {},
    runs: {},
    experiences: {},
    capabilities: {},
    logger,
    runtime: () => ({ client: null, session: null }),
  });
  return service;
}

test('a preview file opens for inspection but cannot be downloaded', async (t) => {
  const service = await fixture(t, record({ preview: true, status: 'PREVIEW' }));
  const artifactId = 'exports/export-one/resume.pdf';
  const file = await service.artifact('sample-task', artifactId);
  assert.equal(file.name, 'resume.pdf');
  await assert.rejects(service.artifact('sample-task', artifactId, { download: true }), (error) => {
    assert.equal(error.code, 'export_not_ready');
    assert.match(error.message, /预览不能作为交付文件下载/);
    return true;
  });
});

test('a final export without acceptance is inspection only', async (t) => {
  const service = await fixture(t, record());
  const artifactId = 'exports/export-one/resume.pdf';
  await assert.rejects(service.artifact('sample-task', artifactId, { download: true }), (error) => {
    assert.equal(error.code, 'export_not_ready');
    assert.match(error.message, /请先验收这个格式/);
    return true;
  });
});

test('an accepted format downloads, and only for the file the record names', async (t) => {
  const service = await fixture(
    t,
    record({ acceptance: { pdf: { acceptedAt: '2026-01-01T00:00:00.000Z', checkedPages: 1, fileSha256: 'a'.repeat(64), acceptedBy: 'user' } } }),
  );
  const file = await service.artifact('sample-task', 'exports/export-one/resume.pdf', { download: true });
  assert.equal(file.name, 'resume.pdf');
  await assert.rejects(service.artifact('sample-task', 'exports/export-one/notes.txt', { download: true }), (error) => {
    assert.equal(error.code, 'not_found');
    return true;
  });
});

test('a deliverable export stops saying its acceptance is still pending', async (t) => {
  const pending = 'Visual acceptance remains pending separately for each format';
  const budget = 'Estimated page count exceeds the template page budget; review content selection';
  const accepted = { acceptedAt: '2026-01-01T00:00:00.000Z', checkedPages: 1, fileSha256: 'a'.repeat(64), acceptedBy: 'user' };
  const service = await fixture(
    t,
    record({ deliveryReady: true, acceptance: { pdf: accepted }, warnings: [pending, budget] }),
  );
  const [projected] = await service.exports('sample-task');
  // The render-time note is answered by the acceptance that now exists; a real
  // layout warning is not.
  assert.deepEqual(projected.warnings, [budget]);

  const undelivered = await fixture(t, record({ warnings: [pending] }));
  assert.deepEqual((await undelivered.exports('sample-task'))[0].warnings, [pending]);
});
