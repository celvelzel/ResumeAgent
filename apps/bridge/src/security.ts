/**
 * Loopback session and origin checks.
 *
 * The bridge serves the page and the API from one origin on 127.0.0.1. A random
 * token is minted at startup, handed to the browser as an HttpOnly cookie when
 * the page is served, and required on every API call. Write requests must also
 * come from the page's own origin, so another site cannot drive the API even if
 * it somehow learned the port.
 */
import { randomBytes, timingSafeEqual } from 'node:crypto';
import type { IncomingHttpHeaders } from 'node:http';
import { BridgeError } from './errors.js';

/**
 * Holds the session token and the origins this process answers for. Origins are
 * set once the server knows its bound port.
 */
export class Security {
  readonly token = randomBytes(32).toString('base64url');
  private origins: string[] = [];

  constructor(readonly cookieName: string) {}

  setOrigins(origins: string[]): void {
    this.origins = origins;
  }

  cookieHeader(): string {
    return `${this.cookieName}=${this.token}; HttpOnly; SameSite=Strict; Path=/`;
  }

  /** True when the request carries this process's session token. */
  hasSession(headers: IncomingHttpHeaders): boolean {
    const cookie = parseCookies(headers.cookie ?? '')[this.cookieName];
    const header = headerValue(headers['x-resumeagent-session']);
    const presented = header ?? cookie;
    if (!presented) return false;
    const a = Buffer.from(presented);
    const b = Buffer.from(this.token);
    return a.length === b.length && timingSafeEqual(a, b);
  }

  requireSession(headers: IncomingHttpHeaders): void {
    if (!this.hasSession(headers)) {
      throw new BridgeError('unauthorized', 'Open the ResumeAgent page in this browser to continue.');
    }
  }

  /**
   * Rejects cross-site writes. A same-origin browser request always carries an
   * Origin header for non-GET methods; when it does not, `Sec-Fetch-Site` must
   * say `same-origin` or `none`.
   */
  requireSameOrigin(headers: IncomingHttpHeaders): void {
    const origin = headerValue(headers.origin);
    if (origin) {
      if (!this.origins.includes(origin)) {
        throw new BridgeError('forbidden_origin', 'This request came from another site.');
      }
      return;
    }
    const site = headerValue(headers['sec-fetch-site']);
    if (site === 'same-origin' || site === 'none') return;
    throw new BridgeError('forbidden_origin', 'This request could not be verified as same-origin.');
  }
}

function headerValue(value: string | string[] | undefined): string | null {
  if (Array.isArray(value)) return value[0] ?? null;
  return value ?? null;
}

function parseCookies(header: string): Record<string, string> {
  const result: Record<string, string> = {};
  for (const part of header.split(';')) {
    const index = part.indexOf('=');
    if (index < 0) continue;
    const key = part.slice(0, index).trim();
    const value = part.slice(index + 1).trim();
    if (key) result[key] = decodeURIComponent(value);
  }
  return result;
}
