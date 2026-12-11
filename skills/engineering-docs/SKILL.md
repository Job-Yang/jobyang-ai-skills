---
name: engineering-docs
description: "写、改、评审研发技术文档（技术方案、系统设计、RFC、ADR、重构迁移），主次分明；并用 diagram_kit 统一画一切严谨工程图与流程图（架构、分支流程、泳道、时序、状态、拓扑对比），不手写 mermaid。触发：「写技术方案」「画架构图/流程图」「重画工程图」「评审 RFC」。不适用：纯润色、封面与概念插画（content-infographic）、产品原型（style-compass）。"
license: MIT
---

# 研发技术文档

按工程推演逻辑把背景、现状、选型对比、详细设计与验证回退讲透；图让人一眼看出重点，并且以后能直接改。下面先说交付物长什么样，再说怎么做。

## 触发与归属：只要在技术文档里画工程图，就是本技能

不需要用户点名“用 engineering-docs 画图”，在技术方案/系统设计/RFC/ADR/设计评审/迁移方案里**新增、修改或替换**工程图（含服务、模块、容器、节点、角色、状态、表实体、数据流及其关系）即走本技能。**全部图型统一用 `diagram_kit render` 声明式 JSON 生成（不手写 mermaid、临时 SVG 或飞书画板 DSL 从零摆节点）；缺能力在渲染前拒绝，不自动换图。已有已审阅 `.py` API 可用 `Diagram.deliver()`。**

归属优先级：1. 工程结构/流程/泳道/时序/状态/数据流/ER/部署/排期/看板/全景脑图/飞轮 → **本技能**组织事实，由 `scripts/diagram_kit.py render` 选注册实现并出回执；2. 定制统计散点图 → 通用可视化（ECharts 等）；3. 飞书画板等平台 → 仅作**发布适配器**。

**他技能只借图、不抢正文**：`feynman-explainer`、`writing-craft` 与分析复盘稿需画**严谨流程图、分支决策、分层架构、系统拓扑对比**或 `architecture-blueprint`／`dashboard`／`panorama-mindmap`／`flywheel` 时，直接调 `scripts/diagram_kit.py render`（或 Python `Diagram.deliver()`）独立出 2x 矢量图；正文归原技能，**不强制套用 RFC 的 `doc_check.py` 校验**，既保证全篇字体锐利、箭头严密，又天然保持同文多图风格一致。需要一页式讲解或速读页时，可用 Explainer 联动图表。

## 绘图边界：内容归本技能，绘制归后端，平台只发布

- **先判能力再画**：确需画图时按需读取 `references/diagram-capabilities.md` 运行 `diagram_kit capabilities`；采用 `version=1、type、meta＋payload` 统一输入（副标题可省，不补造文案），分区成员显式声明。
- **检查后交付**：终稿装配后查 scene、SVG 语义与指纹回执；浏览器导出观测不替代独立视觉验收（`browser_verified=false` 不冒称已认可）。所有图保留统一 JSON 与 scene（已有 `.py` 保留；draw.io 仅自由对象图支持真实节点绑定，禁嵌 SVG 冒充可编辑；一页式讲解保留 `.archify.md`）。静态图从成品导出，平台只作承载。

## 交付物

### 正文：推演顺序与自包含设计

默认走 `templates/tech-design.md`：按「背景与目标 → 现状与问题定位 → 方案选型（先对比再结论）→ 详细设计（架构、协议与施工参数全在正文）→ 测试验证与回退 → 排期、风险与待办」展开；有外接模板时沿用其一级目录；RFC 模式（`--mode rfc`）首屏放精简 TL;DR（≤ 450 字）。

| 层 | 位置 | 内容 |
| --- | --- | --- |
| 开篇 | `背景与目标`（或 RFC 导语） | 为什么做、范围边界；摸底与选型先摆事实再下判断 |
| 章节 | H2 与自然小节 | 3–7 个无编号短标题；按需用简短导语或直接进 `###` 子节，不强迫未比先拍结论 |
| 正文与附录 | H3、表、列表与可选附录 | 架构、协议、配置、改造步骤与验收留在正文；附录完全可选，仅放原始源码或日志摘录作溯源备查 |

