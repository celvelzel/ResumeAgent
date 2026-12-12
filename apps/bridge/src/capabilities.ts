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
      : entry('UNAVAILABLE', '无法检查项目 Python 环境。');

    const pdfEntry = pdf
      ? entry('AVAILABLE', null)
      : entry(
          'BLOCKED',
          pythonReport ? 'PDF 渲染依赖不完整。' : 'Python 不可用，无法渲染 PDF。',
        );
    if (!pdf) blockedActions.push({ action: 'export.pdf', reason: '本机没有可用的 PDF 渲染环境。' });

    const converter = pythonReport?.docx_converter?.status === 'AVAILABLE';
    const docxEntry = docx && converter
      ? entry('AVAILABLE', null)
      : docx
        ? entry('BLOCKED', '没有配置 DOCX 转换器，无法逐页核对 DOCX 页面。', {
            converter: 'missing',
          })
        : entry('BLOCKED', 'DOCX 渲染依赖不完整。');
    if (!docx) blockedActions.push({ action: 'export.docx', reason: '本机没有可用的 DOCX 渲染环境。' });

    let codex = entry('UNAVAILABLE', 'Codex 运行时尚未连接。');
    let authentication = entry('UNKNOWN', '尚未检查登录状态。');
    let project = entry('UNKNOWN', '尚未检查项目配置。');
    let conversation = entry('UNKNOWN', '尚未开始对话。');
    let independentReview = entry('BLOCKED', '独立审查需要先获得本次任务的授权。');
    let models: string[] = [];
    let skills: string[] = [];
    let effectiveModel = this.config.model;

    if (!client || !client.isRunning) {
      codex = entry(
        existsSync(this.config.codexBinary) ? 'UNAVAILABLE' : 'BLOCKED',
        existsSync(this.config.codexBinary)
          ? 'Codex 运行时尚未连接。'
          : '在配置的位置没有找到 Codex 程序。',
      );
      blockedActions.push({ action: 'conversation.start', reason: 'Codex 运行时尚未连接。' });
      blockedActions.push({ action: 'review.request', reason: 'Codex 运行时尚未连接。' });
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
        authentication = entry('BLOCKED', '开始任务前请先登录 Codex。');
      } else {
        authentication = entry('UNKNOWN', '无法确定账号状态。');
      }
    } catch (error) {
      authentication = entry('BLOCKED', '无法读取账号：' + message(error));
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
      : entry('BLOCKED', '项目指令没有加载；请先信任这个工作区再开始。');
    if (!projectTrusted) {
      blockedActions.push({ action: 'conversation.start', reason: '项目指令没有加载。' });
    }

    if (authentication.status === 'AVAILABLE' && modelAvailable) {
      codex = entry('AVAILABLE', null, {
        platform: 'windows',
        models: models.length,
      });
      conversation = entry('AVAILABLE', '可以开始对话。');
    } else if (!modelAvailable) {
      codex = entry(
        'BLOCKED',
        `The configured model "${this.config.model}" is not offered by this runtime.`,
        { model: this.config.model },
      );
      blockedActions.push({ action: 'conversation.start', reason: '配置的模型不可用。' });
    } else {
      codex = entry('AVAILABLE', '运行时已连接，但没有找到可用账号。');
      blockedActions.push({ action: 'conversation.start', reason: '请先登录 Codex。' });
    }

    const reviewerPresent = this.agents.some((agent) => agent.name === 'resume_reviewer');
    independentReview = reviewerPresent
      ? entry('AVAILABLE', '获得任务授权后可以使用独立审查。')
      : entry('BLOCKED', '项目里没有找到独立审查角色。');
    if (!reviewerPresent) {
      blockedActions.push({ action: 'review.request', reason: '没有找到独立审查角色。' });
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
