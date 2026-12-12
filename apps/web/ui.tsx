/**
 * Shared pieces of the live page.
 *
 * Wording follows the delivery rules: content review, file rendering and
 * per-format acceptance are named separately, and an unreviewed draft is always
 * labelled as a preview.
 */
import React, { useEffect, useRef, useState } from "react";
import { Check, ChevronRight, CircleDashed, Download, Send, ShieldCheck, X } from "lucide-react";
import type {
  ApprovalRequest,
  Capabilities,
  ExportRecord,
  MessageRecord,
  Stage,
  TaskSnapshot,
  TaskStatus,
} from "@resumeagent/contracts";
import { api, ApiFailure, deliveryUrl, exportArtifactUrl } from "./api";

export const STAGE_LABELS: Record<Stage, string> = {
  evidence: "整理经历",
  discovery: "匹配岗位",
  draft: "编辑草稿",
  quality: "质量检查",
  review: "独立审查",
  presentation: "预览文件",
  persist: "保存经历",
};

export const STATUS_LABELS: Record<TaskStatus, string> = {
  draft: "草稿",
  running: "处理中",
  waiting_user: "等待你处理",
  needs_revalidation: "需要重新校验",
  recoverable: "可恢复",
  failed: "失败",
  completed: "已完成",
  archived: "已归档",
};

export function Modal({
  close,
  title,
  children,
}: {
  close: () => void;
  title: string;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} onCancel={close} aria-label={title}>
      <div className="row">
        <h2>{title}</h2>
        <button aria-label="关闭" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}

export function Notice({
  tone = "info",
  title,
  children,
  action,
}: {
  tone?: "info" | "warn" | "error" | "ok";
  title?: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <div className={"notice " + tone} role={tone === "error" ? "alert" : "status"}>
      <div>
        {title && <b>{title}</b>}
        {children && <span>{children}</span>}
      </div>
      {action}
    </div>
  );
}

/**
 * Renderer warnings are written by the Python tools in English, because they
 * also travel into the presentation report and the review record. The card is
 * the only place a person reads them, so the translation lives here rather
 * than in the report: an unknown warning still shows its original text instead
 * of disappearing.
 */
const WARNING_TEXT: [RegExp, (match: RegExpMatchArray) => string][] = [
  [/^Visual acceptance remains pending separately for each format$/, () => "每个格式仍需分别完成逐页视觉验收。"],
  [/^Poppler unavailable; page images were rasterized by pypdfium2$/, () => "未找到 Poppler，页面图片已由内置渲染器生成。"],
  [/^Paragraph (\d+) does not fit the line width: (.*)$/, (m) => `第 ${m[1]} 段超出可用行宽：${m[2]}`],
  [/^A paragraph needs more than one page: (.*)$/, (m) => `以下段落一页放不下：${m[1]}`],
  [/^Estimated page count exceeds the template page budget; review content selection$/, () => "估算页数超过模板页数上限，请检查内容取舍。"],
  [/^The converted document has empty pages: (.*)$/, (m) => `转换后的文档存在空白页：${m[1]}`],
  [/^Glyph boxes overlap on the converted pages; inspect them$/, () => "转换后的页面上有字符重叠，请逐页检查。"],
  [/^The converted pages use a smaller font than the template body size$/, () => "转换后的正文字号小于模板正文，请检查。"],
  [/^Page budget exceeded; retain readable body size and review content selection$/, () => "页数超过上限；请保持正文字号可读，并检查内容取舍。"],
  [/^Large bottom whitespace; review completeness without inventing filler$/, () => "页面底部留白偏多，请检查内容是否完整，不要用空话填充。"],
  [/^PDF coverage\/order ignores layout whitespace; DOCX exact text checks retain it$/, () => "PDF 检查忽略排版空白；DOCX 的精确文本检查保留空白。"],
];

export function warningText(warning: string): string {
  for (const [pattern, render] of WARNING_TEXT) {
    const match = warning.match(pattern);
    if (match) return render(match);
  }
  return warning;
}