章节组织与写法细则见 `references/writing-contract.md`。

### 正文格式：结构优先，节奏自然

读者是扫读的，忌堆大段纯文字，也忌机械套格：

- **先判形状再落笔**：对比/风险/多属性 → 表格；步骤 → 有序列表；并列属性 → `- **标签**：内容`；结论/注意/回退 → `>` 引用块；因果推理直接写 1–3 句白话短段。
- **人类可读与降噪红线**：
  - **语义留正文，坐标进链接或附录**：40 位 SHA、UUID、长时间戳版本串、机器流水迭代号、成串构建/工单/日志单号、逐行行号、精确字节数与本机未发布路径不裸铺正文和主表；摸底章写结论与约束，不铺核查样本清单；有地址的收进语义链接，无链接但确需溯源的沉到文末可选附录，正文写现象结论与人类量级（如「约 340 KB」「20 余次构建失败」）。
  - **反引号节制与去堆砌**：行内代码只包代码符号、字段名、配置键、命令与真实路径；日期、时刻、常见版本号、普通数字与状态词用正常文本，同一模块或仓名不在全篇反复套灰框。列表项 ≤ 2 行，单句不连套多层括号塞元信息；同一个事实全篇只立一次。
  - **去公文腔**：不用满篇「须」、排比「零 XX」和战报黑话；表格前后留一句点题或结论，不硬塞纯表伪列表。
- **反文字墙与完整度底线**：因果推理段保持完整清晰（视觉可读短段不硬剁碎），属性与对比优先用表格、列表或引用块切开节奏；每段/项关键词加粗不超过 2 处（≤ 16 字）。平台专属适配交对应发布技能处理，不因迁就某个平台强拆 5–6 列对齐表或剥离行内代码。
- 宁可在正文把核心实现、异常边界与回退步骤写透，也不为了凑短篇幅把方案缩成只抄草稿的空壳提纲。

形状对照表和改写示例见 `references/formatting.md`；同源有 `haohao-shuohua/references/reader-layout.md` 时，本技能为其最高密度档。

### 图：先选图型，再画

**卡片图不是默认图型。** 最常见的失败是每张图都画成「分区 + 白卡片 + 折线 + 结论卡」。画之前先认关系的形状：

| 关系形状 | 统一图型 |
| --- | --- |
| 运行单元、接口、子模块与部署边界 | `architecture`／`architecture-blueprint` |
| 多角色交接、条件门、闭环 | `workflow` |
| 消息的先后与返回 | `sequence` |
| 状态与事件迁移 | `lifecycle` |
| 实体、字段与基数 | `erd`／`class` |
| 数据的来源、转换与落点 | `dataflow` |
| 单父级包含 / 多维全景拆解 | `tree`／`panorama-mindmap` |
| 阶段×能力类型、横切覆盖 | `capability_map` |
| 正反馈飞轮与底层护栏 | `flywheel` |
| KPI、排名对比、预测趋势与驱动拆解 | `dashboard` |
| 日期、耗时与重叠 | `timeline`／`waterfall`／`gantt` |

- 先明确读者要回答的问题，再定主路径、归属、条件与图型，不用卡片数量、步数硬判图型。
- **信息密度**：图补充正文/表格未直接呈现的关系；高密度架构优先用 `architecture-blueprint` 填实 `code`/`rows`/`chips` 与连线动词，不画空心框。
- 选型见 `references/diagram-selection.md`，能力见 `references/diagram-capabilities.md`，高密度 Schema 见 `references/insight-layouts.md`，覆盖矩阵见 `references/capability-map.md`，执行见 `references/archify-bridge.md`。

### 图与阅读页的交付

