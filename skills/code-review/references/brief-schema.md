# 作者评审简报（`brief.json`）格式说明（按需查阅）

`brief.json` 由 AI 通读源码后生成到系统临时目录，交给 `review_workbench.py build --brief <path>` 合并进可视化工作台与本地决策日志。原则：**短句不堆砌、每条有依据、重点就地圈**。

## 目录

- [顶层字段](#顶层字段)
- [调用链节点（flow）](#调用链节点flow)
- [入口与类调用关系（call_graph）](#入口与类调用关系call_graph)
- [核心类总览（components）](#核心类总览components)
- [业务分组（groups）](#业务分组groups)
- [逐文件说明与重点片段（files & spots）](#逐文件说明与重点片段files--spots)

## 顶层字段

```json
{
  "title": "SystemSchedule 系统日程能力跨仓接入",
  "goal": "一句话（≤40字）交代本次改动解决的核心问题",
  "tradeoffs": [
    { "label": "一期范围", "detail": "只开日历与提醒事项，alarm 保持关闭防误报" },
    { "label": "可测抽象", "detail": "用协议隔离 EventKit，支持无真机单测注入" }
  ],
  "verification": "尚未运行编译与单测（仅静态分析）",
  "verification_status": "unverified",
  "flow": [],
  "call_graph": {},
  "components": [],
  "groups": [],
  "files": {}
}
```

- `verification_status` 可选 `"passed"`、`"unverified"`、`"failed"`（仅实跑通过才用 `"passed"`）。

## 调用链节点（flow）

用于在工作台顶部绘制自适应架构路线图；含重点文件或重点片段的节点会自动在左上角亮出 `★ 重点` 徽章：

```json
"flow": [
  {
    "id": "portal",
    "label": "Portal 权限",
    "subtitle": "补齐 iOS 17 权限与隐私声明",
    "repo": "Portal",
    "group_id": "g1-portal",
    "next": ["launcher"]
  }
]
```

## 入口与类调用关系（call_graph）

用于展示「入口在哪、谁调谁」的可折叠分层类调用图，并与下方「类详情联动区」及「类分析」卡片双向绑定。缺省时，后端会根据 `scan` 提取的 `imports`、类型引用与类符号自动推断分层图并剥离配置噪音；若需更精准的边语义标签或补充外部系统边界，可显式填写：

```json
"call_graph": {
  "nodes": [
    {
      "id": "ScheduleJsBridgeHandler",
      "label": "ScheduleJsBridgeHandler",
      "layer": "entry",
      "kind": "class",
      "exposure": "touches_existing",
      "subtitle": "分发 manageSystemSchedule",
      "methods": ["+ dispatchWebViewCall:"],
      "files": ["AppShell/Sources/Modules/JSAPI/ScheduleJsBridgeHandler.m"]
    },
    {
      "id": "EKEventStore",
      "label": "EKEventStore",
      "layer": "external",
      "kind": "external",
      "exposure": "external",
      "subtitle": "iOS EventKit"
    }
  ],
  "edges": [
    { "from": "ScheduleJsBridgeHandler", "to": "BridgeActionDispatcher", "label": "请求分发", "kind": "call" }
  ]
}
```

- `layer` 可选 `"entry"`、`"service"`、`"adapter"`、`"external"`；`kind` 可选 `"class"`、`"category"`、`"protocol"`、`"external"`。
- 边的 `kind` 可选 `"call"`（实线）、`"extends"`（分类扩展虚线）、`"protocol"`（协议解耦虚线）、`"contract"`（公共定义低调连线）。

## 核心类总览（components）

当本次改动新增了大量绿色代码文件时，用 `components` 按核心类或功能单元写明职责与失败兜底。工作台会渲染出「核心类总览」卡片，并由静态扫描器自动叠加确定性 `risk_signals`（`permission`、`concurrency`、`persistence`、`bridge`、`flag`、`lifecycle`）和更新/新增/删除文件统计；未在 `components` 中显式列出的新增核心文件也会按类主干自动归并：

```json
"components": [
  {
    "name": "AppSystemScheduleService",
    "exposure": "isolated_new",
    "role": "串行调度参数校验、权限检查与日历/提醒适配器路由。",
    "risk": "15 秒信号量超时会阻塞串行队列；update/delete 归入 CalendarRead 防 WriteOnly 误放行。",
    "failure_mode": "灰度关闭或入参非法时在入库前直接回调错误码；权限不足时走授权引导。",
    "files": [
      "CoreBiz/Sources/Modules/SystemSchedule/AppSystemScheduleService.h",
      "CoreBiz/Sources/Modules/SystemSchedule/AppSystemScheduleService.m"
    ]
  }
]
```

- `exposure` 可选 `"isolated_new"`（纯新增代码）或 `"touches_existing"`（更新已有类或挂载原有调用链），省略时后端会根据文件变更状态自动推断。
- `risk`（可选）：用 1 句直指最易出事的风险面或硬限制，工作台会以橙色「风险」高亮置顶展示在普通 `failure_mode` 之上，帮助评审人一眼盯住隐患。

## 业务分组（groups）

按人类最顺的阅读顺序组织。文件标识优先使用 `scan --compact --json` 返回的 `id`（`仓库名/相对路径`，单仓也兼容相对路径）：

```json
"groups": [
  {
    "id": "g1-portal",
    "title": "宿主权限文案与隐私声明（Portal）",
    "summary": "先确认系统授权弹窗与隐私清单配置",
    "files": [
      "Portal/Portal/Portal-Info.plist",
      "Portal/Portal/PrivacyInfo.xcprivacy"
    ]
  }
]
```

## 逐文件说明与重点片段（files & spots）

- **意图配依据**：每份核心文件写清 `why`（1 句说明改什么及动机）与 `evidence`（1–2 句支撑依据，如系统 API 要求、仓内既有范式或实测证据）。
- **文字高亮与减负约定**：关键类名、开关名、错误码与阈值建议用反引号包裹（工作台也会自动对驼峰符号、常量和硬数字做芯片化高亮）；`.strings`、纯声明 `.h`（≤50 行）或机械配置文件只写 1 句 `why` 即可，不必硬凑冗余 `evidence`。
- **就地重点标记 `spots`**：AI 自查发现的 Bug 须先修好；仅把需要人类审阅拍板的片段写成 `spots`，工作台会在保留红绿 Diff 背景的前提下在对应代码上方贴出白板提示卡：

```json
"files": {
  "CoreBiz/Sources/Modules/Config/AppFeatureConfig.m": {
    "why": "新增运行时开关 enableSystemSchedule 供线上随时降级。",
    "evidence": "沿用 FeatureConfigGet boolForKey 既有配置读取范式，默认值为 YES。",
    "priority": "focus",
    "spots": [
      {
        "start_line": 622,
        "end_line": 624,
        "side": "new",
        "title": "默认开关值确认",
        "why": "当前 defaultValue 为 YES，发版即全量开启。",
        "evidence": "AppFeatureConfig.m L622-624 直接读取 FEATURE_SYSTEM_SCHEDULE_ENABLE。",
        "ask": "确认首期是默认全开仅作降级开关，还是应改 NO 走灰度放量？"
      }
    ]
  }
}
```
