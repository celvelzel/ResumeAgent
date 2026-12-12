/**
 * Runtime approvals: a server request blocks the turn until the page answers.
 *
 * The bridge must keep the request id, record what was asked (including the
 * questions of a `requestUserInput` request, which a page opened later still
 * needs), publish the request, and answer the runtime with the shape each
 * request kind expects.
 */
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { RuntimeSession } from '../dist/codex/session.js';
import { Logger } from '../dist/logger.js';

const logger = new Logger(false);

function task() {
  const now = new Date().toISOString();
  return {
    taskId: 'task-1',
    slug: 'task-1',
    status: 'running',
    waiting: null,
    approvals: {},
    runtime: { threadId: 'thread-1', turnId: 'turn-1', model: 'test-model', lastError: null, unsettledTurnId: 'turn-1' },
    updatedAt: now,
  };
}

/** A client stub that captures the server-request handler and our answers. */
function client() {
  return {
    handler: null,
    responded: [],
    on() {},
    setServerRequestHandler(handler) {
      this.handler = handler;
    },
    async request() {
      return null;
    },
    respond(id, outcome) {
      this.responded.push({ id, outcome });
    },
  };
}

function setup() {
  const stored = task();
  const published = [];
  const stub = client();
  const session = new RuntimeSession(
    { model: 'test-model', repoRoot: '/repo' },
    stub,
    {
      async loadByTaskId(taskId) {
        return taskId === stored.taskId ? stored : null;
      },
      async update(slug, mutate) {
        if (slug !== stored.slug) throw new Error('unknown task');
        mutate(stored);
      },
    },
    { publish: (taskId, event) => published.push(event), publishStage() {}, resyncAll() {}, lastSeq: () => 0 },
    logger,
    { onTurnStarted() {}, onTurnFinished() {}, taskForThread: async (threadId) => (threadId === 'thread-1' ? 'task-1' : null) },
  );
  return { session, stored, stub, published };
}

test('a question is kept with its options and answered in the runtime shape', async () => {
  const { session, stored, stub, published } = setup();
  const outcome = await stub.handler({
    id: 7,
    method: 'item/tool/requestUserInput',
    params: {
      threadId: 'thread-1',
      turnId: 'turn-1',
      questions: [
        {
          id: 'style',
          header: '版式',
          question: 'Which layout should the resume use?',
          options: [
            { label: 'compact', description: 'One page' },
            { label: 'roomy', description: 'Two pages' },
          ],
        },
        { id: 'note', header: '', question: 'Anything else?', isSecret: false },
      ],
    },
  });

  // The turn stays blocked: the request is answered later over HTTP.
  assert.deepEqual(outcome, { result: null });
  const [approvalId] = Object.keys(stored.approvals);
  assert.ok(approvalId);
  const record = stored.approvals[approvalId];
  assert.equal(record.kind, 'userInput');
  assert.equal(record.questions.length, 2);
  assert.deepEqual(record.questions[0].options.map((option) => option.label), ['compact', 'roomy']);
  assert.equal(record.questions[0].options[1].description, 'Two pages');
  assert.equal(record.questions[0].isOther, false);
  assert.equal(stored.waiting.approvalId, approvalId);
  assert.equal(published[0].type, 'approval.requested');

  await session.decideApproval(stored, approvalId, 'accept', { style: ['roomy'] });
  assert.deepEqual(stub.responded, [
    { id: 7, outcome: { result: { answers: { style: { answers: ['roomy'] } } } } },
  ]);
  assert.equal(stored.approvals[approvalId].decision, 'accept');
  assert.equal(stored.waiting, null);
  assert.equal(published.at(-1).type, 'approval.resolved');
});

test('a command approval answers with the runtime decision shape', async () => {
  const { session, stored, stub } = setup();
  await stub.handler({
    id: 11,
    method: 'item/commandExecution/requestApproval',
    params: { threadId: 'thread-1', turnId: 'turn-1', reason: 'Run the render script.' },
  });
  const [approvalId] = Object.keys(stored.approvals);
  assert.equal(stored.approvals[approvalId].kind, 'command');
  assert.equal(stored.approvals[approvalId].summary, 'Run the render script.');
  assert.deepEqual(stored.approvals[approvalId].questions, []);

  await session.decideApproval(stored, approvalId, 'decline');
  assert.deepEqual(stub.responded, [{ id: 11, outcome: { result: { decision: 'decline' } } }]);
});

test('a permission change is refused, not granted', async () => {
  const { session, stored, stub } = setup();
  await stub.handler({
    id: 12,
    method: 'item/permissions/requestApproval',
    params: { threadId: 'thread-1', reason: 'Needs network access.' },
  });
  const [approvalId] = Object.keys(stored.approvals);
  await session.decideApproval(stored, approvalId, 'accept');
  assert.equal(stub.responded[0].outcome.error.code, -32601);
});

test('a request from an unknown thread is declined', async () => {
  const { stub } = setup();
  const outcome = await stub.handler({
    id: 13,
    method: 'item/commandExecution/requestApproval',
    params: { threadId: 'thread-elsewhere', reason: 'Run something.' },
  });
  assert.equal(outcome.error.code, -32601);
});

test('answering twice reports that the request is gone', async () => {
  const { session, stored, stub } = setup();
  await stub.handler({
    id: 14,
    method: 'item/commandExecution/requestApproval',
    params: { threadId: 'thread-1', reason: 'Run something.' },
  });
  const [approvalId] = Object.keys(stored.approvals);
  await session.decideApproval(stored, approvalId, 'accept');
  // The record still exists, but its request was already answered.
  await assert.rejects(
    session.decideApproval(stored, approvalId, 'accept'),
    (error) => error.code === 'approval_unknown',
  );
  assert.equal(stub.responded.length, 1);
});

test('pendingApprovals lists exactly what this process can still answer', async () => {
  const { session, stored, stub } = setup();
  await stub.handler({
    id: 15,
    method: 'item/commandExecution/requestApproval',
    params: { threadId: 'thread-1', reason: 'Run something.' },
  });
  const [approvalId] = Object.keys(stored.approvals);
  assert.deepEqual([...session.pendingApprovals()], [approvalId]);
  await session.decideApproval(stored, approvalId, 'accept');
  assert.equal(session.pendingApprovals().size, 0);
});

test('a record from an earlier process is not answerable', async () => {
  // The runtime asked before the bridge restarted: the record survived in the
  // task file, but its request id belongs to a connection that is gone.
  const { session, stored, stub } = setup();
  stored.approvals['stale-id'] = {
    requestId: 3,
    turnId: 'turn-1',
    kind: 'command',
    summary: 'Run something.',
    requestedAt: new Date().toISOString(),
    expiresAt: null,
    decision: null,
    questions: [],
  };
  assert.equal(session.pendingApprovals().has('stale-id'), false);
  await assert.rejects(
    session.decideApproval(stored, 'stale-id', 'accept'),
    (error) => error.code === 'approval_unknown',
  );
  assert.equal(stub.responded.length, 0);
});
