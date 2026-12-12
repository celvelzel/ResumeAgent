# ResumeAgent

**基于 Codex Skills 的证据驱动简历工作区。** 用户只需调用 `$resume-pipeline`，然后自然描述目标。流程会判断是在整理已有经历，还是针对具体岗位准备简历；前者不需要 JD。系统优先保证真实性，再考虑相关性、影响力、表达质量与 ATS 可读性：职位要求不能证明候选人拥有相应技能，没有证据支持的职责、技术和指标不会写入简历。

## 开始使用

在 Codex 中打开仓库，按[环境与校验](#环境与校验)安装 Python 依赖。把原始经历放在 `workspace/candidate/experience-library.md`，或在请求里指定来源路径。调用 `$resume-pipeline` 后自然描述要改善的经历，或提供目标公司、岗位和职位描述（JD）。只想体验导出时，可以直接运行[合成样例](#用合成样例试跑-v6)。

普通使用默认单 Agent 顺序执行。只有明确授权本次任务使用 Multi-Agent 后，才会调用独立审查 Agent。自动保存可复用经历要求针对最终 JSON 的 PASS 审查、有效内容哈希、完整来源链和已解决的必要确认；没有授权独立审查时，工作保留在 refinement 输出目录并标记为待审。

### 示例一：优化一段经历

```text
$resume-pipeline

我明确授权本次任务使用 Multi-Agent。

帮我优化经历库里的“登录易”项目，
主要面向 Backend / Software Engineering。

请先读取已有证据。

如果存在真正影响简历质量、但当前无法确认的重要事实，
集中向我提出必要问题。

不要编造技术栈、职责、ownership、指标或项目规模。
不要修改原始经历库。
```

流程会自动识别经历优化意图、复用已有有效的确认事实、只询问重要未知信息，并生成工作及审查材料。通过全部安全条件后，系统自动保存：

```text
workspace/candidate/refined-experiences/login-easy.json
workspace/candidate/refined-experiences/login-easy.review.json
```

工作及审计文件保存在 `workspace/outputs/refinements/login-easy/`。

### 示例二：申请一个岗位

```text
$resume-pipeline

我明确授权本次任务使用 Multi-Agent。

我要申请 ByteDance Backend Engineer Intern。

JD：
workspace/jobs/input/bytedance-backend-intern.md

使用默认候选人资料，
生成一页英文技术简历。

优先复用已经审核并确认过的经历资产。
重要事实不足时再向我提问。
不要重新询问已经确认且没有冲突的事实。
```

流程会先读取哈希和审查回执均有效的 refined experience，再查原始经历库、简历、项目材料和其他候选人材料，然后完成岗位匹配、定制、ATS 检查与审查。工作产物写入 `workspace/outputs/bytedance-backend-intern/`。它可以针对 JD 改写已批准的 bullet，但每个事实仍须回溯到同一条有效证据。岗位定制本身不会改写原始材料或 refined experience。

## 用户资料与工作区

默认工作区位于仓库中的 `workspace/`，由 Git 忽略。默认原始经历库路径为 `workspace/candidate/experience-library.md`。它用于避免意外纳入版本控制，不是加密或操作系统隐私边界。显式提供的候选人来源、JD 或输出路径优先于默认路径。只读取当前任务相关的标准候选人目录，不查找无关文件。

```text
workspace/
├── candidate/
│   ├── experience-library.md       # 原始经历来源，只读
│   ├── refined-experiences/        # 审查通过的可复用派生材料
│   ├── resumes/                    # 补充候选人证据
│   ├── projects/                   # 补充候选人证据
│   └── other/                      # 补充候选人证据
├── jobs/
│   └── input/                      # 职位描述
└── outputs/
    ├── refinements/<experience-slug>/
    └── <job-slug>/
```

默认候选人证据读取顺序为：有效的 `refined-experiences/` 资产及匹配回执、`experience-library.md`、相关简历、项目材料、其他材料。refined experience 是派生表达，不会覆盖原始证据；冲突必须先确认。每个重要事实和 bullet 保留稳定 evidence ID、来源文件、可用的来源位置或原文摘录；用户确认的事实保留确认问题与回答。完整规则由 [pipeline](.agents/skills/resume-pipeline/SKILL.md) 与 [证据约定](.agents/skills/resume-pipeline/references/evidence-contract.md) 各自定义一次，本文件只作摘要。

经历优化的工作及审计文件保存在 `workspace/outputs/refinements/<experience-slug>/`。只有精确版本得到 PASS、无 CRITICAL 发现、确认门槛满足且哈希与 review receipt 完全匹配时，才自动写入 `candidate/refined-experiences/`。JSON 文件与 sibling `.review.json` 回执共同记录审查结论和哈希。后续编辑会使旧审查失效，必须重新审查。失败或待审的工作不会进入可复用目录。

Job Tailoring 产物保存在 `workspace/outputs/<job-slug>/`，包括证据映射、简历草稿、审查报告和可阅读简历。原始候选人来源与 `jobs/input/` 下的 JD 默认只读。

仓库根目录的 `.gitignore` 忽略整个 `workspace/`。这不能阻止本地进程访问、手动复制、压缩打包、备份或云同步。`workspace.example/` 只包含合成示例，不能作为候选人证据。

## 项目组成

ResumeAgent 以 Windows 本机 Web 工作台为默认入口，同时保留一组项目级 Codex 配置、Skills、只读 Agent 角色和 JSON Schema。Web 工作台和 Codex 会话共用同一套 Skills、Python 工具与工作区文件，两条入口产出的结果可以互相续接。

- 本机 Web 工作台：`apps/web/`（React 单文件页面）、`apps/bridge/`（本机回环 Bridge）和 `packages/contracts/`（共享传输类型）。Bridge 只监听 `127.0.0.1`，把网页请求转成 Codex App Server 的 stdio 协议，并复用现有 Python 工具。启动方式见[本机 Web 工作台](#本机-web-工作台)。
- 七个 Skills：`resume-pipeline`、`resume-tailoring`、`resume-bullet-writer`、`resume-quantifier`、`tech-resume-optimizer`、`resume-ats-optimizer`、`resume-layout`，layout 由 pipeline 内部调用。
- 三个只读 Agent：`jd_researcher`、`evidence_mapper`、`resume_reviewer`。角色不会继续委派任务。
- 七个 Schema 描述 JD 分析、原子事实目录、岗位映射、结构化草稿、审查报告、refined experience 和内容质量注释。
- Job Tailoring 状态为 `DIRECT`、`TRANSFERABLE`、`GAP`、`NEEDS_USER_CONFIRMATION`；经历整理使用独立的 `VERIFIED`、`NOT_SUPPORTED`、`NEEDS_USER_CONFIRMATION` 状态。状态定义与真值层级见[证据约定](.agents/skills/resume-pipeline/references/evidence-contract.md)。
- 每份简历草稿和 refined experience 都以 SHA-256 内容哈希绑定对应审查结果。改动内容后，旧审查不再有效。

## 本机 Web 工作台

工作台面向 Windows 本机浏览器。Bridge 提供页面、同源 HTTP 接口和 WebSocket 事件，所有业务写入仍由既有 Skills 和 Python 工具执行，因此网页与 Codex 会话看到的是同一份工作区状态。

```powershell
npm ci
npm run build
npm start
```

`npm start` 启动 Bridge 并打印实际地址。未设置 `RESUMEAGENT_PORT` 时由系统分配端口，需要固定端口时先设置环境变量，例如 `$env:RESUMEAGENT_PORT = '2215'`。常用变量：`RESUMEAGENT_CODEX` 指定 `codex` 可执行文件，`RESUMEAGENT_PYTHON` 指定 Python 解释器，`RESUMEAGENT_MODEL` 指定模型，`RESUMEAGENT_DOCX_CONVERTER` 指定 DOCX 转换器，`RESUMEAGENT_DEBUG` 打开诊断日志。默认使用仓库自带的 DOCX 转换器。

构建分为三步：`npm run build:contracts`、`npm run build:bridge` 和 `npm run build:web`，`npm run build` 依次执行。页面构建产物是单文件 `apps/web/dist/index.html`，由 Bridge 同源提供。开发时 `npm run dev --workspace resumeagent-web` 可热更新页面，`npm run dev --workspace @resumeagent/bridge` 直接运行 TypeScript 源码。

| 校验 | 命令 |
| --- | --- |
| Bridge 合同测试（真实 HTTP/WS） | `npm test --prefix apps/bridge` |
| 全量构建（含类型检查） | `npm run build` |

`apps/web/smoke.py` 是一个可选的 Playwright 冒烟脚本，覆盖 `?demo` 演示模式的桌面与窄屏导航、键盘搜索和主要按钮；它需要单独安装 `playwright` 与浏览器，不参与默认构建。详见[测试说明](tests/README.md)。

## 规则归属

每类规则只有一个权威来源，其余文档只做引用，避免多处改一处漏一处。

| 规则 | 权威来源 |
| --- | --- |
| Multi-Agent 授权、私有工作区与只读规则 | [AGENTS.md](AGENTS.md) |
| 意图路由、候选人检索顺序、可复用资产与自动保存门槛 | [resume-pipeline](.agents/skills/resume-pipeline/SKILL.md) |
| 真值层级、两套状态词表、审查失效条件 | [证据约定](.agents/skills/resume-pipeline/references/evidence-contract.md) |
| 命令语法、续跑与缓存失效、规范哈希算法 | [运行与续跑](.agents/skills/resume-pipeline/references/runtime-operations.md) |
| 无 JD 的经历整理流程 | [经历整理参考](.agents/skills/resume-pipeline/references/experience-refinement.md) |
| 内容完整性提示 | [内容完整性参考](.agents/skills/resume-pipeline/references/content-completeness.md) |
| 各格式视觉验收 | [resume-layout](.agents/skills/resume-layout/SKILL.md) |

## 环境与校验

项目通过 Codex CLI 或桌面版加载项目级 `.agents/skills` 和 `.codex/config.toml`。Python 工具要求 3.11 或更新版本。以下命令在仓库根目录的 PowerShell 中执行，并共用一个虚拟环境。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.preflight --text "简历 Resume"
.\.venv\Scripts\python.exe tests/validate.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

预检会报告依赖、字形覆盖及可用的渲染工具。中文导出需要能覆盖正文的字体，可用 `--font` 指定。Poppler 的 `pdftoppm` 用于生成 PDF 页面 PNG；未安装时由随 `pdfplumber` 安装的 pypdfium2 生成同样的逐页图片。

CI 在 Windows 上用 Python 3.11 和 3.12 跑静态校验及合成回归测试。一个 Node 任务从锁文件构建 Web 工作台并运行 Bridge 合同测试。另一个视觉任务以默认模板渲染中英文合成样例，核对报告与实际页面文件，并保留页面供人工检查。实际 Codex 会话中的 Skill 发现、Agent 调用和独立审查仍需在会话中验证。详见[测试说明](tests/README.md)、[CI 与架构规则](docs/architecture/CI.md)、[维护走查与整体验收](docs/architecture/MAINTENANCE.md)与[验证报告](VALIDATION_REPORT.md)。

## 内容与排版工具

每次任务创建 runs/<run-id>/ 子目录，保留输入指纹与各版产物。源文件、正文或事实目录变化会使相关阶段失效；仅换样式保留有效文字审查并重做视觉验收。缓存不能跳过资产验证、来源冲突检查或新文字审核。

岗位定制保留入选经历的用途、个人参与范围、实现方法和验证细节。JD 调整重点；字数只作软提示，短而完整的 bullet 可以保留。指标发现提前，技术与 ATS 检查形成问题清单后统一修订。公开简历参考及边界见 [内容完整性规则](.agents/skills/resume-pipeline/references/content-completeness.md)。

公共工具提供严格 JSON、Schema/引用/快照审查校验、内容质量提示、运行记录与缓存失效、事务保存及 PDF/DOCX 导出。它们不替代模型对语义事实的判断或独立审查授权。新 v2 草稿按 claim ID 排版；旧 v1 继续可校验，升级后需要新审查。

### 模板与导出

| 模板 | 版式 |
| --- | --- |
| [cn-tech-clean](templates/cn-tech-clean.json) | 默认中文。A4 单栏，10.5 pt 正文，日期独立对齐。 |
| [en-classic](templates/en-classic.json) | 默认英文。A4 单栏，11 pt 正文，日期独立对齐。 |
| [cn-v6](templates/cn-v6.json) | 可选中文。居中页头、蓝色栏目条、10.5 pt 正文，教育经历可分别对齐学校、学位和日期。 |

选择 `--template cn-v6` 后，可以用 `--photo` 传入明确选定的 JPEG 或 PNG。模板和照片的变更沿用现有文字审查，需重新检查页面。改动正文或阅读顺序则需要重新审查。

正式导出需要与当前草稿绑定的 `PASS` 审查，待审任务可以用 `--preview` 生成带标记的预览。导出目录包含 PDF、可编辑 DOCX、`presentation-report.json`，以及工具可用时生成的页面 PNG。仓库自带 DOCX 转换器 `scripts/presentation/docx_convert.py`，本地 Web 桥接默认使用它，把 DOCX 转成 PDF 并检查其页面；`RESUMEAGENT_DOCX_CONVERTER` 可改指向其他兼容转换器（例如 LibreOffice 的 `soffice.com`），命令行则用 `--converter` 指定。未配置转换器时，DOCX 的视觉状态为 `UNVERIFIED`。交付前需对相应格式逐页验收。详见[运行与续跑](.agents/skills/resume-pipeline/references/runtime-operations.md)和[排版 Skill](.agents/skills/resume-layout/SKILL.md)。

### 用合成样例试跑 V6

在仓库根目录运行下列命令。示例使用[仓库自带的合成资料](workspace.example/resume-demo/README.md)，每次试跑使用新的输出目录。

```powershell
$demo = 'workspace.example/resume-demo/cn'
.\.venv\Scripts\python.exe -m scripts.render_resume `
  --draft "$demo/synthetic-draft.json" `
  --catalog "$demo/synthetic-catalog.json" `
  --review "$demo/synthetic-review.json" `
  --template cn-v6 `
  --output-dir workspace/outputs/template-preview-v6 `
  --preview
```

V6 写作和排版的后续验收安排见[迭代方案](docs/architecture/RESUME_QUALITY_V6_PLAN.md)。

## 上游来源与许可证

本项目改写并适配了 [ResumeSkills](https://github.com/Paramchoudhary/ResumeSkills) 和 [resume-tailoring-skill](https://github.com/varunr89/resume-tailoring-skill) 的部分流程与写作指导。来源版本、版权信息和 MIT 声明见 `THIRD_PARTY_NOTICES.md`。当前仓库没有项目级 LICENSE；公开分发前请维护者为本项目选择并添加适用许可证。

