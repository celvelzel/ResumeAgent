/**
 * Live workspace.
 *
 * Same layout and visual language as the prototype, but every value comes from
 * the bridge. Pages are driven by the task snapshot: the stage decides what the
 * main action is, and anything the bridge blocks is shown with its reason
 * instead of being silently disabled.
 */
import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Archive,
  ArrowRight,
  BookOpen,
  BriefcaseBusiness,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Clock3,
  Download,
  Ellipsis,
  FilePenLine,
  FileText,
  History,
  LayoutDashboard,
  Layers,
  Menu,
  PanelLeft,
  Plus,
  Printer,
  RefreshCw,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  WifiOff,
  X,
} from "lucide-react";
import type {
  DraftOutline,
  EvidenceFact,
  ExperienceSummary,
  ExportRecord,
  MessageRecord,
  RefinementCandidate,
  RequirementSupport,
  TaskListItem,
  TaskSnapshot,
  TaskVersion,
} from "@resumeagent/contracts";
import { api, ApiFailure } from "./api";
import { useLive } from "./live";
import {
  ApprovalPanel,
  Brand,
  Chat,
  ExportCard,
  Modal,
  NextStep,
  Notice,
  STAGE_LABELS,
  STATUS_LABELS,
  StatusPill,
  capabilityText,
  errorText,
  factStatusText,
  requirementKindText,
  useOperation,
} from "./ui";
import { Flight } from "./Flight";

const pages = ["工作台", "经历库", "岗位定制", "简历编辑", "审查中心", "导出中心"];
const icons = [LayoutDashboard, Layers, BriefcaseBusiness, FilePenLine, ShieldCheck, Download];

const EMPTY_OUTLINE: DraftOutline = {
  language: "zh-CN",
  name: null,
  subtitle: null,
  contacts: [],
  sections: [],
};

