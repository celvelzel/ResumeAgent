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
| 审计与计划 | 本文档所在计划提交 | 基线、依赖图、规则归属、兼容清单和任务顺序 | 后续实施待开始 |
| G00 | 待实施 | 初始静态校验、40 项回归与预检已通过 | 冻结有明确外部调用方的公开行为，补最小对照用例 |
| G01–G07 | 待实施 | 见任务池 | 按批次验收并记录实际迁移 |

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
