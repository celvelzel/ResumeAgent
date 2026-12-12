/**
 * Runtime session per task.
 *
 * Owns the mapping from a business task to a Codex thread and turn, translates
 * app-server notifications into UI events, and routes approval requests through
 * the task's approval ledger. The Codex conversation remains authoritative for
 * message history; this class only keeps correlation ids and in-flight state.
 */
import { randomUUID } from 'node:crypto';
import type { ApprovalQuestion, ApprovalRequestedEvent, TaskEvent, TaskStatus } from '@resumeagent/contracts';
import type { BridgeConfig } from '../config.js';
import { BridgeError } from '../errors.js';
import type { CodexRpcClient, JsonValue, RpcNotification, ServerRequest } from './rpc.js';
import type { EventBus, TaskEventPayload } from '../events.js';
import type { Logger } from '../logger.js';
import type { TaskStore, StoredTask } from '../workspace/store.js';

interface TurnState {
  turnId: string;
  messageId: string;
  /** True while the current agent message is still streaming. */
  streaming: boolean;
  /**
   * Text per runtime agent-message item. A single turn can carry several
   * messages, and each keeps its own id and buffer.
   */
  items: Map<string, { messageId: string; text: string; completed: boolean }>;
}

interface ApprovalRecord {
  requestId: number | string;
  kind: 'command' | 'fileChange' | 'permissions' | 'userInput';
  summary: string;
  turnId: string | null;
  at: string;
}

export interface RuntimeHooks {
  /** Called when a turn finishes, so the task projection can refresh. */
  onTurnFinished: (taskId: string, turnId: string, state: 'completed' | 'interrupted' | 'failed', message: string | null) => void;
  /** Called when a turn starts, so the task can mark itself running. */
  onTurnStarted: (taskId: string, turnId: string) => void;
  /** Maps a Codex thread id back to its task. */
  taskForThread: (threadId: string) => Promise<string | null>;
}

const MAX_DELTA = 8000;

export class RuntimeSession {
  private readonly turns = new Map<string, TurnState>();
  private readonly approvals = new Map<string, ApprovalRecord>();

  constructor(
    private readonly config: BridgeConfig,
    private readonly client: CodexRpcClient,
    private readonly store: TaskStore,
    private readonly bus: EventBus,
    private readonly logger: Logger,
    private readonly hooks: RuntimeHooks,
  ) {
    client.on('notification', (notification: RpcNotification) => {
      void this.onNotification(notification);
    });
    client.on('exit', () => {
      this.turns.clear();
      this.approvals.clear();
    });
    client.setServerRequestHandler((request) => this.onServerRequest(request));
  }

  /** Starts a thread for a task and records the correlation. */
  async startThread(task: StoredTask): Promise<string> {
    const result = (await this.client.request('thread/start', {
      model: this.config.model,
      cwd: this.config.repoRoot,
      approvalPolicy: 'on-request',
      sandbox: 'workspace-write',
      ephemeral: false,
      threadSource: 'local',
    } as JsonValue)) as { thread?: { id?: string } };
    const threadId = result?.thread?.id;
    if (typeof threadId !== 'string' || !threadId) {
      throw new Error('The runtime did not return a thread id.');
    }
    await this.store.update(task.slug, (stored) => {
      stored.runtime.threadId = threadId;
      stored.runtime.model = this.config.model;
      stored.runtime.lastError = null;
      stored.runtime.unsettledTurnId = null;
    });
    return threadId;
  }

  /** Resumes a known thread, verifying the runtime still has it. */
  async resumeThread(task: StoredTask): Promise<string> {
    const existing = task.runtime.threadId;
    if (!existing) return this.startThread(task);
    const result = (await this.client.request('thread/resume', {
      threadId: existing,
      model: this.config.model,
      cwd: this.config.repoRoot,
      approvalPolicy: 'on-request',
      sandbox: 'workspace-write',
    } as JsonValue)) as { thread?: { id?: string } };
    const threadId = result?.thread?.id ?? existing;
    await this.store.update(task.slug, (stored) => {
      stored.runtime.threadId = threadId;
      stored.runtime.model = this.config.model;
    });
    return threadId;
  }