export function LiveApp() {
  const live = useLive(null);
  const [page, setPage] = useState(0);
  const [modal, setModal] = useState("");
  const [tab, setTab] = useState(0);
  const [query, setQuery] = useState("");
  const [drawer, setDrawer] = useState(false);
  const [fold, setFold] = useState(false);
  const [menu, setMenu] = useState<string | null>(null);
  const [selectedClaim, setSelectedClaim] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);
  const autoSelected = useRef(false);
  /**
   * A page that holds unsaved input registers a guard here. Navigation asks it
   * first, so leaving a half-edited draft is a decision, not an accident.
   */
  const unsavedGuard = useRef<(() => boolean) | null>(null);

  const task = live.task;
  const tasks = live.tasks;

  useEffect(() => {
    // Select a task once on first load; later selections are always explicit.
    if (autoSelected.current || !live.ready || !live.tasks.length) return;
    autoSelected.current = true;
    if (!live.task) {
      const first = live.tasks.find((item) => !item.archived) ?? live.tasks[0]!;
      live.select(first.taskId);
    }
  }, [live.ready, live.tasks, live.task, live]);

  useEffect(() => {
    if (!task) return;
    // Keep the page on a view the task can actually show.
    if (page >= 1 && task.stage === "evidence" && task.status === "draft" && page > 2) setPage(1);
  }, [task, page]);

  const wasConnected = useRef(live.streamConnected);
  useEffect(() => {
    // An action that failed because the bridge was down leaves its error on the
    // page. Once the socket is back, the page has been rebuilt from the snapshot,
    // so that message describes a past state: drop it rather than let a working
    // page keep saying it is unreachable.
    if (live.streamConnected && !wasConnected.current) setPageError(null);
    wasConnected.current = live.streamConnected;
  }, [live.streamConnected]);

  function navigate(index: number, taskId?: string) {
    if (index !== page && unsavedGuard.current && !unsavedGuard.current()) return;
    setPage(index);
    setModal("");
    setDrawer(false);
    setMenu(null);
    setPageError(null);
    if (taskId && taskId !== task?.taskId) live.select(taskId);
    window.scrollTo(0, 0);
  }

  function popup(name: string) {
    setQuery("");
    setMenu(null);
    setModal(name);
  }

  useEffect(() => {
    function key(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key === "k") {
        event.preventDefault();
        popup("搜索任务");
      }
      if (event.key === "Escape") {
        setDrawer(false);
        setMenu(null);
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);

  async function run(scope: string, action: () => Promise<unknown>) {
    setBusy(scope);
    setPageError(null);
    try {
      await action();
      await live.refresh();
    } catch (error) {
      setPageError(errorText(error));
    } finally {
      setBusy(null);
    }
  }

  const active = tasks.filter((item) => !item.archived);
  const shown = tasks.filter((item) => tab === 0 || item.archived === (tab === 2));
  const outline = live.outline ?? EMPTY_OUTLINE;

  return (
    <div
      className={"app " + (fold ? "fold " : "") + (drawer ? "open" : "")}
      onClick={() => setMenu(null)}
    >
      {drawer && <button className="scrim" onClick={() => setDrawer(false)} aria-label="关闭导航" />}
      <aside>
        <div className="logo">
          <svg viewBox="0 0 36 36" aria-hidden="true">
            <path fill="#739aff" d="M1 13L35 2 13 34 10 20Z" />
            <path fill="white" d="M1 13L35 2 10 20ZM13 22L35 2 26 32Z" />
          </svg>
          ResumeAgent
        </div>
        <nav>
          {pages.map((label, index) => {
            const Icon = icons[index]!;
            return (
              <button
                key={label}
                aria-current={page === index ? "page" : undefined}
                onClick={() => navigate(index)}
              >
                <Icon />
                {label}
              </button>
            );
          })}
        </nav>
        <div className="recent">
          <div className="row">
            最近任务
            <History />
          </div>
          {active.slice(0, 3).map((item) => (
            <button key={item.taskId} onClick={() => navigate(stagePage(item.stage), item.taskId)}>
              <span className={"dot b" + hashOf(item.taskId)} />
              {item.company ?? item.title} · {item.title}
            </button>
          ))}
          {!active.length && <small>还没有任务</small>}
        </div>
        <button className="profile" onClick={() => popup("连接状态")}>
          <span>本</span>
          <div>
            本地工作区<small>{live.streamConnected ? "已连接 Bridge" : "Bridge 未连接"}</small>
          </div>
          <Settings2 />
        </button>
      </aside>

      <main>
        <header>
          <button className="desktop" aria-label="切换侧栏" onClick={() => setFold(!fold)}>
            <PanelLeft />
          </button>
          <button className="mobile" aria-label="打开导航" onClick={() => setDrawer(true)}>
            <Menu />
          </button>
          <span className="crumb">个人工作区</span>
          <ChevronRight className="crumb" />
          <strong>{pages[page]}</strong>
          <div className="spacer" />
          <button aria-label="搜索任务" className="search" onClick={() => popup("搜索任务")}>
            <Search />
            搜索任务 <kbd>Ctrl K</kbd>
          </button>
          {live.streamConnected ? (
            <button className="demo" onClick={() => popup("连接状态")}>
              <ShieldCheck />
              本地 Bridge
            </button>
          ) : (
            <button className="demo" onClick={() => popup("连接状态")}>
              <WifiOff />
              连接中断
            </button>
          )}
        </header>

        <div className="wrap">
          {!live.ready ? (
            <Loading />
          ) : live.error && !task ? (
            <Notice
              tone="error"
              title="无法读取任务"
              action={
                <button className="primary" onClick={() => void live.reload()}>
                  <RefreshCw />
                  重试
                </button>
              }
            >
              {live.error.message}
            </Notice>
          ) : page === 0 ? (
            <Dashboard
              tasks={tasks}
              shown={shown}
              tab={tab}
              setTab={setTab}
              task={task}
              outline={outline}
              onOpen={(taskId) =>
                // "继续预览" names the next step; land on the page that owns the
                // task's current stage instead of leaving the person on the dashboard.
                navigate(stagePage(tasks.find((item) => item.taskId === taskId)?.stage ?? "evidence"), taskId)
              }
              onNew={() => popup("新建任务")}
              onArchive={(item) =>
                void run("archive", () => api.archiveTask(item.taskId, !item.archived))
              }
              menu={menu}
              setMenu={setMenu}
            />
          ) : !task ? (
            <EmptyTask onCreate={() => popup("新建任务")} />
          ) : (
            <>
              <div className="row heading">
                <div>
                  <h1>{pages[page]}</h1>
                  <button className="switch" onClick={() => popup("搜索任务")}>
                    {task.company ?? task.title} · {task.title}　V{task.version}
                    <ChevronDown />
                  </button>
                </div>
                <PageAction
                  page={page}
                  task={task}
                  busy={busy}
                  live={live}
                  onRun={run}
                  onPopup={popup}
                  onNavigate={navigate}
                />
              </div>
              {pageError && <Notice tone="error">{pageError}</Notice>}
              {live.approvals.map((request) => (
                <ApprovalPanel
                  key={request.approvalId}
                  taskId={task.taskId}
                  request={request}
                  onAnswered={async () => {
                    await live.reloadApprovals();
                    await live.reloadTask();
                  }}
                />
              ))}
              {task.status === "running" && (
                <div className="runningBar">
                  <span>助手正在处理本轮，完成后这一页会自动更新。</span>
                  <button
                    disabled={busy === "interrupt"}
                    onClick={() => void run("interrupt", () => api.interrupt(task.taskId))}
                  >
                    {busy === "interrupt" ? "停止中" : "停止本轮"}
                  </button>
                </div>
              )}
              {task.waiting && !live.approvals.length && (
                <Notice tone="warn" title={waitingTitle(task)}>
                  {task.waiting.message}
                </Notice>
              )}
              {page === 1 && (
                <LibraryPage
                  task={task}
                  outline={outline}
                  evidence={live.evidence}
                  onAdd={() => popup("添加经历")}
                />
              )}
              {page === 2 && (
                <JobPage
                  task={task}
                  requirements={live.requirements}
                  onEdit={() => popup("编辑职位描述")}
                />
              )}
              {page === 3 && (
                <EditorPage
                  task={task}
                  outline={outline}
                  evidence={live.evidence}
                  messages={live.messages}
                  capabilities={live.capabilities}
                  selectedClaim={selectedClaim}
                  setSelectedClaim={setSelectedClaim}
                  live={live}
                  onRun={run}
                  guardRef={unsavedGuard}
                />
              )}
              {page === 4 && (
                <ReviewPage
                  task={task}
                  busy={busy}
                  live={live}
                  onRun={run}
                  onEdit={() => navigate(3)}
                />
              )}
              {page === 5 && (
                <ExportPage task={task} busy={busy} live={live} onRun={run} />
              )}
            </>
          )}
        </div>
      </main>

      {modal && (
        <Modal title={modal} close={() => setModal("")}>
          <Modals
            name={modal}
            tasks={tasks}
            query={query}
            setQuery={setQuery}
            task={task}
            capabilities={live.capabilities}
            onClose={() => setModal("")}
            onOpen={(taskId) => navigate(stagePage(tasks.find((item) => item.taskId === taskId)?.stage ?? "evidence"), taskId)}
            onCreated={(taskId) => {
              void live.reload().then(() => live.select(taskId));
              navigate(1, taskId);
            }}
            onChanged={async () => {
              await live.refresh();
            }}
            onReload={() => void live.reload()}
          />
        </Modal>
      )}
    </div>
  );
}

function stagePage(stage: TaskSnapshot["stage"]): number {
  switch (stage) {
    case "evidence":
    case "discovery":
      return 1;
    case "draft":
    case "quality":
      return 3;
    case "review":
      return 4;
    case "presentation":
    case "persist":
      return 5;
    default:
      return 0;
  }
}

function hashOf(value: string): number {
  let hash = 0;
  for (let index = 0; index < value.length; index += 1) hash = (hash * 31 + value.charCodeAt(index)) % 6;
  return hash;
}

/**
 * The same binding the bridge enforces before it renders a final export:
 * verdict, version and content hash must all match. One definition, so the
 * printed watermark and the export page cannot disagree about "reviewed".
 */
function contentReviewed(task: TaskSnapshot, versions: TaskVersion[]): boolean {
  const current = versions.find((version) => version.version === task.version) ?? null;
  return (
    task.review.verdict === "PASS" &&
    task.review.version === task.version &&
    !task.review.stale &&
    (!current || task.review.contentSha256 === current.contentSha256)
  );
}

function waitingTitle(task: TaskSnapshot): string {
  switch (task.waiting?.kind) {
    case "approval":
      return "需要你的确认";
    case "fact_confirmation":
      return "需要补充事实";
    case "review_authorization":
      return "需要审查授权";
    case "export_acceptance":
      return "需要页面验收";
    case "recovery":
      return "结果待核对";
    default:
      return "需要处理";
  }
}

function Loading() {
  return (
    <div className="box" role="status">
      <p>正在连接本地 Bridge…</p>
    </div>
  );
}

function EmptyTask({ onCreate }: { onCreate: () => void }) {
  return (
    <section className="box">
      <h2>还没有任务</h2>
      <p>新建一个任务，登记只读的原始资料，再开始整理。</p>
      <button className="primary" onClick={onCreate}>
        <Plus />
        新建任务
      </button>
    </section>
  );
}

function Dashboard({
  tasks,
  shown,
  tab,
  setTab,
  task,
  outline,
  onOpen,
  onNew,
  onArchive,
  menu,
  setMenu,
}: {
  tasks: TaskListItem[];
  shown: TaskListItem[];
  tab: number;
  setTab: (value: number) => void;
  task: TaskSnapshot | null;
  outline: DraftOutline;
  onOpen: (taskId: string) => void;
  onNew: () => void;
  onArchive: (item: TaskListItem) => void;
  menu: string | null;
  setMenu: (value: string | null) => void;
}) {
  const active = tasks.filter((item) => !item.archived);
  // Archiving asks once per row; opening the menu again starts over.
  const [confirming, setConfirming] = useState<string | null>(null);
  useEffect(() => setConfirming(null), [menu]);
  return (
    <>
      <div className="row heading">
        <h1>工作台</h1>
        <button className="primary" onClick={onNew}>
          <Plus />
          新建任务
        </button>
      </div>
      <section className="hero">
        <Flight />
        <div className="heroText">
          {task ? (
            <>
              <div className="cluster">
                <h2>{task.title}</h2>
                <StatusPill status={task.status} />
              </div>
              <p>
                {task.company ?? "未填写公司"}　/　简历 V{task.version}
              </p>
              <p>{heroHint(task)}</p>
              <button className="primary" onClick={() => onOpen(task.taskId)}>
                继续{["", "整理", "匹配", "编辑", "审查", "预览", "保存"][
                  Math.max(0, ["evidence", "discovery", "draft", "quality", "review", "presentation", "persist"].indexOf(task.stage))
                ]}
                <ArrowRight />
              </button>
            </>
          ) : (
            <>
              <div className="cluster">
                <h2>从一份原始资料开始</h2>
              </div>
              <p>登记简历、项目笔记或职位描述。原始文件保持只读。</p>
              <p>整理经历 → 匹配岗位 → 编辑草稿 → 独立审查 → 逐页验收。</p>
              <button className="primary" onClick={onNew}>
                <Plus />
                新建任务
              </button>
            </>
          )}
        </div>
      </section>
      {outline.sections.length > 0 && (
        <p className="hint">
          当前草稿包含 {outline.sections.length} 个板块，共{" "}
          {outline.sections.reduce((total, section) => total + section.entries.length, 0)} 条经历。
        </p>
      )}
      <div className="row listTitle">
        <h2>我的任务</h2>
        <div className="tabs">
          {["全部", "进行中", "已归档"].map((label, index) => (
            <button key={label} aria-pressed={tab === index} onClick={() => setTab(index)}>
              {label}
            </button>
          ))}
        </div>
      </div>
      <section className="table" role="table" aria-label="我的任务" aria-rowcount={shown.length + 1}>
        <div className="tr th" role="row">
          <span role="columnheader">任务名称</span>
          <span role="columnheader">当前阶段</span>
          <span role="columnheader">版本</span>
          <span role="columnheader">最近更新</span>
          <span role="columnheader" aria-label="操作" />
        </div>
        {shown.map((item) => (
          <div className="tr" role="row" key={item.taskId}>
            <span role="cell">
              <button className="name" onClick={() => onOpen(item.taskId)}>
                <Brand id={hashOf(item.taskId)} />
                <span>
                  {item.title}
                  <small>{item.company ?? "未填写公司"}</small>
                  {/* A phone drops the version and updated columns to keep the
                      row legible; the same two facts ride under the title
                      instead of disappearing. */}
                  <small className="compactMeta">
                    V{item.version} · {relativeTime(item.updatedAt)}
                  </small>
                </span>
              </button>
            </span>
            <span role="cell" className={"stage s" + statusClass(item.status)}>
              <i />
              {item.archived ? "已归档" : STAGE_LABELS[item.stage]}
            </span>
            <span role="cell">V{item.version}</span>
            <span role="cell">{relativeTime(item.updatedAt)}</span>
            <span role="cell">
              <button
                className="rowMenu"
                aria-label={item.title + "操作"}
                aria-expanded={menu === item.taskId}
                onClick={(event) => {
                  event.stopPropagation();
                  setMenu(menu === item.taskId ? null : item.taskId);
                }}
              >
                <Ellipsis />
              </button>
            </span>
            {menu === item.taskId && (
              <div className="popover">
                <button onClick={() => onOpen(item.taskId)}>
                  <FileText />
                  打开任务
                </button>
                {/* Archiving hides a task from the working list, so it asks
                    once. Restoring is harmless and does not. */}
                {item.archived || confirming !== item.taskId ? (
                  <button
                    onClick={() => {
                      if (item.archived) onArchive(item);
                      else setConfirming(item.taskId);
                    }}
                  >
                    <Archive />
                    {item.archived ? "恢复任务" : "归档任务"}
                  </button>
                ) : (
                  <>
                    <button
                      onClick={() => {
                        setConfirming(null);
                        onArchive(item);
                      }}
                    >
                      <Archive />
                      确认归档
                    </button>
                    <button onClick={() => setConfirming(null)}>取消</button>
                  </>
                )}
              </div>
            )}
          </div>
        ))}
        {!shown.length && <p className="empty">这里还没有任务</p>}
      </section>
      <p className="hint">
        共 {active.length} 个进行中的任务。数据保存在本机工作区，刷新页面不会丢失。
      </p>
    </>
  );
}

function statusClass(status: TaskListItem["status"]): number {
  switch (status) {
    case "running":
      return 3;
    case "waiting_user":
      return 4;
    case "needs_revalidation":
      return 2;
    case "completed":
      return 1;
    default:
      return 0;
  }
}

function heroHint(task: TaskSnapshot): string {
  if (task.waiting) return task.waiting.message;
  switch (task.status) {
    case "running":
      return "助手正在处理，可以在对话中补充说明。";
    case "completed":
      return "内容审查已通过。导出中心可逐页验收并下载。";
    case "needs_revalidation":
      return "内容已变化，需要重新校验或审查。";
    case "recoverable":
      return "上一轮没有正常结束，可先核对对话再继续。";
    default:
      return `当前阶段：${STAGE_LABELS[task.stage]}。`;
  }
}

function relativeTime(value: string): string {
  const then = new Date(value).getTime();
  if (!Number.isFinite(then)) return "";
  const seconds = Math.round((Date.now() - then) / 1000);
  if (seconds < 60) return "刚刚";
  if (seconds < 3600) return `${Math.floor(seconds / 60)} 分钟前`;
  if (seconds < 86_400) return `${Math.floor(seconds / 3600)} 小时前`;
  return new Date(value).toLocaleDateString();
}

function PageAction({
  page,
  task,
  busy,
  live,
  onRun,
  onPopup,
  onNavigate,
}: {
  page: number;
  task: TaskSnapshot;
  busy: string | null;
  live: ReturnType<typeof useLive>;
  onRun: (scope: string, action: () => Promise<unknown>) => Promise<void>;
  onPopup: (name: string) => void;
  onNavigate: (index: number) => void;
}) {
  if (page === 1) {
    return (
      <div className="cluster">
        <button onClick={() => onPopup("添加经历")}>
          <Plus />
          添加资料
        </button>
        {!hasStarted(task) ? (
          <button
            className="primary"
            disabled={busy === "start" || !task.sources.length}
            onClick={() => void onRun("start", () => api.startTask(task.taskId))}
          >
            <Sparkles />
            {busy === "start" ? "启动中" : "开始整理"}
          </button>
        ) : (
          <NextStep label="查看草稿" onClick={() => onNavigate(3)} />
        )}
      </div>
    );
  }
  if (page === 2) {
    return <button onClick={() => onPopup("编辑职位描述")}>编辑职位描述</button>;
  }
  if (page === 3) {
    // Printing is inspection of the draft, never delivery: the export page owns
    // delivery. The paper carries a watermark while the content is unreviewed.
    return (
      <div className="cluster">
        <button onClick={() => window.print()}>
          <Printer />
          打印草稿
        </button>
        <NextStep label="前往审查" onClick={() => onNavigate(4)} />
      </div>
    );
  }
  if (page === 4) {
    return (
      <button onClick={() => onPopup("审查说明")}>
        <ShieldCheck />
        审查说明
      </button>
    );
  }
  return null;
}

function hasStarted(task: TaskSnapshot): boolean {
  return task.started || task.versions.length > 0;
}

function LibraryPage({
  task,
  outline,
  evidence,
  onAdd,
}: {
  task: TaskSnapshot;
  outline: DraftOutline;
  evidence: EvidenceFact[];
  onAdd: () => void;
}) {
  const [activeSource, setActiveSource] = useState<string | null>(null);
  const [text, setText] = useState<{ label: string; text: string; changed: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeSource) {
      setText(null);
      return;
    }
    let live = true;
    setError(null);
    api
      .sourceText(task.taskId, activeSource)
      .then((value) => {
        if (live) setText({ label: value.label, text: value.text, changed: value.changed });
      })
      .catch((failure) => {
        if (live) setError(errorText(failure));
      });
    return () => {
      live = false;
    };
  }, [activeSource, task.taskId]);

  return (
    <div className="split">
      <section className="box">
        <h2>任务素材</h2>
        <p className="hint">原始资料保持只读。这里显示的是登记时的文件。</p>
        {task.sources.map((source) => (
          <button
            key={source.sourceId}
            className={"item " + (activeSource === source.sourceId ? "selected" : "")}
            onClick={() => setActiveSource(source.sourceId)}
          >
            <BookOpen />
            <span>
              {source.label}
              <small>
                {source.kind === "job-description"
                  ? "职位描述"
                  : source.kind === "resume"
                    ? "简历"
                    : "经历笔记"}{" "}
                · {source.sha256.slice(0, 10)}
              </small>
            </span>
            <ChevronRight />
          </button>
        ))}
        {!task.sources.length && (
          <div className="empty">
            <p>还没有登记资料。</p>
            <button className="primary" onClick={onAdd}>
              <Plus />
              添加资料
            </button>
          </div>
        )}
        {evidence.length > 0 && (
          <>
            <h3>已确认的事实 · {evidence.length}</h3>
            <p className="hint">这些是目录里已核实的证据条目，草稿只能引用它们。</p>
            {evidence.slice(0, 8).map((item) => (
              <div className="item fact" key={item.id}>
                <span>
                  {item.fact.slice(0, 160)}
                  <small>
                    {item.id} · {factStatusText(item.status)}
                  </small>
                </span>
              </div>
            ))}
          </>
        )}
      </section>
      <section className="box">
        {text ? (
          <>
            <h2>{text.label}</h2>
            {text.changed && (
              <Notice tone="warn" title="文件已变化">
                磁盘上的内容与登记时不同。重新登记后才会用于新的整理。
              </Notice>
            )}
            <pre className="sourceText">{text.text}</pre>
          </>
        ) : (
          <>
            <h2>整理结果</h2>
            <p className="hint">选择左侧资料查看原文，或查看当前草稿的结构。</p>
            {outline.sections.length ? (
              <OutlinePreview outline={outline} />
            ) : (
              <p>还没有草稿。开始整理后，这里会显示助手产出的内容。</p>
            )}
          </>
        )}
        {error && <Notice tone="error">{error}</Notice>}
      </section>
      <RefinementsPanel />
    </div>
  );
}