| 产物 | 修改源 | 展示 |
| --- | --- | --- |
| 全部工程图与专用视图 | 统一JSON＋scene；兼容既有JSON／Python API | 同一自包含中文HTML，按实际能力导出固定主题SVG／PNG |
| 自由对象图 | 同上；已有 `.py` 保留 | 另支持真实节点与绑定的draw.io |
| 一页式讲解 | `.archify.md` 与引用数据 | Explainer HTML，图表、步骤、来源联动 |

全部绘图以 `theme.json` 为唯一色源：默认 `document-roles` 低饱和色面，分析看板、脑图与飞轮默认或以 `"preset": "insight"` 启用洞察风（均支持 `light`／`dark`／`plain`）。角色、分类、重点、状态分开，规则见 `references/visual-design.md`。

**额外阅读能力按需用**：技术方案的速读页、机制讲解、分享稿可以借用 Explainer 的一页图文组合、步骤定位、来源和代码片段、面板局部修订。它不替作者取证，不改变原文体，也不把所有正文强制改成网页；说明见 `references/archify-reading.md`。

平台无关交付见 `references/portable-delivery.md`，飞书发布读 `references/lark-publish.md`。静态图与正文默认分发，交互页按平台能力作独立附件或链接。

自由对象／Python API读 `references/diagram-system.md`；统一输入与执行读 `references/archify-bridge.md`。已审阅脚本示例为 `assets/examples/personal-harness/arch.py`。

## 工作流

1. **确认任务（新建或更新技术方案）**：谁读、做什么、覆盖什么范围。模式：新建 / 更新已有文档（先通读全文和图；大改骨架过 `sansi-erhouxing`）/ 评审 / 模板适配（团队有模板时先读范例，按 `references/template-adaptation.md` 沿用骨架）。
2. **收集上下文，默认直接推进**：先读材料与代码；所有技术方案、接入设计与选型文档（含前置源码排查）均由本技能主笔，**不转交** `feynman-explainer` 写成科普问答；涉机制核实只在检索与分析前参考 `feynman-explainer` 同水位核实范例并复用事实结论。既有一手文档仅作独立输入，不辩论不贬损（见 `references/writing-contract.md`）。上下文已经充分时直接起草，只追问关键缺口；平台技能只作读写。边聊边写见 `references/collaboration-workflow.md`。
3. **建立工程判断**：现状事实、问题、目标约束、候选、决定与代价、落地设计、风险、验证发布回退、未决问题。这是检查顺序不是目录。完整模型见 `references/decision-model.md`。
4. **搭自然推演骨架**：先列出无编号短标题大纲（团队模板对齐一级骨架），摸底和选型留出「事实 → 对比 → 结论」顺序；不提前剧透拍板图；不写对话来源、个人信息、编造默认值（参考值标「参考建议，待评审确认」）或「输入未指定」；待拍板与 TODO 默认置底（RFC 模式才置顶）。
5. **填实详细设计**：在正文直接写全协议、配置、核心改造与边界处理，确保正文不打开附录即可评审与施工；若输入草稿只有核心骨架，主动补齐关键的容错、并发与资源生命周期处理，不原样照抄草稿交差。可用 `python3 scripts/doc_check.py doc.md --source <材料>` 核对段落墙与套话。
6. **设计必要的图**：仅在确需图示讲清结构、时序或状态时（见 `references/diagram-guidance.md`），以 `meta＋payload` 调 `diagram_kit render` 出图并核对；不手写 mermaid 或临时 SVG 脚本，已有 `.py` API 用 `to_input()`/`deliver()`。轻量改动或无渲染环境时可用纯文字示意占位，**严禁伪造未生成的本地图片死链，评审施工图也不得退回 `content-infographic` 位图顶替可编辑工程图**；渲染与降级链见 `references/portable-delivery.md`。
7. **检查与交付**：过 `doc_check.py` 检查结构与降噪；长方案或待发布成稿默认过 `haohao-shuohua` 洗去 AI 味、工程公文腔与多余括号/坐标（只改语言与降噪，**不把表、列表、引用块改回段落，不把 H2 短词改论点句**，不附修改报告，改后复跑 `doc_check.py`）。高风险方案做独立读者测试，走 `references/quality-gates.md` 与 `references/human-reading.md`；先交付平台通用源与静态图，再发布（发布到某个平台只是可选的最后一步，平台只承载成文，缺权不阻塞并写明阻塞项）。

