---
name: spec-battle
description: "写代码前对方案、需求或实现计划做干净上下文盲审：独立核实源码提四件套异议，答辩后交人裁决。触发：「开工前帮我把把关」「挑下方案毛病」「看看有没有隐藏坑」「battle 一下」。不适用：审代码改动（code-audit）或修 Bug。"
---

# Spec Battle · 方案与规格对抗盲审

用「没看过前期讨论的全新实现者」视角按需对抗盲审高风险或复杂 PRD、RFC 或实现 Spec；作者拿证据答辩，最终争议交由人拍板（中小改动无需强跑）。

> **按需硬边界：** ① 高风险或复杂 Spec 审前先查 `Source` 摘要漂移并排除已落地步骤；② 开放 Spec 重点核查**假符号／假路径、违背 `Project status` 的删表／破兼容、并行 `After` 同改一文件碰撞、含糊形容词（如“优雅地／合理”）无量化阈值**四类硬伤，均带齐四件套；③ 走「起诉 → 四分答辩 → 限追问 1 轮 → 人裁」；④ 如约定回流重写开放 Spec，可先输出 `Hand-off` 清单交 `implement-spec` 重算（勿因轻微文案偏差卡死流程）。

## 1. 锁定审阅快照与前置熔断

1. **选定对象与工作区**：按 [工程工作区契约](references/engineering-workspace.md) 定位开放文档（归档 Spec 只做记录不再对抗）。
2. **版本钉死与漂移熔断**：
   - 用配套 [workspace_guard.py](scripts/workspace_guard.py) 运行 `python3 <skill_dir>/scripts/workspace_guard.py hash <doc>` 记录本次对抗基线短摘要；
   - 若审阅对象是实现 Spec，先运行 `python3 <skill_dir>/scripts/workspace_guard.py verify-hash --spec <spec.md> --root <目标仓或工作区路径>`；**上游需求已漂移报 1 条 `blocker` 并提醒用户确认是否先回 `implement-spec` 同步**；
   - 运行 `python3 <skill_dir>/scripts/workspace_guard.py progress --spec <spec.md> --root <目标仓或工作区路径>`：已落盘步骤属既有代码（若要审改交给 `code-audit`），本轮只审尚未落地步骤及其接口契约。

## 2. 选定独立检察视角（防自我确认偏误）

- **当前会话写了这份文档，且宿主支持子代理**：启动**全新只读子代理**充当检察方（绝不 `fork` 当前对话！不传前期讨论总结与意图说明，若用户指定跨模型如 Codex 更佳）；仅向子代理提供文档路径与 [检察四镜与证据门槛](references/prosecution.md)。
- **当前会话写了文档，但无子代理**：在汇报顶部注明「当前会话自审，存在作者锚定风险」，直接严格按字面文本（而非记忆意图）逐条起诉，不额外多卡一轮确认。
- **新会话启动**：直接以只读检察方身份读源码与文档起诉，由用户或原文作者答辩。

## 3. 四步对抗协议（只查真伤，限一轮追问）

1. **Prosecute（起诉）**：检察方按需查阅 [检察四镜与证据门槛](references/prosecution.md)，逐镜排查后提出异议。**每条异议均需带齐四件套（精确位置、失效场景 `Breaks when`、实读代码/文档证据、收敛条件 `To close`）**；缺项直接丢弃，0 异议通过属合法结论。
2. **Defend（答辩）**：辩方对每条异议只做四选一回应（严禁替检察方改弱原问题）：
   - `Refute`：引证源码、文档条款或门槛漏洞驳回；
   - `Fix`：承认遗漏或错误，给出具体替换文本与依据出处；
   - `Open`：原文对某真实权衡未作决定，附推荐方案与理由交人裁决；
   - `Out of scope`：指出已被 `Not this` 排除或归属上游/下游另一类文档。
3. **Press（限追问一轮）**：检察方对 `Refute / Out of scope / Fix` 逐条回应 `accept` 或 `press`（给出反证场景或修复仍漏的边界），**每条至多追问 1 轮**防止拉锯死循环；`Open` 项不追问直接上交。
4. **Rule & Apply（人工终裁与写入隔离）**：
   - 一次性向用户呈现「待裁决争议（含正反陈述）」「已拟妥待确认修改」「已化解项」，`overruled` 项保留风险记录；
   - **分层写入策略**：PRD / 单特性需求 / RFC 与轻微措辞修正可在用户拍板后原地更新；涉及模块接口或步骤结构变更的开放 Spec，输出逐条 `Hand-off` 清单回流给 `implement-spec` 按深模块设计重算落地。
