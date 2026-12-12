/**
 * Path and identifier safety.
 *
 * The browser never sends a filesystem path. It sends a task id, a source id or
 * an artifact id; this module is the only place that turns those into real
 * paths, and it re-checks containment every time. Windows path aliases,
 * directory junctions and `..` traversal all resolve to the same check.
 */
import { lstatSync, realpathSync, statSync } from 'node:fs';
import { isAbsolute, relative, resolve, sep } from 'node:path';
import type { BridgeConfig } from '../config.js';
import { BridgeError } from '../errors.js';

const SLUG = /^[a-z0-9][a-z0-9-]{0,63}$/;
const TASK_ID = /^[a-z0-9][a-z0-9-]{0,79}$/;

export function assertSlug(value: string, what = 'slug'): string {
  if (!SLUG.test(value)) {
    throw new BridgeError('invalid_request', `The ${what} is not valid.`);
  }
  return value;
}

export function assertTaskId(value: string): string {
  if (!TASK_ID.test(value)) throw new BridgeError('not_found', 'That task was not found.');
  return value;
}

/** True when `child` is inside `parent` after resolving both. */
export function isInside(parent: string, child: string): boolean {
  const rel = relative(resolve(parent), resolve(child));
  return rel === '' || (!rel.startsWith('..') && !isAbsolute(rel));
}

function realOrSelf(path: string): string {
  try {
    return realpathSync.native(path);
  } catch {
    return resolve(path);
  }
}

/**
 * Resolves an existing path and confirms it is inside one of the allowed roots.
 * Symlinks and junctions are followed before the check, so a link planted in a
 * writable folder cannot escape its root.
 */
export function resolveExisting(path: string, roots: string[], what = 'file'): string {
  // Lexical containment is checked first so a traversal attempt is reported as
  // forbidden whether or not its target happens to exist. The real path is then
  // re-checked, which catches links that resolve outside the root.
  const target = resolve(path);
  if (!roots.some((root) => isInside(resolve(root), target))) {
    throw new BridgeError('forbidden_path', `That ${what} is outside the allowed workspace folders.`);
  }
  const real = realOrSelf(target);
  if (!roots.some((root) => isInside(realOrSelf(root), real))) {
    throw new BridgeError('forbidden_path', `That ${what} is outside the allowed workspace folders.`);
  }
  try {
    lstatSync(real);
  } catch {
    throw new BridgeError('not_found', `That ${what} was not found.`);
  }
  return real;
}

/**
 * Resolves a path that may not exist yet, by checking its nearest existing
 * ancestor. Used for output directories before they are created.
 */
export function resolveCreatable(path: string, roots: string[], what = 'folder'): string {
  const target = resolve(path);
  let probe = target;
  for (let depth = 0; depth < 40; depth += 1) {
    try {
      lstatSync(probe);
      const real = realOrSelf(probe);
      const allowed = roots.some((root) => isInside(realOrSelf(root), real));
      if (!allowed) {
        throw new BridgeError('forbidden_path', `That ${what} is outside the allowed workspace folders.`);
      }
      // The remaining tail must not climb out of the resolved ancestor.
      const tail = relative(probe, target);
      if (tail.startsWith('..') || isAbsolute(tail)) {
        throw new BridgeError('forbidden_path', `That ${what} escapes the allowed workspace folders.`);
      }
      return resolve(real, tail);
    } catch (error) {
      if (error instanceof BridgeError) throw error;
      const parent = resolve(probe, '..');
      if (parent === probe) break;
      probe = parent;
    }
  }
  throw new BridgeError('forbidden_path', `That ${what} is outside the allowed workspace folders.`);
}

export function assertFile(path: string): string {
  let stats;
  try {
    stats = statSync(path);
  } catch {
    throw new BridgeError('not_found', 'That file was not found.');
  }
  if (!stats.isFile()) throw new BridgeError('invalid_request', 'That path is not a file.');
  return path;
}

