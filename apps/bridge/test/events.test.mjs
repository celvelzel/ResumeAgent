/**
 * Event bus: monotonic sequence numbers, cursor replay and resync decisions.
 */
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { EventBus } from '../dist/events.js';
import { Logger } from '../dist/logger.js';

const logger = new Logger(false);

function collect(bus, taskIds, cursors = {}) {
  const received = [];
  const subscription = {
    taskIds: new Set(taskIds),
    cursors: new Map(Object.entries(cursors)),
    send: (event) => received.push(event),
  };
  const close = bus.subscribe(subscription);
  return { received, close, subscription };
}

test('assigns increasing sequence numbers per task', () => {
  const bus = new EventBus(10, logger);
  const first = bus.publish('a', { type: 'stage.updated', stage: 'evidence', state: 'IN_PROGRESS', taskStatus: 'running', reason: null });
  const second = bus.publish('a', { type: 'stage.updated', stage: 'draft', state: 'IN_PROGRESS', taskStatus: 'draft', reason: null });
  const other = bus.publish('b', { type: 'stage.updated', stage: 'evidence', state: 'IN_PROGRESS', taskStatus: 'running', reason: null });
  assert.equal(first.seq, 1);
  assert.equal(second.seq, 2);
  assert.equal(other.seq, 1);
  assert.equal(bus.lastSeq('a'), 2);
  assert.equal(bus.lastSeq('b'), 1);
});

test('replays only events after the client cursor', () => {
  const bus = new EventBus(10, logger);
  bus.publish('a', { type: 'stage.updated', stage: 'evidence', state: 'IN_PROGRESS', taskStatus: 'running', reason: null });
  bus.publish('a', { type: 'stage.updated', stage: 'draft', state: 'IN_PROGRESS', taskStatus: 'draft', reason: null });
  bus.publish('a', { type: 'stage.updated', stage: 'draft', state: 'COMPLETE', taskStatus: 'completed', reason: null });
  const { received } = collect(bus, ['a'], { a: 1 });
  assert.deepEqual(received.map((event) => event.seq), [2, 3]);
});

test('does not deliver another task’s events', () => {
  const bus = new EventBus(10, logger);
  bus.publish('b', { type: 'stage.updated', stage: 'evidence', state: 'IN_PROGRESS', taskStatus: 'running', reason: null });
  const { received } = collect(bus, ['a']);
  assert.equal(received.length, 0);
});

test('asks for a resync when the cursor has fallen out of the buffer', () => {
  const bus = new EventBus(3, logger);
  for (let index = 0; index < 10; index += 1) bus.publish('a', { type: 'stage.updated', stage: 'evidence', state: 'IN_PROGRESS', taskStatus: 'running', reason: null });
  const { received } = collect(bus, ['a'], { a: 1 });
  assert.equal(received.length, 1);
  assert.equal(received[0].type, 'resync.required');
  assert.equal(received[0].reason, 'buffer_expired');
});

test('asks for a resync when the cursor is in the future', () => {
  const bus = new EventBus(10, logger);
  bus.publish('a', { type: 'stage.updated', stage: 'evidence', state: 'IN_PROGRESS', taskStatus: 'running', reason: null });
  const { received, subscription } = collect(bus, ['a'], { a: 99 });
  assert.equal(received[0].type, 'resync.required');
  assert.equal(received[0].reason, 'cursor_unknown');
  assert.equal(subscription.cursors.get('a'), 0);
});

test('a subscriber without a cursor receives the retained buffer once', () => {
  const bus = new EventBus(10, logger);
  bus.publish('a', { type: 'stage.updated', stage: 'evidence', state: 'IN_PROGRESS', taskStatus: 'running', reason: null });
  const { received } = collect(bus, ['a']);
  assert.deepEqual(received.map((event) => event.seq), [1]);
  bus.publish('a', { type: 'stage.updated', stage: 'draft', state: 'IN_PROGRESS', taskStatus: 'draft', reason: null });
  assert.deepEqual(received.map((event) => event.seq), [1, 2]);
});

test('live subscribers get each event once and can unsubscribe', () => {
  const bus = new EventBus(10, logger);
  const { received, close } = collect(bus, ['a']);
  bus.publish('a', { type: 'stage.updated', stage: 'evidence', state: 'IN_PROGRESS', taskStatus: 'running', reason: null });
  bus.publish('a', { type: 'stage.updated', stage: 'draft', state: 'IN_PROGRESS', taskStatus: 'draft', reason: null });
  assert.deepEqual(received.map((event) => event.seq), [1, 2]);
  close();
  bus.publish('a', { type: 'stage.updated', stage: 'draft', state: 'COMPLETE', taskStatus: 'completed', reason: null });
  assert.equal(received.length, 2);
});

test('a snapshot cursor stops the resync from repeating', () => {
  const bus = new EventBus(3, logger);
  for (let index = 0; index < 10; index += 1) bus.publish('a', { type: 'stage.updated', stage: 'evidence', state: 'IN_PROGRESS', taskStatus: 'running', reason: null });
  // A client that has lost its place is told to rebuild, and the snapshot it
  // rebuilds from carries the bus's newest seq. Resubscribing from that seq
  // must be accepted as current: forgetting it again (cursor 0) is what made
  // an open page ask for a snapshot in an endless loop.
  const first = collect(bus, ['a'], { a: 1 });
  assert.equal(first.received[0].type, 'resync.required');
  const rebuilt = collect(bus, ['a'], { a: bus.lastSeq('a') });
  assert.equal(rebuilt.received.length, 0);
  bus.publish('a', { type: 'stage.updated', stage: 'draft', state: 'IN_PROGRESS', taskStatus: 'draft', reason: null });
  assert.deepEqual(rebuilt.received.map((event) => event.type), ['stage.updated']);
});

test('resyncAll tells every subscriber of that task to rebuild', () => {
  const bus = new EventBus(10, logger);
  const one = collect(bus, ['a']);
  const two = collect(bus, ['a', 'b']);
  const other = collect(bus, ['b']);
  bus.resyncAll('a', 'runtime_restarted');
  assert.equal(one.received.length, 1);
  assert.equal(two.received.length, 1);
  assert.equal(other.received.length, 0);
  assert.equal(two.received[0].reason, 'runtime_restarted');
});
