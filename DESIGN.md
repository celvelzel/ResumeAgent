---
name: ResumeAgent
description: 本机求职工作区：从任务到逐句核对，再到待审预览
colors:
  ink: "#172541"
  text: "#283e5e"
  muted: "#546079"
  page: "#fafaf8"
  surface: "#ffffff"
  surface-soft: "#f8f9fc"
  surface-row: "#f4f6fa"
  hover: "#edf1fa"
  track: "#edeff2"
  line: "#e3e6ec"
  line-input: "#ccd3df"
  action: "#2858df"
  action-deep: "#1846c2"
  action-ink: "#1f499c"
  action-soft: "#edf3ff"
  action-edge: "#739aff"
  selection: "#cbdcff"
  status-bg: "#d5e5ff"
  info-bg: "#eef3ff"
  info-ink: "#1f3f7a"
  paper-ink: "#254780"
  navigation: "#11213f"
  navigation-hover: "#203455"
  navigation-active: "#2d5bea"
  navigation-line: "#293958"
  navigation-text: "#d2dcef"
  navigation-muted: "#a2b1cd"
  avatar-bg: "#ffdab6"
  avatar-ink: "#744524"
  warn-bg: "#fff5e2"
  warn-ink: "#6f4500"
  warn-line: "#f0d9a8"
  warn-wash: "#fffdf7"
  error-bg: "#fdeeee"
  error-ink: "#8a1f1f"
  ok-bg: "#e8f7f0"
  ok-ink: "#0f5c42"
  hero-ground: "#e9f2ff"
typography:
  display:
    fontFamily: "Segoe UI, Microsoft YaHei UI, PingFang SC, sans-serif"
    fontSize: "30px"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "Segoe UI, Microsoft YaHei UI, PingFang SC, sans-serif"
    fontSize: "21px"
    fontWeight: 600
    lineHeight: 1.35
  title:
    fontFamily: "Segoe UI, Microsoft YaHei UI, PingFang SC, sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.4
  body:
    fontFamily: "Segoe UI, Microsoft YaHei UI, PingFang SC, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.85
  label:
    fontFamily: "Segoe UI, Microsoft YaHei UI, PingFang SC, sans-serif"
    fontSize: "13px"
    fontWeight: 500
    lineHeight: 1.5
  mono:
    fontFamily: "Cascadia Mono, Consolas, monospace"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.7
rounded:
  paper: "5px"
  kbd: "5px"
  status: "6px"
  tab-inner: "6px"
  input: "7px"
  button: "8px"
  choice: "9px"
  tabs: "9px"
  popover: "10px"
  notice: "10px"
  brand: "11px"
  panel: "14px"
  hero: "16px"
spacing:
  rail: "232px"
  gutter: "26px"
  wrap-x: "34px"
  wrap-b: "64px"
  row-y: "15px"
  stack: "14px"
components:
  button-primary:
    backgroundColor: "{colors.action}"
    textColor: "#ffffff"
    rounded: "{rounded.button}"
    padding: "11px 19px"
  button-primary-hover:
    backgroundColor: "{colors.action-deep}"
    textColor: "#ffffff"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.button}"
    padding: "7px"
  button-ghost-hover:
    backgroundColor: "{colors.hover}"
    textColor: "{colors.action}"
  nav-item:
    backgroundColor: "transparent"
    textColor: "{colors.navigation-text}"
    rounded: "{rounded.button}"
    padding: "12px 16px"
  nav-item-active:
    backgroundColor: "{colors.navigation-active}"
    textColor: "#ffffff"
  chip-stage:
    backgroundColor: "{colors.surface-row}"
    textColor: "{colors.muted}"
    rounded: "{rounded.status}"
    padding: "4px 10px"
  tab-selected:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.action-deep}"
    rounded: "{rounded.tab-inner}"
    padding: "6px 16px"
  input:
    backgroundColor: "{colors.surface-soft}"
    textColor: "{colors.ink}"
    rounded: "{rounded.input}"
    padding: "11px"
  card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.panel}"
    padding: "26px"
