/**
 * Typed client for the local bridge.
 *
 * Every call is same-origin and carries the bridge's HttpOnly session cookie.
 * Writes carry an `operationId` derived from the action and its payload, so a
 * retry after a refresh replays the stored result instead of repeating work.
 */
import type {
  AddSourceBody,
  ApiError,
  ApprovalRequest,
  ApproveBody,
  Capabilities,
  CreateExportBody,
  CreateTaskBody,
  DraftOutline,
  DraftRevisionBody,
  EvidenceFact,
  ExperienceDetail,
  ExperienceSummary,
  ExportRecord,
  MessageRecord,
  RegisterSourceBody,
  RefinementCandidate,
  RequestReviewBody,
  RequirementSupport,
  SendMessageBody,
  SourceText,
  TaskEvent,
  TaskListItem,
  TaskSnapshot,
  TaskVersion,
} from "@resumeagent/contracts";

export type ErrorCode = ApiError["error"]["code"];

export class ApiFailure extends Error {
  constructor(
    readonly code: ErrorCode | "network",
    message: string,
    readonly retryable: boolean,
    readonly status: number,
    readonly details?: Record<string, unknown>,
  ) {
    super(message);
    this.name = "ApiFailure";
  }
}

/**
 * One id per logical submit. The caller keeps it across retries of the same
 * action, so a retried write replays its stored result instead of repeating it.
 */
export function newOperationId(scope: string): string {
  const random =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : Math.random().toString(36).slice(2) + Date.now().toString(36);
  return `${scope}-${random}`;
}

/**
 * Re-establishes the page's session after a bridge restart.
 *
 * The cookie is HttpOnly and per-process: when the bridge starts again it mints
 * a new token, so an open tab holds a value the new process does not know.
 * Asking for a new cookie is a same-origin POST, and the bridge answers it
 * without requiring the old one.
 */
let renewing: Promise<boolean> | null = null;
export function renewSession(): Promise<boolean> {
  renewing ??= fetch("/api/v1/session", { method: "POST", credentials: "same-origin" })
    .then((response) => response.ok)
    .catch(() => false)
    .finally(() => {
      renewing = null;
    });
  return renewing;
}

async function request<T>(
  method: "GET" | "POST",
  path: string,
  body?: unknown,
  options: { allowMissing?: boolean; retried?: boolean } = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: body === undefined ? undefined : { "content-type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiFailure(
      "network",
      "本地 Bridge 未连接。请确认它正在运行，然后刷新页面。",
      true,
      0,
    );
  }
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = null;
  }
  if (!response.ok) {
    const failure = (parsed as ApiError | null)?.error;
    if (response.status === 401) {
      // The bridge restarted and replaced its per-process cookie. Ask for a new
      // one once, then replay this request; a second 401 means the page is
      // genuinely unauthorized and reloading is the only way forward.
      if (!options.retried && (await renewSession())) {
        return request<T>(method, path, body, { ...options, retried: true });
      }
      throw new ApiFailure(
        "unauthorized",
        "本地会话已失效。刷新页面即可重新连接。",
        false,
        401,
      );
    }
    throw new ApiFailure(
      failure?.code ?? "internal",
      failure?.message ?? `Bridge 返回了 ${response.status}，本次操作没有完成。`,
      failure?.retryable ?? response.status >= 500,
      response.status,
      failure?.details,
    );
  }
  return parsed as T;
}