  /**
   * Guarantees the task has a thread the runtime still knows about.
   *
   * The app-server does not persist threads across restarts, so a stored id can
   * outlive the thread it names. When the runtime reports that the thread is
   * gone the stale id is dropped and a fresh thread is started; the caller is
   * told so it can tell the user the conversation restarted.
   */
  async ensureThread(task: StoredTask): Promise<{ threadId: string; replaced: boolean }> {
    if (!task.runtime.threadId) {
      return { threadId: await this.startThread(task), replaced: false };
    }
    try {
      return { threadId: await this.resumeThread(task), replaced: false };
    } catch (error) {
      if (!isMissingThread(error)) throw error;
      this.logger.warn('codex.thread_lost', { taskId: task.taskId });
      await this.store.update(task.slug, (stored) => {
        stored.runtime.threadId = null;
        stored.runtime.turnId = null;
        stored.runtime.unsettledTurnId = null;
      });
      this.turns.delete(task.taskId);
      return { threadId: await this.startThread(task), replaced: true };
    }
  }

  /** Sends a user message, either starting a turn or steering the active one. */
  async sendMessage(
    task: StoredTask,
    text: string,
    steer: boolean,
  ): Promise<{ turnId: string; messageId: string }> {
    const threadId = task.runtime.threadId;
    if (!threadId) throw new Error('The task has no runtime thread yet.');
    const input = [{ type: 'text', text, text_elements: [] }] as JsonValue;
    const active = this.turns.get(task.taskId);

    if (steer && active) {
      await this.client.request('turn/steer', {
        threadId,
        input,
        expectedTurnId: active.turnId,
      } as JsonValue);
      return { turnId: active.turnId, messageId: active.messageId };
    }
    if (active) {
      // Starting a second turn while one is running is rejected by the runtime.
      // `runtime_busy` tells the caller this is a precondition, not a turn
      // failure: the live turn still owns the task state.
      throw new BridgeError('runtime_busy', 'A turn is already running for this task.', true);
    }

    const result = (await this.client.request('turn/start', {
      threadId,
      input,
      model: this.config.model,
    } as JsonValue)) as { turn?: { id?: string } };
    const turnId = result?.turn?.id;
    if (typeof turnId !== 'string' || !turnId) {
      throw new Error('The runtime did not return a turn id.');
    }
    const messageId = randomUUID();
    this.turns.set(task.taskId, { turnId, messageId, streaming: true, items: new Map() });
    await this.store.update(task.slug, (stored) => {
      stored.runtime.turnId = turnId;
      stored.runtime.unsettledTurnId = turnId;
    });
    this.hooks.onTurnStarted(task.taskId, turnId);
    return { turnId, messageId };
  }

  /** Requests an interrupt and waits for the runtime's completion notification. */
  async interrupt(task: StoredTask): Promise<void> {
    const threadId = task.runtime.threadId;
    const turnId = task.runtime.turnId;
    if (!threadId || !turnId) throw new Error('There is no running turn to interrupt.');
    await this.client.request('turn/interrupt', { threadId, turnId } as JsonValue);
  }

  /** Reads recent items from Codex so the UI can rebuild a conversation. */
  async history(threadId: string): Promise<JsonValue> {
    return this.client.request('thread/read', { threadId, includeTurns: true } as JsonValue);
  }

