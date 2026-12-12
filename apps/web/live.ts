/**
 * Live task state.
 *
 * The snapshot is the authority; the event stream only nudges it. Every event
 * that can change what the page shows marks the relevant slice stale, and a
 * coalesced reload fetches it again. That keeps the page correct when events are
 * dropped, replayed or arrive out of order, without trusting deltas for state.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type {
  ApprovalRequest,
  Capabilities,
  DraftOutline,
  EvidenceFact,
  ExportRecord,
  MessageRecord,
  RequirementSupport,
  TaskEvent,
  TaskListItem,
  TaskSnapshot,
  TaskVersion,
} from "@resumeagent/contracts";
import { api, ApiFailure, EventStream } from "./api";

export interface LiveState {
  ready: boolean;
  offline: boolean;
  error: ApiFailure | null;
  capabilities: Capabilities | null;
  tasks: TaskListItem[];
  task: TaskSnapshot | null;
  messages: MessageRecord[];
  versions: TaskVersion[];
  outline: DraftOutline | null;
  evidence: EvidenceFact[];
  requirements: RequirementSupport[];
  exports: ExportRecord[];
  /** Runtime requests the task is blocked on until the user answers. */
  approvals: ApprovalRequest[];
  streamConnected: boolean;
  /** Event seqs already applied, so the page can show a gap warning if needed. */
  lastEventAt: string | null;
}

const EMPTY: LiveState = {
  ready: false,
  offline: false,
  error: null,
  capabilities: null,
  tasks: [],
  task: null,
  messages: [],
  versions: [],
  outline: null,
  evidence: [],
  requirements: [],
  exports: [],
  approvals: [],
  streamConnected: false,
  lastEventAt: null,
};

export interface LiveController extends LiveState {
  select: (taskId: string | null) => void;
  reload: () => Promise<void>;
  reloadTask: (taskId?: string) => Promise<void>;
  reloadMessages: (taskId?: string) => Promise<void>;
  reloadDraft: (taskId?: string) => Promise<void>;
  reloadApprovals: (taskId?: string) => Promise<void>;
  refresh: () => Promise<void>;
}