export const api = {
  capabilities: () => request<Capabilities>("GET", "/api/v1/capabilities"),

  tasks: () => request<{ items: TaskListItem[] }>("GET", "/api/v1/tasks"),
  task: (taskId: string) => request<TaskSnapshot>("GET", `/api/v1/tasks/${encodeURIComponent(taskId)}`),
  createTask: (body: Omit<CreateTaskBody, "operationId">, opId = newOperationId("task")) =>
    request<TaskSnapshot>("POST", "/api/v1/tasks", { ...body, operationId: opId }),
  archiveTask: (taskId: string, archived: boolean) =>
    request<TaskSnapshot>("POST", `/api/v1/tasks/${encodeURIComponent(taskId)}/archive`, { archived }),

  messages: (taskId: string) =>
    request<{ items: MessageRecord[] }>("GET", `/api/v1/tasks/${encodeURIComponent(taskId)}/messages`),
  startTask: (taskId: string, opId = newOperationId("start")) =>
    request<{ accepted: true; messageId: string; turnId: string }>(
      "POST",
      `/api/v1/tasks/${encodeURIComponent(taskId)}/start`,
      { operationId: opId },
    ),
  sendMessage: (taskId: string, body: Omit<SendMessageBody, "operationId">, opId = newOperationId("message")) =>
    request<{ accepted: true; messageId: string; turnId: string }>(
      "POST",
      `/api/v1/tasks/${encodeURIComponent(taskId)}/messages`,
      { ...body, operationId: opId },
    ),
  interrupt: (taskId: string) =>
    request<{ interrupted: true }>("POST", `/api/v1/tasks/${encodeURIComponent(taskId)}/interrupt`),
  resume: (taskId: string) =>
    request<TaskSnapshot>("POST", `/api/v1/tasks/${encodeURIComponent(taskId)}/resume`),

  approvals: (taskId: string) =>
    request<{ items: ApprovalRequest[] }>(
      "GET",
      `/api/v1/tasks/${encodeURIComponent(taskId)}/approvals`,
    ),
  decideApproval: (
    taskId: string,
    approvalId: string,
    body: Omit<ApproveBody, "operationId">,
    opId = newOperationId("approval"),
  ) =>
    request<{ resolved: true }>(
      "POST",
      `/api/v1/tasks/${encodeURIComponent(taskId)}/approvals/${encodeURIComponent(approvalId)}`,
      { ...body, operationId: opId },
    ),

  versions: (taskId: string) =>
    request<{ items: TaskVersion[] }>("GET", `/api/v1/tasks/${encodeURIComponent(taskId)}/versions`),
  draft: (taskId: string) =>
    request<{
      version: number;
      draftId: string;
      contentSha256: string;
      language: "zh-CN" | "en";
      claims: { id: string; text: string }[];
      document: Record<string, unknown>;
    }>("GET", `/api/v1/tasks/${encodeURIComponent(taskId)}/draft`),
  outline: (taskId: string) =>
    request<DraftOutline>("GET", `/api/v1/tasks/${encodeURIComponent(taskId)}/outline`),
  reviseDraft: (taskId: string, body: Omit<DraftRevisionBody, "operationId">, opId = newOperationId("revision")) =>
    request<{ version: number; valid: boolean; errors: string[]; reviewInvalidated: true }>(
      "POST",
      `/api/v1/tasks/${encodeURIComponent(taskId)}/draft-revisions`,
      { ...body, operationId: opId },
    ),
  evidence: (taskId: string) =>
    request<{ items: EvidenceFact[] }>("GET", `/api/v1/tasks/${encodeURIComponent(taskId)}/evidence`),
  requirements: (taskId: string) =>
    request<{ items: RequirementSupport[] }>("GET", `/api/v1/tasks/${encodeURIComponent(taskId)}/requirements`),

  addSource: (taskId: string, body: Omit<AddSourceBody, "operationId">, opId = newOperationId("add-source")) =>
    request<TaskSnapshot>("POST", `/api/v1/tasks/${encodeURIComponent(taskId)}/sources`, {
      ...body,
      operationId: opId,
    }),
  sourceText: (taskId: string, sourceId: string) =>
    request<SourceText>(
      "GET",
      `/api/v1/tasks/${encodeURIComponent(taskId)}/sources/${encodeURIComponent(sourceId)}`,
    ),
  registerSource: (body: Omit<RegisterSourceBody, "operationId">, opId = newOperationId("source")) =>
    request<{ sourceId: string; label: string; sha256: string }>("POST", "/api/v1/sources", {
      ...body,
      operationId: opId,
    }),

  requestReview: (taskId: string, body: Omit<RequestReviewBody, "operationId">, opId = newOperationId("review")) =>
    request<{ accepted: true; approvalId: string }>(
      "POST",
      `/api/v1/tasks/${encodeURIComponent(taskId)}/reviews`,
      { ...body, operationId: opId },
    ),
  reviewReport: (taskId: string) =>
    request<unknown>("GET", `/api/v1/tasks/${encodeURIComponent(taskId)}/reviews/latest`),

  exports: (taskId: string) =>
    request<{ items: ExportRecord[] }>("GET", `/api/v1/tasks/${encodeURIComponent(taskId)}/exports`),
  createExport: (taskId: string, body: Omit<CreateExportBody, "operationId">, opId = newOperationId("export")) =>
    request<ExportRecord>("POST", `/api/v1/tasks/${encodeURIComponent(taskId)}/exports`, {
      ...body,
      operationId: opId,
    }),
  acceptExport: (
    taskId: string,
    exportId: string,
    body: { format: "pdf" | "docx"; checkedPages: number; fileSha256: string; confirmed: boolean },
    opId = newOperationId("acceptance"),
  ) =>
    request<ExportRecord>(
      "POST",
      `/api/v1/tasks/${encodeURIComponent(taskId)}/exports/${encodeURIComponent(exportId)}/acceptance`,
      { ...body, operationId: opId },
    ),
  exportFiles: (taskId: string, exportId: string) =>
    request<{ items: { name: string; kind: string }[] }>(
      "GET",
      `/api/v1/tasks/${encodeURIComponent(taskId)}/exports/${encodeURIComponent(exportId)}/files`,
    ),

  experiences: () => request<{ items: ExperienceSummary[] }>("GET", "/api/v1/experiences"),
  experience: (experienceId: string) =>
    request<ExperienceDetail>("GET", `/api/v1/experiences/${encodeURIComponent(experienceId)}`),

  refinements: () => request<{ items: RefinementCandidate[] }>("GET", "/api/v1/refinements"),
  refinement: (experienceId: string) =>
    request<RefinementCandidate>("GET", `/api/v1/refinements/${encodeURIComponent(experienceId)}`),
  persistRefinement: (
    experienceId: string,
    body: { authorized: boolean },
    opId = newOperationId("persist"),
  ) =>
    request<{
      persisted: true;
      experienceId: string;
      contentSha256: string;
      assetId: string;
      replaced: boolean;
      backupDir: string | null;
    }>("POST", `/api/v1/refinements/${encodeURIComponent(experienceId)}/persist`, {
      ...body,
      experienceId,
      operationId: opId,
    }),
};

