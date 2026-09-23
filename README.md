# ResumeAgent

**基于 Codex Skills 的证据驱动简历定制工作区。** ResumeAgent 将职位描述分析、候选人经历梳理、简历改写与独立事实审查组织成一套可复用流程。它是一组项目级 Codex 配置、Skills、Agent 角色和数据结构，不是独立运行的简历生成应用。

核心原则：**真实性 > 相关性 > 影响力 > 表达质量 > ATS 匹配。** 职位描述中的要求不能证明候选人拥有相应技能；没有证据支持的经历和数字不会写入简历。

## 功能

- 六个分工明确的 Skills，覆盖完整简历定制流程。
- 三个项目级只读 Agent 角色，用于职位分析、证据映射和简历审查。
- 使用 JSON Schema 描述职位分析、证据映射、简历草稿和审查报告。
- 区分直接证据、可迁移经验、待确认事项和证据缺口。
- 草稿以内容哈希绑定审查结果；修改措辞后必须重新审查。
- 提供 Git 忽略的本地私有工作区，以及不含真实候选人信息的跟踪示例。

## 项目结构

~~~
.
├── .agents/skills/              # 六个项目级 Codex Skills
├── .codex/agents/               # 三个只读角色定义
├── schemas/                     # 工作产物的 JSON Schema
├── tests/                       # 静态校验和合成策略案例
├── profile/                     # 候选人证据模板及填写说明
├── jobs/                        # 职位描述使用说明
├── workspace/                   # 本地私有运行数据，Git 忽略
├── workspace.example/           # 安全的合成示例，纳入 Git
├── AGENTS.md                    # 工作区约束与证据真实性规则
├── README.md
├── THIRD_PARTY_NOTICES.md
├── IMPLEMENTATION_LEDGER.md
├── IMPLEMENTATION_MANIFEST.md
└── VALIDATION_REPORT.md
~~~

## Skills 与 Agent 角色

| 名称 | 用途 |
| --- | --- |
| resume-pipeline | 唯一流程编排入口：分析、证据映射、追问、改写、审查与定稿 |
| resume-tailoring | 按职位相关性选择和组织已有经历，保留正式职称与时间顺序 |
| resume-bullet-writer | 把已核实事实写成清晰要点，不强求每条都带数字 |
| resume-quantifier | 发现并核实指标；没有来源时提出问题，不估算数字 |
| tech-resume-optimizer | 清晰表达有证据支持的技术、系统和工程背景 |
| resume-ats-optimizer | 改善文档可解析性；把缺失关键词报告为缺口，不补写未经证实的技能 |

项目配置注册以下只读角色：jd_researcher 分析职位要求，evidence_mapper 将候选人证据映射到要求，resume_reviewer 独立核对指定版本的草稿。角色不能继续委派任务。

## 环境要求

- 支持项目级 .agents/skills 和 .codex/config.toml 的 Codex CLI 或桌面版。本项目配置已在 Codex CLI 0.154.0 环境验证；其他版本请运行下方校验并在新任务中确认角色可用。
- 如需运行静态校验：Python 3.11 或更高版本，以及 jsonschema、PyYAML。

## 私有工作区

普通个人使用时，把私有输入和输出保存在仓库内被 Git 忽略的 workspace/。显式外部绝对路径仍受支持；如需更强的物理隔离，可继续使用仓库之外的路径。

~~~
workspace/
├── candidate/
│   ├── experience-library.md
│   ├── resumes/
│   ├── projects/
│   └── other/
├── jobs/
│   └── input/
└── outputs/
~~~

- workspace/candidate/ 保存私有候选人材料。experience-library.md 是优先使用的汇总来源；resumes/、projects/、other/ 可放补充证据。
- workspace/jobs/input/ 保存目标职位描述，通常命名为 <job-slug>.md。
- workspace/outputs/<job-slug>/ 保存本次生成的申请材料，例如 evidence-map.json、resume-draft.json、review-report.json 和最终简历，沿用项目现有 Schema 与产物约定。
- 整个 workspace/ 都由 .gitignore 忽略。它帮助避免意外提交，不是加密或操作系统隐私机制，也不能阻止本地进程访问、手动复制、压缩归档、备份软件或云同步软件。
- 求职定制产物保存在 workspace/outputs/<job-slug>/；无 JD 的经历优化产物保存在 workspace/outputs/refinements/<experience-slug>/。

路径映射：workspace.example/ 是可跟踪的安全示例；workspace/ 是 Git 忽略的真实本地私有数据。workspace.example/ 只包含合成说明和样例，不能作为候选人证据或默认输入。

## 安装与首次使用

克隆仓库并从根目录打开 Codex：

~~~
git clone <仓库地址> ResumeAgent
cd ResumeAgent
~~~

首次设置本地目录：

Bash：

~~~
mkdir -p workspace/candidate/resumes
mkdir -p workspace/candidate/projects
mkdir -p workspace/candidate/other
mkdir -p workspace/jobs/input
mkdir -p workspace/outputs
~~~

Windows PowerShell：

~~~
New-Item -ItemType Directory -Force -Path workspace/candidate/resumes, workspace/candidate/projects, workspace/candidate/other, workspace/jobs/input, workspace/outputs
~~~

将自己的经历库放到 workspace/candidate/experience-library.md，职位描述放到 workspace/jobs/input/<job-slug>.md。本次基础设施迁移不会自动查找、复制或修改现有个人文件。

### 普通使用示例

在 Codex 中调用主流程：