/** Structural status from the renderer, e.g. AUTOMATED_CHECKS_PASSED. */
export function fileStatusText(status: string): string {
  switch (status) {
    case "AUTOMATED_CHECKS_PASSED":
      return "结构检查通过";
    case "STRUCTURE_VERIFIED":
      return "结构已核对";
    case "PASS":
      return "通过";
    case "FAILED":
      return "检查未通过";
    case "UNKNOWN":
      return "状态未知";
    default:
      return status;
  }
}

/** Evidence catalog status (packages/contracts/src/experiences.ts). */
export function factStatusText(status: string): string {
  switch (status) {
    case "CONFIRMED":
      return "已确认";
    case "UNCONFIRMED":
      return "待确认";
    case "CONFLICT":
      return "来源冲突";
    case "UNKNOWN":
      return "状态未知";
    default:
      return status;
  }
}

/** JD requirement kind (schemas/jd-analysis.schema.json). */
export function requirementKindText(kind: string): string {
  switch (kind) {
    case "required":
      return "硬性要求";
    case "preferred":
      return "加分项";
    case "responsibility":
      return "职责";
    case "keyword":
      return "关键词";
    default:
      return kind;
  }
}

/** Capability probe status. The reason string carries the actionable part. */
export function capabilityText(status: string): string {
  switch (status) {
    case "AVAILABLE":
      return "可用";
    case "UNAVAILABLE":
      return "未连接";
    case "BLOCKED":
      return "不可用";
    case "UNKNOWN":
      return "未知";
    default:
      return status;
  }
}

export function StatusPill({ status }: { status: TaskStatus }) {
  return (
    <span className={"stage s" + statusClass(status)}>
      <i />
      {STATUS_LABELS[status]}
    </span>
  );
}

function statusClass(status: TaskStatus): number {
  switch (status) {
    case "running":
      return 3;
    case "waiting_user":
      return 4;
    case "needs_revalidation":
      return 2;
    case "completed":
      return 1;
    case "failed":
    case "recoverable":
      return 4;
    default:
      return 0;
  }
}

export function Brand({ id }: { id: number }) {
  return (
    <span className={"brand b" + (id % 6)} aria-hidden="true">
      <CircleDashed size={23} strokeWidth={2.3} />
    </span>
  );
}

export function errorText(error: unknown): string {
  if (error instanceof ApiFailure) return error.message;
  if (error instanceof Error) return error.message;
  return "操作没有完成。";
}

export function useOperation(scope: string) {
  const id = useRef<string | null>(null);
  return {
    /** Keeps one id for a submit that failed and is retried unchanged. */
    begin() {
      if (!id.current) id.current = `${scope}-${crypto.randomUUID()}`;
      return id.current;
    },
    settle() {
      id.current = null;
    },
  };
}

/** One capability line; blocked entries carry their reason. */
export function capabilitySummary(capabilities: Capabilities | null): { ok: boolean; text: string } {
  if (!capabilities) return { ok: false, text: "正在检查本机能力…" };
  if (capabilities.blockedActions.length) {
    const action = capabilities.blockedActions.find((item) => item.action === "conversation.start");
    return { ok: false, text: action?.reason ?? capabilities.blockedActions[0]!.reason };
  }
  return {
    ok: true,
    text: `Codex 已连接 · 模型 ${capabilities.model} · ${capabilities.skills.length} 个 Skill`,
  };
}

/**
 * Conversation panel.
 *
 * Messages come from the task record, which the bridge fills from the runtime's
 * completion notifications. Sending while a turn is running requires an explicit
 * steer, because the runtime refuses a second turn.
 */