/**
 * URL of one file inside an export folder.
 *
 * The bridge takes the artifact id as a single path segment, so the whole
 * `folder/file` string is encoded once. Encoding each part separately leaves
 * real slashes in the URL, which the bridge reads as an unknown route.
 */
export function exportArtifactUrl(taskId: string, artifactId: string, name: string): string {
  return `/api/v1/tasks/${encodeURIComponent(taskId)}/artifacts/${encodeURIComponent(`${artifactId}/${name}`)}`;
}

/**
 * URL of an accepted export file for delivery.
 *
 * `download=1` tells the bridge this is a delivery download rather than page
 * inspection, so it refuses any file that has no recorded acceptance.
 */
export function deliveryUrl(taskId: string, artifactId: string, name: string): string {
  return `${exportArtifactUrl(taskId, artifactId, name)}?download=1`;
}

/** URL of a task artifact, for <img> and download links. */
export function artifactUrl(taskId: string, artifactId: string): string {
  return `/api/v1/tasks/${encodeURIComponent(taskId)}/artifacts/${encodeURIComponent(artifactId)}`;
}

/**
 * Event stream.
 *
 * Tracks the last applied seq per task. On reconnect it resubscribes from those
 * cursors; when the bridge cannot replay (buffer expired, unknown cursor) the
 * caller gets `onResync` and must rebuild from the REST snapshot.
 */
