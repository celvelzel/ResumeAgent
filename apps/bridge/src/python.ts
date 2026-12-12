/**
 * Narrow Python business-layer invocations.
 *
 * The bridge never builds a shell command line. Each operation maps to one
 * fixed script and one argument array. The interpreter runs isolated (`-I`) with
 * a fixed bootstrap that puts only the repository root on `sys.path`, so neither
 * the working directory nor the environment can shadow a module. Output is
 * parsed as JSON; raw stdout/stderr never reach the UI.
 */
import { spawn, type ChildProcessByStdio } from 'node:child_process';
import type { Readable } from 'node:stream';
import { resolve } from 'node:path';
import type { BridgeConfig } from './config.js';
import { BridgeError } from './errors.js';
import type { Logger } from './logger.js';

export interface PythonResult<T> {
  ok: boolean;
  code: number;
  value: T | null;
  /** One short, redacted line describing a failure. */
  reason: string | null;
}

const MAX_OUTPUT = 1024 * 1024;

/**
 * Fixed bootstrap. It receives the repository root, the script and the script's
 * arguments as separate argv entries; nothing is interpolated into source.
 */
const BOOTSTRAP = [
  'import runpy, sys',
  'root, script, *rest = sys.argv[1:]',
  'sys.path.insert(0, root)',
  'sys.argv = [script, *rest]',
  "runpy.run_path(script, run_name='__main__')",
].join('\n');

export class PythonRunner {
  constructor(
    private readonly config: BridgeConfig,
    private readonly logger: Logger,
  ) {}

  async run<T>(
    script: string,
    args: string[],
    options: { timeoutMs?: number; expectJson?: boolean } = {},
  ): Promise<PythonResult<T>> {
    const path = resolve(this.config.repoRoot, 'scripts', script);
    const argv = ['-I', '-c', BOOTSTRAP, this.config.repoRoot, path, ...args];

    return new Promise<PythonResult<T>>((resolvePromise) => {
      let stdout = '';
      let stderr = '';
      let settled = false;
      let child: ChildProcessByStdio<null, Readable, Readable> | undefined;

      const finish = (result: PythonResult<T>) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        resolvePromise(result);
      };

      const timer = setTimeout(() => {
        try {
          child?.kill();
        } catch {
          /* already gone */
        }
        finish({ ok: false, code: -1, value: null, reason: 'The Python step took too long.' });
      }, options.timeoutMs ?? 180_000);
      timer.unref?.();

      try {
        child = spawn(this.config.pythonExecutable, argv, {
          cwd: this.config.repoRoot,
          windowsHide: true,
          env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' },
          stdio: ['ignore', 'pipe', 'pipe'],
        });
      } catch (error) {
        finish({
          ok: false,
          code: -1,
          value: null,
          reason: `Python could not be started: ${(error as Error).message.slice(0, 120)}`,
        });
        return;
      }

      child.stdout?.setEncoding('utf8');
      child.stdout?.on('data', (chunk: string) => {
        if (stdout.length < MAX_OUTPUT) stdout += chunk;
      });
      child.stderr?.setEncoding('utf8');
      child.stderr?.on('data', (chunk: string) => {
        if (stderr.length < MAX_OUTPUT) stderr += chunk;
      });
      child.on('error', (error) => {
        finish({ ok: false, code: -1, value: null, reason: error.message.slice(0, 120) });
      });
      child.on('close', (code) => {
        if (settled) return;
        const status = code ?? -1;
        if (options.expectJson === false) {
          finish({
            ok: status === 0,
            code: status,
            value: null,
            reason: status === 0 ? null : firstLine(stderr),
          });
          return;
        }
        const parsed = parseLastJson(stdout);
        if (parsed === null) {
          this.logger.debug('python.no_json', { script, code: status, bytes: stdout.length });
          finish({
            ok: false,
            code: status,
            value: null,
            reason: firstLine(stderr) ?? 'The Python step returned no result.',
          });
          return;
        }
        finish({ ok: status === 0, code: status, value: parsed as T, reason: null });
      });
    });
  }

  /** Runs a script that prints exactly one JSON document, failing on a non-zero exit. */
  async json<T>(script: string, args: string[], timeoutMs?: number): Promise<T> {
    const result = await this.run<T>(script, args, { timeoutMs });
    if (result.value === null) {
      throw new BridgeError('capability_unavailable', result.reason ?? 'The Python step did not answer.', true, {
        script,
      });
    }
    return result.value;
  }

  /**
   * Runs a validator that prints JSON and signals its verdict through the exit
   * code, so a non-zero exit still yields the parsed report.
   */
  async report<T>(script: string, args: string[], timeoutMs?: number): Promise<{ value: T; ok: boolean }> {
    const result = await this.run<T>(script, args, { timeoutMs });
    if (result.value === null) {
      throw new BridgeError('capability_unavailable', result.reason ?? 'The Python step did not answer.', true, {
        script,
      });
    }
    return { value: result.value, ok: result.ok };
  }
}

function parseLastJson(text: string): unknown {
  const trimmed = text.trim();
  if (!trimmed) return null;
  try {
    return JSON.parse(trimmed);
  } catch {
    /* fall through to line scan */
  }
  const lines = trimmed.split(/\r?\n/);
  for (let index = lines.length - 1; index >= 0; index -= 1) {
    const line = lines[index]?.trim();
    if (!line || (line[0] !== '{' && line[0] !== '[')) continue;
    try {
      return JSON.parse(line);
    } catch {
      continue;
    }
  }
  return null;
}

function firstLine(text: string): string | null {
  const line = text
    .split(/\r?\n/)
    .map((item) => item.trim())
    .find(Boolean);
  if (!line) return null;
  return line.length > 200 ? line.slice(0, 200) + '…' : line;
}
