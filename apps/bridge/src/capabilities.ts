/**
 * Capability probe.
 *
 * Answers, for each gate the UI shows, whether this machine can do the thing.
 * Nothing here returns file contents, credentials or raw command output; the
 * UI only needs a stable status and a short reason.
 *
 * Every Codex probe pins `config.model` (`auto/deepseek-v4.1-flash` by default)
 * so a diagnostic run can never spend a different model by accident.
 */
import { existsSync, readFileSync } from 'node:fs';
import type {
  Capabilities,
  CapabilityEntry,
  CapabilityStatus,
} from '@resumeagent/contracts';
import type { BridgeConfig } from './config.js';
import type { CodexRpcClient } from './codex/rpc.js';
import type { JsonValue } from './codex/rpc.js';
import type { Logger } from './logger.js';
import type { PythonRunner } from './python.js';

interface PreflightReport {
  python?: { executable?: string; version?: string };
  packages?: Record<string, string | null>;
  poppler?: { pdftoppm?: string | null; pdfinfo?: string | null };
  docx_converter?: { status?: string; path?: string | null };
  formats?: { pdf?: { status?: string }; docx?: { status?: string } };
  ready?: boolean;
}

interface AccountRead {
  account?: { type?: string; planType?: string | null } | null;
  requiresOpenaiAuth?: boolean;
}

interface SkillsList {
  data?: { cwd?: string; skills?: { name?: string; scope?: string }[] }[];
}

interface ModelList {
  data?: { id?: string; displayName?: string }[];
}

interface ConfigRead {
  config?: { model?: string | null; model_provider?: string | null };
}

interface AgentDefinition {
  name: string;
  description?: string;
}

function entry(status: CapabilityStatus, reason: string | null, detail?: CapabilityEntry['detail']): CapabilityEntry {
  const value: CapabilityEntry = { status, reason };
  if (detail) value.detail = detail;
  return value;
}

function message(error: unknown): string {
  const text = error instanceof Error ? error.message : String(error);
  return text.replace(/\s+/g, ' ').trim().slice(0, 200);
}

export class CapabilityProbe {
  private cached: Capabilities | null = null;
  private inflight: Promise<Capabilities> | null = null;
  private readonly agents: AgentDefinition[];

  constructor(
    private readonly config: BridgeConfig,
    private readonly python: PythonRunner,
    private readonly logger: Logger,
  ) {
    this.agents = readAgentRegistry(config.repoRoot);
  }

  /** Last known report, or null before the first probe. */
  get last(): Capabilities | null {
    return this.cached;
  }

  /** Runs one probe at a time; concurrent callers share the result. */
  async probe(client: CodexRpcClient | null): Promise<Capabilities> {
    if (this.inflight) return this.inflight;
    this.inflight = this.run(client)
      .then((result) => {
        this.cached = result;
        return result;
      })
      .finally(() => {
        this.inflight = null;
      });
    return this.inflight;
  }

