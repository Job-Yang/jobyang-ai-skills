# 内容信息图 · `content-infographic`

> 专攻文章封面、抽象概念的场景隐喻与高自由度视觉插画——把「只靠方框说不清、靠画面能一眼代入」的核心道理，变成和正文紧咬在一起的配图。

## 与工程绘图的唯二轨道边界（无第三轨）

经历过真实长文踩坑后，全库明确只分两条各司其职、按单张图对象拆单的轨道：

- **严谨结构图全部归 `engineering-docs`（`diagram_kit`）**：无论写 RFC 方案还是技术分享、机制科普，凡是流程图、分支决策、线框关系、分层架构、跨系统拓扑对比、多泳道和状态机，一律走矢量脚本渲染，不费生图 token，保证 2K～3K 清晰度、零错字、零裁边且全篇风格统一。
- **高自由度概念插画与封面归 `content-infographic`（文生图）**：需要想象空间、画面张力、生活比喻或视觉钩子的封面与概念图走文生图，守住「同文风格统一、文字大而少（`≤ 6` 标签 / `≤ 90` 字）、严禁多轮以图改图叠改」硬门禁。

## 核心工作流程与工具

```bash
python3 scripts/doctor.py                      # 进场自检：对账/图片质检与桥接配置状态
python3 scripts/check_linkage.py package.json  # 出图前：查词源、过渡句，硬拦超字数(E7)与流程图(E8)
python3 scripts/gen_image.py "提示词" -o out.png # 桥接：支持 Gemini Nano Banana 3 @ 2K 与退出码3降级
python3 scripts/check_image.py out.png --crop-dir /tmp/crops  # 出图后：验分辨率、格式、防裁边与1:1切片
python3 scripts/fetch_image.py <url> -o out.png  # 签名 URL 下载与图片魔数校验
```

1. **按单张图先判归属再动手**：流程、线框、架构、拓扑对比一律交 `engineering-docs`；封面与场景隐喻留在本技能（用户明示优先）。
2. **质量优先 ＋ 自动降级路由**：已配好的高配 2K 接口（如 Nano Banana 3 @ `2K`）或图像 MCP（缺额退出码 `3` 自动降级） → 宿主原生工具或生图子代理（零配置吃会员额度，必附防叠改派单模板） → Ferry / CLI 桥接。
3. **事前双拦 ＋ 事后切片实检**：`check_linkage.py` 挡住词源脱锚与伪流程图；出图后用 `check_image.py` ＋ 看图工具看 1:1 切片验字，严禁对含字图片做参考图（如 `ImagePaths`）多轮重绘。
