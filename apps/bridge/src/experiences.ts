/**
 * Experience library projection.
 *
 * The candidate library is private, read-only raw material. This module reads
 * it only to list experience headers and to read an already-reviewed derived
 * asset; it never writes there and never copies raw text into an event.
 */
import { readdir, readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import type {
  ExperienceDetail,
  ExperienceSummary,
  FactStatus,
} from '@resumeagent/contracts';
import { BridgeError } from './errors.js';
import type { Logger } from './logger.js';
import type { PythonRunner } from './python.js';
import type { WorkspaceLayout } from './workspace/paths.js';

interface RefinedAsset {
  experience_id?: string;
  experience_name?: string;
  organization?: string | null;
  dates?: string | null;
  summary?: { text?: string; evidence_ids?: string[] } | null;
  bullets?: { id?: string; text?: string; evidence_ids?: string[] }[];
  technologies?: { name?: string; evidence_ids?: string[] }[];
  source_evidence?: { id?: string; fact?: string; status?: string }[];
  unresolved_items?: { description?: string; blocking?: boolean }[];
  confirmation_status?: string;
  content_sha256?: string;
}

interface ValidationReport {
  valid?: boolean;
  binding_valid?: boolean;
  can_finalize?: boolean;
  errors?: string[];
}

export class ExperienceLibrary {
  constructor(
    private readonly layout: WorkspaceLayout,
    private readonly python: PythonRunner,
    private readonly logger: Logger,
  ) {}

  async list(): Promise<ExperienceSummary[]> {
    let files: string[];
    try {
      files = (await readdir(this.layout.refined)).filter((name) => name.endsWith('.json') && !name.endsWith('.review.json'));
    } catch {
      return [];
    }
    const summaries: ExperienceSummary[] = [];
    for (const file of files.sort()) {
      const slug = file.replace(/\.json$/, '');
      try {
        summaries.push(await this.summary(slug));
      } catch (error) {
        this.logger.warn('experience.unreadable', { slug, reason: (error as Error).message.slice(0, 120) });
      }
    }
    return summaries;
  }

  async summary(slug: string): Promise<ExperienceSummary> {
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug)) {
      throw new BridgeError('not_found', 'That experience was not found.');
    }
    const assetPath = resolve(this.layout.refined, `${slug}.json`);
    const receiptPath = resolve(this.layout.refined, `${slug}.review.json`);
    let asset: RefinedAsset;
    try {
      asset = JSON.parse(await readFile(assetPath, 'utf8')) as RefinedAsset;
    } catch {
      throw new BridgeError('not_found', 'That experience was not found.');
    }

    const validation = await this.validate(assetPath, receiptPath);
    const reviewed = validation !== null;
    const valid = validation?.valid === true && validation?.binding_valid === true;
    const confirmation = asset.confirmation_status === 'COMPLETE' ? 'COMPLETE' : 'PENDING';
    const openItems = (asset.unresolved_items ?? []).filter((item) => item.blocking);
    const factStatus: FactStatus =
      confirmation === 'COMPLETE' && openItems.length === 0 ? 'CONFIRMED' : 'UNCONFIRMED';

    return {
      experienceId: slug,
      name: asset.experience_name ?? slug,
      organization: asset.organization ?? '',
      dates: asset.dates ?? '',
      refined: reviewed,
      refinedValid: valid,
      invalidReason:
        reviewed && !valid
          ? (validation?.errors?.[0] ?? 'The stored review no longer matches this experience.')
          : null,
      confirmationStatus: confirmation,
      factStatus,
      technologies: (asset.technologies ?? [])
        .map((item) => item.name)
        .filter((name): name is string => typeof name === 'string'),
      updatedAt: null,
    };
  }

  /** Full text for one experience, for the library page and source selection. */
  async detail(slug: string): Promise<ExperienceDetail> {
    const base = await this.summary(slug);
    const assetPath = resolve(this.layout.refined, `${slug}.json`);
    const asset = JSON.parse(await readFile(assetPath, 'utf8')) as RefinedAsset;
    return {
      ...base,
      summary: asset.summary?.text ?? null,
      bullets: (asset.bullets ?? [])
        .map((item) => item.text)
        .filter((text): text is string => typeof text === 'string'),
      unresolvedItems: (asset.unresolved_items ?? [])
        .map((item) => item.description)
        .filter((text): text is string => typeof text === 'string'),
      contentSha256: asset.content_sha256 ?? null,
      evidence: (asset.source_evidence ?? [])
        .filter((item) => item.status === 'VERIFIED' && item.fact)
        .map((item) => ({ id: item.id ?? '', text: item.fact ?? '' })),
    };
  }

  /** Reads the reviewed asset only when its receipt still binds it. */
  async reviewedAsset(slug: string): Promise<RefinedAsset> {
    const detail = await this.summary(slug);
    if (!detail.refinedValid) {
      throw new BridgeError(
        'review_binding_invalid',
        detail.invalidReason ?? 'This experience has no valid reviewed version.',
      );
    }
    const assetPath = resolve(this.layout.refined, `${slug}.json`);
    return JSON.parse(await readFile(assetPath, 'utf8')) as RefinedAsset;
  }

  private async validate(assetPath: string, receiptPath: string): Promise<ValidationReport | null> {
    const args = ['refinement', '--asset', assetPath];
    try {
      await readFile(receiptPath, 'utf8');
      args.push('--review', receiptPath);
    } catch {
      return null;
    }
    try {
      const { value } = await this.python.report<ValidationReport>('validate_artifacts.py', args, 60_000);
      return value;
    } catch (error) {
      this.logger.warn('experience.validate_failed', { reason: (error as Error).message.slice(0, 120) });
      return { valid: false, binding_valid: false, errors: ['The stored review could not be checked.'] };
    }
  }
}