  /**
   * How a turn the store is still waiting on actually ended, if it did.
   *
   * `turn/completed` is delivered once. When the bridge misses it — a send
   * rejected while another turn ran, a restart between the event and the write
   * — the task stays marked as waiting on a turn that is already over. The
   * runtime still knows the turn's terminal status, so reconciliation asks it
   * rather than leaving the user on a recovery screen forever.
   *
   * `live` means this process owns the turn, so its status is not settled yet
   * and must not be touched. `unknown` means the runtime cannot answer (no
   * unsettled turn, or a thread it no longer has).
   */
  async settledTurn(task: StoredTask): Promise<
    | { kind: 'live' }
    | { kind: 'unknown' }
    | { kind: 'settled'; turnId: string; state: 'completed' | 'interrupted' | 'failed'; message: string | null }
  > {
    const threadId = task.runtime.threadId;
    const turnId = task.runtime.unsettledTurnId;
    if (!threadId || !turnId) return { kind: 'unknown' };
    // A turn this process owns is live; its own completion settles it.
    if (this.turns.get(task.taskId)?.turnId === turnId) return { kind: 'live' };
    let turns: { id?: string; status?: string; error?: { message?: string } | null }[];
    try {
      const read = (await this.client.request('thread/read', {
        threadId,
        includeTurns: true,
      })) as { thread?: { turns?: { id?: string; status?: string; error?: { message?: string } | null }[] } } | null;
      turns = read?.thread?.turns ?? [];
    } catch {
      return { kind: 'unknown' };
    }
    const turn = turns.find((item) => item.id === turnId);
    if (!turn || !turn.status || turn.status === 'inProgress') return { kind: 'unknown' };
    const state =
      turn.status === 'completed' ? 'completed' : turn.status === 'interrupted' ? 'interrupted' : 'failed';
    return { kind: 'settled', turnId, state, message: turn.error?.message ? shortText(turn.error.message) : null };
  }

  /**
   * Approval ids this process is still able to answer.
   *
   * The map is memory-only, so a request the runtime asked before a bridge
   * restart is not in it: its request id belongs to a process that no longer
   * exists and answering it would write to the wrong runtime. Callers use this
   * to retire such records instead of offering a button that cannot work.
   */
  pendingApprovals(): Set<string> {
    return new Set(this.approvals.keys());
  }

  /** Resolves an approval the UI answered. */
  async decideApproval(
    task: StoredTask,
    approvalId: string,
    decision: 'accept' | 'decline' | 'cancel',
    answers?: Record<string, string[]>,
  ): Promise<void> {
    const record = this.approvals.get(approvalId);
    if (!record) {
      // Only a request this process is holding can be answered: the id it was
      // asked under belongs to this runtime connection. A record left over from
      // an earlier process has no live request behind it, and answering it would
      // write an unknown id to the current runtime.
      const error = new Error('That approval is no longer active.');
      (error as Error & { code?: string }).code = 'approval_unknown';
      throw error;
    }
    this.approvals.delete(approvalId);
    const active = record;

    if (active.kind === 'userInput') {
      if (decision === 'cancel' || !answers) {
        this.client.respond(active.requestId, {
          result: { answers: {} } as JsonValue,
        });
      } else {
        const payload: Record<string, { answers: string[] }> = {};
        for (const [key, value] of Object.entries(answers)) {
          payload[key] = { answers: value };
        }
        this.client.respond(active.requestId, { result: { answers: payload } as JsonValue });
      }
    } else if (active.kind === 'permissions') {
      this.client.respond(active.requestId, {
        error: { code: -32601, message: 'Permission changes are not available in the local bridge.' },
      });
    } else {
      this.client.respond(active.requestId, {
        result: { decision: decision === 'accept' ? 'accept' : decision } as JsonValue,
      });
    }

    await this.store.update(task.slug, (stored) => {
      const entry = stored.approvals[approvalId];
      if (entry) {
        entry.decision = decision;
      }
      stored.waiting = null;
    });
    this.bus.publish(task.taskId, {
      type: 'approval.resolved',
      approvalId,
      decision,
    } satisfies TaskEventPayload);
  }

  private async onServerRequest(request: ServerRequest): Promise<{ result?: JsonValue; error?: { code: number; message: string } }> {
    const params = (request.params ?? {}) as Record<string, unknown>;
    const threadId = typeof params['threadId'] === 'string' ? params['threadId'] : null;
    const taskId = threadId ? await this.hooks.taskForThread(threadId) : null;
    if (!taskId) {
      return { error: { code: -32601, message: 'This request is not tied to a known task.' } };
    }

    const kind = approvalKind(request.method);
    if (!kind) {
      return { error: { code: -32601, message: 'This request is not available in the local bridge.' } };
    }

    const approvalId = randomUUID();
    const summary = describeApproval(kind, params);
    const questions = kind === 'userInput' ? readQuestions(params) : [];
    const turnId = typeof params['turnId'] === 'string' ? params['turnId'] : null;
    const at = new Date().toISOString();
    this.approvals.set(approvalId, { requestId: request.id, kind, summary, turnId, at });

    const task = await this.store.loadByTaskId(taskId);
    if (!task) {
      return { error: { code: -32603, message: 'The task record could not be read.' } };
    }
    await this.store.update(task.slug, (stored) => {
      stored.approvals[approvalId] = {
        requestId: request.id,
        turnId,
        kind,
        summary,
        requestedAt: at,
        expiresAt: null,
        decision: null,
        questions,
      };
      stored.waiting = {
        kind: 'approval',
        message: summary,
        approvalId,
      };
    });

    const event: Omit<ApprovalRequestedEvent, 'taskId' | 'seq' | 'at'> = {
      type: 'approval.requested',
      approvalId,
      turnId,
      kind,
      summary,
      expiresAt: null,
    };
    this.bus.publish(taskId, event as TaskEventPayload);

    // The request is answered later through the HTTP approval endpoint.
    return { result: null };
  }