export interface EventStreamHandlers {
  onEvent: (event: TaskEvent) => void;
  onResync: (taskId: string, reason: string) => void;
  onStatus: (connected: boolean) => void;
}

export class EventStream {
  private socket: WebSocket | null = null;
  private readonly cursors = new Map<string, number>();
  private readonly taskIds = new Set<string>();
  private attempt = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private stopped = false;

  constructor(private readonly handlers: EventStreamHandlers) {}

  subscribe(taskIds: string[]) {
    this.taskIds.clear();
    for (const id of taskIds) this.taskIds.add(id);
    this.sendSubscribe();
  }

  cursor(taskId: string): number {
    return this.cursors.get(taskId) ?? 0;
  }

  /**
   * Adopts the sequence of the snapshot the page just rebuilt from.
   *
   * A resync means the bridge dropped the history this client was following,
   * so the old cursor is meaningless. The snapshot carries the bus's newest
   * sequence; subscribing from it asks for nothing and is accepted, while a
   * forgotten cursor of 0 is refused as expired again — which turned one
   * resync into an endless reload loop on tasks with long histories.
   */
  adopt(taskId: string, seq: number) {
    if (seq <= this.cursor(taskId)) return;
    this.cursors.set(taskId, seq);
    if (this.taskIds.has(taskId)) this.sendSubscribe();
  }

  start() {
    this.stopped = false;
    this.connect();
  }

  stop() {
    this.stopped = true;
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    this.socket?.close();
    this.socket = null;
  }

  private connect() {
    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
    let socket: WebSocket;
    try {
      socket = new WebSocket(`${protocol}//${location.host}/api/v1/events`);
    } catch {
      this.schedule();
      return;
    }
    this.socket = socket;
    socket.onopen = () => {
      this.attempt = 0;
      this.handlers.onStatus(true);
      this.sendSubscribe();
    };
    socket.onmessage = (message) => {
      let frame: { type?: string; event?: TaskEvent };
      try {
        frame = JSON.parse(String(message.data));
      } catch {
        return;
      }
      if (frame.type !== "event" || !frame.event) return;
      const event = frame.event;
      if (event.type === "resync.required") {
        this.cursors.delete(event.taskId);
        // The handler rebuilds from a snapshot and adopts its seq. Subscribing
        // here with the forgotten cursor would be refused as expired again, so
        // the actual subscribe waits for that snapshot.
        this.handlers.onResync(event.taskId, event.reason);
        return;
      }
      const known = this.cursors.get(event.taskId) ?? 0;
      if (event.seq <= known) return;
      this.cursors.set(event.taskId, event.seq);
      this.handlers.onEvent(event);
    };
    socket.onclose = () => {
      if (this.socket !== socket) return;
      this.socket = null;
      this.handlers.onStatus(false);
      this.schedule();
    };
    socket.onerror = () => socket.close();
  }

  private schedule() {
    if (this.stopped) return;
    this.attempt += 1;
    const delay = Math.min(15_000, 500 * 2 ** Math.min(this.attempt, 5));
    this.timer = setTimeout(() => {
      // A reconnect after a bridge restart needs this process's cookie first;
      // otherwise every retry is rejected and the page never comes back.
      void renewSession().then(() => this.connect());
    }, delay);
  }

  private sendSubscribe() {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) return;
    const cursors: Record<string, number> = {};
    for (const taskId of this.taskIds) cursors[taskId] = this.cursors.get(taskId) ?? 0;
    this.socket.send(JSON.stringify({ type: "subscribe", taskIds: [...this.taskIds], cursors }));
  }
}
