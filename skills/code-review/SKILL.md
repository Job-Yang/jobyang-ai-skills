---
name: code-review
description: "人机交互代码评审台：面向多仓与单仓改动，生成带架构调用图、分组讲解、行级评论闭环与本地决策日志的可视化评审页，兼顾 PR 合入备料。触发：「/code-review」「打开评审页」「讲讲你改了什么」「处理我的评审评论」「查下当时为什么这么改」「准备提 PR」。不适用：只读找 Bug 与审同事 MR（code-audit）或自动 push。"
---

# Code Review · 人机交互代码评审台

把本地多仓与单仓改动变成「短句概览与调用图 → 分组看修改意图与依据 → 代码行内重点标记与评论 → 本地决策日志可检索」的评审工作台，大幅压低人审 AI 代码的理解成本。

## 核心脚本与按需参考

- **核心引擎**：入口 [review_workbench.py](scripts/review_workbench.py)，配套 [review_git.py](scripts/review_git.py)（多仓扫描、词级对比与符号提取）和 [review_html.py](scripts/review_html.py)（零外链交互界面）。
- **按需查阅**：编写简报 JSON 时查阅 [简报格式说明](references/brief-schema.md)；准备发 PR/MR 或涉及大仓规范时查阅 [PR 拆分与合入前检清单](references/pr-checklist.md)、[多人大仓生产安全清单](references/big-repo-safety.md) 与 [工程工作区契约](references/engineering-workspace.md)。

## 四条常用工作流

### 1. 开启或刷新评审会（默认流程）

1. **先锁定目标工作区（禁止盲扫家目录）**：按下面四级顺序秒级收敛，不做全盘试探：
   - **显式路径优先**：用户指定目录路径时直接使用。
   - **当前对话上下文优先**：正在写代码或刚改完代码的对话里，直接锁定本对话实际修改过的工作区或多仓根目录。
   - **有效工作目录兜底**：当前目录属于某个仓或具体项目多仓根，且不是家目录或系统根目录时，直接使用当前目录。
   - **空白家目录秒问不翻盘**：既无对话上下文又身处家目录或根目录时，禁止遍览子目录或 `ls` 猜仓库，立刻运行 `python3 <skill_dir>/scripts/review_workbench.py search --limit 5 --json` 读取最近评审记录，直接列选项让用户点选。
2. **先核对真实改动与近期决策**：运行下方扫描命令掌握跨仓文件全貌（默认包含未提交与未跟踪新文件，自动忽略各仓 `ignore` 噪音），并用 `search` 回读当前工作区近期决策以防长对话压缩失忆：
   ```bash
   python3 <skill_dir>/scripts/review_workbench.py scan --root <工作区路径> --compact --json
   python3 <skill_dir>/scripts/review_workbench.py search --root <工作区路径> --limit 5
   ```
3. **先自证修稳再写简报**：若自查发现代码缺陷，先自行核实并修好验证，不把半成品疑点甩给评审人；按需查阅 [简报格式说明](references/brief-schema.md)，把 `brief.json` 写入系统临时目录（绝不写入业务代码仓）。写作守四条短原则：
   - **短句分段**：不堆大段文字，节点职责控制在十八字以内，如实标明 `verification_status`。
   - **新增类写总览与调用图**：批量新增绿色代码时，用 `components` 写明每组核心类的职责、重点 `risk` 与失败兜底；工作台会基于 `scan` 提取的 `imports` 自动生成「入口与类调用关系图」（也可用 `call_graph` 显式补全边语义与外部系统边界）。
   - **意图配依据**：每份核心文件写清 `why`（为什么改）与 `evidence`（系统约束、仓内范式或实测依据）。
   - **就地重点标记代替目录**：只对真正需要人拍板、权限安全或核心契约片段打 `spots`（附行号、依据与需确认问题），在工作台直接贴在代码上方，不在顶部堆长路径目录。
4. **生成永久离线画板与独立批注（默认无需常驻服务）**：
   ```bash
   python3 <skill_dir>/scripts/review_workbench.py build --root <工作区路径> --brief /tmp/review-brief.json --open --json
   ```
   每次构建都会把静态画板（`*.html`）和独立批注（`*.annotations.json`）分开落盘。优先交付可点击的离线 HTML 链接给用户慢慢评审（关掉对话或终端也不会断，离线照样能行内加评论、标已审、暂存浏览器并导出批注）；仅当用户明确想要实时自动写盘或页面内点刷新 Diff 时，再按需运行 `serve --open`。

### 2. 处理网页上的行级评论（离线与服务双向闭环）

1. **汇入或读取本轮意见**：若用户贴回了从页面复制的评论、导出了 `.annotations.json` 文件，或此前启用了 `serve` 自动落盘，按下面命令读取或合并进独立批注文件：
   ```bash
   python3 <skill_dir>/scripts/review_workbench.py import-annotations --root <工作区路径> --file <导出的批注路径> --json
   python3 <skill_dir>/scripts/review_workbench.py comments --root <工作区路径> --status open --json
   ```
2. **修稳回复并刷新画板**：针对疑问直接解答；针对需修改的代码完成修复与验证，再用 `reply` 把状态标为 `fixed`（附上改法说明与验证结果），最后带原 `--session` 重跑 `build` 刷新画板与决策日志：
   ```bash
   python3 <skill_dir>/scripts/review_workbench.py reply --root <工作区路径> --comment-id <id> --status fixed --text "<回复与验证说明>"
   python3 <skill_dir>/scripts/review_workbench.py build --root <工作区路径> --session <session_id> --brief /tmp/review-brief.json --json
   ```
3. 提示用户打开新版离线画板或刷新服务页，点「✓ 确认解决」或「↩ 重新打开」。

### 3. 回溯历史为什么这样改

遇到线上异常或隔周忘记当初设计意图时，检索本地仓外决策日志库（支持按关键词、文件路径或跨工作区搜索）：
```bash
python3 <skill_dir>/scripts/review_workbench.py search "<关键词或文件名>" --json
```

### 4. 发 PR/MR 前合入备料（不越权推送）

准备提测或发 PR/MR 时，按需查阅 [PR 拆分与合入前检清单](references/pr-checklist.md) 与 [多人大仓生产安全清单](references/big-repo-safety.md)，运行 `pr-export` 生成审阅者友好的 Markdown 说明（或直接在工作台右上角点击「导出 PR」）：
```bash
python3 <skill_dir>/scripts/review_workbench.py pr-export --root <工作区路径> --base <base-ref>
```

## 安全与零污染边界

- **严守仓外落盘**：评审会话、决策日志与临时简报一律保存在仓外用户数据目录或系统临时目录，绝不污染业务代码仓或修改共享 `.gitignore`。
- **只读扫描与不越权**：查看工作区时绝不擅自回退、清理或切换分支；绝不未经用户明确指示执行 `git push` 或合并分支。