  /**
   * Returns the buffer for one runtime agent-message item, creating it (with a
   * stable message id) on first sight. A turn can carry several agent messages,
   * so the id must be per item: reusing one id for the whole turn makes the
   * store treat every later message as a duplicate of the first.
   */
  private itemFor(state: TurnState, itemId: string): { messageId: string; text: string; completed: boolean } {
    const key = itemId || '';
    let item = state.items.get(key);
    if (!item) {
      item = { messageId: randomUUID(), text: '', completed: false };
      state.items.set(key, item);
    }
    return item;
  }

  /** Writes one finished agent message to the store and announces it. */
  private async persistAgentMessage(taskId: string, messageId: string, text: string, turnId: string): Promise<void> {
    await this.store.update(taskId, (stored) => {
      if (stored.messages.some((message) => message.messageId === messageId)) return;
      stored.messages.push({
        messageId,
        taskId,
        role: 'assistant',
        text,
        createdAt: new Date().toISOString(),
        turnId: turnId || null,
        streaming: false,
      });
      if (stored.messages.length > 400) stored.messages.splice(0, stored.messages.length - 400);
    });
    this.bus.publish(taskId, {
      type: 'message.completed',
      messageId,
      turnId,
      text,
    } as TaskEventPayload);
  }

  private async onNotification(notification: RpcNotification): Promise<void> {
    const params = (notification.params ?? {}) as Record<string, unknown>;
    const threadId = typeof params['threadId'] === 'string' ? params['threadId'] : null;
    const taskId = threadId ? await this.hooks.taskForThread(threadId) : null;
    if (!taskId) return;

    switch (notification.method) {
      case 'item/agentMessage/delta': {
        const itemId = stringOr(params['itemId'], '');
        const delta = stringOr(params['delta'], '');
        const turnId = stringOr(params['turnId'], '');
        if (!delta) return;
        let state = this.turns.get(taskId);
        if (!state || state.turnId !== turnId) {
          state = { turnId, messageId: randomUUID(), streaming: true, items: new Map() };
          this.turns.set(taskId, state);
        }
        // One message per runtime item. A turn can carry several agent
        // messages, and each must keep its own id or the store would treat the
        // later ones as duplicates of the first.
        const item = this.itemFor(state, itemId);
        if (item.text.length < MAX_DELTA) item.text += delta;
        state.streaming = true;
        this.bus.publish(taskId, {
          type: 'message.delta',
          messageId: item.messageId,
          turnId,
          delta,
        } as TaskEventPayload);
        return;
      }
      case 'item/completed': {
        const item = (params['item'] ?? {}) as Record<string, unknown>;
        if (item['type'] === 'agentMessage') {
          const itemId = stringOr(item['id'], '');
          const text = stringOr(item['text'], '');
          const turnId = stringOr(params['turnId'], '');
          let state = this.turns.get(taskId);
          if (!state) {
            state = { turnId, messageId: randomUUID(), streaming: true, items: new Map() };
            this.turns.set(taskId, state);
          }
          const buffered = this.itemFor(state, itemId);
          buffered.text = text;
          buffered.completed = true;
          state.streaming = false;
          if (text) await this.persistAgentMessage(taskId, buffered.messageId, text, turnId);
        } else if (item['type'] === 'commandExecution' || item['type'] === 'mcpToolCall' || item['type'] === 'dynamicToolCall') {
          const status = stringOr(item['status'], 'completed');
          this.bus.publish(taskId, {
            type: 'tool.updated',
            itemId: stringOr(item['id'], ''),
            turnId: stringOr(params['turnId'], ''),
            tool: stringOr(item['type'], 'tool'),
            state: status === 'failed' ? 'failed' : 'completed',
            summary: toolSummary(item),
          } as TaskEventPayload);
        }
        return;
      }
      case 'item/started': {
        const item = (params['item'] ?? {}) as Record<string, unknown>;
        if (item['type'] === 'commandExecution' || item['type'] === 'mcpToolCall' || item['type'] === 'dynamicToolCall') {
          this.bus.publish(taskId, {
            type: 'tool.updated',
            itemId: stringOr(item['id'], ''),
            turnId: stringOr(params['turnId'], ''),
            tool: stringOr(item['type'], 'tool'),
            state: 'started',
            summary: toolSummary(item),
          } as TaskEventPayload);
        }
        return;
      }
      case 'turn/started': {
        const turn = (params['turn'] ?? {}) as Record<string, unknown>;
        const turnId = stringOr(turn['id'], '');
        if (turnId && !this.turns.has(taskId)) {
          this.turns.set(taskId, { turnId, messageId: randomUUID(), streaming: true, items: new Map() });
        }
        this.bus.publish(taskId, {
          type: 'turn.updated',
          turnId,
          state: 'started',
          message: null,
        } as TaskEventPayload);
        this.hooks.onTurnStarted(taskId, turnId);
        return;
      }
      case 'turn/completed': {
        const turn = (params['turn'] ?? {}) as Record<string, unknown>;
        const turnId = stringOr(turn['id'], '');
        const status = stringOr(turn['status'], 'completed');
        const error = (turn['error'] ?? null) as { message?: string } | null;
        const state = this.turns.get(taskId);
        this.turns.delete(taskId);
        const mapped: 'completed' | 'interrupted' | 'failed' =
          status === 'completed' ? 'completed' : status === 'interrupted' ? 'interrupted' : 'failed';
        this.bus.publish(taskId, {
          type: 'turn.updated',
          turnId,
          state: mapped,
          message: error?.message ? shortText(error.message) : null,
        } as TaskEventPayload);
        const task = await this.store.loadByTaskId(taskId);
        if (task) {
          await this.store.update(task.slug, (stored) => {
            // Only the turn this task was waiting on may settle its status. A
            // completion for an older turn must not overwrite what the live
            // one is doing.
            const ownsTurn = stored.runtime.unsettledTurnId === turnId || stored.status === 'running';
            stored.runtime.turnId = null;
            stored.runtime.unsettledTurnId = null;
            if (mapped === 'failed') stored.runtime.lastError = error?.message ? shortText(error.message) : 'The turn failed.';
            if (mapped === 'completed') stored.runtime.lastError = null;
            if (ownsTurn && (stored.status === 'running' || stored.status === 'recoverable')) {
              stored.status = mapped === 'completed' ? 'draft' : 'recoverable';
              if (mapped === 'completed') stored.waiting = null;
              else {
                stored.waiting = {
                  kind: 'recovery',
                  message: error?.message ? shortText(error.message) : 'The turn ended without completing.',
                  approvalId: null,
                };
              }
            }
          });
        // A message that never received `item/completed` (for example when the
        // turn was interrupted) is still worth keeping, so the streamed text is
        // not lost from the conversation.
        if (state) {
          for (const buffered of state.items.values()) {
            if (buffered.completed || !buffered.text) continue;
            await this.persistAgentMessage(taskId, buffered.messageId, buffered.text, turnId);
            buffered.completed = true;
          }
        }
        }
        this.hooks.onTurnFinished(taskId, turnId, mapped, error?.message ? shortText(error.message) : null);
        return;
      }
      case 'error': {
        const error = (params['error'] ?? {}) as { message?: string };
        this.bus.publish(taskId, {
          type: 'turn.updated',
          turnId: stringOr(params['turnId'], ''),
          state: 'failed',
          message: shortText(error.message ?? 'The runtime reported an error.'),
        } as TaskEventPayload);
        return;
      }
      case 'thread/status/changed': {
        const status = params['status'] as { type?: string } | undefined;
        if (status?.type === 'systemError') {
          this.bus.resyncAll(taskId, 'runtime_restarted');
        }
        return;
      }
      default:
        return;
    }
  }
}

