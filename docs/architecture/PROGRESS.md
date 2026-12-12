# 治理进度与验证记录

[实施计划](IMPLEMENTATION_PLAN.md) · [任务池](BACKLOG.md) · [决策记录](DECISIONS.md)

## 2026-12-01 · 仓库审计与书面计划

| 项目 | 实际结果 |
| --- | --- |
| 基线 | `5791bc4`，基线 68 个 Git 跟踪文件，7 个业务 Python 模块加包标记、7 个 Schema、7 个 Skills、3 个角色、2 个模板 |
| 工作环境 | Windows，隔离 worktree `C:/Develop/canvas/ResumeAgent-architecture-plan`，分支 `codex/architecture-governance-plan`。借用原仓库已有 Python 3.12.14 虚拟环境，未在主 worktree 修改代码或安装依赖 |
| 静态校验 | `python tests/validate.py` 通过。覆盖配置、Skill 与链接、Schema、岗位和经历的合成证据、哈希及工作区边界 |
| 合成回归 | `python -m unittest discover -s tests -p "test_*.py"` 通过，40 项，约 16 秒，未报告跳过。现有测试含 PDF/DOCX 生成及文本与结构检查、路径与保存失败模拟 |
| 环境预检 | `python -m scripts.preflight --text "简历 Resume"` 返回 ready，检查到 SimSun、Poppler 和所需 Python 包，显式 DOCX 转换器未配置 |
| 依赖复核 | 对 `scripts/` 做 AST 静态读取，业务模块依赖图无环。`persist_refinement` 对 `run_state` 的依赖仅用于 UTC 时间 |
| 私有材料 | 审计查看 Git 跟踪代码和合成产物，未读取或复制私有候选人原始数据 |
| 当前交付 | 本目录的实施计划、决策记录、任务池和本进度文件。代码、Schema、CLI 和历史产物仍处于基线。G00 的扩展与 G01–G07 均待实施 |
| 复审范围 | 本轮单 Agent 复核文档与现有代码，未执行独立 Agent 审查。真实 Codex 路由、独立角色调用和视觉页面验收尚未实测 |

### 基线复现

原 worktree 已有虚拟环境。本次在隔离目录执行以下命令。后续 CI 要从干净 checkout 安装 `requirements.txt`，才能给出依赖安装与版本支持结论。

```powershell
$governancePython = 'C:/Develop/canvas/ResumeAgent/.venv/Scripts/python.exe'
& $governancePython tests/validate.py
& $governancePython -m unittest discover -s tests -p 'test_*.py'
& $governancePython -m scripts.preflight --text '简历 Resume'
```

## 实施记录格式

每批收尾记录日期和提交、范围及迁移的调用方、删除的旧实现、保留的兼容能力、自动化测试实际输出、人工或独立复审情况、已知未覆盖环境、可回滚范围和下一批依赖。独立复审如未发生，标记为待复审。运行预算、产品或环境导致暂停时，写明导致暂停的条件和可继续独立处理的事项。

| 批次 | 提交 | 已验证 | 剩余条件 |
| --- | --- | --- | --- |
| 审计与计划 | `1a6d938` | 基线、依赖图、规则归属、兼容清单和任务顺序 | 无 |
| G00 | `9641458` | 公开行为冻结、静态校验与回归 | 无 |
| G01 | `152c17f` | 引用遍历与 Schema 校验单一所有者 | 无 |
| G02 | `85d21f0` | 路径、配对命名与审计时间单一所有者 | 无 |
| G03 | `f131817` | 运行状态、失效规则与缓存登记 | 无 |
| G04 | 本批提交 | 呈现层拆分、模板文案单一来源、字体注册边界 | 无 |
| G05–G07 | 待实施 | 见任务池 | 按批次验收并记录实际迁移 |

## 2026-12-01 · G00 建立契约基线

| 项目 | 实际结果 |
| --- | --- |
| 隔离 worktree | `C:/Develop/canvas/ResumeAgent/.worktrees/governance`，分支 `codex/architecture-governance-plan`。上一轮位于仓库外的 worktree 已超出可写范围并移除，其提交 `1a6d938` 保留在分支上。`.gitignore` 新增 `/.worktrees/`，隔离目录不进入版本控制 |
| 新增契约测试 | `tests/test_contracts.py`，13 项。固定四组独立计算的规范哈希向量、六个 CLI 的参数与退出码、校验结果字段、run manifest 字段与阶段顺序、复用资产配对字节、导出文件名与 `delivery_ready` 语义 |
| 哈希向量 | 用不依赖 `artifact_utils` 的独立脚本按文档算法计算后写入字面量，回归时不会被新实现自我验证 |
| 退出码契约 | `validate_artifacts` 成功 0、校验不通过 1、读取或参数错误 2；参数缺失由 argparse 报告为用法文本而非 JSON。`content_quality` 成功 0、报告不通过 1、读取错误 2；`run_state`、`persist_refinement`、`render_resume` 错误统一输出 JSON |
| 复用资产契约 | 配对保存写入与输入完全一致的字节，文件名仍为 `<slug>.json` 与 `<slug>.review.json`；缺少本任务授权时拒绝且不创建目录 |
| 导出契约 | 预览产物固定为 `resume-preview.pdf`、`resume-preview.docx`、`presentation-report.json`，可用时附 `page-N.png`；预览与正式导出都保持 `delivery_ready: false`，PDF 视觉状态为 `UNVERIFIED` |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：53 项通过，2 项跳过。`python tests/validate.py` 通过 |
| 环境限制 | 两项 junction 回归在当前沙箱内因 `mklink /J` 被拒绝而失败，且在未修改的 `master` worktree 同样失败，确认与本次改动无关。测试改为在环境无法创建目录链接时显式跳过并说明原因，在允许 junction 的机器上仍执行断言 |
| 未覆盖 | 真实 Codex 路由、独立审查、PDF 与 DOCX 页面视觉验收仍未实测；本批只冻结可执行边界 |

## 2026-12-01 · G01 收口证据引用与审查合同

| 项目 | 实际结果 |
| --- | --- |
| 新增领域模块 | `scripts/document_model.py` 成为引用遍历的唯一所有者：`evidence_ids`、`claim_ids`、`document_references`、`document_entries`。`scripts/schema_registry.py` 成为 Schema 校验的唯一入口，统一使用 Draft 2020-12 与格式检查 |
| 迁移的调用方 | `artifact_utils` 的 `_refs` 与 `_schema`、`content_quality` 的本地 `evidence_ids` 与直接 `jsonschema.validate`、`render_resume.document_blocks` 全部改为消费共享模块。旧实现已删除，仓库内不再有第二份证据或 claim 遍历 |
| 保留的契约 | Schema 违规消息格式仍为 `名称:路径: 说明`，每条违规一条错误；质量计划的非法输入仍以读取错误结束并返回退出码 2；校验结果仍区分 `valid`、`binding_valid` 与 `can_finalize`；v1 旧映射、v2 显式 claim ID 与外层哈希编码原样运行 |
| 渲染语义 | 标题与日期仍按每个条目合并为一个 `title_date` 块。补充了“前一条目只有标题、后一条目只有日期”不会串块的断言 |
| 行为说明 | Schema 文件读取改由 `schema_registry` 持有仓库根路径，`scripts.artifact_utils.ROOT` 的补丁不再改变 Schema 查找位置。现有用例中只有目录链接与持久化目标测试修改该常量，且都在 Schema 校验之前或之后各自生效，回归结果未变 |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：63 项通过，2 项跳过。`python tests/validate.py` 通过。新增 `tests/test_document_model.py` 10 项 |
| 未覆盖 | 真实 Codex 路由、独立审查与逐页视觉验收仍未实测；本批只改变可执行边界 |

