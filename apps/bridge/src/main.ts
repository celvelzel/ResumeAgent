/**
 * Bridge entry point.
 *
 * Starts the Codex app-server child, the task store, the event bus and the
 * loopback HTTP/WS server, then prints the local URL. Shutdown closes the child
 * process so no orphan `codex` remains after the bridge exits.
 */
import { loadConfig } from './config.js';
import { Logger } from './logger.js';
import { Security } from './security.js';
import { TaskStore } from './workspace/store.js';
import { WorkspaceLayout } from './workspace/paths.js';
import { RunReader } from './workspace/run.js';
import { PythonRunner } from './python.js';
import { EventBus } from './events.js';
import { CodexRpcClient } from './codex/rpc.js';
import { RuntimeSession } from './codex/session.js';
import { CapabilityProbe } from './capabilities.js';
import { ExperienceLibrary } from './experiences.js';
import { RefinementLibrary } from './refinements.js';
import { TaskService } from './service.js';
import { startServer, type RunningServer } from './server.js';

const VERSION = '0.1.0';

async function main(): Promise<void> {
  const config = loadConfig();
  const logger = new Logger(config.debug);

  const layout = new WorkspaceLayout(config);
  const store = new TaskStore(layout, logger);
  const python = new PythonRunner(config, logger);
  const runs = new RunReader(python, logger);
  const experiences = new ExperienceLibrary(layout, python, logger);
  const refinements = new RefinementLibrary(layout, python, logger);
  const bus = new EventBus(config.eventBufferLimit, logger);
  const security = new Security(config.sessionCookie);

  const client = new CodexRpcClient({
    binary: config.codexBinary,
    cwd: config.repoRoot,
    logger,
    timeoutMs: config.rpcTimeoutMs,
  });
  const capabilities = new CapabilityProbe(config, python, logger);

  let session: RuntimeSession | null = null;
  let runtimeClient: CodexRpcClient | null = null;

  const service = new TaskService({
    config,
    layout,
    store,
    bus,
    python,
    runs,
    experiences,
    capabilities,
    logger,
    runtime: () => ({ client: runtimeClient, session }),
  });

  // The runtime is started before the server so the first capability probe can
  // answer, but a failure here leaves the page usable with a clear reason.
  try {
    await client.start({ name: 'resumeagent-bridge', title: 'ResumeAgent Bridge', version: VERSION });
    runtimeClient = client;
    session = new RuntimeSession(config, client, store, bus, logger, {
      onTurnStarted: (taskId) => {
        bus.publishStage(taskId, 'draft', 'IN_PROGRESS', 'running', null);
      },
      // The session already records the task status when a turn settles; this
      // hook only mirrors the stage so the page can refresh its snapshot.
      onTurnFinished: (taskId) => {
        bus.publishStage(taskId, 'draft', 'IN_PROGRESS', 'draft', null);
      },
      taskForThread: async (threadId) => {
        const tasks = await store.list();
        const match = tasks.find((task) => task.runtime.threadId === threadId);
        return match?.taskId ?? null;
      },
    });
    client.on('exit', () => {
      runtimeClient = null;
      session = null;
    });
  } catch (error) {
    logger.error('runtime.start_failed', { reason: (error as Error).message.slice(0, 200) });
    runtimeClient = null;
    session = null;
  }

  let running: RunningServer;
  try {
    running = await startServer({
      config,
      logger,
      security,
      bus,
      service,
      capabilities,
      experiences,
      refinements,
    });
  } catch (error) {
    logger.error('server.start_failed', { reason: (error as Error).message.slice(0, 200) });
    await client.stop();
    process.exitCode = 1;
    return;
  }

  // Warm the capability report so the first page load is instant.
  void capabilities.probe(runtimeClient).catch(() => undefined);

  process.stdout.write(`ResumeAgent bridge listening on ${running.origin}\n`);

  let stopping = false;
  const shutdown = async (signal: string): Promise<void> => {
    if (stopping) return;
    stopping = true;
    logger.info('bridge.stopping', { signal });
    await running.close().catch(() => undefined);
    await client.stop().catch(() => undefined);
    process.exit(0);
  };
  process.on('SIGINT', () => void shutdown('SIGINT'));
  process.on('SIGTERM', () => void shutdown('SIGTERM'));
  process.on('uncaughtException', (error) => {
    logger.error('bridge.uncaught', { reason: error.message.slice(0, 200) });
  });
  process.on('unhandledRejection', (reason) => {
    logger.error('bridge.unhandled_rejection', {
      reason: String(reason instanceof Error ? reason.message : reason).slice(0, 200),
    });
  });
}

void main();
