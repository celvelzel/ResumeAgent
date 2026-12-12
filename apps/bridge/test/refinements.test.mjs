/**
 * Refinement persistence gating.
 *
 * The bridge is the last line before a reviewed working pair becomes the
 * canonical reusable asset, so these tests cover the refusals as carefully as
 * the success path: no authorization, a failing validation, a persistence
 * script that declines, and slugs that try to escape the refinements folder.
 */
import assert from 'node:assert/strict';
import { mkdtemp, mkdir, readFile, realpath, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { test } from 'node:test';
import { Logger } from '../dist/logger.js';
import { WorkspaceLayout } from '../dist/workspace/paths.js';
import { RefinementLibrary } from '../dist/refinements.js';

const logger = new Logger(false);

const ASSET = {
  experience_id: 'sample-one',
  experience_name: 'Sample One',
  organization: 'Example Org',
  dates: '2024',
  confirmation_status: 'COMPLETE',
  unresolved_items: [{ blocking: false }],
  content_sha256: 'a'.repeat(64),
};

const RECEIPT = {
  verdict: 'PASS',
  reviewed_at: '2026-01-01T00:00:00Z',
  experience_id: 'sample-one',
  experience_content_sha256: 'a'.repeat(64),
};

/** Records every Python call and answers with queued reports. */
function stubPython(responses) {
  const calls = [];
  return {
    calls,
    async report(script, args) {
      calls.push({ script, args });
      const next = responses[script];
      if (!next) throw new Error(`unexpected script ${script}`);
      return { value: next.value, ok: next.ok ?? true };
    },
  };
}

async function workspace(t) {
  const root = await mkdtemp(join(tmpdir(), 'ra-refine-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const layout = new WorkspaceLayout({ workspaceRoot: join(root, 'workspace'), repoRoot: root });
  await mkdir(layout.refinements, { recursive: true });
  await mkdir(layout.refined, { recursive: true });
  // The bridge resolves real paths, which turn an 8.3 short name into the long
  // form; expectations are built the same way so both sides agree.
  return { root, real: await realpath(root), layout };
}

async function workingPair(layout, slug, asset = ASSET, receipt = RECEIPT) {
  const folder = resolve(layout.refinements, slug);
  await mkdir(folder, { recursive: true });
  await writeFile(resolve(folder, 'refined-experience.json'), JSON.stringify(asset));
  if (receipt) await writeFile(resolve(folder, 'review-report.json'), JSON.stringify(receipt));
  return folder;
}

test('lists working refinements and marks the canonical state', async (t) => {
  const { layout } = await workspace(t);
  await workingPair(layout, 'sample-one');
  await writeFile(resolve(layout.refined, 'sample-one.json'), JSON.stringify(ASSET));
  const library = new RefinementLibrary(layout, stubPython({}), logger);
  const items = await library.list();
  assert.equal(items.length, 1);
  assert.equal(items[0].experienceId, 'sample-one');
  assert.equal(items[0].persisted, true);
  assert.equal(items[0].replacesExisting, false);
  assert.equal(items[0].reviewVerdict, 'PASS');
  assert.equal(items[0].blockingItems, 0);
});

test('a differing canonical hash is reported as a replacement', async (t) => {
  const { layout } = await workspace(t);
  await workingPair(layout, 'sample-one');
  await writeFile(resolve(layout.refined, 'sample-one.json'), JSON.stringify({ ...ASSET, content_sha256: 'b'.repeat(64) }));
  const library = new RefinementLibrary(layout, stubPython({}), logger);
  const [item] = await library.list();
  assert.equal(item.persisted, false);
  assert.equal(item.replacesExisting, true);
});

test('detail merges the shared validator verdict', async (t) => {
  const { layout } = await workspace(t);
  await workingPair(layout, 'sample-one');
  const python = stubPython({
    'validate_artifacts.py': { value: { valid: true, binding_valid: true, errors: [] } },
  });
  const detail = await new RefinementLibrary(layout, python, logger).detail('sample-one');
  assert.equal(detail.valid, true);
  assert.deepEqual(detail.errors, []);
  assert.equal(python.calls[0].args[0], 'refinement');
  assert.equal(python.calls[0].args.includes('--require-pass'), true);
});

test('detail reports a failing validator as invalid', async (t) => {
  const { layout } = await workspace(t);
  await workingPair(layout, 'sample-one', ASSET, { ...RECEIPT, verdict: 'PENDING' });
  const python = stubPython({
    'validate_artifacts.py': {
      value: { valid: false, errors: ['PASS review and all finalization gates required'] },
      ok: false,
    },
  });
  const detail = await new RefinementLibrary(layout, python, logger).detail('sample-one');
  assert.equal(detail.valid, false);
  assert.equal(detail.errors[0], 'PASS review and all finalization gates required');
});

test('persist refuses without explicit human authorization', async (t) => {
  const { layout } = await workspace(t);
  await workingPair(layout, 'sample-one');
  const python = stubPython({});
  const library = new RefinementLibrary(layout, python, logger);
  await assert.rejects(library.persist('sample-one', false), (error) => error.code === 'persist_not_authorized' && error.httpStatus === 403);
  assert.equal(python.calls.length, 0);
});

test('persist refuses when the pair does not pass validation', async (t) => {
  const { layout } = await workspace(t);
  await workingPair(layout, 'sample-one');
  const python = stubPython({
    'validate_artifacts.py': { value: { valid: false, errors: ['review is PENDING'] }, ok: false },
  });
  const library = new RefinementLibrary(layout, python, logger);
  await assert.rejects(library.persist('sample-one', true), (error) => error.code === 'persist_blocked');
  assert.equal(python.calls.some((call) => call.script === 'persist_refinement.py'), false);
});

test('persist refuses when the persistence script declines', async (t) => {
  const { layout } = await workspace(t);
  await workingPair(layout, 'sample-one');
  const python = stubPython({
    'validate_artifacts.py': { value: { valid: true, binding_valid: true, errors: [] } },
    'persist_refinement.py': { value: { persisted: false, error: 'lock held' } },
  });
  const library = new RefinementLibrary(layout, python, logger);
  await assert.rejects(library.persist('sample-one', true), (error) => error.code === 'persist_blocked' && /lock held/.test(error.message));
});

test('persist passes only the pair paths and the authorization flag', async (t) => {
  const { real, layout } = await workspace(t);
  await workingPair(layout, 'sample-one');
  const folder = resolve(real, 'workspace', 'outputs', 'refinements', 'sample-one');
  const python = stubPython({
    'validate_artifacts.py': { value: { valid: true, binding_valid: true, errors: [] } },
    'persist_refinement.py': {
      value: {
        persisted: true,
        content_sha256: 'a'.repeat(64),
        backup_dir: resolve(layout.workspaceRoot, 'outputs', 'refinements', 'sample-one', 'persistence-history', 'id'),
      },
    },
  });
  const outcome = await new RefinementLibrary(layout, python, logger).persist('sample-one', true);
  const call = python.calls.find((item) => item.script === 'persist_refinement.py');
  assert.deepEqual(call.args, [
    '--asset',
    resolve(folder, 'refined-experience.json'),
    '--review',
    resolve(folder, 'review-report.json'),
    '--independent-review-authorized',
  ]);
  assert.equal(outcome.persisted, true);
  assert.equal(outcome.assetId, 'workspace/candidate/refined-experiences/sample-one.json');
  assert.equal(outcome.replaced, false);
  assert.equal(outcome.backupDir, join('outputs', 'refinements', 'sample-one', 'persistence-history', 'id'));
});

test('a missing review report is not a persistence candidate', async (t) => {
  const { layout } = await workspace(t);
  await workingPair(layout, 'sample-one', ASSET, null);
  const python = stubPython({});
  const library = new RefinementLibrary(layout, python, logger);
  await assert.rejects(library.persist('sample-one', true), (error) => error.code === 'not_found');
  assert.equal(python.calls.length, 0);
});

test('slugs that try to escape the refinements folder are not found', async (t) => {
  const { layout } = await workspace(t);
  const python = stubPython({});
  const library = new RefinementLibrary(layout, python, logger);
  for (const slug of ['../candidate', '..%2fcandidate', 'Upper', 'a/b', '.hidden']) {
    await assert.rejects(library.detail(slug), (error) => error.code === 'not_found', slug);
    await assert.rejects(library.persist(slug, true), (error) => error.code === 'not_found', slug);
  }
  assert.equal(python.calls.length, 0);
});

test('an unreadable working pair is skipped rather than breaking the list', async (t) => {
  const { layout } = await workspace(t);
  await workingPair(layout, 'good-one');
  const broken = resolve(layout.refinements, 'broken-one');
  await mkdir(broken, { recursive: true });
  await writeFile(resolve(broken, 'refined-experience.json'), '{not json');
  const items = await new RefinementLibrary(layout, stubPython({}), logger).list();
  assert.deepEqual(items.map((item) => item.experienceId), ['good-one']);
});
