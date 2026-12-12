/**
 * Working refinements and canonical reuse.
 *
 * A refinement is produced by the pipeline under
 * `workspace/outputs/refinements/<slug>/`. Promoting it to a reusable asset is
 * the one write the bridge makes outside its own output folders, so it goes
 * through exactly one Python entry point (`scripts/persist_refinement.py`) and
 * needs an explicit, current authorization from the human. Nothing in a source
 * file, a working artifact or a PASS report can grant that authorization.
 */
import { readdir, readFile, stat } from 'node:fs/promises';
import { relative, resolve } from 'node:path';
import type { RefinementCandidate } from '@resumeagent/contracts';
import { BridgeError, notFound } from './errors.js';
import type { Logger } from './logger.js';
import type { PythonRunner } from './python.js';
import type { WorkspaceLayout } from './workspace/paths.js';
import { isInside, resolveExisting } from './workspace/paths.js';

const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

interface WorkingAsset {
  experience_id?: string;
  experience_name?: string;
  organization?: string | null;
  dates?: string | null;
  confirmation_status?: string;
  unresolved_items?: { blocking?: boolean }[];
  content_sha256?: string;
}

interface WorkingReceipt {
  verdict?: string;
  reviewed_at?: string;
  experience_id?: string;
  experience_content_sha256?: string;
}

interface ValidationReport {
  valid?: boolean;
  binding_valid?: boolean;
  can_finalize?: boolean;
  errors?: string[];
}

export interface PersistOutcome {
  persisted: true;
  experienceId: string;
  contentSha256: string;
  assetId: string;
  replaced: boolean;
  backupDir: string | null;
}

export class RefinementLibrary {
  constructor(
    private readonly layout: WorkspaceLayout,
    private readonly python: PythonRunner,
    private readonly logger: Logger,
  ) {}

  /** Working folders that hold a refinement asset and its report. */
  async list(): Promise<RefinementCandidate[]> {
    let names: string[];
    try {
      names = (await readdir(this.layout.refinements, { withFileTypes: true }))
        .filter((entry) => entry.isDirectory() && !entry.name.startsWith('.'))
        .map((entry) => entry.name);
    } catch {
      return [];
    }
    const items: RefinementCandidate[] = [];
    for (const name of names.sort()) {
      if (!SLUG.test(name)) continue;
      try {
        items.push(await this.read(name));
      } catch (error) {
        this.logger.warn('refinement.unreadable', { slug: name, reason: (error as Error).message.slice(0, 120) });
      }
    }
    return items;
  }

  /** One working refinement with the shared validator's verdict. */
  async detail(slug: string): Promise<RefinementCandidate> {
    const base = await this.read(slug);
    const validation = await this.validate(slug);
    return {
      ...base,
      valid: validation.valid === true && validation.binding_valid !== false,
      errors: validation.errors ?? [],
    };
  }

  /**
   * Copies the reviewed working pair into the canonical asset folder.
   *
   * The bridge re-checks the pair with `require_pass` before calling the
   * persistence script, which repeats the validation on the exact bytes it
   * writes, locks readers and rolls back on failure.
   */
  async persist(slug: string, authorized: boolean): Promise<PersistOutcome> {
    if (!authorized) {
      throw new BridgeError(
        'persist_not_authorized',
        'Saving a reusable experience needs your explicit authorization for this task.',
      );
    }
    const folder = await this.folder(slug);
    const assetPath = resolve(folder, 'refined-experience.json');
    const reviewPath = resolve(folder, 'review-report.json');
    await this.assertFile(assetPath);
    await this.assertFile(reviewPath);

    const validation = await this.validate(slug);
    if (validation.valid !== true || validation.binding_valid === false) {
      throw new BridgeError(
        'persist_blocked',
        'This refinement is not ready to be reused: ' + (validation.errors?.[0] ?? 'validation failed.'),
      );
    }

    const before = await this.read(slug);
    const { value } = await this.python.report<{
      persisted?: boolean;
      error?: string;
      content_sha256?: string;
      backup_dir?: string | null;
    }>(
      'persist_refinement.py',
      ['--asset', assetPath, '--review', reviewPath, '--independent-review-authorized'],
      120_000,
    );
    if (value.persisted !== true) {
      throw new BridgeError('persist_blocked', value.error ?? 'The reusable asset could not be saved.');
    }

    this.logger.info('refinement.persisted', {
      slug,
      replaced: before.replacesExisting,
      sha256: (value.content_sha256 ?? before.contentSha256 ?? '').slice(0, 12),
    });
    return {
      persisted: true,
      experienceId: slug,
      contentSha256: value.content_sha256 ?? before.contentSha256 ?? '',
      assetId: `workspace/candidate/refined-experiences/${slug}.json`,
      replaced: before.replacesExisting,
      backupDir: value.backup_dir ? relative(this.layout.workspaceRoot, value.backup_dir) : null,
    };
  }