function approvalKind(method: string): 'command' | 'fileChange' | 'permissions' | 'userInput' | null {
  switch (method) {
    case 'item/commandExecution/requestApproval':
    case 'execCommandApproval':
      return 'command';
    case 'item/fileChange/requestApproval':
    case 'applyPatchApproval':
      return 'fileChange';
    case 'item/permissions/requestApproval':
      return 'permissions';
    case 'item/tool/requestUserInput':
      return 'userInput';
    default:
      return null;
  }
}

function describeApproval(kind: string, params: Record<string, unknown>): string {
  if (kind === 'userInput') {
    const questions = (params['questions'] as { question?: string }[] | undefined) ?? [];
    const first = questions[0]?.question;
    return first ? shortText(first) : 'The agent needs an answer to continue.';
  }
  const reason = typeof params['reason'] === 'string' ? params['reason'] : null;
  if (reason) return shortText(reason);
  if (kind === 'fileChange') return 'The agent wants to change files in the workspace.';
  if (kind === 'permissions') return 'The agent requested additional permissions.';
  return 'The agent wants to run a command.';
}

/**
 * The questions a `requestUserInput` request carries.
 *
 * The runtime sends `{ header, id, question, options?, isOther?, isSecret? }`
 * per question; only the fields the page can render are kept, and an entry
 * without an id or question text is dropped rather than shown as a blank field
 * that could never be answered.
 */