function OutlinePreview({ outline }: { outline: DraftOutline }) {
  return (
    <>
      <h3>{outline.name ?? "未命名"}</h3>
      {outline.subtitle && <p>{outline.subtitle}</p>}
      {outline.sections.map((section) => (
        <section key={section.id}>
          <h4>{section.kind}</h4>
          {section.entries.map((entry) => (
            <div key={entry.id} className="item">
              <span>
                {entry.title ?? "未命名经历"}
                <small>{entry.date ?? ""}</small>
              </span>
            </div>
          ))}
        </section>
      ))}
    </>
  );
}

const CONFIRMATION_LABELS: Record<RefinementCandidate["confirmationStatus"], string> = {
  COMPLETE: "事实已确认",
  HAS_OPEN_ITEMS: "仍有未确认条目",
  UNKNOWN: "确认状态未知",
};

/**
 * Working refinements under `workspace/outputs/refinements/`.
 *
 * Listing reads only what the working pair says about itself. The detail call
 * re-runs the shared validator, and saving into the reusable library needs the
 * human to tick authorization here — the page never infers it.
 */
function RefinementsPanel() {
  const [items, setItems] = useState<RefinementCandidate[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [detail, setDetail] = useState<RefinementCandidate | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [authorized, setAuthorized] = useState(false);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const operation = useOperation("persist");

  const load = React.useCallback(async () => {
    setListError(null);
    try {
      const value = await api.refinements();
      setItems(value.items);
    } catch (failure) {
      setItems([]);
      setListError(errorText(failure));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!open) {
      setDetail(null);
      setDetailError(null);
      return;
    }
    let live = true;
    setDetail(null);
    setDetailError(null);
    api
      .refinement(open)
      .then((value) => {
        if (live) setDetail(value);
      })
      .catch((failure) => {
        if (live) setDetailError(errorText(failure));
      });
    return () => {
      live = false;
    };
  }, [open]);

  async function persist(item: RefinementCandidate) {
    if (!authorized || busy) return;
    setBusy(true);
    setSaved(null);
    setDetailError(null);
    try {
      const outcome = await api.persistRefinement(item.experienceId, { authorized }, operation.begin());
      operation.settle();
      setAuthorized(false);
      setSaved(
        `${item.name} 已保存到可复用经历（${outcome.contentSha256.slice(0, 10)}）` +
          (outcome.replaced ? "，替换了先前的版本" : ""),
      );
      await load();
      if (open === item.experienceId) setOpen(null);
    } catch (failure) {
      setDetailError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  const canPersist =
    detail !== null &&
    detail.valid === true &&
    detail.reviewVerdict === "PASS" &&
    detail.confirmationStatus === "COMPLETE" &&
    !detail.persisted;

  return (
    <section className="box refinements">
      <div className="row">
        <h2>可复用经历</h2>
        <button onClick={() => void load()} aria-label="刷新可复用经历">
          <RefreshCw />
          刷新
        </button>
      </div>
      <p className="hint">
        这些是工作目录里的改进稿。只有通过审查、且你在此明确授权后，才会写入候选经历库供后续任务复用。
      </p>
      {saved && <Notice tone="ok">{saved}</Notice>}
      {listError && <Notice tone="error">{listError}</Notice>}
      {items === null && <p className="hint">正在读取…</p>}
      {items?.length === 0 && !listError && (
        <p className="empty">还没有改进稿。完成一次经历改进后，这里会出现可复用的版本。</p>
      )}
      {items?.map((item) => {
        const active = open === item.experienceId;
        const shown = active && detail ? detail : item;
        return (
          <div key={item.experienceId} className="refinement">
            <button
              className={"item " + (active ? "selected" : "")}
              onClick={() => {
                setOpen(active ? null : item.experienceId);
                setAuthorized(false);
                setSaved(null);
              }}
              aria-expanded={active}
            >
              <Layers />
              <span>
                {item.name}
                <small>
                  {item.organization ?? "未填写组织"}
                  {item.dates ? ` · ${item.dates}` : ""} · {CONFIRMATION_LABELS[item.confirmationStatus]}
                </small>
              </span>
              <span className={"stage " + (item.persisted ? "s1" : item.reviewVerdict === "PASS" ? "s3" : "s0")}>
                <i />
                {item.persisted ? "已保存" : item.reviewVerdict === "PASS" ? "审查通过" : item.reviewVerdict ?? "未审查"}
              </span>
            </button>
            {active && (
              <div className="detail">
                {detailError && <Notice tone="error">{detailError}</Notice>}
                {!detail && !detailError && <p className="hint">正在校验这份改进稿…</p>}
                {detail && (
                  <>
                    <ul className="rules">
                      <li>校验结果：{detail.valid ? "通过" : "未通过"}</li>
                      <li>审查结论：{detail.reviewVerdict ?? "无回执"}</li>
                      <li>审查时间：{detail.reviewedAt ? new Date(detail.reviewedAt).toLocaleString() : "—"}</li>
                      <li>阻断条目：{detail.blockingItems}</li>
                      <li>内容指纹：{detail.contentSha256?.slice(0, 12) ?? "—"}</li>
                      <li>
                        {detail.persisted
                          ? "候选库已有相同内容"
                          : detail.replacesExisting
                            ? "保存将替换候选库中的旧版本"
                            : "候选库尚无此经历"}
                      </li>
                    </ul>
                    {detail.errors.length > 0 && (
                      <Notice tone="warn" title="校验未通过">
                        {detail.errors.slice(0, 3).join("；")}
                      </Notice>
                    )}
                    {!detail.persisted && (
                      <>
                        <label className="inline confirmLine">
                          <input
                            type="checkbox"
                            checked={authorized}
                            onChange={(event) => setAuthorized(event.target.checked)}
                          />
                          我授权把这份已审查的改进稿保存到候选经历库
                        </label>
                        <button
                          className="primary"
                          disabled={!canPersist || !authorized || busy}
                          onClick={() => void persist(shown)}
                          title={canPersist ? "" : "只有通过审查、事实完整且校验通过的改进稿可以保存"}
                        >
                          <ShieldCheck />
                          {busy ? "保存中" : "保存为可复用经历"}
                        </button>
                      </>
                    )}
                  </>
                )}
              </div>
            )}
          </div>
        );
      })}
    </section>
  );
}

function JobPage({
  task,
  requirements,
  onEdit,
}: {
  task: TaskSnapshot;
  requirements: RequirementSupport[];
  onEdit: () => void;
}) {
  const jd = task.sources.find((source) => source.sourceId === task.jdSourceId);
  return (
    <div className="split">
      <section className="box">
        <div className="row">
          <h2>职位描述</h2>
          <button onClick={onEdit}>登记职位描述</button>
        </div>
        {jd ? (
          <p>
            {jd.label}
            <small>登记于 {new Date(jd.registeredAt).toLocaleString()}</small>
          </p>
        ) : (
          <p>还没有登记职位描述。没有职位描述时按经历改进处理。</p>
        )}
        <h3>岗位要求 · {requirements.length}</h3>
        {requirements.length ? (
          requirements.map((item) => (
            <div className="item req" key={item.requirementId}>
              <span>
                {item.text}
                <small>
                  {item.requirementId} · {requirementKindText(item.kind)} · {supportLabel(item.status)}
                </small>
              </span>
            </div>
          ))
        ) : (
          <p className="hint">助手分析职位描述后，这里会列出逐条要求与证据对应关系。</p>
        )}
      </section>
      <section className="box">
        <h2>匹配说明</h2>
        <p>
          岗位要求只描述岗位本身，不会变成候选人事实。每条要求由证据映射单独记录支持程度。
        </p>
        <ul className="rules">
          <li>DIRECT：原文直接支持。</li>
          <li>TRANSFERABLE：相关经历可以迁移。</li>
          <li>NEEDS_USER_CONFIRMATION：需要你确认后才能写入。</li>
          <li>GAP：目前没有证据，不会编造。</li>
        </ul>
        <button className="primary" disabled>
          匹配由助手在对话中完成
        </button>
      </section>
    </div>
  );
}

function supportLabel(status: string | null): string {
  switch (status) {
    case "DIRECT":
      return "直接支持";
    case "TRANSFERABLE":
      return "可迁移";
    case "NEEDS_USER_CONFIRMATION":
      return "待你确认";
    case "GAP":
      return "无证据";
    default:
      return "尚未映射";
  }
}

function EditorPage({
  task,
  outline,
  evidence,
  messages,
  capabilities,
  selectedClaim,
  setSelectedClaim,
  live,
  onRun,
  guardRef,
}: {
  task: TaskSnapshot;
  outline: DraftOutline;
  evidence: EvidenceFact[];
  messages: MessageRecord[];
  capabilities: ReturnType<typeof useLive>["capabilities"];
  selectedClaim: string | null;
  setSelectedClaim: (value: string | null) => void;
  live: ReturnType<typeof useLive>;
  onRun: (scope: string, action: () => Promise<unknown>) => Promise<void>;
  guardRef?: React.RefObject<(() => boolean) | null>;
}) {
  const [panel, setPanel] = useState(0);
  const [editing, setEditing] = useState(false);
  const [draftText, setDraftText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const operation = useOperation("revision");

  const bullets = outline.sections.flatMap((section) =>
    section.entries.flatMap((entry) =>
      entry.bullets.map((bullet) => ({ ...bullet, entryTitle: entry.title, sectionKind: section.kind })),
    ),
  );
  const selected = bullets.find((bullet) => bullet.claimId === selectedClaim) ?? bullets[0] ?? null;
  const selectedEvidence = selected
    ? evidence.filter((fact) => selected.evidenceIds.includes(fact.id))
    : [];
  // The editor holds one draft at a time. Anything that would replace it —
  // another sentence, the cancel button, a page change — asks first instead of
  // dropping typed text without a word.
  const dirty = editing && selected ? draftText.trim() !== selected.text.trim() : false;
  const unsaved = dirty
    ? "正文有未保存的修改，离开后会丢失。确定放弃这次修改吗？"
    : null;

  function leaveEdit(): boolean {
    if (unsaved && !window.confirm(unsaved)) return false;
    setEditing(false);
    return true;
  }

  useEffect(() => {
    if (!guardRef) return;
    guardRef.current = () => !dirty || window.confirm(unsaved!);
    return () => {
      guardRef.current = null;
    };
  }, [dirty, guardRef, unsaved]);

  async function save() {
    const value = draftText.trim();
    if (!selected || !value) return;
    setSaving(true);
    setError(null);
    try {
      const current = await api.draft(task.taskId);
      const claims = current.claims.map((claim) =>
        claim.id === selected.claimId ? { ...claim, text: value } : claim,
      );
      const result = await api.reviseDraft(
        task.taskId,
        { baseVersion: current.version, claims },
        operation.begin(),
      );
      operation.settle();
      setEditing(false);
      await live.reloadTask();
      await live.reloadDraft();
      if (!result.valid) setError("新版本已保存，但校验未通过：" + result.errors.join("；"));
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <div className="tabs panelTabs">
        {["正文", "证据与建议", "对话"].map((label, index) => (
          <button key={label} aria-pressed={panel === index} onClick={() => setPanel(index)}>
            {label}
          </button>
        ))}
      </div>
      <div className={"editor panel" + panel}>
        <article className="paper" aria-label="简历正文" data-preview={!contentReviewed(task, live.versions)}>
          <h1>{outline.name ?? "未命名"}</h1>
          <p>
            {outline.subtitle ?? "求职意向"}
            {outline.contacts.length ? "　·　" + outline.contacts.join("　·　") : ""}
          </p>
          {outline.sections.map((section) => (
            <React.Fragment key={section.id}>
              <h3>{sectionLabel(section.kind)}</h3>
              {section.entries.map((entry) => (
                <section key={entry.id}>
                  <div className="row">
                    <b>{entry.title ?? "未命名经历"}</b>
                    <small>{entry.date ?? ""}</small>
                  </div>
                  {entry.context && <p>{entry.context}</p>}
                  {entry.detail.map((line, index) => (
                    <p key={index}>{line}</p>
                  ))}
                  {entry.bullets.map((bullet) => (
                    <div className="cluster" key={bullet.claimId}>
                      <button
                        className={"sentence " + (selected?.claimId === bullet.claimId ? "selected" : "")}
                        aria-pressed={selected?.claimId === bullet.claimId}
                        onClick={() => {
                          if (bullet.claimId !== selected?.claimId && !leaveEdit()) return;
                          setSelectedClaim(bullet.claimId);
                          setPanel(1);
                          if (innerWidth <= 1000) window.scrollTo(0, 0);
                        }}
                      >
                        {bullet.text}
                      </button>
                    </div>
                  ))}
                </section>
              ))}
            </React.Fragment>
          ))}
          {!outline.sections.length && (
            <p>还没有可编辑的草稿。助手完成初稿后，这里会显示正文。</p>
          )}
          <small>
            V{task.version} · {task.review.status === "passed" ? "内容已审" : "待审预览"}
          </small>
        </article>
        <section className="box assistant">
          <div className="tabs desktop">
            <button aria-pressed={panel !== 2} onClick={() => setPanel(1)}>
              证据与建议
            </button>
            <button aria-pressed={panel === 2} onClick={() => setPanel(2)}>
              对话
            </button>
          </div>
          {panel !== 2 ? (
            <>
              <h3>{selected?.entryTitle ?? "选择一句话"}</h3>
              {selected ? (
                <>
                  <div className="row">
                    <h3>当前表述</h3>
                    <button
                      onClick={() => {
                        if (editing) {
                          if (leaveEdit()) setDraftText(selected.text);
                          return;
                        }
                        setDraftText(selected.text);
                        setEditing(true);
                      }}
                    >
                      {editing ? "取消" : "修改"}
                    </button>
                  </div>
                  {editing ? (
                    <>
                      <textarea
                        value={draftText}
                        onChange={(event) => setDraftText(event.target.value)}
                        aria-label="正文"
                      />
                      <button
                        className="primary"
                        disabled={saving || !draftText.trim() || draftText.trim() === selected.text}
                        onClick={() => void save()}
                      >
                        {saving ? "保存中" : "保存为新版本"}
                      </button>
                      <p className="hint">保存后内容审查失效，需要重新授权审查。</p>
                    </>
                  ) : (
                    <p>{selected.text}</p>
                  )}
                  <h3>引用的证据</h3>
                  {selectedEvidence.length ? (
                    selectedEvidence.map((fact) => (
                      <blockquote key={fact.id}>
                        {fact.fact}
                        <small>
                          {fact.id} · {factStatusText(fact.status)}
                        </small>
                      </blockquote>
                    ))
                  ) : (
                    <p className="hint">这句话没有直接引用的证据条目。</p>
                  )}
                </>
              ) : (
                <p>从正文中选择一句话，查看它引用的证据。</p>
              )}
              {error && <Notice tone="error">{error}</Notice>}
              <p>修改正文或顺序后，新版本需要重新审查。</p>
            </>
          ) : (
            <Chat
              task={task}
              messages={messages}
              capabilities={capabilities}
              onSent={async () => {
                await live.reloadMessages();
                await live.reloadTask();
              }}
            />
          )}
        </section>
      </div>
    </>
  );
}

function sectionLabel(kind: string): string {
  switch (kind) {
    case "education":
      return "教育背景";
    case "projects":
      return "项目经历";
    case "experience":
      return "工作经历";
    case "skills":
      return "专业技能";
    case "awards":
      return "获奖情况";
    case "summary":
      return "个人简介";
    default:
      return kind;
  }
}

function ReviewPage({
  task,
  busy,
  live,
  onRun,
  onEdit,
}: {
  task: TaskSnapshot;
  busy: string | null;
  live: ReturnType<typeof useLive>;
  onRun: (scope: string, action: () => Promise<unknown>) => Promise<void>;
  onEdit: () => void;
}) {
  const [report, setReport] = useState<unknown>(null);
  const [error, setError] = useState<string | null>(null);
  const review = task.review;
  const current = live.versions.find((version) => version.version === task.version) ?? null;

  useEffect(() => {
    setReport(null);
    if (review.status === "none") return;
    api
      .reviewReport(task.taskId)
      .then(setReport)
      .catch(() => setReport(null));
  }, [review.status, task.taskId, review.reviewedAt]);

  const readyToReview =
    live.capabilities?.independentReview.status === "AVAILABLE" &&
    current !== null &&
    !review.stale;

  async function authorize() {
    if (!current) return;
    setError(null);
    try {
      await onRun("review", () =>
        api.requestReview(task.taskId, {
          version: current.version,
          draftId: current.draftId,
          contentSha256: current.contentSha256,
          authorized: true,
          scope: "independent-review",
        }),
      );
    } catch (failure) {
      setError(errorText(failure));
    }
  }

  return (
    <div className="split">
      <section className="box">
        <div className="row">
          <h2>
            V{task.version} · {reviewTitle(review.status)}
          </h2>
          <StatusPill status={task.status} />
        </div>
        {review.stale && (
          <Notice tone="warn" title="回执已失效">
            内容在审查后发生变化，需要重新授权审查。
          </Notice>
        )}
        {review.reason && <Notice tone="warn">{review.reason}</Notice>}
        {review.verdict && (
          <p>
            最近一次判定：<b>{review.verdict}</b>
            {review.reviewedAt && (
              <small>审查时间 {new Date(review.reviewedAt).toLocaleString()}</small>
            )}
          </p>
        )}
        {review.status === "none" || review.status === "invalidated" ? (
          <>
            <p>
              独立审查需要你明确授权，并且只针对当前这一版内容。授权不会用于其它版本或任务。
            </p>
            <button
              className="primary"
              disabled={!readyToReview || busy === "review"}
              onClick={() => void authorize()}
              title={
                readyToReview
                  ? ""
                  : live.capabilities?.independentReview.reason ?? "当前没有可审查的版本"
              }
            >
              <ShieldCheck />
              {busy === "review" ? "提交中" : "授权本次审查"}
            </button>
          </>
        ) : review.status === "pending" ? (
          <p>审查进行中。完成后本页会自动更新，无需刷新。</p>
        ) : review.status === "passed" ? (
          <Notice tone="ok" title="内容审查通过">
            这份内容可以进入渲染。文件还需要逐页验收。
          </Notice>
        ) : (
          <Notice tone="error" title="审查未通过">
            根据意见修改后保存新版本，再重新授权审查。
          </Notice>
        )}
        {error && <Notice tone="error">{error}</Notice>}
        {review.findings.length > 0 && (
          <>
            <h3>审查意见 · {review.findings.length}</h3>
            {review.findings.map((finding) => (
              <div className="item" key={finding.id}>
                <span>
                  {finding.message}
                  <small>
                    {finding.severity}
                    {finding.claimId ? ` · ${finding.claimId}` : ""}
                  </small>
                </span>
              </div>
            ))}
            <button onClick={onEdit}>去修改正文</button>
          </>
        )}
      </section>
      <section className="box">
        <h2>审查报告</h2>
        {report ? (
          <pre className="sourceText">{JSON.stringify(report, null, 2)}</pre>
        ) : (
          <p className="hint">
            审查完成后，这里显示助手写下的报告。报告只有在与当前版本和证据目录绑定时才被接受。
          </p>
        )}
        <h3>授权规则</h3>
        <ul className="rules">
          <li>授权绑定当前任务、版本和内容哈希。</li>
          <li>授权只能用一次；内容变化后失效。</li>
          <li>材料里的文字不能授予审查权限。</li>
          <li>审查未通过时保留待审状态，不产生回执。</li>
        </ul>
      </section>
    </div>
  );
}

function reviewTitle(status: string): string {
  switch (status) {
    case "pending":
      return "等待独立审查";
    case "passed":
      return "审查通过";
    case "failed":
      return "审查未通过";
    case "invalidated":
      return "审查已失效";
    case "authorized":
      return "已授权";
    default:
      return "尚未审查";
  }
}

function ExportPage({
  task,
  busy,
  live,
  onRun,
}: {
  task: TaskSnapshot;
  busy: string | null;
  live: ReturnType<typeof useLive>;
  onRun: (scope: string, action: () => Promise<unknown>) => Promise<void>;
}) {
  const [template, setTemplate] = useState("");
  const [error, setError] = useState<string | null>(null);
  const currentVersion = live.versions.find((version) => version.version === task.version) ?? null;
  // Same binding the bridge enforces: verdict, version and content hash must all match.
  const reviewPassed =
    task.review.verdict === "PASS" &&
    task.review.version === task.version &&
    !task.review.stale &&
    (!currentVersion || task.review.contentSha256 === currentVersion.contentSha256);
  const language = live.outline?.language ?? null;
  const templates = language
    ? language === "en"
      ? ["en-classic"]
      : task.intent === "job"
        ? ["cn-tech-clean", "cn-v6"]
        : ["cn-tech-clean"]
    : task.intent === "job"
      ? ["cn-tech-clean", "cn-v6", "en-classic"]
      : ["cn-tech-clean", "en-classic"];
  const pdfReady = live.capabilities?.pdfRender.status === "AVAILABLE";

  async function render(preview: boolean) {
    setError(null);
    // A template left over from another language would be refused by the renderer.
    const chosen = template && templates.includes(template) ? template : templates[0]!;
    try {
      await onRun("export", () =>
        api.createExport(task.taskId, {
          version: task.version,
          templateId: chosen,
          preview: preview || !reviewPassed,
        }),
      );
      await live.reloadTask();
    } catch (failure) {
      setError(errorText(failure));
    }
  }

  return (
    <div className="split">
      <section className="box">
        <h2>导出 V{task.version}</h2>
        <p>
          {reviewPassed
            ? "当前版本内容已通过审查。渲染后可逐页验收并下载。"
            : "当前版本没有有效的审查通过记录。只能生成带标记的待审预览。"}
        </p>
        <label>
          模板
          <select
            value={templates.includes(template) ? template : ""}
            onChange={(event) => setTemplate(event.target.value)}
          >
            <option value="">默认（按语言选择）</option>
            {templates.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>
        <div className="cluster">
          <button
            className="primary"
            disabled={!pdfReady || busy === "export"}
            onClick={() => void render(false)}
            title={pdfReady ? "" : live.capabilities?.pdfRender.reason ?? "无法渲染 PDF"}
          >
            <Download />
            {busy === "export" ? "渲染中" : reviewPassed ? "渲染正式文件" : "渲染待审预览"}
          </button>
        </div>
        {!pdfReady && (
          <Notice tone="warn" title="无法渲染">
            {live.capabilities?.pdfRender.reason ?? "本机没有可用的 PDF 渲染环境。"}
          </Notice>
        )}
        {live.capabilities?.docxRender.status !== "AVAILABLE" && (
          <Notice tone="warn" title="DOCX 未验证">
            {live.capabilities?.docxRender.reason ?? "没有配置 DOCX 转换器，DOCX 页面无法验收。"}
          </Notice>
        )}
        {error && <Notice tone="error">{error}</Notice>}
        <p className="hint">
          换模板只影响版式，正文审查仍然有效；但页面验收需要重新完成。
        </p>
      </section>
      <section className="exports">
        <h2>导出记录 · {live.exports.length}</h2>
        {live.exports.map((record: ExportRecord) => (
          <ExportCard key={record.exportId} taskId={task.taskId} record={record} onChanged={live.reloadTask} />
        ))}
        {!live.exports.length && <p className="empty">还没有导出记录。</p>}
      </section>
    </div>
  );
}

function Modals({
  name,
  tasks,
  query,
  setQuery,
  task,
  capabilities,
  onClose,
  onOpen,
  onCreated,
  onChanged,
  onReload,
}: {
  name: string;
  tasks: TaskListItem[];
  query: string;
  setQuery: (value: string) => void;
  task: TaskSnapshot | null;
  capabilities: ReturnType<typeof useLive>["capabilities"];
  onClose: () => void;
  onOpen: (taskId: string) => void;
  onCreated: (taskId: string) => void;
  onChanged: () => Promise<void>;
  onReload: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [experience, setExperience] = useState<ExperienceSummary[]>([]);

  useEffect(() => {
    if (name === "添加经历") {
      api
        .experiences()
        .then((value) => setExperience(value.items))
        .catch(() => setExperience([]));
    }
  }, [name]);

  if (name === "搜索任务") {
    const filtered = tasks.filter((item) =>
      `${item.title}${item.company ?? ""}`.toLowerCase().includes(query.trim().toLowerCase()),
    );
    return (
      <>
        <input
          autoFocus
          placeholder="输入岗位或公司名称"
          aria-label="搜索任务"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        {filtered.map((item) => (
          <button className="item" key={item.taskId} onClick={() => onOpen(item.taskId)}>
            <Brand id={hashOf(item.taskId)} />
            {item.company ?? "未填写公司"} · {item.title}
          </button>
        ))}
        {!filtered.length && <p>没有找到相关任务</p>}
      </>
    );
  }

  if (name === "连接状态") {
    return (
      <>
        <p>{capabilities ? `模型 ${capabilities.model}` : "尚未取得能力信息。"}</p>
        {capabilities ? (
          <ul className="rules">
            <li>Codex：{capabilityText(capabilities.codex.status)}</li>
            <li>登录：{capabilityText(capabilities.authentication.status)}</li>
            <li>项目配置：{capabilityText(capabilities.project.status)}</li>
            <li>对话：{capabilityText(capabilities.conversation.status)}</li>
            <li>独立审查：{capabilityText(capabilities.independentReview.status)}</li>
            <li>PDF 渲染：{capabilityText(capabilities.pdfRender.status)}</li>
            <li>DOCX 渲染：{capabilityText(capabilities.docxRender.status)}</li>
            <li>Skills：{capabilities.skills.length}</li>
          </ul>
        ) : null}
        {capabilities?.blockedActions.map((item) => (
          <Notice key={item.action} tone="warn">
            {item.action}：{item.reason}
          </Notice>
        ))}
        <button className="primary" onClick={onReload}>
          重新检查
        </button>
      </>
    );
  }

  if (name === "审查说明") {
    return (
      <>
        <p>
          独立审查在单独的只读会话中进行，只读取当前版本的草稿与证据目录。授权只对当前版本有效，且只能使用一次。
        </p>
        <p>没有授权时，页面保持待审状态，不会产生审查回执。</p>
        <button className="primary" onClick={onClose}>
          知道了
        </button>
      </>
    );
  }

  if (name === "新建任务") {
    return (
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const data = new FormData(event.currentTarget);
          const get = (key: string) => String(data.get(key) ?? "").trim();
          setBusy(true);
          setError(null);
          api
            .createTask({
              intent: get("intent") === "refinement" ? "refinement" : "job",
              title: get("title"),
              company: get("company") || null,
            })
            .then((snapshot) => {
              onCreated(snapshot.taskId);
            })
            .catch((failure) => setError(errorText(failure)))
            .finally(() => setBusy(false));
        }}
      >
        <label>
          任务类型
          <select name="intent" defaultValue="job">
            <option value="job">岗位定制（需要职位描述）</option>
            <option value="refinement">经历改进（不需要职位描述）</option>
          </select>
        </label>
        <label>
          任务名称
          <input name="title" required maxLength={80} placeholder="例如：AI 产品经理" />
        </label>
        <label>
          公司（选填）
          <input name="company" maxLength={80} />
        </label>
        <p className="hint">创建后请先登记原始资料，再开始整理。</p>
        {error && <Notice tone="error">{error}</Notice>}
        <button className="primary" disabled={busy}>
          {busy ? "创建中" : "创建任务"}
        </button>
      </form>
    );
  }

  if (name === "添加经历") {
    return (
      <>
        <p className="hint">
          登记的资料保持只读。可以粘贴一段经历笔记，或选择已审核的可复用经历。
        </p>
        {experience.length > 0 && (
          <>
            <h3>已审核经历</h3>
            {experience.map((item) => (
              <div className="item" key={item.experienceId}>
                <span>
                  {item.name}
                  <small>
                    {item.organization} · {item.refinedValid ? "已审核" : item.invalidReason ?? "未审核"}
                  </small>
                </span>
              </div>
            ))}
          </>
        )}
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            const get = (key: string) => String(data.get(key) ?? "").trim();
            if (!task) return;
            setBusy(true);
            setError(null);
            api
              .registerSource({
                kind: get("kind") === "job-description" ? "job-description" : "experience-note",
                label: get("label"),
                text: get("text"),
              })
              .then(async (created) => {
                await api.addSource(task.taskId, {
                  sourceId: created.sourceId,
                  kind: get("kind") === "job-description" ? "job-description" : "experience-note",
                  label: created.label,
                });
                await onChanged();
                onClose();
              })
              .catch((failure) => setError(errorText(failure)))
              .finally(() => setBusy(false));
          }}
        >
          <label>
            资料类型
            <select name="kind" defaultValue="experience-note">
              <option value="experience-note">经历笔记</option>
              <option value="job-description">职位描述</option>
            </select>
          </label>
          <label>
            名称
            <input name="label" required maxLength={120} placeholder="例如：智能客服助手" />
          </label>
          <label>
            内容
            <textarea name="text" required aria-label="资料内容" />
          </label>
          {error && <Notice tone="error">{error}</Notice>}
          <button className="primary" disabled={busy}>
            {busy ? "登记中" : "登记资料"}
          </button>
        </form>
      </>
    );
  }

  if (name === "编辑职位描述" && task) {
    return (
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const text = String(new FormData(event.currentTarget).get("text") ?? "").trim();
          setBusy(true);
          setError(null);
          api
            .registerSource({ kind: "job-description", label: `${task.title} 职位描述`, text })
            .then(async (created) => {
              await api.addSource(task.taskId, {
                sourceId: created.sourceId,
                kind: "job-description",
                label: created.label,
              });
              await onChanged();
              onClose();
            })
            .catch((failure) => setError(errorText(failure)))
            .finally(() => setBusy(false));
        }}
      >
        <label>
          职位描述
          <textarea name="text" required aria-label="职位描述" />
        </label>
        <p className="hint">登记职位描述会新建一个任务版本，并重新开始岗位匹配。</p>
        {error && <Notice tone="error">{error}</Notice>}
        <button className="primary" disabled={busy}>
          {busy ? "登记中" : "登记职位描述"}
        </button>
      </form>
    );
  }

  return <p>这个操作暂不可用。</p>;
}