---

# Design System · ResumeAgent

## Overview

**Creative North Star: "航邮信笺"**

把一封还没寄出的求职信放在书桌上。深蓝的导航像一本装订好的册子，正文是一张暖白的纸，群青的折纸飞机只出现在品牌标志与工作台的当前任务区——它表示"还在路上"，不表示"已经寄出"。橙色不是错误，而是校对标记：凡是没有经过人或独立审查确认的内容，都用橙色提醒，并且永远配一句文字，不靠颜色单独表意。

界面是 Operate 模式：求职者在任务列表里找到下一步，进入同一份稿件逐句核对依据。所以密度优先于抒情，重复出现的控件（任务行、状态片、分段筛选、导出卡片）必须一眼可辨、位置稳定。品牌感来自精确的细节——纸张的圆角比面板小、正文行高比列表松、导航里唯一的高饱和蓝只留给"当前"。

所有示例内容都是合成的，界面本身也要说明这一点：示例徽标、版本号、待审水印同时出现，缺一不可。

**Key Characteristics:**
- 深蓝固定导航 + 暖白纸面，两级明度差承担全部层级
- 唯一强调色群青，只出现在当前操作、选中项与引用标记
- 橙色专用于"待人工确认"，始终伴随文字
- 平面为主，只有弹出菜单与选中页签使用阴影

## Colors

一套克制的双基色系统：深蓝承担结构，群青承担动作，暖白与浅蓝灰承担纸面。

### Primary
- **Group Indigo** (`#2858df`): 主按钮底色、焦点环、选中正文的高亮描边、AI 建议标题。它是界面里唯一允许大面积饱和的蓝。
- **Group Indigo Deep** (`#1846c2`): 主按钮悬停、选中页签文字。同一色相压深一级，不做第二套色相。
- **Quote Ink** (`#1f499c`): 被引用/被选中的句子文字，配 `--blue-soft` 底。
- **Selection Wash** (`#cbdcff`): 浏览器选区颜色，与引用底色同一族但更浅。

### Neutral
- **Ink** (`#172541`): 标题与正文默认色，也是导航外所有文本的最深值。
- **Prose Slate** (`#283e5e`): 长段落、说明文字，比 Ink 浅一级以降低长文压迫感。
- **Muted Slate** (`#546079`): 元信息、辅助说明、表头。
- **Page Warm White** (`#fafaf8`): 页面底色，比纯白暖一点，让白纸面板能"浮"起来。
- **Paper** (`#ffffff`): 稿件、卡片、对话框的纸面。
- **Hairline** (`#e3e6ec`): 所有 1px 分隔线，唯一的描边色。

### Navigation
- **Midnight Rail** (`#11213f`): 固定导航底色，界面里唯一的深色面。
- **Rail Line** (`#293958`): 导航内部分隔线。
- **Rail Active** (`#2d5bea`): 当前页导航项，比主按钮略亮，因为它在深底上。

### Editorial States
- **Proofing Amber** (`#fff5e2` / `#6f4500`): 待审、需要人工确认、被阻断的一轮。橙色永远表示"等你处理"，不表示"失败"。
- **Alert Red** (`#fdeeee` / `#8a1f1f`): 真正的错误（请求失败、校验不通过）。
- **Confirmed Green** (`#e8f7f0` / `#0f5c42`): 已完成、已通过。

### Named Rules
**The One Accent Rule.** 群青只用于"当前可操作"与"当前被选中"。同一屏出现两处以上大块群青时，其中一处一定是错的。

**The Amber Is Human Rule.** 橙色只表示"还没有人确认"。任何机器判定失败用红色，任何自动通过用绿色。永远不要把橙色用在"进度落后"这类时间概念上。

