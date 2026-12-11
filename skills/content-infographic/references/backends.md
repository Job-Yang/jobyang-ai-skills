# 跨平台能力分级、2K 甜点配置与文生图后端接入

技能本体不绑定任何一家模型厂商。所有写作与视觉规范独立于底层图像引擎；换平台或升级模型时，只需要调整这里的接入方式，不动技能判断逻辑。

> 进场先跑 `python3 scripts/doctor.py`：探测对账、图片质检与桥接脚本状态；宿主原生与插件工具由 Agent 当场查自身工具清单。

## 一、按实测分辨率与清晰度分三档

为什么把分辨率当成硬门槛？实测表明：3:2 横图下，**1K 档（`1248×832`）与 2K 档（`2496×1664`）输出图片 token 只相差约 30%～50%，但 2K 的像素面积是 1K 的 4 倍**（4K 则更慢且性价比低）。因此 **2K 是中文封面与概念插画的甜点分辨率**，1K 有损快图绝不能用来硬塞多字图：

| 能力档位 | 典型后端与实测规格 | 本技能策略 |
|---|---|---|
| **Tier A · 2K 高清强中文** | `gemini-nano-banana-3` @ `2K`（`2496×1664`）或 OpenAI `gpt-image-1`（`1536×1024` PNG） | 主推用于封面、抽象概念隐喻与 `≤ 6` 处中文大字标签；严谨流程图与分层架构仍交 `engineering-docs` |
| **Tier B · 1K 快图 / 有损压缩** | 常见 CLI/IDE 内置 1K 快图（如 Antigravity 内置 `1248×832` 有损 JPG） | **只允许画无字氛围图、文章封面或 `1～4` 处特大标题隐喻**，单次从头生成，禁放小字，禁以图改图 |
| **Tier C · 无可用生图** | 当前宿主无原生/子代理生图、无 MCP，且未配置任何 API | **严禁静默滑落到丑占位图**，按文末缺口契约告知并交付提示词或转结构图 |

## 二、三级后端自动发现顺序（高画质优先 ＋ 缺额自动降级）

1. **已配置的高配文生图接口或图像插件（质量优先）**
   - 当本机显式配好 `CI_IMAGE_PROVIDER` ＋ `CI_IMAGE_MODEL` ＋ 密钥（如 Gemini Nano Banana 3 @ `2K`），或宿主挂载高分文生图 MCP（如 Seedream / Imagen / GPT-Image MCP）时优先走这里。
   - **配额自动降级契约**：若调用 `gen_image.py` 返回退出码 `3`（配额耗尽或限流，HTTP 429/`RESOURCE_EXHAUSTED`），必须向用户如实说明原因，并自动平滑降级到第 2 档宿主内置工具出图（同步收紧文字到 Tier B 少字大字档）。
2. **宿主原生图像工具或内置生图子代理（零配置，吃宿主会员额度）**
   - 例如 Antigravity 内置 `image-generator` 子代理（默认走宿主 Google AI 会员配额）、豆包 `image_gen`、Codex 原生图像工具、Trae 视觉/生图模型。
   - 无需用户额外填 API Key 即可开箱出图，但调用黑盒子代理时**必须附上文末防叠改派单模板**。
3. **本机其它桥接适配**
   - 本机 Ferry ＋ 官方 Codex 原生图（`ferry_codex`），或 `command` 包装任意厂商 CLI。

## 三、Google AI Ultra 配套 Nano Banana 3+（2K 自动追新）接法与通用环境变量

如果你持有 Google AI Ultra 会员，可在 Google AI Studio 领取每月配套开发者信用额度并创建 API Key。建议把 `CI_IMAGE_MODEL` 设为 `auto`——脚本会在每次出图前实时读取 `:models` 列表并按代次自动挑选最新旗舰图像模型（今天自动选中 `gemini-nano-banana-3`，以后出了 3.5 / 4 无需改代码或配置即自动升级），且默认采用 `2K` 甜点清晰度；额度用完或未配置时自动退回宿主内置工具：

1. 用持有会员的个人账号打开 [Google AI Studio 账单页](https://aistudio.google.com/billing) 确认关联计费项目并领取会员开发者额度。
2. 打开 [API Key 页面](https://aistudio.google.com/apikey) 创建一枚 Gemini API Key。
3. 可直接设为本机私密配置文件 `~/.config/content-infographic/env`（推荐 `chmod 600`，跨会话免重复 export 且不进仓库），或直接在终端 export 后跑一次自检（密钥仅走环境变量或 `600` 私密文件，不写进仓库）：

```bash
# 1) Gemini 图像自动追新（auto 实时追 Nano Banana 3 → 3.5 → 4；默认 2K = 2496x1664，兼容 GEMINI_API_KEY）
export CI_IMAGE_PROVIDER=gemini
export CI_IMAGE_MODEL=auto
export CI_IMAGE_SIZE=2K
export GEMINI_API_KEY=<你的_AI_Studio_Key>
python3 scripts/doctor.py --ping

# 2) OpenAI 兼容 / 火山方舟 Seedream
export CI_IMAGE_PROVIDER=ark
export CI_IMAGE_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
export CI_IMAGE_MODEL=doubao-seedream-5-0
export CI_IMAGE_API_KEY=<key>
python3 scripts/gen_image.py "提示词" -o out.png

# 3) 自检端点与参数构造（不消耗生图额度）
python3 scripts/gen_image.py "ping" --dry-run -o out.png
```

`provider=generic` 支持 `CI_IMAGE_PATH` / `CI_IMAGE_URL_FIELD` / `CI_IMAGE_B64_FIELD` 自定义字段；`provider=command` 支持通过 `CI_IMAGE_COMMAND` 包装任意厂商命令行工具。

## 四、子代理防叠改派单模板（调内置生图子代理必附）

由于内置生图子代理看不到本技能规则、且容易为了修一个偏旁自己连做多轮有损 `ImagePaths` 重绘，每次派单给内置生图子代理时**原样附上这段约束**：

```text
【执行铁律（必守）】
1. 只允许从零调用 1 次生图工具生成新图，绝不允许传入参考图（ImagePaths）做二次编辑或局部重绘！
2. 若出图后你自己发现有错字、裁边或元素漏画，严禁自行再调工具修改原图；请直接返回本次生成的文件路径和如实问题描述，交由主流程修改提示词后决定是否从头重出或改走矢量画图。
3. 四周必须留出至少 10%～12% 干净空白边距，严禁文字贴边裁切；除引号清单外禁止印任何小号英文乱码或装饰小字。
```

## 五、缺口告知契约（Tier C 无生图时必守）

当三级探测均不可用或全部失败时，绝不静默伪造占位图：

1. **明说缺口**：明确告诉用户当前宿主未发现原生生图工具或可用 MCP，且未配置环境变量密钥。
2. **给出最小补齐动作**：提示启用宿主生图能力，或按上文环境变量示例配置 Nano Banana 3 @ 2K 并运行 `doctor.py --ping`。
3. **保底交付价值**：结构类图直接转交 `engineering-docs` 的 `diagram_kit`；封面或概念插画跑完 `check_linkage.py` 对账后，直接交付可复制使用的「视觉预设提示词 + 精确上屏文字清单 + 过渡句」。