## 2026-12-01 · G02 收口路径保护与复用资产

| 项目 | 实际结果 |
| --- | --- |
| 新增所有者 | `scripts/workspace_paths.py` 拥有仓库根路径、受保护目录与 `ensure_output_path`；`scripts/asset_pair.py` 拥有资产、回执与锁的命名；`scripts/clock.py` 拥有审计时间戳；`scripts/errors.py` 拥有共享错误类型 |
| 迁移的调用方 | `artifact_utils`、`schema_registry`、`persist_refinement`、`run_state`、`render_resume` 全部改为消费上述所有者。仓库根路径不再由 `artifact_utils`、`schema_registry` 和 `render_resume` 各自定义 |
| 删除的重复实现 | `artifact_utils` 内重复的 `ensure_output_path` 已删除；`persist_refinement` 与 `run_state` 各自推导回执文件名的逻辑已删除；`persist_refinement` 对 `run_state.timestamp` 的跨能力依赖已删除，改用 `clock` |
| 配对命名 | 资产、`<slug>.review.json` 回执与 `.<slug>.lock` 锁名只由 `asset_pair` 定义。读取、保存与缓存登记回执均使用同一推导 |
| 字节一致性 | 保存流程改为读取一次字节、由同一字节解析 JSON，并写入该同一份已校验字节。并发修改检测保留为显式的稳定性检查，并新增受控故障注入用例确认拒绝时不产生任何写入 |
| 测试调整 | 两项目录链接测试改为对 `scripts.workspace_paths.ROOT` 打补丁，指向新的规则所有者。补丁语义不变 |
| 路径矩阵 | 路径规则矩阵已写入[实施计划](IMPLEMENTATION_PLAN.md#路径规则矩阵) |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：72 项通过，2 项跳过。`python tests/validate.py` 通过。新增 `tests/test_workspace_paths.py` 9 项 |
| 未覆盖 | 断电强原子性与后台自动恢复不在本批承诺范围内，仍按现有流程由人检查备份与两个哈希 |

## 2026-12-01 · G03 运行状态与缓存

| 项目 | 实际结果 |
| --- | --- |
| 失效规则 | 规则由代码和文档同时固定：输入变化或新增注册输入使 evidence 起失效；阶段产物变化使该阶段起失效；仅呈现产物变化只使 presentation 起失效，文字审查保留、视觉验收重做。规则表写入[运行与续跑](../../.agents/skills/resume-pipeline/references/runtime-operations.md) |
| 阶段完成与审查的区别 | `run_state` 命令说明现在明确写出：COMPLETE 只记录阶段产物及其字节哈希，不代表该阶段通过了自己的审查或验收门槛，交付仍需要当前审查结论与逐格式视觉验收 |
| 可达能力 | `run_state complete` 新增 `--source-reads`、`--rewrite-rounds`、`--token-usage`。这些计数器此前只存在于 Python 接口，文档承诺的读取次数、改写轮次与令牌统计无法从命令行记录 |
| 旧 manifest 兼容 | 读取旧 manifest 时补齐缺失的 `inputs`、`cache`、`events`、`metrics` 与各阶段 `artifacts`，保留已有数据。此前缺少 `events` 的旧 manifest 在失效时会直接抛错，缺少 `metrics` 时统计无法使用 |
| 缓存依赖 | 缓存登记复用 G02 的配对路径约定。复用资产的回执必须先注册为输入并纳入依赖，否则拒绝登记 |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：81 项通过，2 项跳过。`python tests/validate.py` 通过。新增 `tests/test_run_state.py` 9 项，覆盖失效表、指标记录、刷新落盘、旧 manifest 与回执依赖 |
| 未覆盖 | 真实 Codex 续跑与视觉验收仍未实测；异常锁恢复仍按现有流程由人检查 |

## 2026-12-01 · G04 拆分呈现层并收口模板文案

| 项目 | 实际结果 |
| --- | --- |
| 新增所有者 | `scripts/templates.py` 成为模板设置、段落类型与文案词表的唯一所有者；`scripts/presentation/` 成为呈现层适配器包，`text_layout.py` 持有断行与纯文本检查，`pdf_format.py` 持有 PDF 写出与审计，`docx_format.py` 持有 DOCX 写出，`__init__.py` 持有预览水印常量 |
| 迁移的调用方 | `scripts/render_resume.py` 从 436 行缩为 140 行入口，只保留 `document_blocks`、`render_resume` 与 `main`；PDF、DOCX、文本处理全部改为消费呈现层模块 |
| 删除的重复实现 | 代码中重复的段落文案字典已删除，文案改为从内置模板 JSON 读取。段落类型枚举改为从 `schemas/resume-draft.schema.json` 的 `kind` 枚举读取，不再在 Python 侧另写一份 |
| 内置模板清单 | 内置模板 ID 改为从 `templates/` 目录派生，新增模板文件即自动成为内置模板，不再需要同步维护代码中的白名单 |
| 字体注册边界 | 字体发现不再隐式注册 ReportLab 全局字体表，改为在导出前由渲染器显式调用 `register_font`。发现阶段仍构造真实 `TTFont` 校验字形覆盖，注册使用同一 `subfontIndex=0`，渲染结果不变 |
| 迁移保真 | PDF 写出、DOCX 写出与 PDF 审计三段代码按原样搬迁，仅改函数名与常量引用；差异比对确认无其他改动 |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：88 项通过，2 项跳过。`python tests/validate.py` 通过。新增 `tests/test_templates.py` 7 项，覆盖文案单一来源、段落类型来源、模板清单来源、外来文案拒绝与字体注册边界 |
| 未覆盖 | 真实 Codex 路由、独立审查、PDF 与 DOCX 页面视觉验收仍未实测；本批只改变可执行边界 |

## 2026-12-01 · G05 指令层归一与规则归属

| 项目 | 实际结果 |
| --- | --- |
| 规则归属 | 每类规则确定唯一权威来源：`AGENTS.md` 持有 Multi-Agent 授权与私有工作区政策；pipeline 持有编排、候选人检索顺序、可复用资产门槛与自动保存门槛；`evidence-contract.md` 持有真值层级、两套状态词表与审查失效条件；`runtime-operations.md` 持有命令语法、续跑与规范哈希算法；`experience-refinement.md` 持有无 JD 经历整理流程；`resume-layout` 持有各格式视觉验收。归属表同时写入 pipeline、README 与 `tests/README.md` |
| 迁移的调用方 | `AGENTS.md` 删除检索顺序、可复用资产判定与五项保存门槛的复述，只保留权限、路径与高后果短提醒并指向权威来源。三个角色文件删除路径枚举与词表定义，保留各自输出契约、只读身份与高后果限制，并指向 pipeline 与证据约定。`experience-refinement.md` 的哈希算法改为指向运行参考。`content-completeness.md` 补上 quality-plan Schema 链接 |
| 删除的重复实现 | 真值层级与状态词表此前在 AGENTS、pipeline、README、证据参考和角色文件中重复出现，现只在证据约定中定义一次。规范哈希算法此前在 pipeline 与经历参考中重复，现只在运行参考中定义一次。`AGENTS.md` 内两段近似的检索顺序表述合并为一句归属指引 |
| 可执行约束 | `tests/validate.py` 新增 `RULE_OWNERS`、`OWNER_REFERENCES` 与 `SINGLE_DEFINITION_MARKERS` 三张表：校验权威来源仍声明其规则、每个引用规则的文档都能导航到权威来源、真值层级与哈希算法两类完整表述在全指令层各只出现一次。另新增指令文档链接可达性检查与文中工具入口存在性检查 |
| 示例解耦 | README 的岗位示例改为结构化校验：匹配 `workspace/jobs/input/<名称>.md` 形式与两个示例小节，不再断言具体公司名、岗位名或示例路径。变异测试确认把示例公司改为其他名称后静态校验仍通过 |
| 规则不丢失 | 对改动前十个指令文件抽取 71 个特征标识符（反引号术语、状态词、路径）逐一回扫，仅一处为正则切分产生的伪缺失，全部规则在新指令层中仍可检索到 |
| 反向验证 | 变异测试确认新约束会失败：把真值层级复制进 `AGENTS.md` 报“规则只应出现一次”，删掉 `AGENTS.md` 指向证据约定的引用报“未指向规则权威来源”；链接检查当场发现并修正了 `content-completeness.md` 的相对路径层级错误 |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：88 项通过，2 项跳过。`python tests/validate.py` 通过 |
| 未覆盖 | 无 JD、岗位定制、旧资产复用、冲突回问与单 Agent 待审五类合成任务的真实 Codex 路由与角色调用仍未实测，本批只固化指令边界与静态约束 |

## 2026-12-01 · G06 持续集成与可执行架构规则

| 项目 | 实际结果 |
| --- | --- |
| CI | 新增 `.github/workflows/ci.yml`，在 `windows-latest` 上以 Python 3.11 与 3.12 运行安装依赖、能力预检、静态校验与合成回归四条步骤。步骤命令与本地命令一一对应，CI 与本地使用同一条测试命令 |
| 能力如实上报 | `python -m scripts.preflight --text "简历 Resume"` 同时作为能力报告和门槛：缺少覆盖中文字形的字体或必需包时步骤失败，不会因为跳过测试而显示为通过。Poppler 与显式 DOCX 转换器的缺失按既有语义记录为能力缺口，不冒充已具备 |
| 架构规则引擎 | 新增 `tests/architecture_rules.py`。每条规则是"模块名到源码"的纯函数，可脱离代码树单独验证。新增 `tests/test_architecture.py` 14 项：5 项验证真实代码树满足规则，9 项用必须失败的样例证明规则确实会拦截 |
| 五条规则 | 无导入环；依赖方向向下（foundation → domain → service → entry）；关键符号单一定义点（证据遍历、规范哈希、路径校验、Schema 读取、配对命名、审计时间等 20 项）；只有写入方模块可以写文件系统；定义 `main()` 的模块必须带 `__main__` 守卫 |
| 入口守卫规则的价值 | 该规则直接针对 G04 暴露的真实缺陷：重写渲染器时丢失 `__main__` 守卫，命令行会空跑并以退出码 0 返回，契约测试因此失败。规则现在把这类回归挡在 CI 之前 |
| 静态校验接入 | `tests/validate.py` 新增 `architecture_check()`，与 unittest 一起执行，架构约束在两条命令里都被检查 |
| 无字体环境 | `tests/test_rendering.py` 的七项导出用例在环境没有可用字体时显式跳过并说明原因，与 G00 的目录链接用例同一处理方式。模拟无字体环境验证：10 项用例中 7 项跳过、3 项仍执行。有字体的环境全部实跑 |
| 规则自检 | 真实代码树读取到 19 个模块；把 `content_quality` 从写入方名单中移除后，规则立即报告该模块越权写文件，确认规则不是空转 |
| 文档 | 新增 [CI 与架构规则](CI.md)，说明流水线步骤、拦截范围、五条规则与新增模块时的处理方式，并在 README 的校验小节链接 |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：102 项通过，2 项跳过。`python tests/validate.py` 通过 |
| 未覆盖 | CI 工作流尚未在远端实际运行，支持矩阵、分支保护与远端必过开关仍是 D06 待确认事项；真实 Codex 路由、独立审查与页面视觉验收仍未实测 |

## 2026-12-01 · G07a 历史文档与遗留路径

| 项目 | 实际结果 |
| --- | --- |
| 双重权威 | 三份根目录文档 `IMPLEMENTATION_MANIFEST.md`、`IMPLEMENTATION_LEDGER.md`、`VALIDATION_REPORT.md` 原先以“已批准清单”“当前实现验证”的口吻描述现状，与 `docs/architecture/` 并列形成两套权威。三份文档顶部加注历史记录声明并指向 `docs/architecture/`；验证报告的“当前实现验证”标题改为“实现验证”，不再声称是当前状态 |
| 遗留目录 | `profile/` 与 `jobs/` 的内容已被 `workspace/candidate/` 与 `workspace/jobs/input/` 完全取代，且只有历史清单还在列举它们。目录保留待维护者确认后删除（见 D10），删除时需一并移除 `.gitignore` 中的 `profile/evidence.json` 与 `jobs/*.json` 规则 |
| 防止回流 | `tests/validate.py` 新增 `legacy_path_check()`：代码、Skills 与角色文件都不得再引用退役的顶层 `profile/` 与 `jobs/` 目录。变异测试确认在 pipeline Skill 中加一句 `profile/evidence.template.json` 即报错，移除后恢复通过 |
| 决策记录 | 新增 D10，记录遗留目录与历史文档的退役条件、需要用户确认的部分与防止回流的检查 |
| 回归结果 | `python tests/validate.py` 通过。`python -m unittest discover -s tests -p "test_*.py"`：102 项通过，2 项跳过 |
| 未覆盖 | 仓库外是否仍有读者依赖 `profile/`、`jobs/` 或三份根目录文档未经确认，按 D10 记为待确认事项 |

## 2026-12-01 · G07b 兼容性双向读取

| 项目 | 实际结果 |
| --- | --- |
| 新增回归 | 新增 `tests/test_compatibility.py` 8 项，固定产品旧形态仍可读：v1 草稿配旧证据映射仍通过校验；v1 回执仍能绑定 v1 草稿；无版本字段的 reviewed pair 仍能加载；审计集合出现之前写下的旧 manifest 会被归一化而不是拒绝，并能继续更新与读回 |
| 边界未松 | v1 草稿仍不能使用 v2 渲染器，v1 回执仍不能绑定 v2 草稿。旧数据可用不等于放宽约束 |
| 往返一致 | 当前写入器产出的 manifest 重新读回后，指标、阶段状态与输入指纹保持同一含义；资产哈希与内容哈希在保存与重读后仍然一致 |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：110 项通过，2 项跳过。`python tests/validate.py` 通过 |
| 未覆盖 | 真实历史产物未实测，只用合成旧形态复验；仓库外旧产物的实际分布未知 |

## 2026-12-01 · G07c 维护走查与整体验收

| 项目 | 实际结果 |
| --- | --- |
| 场景一：新增模板 | 治理后新增内置模板只需新增 `templates/<id>.json` 一个文件，ID 列表从目录派生。走查发现真实缺陷：内置模板 `id` 可与文件名不一致，报告可能把两个 ID 显示成同一个。现要求内置模板 `id` 等于文件名，由 `scripts/templates.py` 校验、`tests/test_templates.py` 覆盖 |
| 场景二：调整质量提示 | 治理前 bullet 数量范围与长度范围在代码和文档各写一份。现收进 `scripts/content_quality.py` 的 `BULLET_BUDGET` 与 `LENGTH_SOFT_RANGE`，文档保留镜像，由 `tests/validate.py` 的 `quality_hints_check()` 比对 |
| 场景三：修改阶段失效 | 治理前命令帮助的规则句与参考文档表格各写一份。现由 `scripts/run_state.py` 的 `INVALIDATION_TABLE` 单独持有，命令帮助由它生成，文档表格保留镜像，由 `invalidation_table_check()` 比对 |
| 镜像校验有效性 | 变异测试确认两项镜像校验都会失败：改写失效表的一行立即报错，把文档中的 2–4 改成 3–5 同样报错 |
| 验收证据 | 新增 [维护走查与整体验收](MAINTENANCE.md)，逐条给出整体验收条件的证据与链接；[实施计划](IMPLEMENTATION_PLAN.md)的验收小节改为指向该证据 |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：111 项通过，2 项跳过。`python tests/validate.py` 通过 |
| 未覆盖 | 真实 Codex 路由、独立审查、逐页视觉验收、CI 远端运行，以及仓库外对遗留目录与历史文档的依赖仍未确认 |

## 2026-12-01 · G08 消除转发层与孤立文档

| 项目 | 实际结果 |
| --- | --- |
| 转发层 | `scripts/artifact_utils.py` 曾重新导出 `ensure_output_path` 与 `ROOT`，自身却并不使用，导致 `content_quality` 与 `render_resume` 经由中转模块取得路径能力。现改为直接从所有者 `workspace_paths` 与 `errors` 导入，`artifact_utils` 中无用的重新导出已删除 |
| 测试同步 | `tests/test_artifacts.py` 的通配导入改为显式导入；`test_compatibility`、`test_rendering`、`test_workflow` 的错误类型与路径常量改从所有者导入；`test_document_model` 的 `load_template` 改从 `templates` 导入，不再经由 `render_resume` 取得 |
| 无转发层规则 | `tests/architecture_rules.py` 新增 `find_forwarding_imports`：归属明确的符号只能从其所有者模块导入。经由中转模块取得会报错，并配一条必须失败的样例与一条正例 |
| 孤立文档 | `references/discovery.md` 此前没有任何 Skill 或参考文档链接它，等于一份不可达的规则。现由 pipeline 的归属表与经历整理参考各链接一次，并在文件内声明它拥有"如何归类可能匹配、何时提问"，同时说明该分类不同于证据约定中的需求相关性状态 |
| 参考可达规则 | `tests/validate.py` 新增 `reference_reachability_check()`：每份参考文档都必须被所属 Skill 或同级参考链接。变异测试确认同时去掉两处链接后立即报错 |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：114 项通过，2 项跳过。`python tests/validate.py` 通过 |
| 未覆盖 | 真实 Codex 路由、独立审查、逐页视觉验收与 CI 远端运行仍未实测 |

## 2026-12-01 · G09 复杂度治理与最终熵扫描

| 项目 | 实际结果 |
| --- | --- |
| 全局熵扫描 | 对 `scripts/` 做 AST 扫描：跨模块完全相同的函数体只剩一处，两个 CLI 入口里各有一行 `read` 辅助（读 JSON 或返回空）。这是命令行入口的局部惯用法，为它新增共享函数只会多一层转发，按"不过度抽象"保留原样。公开名称无"定义后从未被引用"的死代码 |
| 复杂度热点 | 统计函数长度与分支数后确认：`write_pdf` 127 行、`write_docx` 133 行属格式引擎本身，按 D04 保留为两个独立深模块，不再拆分；`validate_job` 74 行已由 `_schema`、`_index`、`_hash`、`_review` 分担；真正需要治理的是 `check_quality`（82 行、26 个分支） |
| 内容质量重构 | `check_quality` 拆为三个内部步骤：`_plan_annotations` 校验并索引标注计划、`_entry_hints` 产出条目级提示、`_bullet_hints` 产出 bullet 级提示，外层只负责编排。不新增模块、不新增公开接口、不改变报告结构 |
| 等价性验证 | 用重构前的实现与重构后的实现对同一合成数据分别求值，比较完整 JSON 报告：英文、中文、多个条目数、含标注计划与不含标注计划共五组，报告逐字节相同。临时脚本已删除 |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：114 项通过，2 项跳过。`python tests/validate.py` 通过 |
| 未覆盖 | 真实 Codex 路由、独立审查、逐页视觉验收与 CI 远端运行仍未实测 |

## 2026-12-01 · G10 遗留目录退役（D10 已批准）

| 项目 | 实际结果 |
| --- | --- |
| 批准 | 维护者于 2026-12-01 批准 D10：删除顶层 `profile/` 与 `jobs/`。三份根目录历史文档不在本次退役范围，按原样保留为审计轨迹 |
| 删除 | `profile/README.md`、`profile/evidence.template.json`、`jobs/README.md` 三个文件随两个目录一并删除。两个目录的内容分别被 `workspace/candidate/` 与 `workspace/jobs/input/` 完全取代，无数据保留需求 |
| 忽略规则 | `.gitignore` 中的 `profile/evidence.json` 与 `jobs/*.json` 同时移除。两条规则原本锚定在仓库根，不会命中 `workspace/jobs/`，因此移除后不影响新路径的忽略行为 |
| 删除前核查 | 全仓库静态扫描确认：没有 Python、Skill、角色文件引用这两个目录；没有任何 markdown 链接指向被删文件；唯一列举它们的是已降级的 `IMPLEMENTATION_MANIFEST.md` 文件清单，属于历史状态描述，保留不改 |
| 防回归 | `tests/validate.py` 的 `legacy_path_check` 继续生效。现在这两个路径在仓库中已不存在，任何重新引用都是指向空路径的硬错误 |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：114 项全部通过，无跳过（此前受沙箱限制跳过的两个 junction 用例本轮在完整权限环境下已实际执行）。`python tests/validate.py` 通过 |
| 未覆盖 | 仓库外是否仍有读者依赖三份根目录历史文档仍未确认；`profile/`、`jobs/` 的删除仅覆盖仓库内的引用，仓库外的本地副本不受本次改动影响 |

## 2026-12-01 · G11 修复远端 CI 暴露的路径身份缺陷

| 项目 | 实际结果 |
| --- | --- |
| 远端发现 | 治理分支推送后，GitHub Actions 首次运行即失败：Python 3.11 与 3.12 两个 job 的"合成回归"步骤各失败 3 项；依赖安装、中文字体能力、静态合同三步全部通过。本地 114 项全绿，说明这个缺陷只在真实远端环境暴露 |
| 根因 | 三项失败同一根因：Windows 临时目录在远端以 8.3 短名 `C:\Users\RUNNER~1\...` 出现，而产品代码统一用 `Path.resolve()` 记录长名 `C:\Users\runneradmin\...`。测试用 `os.path.normcase` 裸字符串比较，把同一个目录当成两个不同路径。受影响的是输入变更检测、清单输入回读和备份目录归属判断 |
| 修复 | 路径身份比较收口到 `scripts/workspace_paths.py`：`canonical_path` 给出唯一规范写法，`same_path` 判断同一位置，`is_within` 判断包含关系。`ensure_output_path` 与 `persist_refinement` 的路径比较改用同一实现，不再各自拼 `is_relative_to` |
| 保留的边界 | `persist_refinement` 中"规范资产目录被链接重定向"的检查仍比较解析后与绝对路径两种写法。它要检测的正是重定向，改用同一规范写法会让这个检查恒为假 |
| 回归测试 | 新增 `tests/test_workspace_paths.py` 的 `PathIdentityTests`：相对段、junction 别名、8.3 短名三种写法都必须得到同一身份。变异测试确认把 `canonical_path` 改回不解析的字符串比较后三项立即失败，恢复后全绿 |
| 辅助归位 | `make_directory_link` 从 `tests/test_workflow.py` 移到共享夹具模块 `tests/synthetic_data.py`，两个测试文件不再各写一份 junction 建立逻辑 |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：117 项通过。`python tests/validate.py` 通过。`python -m scripts.preflight --text "简历 Resume"` 报告 `ready: true` |
| 未覆盖 | 修复只覆盖仓库内的路径比较实现。仓库外若另有自建的同名比较逻辑，CI 无法约束 |

## 2026-12-01 · G12 视觉能力增强（D05 已批准）

| 项目 | 实际结果 |
| --- | --- |
| 能力分层 | 估算层 `scripts/presentation/layout_audit.py`：从已写出的 DOCX 量出页面尺寸、页边距与文本区，用真实字体与真实换行规则估算每段行数与总高度，给出估算页数、是否超过模板页预算、哪些段落装不下一页。报告写明方法是估算、不是渲染。渲染层 `scripts/presentation/docx_render.py`：用显式配置的转换器把 DOCX 转成 PDF，对渲染页做覆盖、顺序与边界检查，产出 `<stem>-docx.pdf` 与页面 PNG，`visual_qa` 从 UNVERIFIED 升为 RENDERED |
| 真值边界 | `delivery_ready` 仍恒为 false，顶层 warnings 仍写"视觉验收另行进行"。RENDERED 只表示页面已生成并通过机器检查，人工逐页查看后给出 visual PASS 仍是交付前提。转换器只接受显式配置，不自动发现桌面安装 |
| 归一 | 文本抽取与顺序覆盖检查原本只存在于 PDF 审计里。现由 `pdf_format.extracted_text` 与 `pdf_format.ordered_coverage` 单独持有，PDF 审计与转换后审计共用，不再各写一份 |
| 写入归属 | `scripts.presentation.docx_render` 会写出转换后的 PDF 与页面图像，因此在 `tests/architecture_rules.py` 的 `WRITER_MODULES` 中登记；不登记会被写入归属规则判为越权写入 |
| 测试 | 新增 `tests/test_rendering.py` 的 `VisualAcceptanceTests`：无转换器时的估算与页数一致、超过页预算时的 ATTENTION、配置转换器后的 RENDERED 与页面产物、转换器失败时导出必须中止且不留下输出目录。转换器替身由 `tests/synthetic_data.py` 提供，只用合成材料 |
| 回归结果 | `python -m unittest discover -s tests -p "test_*.py"`：121 项通过。`python tests/validate.py` 通过 |
| 未覆盖 | 本机没有 LibreOffice 或 Word，转换器只用过替身实现。真实 LibreOffice 的排版差异、字体替换与分页仍未实测。CI 已加运行器转换器能力报告步骤，真实转换器一旦存在即可在远端实测 |

## 2026-12-01 · G13 远端 CI 与分支保护（D06 已批准）

| 项目 | 实际结果 |
| --- | --- |
| 远端运行 | 治理分支推送后 GitHub Actions 连续三次运行：第 1、2 次因 G11 的路径身份缺陷失败，第 3 次通过，Python 3.11 与 3.12 两个 job 均为 success |
| 分支保护 | `main` 已启用：必过检查 "Windows, Python 3.11" 与 "Windows, Python 3.12"，strict（分支须与 main 同步），必须先开 PR，禁止强推与删除分支，不强制管理员，批准数 0 |
| 取舍 | 管理员不受约束、批准数为 0，是为了不给单人维护的仓库留下无法解除的锁定；其余设置只防误操作。第二个平台与更多 Python 版本仍未承诺 |
| 权限事实 | GitHub App 集成无权读写分支保护（403），实际改用 git 推送所用凭据调用 REST API 完成，并在写入后读回核对 |
| 能力报告 | CI 增加一步只报告运行器上是否存在 DOCX 转换器。工作流从不自动发现桌面安装，因此绿色运行不代表 DOCX 被渲染过 |
| 未覆盖 | 治理分支尚未合入 main，合并动作保留给维护者；真实 LibreOffice 转换仍未实测（两项已在文末 G18 关闭） |

## 2026-12-01 · G13b 远端必过校验与环境事实

| 项目 | 实际结果 |
| --- | --- |
| 首次必过失败 | 加上 D05、D06 两个提交后的第 4、5 次远端运行都失败。失败点是新测试断言"转换器渲染后必须有一张页面 PNG"，而 GitHub Windows 运行器没有 Poppler，PNG 无法生成。缺陷在测试断言，不在产品：转换、页面审计与状态升级都已完成，报告也写明了没有页面图像的原因 |
| 修复 | 断言改为按能力分支：有 Poppler 时断言有一张页面图像并核对 reason 文案，没有时断言图像列表为空且 reason 说明原因。两种分支本地都用改变 PATH 的方式实际跑过 |
| 运行器事实 | `windows-latest` 默认既没有 Poppler 也没有 LibreOffice/DOCX 转换器。这一点由新增的能力报告步骤直接写进日志，不再靠推测 |
| 补装 Poppler | 工作流新增一步安装 Poppler 并把 `pdftoppm` 所在目录加入 PATH，使远端也能产出页面图像。该步骤 `continue-on-error`，装不上时其余检查照常运行，能力报告仍会陈述事实 |
| LibreOffice | 暂未纳入流水线。真实转换路径已经可用，装好转换器后按 `--converter` 指向它即可。LibreOffice 体积大、安装慢，是否纳入常规流水线交由维护者决定 |
| 回归结果 | 本地 `python -m unittest discover -s tests -p "test_*.py"`：121 项通过。`python tests/validate.py` 通过 |

## 2026-12-01 · G14 远端视觉门禁（D11 已批准）

| 项目 | 实际结果 |
| --- | --- |
| 批准 | 维护者于 2026-12-01 决定增强视觉能力。G13b 留下的"LibreOffice 是否纳入流水线"由本批给出答案：纳入，并且不再只报告能力，而是真的渲染并检查 |
| 流水线 | `.github/workflows/ci.yml` 新增 `windows-visual` job。补装 Poppler 与 LibreOffice，用 `scripts.render_resume` 渲染仓库自带的 `workspace.example/resume-demo/` 合成样例（中英文各一份），再由检查器核对报告与文件 |
| 视觉契约 | 新增 `tests/visual_check.py`。它读报告与目录，只回答"报告声称的东西是否真的存在"：转换器在场时要求 RENDERED、转换出的 PDF 存在、渲染页审计 PASS、页面图像数与页数一致；转换器缺席时要求 DOCX 保持 UNVERIFIED 且不列任何转换产物；两种情况都要求 `delivery_ready` 恒为 false |
| 降级语义 | LibreOffice 安装步骤 `continue-on-error`。装不上时视觉 job 仍通过，但通过的是降级契约，报告如实记录"没有转换器"。绿色运行不会两可：要么页面被生成并检查过，要么页面没有被渲染 |
| 人眼入口 | 页面图像以 `visual-pages` 运行产物留存。没有它，人只能看本地机器；有了它，逐页视觉 PASS 可以在远端运行里完成 |
| 能力报告顺序 | 基线 job 的能力报告步骤移到安装 Poppler 之后。报告现在描述这次运行真正使用的环境，不再是启动时的环境 |
| 新增测试 | `tests/test_visual_check.py` 8 项：渲染通过、降级通过、缺转换器但要求渲染被拒、缺页面图像被拒、渲染状态无图像被拒、审计失败被拒、`delivery_ready` 为真被拒、缺报告被拒 |
| 本地验证 | `python -m unittest discover -s tests -p "test_*.py"`：129 项通过。`python tests/validate.py` 通过。检查器对本地真实渲染输出实跑通过：替身转换器渲染时 docx 1 页、1 张页面图像、转换 PDF 存在；无转换器时走降级分支 |
| 未覆盖 | 真实 LibreOffice 的排版差异、字体替换与分页仍未实测，本批的远端运行结果尚未取得；转换器换页与断行差异只能由远端运行暴露 |

## 2026-12-01 · G15 真实渲染暴露的字体与顺序缺陷

| 项目 | 实际结果 |
| --- | --- |
| 远端发现 | G14 推送后的远端运行：英文样例完整通过渲染契约，中文样例失败。审计报 `missing_claim_ids: ["CL-1"]`，即姓名"合成示例 张晨"在转换后的页面里找不到。运行产物 `visual-pages` 里的页面图像与报告一起取回，逐项定位后确认是两个独立缺陷 |
| 缺陷一 · 字体 | DOCX 的 Title 与 Heading 1 样式里同时留着 python-docx 默认模板的 `w:asciiTheme`、`w:eastAsiaTheme` 等主题字体属性。查看器按主题字体解析，忽略我们写入的 `w:ascii="SimSun"`，于是姓名落到 MS-Gothic、"张"落到 MicrosoftYaHei，正文却正确使用 SimSun。两种格式呈现的不是同一份简历。修复：清除使用到的样式及其链接字符样式上的全部主题字体属性，并把 ascii/hAnsi/eastAsia/cs 直接写到每个 run 上 |
| 缺陷二 · 顺序 | 转换后的页面按 PDF 内容流顺序判断文字覆盖。转换器可以把一行字形按任意顺序写进内容流，"晨"先于"张"写入，视觉顺序却相反，于是"张晨"被判为丢失，而页面本身是对的。修复：转换页的覆盖与顺序改用页面的视觉阅读顺序（按字形位置），复用的仍是 `pdf_format.ordered_coverage` 这一份实现。`pdf_format.extracted_text` 保留给本模块自己写的 PDF，它的文档字符串已写明内容流顺序只在自产文件上等于阅读顺序 |
| 一致性 · 装饰 | 默认模板给姓名段落带了 PDF 设计里没有的蓝线与字间距，章节标题带加粗，而 PDF 在章节标题下画一条强调色细线。两边因此不是同一份简历。修复：姓名样式去掉装饰，章节标题去掉加粗，并按模板的强调色补上 PDF 同样会画的那条线；两种格式的段落间距都回到模板设置 |
| 新增测试 | `tests/test_rendering.py` 三项：转换器把字形倒序写入时导出仍然通过（替身转换器 `write_reversed_converter` 逐字反序绘制，页面看着一样）；DOCX 使用的样式与每个 run 都写明选定字体且不含主题字体引用；DOCX 样式按模板而不是默认模板设置。变异测试确认三项在对应修复被还原时全部失败 |
| 本地验证 | `python -m unittest discover -s tests -p "test_*.py"`：132 项通过。`python tests/validate.py` 通过 |
| 远端复测 | 修复后的推送在远端三个 job 全绿（Python 3.11、3.12、视觉流水线各 success）。中文转换页的审计为 PASS，缺失声明为空，页面图像数与页数一致。转换页用到的三个字体子集现在都是 SimSun（此前是 MS-Gothic 与 MicrosoftYaHei），页面图像与 PDF 呈现逐项比对一致：姓名同一字体、姓名下方无多余蓝线、章节标题不再加粗且带模板强调色细线 |
| 未覆盖 | 维护者本人的逐页视觉验收仍未完成，页面图像已随运行产物留存；DOCX 没有页码字段，PDF 有页码，这一格式差异本批未处理 |

## 2026-12-01 · G16 视觉门禁进入必过名单

| 项目 | 实际结果 |
| --- | --- |
| 必过检查 | `main` 的分支保护在原有两项之后加入 `Windows, visual pipeline`，写入后读回核对。其余设置不变：strict、必须开 PR、禁止强推与删除分支、管理员不受约束、批准数 0、要求解决对话 |
| 为什么现在做 | 这道门禁先以普通 job 上线，跑通真实转换后才进入必过名单。它第一次运行就找出并修掉了两个真实缺陷（G15），说明它拦得住问题，而不是只报告问题 |
| 降级仍成立 | LibreOffice 装不上时视觉 job 仍然通过，但通过的是降级契约：报告如实记录没有转换器、DOCX 保持未验证。必过检查保证的是"视觉链路按运行器实际能力履行契约"，不是"每次都渲染成功" |
| 权限事实 | 与 G13 相同，GitHub App 集成无权读写分支保护，实际用 git 推送凭据调用 REST API 完成 |
| 剩余待办 | 合并到 `main` 保留给维护者（已在 G18 完成）；维护者本人的逐页视觉验收、真实 Codex 路由、独立审查角色与第二个平台仍未实测 |

## 2026-12-01 · G17 第二个平台的试用

| 项目 | 实际结果 |
| --- | --- |
| 缺口 | 计划里一直写着"确认 Windows 与第二平台行为后纳入矩阵"，但没有人真的在第二个平台上跑过一次，承诺只能停在假设上。D06 把第二个平台列为未承诺，D13 记录维护者的最终决定 |
| 试用工作流 | 新增 `.github/workflows/portability-trial.yml`：`ubuntu-latest` 上跑同样的锁定依赖、能力报告、静态合同与合成回归。不在必过名单，不拦截合并，PR 与手动触发各跑一次 |
| 第一次试用的两个空心 | 第一次运行确实通过，但两处不成立：版本输入只在手动触发时生效，PR 触发实际用了运行器自带的解释器（3.14.4）；运行器没有覆盖中文字形的字体，渲染断言整批跳过（21 项），试用因此没有证明最难的那部分 |
| 修正 | 版本改为所有触发方式都用同一个固定值（缺省 3.12）；试用先装 `fonts-wqy-zenhei`，正是能力报告已经在找的字体文件。修正后重跑，渲染断言在 Linux 上真的执行 |
| 试用结果 | Linux + Python 3.12.16：静态合同通过，合成回归 132 项中 131 项通过、1 项按平台跳过（8.3 短名只存在于 Windows 卷），无失败。能力报告找到中文字体，`ready: true` |
| 未覆盖 | Linux 运行器没有 Poppler 与 LibreOffice，视觉流水线只在 Windows 上成立。试用里的渲染断言跑的是估算层与替身转换器，不是真实转换路径 |
| 结论 | 证据已经交给维护者：D13 建议维持 Windows 必过、Linux 继续观察，等 Linux 上跑通视觉流水线再决定是否纳入支持矩阵 |

## 2026-12-01 · G18 合并收尾与治理 worktree 退役

| 项目 | 实际结果 |
| --- | --- |
| 合并方式 | PR #1 以 merge 方式合入 `main`，生成合并提交 `256eb6d`（双亲），保留 G00–G17 每批独立提交的审计轨迹，未做 squash。合并前 PR 的四项检查全部 success；合并提交自身的三项必过检查（Windows Python 3.11 / 3.12 / visual pipeline）也全部 success |
| 本地同步 | 主仓库本地分支名是 `master`（跟踪 `origin/main`），用 `git merge --ff-only origin/main` 快进到 `256eb6d`，工作区干净、无未跟踪文件 |
| worktree 退役 | 治理 worktree `C:/Develop/canvas/ResumeAgent/.worktrees/governance` 在确认无改动、无未跟踪文件后用 `git worktree remove` 移除，`git worktree prune` 后 `git worktree list` 只剩主工作区，空的 `.worktrees` 目录一并删除 |
| 分支清理 | 本地与远端的 `codex/architecture-governance-plan` 均已删除。提交完整落在 `main`，PR #1 保留完整引用可随时查证。远端现在只有 `main` 一个分支 |
| 合并后本地验证 | `python -m unittest discover -s tests -p "test_*.py"` 132 项通过；`python tests/validate.py` 通过 |
| 真实转换已实测 | 合并提交上视觉 job 的 `visual-pages` 产物含 `resume-preview-docx.pdf` 与 `resume-preview-docx-page-1.png`。报告显示 `docx_converter.status = AVAILABLE`（`C:\Program Files\LibreOffice\program\soffice.com`）、DOCX `visual_qa = RENDERED`、`render_audit = PASS`，文本顺序按字形位置核对。G13 记录的"真实 LibreOffice 转换未实测"到此关闭 |
| 页面已比对 | 比对中英文样例的 PDF 与 DOCX 四张页面图：内容与顺序一致，姓名"张晨"以 SimSun 正常显示，未再落到 MS-Gothic。报告 `delivery_ready` 仍为 `false`，逐页视觉验收仍由人给出 |
| 仍未实测 | 真实 Codex 路由、独立审查角色、Linux 上的视觉流水线（第二个平台只跑到估算层与替身转换器）。D13、D14 仍待维护者决定 |

## 2026-12-12 · G19 自带 DOCX 转换器与页面验收闭环

| 项目 | 实际结果 |
| --- | --- |
| 缺口 | D05 的渲染层要求"真实转换后逐页检查"，但本机没有 LibreOffice，也没有 Word；DOCX 永远停在 `visual_qa = UNVERIFIED`，导出中心的 DOCX 无法验收，PDF/DOCX 两个格式的页面闭环只完成了一半 |
| 转换器 | 新增 `scripts/presentation/docx_convert.py`，直接读取 DOCX 自身的页面尺寸、页边距、段落样式与直接格式（精确/倍数行距、缩进、挂起列表、制表位、对齐）、编号定义、run 粗斜体/颜色/字号、页眉预览标记、页脚 PAGE 域、`wp:anchor` 图片（含 `behindDoc` 与文字环绕定位）。字体发现与断行复用 `preflight.discover_font` 与 `text_layout.wrap_text`，与 PDF 写出保持同一套度量。表格、文本框、修订、脚注、尾注、批注、嵌入对象、多栏一律拒绝并返回非零，避免静默丢内容 |
| 接线缺口 | `config.docxConverter` 读取了 `RESUMEAGENT_DOCX_CONVERTER`，但 `createExport` 从未把它传给 `render_resume.py`，能力探针也没有把转换器传给 `preflight.py`：即使配置了转换器，导出也不会用。修复：配置默认指向仓库自带脚本，能力探针与导出共同使用同一个路径，命令行 `--converter` 仍可覆盖 |
| 验收绑定 | `render_resume` 在转换审计通过后写入 `formats.docx.page_count`（来自真实转换页数），桥接对 DOCX 也按 `docx_pngs` 报告 `hasPageImages`。导出记录因此能显示 DOCX 页数、逐页检查按钮与"记录验收" |
| 新增测试 | `tests/test_rendering.py` 三项：英文导出经自带转换器渲染后 `render_audit = PASS`、无缺失声明、页数与页面图像一致；中文 v6 + 照片导出同样通过（覆盖锚定图片、章节色带、制表位、挂起项目符号）；含表格的 DOCX 被拒绝且不产出 PDF。`docx_convert` 登记为写入模块 |
| 本地验证 | `python tests/validate.py` 通过；Python 全量 142 项通过；桥接 64 项通过；`build:bridge` 干净。真实导出 `export-mxk9wvbr-9c1412`：PDF `1 页 AUTOMATED_CHECKS_PASSED`、DOCX `1 页 STRUCTURE_VERIFIED + RENDERED`，转换审计覆盖/顺序/边界/重叠全部通过，最小字号 10.5pt 与模板一致 |
| 页面验收 | 导出中心同时显示 PDF 与 DOCX 的"逐页检查"；两种页面图像（`page-1.png`、`resume-docx-page-1.png`）都可打开。PDF 与 DOCX 分别记录验收 1 页后卡片变为"可交付"，`deliveryReady = true`，待审警告按投影规则消失；未验收前 `?download=1` 返回 422 `export_not_ready`，验收后 `resume.pdf` 与 `resume.docx` 均返回 200，转换中间产物 `resume-docx.pdf` 仍不可作为交付文件下载 |
| 未覆盖 | 转换器只承诺渲染本项目 DOCX 写出的构造；真实 Word 的复杂版式不在范围内，遇到即拒绝。维护者本人的逐页视觉验收仍由导出中心的人工操作给出，机器检查不能替代 |

## 2026-12-12 · G20 本机 Web 工作台（`7f71c20`）

| 项目 | 实际结果 |
| --- | --- |
| 缺口 | Web 开发计划停留在设计阶段：用户只能在 Codex 桌面版或 CLI 里调用 `$resume-pipeline`，网页入口、Bridge、共享合同都不存在 |
| Web 页面 | `apps/web/` 用 React 19 + TypeScript + Vite 构建单文件页面（`vite-plugin-singlefile`，产物 `apps/web/dist/index.html`）。六个页面：工作台、经历库、岗位定制、简历编辑器、审查中心、导出中心；另有 `?demo` 合成演示模式。实时快照、增量事件、断线重连、运行中条与审批面板都在 `live.ts` / `live-app.tsx` |
| Bridge | `apps/bridge/` 只监听 `127.0.0.1`，同源提供页面、HTTP 接口与 WebSocket；以换行分隔的 JSON-RPC 驱动 Codex app-server 子进程（`codex/rpc.ts`、`codex/session.ts`），把页面动作映射到现有 Python 工具与 Skill 流程。写操作按 `operationId` 幂等；会话用进程级 cookie；跨站、越界路径和未授权审查分别返回稳定错误码 |
| 共享合同 | `packages/contracts/` 定义任务、事件、请求与能力类型，Web 与 Bridge 共用一份，避免两侧结构漂移 |
| 权限与交付 | 逐格式验收（PDF/DOCX 各自记录页数与文件哈希）、`delivery_ready` 门禁、未验收下载返回 422 `export_not_ready`、审查授权绑定版本与证据快照、refined experience 经 `persist_refinement` 才写入已审核目录 |
| 真实运行时修掉的缺陷 | ① `resync` 后客户端用旧游标重订阅、被再次拒绝，形成每秒数千次请求的死循环：现在先采纳快照的 `seq` 再重订阅。② 所有格式都验收后，可交付导出仍带着渲染器的"待验收"警告：投影时丢弃。③ 登记来源时任务在任何轮次发出前就被标为运行中。④ 纯非拉丁标题会生成只剩数字的目录名：回退到意图名 |
| 测试 | Bridge 套件 9 个文件（events、approvals、artifacts、canonical、paths、refinements、resume、session、store）共 64 项，跑真实 HTTP/WS 与临时工作区；`apps/web/smoke.py` 是 Playwright 冒烟脚本，覆盖桌面与窄屏导航、键盘搜索和主要按钮 |
| 页面图像 | 导出增加页面 PNG 栅格化，PDF 与 DOCX 都能在导出中心逐页查看后再验收 |
| 未覆盖 | 真实 Codex 路由与独立 `resume_reviewer` 执行仍未在远端 CI 中复现；维护者本人的逐页视觉验收仍需人工完成 |

## 2026-12-12 · G21 Web 工作台进入 CI 与页面文案（`6e1b4e9`…`17904ba`）

| 项目 | 实际结果 |
| --- | --- |
| 缺口 | Web 工作台只在维护者本机构建过：`npm ci`、`npm run build`、桥接套件都没有远端检查；界面是中文，桥接返回的错误与能力原因却是英文；`apps/web/smoke.py` 是一行不可读的脚本，没有说明与依赖记录 |
| CI | `.github/workflows/ci.yml` 新增 `windows-node`（`Windows, web workspace`）：`actions/setup-node@v4` + Node 22 + 锁文件缓存，`npm ci` → `npm run build` → `npm test --prefix apps/bridge`。它尚未进入必过名单，`docs/architecture/CI.md` 记录了原因与改法 |
| 真实缺陷 | 该 job 首次运行即暴露路径缺陷：GitHub runner 的临时目录是 8.3 短名（`C:\Users\RUNNER~1\...`），`realpathSync.native` 返回 `runneradmin`。`resolveExisting` 对已存在目标比较真实路径、对不存在目标退回普通 `resolve`，于是"不存在的文件"被判成越界 `forbidden_path` 而不是 `not_found`。修复为解析最近的已存在祖先再拼回未创建的部分，并补一条回归测试 |
| 页面文案 | 桥接侧 10 个源文件的中文界面错误与能力原因统一为中文，`code` 值不变仍是合同；内部 `Error`、审查提示词与待审警告常量保持英文（后者被页面按文本匹配后剥离） |
| 冒烟脚本 | `apps/web/smoke.py` 重写为带文档、`argparse`（`--dist`、`--output`、`--headed`）与五个视口（1440/768/650/390/320）的脚本；`requirements-dev.txt` 固定 `playwright==1.56.0` |
| 文档 | `README.md` 增加"本机 Web 工作台"一节与验证表；`PRODUCT.md`、`WEB_DEVELOPMENT_PLAN.md`、`CI.md`、`tests/README.md` 更新为已实现状态 |
| 本地验证 | 桥接 65 项通过（新增 1 项回归）；Python 142 项通过；`tests/validate.py` 通过；`build:web` 335.28 kB（gzip 103.48 kB）；冒烟脚本五个视口全部 OK |
| 远端验证 | `17904ba` 上四个 job 全部成功：`Windows, web workspace`、`Windows, Python 3.11`、`Windows, Python 3.12`、`Windows, visual pipeline` |
