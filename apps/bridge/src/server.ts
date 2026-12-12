/**
 * HTTP + WebSocket surface.
 *
 * Loopback only, same-origin only. The page is served from `apps/web/dist` and
 * receives an HttpOnly session cookie; every API call must present it, and every
 * write must also come from the page's own origin. There is no endpoint that
 * accepts a filesystem path, a raw RPC method, or a shell command.
 */
import { createReadStream } from 'node:fs';
import { readFile, stat } from 'node:fs/promises';
import { createServer, type IncomingMessage, type Server, type ServerResponse } from 'node:http';
import { extname, isAbsolute, relative, resolve } from 'node:path';
import type { AddressInfo } from 'node:net';
import { WebSocketServer, type WebSocket } from 'ws';
import type {
  AddSourceBody,
  ApproveBody,
  ClientFrame,
  CreateExportBody,
  CreateTaskBody,
  DraftRevisionBody,
  PersistRefinementBody,
  RegisterSourceBody,
  RequestReviewBody,
  SendMessageBody,
  ServerFrame,
  TaskEvent,
} from '@resumeagent/contracts';
import type { BridgeConfig } from './config.js';
import { BridgeError, invalid, notFound } from './errors.js';
import type { Logger } from './logger.js';
import { Security } from './security.js';
import type { EventBus, Subscription } from './events.js';
import type { TaskService } from './service.js';
import type { CapabilityProbe } from './capabilities.js';
import type { ExperienceLibrary } from './experiences.js';
import type { RefinementLibrary } from './refinements.js';

const MAX_BODY = 2 * 1024 * 1024;
const MAX_SOCKETS = 16;

export interface ServerDeps {
  config: BridgeConfig;
  logger: Logger;
  security: Security;
  bus: EventBus;
  service: TaskService;
  capabilities: CapabilityProbe;
  experiences: ExperienceLibrary;
  refinements: RefinementLibrary;
}

export interface RunningServer {
  server: Server;
  port: number;
  origin: string;
  close: () => Promise<void>;
}

