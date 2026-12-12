/**
 * Canonical content hash, byte-for-byte identical to the Python business layer.
 *
 * `scripts/artifact_utils.canonical_hash` hashes
 * `json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(',', ':'),
 * allow_nan=False)` over the object without its top-level `content_sha256`.
 * Getting one byte wrong would make every review receipt look stale, so this
 * module mirrors Python's escaping exactly and is checked against fixed
 * vectors in `test/canonical.test.ts`.
 */
import { createHash } from 'node:crypto';

export function canonicalHash(value: unknown): string {
  const body = stripTopLevelHash(value);
  return createHash('sha256').update(pythonJson(body), 'utf8').digest('hex');
}

function stripTopLevelHash(value: unknown): unknown {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return value;
  const copy: Record<string, unknown> = {};
  for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
    if (key === 'content_sha256') continue;
    copy[key] = item;
  }
  return copy;
}

/** Sorted-key, compact, ASCII-escaped JSON as Python's json.dumps emits it. */
export function pythonJson(value: unknown): string {
  return encode(value, 0);
}

function encode(value: unknown, depth: number): string {
  if (depth > 200) throw new Error('Canonical hash input is nested too deeply.');
  if (value === null) return 'null';
  if (value === true) return 'true';
  if (value === false) return 'false';
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) throw new Error('Canonical hash input contains a non-finite number.');
    return formatNumber(value);
  }
  if (typeof value === 'string') return quote(value);
  if (Array.isArray(value)) {
    return '[' + value.map((item) => encode(item, depth + 1)).join(',') + ']';
  }
  if (typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>)
      .filter(([, item]) => item !== undefined)
      .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
    return '{' + entries.map(([key, item]) => quote(key) + ':' + encode(item, depth + 1)).join(',') + '}';
  }
  throw new Error('Canonical hash input contains an unsupported value.');
}

/** Python prints integral floats with `.0`; integers keep their plain form. */
function formatNumber(value: number): string {
  if (Number.isInteger(value) && Math.abs(value) < 1e16) {
    return String(value);
  }
  const text = JSON.stringify(value);
  if (text.includes('e') || text.includes('E')) {
    // Python uses `e+16` style with a sign and at least two exponent digits.
    return text.replace(/e([+-]?)(\d+)$/i, (_match, sign: string, digits: string) => {
      const normalized = digits.padStart(2, '0');
      return `e${sign || '+'}${normalized}`;
    });
  }
  return text;
}

function quote(value: string): string {
  let out = '"';
  for (const char of value) {
    const code = char.codePointAt(0)!;
    switch (char) {
      case '"':
        out += '\\"';
        continue;
      case '\\':
        out += '\\\\';
        continue;
      case '\n':
        out += '\\n';
        continue;
      case '\r':
        out += '\\r';
        continue;
      case '\t':
        out += '\\t';
        continue;
      case '\b':
        out += '\\b';
        continue;
      case '\f':
        out += '\\f';
        continue;
      default:
        break;
    }
    if (code < 0x20 || code > 0x7e) {
      if (code > 0xffff) {
        const offset = code - 0x10000;
        const high = 0xd800 + (offset >> 10);
        const low = 0xdc00 + (offset & 0x3ff);
        out += '\\u' + high.toString(16).padStart(4, '0') + '\\u' + low.toString(16).padStart(4, '0');
      } else {
        out += '\\u' + code.toString(16).padStart(4, '0');
      }
      continue;
    }
    out += char;
  }
  return out + '"';
}