  /** Reads the working pair's own fields; never validates. */
  private async read(slug: string): Promise<RefinementCandidate> {
    const folder = await this.folder(slug);
    const asset = await this.readJson<WorkingAsset>(resolve(folder, 'refined-experience.json'));
    const receipt = await this.readJson<WorkingReceipt>(resolve(folder, 'review-report.json')).catch(() => null);
    const canonical = await this.canonicalState(slug);
    const contentSha256 = typeof asset.content_sha256 === 'string' ? asset.content_sha256 : null;
    const confirmation =
      asset.confirmation_status === 'COMPLETE'
        ? 'COMPLETE'
        : asset.confirmation_status === 'HAS_OPEN_ITEMS'
          ? 'HAS_OPEN_ITEMS'
          : 'UNKNOWN';
    return {
      experienceId: slug,
      name: asset.experience_name ?? slug,
      organization: asset.organization ?? null,
      dates: asset.dates ?? null,
      confirmationStatus: confirmation,
      blockingItems: (asset.unresolved_items ?? []).filter((item) => item.blocking).length,
      reviewVerdict: typeof receipt?.verdict === 'string' ? receipt.verdict : null,
      reviewedAt: typeof receipt?.reviewed_at === 'string' ? receipt.reviewed_at : null,
      contentSha256,
      persisted: Boolean(canonical.sha256 && contentSha256 && canonical.sha256 === contentSha256),
      replacesExisting: Boolean(canonical.exists && !(canonical.sha256 && contentSha256 && canonical.sha256 === contentSha256)),
      valid: null,
      errors: [],
    };
  }

  private async validate(slug: string): Promise<ValidationReport> {
    const folder = await this.folder(slug);
    const assetPath = resolve(folder, 'refined-experience.json');
    const reviewPath = resolve(folder, 'review-report.json');
    try {
      const { value } = await this.python.report<ValidationReport>(
        'validate_artifacts.py',
        ['refinement', '--asset', assetPath, '--review', reviewPath, '--require-pass'],
        60_000,
      );
      return value;
    } catch (error) {
      this.logger.warn('refinement.validate_failed', { slug, reason: (error as Error).message.slice(0, 120) });
      return { valid: false, binding_valid: false, errors: ['The working refinement could not be checked.'] };
    }
  }

  /** Resolves one working folder, refusing anything outside the refinements root. */
  private async folder(slug: string): Promise<string> {
    if (!SLUG.test(slug)) throw notFound('That refinement');
    const target = resolve(this.layout.refinements, slug);
    if (!isInside(this.layout.refinements, target)) throw notFound('That refinement');
    try {
      const info = await stat(target);
      if (!info.isDirectory()) throw notFound('That refinement');
    } catch {
      throw notFound('That refinement');
    }
    return resolveExisting(target, [this.layout.refinements], 'refinement');
  }

  private async assertFile(path: string): Promise<void> {
    try {
      const info = await stat(path);
      if (info.isFile()) return;
    } catch {
      /* fall through */
    }
    throw notFound('That refinement file');
  }

  private async readJson<T>(path: string): Promise<T> {
    return JSON.parse(await readFile(path, 'utf8')) as T;
  }

  /** Whether the canonical pair exists and what content it holds. */
  private async canonicalState(slug: string): Promise<{ exists: boolean; sha256: string | null }> {
    const assetPath = resolve(this.layout.refined, `${slug}.json`);
    try {
      const asset = await this.readJson<WorkingAsset>(assetPath);
      return { exists: true, sha256: typeof asset.content_sha256 === 'string' ? asset.content_sha256 : null };
    } catch {
      return { exists: false, sha256: null };
    }
  }
}
