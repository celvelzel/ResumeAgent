# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

ResumeAgent 面向使用 Codex 的求职者，适用于平时梳理和维护个人经历，也适用于拿到具体职位描述后准备投递材料。技术岗位是仓库示例，流程也面向其他岗位。

## Product Purpose

帮助求职者把散落的经历和佐证整理成可复用的材料，并在投递时选出与岗位相关且有依据的内容。求职者应能核对简历里的关键陈述、补充重要缺失信息，并在通过审查后获得可阅读的 PDF 和可编辑的 DOCX。

## Positioning

ResumeAgent 将经历整理、按岗位选材和文档排版串成一条可追溯的工作流。候选人材料和用户明确确认支持简历中的事实，职位描述（JD）帮助判断取舍。每条关键陈述可追溯到来源，审查结果绑定具体文稿版本，可复用的经历资产要通过相同的版本校验。[证据约定](.agents/skills/resume-pipeline/references/evidence-contract.md)

## Operating Context

- 当前版本由 Windows 本机 Web 工作台（`apps/web` + `apps/bridge`）驱动，在浏览器内完成多轮对话、事实确认、审查授权、续跑和文档导出；同一工作流仍可在 Codex 桌面版或 CLI 中通过 `$resume-pipeline` 使用。两条入口共用 Skills 与本地 Python 工具。[项目说明](README.md) · [Web 开发计划](docs/architecture/WEB_DEVELOPMENT_PLAN.md)
- 整理经历可以直接使用候选人材料，无需 JD。岗位定制根据 JD 选择和组织经历，并在证据不足且会影响关键表述时请用户确认。工作过程中可复用仍有效的已确认事实和已审查经历。[工作流说明](.agents/skills/resume-pipeline/SKILL.md)
- 原始候选人材料和 JD 默认只读。个人资料和生成结果默认存放在 Git 忽略的 `workspace/`，共享演示与测试使用 `workspace.example/` 中的合成材料。[工作区规则](AGENTS.md)

## Capabilities and Constraints

- 支持中英文简历排版及 PDF、可编辑 DOCX 导出。交付前按格式检查实际页面。当前环境缺少 DOCX 转换器时，DOCX 的视觉状态保持未验证。[排版与验收](.agents/skills/resume-layout/SKILL.md)
- 默认单代理执行。独立审查需要用户对本次任务明确授权。没有适用于当前版本的审查通过结果时，可生成标记为待审的预览。正式导出和自动保存可复用经历遵循各自的审查门槛。[项目规则](AGENTS.md) · [工作流说明](.agents/skills/resume-pipeline/SKILL.md)
- 简历正文或阅读顺序发生变化时，重新审查内容。只调整版式或替换已明确选定的照片时，可沿用有效的文字审查并重新验收页面。[运行与续跑](.agents/skills/resume-pipeline/references/runtime-operations.md) · [排版与验收](.agents/skills/resume-layout/SKILL.md)

## Evidence on Hand

- 仓库提供中英文合成草稿、来源记录、待审回执和可运行的导出示例，可用于展示流程和检查排版。公开示例标明其合成性质。[导出样例](workspace.example/resume-demo/README.md)

## Product Principles

1. 先保证事实有来源，再优化岗位相关性、表达和招聘系统（ATS）的可读性。缺失的职责、技能与指标应省略或向用户确认。
2. 保留用户已经确认且没有冲突的事实，只在关键判断依然缺少依据时提问。
3. 让审查结果、对应文稿版本和正文来源都可核对。让用户看得出产物处于预览、待审还是可正式交付的状态。
4. 用求职者实际会阅读、编辑或提交的格式检查交付质量。
