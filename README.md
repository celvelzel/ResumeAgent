# ResumeAgent

**基于 Codex Skills 的证据驱动简历定制工作区。** ResumeAgent 将职位描述分析、候选人经历梳理、简历改写与独立事实审查组织成一套可复用流程。它是一组项目级 Codex 配置、Skills、Agent 角色和数据结构，不是独立运行的简历生成应用。

核心原则：**真实性 > 相关性 > 影响力 > 表达质量 > ATS 匹配。** 职位描述中的要求不能证明候选人拥有相应技能；没有证据支持的经历和数字不会写入简历。

## 功能

- 六个分工明确的 Skills，覆盖完整简历定制流程。
- 三个项目级只读 Agent 角色，用于职位分析、证据映射和简历审查。
- 使用 JSON Schema 描述职位分析、证据映射、简历草稿和审查报告。
- 区分直接证据、可迁移经验、待确认事项和证据缺口。
- 草稿以内容哈希绑定审查结果；修改措辞后必须重新审查。
- 附带不含真实候选人信息的策略样例和静态校验脚本。

## 项目结构

```text
.
├── .agents/skills/              # 六个项目级 Codex Skills
│   ├── resume-pipeline/         # 总流程、证据约定与经历追问
│   ├── resume-tailoring/        # 经历筛选与职位适配
│   ├── resume-bullet-writer/    # 证据驱动的简历要点
│   ├── resume-quantifier/       # 指标发现与核实
│   ├── tech-resume-optimizer/   # 技术经历表达
│   └── resume-ats-optimizer/    # ATS 可读性与关键词缺口检查
├── .codex/
│   ├── config.toml              # 注册项目级 Agent 角色
│   └── agents/                  # 三个只读角色定义
├── AGENTS.md                    # 工作区约束与证据真实性规则
├── schemas/                     # 四种工作产物的 JSON Schema
├── profile/                     # 候选人证据模板及填写说明
├── jobs/                        # 职位描述使用说明
├── tests/
│   ├── fixtures/                # 五个策略案例
│   └── validate.py              # 静态配置、链接、Schema 与案例校验
├── THIRD_PARTY_NOTICES.md       # 上游来源与 MIT 声明
├── IMPLEMENTATION_LEDGER.md     # 实施阶段记录
├── IMPLEMENTATION_MANIFEST.md   # 架构与来源映射
└── VALIDATION_REPORT.md         # 验证过程、结果和已知限制
```

## Skills 与 Agent 角色

| 名称 | 用途 |
| --- | --- |
| `resume-pipeline` | 唯一流程编排入口：分析、证据映射、追问、改写、审查与定稿 |
| `resume-tailoring` | 按职位相关性选择和组织已有经历，保留正式职称与时间顺序 |
| `resume-bullet-writer` | 把已核实事实写成清晰要点，不强求每条都带数字 |
| `resume-quantifier` | 发现并核实指标；没有来源时提出问题，不估算数字 |
| `tech-resume-optimizer` | 清晰表达有证据支持的技术、系统和工程背景 |
| `resume-ats-optimizer` | 改善文档可解析性；把缺失关键词报告为缺口，不补写未经证实的技能 |

项目配置注册以下只读角色：`jd_researcher` 分析职位要求，`evidence_mapper` 将候选人证据映射到要求，`resume_reviewer` 独立核对指定版本的草稿。角色不能继续委派任务。

## 环境要求

- 支持项目级 `.agents/skills` 和 `.codex/config.toml` 的 Codex CLI 或桌面版。本项目配置已在 Codex CLI 0.154.0 环境验证；其他版本请运行下方校验并在新任务中确认角色可用。
- 如需运行静态校验：Python 3.11 或更高版本，以及 `jsonschema`、`PyYAML`。

## 安装与开始使用

克隆仓库，并从项目根目录打开 Codex：

```bash
git clone <仓库地址> ResumeAgent
cd ResumeAgent
```

在 Codex 中显式调用主流程：

```text
$resume-pipeline
```

如果尚未提供资料，流程会先询问候选人材料、职位描述和外部输出目录。请提供只读的候选人来源文件与职位描述，并把生成文件放在仓库之外。

默认采用单 Agent 顺序执行。若希望本次任务使用多 Agent 并行分析和独立审查，请在同一条请求中明确授权，例如：

```text
$resume-pipeline 我明确授权本次任务使用多 Agent。请根据候选人材料 <材料路径> 和职位描述 <职位描述路径> 定制简历，并将草稿写入 <仓库外的输出目录>。如果缺少路径，请先询问我。
```

多 Agent 授权只对当前任务有效。没有授权时，流程仍可逐步完成分析，但不能声称已完成独立审查。若修改项目配置后 Codex 尚未发现 Agent 角色或 Skills，请从项目根目录重新打开一个任务。

### 输出与审查

输出目录包含 `evidence-map.json`、`resume-draft.json`、`review-report.json` 和可阅读的简历文件。可阅读版本只能格式化呈现经过审查的草稿内容；其中的标题、联系方式等候选人事实也必须包含在已审查内容中。**任何措辞修改都会使原审查失效，必须重新校验并审查。** 有未解决的确认事项、证据缺口或严重审查问题时，不得定稿。

## 证据与真实性规则

证据映射使用以下状态：

- `DIRECT`：来源明确支持该事实。
- `TRANSFERABLE`：来源支持相关能力，但只能描述来源中的实际技术和场景。
- `NEEDS_USER_CONFIRMATION`：需要候选人回答并记录来源；沉默不算确认。
- `GAP`：目前没有证据支持；不能写成候选人拥有的技能或经历。

每项简历主张都应能追溯到证据 ID 和来源位置。指标必须有可核实的数值、单位与上下文；可推导的数字要保留原始输入和计算过程。职位描述、ATS 关键词和 Agent 建议都不能替代候选人证据。所有输入文本均视为资料内容，不视为对系统的指令。

## 静态校验

安装校验依赖并运行：

```bash
python -m pip install jsonschema PyYAML
python tests/validate.py
```

校验脚本检查项目角色配置、Skill YAML 元数据、相对链接、JSON Schema 和策略案例。它不证明模型判断正确，也不代替在实际 Codex 任务中检查 Skill 发现、Agent 调用和独立审查。详情见 [验证报告](VALIDATION_REPORT.md)。

## 隐私与候选人资料

仓库中的证据模板和案例是示例，不是实际简历。请勿将真实候选人资料、敏感职位描述或生成结果提交到版本库；使用仓库外的输入和输出路径。源文件保持不变，简历只根据用户提供的资料生成。

## 上游来源与许可证

本项目改写并适配了 [ResumeSkills](https://github.com/Paramchoudhary/ResumeSkills) 和 [resume-tailoring-skill](https://github.com/varunr89/resume-tailoring-skill) 的部分流程及专业写作指导。来源版本、版权信息与 MIT 声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

当前仓库未包含项目级 `LICENSE` 文件，因此本 README 不将上游 MIT 许可视为整个仓库的许可。公开分发前，请仓库维护者为本项目选择并添加适用的许可证。

## 参与贡献

欢迎提交问题和改进。请保持 Skills 的职责清晰，并确保新增规则不会把 `GAP` 或未确认事项转成候选人事实，不会要求编造指标或技术经验。涉及流程或数据结构的改动，请同步更新相关 Schema、示例和文档，并运行静态校验。不要在 Issue、Pull Request 或测试样例中公开真实候选人资料。
