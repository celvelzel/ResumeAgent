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
    throw new BridgeError('invalid_request', `${what}无效。`);
  }
  return value;
}

export function assertTaskId(value: string): string {
  if (!TASK_ID.test(value)) throw new BridgeError('not_found', '没有找到这个任务。');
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
 * The real path of `path`, resolving the nearest ancestor that exists and
 * keeping the rest as written.
 *
 * Realpath cannot answer for a file that is not there yet, and a plain
 * `resolve` leaves an 8.3 short name (`RUNNER~1`) unresolved. Mixing the two
 * would make an allowed, not-yet-created path look like it sits outside its
 * root, so the ancestor is resolved and the tail appended instead.
 */
function realOrNearest(path: string): string {
  const target = resolve(path);
  let probe = target;
  for (let depth = 0; depth < 40; depth += 1) {
    try {
      lstatSync(probe);
      return resolve(realpathSync.native(probe), relative(probe, target));
    } catch {
      const parent = resolve(probe, '..');
      if (parent === probe) break;
      probe = parent;
    }
  }
  return target;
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
    throw new BridgeError('forbidden_path', `${what}不在允许的工作区目录内。`);
  }
  // A missing file has no real path of its own; resolving its nearest existing
  // ancestor still settles 8.3 short names and links before the second check.
  const real = realOrNearest(target);
  if (!roots.some((root) => isInside(realOrNearest(root), real))) {
    throw new BridgeError('forbidden_path', `${what}不在允许的工作区目录内。`);
  }
  try {
    lstatSync(real);
  } catch {
    throw new BridgeError('not_found', `没有找到${what}。`);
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
        throw new BridgeError('forbidden_path', `${what}不在允许的工作区目录内。`);
      }
      // The remaining tail must not climb out of the resolved ancestor.
      const tail = relative(probe, target);
      if (tail.startsWith('..') || isAbsolute(tail)) {
        throw new BridgeError('forbidden_path', `${what}超出了允许的工作区目录。`);
      }
      return resolve(real, tail);
    } catch (error) {
      if (error instanceof BridgeError) throw error;
      const parent = resolve(probe, '..');
      if (parent === probe) break;
      probe = parent;
    }
  }
  throw new BridgeError('forbidden_path', `${what}不在允许的工作区目录内。`);
}

export function assertFile(path: string): string {
  let stats;
  try {
    stats = statSync(path);
  } catch {
    throw new BridgeError('not_found', '没有找到这个文件。');
  }
  if (!stats.isFile()) throw new BridgeError('invalid_request', '这个路径不是文件。');
  return path;
}

export function assertDirectory(path: string): string {
  let stats;
  try {
    stats = statSync(path);
  } catch {
    throw new BridgeError('not_found', '没有找到这个目录。');
  }
  if (!stats.isDirectory()) throw new BridgeError('invalid_request', '这个路径不是目录。');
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
      throw new BridgeError('forbidden_path', '来源必须按工作区路径登记。');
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
        throw new BridgeError('forbidden_path', '这个来源不在允许的工作区目录内。');
      }
      return real;
    }
    const workspaceRoot = resolve(this.config.workspaceRoot);
    const full = resolve(workspaceRoot, normalized);
    if (!isInside(workspaceRoot, full)) {
      throw new BridgeError('forbidden_path', '这个来源在工作区之外。');
    }
    const real = assertFile(realOrSelf(full));
    if (!isInside(realOrSelf(workspaceRoot), real)) {
      throw new BridgeError('forbidden_path', '这个来源不在允许的工作区目录内。');
    }
    return real;
  }

  /** Confirms an artifact path belongs to the given task directory. */
  resolveArtifact(task: TaskPaths, artifactId: string): string {
    if (isAbsolute(artifactId) || artifactId.includes('\0')) {
      throw new BridgeError('forbidden_path', '产物需要用任务内的相对标识访问。');
    }
    const full = resolve(task.root, artifactId);
    if (!isInside(task.root, full)) {
      throw new BridgeError('forbidden_path', '这个产物不属于当前任务。');
    }
    return resolveExisting(full, [task.root], 'artifact');
  }
}
