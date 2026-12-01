# CI 与可执行架构规则

[实施计划](IMPLEMENTATION_PLAN.md) · [任务池](BACKLOG.md) · [决策记录](DECISIONS.md) · [进度](PROGRESS.md)

## 流水线

`.github/workflows/ci.yml` 在 `windows-latest` 上以 Python 3.11 和 3.12 各跑一遍，步骤与本地命令一一对应：

| 步骤 | 命令 | 拦截什么 |
| --- | --- | --- |
| 安装依赖 | `python -m pip install -r requirements.txt` | 锁定版本与当前解释器不兼容 |
| 运行能力 | `python -m scripts.preflight --text "简历 Resume"` | 缺少覆盖中文字形的字体、缺少必需包 |
| 安装 Poppler | `choco install poppler` | 不拦截；装不上时只是没有页面图像 |
| 报告转换器能力 | 只报告运行器上是否存在 DOCX 转换器 | 不拦截任何东西，只让日志陈述事实 |
| 静态合同 | `python tests/validate.py` | 角色注册、Schema、规则归属、架构规则、隐私边界 |
| 合成回归 | `python -m unittest discover -s tests -p "test_*.py"` | 行为契约回归 |

字体步骤同时是能力报告和门槛：没有可用字体就无法验证渲染契约，工作流不能因为跳过测试而显示为通过。`tests/test_rendering.py` 在无字体环境下会显式跳过并说明原因，供没有字体的本地环境使用。

工作流从不自动发现桌面安装的转换器。"报告转换器能力"这一步只陈述运行器上有什么，因此一次绿色运行不代表 DOCX 被真实渲染过。转换器路径本身由合成回归中的替身转换器覆盖。

`windows-latest` 默认既没有 Poppler 也没有 DOCX 转换器。Poppler 由工作流补装，该步骤不阻断流水线：装不上时报告里只是没有页面图像，能力报告仍会陈述事实。LibreOffice 未纳入常规流水线，真实验收在本地用 `--converter` 指向它。

## 远端必过

`main` 已启用分支保护（D06）：必过检查是 `Windows, Python 3.11` 与 `Windows, Python 3.12`，strict 要求分支先与 `main` 同步，必须开 PR，禁止强推与删除分支。管理员不受约束，批准数为 0，单人维护的仓库不会把自己锁死。

治理分支首次推送后的运行记录：第 1、2 次因路径身份缺陷失败（G11），第 3 次在两个 Python 版本上均通过；第 4、5 次因新测试的断言依赖运行器没有 Poppler 而失败（G13b），修正后重跑。第二个平台与更多 Python 版本仍未承诺。

## 架构规则

规则实现位于 `tests/architecture_rules.py`，每条都是"模块名到源码"的纯函数，便于用必须失败的样例验证。由 `tests/test_architecture.py` 同时验证真实代码树满足规则、以及规则本身能拒绝已知坏形状。

| 规则 | 判据 |
| --- | --- |
| 无循环依赖 | `scripts` 包内没有导入环 |
| 依赖方向向下 | foundation → domain → service → entry，低层不得导入高层 |
| 单一定义点 | 关键符号只在一个模块定义（证据遍历、规范哈希、路径校验、Schema 读取、配对命名、审计时间等 20 项） |
| 无转发层 | 归属某模块的符号只能从该模块导入，不得经由中转模块取得 |
| 写入归属 | 只有写入方模块可以写文件系统，领域与合同模块只读 |
| 入口可用 | 定义 `main()` 的模块必须带 `__main__` 守卫，否则命令行会空跑并以 0 退出 |
| 规则归属 | 每类指令规则只有一个权威文档，其余文档必须指向它；真值层级与哈希算法各只出现一次 |
| 引用可达 | 指令文档里的链接与工具入口必须真实存在 |
| 退役目录 | 顶层 `profile/` 与 `jobs/` 已按 D10 删除；代码、Skills 与角色文件不得再依赖这两个路径 |
| 文档镜像 | 阶段失效表与内容质量范围以代码为准，参考文档只保留镜像，由静态校验比对 |
| 模板身份 | 内置模板的 `id` 必须等于文件名，避免报告里出现两个 ID 指向同一份设置 |
| 参考可达 | `references/` 下的每份文档都必须被所属 Skill 或同级参考链接，不留孤立文档 |

新增模块时：先在 `tests/architecture_rules.py` 的 `LAYERS` 中定层。若模块需要写文件，把它加入 `WRITER_MODULES`，这是一次需要解释的决定。不要靠放宽规则来通过检查。

新增指令规则时：先在 `tests/validate.py` 的 `RULE_OWNERS` 中登记归属与特征标记，再决定它是权威来源还是引用方。改写文档措辞不需要改测试；把同一条规则写进第二个地方才会让测试失败。

## 本地复现

```powershell
.\.venv\Scripts\python.exe -m scripts.preflight --text "简历 Resume"
.\.venv\Scripts\python.exe tests/validate.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

`tests/validate.py` 与 CI 使用同一条命令。静态检查不能证明模型判断正确、独立审查真的发生或视觉页面验收通过，这些仍需在真实 Codex 任务与实际渲染环境中确认。