function readQuestions(params: Record<string, unknown>): ApprovalQuestion[] {
  const raw = Array.isArray(params['questions']) ? (params['questions'] as Record<string, unknown>[]) : [];
  const questions: ApprovalQuestion[] = [];
  for (const [index, item] of raw.entries()) {
    const question = typeof item['question'] === 'string' ? item['question'].trim() : '';
    if (!question) continue;
    const id = typeof item['id'] === 'string' && item['id'] ? item['id'] : `q-${index + 1}`;
    const options = Array.isArray(item['options'])
      ? (item['options'] as Record<string, unknown>[])
          .filter((option) => typeof option['label'] === 'string' && option['label'])
          .map((option) => ({
            label: String(option['label']),
            description: typeof option['description'] === 'string' ? option['description'] : '',
          }))
      : [];
    questions.push({
      id,
      header: typeof item['header'] === 'string' ? item['header'] : '',
      question,
      options,
      isOther: item['isOther'] === true,
      isSecret: item['isSecret'] === true,
    });
  }
  return questions;
}

function toolSummary(item: Record<string, unknown>): string {
  if (item['type'] === 'commandExecution') {
    const actions = (item['commandActions'] as { type?: string }[] | undefined) ?? [];
    const kinds = Array.from(new Set(actions.map((action) => action.type).filter(Boolean)));
    return kinds.length ? `Command: ${kinds.join(', ')}` : 'Command';
  }
  if (item['type'] === 'mcpToolCall') return `Tool: ${stringOr(item['tool'], 'mcp')}`;
  return `Tool: ${stringOr(item['tool'], 'tool')}`;
}

function stringOr(value: unknown, fallback: string): string {
  return typeof value === 'string' && value ? value : fallback;
}

/**
 * True when the runtime answered that it has no such thread.
 *
 * The app-server keeps threads in memory, so any restart makes every stored id
 * stale. Only this specific rejection may be recovered by starting over; every
 * other failure still surfaces to the user.
 */
function isMissingThread(error: unknown): boolean {
  const message = error instanceof Error ? error.message.toLowerCase() : '';
  if (!message) return false;
  return (
    message.includes('thread not found') ||
    message.includes('no such thread') ||
    message.includes('unknown thread') ||
    message.includes('no rollout found') ||
    message.includes('rollout not found') ||
    message.includes('thread has been deleted')
  );
}

function shortText(value: string): string {
  const trimmed = value.replace(/\s+/g, ' ').trim();
  return trimmed.length > 200 ? trimmed.slice(0, 200) + '…' : trimmed;
}

export type { TaskStatus };
