/**
 * Runtime session reconciliation: a turn whose completion event was missed is
 * settled from the runtime's own record, while a turn this process still owns
 * is never touched.
 */
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { RuntimeSession } from '../dist/codex/session.js';
import { Logger } from '../dist/logger.js';

const logger = new Logger(false);

/** A client stub that answers `thread/read` from a fixed turn list. */
function client(turns, { fail = false } = {}) {
  const sent = [];
  return {
    sent,
    on() {},
    setServerRequestHandler() {},
    async request(method, params) {
      sent.push({ method, params });
      if (fail) throw new Error('thread is gone');
      return { thread: { id: params.threadId, turns } };
    },
  };
}

function session(stub) {
  return new RuntimeSession(
    { model: 'test-model', repoRoot: '/repo' },
    stub,
    { update: async () => undefined },
    { publish() {}, publishStage() {}, resyncAll() {}, lastSeq: () => 0 },
    logger,
    { onTurnStarted() {}, onTurnFinished() {}, taskForThread: async () => null },
  );
}

function task(unsettledTurnId, threadId = 'thread-1') {
  return {
    taskId: 'task-1',
    slug: 'task-1',
    runtime: { threadId, turnId: unsettledTurnId, model: 'test-model', lastError: null, unsettledTurnId },
  };
}

test('settles a turn the runtime reports as completed', async () => {
  const stub = client([{ id: 'turn-1', status: 'completed' }]);
  const result = await session(stub).settledTurn(task('turn-1'));
  assert.equal(result.kind, 'settled');
  assert.equal(result.state, 'completed');
  assert.equal(result.turnId, 'turn-1');
  assert.equal(stub.sent[0].method, 'thread/read');
});

test('reports a failed turn with the runtime message', async () => {
  const stub = client([{ id: 'turn-1', status: 'failed', error: { message: 'output cap reached' } }]);
  const result = await session(stub).settledTurn(task('turn-1'));
  assert.equal(result.kind, 'settled');
  assert.equal(result.state, 'failed');
  assert.match(result.message, /output cap/);
});

test('treats a turn still in progress as unsettled', async () => {
  const stub = client([{ id: 'turn-1', status: 'inProgress' }]);
  assert.equal((await session(stub).settledTurn(task('turn-1'))).kind, 'unknown');
});

test('leaves a turn this process owns alone', async () => {
  const stub = client([{ id: 'turn-1', status: 'completed' }]);
  const runtime = session(stub);
  // A live turn is one recorded in the in-memory map, as `sendMessage` does.
  runtime.turns.set('task-1', { turnId: 'turn-1', messageId: 'm', streaming: true, items: new Map() });
  assert.equal((await runtime.settledTurn(task('turn-1'))).kind, 'live');
  assert.equal(stub.sent.length, 0);
});

test('does nothing without an unsettled turn or a thread', async () => {
  const stub = client([]);
  assert.equal((await session(stub).settledTurn(task(null))).kind, 'unknown');
  assert.equal((await session(stub).settledTurn(task('turn-1', null))).kind, 'unknown');
  assert.equal(stub.sent.length, 0);
});

test('a thread the runtime cannot read is unknown, not a failure', async () => {
  const stub = client([], { fail: true });
  assert.equal((await session(stub).settledTurn(task('turn-1'))).kind, 'unknown');
});