export async function startServer(deps: ServerDeps): Promise<RunningServer> {
  const { config, logger, security } = deps;

  const server = createServer((request, response) => {
    void handle(request, response).catch((error) => fail(response, error, logger));
  });

  const wss = new WebSocketServer({ noServer: true, maxPayload: 64 * 1024 });
  const sockets = new Set<WebSocket>();
  const unsubscribe = new Set<() => void>();

  server.on('upgrade', (request, socket, head) => {
    const url = new URL(request.url ?? '/', 'http://127.0.0.1');
    if (url.pathname !== '/api/v1/events') {
      socket.destroy();
      return;
    }
    if (!security.hasSession(request.headers)) {
      socket.write('HTTP/1.1 401 Unauthorized\r\nConnection: close\r\n\r\n');
      socket.destroy();
      return;
    }
    if (sockets.size >= MAX_SOCKETS) {
      socket.write('HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\n\r\n');
      socket.destroy();
      return;
    }
    wss.handleUpgrade(request, socket, head, (ws) => {
      sockets.add(ws);
      const subscription: Subscription = {
        taskIds: new Set(),
        cursors: new Map(),
        send: (event: TaskEvent) => {
          if (ws.readyState === ws.OPEN) {
            ws.send(JSON.stringify({ type: 'event', event } satisfies ServerFrame));
          }
        },
      };
      let stop: (() => void) | null = null;

      ws.on('message', (data) => {
        let frame: ClientFrame;
        try {
          frame = JSON.parse(String(data)) as ClientFrame;
        } catch {
          ws.close(1003, 'invalid frame');
          return;
        }
        if (frame.type === 'ping') {
          ws.send(JSON.stringify({ type: 'pong', at: new Date().toISOString() } satisfies ServerFrame));
          return;
        }
        if (frame.type !== 'subscribe') {
          ws.close(1003, 'unknown frame');
          return;
        }
        const ids = Array.isArray(frame.taskIds) ? frame.taskIds.filter((id) => typeof id === 'string').slice(0, 200) : [];
        stop?.();
        unsubscribe.delete(stop!);
        subscription.taskIds = new Set(ids);
        subscription.cursors = new Map(
          Object.entries(frame.cursors ?? {}).filter(([, value]) => Number.isFinite(value)) as [string, number][],
        );
        stop = deps.bus.subscribe(subscription);
        unsubscribe.add(stop);
        ws.send(
          JSON.stringify({
            type: 'subscribed',
            taskIds: [...subscription.taskIds],
            cursors: Object.fromEntries(subscription.cursors),
          } satisfies ServerFrame),
        );
      });

      ws.on('close', () => {
        sockets.delete(ws);
        stop?.();
        unsubscribe.delete(stop!);
      });
      ws.on('error', () => {
        sockets.delete(ws);
        stop?.();
        unsubscribe.delete(stop!);
      });
    });
  });

  async function handle(request: IncomingMessage, response: ServerResponse): Promise<void> {
    const url = new URL(request.url ?? '/', 'http://127.0.0.1');
    const method = request.method ?? 'GET';

    if (url.pathname.startsWith('/api/')) {
      await handleApi(method, url, request, response);
      return;
    }
    await serveStatic(method, url, response);
  }

  async function handleApi(
    method: string,
    url: URL,
    request: IncomingMessage,
    response: ServerResponse,
  ): Promise<void> {
    const segments = url.pathname.split('/').filter(Boolean);
    // /api/v1/...
    if (segments[0] !== 'api' || segments[1] !== 'v1') throw notFound('That endpoint');
    const [, , resource, ...rest] = segments;

    // Reopening the page re-mints this process's cookie. A bridge restart
    // replaces the token, so an already-open tab would otherwise stay
    // unauthorized forever; the page calls this once after a failed request.
    if (resource === 'session' && rest.length === 0) {
      if (method !== 'POST') throw methodNotAllowed(method);
      security.requireSameOrigin(request.headers);
      response.writeHead(200, {
        'content-type': 'application/json; charset=utf-8',
        'cache-control': 'no-store',
        'set-cookie': security.cookieHeader(),
      });
      response.end(JSON.stringify({ ok: true }));
      return;
    }

    security.requireSession(request.headers);
    if (method !== 'GET' && method !== 'HEAD') {
      security.requireSameOrigin(request.headers);
    }

    if (resource === 'capabilities' && method === 'GET' && rest.length === 0) {
      const capabilities = deps.capabilities.last ?? (await deps.capabilities.probe(null));
      return json(response, 200, capabilities);
    }

    if (resource === 'experiences' && method === 'GET') {
      if (rest.length === 0) return json(response, 200, { items: await deps.experiences.list() });
      if (rest.length === 1) return json(response, 200, await deps.experiences.detail(rest[0]!));
      throw notFound('That endpoint');
    }

    if (resource === 'refinements') {
      if (rest.length === 0 && method === 'GET') {
        return json(response, 200, { items: await deps.refinements.list() });
      }
      if (rest.length === 1 && method === 'GET') {
        return json(response, 200, await deps.refinements.detail(rest[0]!));
      }
      if (rest.length === 2 && rest[1] === 'persist' && method === 'POST') {
        const body = await readJson<PersistRefinementBody>(request);
        if (!body.operationId) throw invalid('An operation id is required.');
        // Authorization is a boolean the human sets on the page; it is never
        // inferred from the refinement's own report or from the request origin.
        return json(response, 200, await deps.refinements.persist(rest[0]!, body.authorized === true));
      }
      throw notFound('That endpoint');
    }

    if (resource === 'sources' && method === 'POST' && rest.length === 0) {
      const body = await readJson<RegisterSourceBody>(request);
      if (!body.operationId) throw invalid('An operation id is required.');
      return json(response, 201, await deps.service.registerSource(body));
    }

    if (resource === 'tasks') {
      if (rest.length === 0) {
        if (method === 'GET') return json(response, 200, { items: await deps.service.list() });
        if (method === 'POST') {
          const body = await readJson<CreateTaskBody>(request);
          if (!body.operationId) throw invalid('An operation id is required.');
          return json(response, 201, await deps.service.create(body));
        }
        throw methodNotAllowed(method);
      }

      const taskId = rest[0]!;
      const action = rest[1];

      if (!action) {
        if (method === 'GET') return json(response, 200, await deps.service.snapshot(taskId));
        throw methodNotAllowed(method);
      }

      if (action === 'messages') {
        if (method === 'GET') return json(response, 200, { items: await deps.service.messages(taskId) });
        if (method === 'POST') {
          const body = await readJson<SendMessageBody>(request);
          if (!body.operationId) throw invalid('An operation id is required.');
          return json(response, 202, await deps.service.sendMessage(taskId, body));
        }
        throw methodNotAllowed(method);
      }

      if (action === 'interrupt' && method === 'POST') {
        return json(response, 202, await deps.service.interrupt(taskId));
      }

      if (action === 'resume' && method === 'POST') {
        return json(response, 200, await deps.service.resume(taskId));
      }

      if (action === 'start' && method === 'POST') {
        return json(response, 202, await deps.service.start(taskId));
      }

      if (action === 'sources' && rest.length === 2 && method === 'POST') {
        const body = await readJson<AddSourceBody>(request);
        if (!body.operationId) throw invalid('An operation id is required.');
        return json(response, 201, await deps.service.addSource(taskId, body));
      }

      if (action === 'archive' && method === 'POST') {
        const body = await readJson<{ archived?: boolean }>(request);
        return json(response, 200, await deps.service.archive(taskId, body.archived !== false));
      }

      if (action === 'approvals') {
        if (rest.length === 2 && method === 'GET') {
          return json(response, 200, { items: await deps.service.approvals(taskId) });
        }
        if (rest.length === 3 && method === 'POST') {
          const body = await readJson<ApproveBody>(request);
          if (!body.operationId) throw invalid('An operation id is required.');
          if (body.decision !== 'accept' && body.decision !== 'decline' && body.decision !== 'cancel') {
            throw invalid('Choose accept, decline or cancel.');
          }
          return json(response, 200, await deps.service.decideApproval(taskId, rest[2]!, body.decision, body.answers));
        }
        throw notFound('That endpoint');
      }

      if (action === 'versions' && method === 'GET') {
        return json(response, 200, { items: await deps.service.versions(taskId) });
      }

      if (action === 'draft' && method === 'GET') {
        return json(response, 200, await deps.service.draft(taskId));
      }

      if (action === 'outline' && method === 'GET') {
        return json(response, 200, await deps.service.outline(taskId));
      }

      if (action === 'evidence' && method === 'GET') {
        return json(response, 200, { items: await deps.service.evidence(taskId) });
      }

      if (action === 'requirements' && method === 'GET') {
        return json(response, 200, { items: await deps.service.requirements(taskId) });
      }

      if (action === 'sources' && rest.length === 3 && method === 'GET') {
        return json(response, 200, await deps.service.sourceText(taskId, rest[2]!));
      }

      if (action === 'draft-revisions' && method === 'POST') {
        const body = await readJson<DraftRevisionBody>(request);
        if (!body.operationId) throw invalid('An operation id is required.');
        return json(response, 200, await deps.service.reviseDraft(taskId, body));
      }

      if (action === 'reviews') {
        if (rest.length === 2 && method === 'POST') {
          const body = await readJson<RequestReviewBody>(request);
          if (!body.operationId) throw invalid('An operation id is required.');
          return json(response, 202, await deps.service.requestReview(taskId, body));
        }
        if (rest.length === 3 && rest[2] === 'latest' && method === 'GET') {
          return json(response, 200, await deps.service.reviewReport(taskId));
        }
        throw notFound('That endpoint');
      }

      if (action === 'exports') {
        if (rest.length === 2) {
          if (method === 'GET') return json(response, 200, { items: await deps.service.exports(taskId) });
          if (method === 'POST') {
            const body = await readJson<CreateExportBody>(request);
            if (!body.operationId) throw invalid('An operation id is required.');
            return json(response, 201, await deps.service.createExport(taskId, body));
          }
          throw methodNotAllowed(method);
        }
        const exportId = rest[2]!;
        if (rest.length === 4 && rest[3] === 'acceptance' && method === 'POST') {
          const body = await readJson<{
            operationId?: string;
            format?: 'pdf' | 'docx';
            checkedPages?: number;
            fileSha256?: string;
            confirmed?: boolean;
          }>(request);
          if (!body.operationId) throw invalid('An operation id is required.');
          if (body.format !== 'pdf' && body.format !== 'docx') throw invalid('Choose a format.');
          return json(
            response,
            200,
            await deps.service.acceptExport(taskId, exportId, {
              format: body.format,
              checkedPages: Number(body.checkedPages ?? 0),
              fileSha256: String(body.fileSha256 ?? ''),
              confirmed: body.confirmed === true,
              operationId: body.operationId,
            }),
          );
        }
        if (rest.length === 4 && rest[3] === 'files' && method === 'GET') {
          return json(response, 200, { items: await deps.service.exportFiles(taskId, exportId) });
        }
        throw notFound('That endpoint');
      }

      if (action === 'artifacts' && (method === 'GET' || method === 'HEAD') && rest.length === 3) {
        const artifactId = decodeURIComponent(rest[2]!);
        // `?download=1` is a delivery download and must be covered by a recorded
        // acceptance; the same file without it is inspection only.
        const file = await deps.service.artifact(taskId, artifactId, {
          download: url.searchParams.get('download') === '1',
        });
        response.writeHead(200, {
          'content-type': file.contentType,
          'content-length': String(file.size),
          'cache-control': 'no-store',
          'content-disposition': `inline; filename="${file.name.replace(/["\\]/g, '_')}"`,
          'x-content-type-options': 'nosniff',
        });
        if (method === 'HEAD') {
          response.end();
          return;
        }
        createReadStream(file.path).pipe(response);
        return;
      }

      throw notFound('That endpoint');
    }

    throw notFound('That endpoint');
  }

  async function serveStatic(method: string, url: URL, response: ServerResponse): Promise<void> {
    if (method !== 'GET' && method !== 'HEAD') {
      response.writeHead(405, { allow: 'GET, HEAD' });
      response.end();
      return;
    }
    const index = resolve(config.webDist, 'index.html');
    if (!(await exists(index))) {
      response.writeHead(503, { 'content-type': 'text/plain; charset=utf-8' });
      response.end('The web page has not been built yet. Run `npm run build:web`.');
      return;
    }

    // One single-file build: any non-asset route returns the page.
    const root = resolve(config.webDist);
    const requested = resolve(root, '.' + decodeURIComponent(url.pathname));
    // Segment-aware: a sibling folder such as `dist-old` must not count as inside.
    const relativePath = relative(root, requested);
    const inside = relativePath !== '' && !relativePath.startsWith('..') && !isAbsolute(relativePath);
    const file = inside && extname(requested) ? requested : index;

    let path = index;
    if (file !== index) {
      try {
        const info = await stat(file);
        if (info.isFile()) path = file;
      } catch {
        path = index;
      }
    }

    const data = await readFile(path);
    response.writeHead(200, {
      'content-type': contentTypeFor(path),
      'content-length': String(data.length),
      'cache-control': path === index ? 'no-store' : 'public, max-age=300',
      'x-content-type-options': 'nosniff',
      'referrer-policy': 'no-referrer',
      'x-frame-options': 'DENY',
      'content-security-policy':
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self' ws://127.0.0.1:* ws://localhost:*; font-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
      'set-cookie': security.cookieHeader(),
    });
    if (method === 'HEAD') {
      response.end();
      return;
    }
    response.end(data);
  }

  await new Promise<void>((resolveListen, rejectListen) => {
    server.once('error', rejectListen);
    server.listen(config.port, config.host, () => {
      server.off('error', rejectListen);
      resolveListen();
    });
  });

  const address = server.address() as AddressInfo;
  const port = address.port;
  const origin = `http://${config.host}:${port}`;
  security.setOrigins([origin, `http://localhost:${port}`]);
  config.port = port;
  logger.info('server.listening', { host: config.host, port });

  return {
    server,
    port,
    origin,
    close: async () => {
      for (const stop of unsubscribe) stop();
      for (const socket of sockets) socket.close(1001, 'server stopping');
      await new Promise<void>((resolveClose) => server.close(() => resolveClose()));
    },
  };
}

