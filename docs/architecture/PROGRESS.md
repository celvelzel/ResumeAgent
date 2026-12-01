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
