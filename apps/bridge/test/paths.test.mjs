/**
 * Path safety: every browser-supplied id resolves inside the folder that owns
 * it, and links, `..` and absolute paths are refused before any read or write.
 */
import assert from 'node:assert/strict';
import { mkdtemp, mkdir, realpath, rm, symlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { test } from 'node:test';
import {
  WorkspaceLayout,
  assertFile,
  assertSlug,
  assertTaskId,
  isInside,
  resolveCreatable,
  resolveExisting,
} from '../dist/workspace/paths.js';

async function layout(t) {
  const root = await mkdtemp(join(tmpdir(), 'ra-paths-'));
  t.after(() => rm(root, { recursive: true, force: true }));
  const config = { workspaceRoot: join(root, 'workspace'), repoRoot: root };
  const instance = new WorkspaceLayout(config);
  await mkdir(instance.outputs, { recursive: true });
  await mkdir(instance.candidate, { recursive: true });
  await mkdir(instance.jdInput, { recursive: true });
  // `mkdtemp` may hand back an 8.3 short name on a Windows runner; resolution
  // returns the long form, so expectations are built from the real path.
  return { root, real: await realpath(root), layout: instance };
}

test('isInside is segment-aware', () => {
  assert.equal(isInside('/a/b', '/a/b'), true);
  assert.equal(isInside('/a/b', '/a/b/c/d.txt'), true);
  assert.equal(isInside('/a/b', '/a/bc/d.txt'), false);
  assert.equal(isInside('/a/b', '/a'), false);
});

test('ids reject traversal, separators and absolute paths', () => {
  assert.equal(assertSlug('valid-slug'), 'valid-slug');
  assert.throws(() => assertSlug('../escape'), (error) => error.code === 'invalid_request');
  assert.throws(() => assertSlug('a/b'), (error) => error.code === 'invalid_request');
  assert.throws(() => assertTaskId('C:\\windows'), (error) => error.code === 'not_found');
  assert.throws(() => assertTaskId(''), (error) => error.code === 'not_found');
});

test('task folders stay under outputs', async (t) => {
  const { layout: space } = await layout(t);
  const paths = space.task('some-task');
  assert.equal(paths.root, resolve(space.outputs, 'some-task'));
  assert.equal(paths.meta, resolve(space.outputs, 'some-task', '.bridge'));
});

test('sources resolve only inside the workspace and only for real files', async (t) => {
  const { root, real, layout: space } = await layout(t);
  const file = resolve(real, 'workspace', 'outputs', '.sources', 'note.md');
  await mkdir(resolve(space.outputs, '.sources'), { recursive: true });
  await writeFile(file, 'text');
  assert.equal(space.resolveSource('outputs/.sources/note.md'), file);
  assert.equal(space.resolveSource('outputs\\.sources\\note.md'), file);
  assert.throws(() => space.resolveSource('../outside.md'), (error) => error.code === 'forbidden_path');
  assert.throws(() => space.resolveSource(resolve(root, 'note.md')), (error) => error.code === 'forbidden_path');
  assert.throws(() => space.resolveSource('outputs/.sources/missing.md'), (error) => error.code === 'not_found');
});

test('a junction planted in a writable folder cannot escape its root', async (t) => {
  const { root, layout: space } = await layout(t);
  const outside = join(root, 'outside');
  await mkdir(outside, { recursive: true });
  await writeFile(join(outside, 'secret.txt'), 'private');
  try {
    await symlink(outside, join(space.outputs, 'link'), 'junction');
  } catch {
    t.skip('junctions are unavailable on this machine');
    return;
  }
  await assert.rejects(
    async () => resolveExisting(join(space.outputs, 'link', 'secret.txt'), [space.outputs], 'file'),
    (error) => error.code === 'forbidden_path',
  );
  await assert.rejects(
    async () => space.resolveSource('outputs/link/secret.txt'),
    (error) => error.code === 'forbidden_path' || error.code === 'not_found',
  );
});

test('a missing file is not found, not forbidden, even through a short name', async (t) => {
  const { layout: space } = await layout(t);
  // The roots are the ones the layout already resolved; asking about a path
  // that does not exist must report that, never that it sits outside a root.
  assert.throws(
    () => resolveExisting(join(space.outputs, 'missing.json'), [space.outputs], 'file'),
    (error) => error.code === 'not_found',
  );
});

test('creatable paths are checked through their nearest existing ancestor', async (t) => {
  const { real, layout: space } = await layout(t);
  const target = resolve(real, 'workspace', 'outputs', 'new-task', 'runs', 'one');
  assert.equal(resolveCreatable(target, [space.outputs]), target);
  assert.throws(() => resolveCreatable(resolve(space.candidate, 'x'), [space.outputs]), (error) => error.code === 'forbidden_path');
});

test('artifacts must belong to the task folder', async (t) => {
  const { real, layout: space } = await layout(t);
  const task = space.task('one-task');
  await mkdir(task.root, { recursive: true });
  await writeFile(resolve(task.root, 'draft.json'), '{}');
  assert.equal(space.resolveArtifact(task, 'draft.json'), resolve(real, 'workspace', 'outputs', 'one-task', 'draft.json'));
  assert.throws(() => space.resolveArtifact(task, '../two-task/draft.json'), (error) => error.code === 'forbidden_path');
  assert.throws(() => space.resolveArtifact(task, 'missing.json'), (error) => error.code === 'not_found');
});

test('assertFile refuses folders and missing paths', async (t) => {
  const { layout: space } = await layout(t);
  assert.throws(() => assertFile(space.outputs), (error) => error.code === 'invalid_request');
  assert.throws(() => assertFile(resolve(space.outputs, 'nope')), (error) => error.code === 'not_found');
});
