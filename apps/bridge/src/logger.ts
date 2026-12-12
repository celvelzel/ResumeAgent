/**
 * Structured, redacting logger.
 *
 * Diagnostics may be written to a file for troubleshooting, but they must never
 * carry candidate text, job descriptions, credentials or long command output.
 * Callers pass only event names, ids, counts and short reasons.
 */

const PRIVATE_KEY = /(token|secret|password|api[_-]?key|authorization|cookie)/i;
const MAX_STRING = 240;

export type LogLevel = 'debug' | 'info' | 'warn' | 'error';

export interface LogRecord {
  at: string;
  level: LogLevel;
  event: string;
  [key: string]: unknown;
}

function scrub(value: unknown, depth = 0): unknown {
  if (depth > 4) return '[deep]';
  if (value === null || value === undefined) return value;
  if (typeof value === 'string') {
    return value.length > MAX_STRING ? value.slice(0, MAX_STRING) + '…' : value;
  }
  if (typeof value === 'number' || typeof value === 'boolean') return value;
  if (Array.isArray(value)) return value.slice(0, 20).map((item) => scrub(item, depth + 1));
  if (typeof value === 'object') {
    const out: Record<string, unknown> = {};
    for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
      out[key] = PRIVATE_KEY.test(key) ? '[redacted]' : scrub(item, depth + 1);
    }
    return out;
  }
  return '[unserializable]';
}

export class Logger {
  private readonly sink: (record: LogRecord) => void;

  constructor(
    private readonly debugEnabled = false,
    sink?: (record: LogRecord) => void,
  ) {
    this.sink = sink ?? (() => undefined);
  }

  private emit(level: LogLevel, event: string, fields: Record<string, unknown>): void {
    if (level === 'debug' && !this.debugEnabled) return;
    const record: LogRecord = {
      at: new Date().toISOString(),
      level,
      event,
      ...(scrub(fields) as Record<string, unknown>),
    };
    this.sink(record);
    const line = JSON.stringify(record);
    if (level === 'error') process.stderr.write(line + '\n');
    else if (this.debugEnabled) process.stderr.write(line + '\n');
  }

  debug(event: string, fields: Record<string, unknown> = {}): void {
    this.emit('debug', event, fields);
  }

  info(event: string, fields: Record<string, unknown> = {}): void {
    this.emit('info', event, fields);
  }

  warn(event: string, fields: Record<string, unknown> = {}): void {
    this.emit('warn', event, fields);
  }

  error(event: string, fields: Record<string, unknown> = {}): void {
    this.emit('error', event, fields);
  }
}

export const redact = scrub;