export function useLive(initialTaskId: string | null): LiveController {
  const [state, setState] = useState<LiveState>(EMPTY);
  /** Latest state, for callbacks that must not re-subscribe when it changes. */
  const stateRef = useRef<LiveState>(EMPTY);
  stateRef.current = state;
  const [selected, setSelected] = useState<string | null>(initialTaskId);
  const selectedRef = useRef<string | null>(initialTaskId);
  const streamRef = useRef<EventStream | null>(null);
  const timers = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
  /** Tasks already reconciled against the runtime in this page visit. */
  const reconciled = useRef<Set<string>>(new Set());
  /** Tasks with a resync-driven snapshot load already in flight. */
  const resyncing = useRef<Set<string>>(new Set());
  /**
   * One snapshot load per task at a time. The mount, the auto-selection and the
   * socket's first open can all ask for the same task within a few hundred
   * milliseconds; sharing the request keeps that to one round trip and one
   * render. A settled entry is removed, so a later ask fetches again.
   */
  const pending = useRef<Map<string, Promise<void>>>(new Map());
  const everConnected = useRef(false);
  const mounted = useRef(true);

  const patch = useCallback((next: Partial<LiveState>) => {
    if (!mounted.current) return;
    setState((current) => ({ ...current, ...next }));
  }, []);

  const loadCapabilities = useCallback(async () => {
    try {
      patch({ capabilities: await api.capabilities() });
    } catch (error) {
      if (error instanceof ApiFailure) patch({ error });
    }
  }, [patch]);

  const loadTasks = useCallback(async () => {
    try {
      const { items } = await api.tasks();
      patch({ tasks: items });
    } catch (error) {
      if (error instanceof ApiFailure) patch({ error });
    }
  }, [patch]);

  const fetchTask = useCallback(
    async (taskId: string) => {
      try {
        let task = await api.task(taskId);
        // The snapshot is the authority for this task's events too: its seq is
        // the newest the bridge has, so adopting it makes the resubscribe after
        // a `resync.required` ask for nothing, instead of asking for history the
        // bridge has already dropped and being sent back to resync forever.
        streamRef.current?.adopt(taskId, task.lastSeq);
        if (selectedRef.current !== taskId) return;
        // Closing the page mid-turn, or a bridge restart, can leave the task
        // marked as running when nothing is. `resume` reconciles that against
        // the runtime and returns the settled snapshot, so reopening the page
        // continues from the truth instead of a stale spinner or a recovery
        // screen for work that already finished. It runs once per visit: an
        // event-driven reload of a healthy live turn must not re-trigger it.
        if ((task.status === "running" || task.status === "recoverable") && !reconciled.current.has(taskId)) {
          reconciled.current.add(taskId);
          task = await api.resume(taskId).catch(() => task);
          // Reconciling emits a resync of its own; the settled snapshot's seq
          // covers it, so the page does not have to follow it with another one.
          streamRef.current?.adopt(taskId, task.lastSeq);
          if (selectedRef.current !== taskId) return;
        }
        const [versions, outline, evidence, requirements, exports, messages, approvals] = await Promise.all([
          api.versions(taskId).then((value) => value.items).catch(() => []),
          api.outline(taskId).catch(() => null),
          api.evidence(taskId).then((value) => value.items).catch(() => []),
          api.requirements(taskId).then((value) => value.items).catch(() => []),
          api.exports(taskId).then((value) => value.items).catch(() => []),
          api.messages(taskId).then((value) => value.items).catch(() => []),
          api.approvals(taskId).then((value) => value.items).catch(() => []),
        ]);
        if (selectedRef.current !== taskId) return;
        patch({ task, versions, outline, evidence, requirements, exports, messages, approvals, error: null });
      } catch (error) {
        if (error instanceof ApiFailure) {
          patch({ error, task: null, offline: error.code === "network" });
        }
      }
    },
    [patch],
  );

  const loadTask = useCallback(
    (taskId: string): Promise<void> => {
      const inFlight = pending.current.get(taskId);
      if (inFlight) return inFlight;
      const run = fetchTask(taskId).finally(() => pending.current.delete(taskId));
      pending.current.set(taskId, run);
      return run;
    },
    [fetchTask],
  );

  const loadMessages = useCallback(
    async (taskId: string) => {
      try {
        const { items } = await api.messages(taskId);
        if (selectedRef.current === taskId) patch({ messages: items });
      } catch {
        /* the snapshot reload will report the failure */
      }
    },
    [patch],
  );

  const loadApprovals = useCallback(
    async (taskId: string) => {
      try {
        const { items } = await api.approvals(taskId);
        if (selectedRef.current === taskId) patch({ approvals: items });
      } catch {
        /* an approval that cannot be listed is still shown from the snapshot */
      }
    },
    [patch],
  );

  const loadDraft = useCallback(
    async (taskId: string) => {
      try {
        const [versions, outline] = await Promise.all([
          api.versions(taskId).then((value) => value.items).catch(() => []),
          api.outline(taskId).catch(() => null),
        ]);
        if (selectedRef.current === taskId) patch({ versions, outline });
      } catch {
        /* snapshot reload covers it */
      }
    },
    [patch],
  );

  const reload = useCallback(async () => {
    patch({ offline: false, error: null });
    // A reload is the page coming back: after a reconnect the bridge may have
    // restarted, so every task is reconciled with the runtime again.
    reconciled.current.clear();
    await Promise.all([loadCapabilities(), loadTasks()]);
    if (selectedRef.current) await loadTask(selectedRef.current);
    patch({ ready: true });
  }, [loadCapabilities, loadTasks, loadTask, patch]);

  /** Coalesces event bursts: one reload per slice per 250 ms. */
  const later = useCallback((key: string, run: () => void, delay = 250) => {
    const existing = timers.current[key];
    if (existing) clearTimeout(existing);
    timers.current[key] = setTimeout(() => {
      delete timers.current[key];
      run();
    }, delay);
  }, []);

  useEffect(() => {
    mounted.current = true;
    const stream = new EventStream({
      onEvent: (event: TaskEvent) => {
        patch({ lastEventAt: event.at, offline: false });
        const taskId = selectedRef.current;
        // Events for a task the page is not showing must not refetch the shown one.
        if (!taskId || event.taskId !== taskId) return;
        if (event.type === "message.delta" || event.type === "message.completed") {
          if (taskId) later("messages", () => void loadMessages(taskId));
          if (event.type === "message.completed") later("task", () => void (taskId && loadTask(taskId)), 600);
          return;
        }
        if (event.type === "turn.updated") {
          if (taskId) later("task", () => void (taskId && loadTask(taskId)), 400);
          return;
        }
        if (event.type === "approval.requested" || event.type === "approval.resolved") {
          if (taskId) later("approvals", () => void (taskId && loadApprovals(taskId)));
          if (taskId) later("task", () => void (taskId && loadTask(taskId)));
          return;
        }
        if (event.type === "artifact.available") {
          if (event.kind === "export") later("exports", () => void (taskId && loadTask(taskId)));
          else if (taskId) later("draft", () => void loadDraft(taskId));
          if (taskId) later("task", () => void (taskId && loadTask(taskId)), 400);
          return;
        }
        if (event.type === "stage.updated") {
          if (taskId) later("task", () => void (taskId && loadTask(taskId)), 400);
        }
      },
      onResync: (taskId, reason) => {
        // The bridge could not replay; rebuild the page from the snapshot.
        patch({ lastEventAt: new Date().toISOString() });
        if (selectedRef.current !== taskId) return;
        // Resyncs can arrive in a burst while the snapshot for the first one is
        // still on the way. One rebuild answers all of them: a second request
        // only repeats work the first one is already doing.
        if (resyncing.current.has(taskId)) return;
        resyncing.current.add(taskId);
        void loadTask(taskId).finally(() => resyncing.current.delete(taskId));
        void reason;
      },
      onStatus: (connected) => {
        const was = stateRef.current.streamConnected;
        patch({ streamConnected: connected });
        // Coming back after a bridge restart: the socket reconnected, so rebuild
        // what this page shows from the snapshot instead of trusting stale state.
        // `reload` also re-selects the shown task. The first open is not a
        // reconnect — the mount already loaded everything — so it must not
        // repeat that work.
        if (connected && was && everConnected.current) void reload();
        if (connected) everConnected.current = true;
      },
    });
    streamRef.current = stream;
    stream.start();
    if (selectedRef.current) stream.subscribe([selectedRef.current]);
    void reload();

    const onOnline = () => void reload();
    window.addEventListener("online", onOnline);
    return () => {
      mounted.current = false;
      window.removeEventListener("online", onOnline);
      for (const timer of Object.values(timers.current)) clearTimeout(timer);
      timers.current = {};
      stream.stop();
      streamRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const select = useCallback(
    (taskId: string | null) => {
      if (selectedRef.current === taskId) {
        if (taskId) void loadTask(taskId);
        return;
      }
      selectedRef.current = taskId;
      setSelected(taskId);
      patch({
        task: null,
        messages: [],
        versions: [],
        outline: null,
        evidence: [],
        requirements: [],
        exports: [],
        approvals: [],
      });
      streamRef.current?.subscribe(taskId ? [taskId] : []);
      if (taskId) void loadTask(taskId);
    },
    [loadTask, patch],
  );

  const reloadTask = useCallback(
    async (taskId?: string) => {
      const target = taskId ?? selectedRef.current;
      if (target) await loadTask(target);
    },
    [loadTask],
  );

  const reloadMessages = useCallback(
    async (taskId?: string) => {
      const target = taskId ?? selectedRef.current;
      if (target) await loadMessages(target);
    },
    [loadMessages],
  );

  const reloadDraft = useCallback(
    async (taskId?: string) => {
      const target = taskId ?? selectedRef.current;
      if (target) await loadDraft(target);
    },
    [loadDraft],
  );

  const reloadApprovals = useCallback(
    async (taskId?: string) => {
      const target = taskId ?? selectedRef.current;
      if (target) await loadApprovals(target);
    },
    [loadApprovals],
  );

  const refresh = useCallback(async () => {
    await Promise.all([loadCapabilities(), loadTasks()]);
    if (selectedRef.current) await loadTask(selectedRef.current);
  }, [loadCapabilities, loadTasks, loadTask]);

  return useMemo(
    () => ({
      ...state,
      select,
      reload,
      reloadTask,
      reloadMessages,
      reloadDraft,
      reloadApprovals,
      refresh,
    }),
    [state, select, reload, reloadTask, reloadMessages, reloadDraft, reloadApprovals, refresh],
  );
}
