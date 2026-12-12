# 维护走查与整体验收

[实施计划](IMPLEMENTATION_PLAN.md) · [任务池](BACKLOG.md) · [决策记录](DECISIONS.md) · [进度](PROGRESS.md) · [CI 与架构规则](CI.md)

## 三个维护场景

走查目的不是"改起来容易"，而是确认一次变更只触达它所属的功能与契约，不会散落到无关文件。以下是实际执行的改动与触达面。

### 场景一：新增一个内置模板

设想为中文补一套 `cn-tech-classic` 模板。

| | 治理前 | 治理后 |
| --- | --- | --- |
| 需要改的文件 | `templates/cn-tech-classic.json`、`scripts/render_resume.py` 的模板白名单、`scripts/templates.py` 的 ID 列表 | `templates/cn-tech-classic.json` |
| 为什么 | 内置模板 ID 在代码里写死，加一个文件要同步两处白名单 | `builtin_template_ids()` 从目录派生，加文件即生效 |

走查中发现一个真实缺陷：内置模板文件的 `id` 字段此前可以与文件名不一致。渲染报告记录的是 `id`，于是文件 `cn-tech-classic.json` 可能对外报告成 `cn-tech-clean`，两个 ID 指向同一份设置。现已要求内置模板的 `id` 必须等于文件名，由 `scripts/templates.py` 校验、`tests/test_templates.py` 覆盖。

边界：新增**语言**不是加一个文件的事。草稿 Schema 的 `language` 枚举、`load_template` 的允许语言和词表来源都要一起改，这是一次有意的跨模块变更，不应靠模板目录掩盖。

### 场景二：调整内容质量提示

设想把主要项目的 bullet 数量提示从 2–4 改成 3–5。

| | 治理前 | 治理后 |
| --- | --- | --- |
| 需要改的文件 | `scripts/content_quality.py` 的判断式、`references/content-completeness.md` 的说明句 | `scripts/content_quality.py` 的 `BULLET_BUDGET`，说明文档只保留镜像 |
| 为什么 | 同一组范围在代码和文档各写一份，改一处忘另一处就会产生互相矛盾的提示 | 代码持有范围，`tests/validate.py` 的 `quality_hints_check()` 比对文档镜像，不一致即失败 |

长度提示（中文 45–95 字、英文 18–38 词）同样处理，收进 `LENGTH_SOFT_RANGE`。两者都是提示而非门槛，Schema 与 `content-quality-report.json` 的字段没有变化。

### 场景三：修改阶段失效规则

设想改变"呈现产物变化"应该失效哪些阶段。

| | 治理前 | 治理后 |
| --- | --- | --- |
| 需要改的文件 | `scripts/run_state.py` 的规则文本与失效逻辑、`references/runtime-operations.md` 的表格 | `scripts/run_state.py` 的 `INVALIDATION_TABLE`，文档表格只保留镜像 |
| 为什么 | 命令帮助里的规则句和文档表格描述同一张表，两边可以漂移 | 表格是唯一来源，命令帮助由它生成，`tests/validate.py` 的 `invalidation_table_check()` 比对文档镜像 |

阶段顺序、manifest 结构与失效传播逻辑未变，改动只影响规则内容本身。

## 整体验收条件

| 条件 | 证据 |
| --- | --- |
| 每个核心概念单一权威来源 | 规则归属表见 [README](../../README.md#规则归属)；机器校验见 `tests/validate.py` 的 `RULE_OWNERS`、`OWNER_REFERENCES`、`SINGLE_DEFINITION_MARKERS`；代码侧单一定义点见 `tests/architecture_rules.py` 的 `SINGLE_DEFINITION_SYMBOLS` |
| 变更局部且模块可并行开发 | 上文三个维护场景的触达面；架构规则 `find_layer_violations` 禁止下层反向依赖上层 |
| 依赖无未批准环 | `tests/architecture_rules.py` 的 `find_cycles`；真实代码树 19 个模块零环 |
| 无平行实现与空转发层 | 证据引用与 Schema 校验归 `document_model` 与 `schema_registry`，路径、配对命名与审计时间归 `workspace_paths`、`asset_pair`、`clock`，呈现归 `scripts/presentation/`，模板词表归 `templates`；G01–G04 的删除清单见 [进度](PROGRESS.md) |
| 真实功能和历史数据可用 | `python -m unittest discover -s tests -p "test_*.py"` 全部通过；v1 草稿、v1 回执、旧 manifest、旧资产对的读取由 `tests/test_compatibility.py` 固定；真实 Codex 路由与逐页视觉验收仍未实测，见下 |
| 边界可防回归 | `tests/test_architecture.py` 的负例、`tests/validate.py` 的 `legacy_path_check`、模板 ID 校验、`quality_hints_check`、`invalidation_table_check`，以及 `tests/test_contracts.py` 的哈希、退出码与文件名契约 |

## 尚未实测

静态检查与合成测试只能证明可执行边界。以下仍需在真实环境确认，本轮没有把它们算作已通过：

- 真实 Codex 会话中的 Skill 发现、意图路由与角色调用；
- 独立审查角色的真实授权与执行；
- PDF 与 DOCX 的逐页视觉验收（由人看页面给出 visual PASS，机器检查不能替代）。真实 LibreOffice 转换已于 2026-12-01 在远端实测，中英文样例各渲染一次，页面图像随运行产物留存；2026-12-12 起本机改由项目自带的 `scripts/presentation/docx_convert.py` 转换（D15），导出中心的逐页图像由它产出。代理看过页面并与 PDF 呈现逐项比对，维护者本人的逐页验收仍未完成；
- 真实 Codex 会话经 Web 桥接的路由，以及网页上的独立审查授权（Bridge 的合同测试用的是替身运行时）；
- 第二个平台与更多 Python 版本；
- 仓库外是否仍有读者依赖三份根目录历史文档（`profile/` 与 `jobs/` 已按 D10 于 2026-12-01 删除）。

D14 之前 PDF 页脚有页码、DOCX 没有；D14 批准后 DOCX 页脚也写入 `PAGE` 域，两种格式的页码已一致（`scripts/presentation/docx_format.py`）。
