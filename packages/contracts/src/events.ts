/**
 * WebSocket event envelope and payloads.
 *
 * Every event carries `taskId` and a per-task monotonic `seq`. A client that
 * sees a gap, or reconnects past the buffer window, must rebuild from the REST
 * snapshot and then resubscribe with its last cursor.
 */
import type { Timestamp } from './common.js';
import type { ExportRecord } from './task.js';
import type { TaskStatus } from './common.js';

export type EventType =
  | 'message.delta'
  | 'message.completed'
  | 'tool.updated'
  | 'approval.requested'
  | 'approval.resolved'
  | 'turn.updated'
  | 'stage.updated'
  | 'artifact.available'
  | 'resync.required';

export interface EventBase {
  taskId: string;
  seq: number;
  at: Timestamp;
}

export interface MessageDeltaEvent extends EventBase {
  type: 'message.delta';
  messageId: string;
  turnId: string | null;
  delta: string;
}

export interface MessageCompletedEvent extends EventBase {
  type: 'message.completed';
  messageId: string;
  turnId: string | null;
  text: string;
  /** Omitted by the runtime's own completion; `system` marks a bridge notice. */
  role?: 'user' | 'assistant' | 'system';
}

export interface ToolUpdatedEvent extends EventBase {
  type: 'tool.updated';
  itemId: string;
  turnId: string | null;
  tool: string;
  state: 'started' | 'completed' | 'failed';
  /** A one-line, already-redacted summary. Never raw command output. */
  summary: string;
}

export interface ApprovalRequestedEvent extends EventBase {
  type: 'approval.requested';
  approvalId: string;
  turnId: string | null;
  kind: 'command' | 'fileChange' | 'permissions' | 'userInput';
  summary: string;
  expiresAt: Timestamp | null;
}

export interface ApprovalResolvedEvent extends EventBase {
  type: 'approval.resolved';
  approvalId: string;
  decision: 'accept' | 'decline' | 'cancel' | 'expired';
}

export interface TurnUpdatedEvent extends EventBase {
  type: 'turn.updated';
  turnId: string;
  state: 'started' | 'completed' | 'interrupted' | 'failed';
  message: string | null;
}

export interface StageUpdatedEvent extends EventBase {
  type: 'stage.updated';
  stage: string;
  state: string;
  taskStatus: TaskStatus;
  reason: string | null;
}

export interface ArtifactAvailableEvent extends EventBase {
  type: 'artifact.available';
  artifactId: string;
  kind: 'draft' | 'review' | 'export' | 'refined-asset';
  version: number | null;
  export?: ExportRecord;
}

export interface ResyncRequiredEvent extends EventBase {
  type: 'resync.required';
  reason: 'buffer_expired' | 'cursor_unknown' | 'runtime_restarted';
}

export type TaskEvent =
  | MessageDeltaEvent
  | MessageCompletedEvent
  | ToolUpdatedEvent
  | ApprovalRequestedEvent
  | ApprovalResolvedEvent
  | TurnUpdatedEvent
  | StageUpdatedEvent
  | ArtifactAvailableEvent
  | ResyncRequiredEvent;

/** Client → server subscription frame. */
export interface SubscribeFrame {
  type: 'subscribe';
  taskIds: string[];
  /** Last applied seq per task; the bridge replays newer buffered events. */
  cursors: Record<string, number>;
}

/** Client → server liveness frame. */
export interface PingFrame {
  type: 'ping';
  at: Timestamp;
}

export type ClientFrame = SubscribeFrame | PingFrame;

/** Server → client frames. */
export interface EventFrame {
  type: 'event';
  event: TaskEvent;
}

export interface PongFrame {
  type: 'pong';
  at: Timestamp;
}

export interface SubscribedFrame {
  type: 'subscribed';
  taskIds: string[];
  /** Highest seq currently buffered per task. */
  cursors: Record<string, number>;
}

export type ServerFrame = EventFrame | PongFrame | SubscribedFrame;