export function Chat({
  task,
  messages,
  capabilities,
  onSent,
}: {
  task: TaskSnapshot;
  messages: MessageRecord[];
  capabilities: Capabilities | null;
  onSent: () => Promise<void> | void;
}) {
  const [text, setText] = useState("");
  const [steer, setSteer] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const operation = useOperation("message");
  const running = task.status === "running";
  const conversationReady = capabilities?.conversation.status === "AVAILABLE";

  async function send() {
    const value = text.trim();
    if (!value || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.sendMessage(task.taskId, { text: value, steer: running ? steer : false }, operation.begin());
      operation.settle();
      setText("");
      await onSent();
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="box chatBox" aria-label="对话">
      <div className="row">
        <h3>对话</h3>
        {running && (
          <span className="status">
            <CircleDashed />
            正在处理
          </span>
        )}
      </div>
      {!conversationReady && (
        <Notice tone="warn" title="对话暂不可用">
          {capabilities?.conversation.reason ?? "Codex 运行时尚未连接。"}
        </Notice>
      )}
      <div className="chatLog" aria-live="polite">
        {!messages.length && <p className="empty">还没有对话。开始后可以在这里补充事实或回答问题。</p>}
        {messages.map((message) => (
          <article key={message.messageId} className={"msg " + message.role}>
            <small>{message.role === "user" ? "你" : message.role === "system" ? "系统" : "助手"}</small>
            <p>{message.text}</p>
          </article>
        ))}
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      <label className="composer">
        <span className="srOnly">补充经历细节</span>
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder={running ? "本轮运行中。勾选「插话」可补充说明。" : "补充事实、回答问题或要求修改"}
          aria-label="消息"
          onKeyDown={(event) => {
            if ((event.ctrlKey || event.metaKey) && event.key === "Enter") void send();
          }}
        />
      </label>
      <div className="row">
        {running ? (
          <label className="inline">
            <input type="checkbox" checked={steer} onChange={(event) => setSteer(event.target.checked)} />
            插话（不等待本轮结束）
          </label>
        ) : (
          <small>Ctrl+Enter 发送</small>
        )}
        <button className="primary" disabled={!text.trim() || busy || !conversationReady} onClick={() => void send()}>
          <Send />
          {busy ? "发送中" : "发送"}
        </button>
      </div>
    </section>
  );
}

/**
 * A runtime request the turn is blocked on.
 *
 * The agent can stop mid-turn to ask permission for a command or a file change,
 * or to ask a question. Until the page answers, the turn stays blocked, so this
 * panel always offers a way out: accept, decline, or cancel the turn.
 */
export function ApprovalPanel({
  taskId,
  request,
  onAnswered,
}: {
  taskId: string;
  request: ApprovalRequest;
  onAnswered: () => Promise<void> | void;
}) {
  // One answer per question id; a free-form answer is stored as a single value.
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const operation = useOperation("approval");
  const isQuestion = request.kind === "userInput" && request.questions.length > 0;

  const complete = isQuestion
    ? request.questions.every((question) => (answers[question.id] ?? "").trim().length > 0)
    : true;

  async function decide(decision: "accept" | "decline" | "cancel") {
    setBusy(decision);
    setError(null);
    try {
      const payload = isQuestion && decision === "accept"
        ? Object.fromEntries(
            Object.entries(answers)
              .map(([id, value]) => [id, [value.trim()] as string[]] as const)
              .filter(([, values]) => values[0]),
          )
        : undefined;
      await api.decideApproval(taskId, request.approvalId, { decision, answers: payload }, operation.begin());
      operation.settle();
      await onAnswered();
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="box approval" role="group" aria-label="需要你的确认">
      <div className="row">
        <h3>{isQuestion ? "助手在等你回答" : "助手在等你确认"}</h3>
        <small>{request.kind === "command" ? "运行命令" : request.kind === "fileChange" ? "修改文件" : request.kind === "permissions" ? "权限变更" : "提问"}</small>
      </div>
      <p>{request.summary}</p>
      {isQuestion && (
        <div className="questions">
          {request.questions.map((question) => {
            // A typed answer and a listed option share one value, so the free
            // text box is empty while an option is selected and typing replaces
            // that selection rather than fighting it.
            const labels = new Set(question.options.map((option) => option.label));
            const optionSelected = labels.has(answers[question.id] ?? "");
            return (
              <fieldset key={question.id}>
                <legend>{question.header || question.question}</legend>
                {question.header && <p>{question.question}</p>}
                {question.options.length > 0 && (
                  <div className="cluster" role="radiogroup" aria-label={question.question}>
                    {question.options.map((option) => (
                      <label className="choice" key={option.label}>
                        <input
                          type="radio"
                          name={question.id}
                          checked={answers[question.id] === option.label}
                          onChange={() => setAnswers({ ...answers, [question.id]: option.label })}
                        />
                        <span>
                          {option.label}
                          {option.description && <small>{option.description}</small>}
                        </span>
                      </label>
                    ))}
                  </div>
                )}
                {question.options.length === 0 || question.isOther ? (
                  <input
                    type={question.isSecret ? "password" : "text"}
                    // The radiogroup already carries the question text, so the
                    // free-text box gets its own name and both stay reachable.
                    aria-label={question.options.length === 0 ? question.question : "其他回答"}
                    autoComplete="off"
                    value={optionSelected ? "" : answers[question.id] ?? ""}
                    placeholder={question.options.length === 0 ? "输入回答" : "其他（可选）"}
                    onChange={(event) => setAnswers({ ...answers, [question.id]: event.target.value })}
                  />
                ) : null}
              </fieldset>
            );
          })}
        </div>
      )}
      {request.kind === "permissions" && (
        <Notice tone="warn">
          本机 Bridge 不会扩大权限。选择拒绝后，助手会换一种方式继续，或停下来等你。
        </Notice>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      <div className="cluster">
        <button
          className="primary"
          disabled={busy !== null || !complete}
          onClick={() => void decide("accept")}
        >
          <Check />
          {busy === "accept" ? "提交中" : isQuestion ? "提交回答" : "允许本次"}
        </button>
        <button disabled={busy !== null} onClick={() => void decide("decline")}>
          <X />
          {busy === "decline" ? "提交中" : "拒绝"}
        </button>
        <button disabled={busy !== null} onClick={() => void decide("cancel")}>
          {busy === "cancel" ? "停止中" : "停止本轮"}
        </button>
      </div>
      <p className="hint">决定只对这一次请求有效，不会记住给下一轮。</p>
    </div>
  );
}

/** One export with its per-format state and acceptance controls. */
export function ExportCard({
  taskId,
  record,
  onChanged,
}: {
  taskId: string;
  record: ExportRecord;
  onChanged: () => Promise<void> | void;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const [files, setFiles] = useState<{ name: string; kind: string }[]>([]);
  // Confirmation is per format. The two files have their own page counts and
  // rendering paths, so one checkbox covering both would record an inspection
  // the person may not have made.
  const [confirmed, setConfirmed] = useState<Record<"pdf" | "docx", boolean>>({ pdf: false, docx: false });
  // An accepted format can be checked again; the record keeps the newest
  // acceptance, so a misread page is recoverable instead of permanent.
  const [recheck, setRecheck] = useState<Record<"pdf" | "docx", boolean>>({ pdf: false, docx: false });
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const operation = useOperation("acceptance");

  useEffect(() => {
    if (open) {
      void api
        .exportFiles(taskId, record.exportId)
        .then((value) => setFiles(value.items))
        .catch(() => setFiles([]));
    }
  }, [open, record.exportId, taskId]);

  const pages = files.filter((file) => file.kind === "page");

  async function accept(format: "pdf" | "docx") {
    const file = record.files[format];
    if (!file) return;
    setBusy(format);
    setError(null);
    try {
      await api.acceptExport(
        taskId,
        record.exportId,
        {
          format,
          checkedPages: file.pages,
          fileSha256: file.sha256,
          confirmed: confirmed[format],
        },
        operation.begin(),
      );
      operation.settle();
      setConfirmed((current) => ({ ...current, [format]: false }));
      setRecheck((current) => ({ ...current, [format]: false }));
      await onChanged();
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(null);
    }
  }

  return (
    <article className="box exportCard">
      <div className="row">
        <div>
          <h3>
            {record.preview ? "待审预览" : "正式导出"} · V{record.version}
          </h3>
          <small>
            {new Date(record.createdAt).toLocaleString()} · 模板 {record.templateId} v{record.templateVersion}
          </small>
        </div>
        <span className={"stage " + (record.status === "FINAL_EXPORT" ? "s1" : "s4")}>
          <i />
          {record.status === "FINAL_EXPORT" ? "已渲染" : "预览"}
        </span>
      </div>
      {record.warnings.map((warning) => (
        <Notice key={warning} tone="warn">
          {warningText(warning)}
        </Notice>
      ))}
      {(["pdf", "docx"] as const).map((format) => {
        const file = record.files[format];
        if (!file) return null;
        const accepted = record.acceptance[format];
        const unverified = format === "docx" && file.visualQa === "UNVERIFIED";
        const accepting = !accepted || recheck[format];
        const needsConfirm = accepting && !record.preview && !unverified && !confirmed[format];
        return (
          <div className="formatRow" key={format}>
            <div>
              <b>{format.toUpperCase()}</b>
              <small>
                {file.pages} 页 · {fileStatusText(file.status)}
                {/* A PDF can be checked in the browser tab without PNG pages;
                    a DOCX without a converter has no rendered pages at all. */}
                {unverified ? " · 未能渲染页面，无法验收" : ""}
                {format === "pdf" && !file.hasPageImages ? " · 无页面图片，请在标签页逐页查看" : ""}
              </small>
              {/* A disabled button cannot be focused, so the reason has to be
                  on the page rather than in a tooltip. */}
              {needsConfirm && <small className="needLine">勾选右侧「已逐页确认版式」后才能记录验收。</small>}
            </div>
            <div className="cluster">
              <a className="button" href={artifactUrl(taskId, record.artifactId, file.name)} target="_blank" rel="noreferrer">
                打开文件
              </a>
              {file.hasPageImages && (
                <button onClick={() => setOpen(open === format ? null : format)} aria-expanded={open === format}>
                  {open === format ? "收起页面" : "逐页检查"}
                </button>
              )}
              {accepted && !recheck[format] ? (
                <>
                  <span className="stage s1">
                    <Check />
                    已验收 {accepted.checkedPages} 页
                  </span>
                  {/* The record keeps the newest acceptance, so a page read
                      wrong the first time can be corrected. */}
                  <button onClick={() => setRecheck((current) => ({ ...current, [format]: true }))}>
                    重新验收
                  </button>
                  {/* Opening the file is inspection; saving it is delivery, and
                      the plan only opens delivery for a format that was accepted. */}
                  <a
                    className="button"
                    href={deliveryUrl(taskId, record.artifactId, file.name)}
                    download={file.name}
                  >
                    <Download />
                    下载
                  </a>
                </>
              ) : record.preview ? (
                <span className="stage s0">预览不可验收</span>
              ) : unverified ? (
                <span className="stage s4">未验证</span>
              ) : (
                <>
                  <label className="inline">
                    <input
                      type="checkbox"
                      checked={confirmed[format]}
                      onChange={(event) =>
                        setConfirmed((current) => ({ ...current, [format]: event.target.checked }))
                      }
                    />
                    已逐页确认版式
                  </label>
                  <button
                    className="primary"
                    disabled={!confirmed[format] || busy === format}
                    onClick={() => void accept(format)}
                  >
                    <ShieldCheck />
                    {busy === format ? "记录中" : recheck[format] ? "更新验收" : "记录验收"}
                  </button>
                  {recheck[format] && (
                    <button onClick={() => setRecheck((current) => ({ ...current, [format]: false }))}>
                      取消
                    </button>
                  )}
                </>
              )}
            </div>
            {open === format && (
              <div className="pages">
                {pages.length ? (
                  pages.map((page) => (
                    <a key={page.name} href={artifactUrl(taskId, record.artifactId, page.name)} target="_blank" rel="noreferrer">
                      <img src={artifactUrl(taskId, record.artifactId, page.name)} alt={page.name} loading="lazy" />
                      <small>{page.name}</small>
                    </a>
                  ))
                ) : (
                  <small>没有可用的页面图片。</small>
                )}
              </div>
            )}
          </div>
        );
      })}
      {error && <Notice tone="error">{error}</Notice>}
      {record.deliveryReady && (
        <Notice tone="ok" title="可交付">
          该版本的内容审查、文件渲染与逐页验收均已完成。
        </Notice>
      )}
    </article>
  );
}

export function artifactUrl(taskId: string, artifactId: string, name: string): string {
  return exportArtifactUrl(taskId, artifactId, name);
}

export function NextStep({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button className="primary" onClick={onClick}>
      {label}
      <ChevronRight />
    </button>
  );
}