**The Never Color Alone Rule.** 每个状态片都带文字（预览文件 / 整理经历 / 已完成）。删掉颜色，信息仍然完整。

## Typography

**Display Font:** Segoe UI（Windows）、Microsoft YaHei UI（中文）、PingFang SC（macOS 中文回退）
**Body Font:** 同上，单一字族
**Label/Mono Font:** Cascadia Mono / Consolas，只用于原文引用区

**Character:** 一套无衬线走完全程，靠字号、字重与行高分层。中文优先用系统 UI 字，避免下载字体破坏"本机工具"的感觉。表格与版本号使用等宽数字（`font-variant-numeric: tabular-nums`），让列对齐不随数字变化跳动。

### Hierarchy
- **Display** (700, 30px, -0.03em): 每个页面的唯一标题。
- **Headline** (600, 21px): 区块标题、工作台当前任务名。
- **Title** (600, 16px): 卡片内小节、稿件内经历标题。
- **Body** (400, 15px, 1.85): 正文与说明。稿件内降到 14px，因为纸张宽度有限。
- **Label** (500, 13px): 元信息、表头、状态片、辅助说明。
- **Mono** (400, 13px, 1.7): 原始资料引用区，保留换行与空格。

### Named Rules
**The Paper Is Tighter Rule.** 稿件正文字号比界面小 1px，行高却更松（1.85）。纸张靠"更密但更好读"与界面区分，不靠衬线字体。

## Layout

固定 232px 导航 + 右侧内容区。内容区宽度 91%、上限 1190px，上下留白 34px / 64px。任务列表是真实的表格：`2.1fr 1.2fr 0.8fr 1fr 32px`，行内 15px 纵向外边距、2.6% 横向内边距。

三档响应：
- **> 1000px**：导航固定，编辑器两栏（稿件 1.7fr / 证据栏 `minmax(min(100%, 260px), 1fr)`）。
- **≤ 1000px**：导航收进抽屉，编辑器改为单栏 + 三个页签（正文 / 证据与建议 / 对话），只显示当前页签对应的面板。
- **≤ 700px**：标题与操作换行，表格隐藏版本与更新时间两列并把它们并进任务名下方（`.compactMeta`），所有主要触控目标 ≥ 44px。

间距节奏是 8 的倍数近似：14px 堆叠、22–26px 面板内边距、36px 区块间。

### Named Rules
**The Two-Column Floor Rule.** 编辑器右栏最小 260px，稿件永远先拿到空间。窄屏不是把两栏压扁，而是换成页签。

## Elevation & Depth

平面系统。层级由底色明度差与 1px 描边承担，不靠投影。只有两处允许阴影：临时弹出菜单（`0 8px 30px #17254126`）和分段筛选里被选中的那一格（`0 2px 5px #24376514`）——它们都是"临时浮在纸面上"的元素。对话框使用原生 `<dialog>` + 遮罩 `#0f1b3d66`，不额外加投影。

### Shadow Vocabulary
- **Popover lift** (`0 8px 30px rgba(23,37,65,.15)`): 任务行操作菜单、搜索弹层。
- **Tab lift** (`0 2px 5px rgba(36,55,101,.08)`): 仅分段控件中被选中的格子。

### Named Rules
**The Flat-By-Default Rule.** 静止的卡片没有阴影。看到投影时，问一句"它是不是刚刚浮起来"，答案不是"是"就删掉。

## Shapes

圆角随元素"重量"反向递减：纸面最轻（稿件 5px），面板居中（14px），按钮更紧（8px），品牌方块最紧（11px 但尺寸小所以显得圆）。分段控件外框 9px、内格 6px，形成同心的两层。输入框 7px、选项卡 9px。没有胶囊形按钮，没有全圆角卡片。

稿件内的分区标题用 1px 底线（`--paper-ink`）而不是色块，保持"印刷品"的感觉。