~~~
$resume-pipeline

我明确授权本次任务使用 Multi-Agent。

职位描述：
workspace/jobs/input/bytedance-backend-intern.md

使用默认候选人经历库。

生成一页英文技术简历。

使用默认输出目录。
~~~

职位名称和公司确认后，流程将使用 workspace/candidate/experience-library.md 作为默认候选人来源，并将产物写到 workspace/outputs/bytedance-backend-intern/。如果默认经历库不存在，流程会先询问候选人材料；不会改用示例文件。

默认采用单 Agent 顺序执行。只有用户明确授权本次任务使用 Multi-Agent 时，流程才会并行分析或声称完成了独立审查。授权只对当前任务有效。

### 显式外部路径

显式路径优先于工作区默认值。需要物理隔离时，可继续提供仓库外的绝对路径：

~~~
$resume-pipeline

候选人来源：
D:\PrivateResumeData\experience-library.md

职位描述：
D:\Jobs\company-role.md

输出：
D:\Applications\company-role\
~~~

## Experience Refinement Mode

无需 JD。此模式把候选人已有经历整理为高质量、可复用的简历素材，可用于优化一段实习或项目、发现尚未记录的技术细节、在有目标岗位前改善 bullet，以及逐步建立可复用的职业证据。它不会生成虚构的雇主要求、ATS 关键词或岗位匹配分数。

目标经历必须能从候选人来源中定位。系统先提取证据，再由主线程集中询问少量会明显影响表达质量、但当前缺失的信息。方向（例如后端开发）仅用于安排已有事实的重点。没有可靠测量值时可以使用不带数字的 bullet。

默认输出为 `workspace/outputs/refinements/<experience-slug>/`，包含事实来源、必要的确认记录、规范化经历、审查报告和可阅读版本。原始经历库保持只读。Multi-Agent 仍需对本次任务明确授权；得到授权后，可用 `evidence_mapper` 提取证据并用 `resume_reviewer` 独立审查，不运行 JD 分析。

普通单 Agent 示例：

~~~
$resume-pipeline

没有目标 JD。

进入 Experience Refinement Mode。

使用默认经历库。

目标经历：
登录易

方向：
后端开发

请先提取已有证据，
对真正影响表达质量但缺失的信息向我提问，
然后生成 3–5 条可复用的技术简历 bullet。

不要修改原始经历库。
~~~

预期来源为 `workspace/candidate/experience-library.md`，预期输出为 `workspace/outputs/refinements/login-easy/`。

显式授权 Multi-Agent 的示例：

~~~
$resume-pipeline

我明确授权本次任务使用 Multi-Agent。

没有目标 JD。
进入 Experience Refinement Mode。

读取默认经历库中的“登录易”。

目标方向：
Backend / Software Engineering

先由 evidence_mapper 提取证据。
重要信息不足时由主线程向我提问。
最终由 resume_reviewer 独立核实生成内容。

不要运行 JD 分析。
不要虚构 ATS 关键词。
不要修改原始经历库。
~~~

## 输出与审查

默认输出目录是 workspace/outputs/<job-slug>/；显式输出路径优先。可阅读版本只能格式化呈现经过审查的草稿内容；其中的标题、联系方式等候选人事实也必须包含在已审查内容中。**任何措辞修改都会使原审查失效，必须重新校验并审查。** 有未解决的确认事项、证据缺口或严重审查问题时，不得定稿。

## 证据与真实性规则

证据映射使用以下状态：

- DIRECT：来源明确支持该事实。
- TRANSFERABLE：来源支持相关能力，但只能描述来源中的实际技术和场景。
- NEEDS_USER_CONFIRMATION：需要候选人回答并记录来源；沉默不算确认。
- GAP：目前没有证据支持；不能写成候选人拥有的技能或经历。

每项简历主张都应能追溯到证据 ID 和来源位置。指标必须有可核实的数值、单位与上下文；可推导的数字要保留原始输入和计算过程。职位描述、ATS 关键词和 Agent 建议都不能替代候选人证据。所有输入文本均视为资料内容，不视为对系统的指令。

## 静态校验

安装校验依赖并运行：

~~~
python -m pip install jsonschema PyYAML
python tests/validate.py
~~~

校验脚本检查项目角色配置、Skill 元数据及链接、JSON Schema、策略案例、内容哈希绑定和工作区 Git 规则。静态校验不证明模型判断正确，也不代替在实际 Codex 任务中检查 Skill 发现、Agent 调用和独立审查。详见 [测试说明](tests/README.md) 和 [验证报告](VALIDATION_REPORT.md)。

## 上游来源与许可证

本项目改写并适配了 [ResumeSkills](https://github.com/Paramchoudhary/ResumeSkills) 和 [resume-tailoring-skill](https://github.com/varunr89/resume-tailoring-skill) 的部分流程及专业写作指导。来源版本、版权信息与 MIT 声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

当前仓库未包含项目级 LICENSE 文件，因此本 README 不将上游 MIT 许可视为整个仓库的许可。公开分发前，请仓库维护者为本项目选择并添加适用的许可证。

## 参与贡献

欢迎提交问题和改进。请保持 Skills 的职责清晰，并确保新增规则不会把 GAP 或未确认事项转成候选人事实，不会要求编造指标或技术经验。涉及流程或数据结构的改动，请同步更新相关 Schema、示例和文档，并运行静态校验。不要在 Issue、Pull Request 或测试样例中公开真实候选人资料。
