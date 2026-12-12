# CI 与可执行架构规则

[实施计划](IMPLEMENTATION_PLAN.md) · [任务池](BACKLOG.md) · [决策记录](DECISIONS.md) · [进度](PROGRESS.md)

## 流水线

`.github/workflows/ci.yml` 有三个 job。基线 job 保证 Python 合同与回归，Node job 构建并测试实际交付的 Web 工作台，视觉 job 真的把文档渲染成页面并检查页面。

### 基线 job：Windows, Python 3.11 / 3.12

| 步骤 | 命令 | 拦截什么 |
| --- | --- | --- |
| 安装依赖 | `python -m pip install -r requirements.txt` | 锁定版本与当前解释器不兼容 |
| 安装 Poppler | `choco install poppler` | 不拦截；装不上时只是没有页面图像 |
| 运行能力 | `python -m scripts.preflight --text "简历 Resume"` | 缺少覆盖中文字形的字体、缺少必需包 |
| 静态合同 | `python tests/validate.py` | 角色注册、Schema、规则归属、架构规则、隐私边界 |
| 合成回归 | `python -m unittest discover -s tests -p "test_*.py"` | 行为契约回归 |

能力报告排在安装工具之后，报告描述的是这次运行真正使用的环境，而不是启动时的环境。

字体步骤同时是能力报告和门槛：没有可用字体就无法验证渲染契约，工作流不能因为跳过测试而显示为通过。`tests/test_rendering.py` 在无字体环境下会显式跳过并说明原因，供没有字体的本地环境使用。

### Web 工作台 job：Windows, web workspace

| 步骤 | 命令 | 拦截什么 |
| --- | --- | --- |
| 安装 Node | `actions/setup-node`（Node 22，npm 缓存） | — |
| 安装依赖 | `npm ci --no-audit --no-fund` | 锁文件与 `package.json` 不一致、workspace 依赖缺失 |
| 全量构建 | `npm run build` | contracts、bridge 或 web 的类型错误；Vite 打包失败；页面产物不可生成 |
| Bridge 合同测试 | `npm test --prefix apps/bridge` | HTTP/WS 合同、会话与来源校验、任务状态机、导出与验收规则回归 |

构建使用仓库根目录的 `package-lock.json`（npm workspaces 锁，覆盖 `apps/bridge`、`apps/web`、`packages/contracts`），因此远端装到的版本与本地一致。Bridge 测试的 `pretest` 会先重新构建 bridge，测试跑在真实的 `dist` 上，而不是源码直读。

### 视觉 job：Windows, visual pipeline

| 步骤 | 命令 | 拦截什么 |
| --- | --- | --- |
| 安装依赖 | `python -m pip install -r requirements.txt` | 锁定版本与当前解释器不兼容 |
| 安装 Poppler | `choco install poppler` | 不拦截；装不上时只是没有页面图像 |
| 安装 LibreOffice | `choco install libreoffice-fresh` | 不拦截；装不上时改走下面的降级契约 |
| 渲染并检查 | `python -m scripts.render_resume ...` 与 `python tests/visual_check.py` | 报告声称的页面文件不存在、页数与图像数不符、渲染页审计未通过 |
| 留存页面 | `actions/upload-artifact` | 不拦截；把页面图像留在运行里，供人逐页查看 |

渲染的输入是仓库自带的合成样例 `workspace.example/resume-demo/`，中英文各一份，走的是与用户完全相同的 `scripts.render_resume` 入口。转换器只以 `--converter` 显式传入，流水线不会自动发现任何桌面安装。

视觉契约由 `tests/visual_check.py` 持有。它读报告与目录里的文件，只回答一个问题：报告声称的东西是否真的存在。

| 情况 | 必须成立 |
| --- | --- |
| 用了转换器 | `visual_qa` 为 RENDERED；转换出的 PDF 存在；渲染页审计为 PASS；页面图像数与页数一致 |
| 没有转换器 | `visual_qa` 保持 UNVERIFIED；不得列出任何转换产物 |
| 两种情况都要成立 | PDF 机器检查通过、页面图像数与页数一致、`delivery_ready` 恒为 false |

检查器永远不接受 `delivery_ready` 为真。机器检查不能替人接受页面，所以流水线只保证"页面确实被生成并被检查过"，逐页视觉 PASS 仍由人给出。页面图像作为运行产物留存，就是给人看的那份材料。

`windows-latest` 默认既没有 Poppler 也没有 LibreOffice，两者都由流水线补装且步骤 `continue-on-error`。LibreOffice 装不上时视觉 job 仍会成功，但通过的是降级契约：报告必须如实记录没有转换器，DOCX 保持未验证。

### 已退役的试用工作流：Portability trial

`.github/workflows/portability-trial.yml` 曾在 `ubuntu-latest` 上跑同样的依赖、能力报告、静态合同与合成回归，用于评估第二个平台（D13）。结论是不支持 Linux，工作流已删除，不再运行。

## 远端必过

`main` 已启用分支保护（D06、D11）：必过检查是 `Windows, Python 3.11`、`Windows, Python 3.12` 与 `Windows, visual pipeline`，strict 要求分支先与 `main` 同步，必须开 PR，禁止强推与删除分支。管理员不受约束，批准数为 0，单人维护的仓库不会把自己锁死。

Web 工作台 job 先以普通 job 上线并跑通远端构建，观测稳定后再考虑加入必过名单；修改分支保护需要走 REST API，见 G13、G16 的记录。

视觉 job 先以普通 job 上线并跑通真实转换，观测到中英文样例都通过完整渲染契约后，才进入必过名单。

治理分支的远端运行记录（每次推送触发 push 与 pull_request 两次运行）：

| 提交 | 结果 | 原因 |
| --- | --- | --- |
| `5f865d8`、`f330fc6` | 失败 | 路径身份缺陷，只有远端才暴露（G11） |
| `998f0b5` | 通过 | 路径比较收口到一处之后恢复 |
| `e1d9cad` | 失败 | 新测试的断言依赖运行器没有 Poppler（G13b） |
| `376ba57` | 通过 | 断言改为按能力分支之后恢复 |
| `54f86a7` | 失败 | 视觉流水线在中文样例上失败，暴露真实缺陷（G15） |
| `27fbc05` | 通过 | 修复后三个 job 全绿 |
| `6e1b4e9`、`062b3c9` | 失败 | 新增的 Web 工作台 job 在远端失败 5 项：8.3 短名下的路径判定是真实缺陷，另有三处测试期望用了短名拼写（G21） |
| `17904ba` | 通过 | 解析最近的已存在祖先、测试改用真实路径后，四个 job 全绿 |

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
npm ci
npm run build
npm test --prefix apps/bridge
```

`tests/validate.py` 与 CI 使用同一条命令。静态检查不能证明模型判断正确、独立审查真的发生或视觉页面验收通过，这些仍需在真实 Codex 任务与实际渲染环境中确认。