复杂流程读 `references/process-modeling.md`，数据图读 `references/data-charts.md`，图型内容要求读 `references/diagram-guidance.md`，团队模板读 `references/template-adaptation.md`。

## 依赖原则：核心零依赖，可选自动补

- Python内存API／SVG兼容save仍只靠标准库；统一交付需要Node.js 18+及独立Playwright＋匹配Chromium（优先自动探测全局、`.deps/playwright`、`~/.cache/engineering-docs/playwright` 或复用系统Chrome）。编译器随包固定版本，不安装／升级Node或Archify，缺依赖明确拒绝。
- 定量图需要matplotlib／numpy，先查已有依赖；仅在获准时通过 `bootstrap.py` 隔离到 `.deps`。`ENGINEERING_DOCS_DEPS_DIR` 可指定本次数据目录，不动系统环境。
- 平台SVG固化light／dark／plain，解析CSS变量与继承样式，PNG使用同一清理过的SVG。HTML交互不进入静态图；目标平台原生导入／连线绑定另按实际环境验证。

| 脚本 | 用途 |
| --- | --- |
| `scripts/archify_bridge.py` | 兼容门面；render委托统一交付，explain／compare／patch保留原方法 |
| `scripts/doc_check.py` | 标题、段落墙、套话与隐私硬伤检查 |
| `scripts/diagram_kit.py` | 唯一公共CLI／Python门面：render／capabilities／check；兼容save／svg／drawio |
| `scripts/diagram_check.py` | SVG 格式/字号/色系/比例检查；`--board` 加飞书兼容检查 |
| `scripts/bootstrap.py` | 可选依赖自动安装与失败提示 |
| `scripts/lark_bind.py` | 可选适配器：连线绑定节点的飞书画板数据 |
| `scripts/engineering_docs.py` | 严格模式：`init`/`validate`/`readability`/`transition` |
| `scripts/diagram_runtime.py`／`diagram_scene.py`／`diagram_adapter.mjs` | 内部注册、Schema适配、完整scene、查看器装配与统一检查／交付 |
| `scripts/render_templates.py`／`insight_layouts.py`／`planning_layouts.py` | 专用布局、高密度蓝图/看板/脑图/飞轮与有界排期 |

## 使用边界

使用：技术方案、系统设计、RFC、ADR、重构、迁移、性能方案；把代码、接口、运行证据和讨论整理成可评审文档；评审方案是否可信、可实施、可验证、可回退；画各类技术图；映射团队模板。

不用：纯润色、教程、API 手册、未形成工程决定的调研、技术观点文章和非技术文档不用；面向读者的技术分享文/talk/slides 与观点/长评（不形成评审决策）走 `writing-craft`，本技能只接需要评审/拍板的方案与配套架构图。

与 `content-infographic`（缺失可跳过）的分工：本技能出**一切严谨结构图与流程图**（架构分层、分支流程、跨系统拓扑对比、多泳道/时序/状态机/ER，2x 矢量锐利、同文风格统一且保留可编辑源）；`content-infographic` 出**高自由度文生图插画与封面**（场景隐喻、概念张力与少字视觉钩子）。同一篇文章按单张图精确分流，绝不把流程图或架构框交给文生图硬画。

与 `style-compass` 分工：交互式产品界面原型与视觉系统走 `style-compass`；本技能专注工程评审方案、严谨工程图与速读页。

下游编码交接：方案 RFC/ADR 评审拍板后，如需进一步编译为编码阶段逐提交落地的深模块接口与步骤，可由 `implement-spec` 承接；若要在动工前做跨上下文独立盲审挑刺，可交 `spec-battle`。

OPC 独立交接：复用用户材料和指定输出位置，不依赖 iLoop；需要信封封装或打包时读 `references/handoff.md`。
