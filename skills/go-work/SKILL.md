---
name: go-work
description: "按已确认方案分步写代码并落地：轻量协调、独立上下文提交与并行 worktree，支持断点续跑和归档。触发：「方案没问题了开始写代码」「按计划分步实现」「接着上次继续做」。不适用：无方案微改或设计拆步（implement-spec）。"
---

# Go Work · 低上下文分步编码执行

主会话只做轻量调度、不囤源码和冗长日志；每步独立上下文落地、进度交由 Git 或本地状态持久化，随时跨会话无损续跑。

## 1. 开工检查与状态熔断

1. **定位 Spec 与工作区**：按 [工程工作区契约](references/engineering-workspace.md) 锁定当前开放 Spec（个人仓 `docs/spec/<slug>.md`；大仓与多仓工作区 `.agent-work/spec/<slug>.md`）；若无开放 Spec 且属范围清晰的可逆研发改动，直接编码并验证即可，不必强走重流程（确需跨模块规划再按需用 `implement-spec`）。
2. **上游漂移与进度核验**：
   - 用配套 [workspace_guard.py](scripts/workspace_guard.py) 运行 `python3 <skill_dir>/scripts/workspace_guard.py verify-hash --spec <spec.md> --root <目标仓或工作区路径>`，返回 `2` 说明上游需求已改动，提示确认是否回 `implement-spec` 同步；
   - 运行 `python3 <skill_dir>/scripts/workspace_guard.py progress --spec <spec.md> --root <目标仓或工作区路径>` 算出 `landed` 与 `ready` 步骤；若发现其他分支存在同 slug 未合入提交，先汇报给用户裁决，不覆盖并行工作。
3. **Spec 偏差分级处理**：执行期遇到字段名、辅助函数等小细节偏差，在可逆范围内直接修正代码并在交付中说明，不必为小偏差强行中断；仅当核心架构、外部契约或目标方向变更时才停下与用户对齐。

## 2. 轻量协调与步步落地

- **控制主上下文膨胀**：仅多步大任务（≥3 步或跨模块）才按需启用子代理与日志重定向，1–2 步小改动或不支持子代理的宿主走 `Inline` 模式直接在主会话按步落地并同样保持验证日志重定向；大任务下主协调会话只持有 Spec 全文、步骤状态与每步 ≤ 3 行的结果简报，**不在主会话大段读业务源码，也不直接打印完整构建／测试日志**（验证命令输出重定向到临时日志文件，仅失败时 `tail -40` 排障）。
- **执行器选型与子代理简报**：`Fork / Fresh / Inline` 选型、子代理 3 行回执模板、临时 detached worktree 并行（无 `After` 冲突步最多 3 路，遇 Rust/C++/iOS 等冷构建耗分钟级大仓自动降级串行）与同一根因最多重试 2 轮规则，按需查阅 [执行器协议与并发规范](references/runner-protocol.md)。
- **双轨进度落盘**：
  - 个人仓（`repo`）：1 步 1 提交并在 Commit 正文末附加 `Spec-Step: <slug>#<n>` trailer（仅暂存本步文件）；
  - 多人公司大仓（`local`）与多仓工作区（`multi-repo`）：尊重团队 Commit 规范（不强塞 trailer），每步提交或验证通过后运行 `python3 <skill_dir>/scripts/workspace_guard.py record-step --slug <slug> --step <n> --sha <sha> --spec <spec.md> --root <目标仓或工作区路径>` 写入 `.agent-work/state/<slug>.json`（`multi-repo` 可填 `<子仓>:<sha>` 或 `verified`，且不在非 Git 伞目录执行 `git worktree` / `git log`）。如需 `rebase`，先记录原分支 SHA 以便 `reflog` 撤回。

## 3. 完工检查、归档与收口

1. **全树／受影响校验**：所有步骤落地后跑通全套受影响检查（含个人仓特性文档 `Status: shipped` 更新），跨模块或 UI 交付且本机装有 `iloop` 时可按需用 `iloop status` 查看证据缺口并用 `iloop gate --json` 做无状态收口机验（团队执行器或 `iloop capture` 留下的证据记录会自动读取，也可显式传 `--test-log` / `--artifact`）；遇到明显拼写、导入或断言小错直接修正重跑，仅在同一根因卡住 2–3 轮或缺少环境权限时带最后 40 行日志报障停手。
2. **归档 Spec 防搜索污染**：运行 `python3 <skill_dir>/scripts/workspace_guard.py archive --spec <spec.md> --root <目标仓或工作区路径>`（个人仓且已入库自动 `git mv`，同步写好 `archived/.ignore` 含 `*` 并自动暂存）；若用 `repo` 模式且尚未推送，可合并进最后一步或补充收尾提交。
3. **清理临时树与交接**：单仓执行 `git worktree list` 与 `git log --oneline <start>..HEAD` 确认无遗留临时工作树并汇总；`multi-repo` 按实际改动子仓分别汇总变更与验证结果。**绝不擅自执行 `git push`**；建议下一步按需走 `code-review` 展开可视化评审与备料，或用 `code-audit` 独立排雷（两者均支持直接传入多仓伞目录 `--root`）。