### Named Rules
**The Smaller Radius, Smaller Object Rule.** 元素越小，圆角越小；永远不要让一个 32px 的小方块带 14px 圆角。

## Components

### Buttons
- **Shape:** 8px 圆角，7px 内边距（幽灵态），无边框。
- **Primary:** 群青底 + 白字，`11px 19px`，字重 550，`white-space: nowrap`。每页最多一个。
- **Hover / Focus:** 悬停底色压深到 `--blue-deep`；键盘焦点为 3px 群青描边、2px 外偏移（在白色与暖白底上均为 5.91:1）。
- **Ghost:** 透明底、墨色字，悬停转为 `--hover` 底 + 群青字。用于"打印草稿""编辑"这类不推进流程的动作。
- **Disabled:** `opacity: .62` + `not-allowed`，并且旁边必须有一行说明为什么不可用。

### Chips
- **Style:** 状态片 6px 圆角、`4px 10px`、13px 字，带 7px 彩色圆点（`currentColor`）。
- **State:** 六种阶段配色（灰 / 绿 / 紫 / 蓝 / 橙 / 青），每种都自带文字标签。筛选分段控件是另一种：灰底轨道 + 白底选中格。

### Cards / Containers
- **Corner Style:** 14px（稿件与对话框例外：稿件 5px）。
- **Background:** 白纸；内部软面用 `--surface-soft` / `--surface-row`。
- **Shadow Strategy:** 静止无阴影（见 Elevation）。
- **Border:** 1px `--line`。
- **Internal Padding:** 26px（窄屏 20px）。

### Inputs / Fields
- **Style:** `--surface-soft` 底、1px `--line-input` 描边、7px 圆角、11px 内边距。
- **Focus:** 沿用全局 3px 群青焦点环，不改变描边颜色。
- **Disabled:** 与按钮同规则；表单内的复选框使用 18–20px 原生控件，包在整行可点的 `<label>` 里。

### Navigation
- **Style:** 深蓝底、13px 文字、`12px 16px` 内边距、8px 圆角；当前项为亮群青底 + 600 字重 + 白字。
- **Mobile:** ≤ 1000px 收为抽屉，遮罩点击关闭；顶部保留 44px 的汉堡按钮。

### Signature Components
- **Paper (稿件)**: 5px 圆角、7% 内边距、14px 正文，`data-preview="true"` 时打印水印显示"待审预览 · 合成示例"。水印标记的是内容状态，不是打印动作。
- **Task row (任务行)**: 品牌方块（11px 圆角、40px 见方、六色轮换）+ 任务名 + 公司 + 阶段片 + 版本 + 时间 + 操作菜单。窄屏把版本与时间并入任务名下方。
- **Export card (导出卡)**: 每个格式一行，包含状态、文件哈希、页数、逐页缩略图，以及一个"已逐页确认版式"复选框；未勾选时验收按钮禁用并附一行说明。

## Do's and Don'ts

### Do:
- **Do** 用群青表示"当前"，并且一屏只出现一个主要群青操作。
- **Do** 给每个状态片配文字；颜色只是加速识别的第二信号。
- **Do** 让禁用控件旁边有一行可见的原因说明（`.needLine`），不要只写在 `title` 里。
- **Do** 在 ≤ 700px 把所有触控目标做到 44×44px，即使图标本身只有 19px。
- **Do** 让打印/预览始终带待审水印，直到该版本的内容审查真的通过。

### Don't:
- **Don't** 用橙色表示失败或延误；橙色只表示"等待人工确认"。
- **Don't** 给静止的卡片加投影，或用投影替代描边。
- **Don't** 把浏览器打印当作正式导出；正式导出必须经过内容审查与逐页验收。
- **Don't** 在小元素上使用大圆角，或引入胶囊形按钮。
- **Don't** 用颜色区分"事实是否成立"——证据状态（已确认 / 待确认 / 冲突）必须写字。
