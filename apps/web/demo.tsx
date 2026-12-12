import React, { useState, useEffect, useRef } from "react";
import {
  LayoutDashboard,
  Layers,
  BriefcaseBusiness,
  FilePenLine,
  ShieldCheck,
  Download,
  Plus,
  Search,
  ChevronRight,
  ArrowRight,
  Clock3,
  Check,
  Menu,
  X,
  PanelLeft,
  Send,
  BookOpen,
  MessageCircle,
  Sparkles,
  FileText,
  History,
  Archive,
  CircleDashed,
  Ellipsis,
  Box,
  AudioLines,
  Hexagon,
  Orbit,
  Triangle,
  Cloud,
  ChevronDown,
  ChevronUp,
  Bookmark,
  Settings2,
  Printer,
} from "lucide-react";
import { Flight } from "./Flight";
import "./style.css";

const pages = [
  "工作台",
  "经历库",
  "岗位定制",
  "简历编辑",
  "审查中心",
  "导出中心",
];
const icons = [
  LayoutDashboard,
  Layers,
  BriefcaseBusiness,
  FilePenLine,
  ShieldCheck,
  Download,
];
const brands = [Box, AudioLines, Hexagon, Orbit, Triangle, Cloud];
const stages = ["", "整理经历", "匹配岗位", "编辑草稿", "等待审查", "预览文件"];
const sources = [
  {
    name: "智能客服助手",
    org: "星野科技 · 产品实习生",
    date: "2025.06 – 2025.11",
    raw: "整理了 320 条客服记录，按问题类型归类，和研发一起上线了知识库问答功能。",
    draft: "参与智能客服助手的需求分析和功能上线。",
    better: "分析 320 条客服记录，归纳常见问题，协同研发上线知识库问答功能。",
    skill: "需求分析",
  },
  {
    name: "新用户引导改版",
    org: "云桥网络 · 产品实习生",
    date: "2024.07 – 2024.12",
    raw: "访谈 12 位新用户，发现首次配置步骤难理解。制作了交互原型，跟进了两轮可用性测试。",
    draft: "负责新用户访谈和引导流程优化。",
    better:
      "访谈 12 位新用户，定位首次配置难点，制作交互原型并跟进两轮可用性测试。",
    skill: "用户研究",
  },
  {
    name: "校园活动数据看板",
    org: "校内项目 · 项目负责人",
    date: "2024.03 – 2024.06",
    raw: "用 SQL 汇总报名和签到数据，每周更新看板，让社团看到各类活动的出席率。",
    draft: "制作校园活动数据看板。",
    better: "使用 SQL 汇总报名与签到数据，每周更新看板，跟踪各类活动的出席率。",
    skill: "数据分析",
  },
];
type Source = (typeof sources)[number] & { enabled: boolean };
function make(
  role: string,
  org: string,
  stage: number,
  id: number,
  time = "刚刚",
  jd = "负责产品需求分析，开展用户研究，通过数据分析持续改进产品体验。",
) {
  return {
    role,
    org,
    stage,
    id,
    time,
    jd,
    version: stage >= 3 ? 2 : 1,
    archived: false,
    lines: sources.map((s) => ({ ...s, enabled: true })),
    messages: [] as string[],
  };
}
const initial = [
  make("AI 产品经理", "星河智能", 3, 0, "10 分钟前"),
  make(
    "用户体验设计师",
    "声浪音乐",
    2,
    1,
    "2 小时前",
    "开展用户研究，制作交互原型，组织可用性测试。",
  ),
  make(
    "数据分析师",
    "方舟科技",
    4,
    2,
    "昨天",
    "负责数据分析，使用 SQL 跟踪业务指标。",
  ),
  make("产品运营", "引力互动", 1, 3, "12 月 9 日", ""),
  make("增长产品经理", "云梯网络", 5, 4, "12 月 6 日"),
];
initial[4].archived = true;
type Task = (typeof initial)[number];
function Brand({ id }: { id: number }) {
  let I = brands[id % 6];
  return (
    <span className={"brand b" + (id % 6)}>
      <I size={23} strokeWidth={2.3} />
    </span>
  );
}
function Modal({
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
export function DemoApp() {
  const [tasks, setTasks] = useState(initial),
    [id, select] = useState(0),
    [page, go] = useState(0),
    [modal, show] = useState(""),
    [tab, filter] = useState(0),
    [query, search] = useState(""),
    [line, pick] = useState(0),
    [panel, view] = useState(0),
    [fold, toggle] = useState(false),
    [drawer, open] = useState(false),
    [chat, write] = useState(""),
    [menu, more] = useState(-1);
  const task = tasks.find((t) => t.id === id)!,
    source = task.lines[line],
    active = tasks.filter((t) => !t.archived);
  function navigate(p: number, t = task) {
    go(p);
    select(t.id);
    show("");
    open(false);
    more(-1);
    view(0);
    write("");
    if (t.id !== id || p === 3)
      pick(
        Math.max(
          0,
          t.lines.findIndex((s) => s.enabled),
        ),
      );
    window.scrollTo(0, 0);
  }
  function update(fields: Partial<Task>, t = task) {
    setTasks(
      tasks.map((x) => (x.id === t.id ? { ...x, ...fields, time: "刚刚" } : x)),
    );
  }
  function edit(fields: Partial<Source>, index = line) {
    update({
      lines: task.lines.map((s, i) => (i === index ? { ...s, ...fields } : s)),
      version: task.version + 1,
      stage: 3,
    });
  }
  function move(i: number, d: number) {
    const lines = [...task.lines];
    const j = lines.findIndex(
      (x) =>
        x ===
        task.lines.filter((s) => s.enabled)[
          lines.filter((s) => s.enabled).indexOf(lines[i]) + d
        ],
    );
    if (j < 0) return;
    [lines[i], lines[j]] = [lines[j], lines[i]];
    pick(j);
    update({ lines, version: task.version + 1, stage: 3 });
  }
  function popup(name: string) {
    search("");
    more(-1);
    show(name);
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key === "k") {
        e.preventDefault();
        popup("搜索任务");
      }
      if (e.key === "Escape") {
        open(false);
        more(-1);
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const shown = tasks.filter((t) => tab === 0 || t.archived === (tab === 2));
  const selected = task.lines.filter((s) => s.enabled);
  const next = (p: number, label: string) => (
    <button
      className="primary"
      onClick={() => {
        update({ stage: p });
        navigate(p);
      }}
    >
      {label}
      <ArrowRight />
    </button>
  );
  const resume = (interactive: boolean) => (
    // The demo never has a reviewed version, so every printed page is a
    // preview and carries the watermark the copy on this page promises.
    <article className="paper" data-preview="true">
      <h1>林夏</h1>
      <p>求职意向　{task.role}　 ·　 lin@example.com</p>
      <h3>实践经历</h3>
      {task.lines.map(
        (s, i) =>
          s.enabled && (
            <section key={i}>
              <div className="row">
                <b>{s.org}</b>
                <small>{s.date}</small>
              </div>
              <h4>{s.name}</h4>
              {interactive ? (
                <div className="cluster">
                  <button
                    className={"sentence " + (line === i ? "selected" : "")}
                    onClick={() => {
                      pick(i);
                      view(1);
                      if (innerWidth <= 1000) window.scrollTo(0, 0);
                    }}
                  >
                    {s.draft}
                  </button>
                  <button
                    aria-label="上移经历"
                    disabled={s === selected[0]}
                    onClick={() => move(i, -1)}
                  >
                    <ChevronUp />
                  </button>
                  <button
                    aria-label="下移经历"
                    disabled={s === selected.at(-1)}
                    onClick={() => move(i, 1)}
                  >
                    <ChevronDown />
                  </button>
                </div>
              ) : (
                <p>{s.draft}</p>
              )}
            </section>
          ),
      )}
      <h3>教育背景</h3>
      <b>海州大学　·　信息管理与信息系统</b>
      <p>2022.09 – 2026.06</p>
      <small>合成示例 · 待审预览 V{task.version}</small>
    </article>
  );
  return (
    <div
      className={"app " + (fold ? "fold " : "") + (drawer ? "open" : "")}
      onClick={() => more(-1)}
    >
      {drawer && (
        <button
          className="scrim"
          onClick={() => open(false)}
          aria-label="关闭导航"
        />
      )}
      <aside>
        <div className="logo">
          <svg viewBox="0 0 36 36">
            <path fill="#739aff" d="M1 13L35 2 13 34 10 20Z" />
            <path fill="white" d="M1 13L35 2 10 20ZM13 22L35 2 26 32Z" />
          </svg>
          ResumeAgent
        </div>
        <nav>
          {pages.map((p, i) => {
            let Icon = icons[i];
            return (
              <button
                aria-current={page === i ? "page" : undefined}
                key={p}
                onClick={() => navigate(i)}
              >
                <Icon />
                {p}
              </button>
            );
          })}
        </nav>
        <div className="recent">
          <div className="row">
            最近任务
            <History />
          </div>
          {active.slice(0, 3).map((t) => (
            <button key={t.id} onClick={() => navigate(t.stage, t)}>
              <span className={"dot b" + (t.id % 6)} />
              {t.org} · {t.role}
            </button>
          ))}
        </div>
        <button className="profile" onClick={() => popup("演示说明")}>
          <span>林</span>
          <div>
            林夏<small>本地工作区</small>
          </div>
          <Settings2 />
        </button>
      </aside>
      <main>
        <header>
          <button
            className="desktop"
            aria-label="切换侧栏"
            onClick={() => toggle(!fold)}
          >
            <PanelLeft />
          </button>
          <button
            className="mobile"
            aria-label="打开导航"
            onClick={() => open(true)}
          >
            <Menu />
          </button>
          <span className="crumb">个人工作区</span>
          <ChevronRight className="crumb" />
          <strong>{pages[page]}</strong>
          <div className="spacer" />
          <button
            aria-label="搜索任务"
            className="search"
            onClick={() => popup("搜索任务")}
          >
            <Search />
            搜索任务 <kbd>Ctrl K</kbd>
          </button>
          <button className="demo" onClick={() => popup("演示说明")}>
            <CircleDashed />
            合成示例
          </button>
        </header>
        <div className="wrap">
          {page === 0 ? (
            <>
              <div className="row heading">
                <h1>工作台</h1>
                <button className="primary" onClick={() => popup("新建任务")}>
                  <Plus />
                  新建任务
                </button>
              </div>
              <section className="hero">
                <Flight />
                <div className="heroText">
                  <div className="cluster">
                    <h2>{task.role}</h2>
                    <span className="status">
                      <Clock3 />
                      {task.archived ? "已归档" : stages[task.stage]}
                    </span>
                  </div>
                  <p>
                    {task.org}　/　简历 V{task.version}
                  </p>
                  <p>
                    {
                      [
                        "",
                        "选择要写入简历的经历。",
                        "核对岗位要求，选择相关经历。",
                        "核对经历原文，逐条处理 AI 改写建议。",
                        "当前版本正在等待独立审查。",
                        "检查待审稿的版式与阅读顺序。",
                      ][task.stage]
                    }
                  </p>
                  <button
                    className="primary"
                    onClick={() => navigate(task.stage)}
                  >
                    继续
                    {["", "整理", "匹配", "编辑", "审查", "预览"][task.stage]}
                    <ArrowRight />
                  </button>
                </div>
              </section>
              <div className="row listTitle">
                <h2>我的任务</h2>
                <div className="tabs">
                  {["全部", "进行中", "已归档"].map((x, i) => (
                    <button
                      key={x}
                      aria-pressed={tab === i}
                      onClick={() => filter(i)}
                    >
                      {x}
                    </button>
                  ))}
                </div>
              </div>
              <section className="table">
                <div className="tr th">
                  <span>任务名称</span>
                  <span>当前阶段</span>
                  <span>版本</span>
                  <span>最近更新</span>
                  <span />
                </div>
                {shown.map((t) => (
                  <div className="tr" key={t.id}>
                    <button
                      className="name"
                      onClick={() => navigate(t.stage, t)}
                    >
                      <Brand id={t.id} />
                      <span>
                        {t.role}
                        <small>{t.org}</small>
                      </span>
                    </button>
                    <span className={"stage s" + (t.archived ? 0 : t.stage)}>
                      <i />
                      {t.archived ? "已归档" : stages[t.stage]}
                    </span>
                    <span>V{t.version}</span>
                    <span>{t.time}</span>
                    <button
                      aria-label={t.role + "操作"}
                      onClick={(e) => {
                        e.stopPropagation();
                        more(menu === t.id ? -1 : t.id);
                      }}
                    >
                      <Ellipsis />
                    </button>
                    {menu === t.id && (
                      <div className="popover">
                        <button onClick={() => navigate(t.stage, t)}>
                          <FileText />
                          打开任务
                        </button>
                        <button
                          onClick={() => update({ archived: !t.archived }, t)}
                        >
                          <Archive />
                          {t.archived ? "恢复任务" : "归档任务"}
                        </button>
                      </div>
                    )}
                  </div>
                ))}
                {!shown.length && <p className="empty">这里还没有任务</p>}
              </section>
            </>
          ) : (
            <>
              <div className="row heading">
                <div>
                  <h1>{pages[page]}</h1>
                  <button className="switch" onClick={() => popup("搜索任务")}>
                    {task.org} · {task.role}　V{task.version}
                    <ChevronDown />
                  </button>
                </div>
                {page === 1 ? (
                  <button className="primary" onClick={() => popup("添加经历")}>
                    <Plus />
                    添加经历
                  </button>
                ) : page === 2 ? (
                  next(3, "编辑草稿")
                ) : page === 3 ? (
                  next(4, "查看审查")
                ) : page === 4 ? (
                  next(5, "待审预览")
                ) : (
                  // Printing inspects the draft; it is never delivery. The demo
                  // has no export path, so this stays a secondary action and the
                  // paper keeps its watermark.
                  <button onClick={() => window.print()}>
                    <Printer />
                    打印草稿
                  </button>
                )}
              </div>
              {page === 1 && (
                <div className="split">
                  <section className="box">
                    <h2>任务素材</h2>
                    {task.lines.map((s, i) => (
                      <button
                        key={i}
                        className={"item " + (line === i ? "selected" : "")}
                        onClick={() => pick(i)}
                      >
                        <BookOpen />
                        <span>
                          {s.name}
                          <small>{s.org}</small>
                        </span>
                        <ChevronRight />
                      </button>
                    ))}
                  </section>
                  <section className="box">
                    <h2>{source.name}</h2>
                    <p>
                      {source.org}　{source.date}
                    </p>
                    <h3>经历原文</h3>
                    <blockquote>{source.raw}</blockquote>
                    <h3>简历表述</h3>
                    <p>{source.draft}</p>
                    {next(2, "选择岗位经历")}
                  </section>
                </div>
              )}
              {page === 2 && (
                <div className="split">
                  <section className="box">
                    <div className="row">
                      <h2>职位描述</h2>
                      <button onClick={() => popup("编辑职位描述")}>
                        编辑
                      </button>
                    </div>
                    <p>{task.jd || "暂无职位描述，可直接选择经历。"}</p>
                  </section>
                  <section className="box">
                    <h2>选入简历 · {selected.length}</h2>
                    <p>依据职位描述中的原词匹配，勾选后更新草稿。</p>
                    {task.lines.map((s, i) => (
                      <label className="item" key={i}>
                        <input
                          type="checkbox"
                          checked={s.enabled}
                          disabled={s.enabled && selected.length === 1}
                          onChange={() => edit({ enabled: !s.enabled }, i)}
                        />
                        <span>
                          {s.name}
                          <small>
                            {s.skill} ·{" "}
                            {task.jd.includes(s.skill)
                              ? "岗位提及"
                              : "未直接提及"}{" "}
                            · 有原文
                          </small>
                        </span>
                      </label>
                    ))}
                  </section>
                </div>
              )}
              {page === 3 && (
                <>
                  <div className="tabs panelTabs">
                    {["正文", "证据与建议", "对话"].map((v, i) => (
                      <button
                        key={i}
                        aria-pressed={panel === i}
                        onClick={() => view(i)}
                      >
                        {v}
                      </button>
                    ))}
                  </div>
                  <div className={"editor panel" + panel}>
                    {resume(true)}
                    <section className="box assistant">
                      <div className="tabs desktop">
                        <button
                          aria-pressed={panel !== 2}
                          onClick={() => view(1)}
                        >
                          <Bookmark />
                          证据与建议
                        </button>
                        <button
                          aria-pressed={panel === 2}
                          onClick={() => view(2)}
                        >
                          <MessageCircle />
                          对话
                        </button>
                      </div>
                      {panel !== 2 ? (
                        <>
                          <h3>{source.name}</h3>
                          <blockquote>{source.raw}</blockquote>
                          <div className="row">
                            <h3>当前表述</h3>
                            <button onClick={() => popup("修改表述")}>
                              修改
                            </button>
                          </div>
                          <p>{source.draft}</p>
                          {source.better && (
                            <>
                              <h3 className="cluster">
                                <Sparkles />
                                AI 建议 · 示例
                              </h3>
                              <p>{source.better}</p>
                              <button
                                className="primary"
                                disabled={source.better === source.draft}
                                onClick={() => edit({ draft: source.better })}
                              >
                                <Check />
                                {source.better === source.draft
                                  ? "已采用"
                                  : "采用建议"}
                              </button>
                            </>
                          )}
                          <p>修改正文或顺序后，新版本需要重新审查。</p>
                        </>
                      ) : (
                        <>
                          <p>
                            可以补充这份简历的事实。演示仅记录本次对话，不会提交给
                            AI。
                          </p>
                          {task.messages.map((m, i) => (
                            <blockquote key={i}>{m}</blockquote>
                          ))}
                          <textarea
                            value={chat}
                            onChange={(e) => write(e.target.value)}
                            placeholder="补充经历细节"
                            aria-label="补充经历细节"
                          />
                          <button
                            className="primary"
                            disabled={!chat.trim()}
                            onClick={() => {
                              update({ messages: [...task.messages, chat] });
                              write("");
                            }}
                          >
                            <Send />
                            记录补充
                          </button>
                        </>
                      )}
                    </section>
                  </div>
                </>
              )}
              {page === 4 && (
                <section className="box">
                  <h2>V{task.version} · 等待独立审查</h2>
                  <p>
                    演示环境未连接审查服务，无法授权或生成审查回执。你可以核对以下原文，或继续查看待审预览。
                  </p>
                  {task.lines.map(
                    (s, i) =>
                      s.enabled && (
                        <button
                          className="item"
                          key={i}
                          onClick={() => {
                            navigate(3);
                            pick(i);
                            view(1);
                          }}
                        >
                          <FileText />
                          <span>
                            {s.name}
                            <small>{s.draft}</small>
                          </span>
                          <ChevronRight />
                        </button>
                      ),
                  )}
                </section>
              )}
              {page === 5 && (
                <div className="editor">
                  {resume(false)}
                  <section className="box">
                    <h2>待审预览</h2>
                    <p>
                      浏览器打印会保留待审标记。正式导出需要通过内容审查和页面验收。
                    </p>
                    {["PDF", "DOCX"].map((f) => (
                      <button key={f} disabled className="item">
                        <Download />
                        {f} · 尚未验收
                      </button>
                    ))}
                  </section>
                </div>
              )}
            </>
          )}
        </div>
      </main>
      {modal && (
        <Modal title={modal} close={() => show("")}>
          {modal === "搜索任务" ? (
            <>
              <input
                autoFocus
                placeholder="输入岗位或公司名称"
                aria-label="搜索任务"
                value={query}
                onChange={(e) => search(e.target.value)}
              />
              {tasks
                .filter((t) => (t.role + t.org).includes(query.trim()))
                .map((t) => (
                  <button
                    className="item"
                    key={t.id}
                    onClick={() => {
                      search("");
                      navigate(t.stage, t);
                    }}
                  >
                    <Brand id={t.id} />
                    {t.org} · {t.role}
                  </button>
                ))}
              {!tasks.some((t) => (t.role + t.org).includes(query.trim())) && (
                <p>没有找到相关任务</p>
              )}
            </>
          ) : modal === "演示说明" ? (
            <>
              <p>
                所有初始内容均为合成示例。修改仅在本页保留，刷新后重置。AI
                建议为预设文案，独立审查和正式导出未连接。
              </p>
              <button onClick={() => show("")} className="primary">
                知道了
              </button>
            </>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const data = new FormData(e.currentTarget);
                const get = (k: string) => String(data.get(k) || "").trim();
                if (modal === "新建任务") {
                  const t = make(
                    get("role"),
                    get("org"),
                    1,
                    tasks.length,
                    "刚刚",
                    get("jd"),
                  );
                  setTasks([t, ...tasks]);
                  navigate(1, t);
                }
                if (modal === "添加经历") {
                  const s = {
                    name: get("name"),
                    org: get("org"),
                    raw: get("raw"),
                    date: "",
                    draft: get("raw"),
                    better: "",
                    skill: "自定义经历",
                    enabled: true,
                  };
                  pick(task.lines.length);
                  update({
                    lines: [...task.lines, s],
                    version: task.version + 1,
                    stage: 1,
                  });
                }
                if (modal === "编辑职位描述")
                  update({ jd: get("jd"), stage: 2 });
                if (modal === "修改表述") edit({ draft: get("raw") });
                show("");
              }}
            >
              {modal === "新建任务" && (
                <label>
                  目标岗位
                  <input name="role" required pattern=".*\S.*" maxLength={40} />
                </label>
              )}
              {modal === "添加经历" && (
                <label>
                  经历名称
                  <input name="name" required pattern=".*\S.*" />
                </label>
              )}
              {["新建任务", "添加经历"].includes(modal) && (
                <label>
                  公司或组织
                  <input name="org" required pattern=".*\S.*" maxLength={40} />
                </label>
              )}
              {["新建任务", "编辑职位描述"].includes(modal) ? (
                <label>
                  职位描述（选填）
                  <textarea
                    name="jd"
                    defaultValue={modal === "新建任务" ? "" : task.jd}
                  />
                </label>
              ) : (
                <label>
                  {modal === "修改表述" ? "正文" : "经历原文"}
                  <textarea
                    required
                    name="raw"
                    onChange={(e) =>
                      e.target.setCustomValidity(
                        e.target.value.trim() ? "" : "请输入正文",
                      )
                    }
                    defaultValue={modal === "修改表述" ? source.draft : ""}
                  />
                </label>
              )}
              {modal === "新建任务" && <p>新任务将载入三条合成经历。</p>}
              <button className="primary">
                {modal === "新建任务" ? "创建任务" : "保存修改"}
              </button>
            </form>
          )}
        </Modal>
      )}
    </div>
  );
}
