/**
 * Per-task event bus.
 *
 * Sequence numbers are monotonic per task and are assigned here, so a client
 * that reconnects with its last cursor can be replayed exactly. When the cursor
 * has fallen out of the retained window the client is told to resync rather
 * than silently missing events.
 */
import type { TaskEvent, TaskStatus } from '@resumeagent/contracts';
import type { Logger } from './logger.js';

export interface BufferedEvent {
  seq: number;
  event: TaskEvent;
}

export interface Subscription {
  taskIds: Set<string>;
  cursors: Map<string, number>;
  send: (event: TaskEvent) => void;
}

/**
 * One event minus the fields the bus assigns. Distributive so each variant keeps
 * its own payload fields.
 */
export type TaskEventPayload = TaskEvent extends infer Event
  ? Event extends TaskEvent
    ? Omit<Event, 'taskId' | 'seq' | 'at'> & { at?: string }
    : never
  : never;

export class EventBus {
  private readonly sequences = new Map<string, number>();
  private readonly buffers = new Map<string, BufferedEvent[]>();
  private readonly subscribers = new Set<Subscription>();

  constructor(
    private readonly limit: number,
    private readonly logger: Logger,
  ) {}

  lastSeq(taskId: string): number {
    return this.sequences.get(taskId) ?? 0;
  }

  /** Assigns the next sequence number and fans out to subscribers. */
  publish(taskId: string, event: TaskEventPayload): TaskEvent {
    const seq = (this.sequences.get(taskId) ?? 0) + 1;
    this.sequences.set(taskId, seq);
    const complete = {
      ...(event as object),
      taskId,
      seq,
      at: event.at ?? new Date().toISOString(),
    } as TaskEvent;

    const buffer = this.buffers.get(taskId) ?? [];
    buffer.push({ seq, event: complete });
    if (buffer.length > this.limit) buffer.splice(0, buffer.length - this.limit);
    this.buffers.set(taskId, buffer);

    for (const subscription of this.subscribers) {
      if (!subscription.taskIds.has(taskId)) continue;
      const cursor = subscription.cursors.get(taskId) ?? 0;
      if (seq <= cursor) continue;
      subscription.cursors.set(taskId, seq);
      subscription.send(complete);
    }
    return complete;
  }

  publishStage(taskId: string, stage: string, state: string, status: TaskStatus, reason: string | null): void {
    this.publish(taskId, { type: 'stage.updated', stage, state, taskStatus: status, reason });
  }

  /**
   * Subscribes and replays anything newer than each cursor. Returns a function
   * that removes the subscription.
   */
  subscribe(subscription: Subscription): () => void {
    for (const taskId of subscription.taskIds) {
      const cursor = subscription.cursors.get(taskId) ?? 0;
      const buffer = this.buffers.get(taskId) ?? [];
      const newest = this.sequences.get(taskId) ?? 0;
      if (cursor > newest) {
        // The client claims a future sequence; its state cannot be trusted.
        subscription.cursors.set(taskId, 0);
        subscription.send(this.resync(taskId, 'cursor_unknown'));
        continue;
      }
      const oldest = buffer.length ? buffer[0]!.seq : newest + 1;
      if (cursor + 1 < oldest && newest > cursor) {
        subscription.cursors.set(taskId, newest);
        subscription.send(this.resync(taskId, 'buffer_expired'));
        continue;
      }
      for (const entry of buffer) {
        if (entry.seq <= cursor) continue;
        subscription.cursors.set(taskId, entry.seq);
        subscription.send(entry.event);
      }
    }
    this.subscribers.add(subscription);
    return () => {
      this.subscribers.delete(subscription);
    };
  }

  /** Tells every subscriber of a task to rebuild from a snapshot. */
  resyncAll(taskId: string, reason: 'runtime_restarted' | 'buffer_expired' | 'cursor_unknown'): void {
    const event = this.resync(taskId, reason);
    for (const subscription of this.subscribers) {
      if (!subscription.taskIds.has(taskId)) continue;
      subscription.cursors.set(taskId, event.seq);
      subscription.send(event);
    }
  }

  private resync(
    taskId: string,
    reason: 'runtime_restarted' | 'buffer_expired' | 'cursor_unknown',
  ): TaskEvent {
    const seq = (this.sequences.get(taskId) ?? 0) + 1;
    this.sequences.set(taskId, seq);
    const event: TaskEvent = {
      type: 'resync.required',
      taskId,
      seq,
      at: new Date().toISOString(),
      reason,
    };
    const buffer = this.buffers.get(taskId) ?? [];
    buffer.push({ seq, event });
    if (buffer.length > this.limit) buffer.splice(0, buffer.length - this.limit);
    this.buffers.set(taskId, buffer);
    this.logger.debug('events.resync', { taskId, reason });
    return event;
  }
}