async function readJson<T>(request: IncomingMessage): Promise<T> {
  const type = request.headers['content-type'] ?? '';
  if (!String(type).includes('application/json')) {
    throw new BridgeError('invalid_request', 'Send JSON with a JSON content type.');
  }
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of request) {
    const buffer = chunk as Buffer;
    size += buffer.length;
    if (size > MAX_BODY) throw new BridgeError('invalid_request', 'That request is too large.');
    chunks.push(buffer);
  }
  if (!size) throw new BridgeError('invalid_request', 'A request body is required.');
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8')) as T;
  } catch {
    throw new BridgeError('invalid_request', 'The request body is not valid JSON.');
  }
}

function json(response: ServerResponse, status: number, body: unknown): void {
  const data = Buffer.from(JSON.stringify(body) + '\n', 'utf8');
  response.writeHead(status, {
    'content-type': 'application/json; charset=utf-8',
    'content-length': String(data.length),
    'cache-control': 'no-store',
    'x-content-type-options': 'nosniff',
  });
  response.end(data);
}

function methodNotAllowed(method: string): BridgeError {
  return new BridgeError('invalid_request', `The ${method} method is not supported here.`);
}

function fail(response: ServerResponse, error: unknown, logger: Logger): void {
  if (response.headersSent) {
    response.destroy();
    return;
  }
  const requestId = Math.random().toString(36).slice(2, 10);
  if (error instanceof BridgeError) {
    if (error.httpStatus >= 500) logger.error('http.error', { code: error.code, requestId });
    else logger.debug('http.refused', { code: error.code, requestId });
    json(response, error.httpStatus, error.toBody(requestId));
    return;
  }
  logger.error('http.unhandled', {
    requestId,
    reason: (error as Error).message.slice(0, 200),
  });
  json(response, 500, {
    error: {
      code: 'internal',
      message: 'The bridge could not complete that request.',
      retryable: false,
      requestId,
    },
  });
}

function contentTypeFor(path: string): string {
  switch (extname(path).toLowerCase()) {
    case '.html':
      return 'text/html; charset=utf-8';
    case '.css':
      return 'text/css; charset=utf-8';
    case '.js':
      return 'text/javascript; charset=utf-8';
    case '.json':
      return 'application/json; charset=utf-8';
    case '.png':
      return 'image/png';
    case '.svg':
      return 'image/svg+xml';
    default:
      return 'application/octet-stream';
  }
}

async function exists(path: string): Promise<boolean> {
  try {
    await stat(path);
    return true;
  } catch {
    return false;
  }
}