export function assertDirectory(path: string): string {
  let stats;
  try {
    stats = statSync(path);
  } catch {
    throw new BridgeError('not_found', 'That folder was not found.');
  }
  if (!stats.isDirectory()) throw new BridgeError('invalid_request', 'That path is not a folder.');
  return path;
}

export interface TaskPaths {
  slug: string;
  /** workspace/outputs/<slug> */
  root: string;
  /** workspace/outputs/<slug>/.bridge */
  meta: string;
  /** workspace/outputs/<slug>/runs */
  runs: string;
}

export class WorkspaceLayout {
  readonly workspaceRoot: string;
  readonly outputs: string;
  readonly candidate: string;
  readonly jdInput: string;
  readonly refined: string;
  readonly refinements: string;
  readonly example: string;

  constructor(private readonly config: BridgeConfig) {
    this.workspaceRoot = resolve(config.workspaceRoot);
    this.outputs = resolve(config.workspaceRoot, 'outputs');
    this.candidate = resolve(config.workspaceRoot, 'candidate');
    this.jdInput = resolve(config.workspaceRoot, 'jobs', 'input');
    this.refined = resolve(this.candidate, 'refined-experiences');
    this.refinements = resolve(this.outputs, 'refinements');
    this.example = resolve(config.repoRoot, 'workspace.example');
  }

  /** Roots a task may write into. Candidate data is deliberately absent. */
  get writableRoots(): string[] {
    return [this.outputs];
  }

  /** Roots a task may read registered sources from. */
  get readableRoots(): string[] {
    return [this.outputs, this.candidate, this.jdInput, this.example];
  }

  task(slug: string): TaskPaths {
    assertSlug(slug);
    const root = resolve(this.outputs, slug);
    return {
      slug,
      root,
      meta: resolve(root, '.bridge'),
      runs: resolve(root, 'runs'),
    };
  }

  /** Resolves a workspace-relative path from a task's registered sources. */
  resolveSource(relativePath: string): string {
    if (isAbsolute(relativePath) || relativePath.includes('\0')) {
      throw new BridgeError('forbidden_path', 'Sources must be registered by workspace path.');
    }
    const normalized = relativePath.split(/[\\/]+/).filter(Boolean).join(sep);
    const candidateRoots = [this.candidate, this.jdInput, this.example];
    for (const root of candidateRoots) {
      const full = resolve(root, normalized);
      if (!isInside(root, full)) continue;
      let real: string;
      try {
        real = assertFile(realOrSelf(full));
      } catch (error) {
        if (error instanceof BridgeError && error.code === 'not_found') continue;
        throw error;
      }
      // A link inside the folder may point elsewhere; the real path decides.
      if (!isInside(realOrSelf(root), real)) {
        throw new BridgeError('forbidden_path', 'That source is outside the allowed workspace folders.');
      }
      return real;
    }
    const workspaceRoot = resolve(this.config.workspaceRoot);
    const full = resolve(workspaceRoot, normalized);
    if (!isInside(workspaceRoot, full)) {
      throw new BridgeError('forbidden_path', 'That source is outside the workspace.');
    }
    const real = assertFile(realOrSelf(full));
    if (!isInside(realOrSelf(workspaceRoot), real)) {
      throw new BridgeError('forbidden_path', 'That source is outside the allowed workspace folders.');
    }
    return real;
  }

  /** Confirms an artifact path belongs to the given task directory. */
  resolveArtifact(task: TaskPaths, artifactId: string): string {
    if (isAbsolute(artifactId) || artifactId.includes('\0')) {
      throw new BridgeError('forbidden_path', 'Artifacts are addressed by task-relative id.');
    }
    const full = resolve(task.root, artifactId);
    if (!isInside(task.root, full)) {
      throw new BridgeError('forbidden_path', 'That artifact is outside this task.');
    }
    return resolveExisting(full, [task.root], 'artifact');
  }
}
