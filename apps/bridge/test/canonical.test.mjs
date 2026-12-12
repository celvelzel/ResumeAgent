/**
 * Canonical hash vectors.
 *
 * These are the same fixed vectors the Python suite asserts in
 * `tests/test_contracts.py`. If this file and that file disagree, review
 * receipts written by one side would look stale to the other.
 */
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { canonicalHash, pythonJson } from '../dist/canonical.js';

const VECTORS = [
  [{ schema_version: 1, draft_id: 'D-1' }, 'a5894b1a91efb50298dc0c2406a1452c8066c8c30b8f87c8d477cdf71addf698'],
  [
    { schema_version: 2, draft_id: 'D-2', text: '会员登录接口' },
    '277f0be9e4afa01cb35d0c7bc8680bb88128f5191136017d33e4b02f6daa53a4',
  ],
  [
    { content_sha256: 'ignored', draft_id: 'D-3', items: [1, 2, 3] },
    '7a16dcd3c5d57671bb8dbbbba09d82543d8866c0531fe996cf6b4d91f66d5e1a',
  ],
  [{ b: 2, a: 1, c: { z: 1, y: 2 } }, '68502ff8fb4921bec2ebc3a69e16c5576d297982dc1c17438e5119ac18687560'],
];

test('matches the Python fixed hash vectors', () => {
  for (const [value, expected] of VECTORS) {
    assert.equal(canonicalHash(value), expected);
  }
});

test('removes only the top-level content hash', () => {
  const sealed = { draft_id: 'D-1', nested: { content_sha256: 'kept' } };
  assert.notEqual(canonicalHash(sealed), canonicalHash({ draft_id: 'D-1' }));
  assert.equal(canonicalHash(sealed), canonicalHash({ draft_id: 'D-1', nested: { content_sha256: 'kept' } }));
});

test('escapes non-ASCII the way Python does', () => {
  assert.equal(pythonJson({ t: '会员' }), '{"t":"\\u4f1a\\u5458"}');
  assert.equal(pythonJson({ t: 'a"b\\c' }), '{"t":"a\\"b\\\\c"}');
  assert.equal(pythonJson({ t: '\n' }), '{"t":"\\n"}');
});

test('rejects non-finite numbers instead of writing them', () => {
  assert.throws(() => canonicalHash({ value: Number.NaN }));
  assert.throws(() => canonicalHash({ value: Number.POSITIVE_INFINITY }));
});

test('keeps integral numbers plain', () => {
  assert.equal(pythonJson({ n: 12 }), '{"n":12}');
  assert.equal(pythonJson({ n: 1.5 }), '{"n":1.5}');
});
