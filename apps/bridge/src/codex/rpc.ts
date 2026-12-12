/**
 * Codex app-server client.
 *
 * Transport is newline-delimited UTF-8 JSON over the child's stdin/stdout.
 * Three message classes arrive on stdout and must never be confused:
 *
 *   - responses        `{ id, result | error }` — answers to our requests
 *   - notifications    `{ method, params }`     — server push, no id
 *   - server requests  `{ id, method, params }` — server asks *us* to decide
 *
 * Server requests are approvals and questions. They are routed to a handler
 * that must answer or decline; leaving one unanswered blocks the turn.
 */
import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process';
import { EventEmitter } from 'node:events';
import type { Logger } from '../logger.js';
import { BridgeError } from '../errors.js';

export type JsonValue =
  | null
  | boolean
  | number
  | string
  | JsonValue[]
  | { [key: string]: JsonValue };

export interface RpcRequest {
  id: number | string;
  method: string;
  params?: JsonValue;
}

export interface RpcResponse {
  id: number | string;
  result?: JsonValue;
  error?: { code?: number; message?: string; data?: JsonValue };
}

export interface RpcNotification {
  method: string;
  params?: JsonValue;
}

export interface ServerRequest {
  id: number | string;
  method: string;
  params?: JsonValue;
}

/** Decision shapes accepted by the app-server for the approval requests we handle. */
export type ApprovalDecision = 'accept' | 'acceptForSession' | 'decline' | 'cancel';

export interface ServerRequestOutcome {
  /** Response body sent back under the original id. */
  result?: JsonValue;
  /** When set, an error is returned to the server instead of a result. */
  error?: { code: number; message: string };
}

export type ServerRequestHandler = (
  request: ServerRequest,
) => Promise<ServerRequestOutcome> | ServerRequestOutcome;

export interface RpcClientOptions {
  binary: string;
  cwd: string;
  logger: Logger;
  timeoutMs: number;
  /** Environment overrides; the child inherits the parent environment otherwise. */
  env?: NodeJS.ProcessEnv;
}

interface Pending {
  method: string;
  resolve: (value: JsonValue) => void;
  reject: (reason: Error) => void;
  timer: NodeJS.Timeout;
}

const MAX_LINE_BYTES = 8 * 1024 * 1024;

export class CodexRpcClient extends EventEmitter {
  private child: ChildProcessWithoutNullStreams | null = null;
  private buffer = '';
  private nextId = 1;
  private readonly pending = new Map<number, Pending>();
  private handler: ServerRequestHandler | null = null;
  private closed = false;
  private initialized = false;

  constructor(private readonly options: RpcClientOptions) {
    super();
  }

  get isRunning(): boolean {
    return this.child !== null && this.child.exitCode === null && !this.closed;
  }

  /** Spawns the child and waits for `initialize` to answer. */
  async start(clientInfo: { name: string; title?: string; version: string }): Promise<JsonValue> {
    if (this.child) throw new BridgeError('runtime_busy', 'The Codex runtime is already running.');
    this.closed = false;
    this.buffer = '';

    let child: ChildProcessWithoutNullStreams;
    try {
      child = spawn(this.options.binary, ['app-server'], {
        cwd: this.options.cwd,
        stdio: ['pipe', 'pipe', 'pipe'],
        env: { ...process.env, ...this.options.env },
        windowsHide: true,
      });
    } catch (error) {
      throw new BridgeError('runtime_unavailable', 'The Codex runtime could not be started.', true, {
        reason: (error as Error).message.slice(0, 200),
      });
    }

    this.child = child;
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', (chunk: string) => this.consume(chunk));
    child.stderr.setEncoding('utf8');
    child.stderr.on('data', (chunk: string) => this.consumeStderr(chunk));
    child.on('error', (error) => this.failAll('The Codex runtime reported an error.', error.message));
    child.on('exit', (code, signal) => this.onExit(code, signal));

    const result = await this.request('initialize', {
      clientInfo: {
        name: clientInfo.name,
        title: clientInfo.title ?? null,
        version: clientInfo.version,
      },
      capabilities: null,
    });
    this.initialized = true;
    return result;
  }

  setServerRequestHandler(handler: ServerRequestHandler | null): void {
    this.handler = handler;
  }