  private async run(client: CodexRpcClient | null): Promise<Capabilities> {
    const checkedAt = new Date().toISOString();
    const blockedActions: { action: string; reason: string }[] = [];

    const pythonReport = await this.probePython();
    const pdf = pythonReport?.formats?.pdf?.status === 'AVAILABLE';
    const docx = pythonReport?.formats?.docx?.status === 'AVAILABLE';
    const python = pythonReport !== null;

    const bridge = entry('AVAILABLE', null, { host: this.config.host, port: this.config.port });
    const pythonEntry = python
      ? entry('AVAILABLE', null, {
          version: pythonReport?.python?.version ?? 'unknown',
          packages: Object.keys(pythonReport?.packages ?? {}).length,
        })
      : entry('UNAVAILABLE', 'The project Python environment could not be checked.');

    const pdfEntry = pdf
      ? entry('AVAILABLE', null)
      : entry(
          'BLOCKED',
          pythonReport ? 'PDF rendering dependencies are incomplete.' : 'Python is unavailable, so PDF cannot be rendered.',
        );
    if (!pdf) blockedActions.push({ action: 'export.pdf', reason: 'PDF rendering is not available on this machine.' });

    const converter = pythonReport?.docx_converter?.status === 'AVAILABLE';
    const docxEntry = docx && converter
      ? entry('AVAILABLE', null)
      : docx
        ? entry('BLOCKED', 'No DOCX converter is configured, so DOCX pages cannot be visually verified.', {
            converter: 'missing',
          })
        : entry('BLOCKED', 'DOCX rendering dependencies are incomplete.');
    if (!docx) blockedActions.push({ action: 'export.docx', reason: 'DOCX rendering is not available.' });

    let codex = entry('UNAVAILABLE', 'The Codex runtime is not connected.');
    let authentication = entry('UNKNOWN', 'Authentication was not checked.');
    let project = entry('UNKNOWN', 'Project configuration was not checked.');
    let conversation = entry('UNKNOWN', 'A conversation has not been started yet.');
    let independentReview = entry('BLOCKED', 'Independent review requires an authorized task.');
    let models: string[] = [];
    let skills: string[] = [];
    let effectiveModel = this.config.model;

    if (!client || !client.isRunning) {
      codex = entry(
        existsSync(this.config.codexBinary) ? 'UNAVAILABLE' : 'BLOCKED',
        existsSync(this.config.codexBinary)
          ? 'The Codex runtime is not connected.'
          : 'The Codex program was not found at the configured location.',
      );
      blockedActions.push({ action: 'conversation.start', reason: 'The Codex runtime is not connected.' });
      blockedActions.push({ action: 'review.request', reason: 'The Codex runtime is not connected.' });
      return {
        checkedAt,
        bridge,
        codex,
        authentication,
        project,
        conversation,
        independentReview,
        python: pythonEntry,
        pdfRender: pdfEntry,
        docxRender: docxEntry,
        model: this.config.model,
        models,
        skills,
        agents: this.agents.map((agent) => agent.name),
        blockedActions,
      };
    }

    try {
      const account = (await client.request('account/read', { refreshToken: false })) as AccountRead;
      const kind = account?.account?.type ?? null;
      if (kind === 'chatgpt' || kind === 'apiKey') {
        authentication = entry('AVAILABLE', null, {
          type: kind,
          plan: account.account?.planType ?? null,
        });
      } else if (account?.requiresOpenaiAuth) {
        authentication = entry('BLOCKED', 'Sign in to Codex before starting a task.');
      } else {
        authentication = entry('UNKNOWN', 'The account state could not be determined.');
      }
    } catch (error) {
      authentication = entry('BLOCKED', 'The account could not be read: ' + message(error));
    }

    try {
      const config = (await client.request('config/read', {})) as ConfigRead;
      if (typeof config?.config?.model === 'string') effectiveModel = config.config.model;
    } catch {
      /* config is diagnostic only */
    }

    try {
      const list = (await client.request('model/list', {})) as ModelList;
      models = (list?.data ?? [])
        .map((item) => item.id)
        .filter((id): id is string => typeof id === 'string');
    } catch {
      models = [];
    }
    const modelAvailable = models.length === 0 || models.includes(this.config.model);

    try {
      const list = (await client.request('skills/list', { cwd: this.config.repoRoot })) as SkillsList;
      const repo = list?.data?.find((item) => item.cwd === this.config.repoRoot) ?? list?.data?.[0];
      skills = (repo?.skills ?? [])
        .filter((item) => item.scope === 'repo')
        .map((item) => item.name)
        .filter((name): name is string => typeof name === 'string');
    } catch {
      skills = [];
    }

    const projectTrusted = skills.length > 0;
    project = projectTrusted
      ? entry('AVAILABLE', null, { skills: skills.length, agents: this.agents.length })
      : entry('BLOCKED', 'Project instructions did not load; trust this workspace before starting.');
    if (!projectTrusted) {
      blockedActions.push({ action: 'conversation.start', reason: 'Project instructions did not load.' });
    }

    if (authentication.status === 'AVAILABLE' && modelAvailable) {
      codex = entry('AVAILABLE', null, {
        platform: 'windows',
        models: models.length,
      });
      conversation = entry('AVAILABLE', 'A conversation can be started.');
    } else if (!modelAvailable) {
      codex = entry(
        'BLOCKED',
        `The configured model "${this.config.model}" is not offered by this runtime.`,
        { model: this.config.model },
      );
      blockedActions.push({ action: 'conversation.start', reason: 'The configured model is unavailable.' });
    } else {
      codex = entry('AVAILABLE', 'The runtime is connected, but no usable account was found.');
      blockedActions.push({ action: 'conversation.start', reason: 'Sign in to Codex first.' });
    }

    const reviewerPresent = this.agents.some((agent) => agent.name === 'resume_reviewer');
    independentReview = reviewerPresent
      ? entry('AVAILABLE', 'Independent review is available for an authorized task.')
      : entry('BLOCKED', 'The independent reviewer role was not found in this project.');
    if (!reviewerPresent) {
      blockedActions.push({ action: 'review.request', reason: 'The independent reviewer role was not found.' });
    }

    this.logger.debug('capabilities.probed', {
      codex: codex.status,
      auth: authentication.status,
      project: project.status,
      skills: skills.length,
    });

    return {
      checkedAt,
      bridge,
      codex,
      authentication,
      project,
      conversation,
      independentReview,
      python: pythonEntry,
      pdfRender: pdfEntry,
      docxRender: docxEntry,
      model: this.config.model,
      models,
      skills,
      agents: this.agents.map((agent) => agent.name),
      blockedActions,
    };
  }

  private async probePython(): Promise<PreflightReport | null> {
    try {
      // The report must describe the same converter the export will use, or
      // the capability and the render disagree about DOCX page checks.
      const args = this.config.docxConverter ? ['--converter', this.config.docxConverter] : [];
      const report = await this.python.json<PreflightReport>('preflight.py', args, 60_000);
      return report;
    } catch (error) {
      this.logger.warn('capabilities.python_failed', { reason: message(error) });
      return null;
    }
  }
}

/** Reads `.codex/config.toml` for agent names only; no other config is trusted. */
function readAgentRegistry(repoRoot: string): AgentDefinition[] {
  const path = `${repoRoot}/.codex/config.toml`.replace(/\\/g, '/');
  try {
    // The registry is a flat table, so a line scan is enough and never
    // evaluates any file content.
    const text = readFileSync(path, 'utf8');
    const agents: AgentDefinition[] = [];
    const pattern = /^\[agents\.([a-z0-9_-]+)\]\s*$/gim;
    let match: RegExpExecArray | null;
    while ((match = pattern.exec(text)) !== null) {
      if (match[1]) agents.push({ name: match[1] });
    }
    return agents;
  } catch {
    return [];
  }
}
