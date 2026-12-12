/**
 * Bridge configuration.
 *
 * Everything is derived from the repository root and the environment. Paths
 * handed to the browser are always workspace-relative identifiers; absolute
 * paths never leave this module.
 */
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));

/** apps/bridge/src → repo root */
export const REPO_ROOT = resolve(here, '..', '..', '..');

function env(name: string): string | undefined {
  const value = process.env[name];
  return value && value.trim() ? value.trim() : undefined;
}

function envBool(name: string, fallback: boolean): boolean {
  const value = env(name);
  if (value === undefined) return fallback;
  return value === '1' || value.toLowerCase() === 'true' || value.toLowerCase() === 'yes';
}

export interface BridgeConfig {
  host: string;
  port: number;
  repoRoot: string;
  workspaceRoot: string;
  webDist: string;
  codexBinary: string;
  /** Only this model is used for connectivity checks and default turns. */
  model: string;
  pythonExecutable: string;
  /**
   * DOCX converter. The default is this project's own renderer, which ships
   * with the repository; `RESUMEAGENT_DOCX_CONVERTER` replaces it. Nothing is
   * discovered from a desktop installation.
   */
  docxConverter: string | null;
  /** Session cookie name; value is random per process. */
  sessionCookie: string;
  /** Allowed origins for write requests. */
  allowedOrigins: string[];
  /** Seconds a review authorization stays usable. */
  reviewAuthorizationTtlSeconds: number;
  /** Maximum events kept per task in memory before a resync is forced. */
  eventBufferLimit: number;
  /** How long a single JSON-RPC request may take before it is treated as timed out. */
  rpcTimeoutMs: number;
  /** Diagnostic verbosity; never includes private content. */
  debug: boolean;
}

function defaultPython(): string {
  const venv = resolve(REPO_ROOT, '.venv', 'Scripts', 'python.exe');
  return env('RESUMEAGENT_PYTHON') ?? venv;
}

function defaultCodex(): string {
  return (
    env('RESUMEAGENT_CODEX') ??
    resolve(
      process.env.LOCALAPPDATA ?? '',
      'Programs',
      'OpenAI',
      'Codex',
      'bin',
      'codex.exe',
    )
  );
}

export function loadConfig(overrides: Partial<BridgeConfig> = {}): BridgeConfig {
  const port = Number(env('RESUMEAGENT_PORT') ?? '0');
  const config: BridgeConfig = {
    host: '127.0.0.1',
    port: Number.isFinite(port) ? port : 0,
    repoRoot: REPO_ROOT,
    workspaceRoot: resolve(REPO_ROOT, 'workspace'),
    webDist: resolve(REPO_ROOT, 'apps', 'web', 'dist'),
    codexBinary: defaultCodex(),
    model: env('RESUMEAGENT_MODEL') ?? 'auto/deepseek-v4.1-flash',
    pythonExecutable: defaultPython(),
    docxConverter:
      env('RESUMEAGENT_DOCX_CONVERTER') ??
      resolve(REPO_ROOT, 'scripts', 'presentation', 'docx_convert.py'),
    sessionCookie: 'resumeagent_session',
    allowedOrigins: [
      `http://127.0.0.1:${port}`,
      `http://localhost:${port}`,
    ],
    reviewAuthorizationTtlSeconds: 30 * 60,
    eventBufferLimit: 500,
    rpcTimeoutMs: 30_000,
    debug: envBool('RESUMEAGENT_DEBUG', false),
    ...overrides,
  };
  return config;
}