  async request(method: string, params?: JsonValue): Promise<JsonValue> {
    if (!this.child || this.closed) {
      throw new BridgeError('runtime_unavailable', 'The Codex runtime is not running.', true);
    }
    const id = this.nextId++;
    const payload = params === undefined ? { id, method } : { id, method, params };
    return new Promise<JsonValue>((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(
          new BridgeError('runtime_unavailable', `The runtime did not answer "${method}" in time.`, true, {
            method,
          }),
        );
      }, this.options.timeoutMs);
      timer.unref?.();
      this.pending.set(id, { method, resolve, reject, timer });
      this.write(payload);
    });
  }

  /** Sends an answer to a server-initiated request. */
  respond(id: number | string, outcome: ServerRequestOutcome): void {
    const payload = outcome.error
      ? { id, error: outcome.error }
      : { id, result: outcome.result ?? null };
    this.write(payload);
  }

  async stop(): Promise<void> {
    this.closed = true;
    const child = this.child;
    if (!child) return;
    this.child = null;
    this.failAll('The Codex runtime was stopped.');
    try {
      child.stdin.end();
    } catch {
      /* already closed */
    }
    if (child.exitCode === null) {
      child.kill();
      // Give it a moment to exit cleanly; a second kill is harmless.
      await new Promise<void>((resolve) => {
        const timer = setTimeout(() => {
          try {
            child.kill('SIGKILL');
          } catch {
            /* already gone */
          }
          resolve();
        }, 2000);
        timer.unref?.();
        child.once('exit', () => {
          clearTimeout(timer);
          resolve();
        });
      });
    }
  }

  private write(payload: unknown): void {
    const child = this.child;
    if (!child || child.stdin.destroyed) {
      throw new BridgeError('runtime_unavailable', 'The Codex runtime is not accepting input.', true);
    }
    child.stdin.write(JSON.stringify(payload) + '\n');
  }

  private consume(chunk: string): void {
    this.buffer += chunk;
    let index: number;
    while ((index = this.buffer.indexOf('\n')) >= 0) {
      const line = this.buffer.slice(0, index);
      this.buffer = this.buffer.slice(index + 1);
      if (!line.trim()) continue;
      this.handleLine(line);
    }
    if (this.buffer.length > MAX_LINE_BYTES) {
      this.buffer = '';
      this.options.logger.warn('codex.frame_too_large');
    }
  }

  private handleLine(line: string): void {
    let message: unknown;
    try {
      message = JSON.parse(line);
    } catch {
      this.options.logger.warn('codex.unparsable_line', { bytes: line.length });
      return;
    }
    if (!message || typeof message !== 'object') return;
    const record = message as Record<string, unknown>;

    const hasId = 'id' in record && record['id'] !== null && record['id'] !== undefined;
    const method = typeof record['method'] === 'string' ? record['method'] : null;

    if (method && hasId) {
      void this.dispatchServerRequest({
        id: record['id'] as number | string,
        method,
        params: record['params'] as JsonValue | undefined,
      });
      return;
    }
    if (method) {
      this.emit('notification', {
        method,
        params: record['params'] as JsonValue | undefined,
      } satisfies RpcNotification);
      return;
    }
    if (hasId) {
      this.settle(record as unknown as RpcResponse);
      return;
    }
    this.options.logger.debug('codex.unknown_message');
  }

  private settle(message: RpcResponse): void {
    const key = typeof message.id === 'number' ? message.id : Number(message.id);
    const pending = this.pending.get(key);
    if (!pending) {
      this.options.logger.debug('codex.orphan_response', { method: undefined });
      return;
    }
    this.pending.delete(key);
    clearTimeout(pending.timer);
    if (message.error) {
      pending.reject(
        new BridgeError(
          'runtime_unavailable',
          shortReason(message.error.message) ?? `The runtime rejected "${pending.method}".`,
          true,
          { method: pending.method },
        ),
      );
      return;
    }
    pending.resolve((message.result ?? null) as JsonValue);
  }

  private async dispatchServerRequest(request: ServerRequest): Promise<void> {
    const handler = this.handler;
    if (!handler) {
      this.respond(request.id, {
        error: { code: -32601, message: 'This request is not available in the local bridge.' },
      });
      this.options.logger.warn('codex.unhandled_server_request', { method: request.method });
      return;
    }
    try {
      const outcome = await handler(request);
      this.respond(request.id, outcome);
    } catch (error) {
      this.respond(request.id, {
        error: { code: -32603, message: 'The bridge could not answer this request.' },
      });
      this.options.logger.error('codex.server_request_failed', {
        method: request.method,
        reason: (error as Error).message.slice(0, 200),
      });
    }
  }

  private consumeStderr(chunk: string): void {
    // stderr is diagnostics only. Keep it short and never forward raw lines.
    for (const line of chunk.split(/\r?\n/)) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      this.options.logger.debug('codex.stderr', { line: trimmed });
    }
  }

  private onExit(code: number | null, signal: string | null): void {
    const wasClosed = this.closed;
    this.child = null;
    this.closed = true;
    this.failAll('The Codex runtime exited.');
    this.emit('exit', { code, signal });
    this.options.logger.warn('codex.exited', { code, signal, expected: wasClosed });
  }

  private failAll(message: string, detail?: string): void {
    for (const [, pending] of this.pending) {
      clearTimeout(pending.timer);
      pending.reject(
        new BridgeError('runtime_unavailable', message, true, {
          method: pending.method,
          ...(detail ? { reason: detail.slice(0, 200) } : {}),
        }),
      );
    }
    this.pending.clear();
  }
}

function shortReason(message: string | undefined): string | null {
  if (!message) return null;
  const trimmed = message.replace(/\s+/g, ' ').trim();
  if (!trimmed) return null;
  return trimmed.length > 200 ? trimmed.slice(0, 200) + '…' : trimmed;
}
