#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_linkage.py — check_linkage.py 判别力回归（零三方依赖）。

核心：好图（title/labels 均在锚定正文、有过渡句）必须放行；坏图（另起比喻/自造术语、
裸放图、空过渡）必须拦下。覆盖结构化 title+labels 与向后兼容纯 prompt 引号抽取。
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
CL_PATH = os.path.join(SKILL, "scripts", "check_linkage.py")

spec = importlib.util.spec_from_file_location("check_linkage", CL_PATH)
cl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cl)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" -> {extra}"))
    if not cond:
        fails.append(name)


def codes(E, c):
    return {e["code"] for e in E if e["code"] == c}


SRC = (
    "想象你教一个新员工校对文章……因为训练数据里有新闻、有教材、有代码、有对话、有论文，"
    "「下一个 token 最可能是什么」这个问题，要答得准，模型必须理解世界是什么样的。\n"
    "预训练做的是上面说的那件事：给模型喂海量文本，让它学会「预测下一个 token」。"
    "这阶段结束后，模型学会了大量世界知识，但它不知道怎么「听话」。\n"
    "Instruction Tuning（指令微调）：用「问题-回答」格式的数据继续训练，数据量少得多"
    "（几万到几百万条），模型学会了「当输入是问题时，输出应该是回答」。\n"
    "RLHF（人类反馈强化学习）：让人类标注员对模型的多个输出排序，训练一个「打分模型」，"
    "再用强化学习让语言模型的输出尽量获得高分。\n"
    "这三步可以类比客户端开发：预训练是把整个 SDK 编译好；Instruction Tuning 是在 SDK 基础上"
    "开发应用层逻辑；RLHF 是做用户测试然后迭代产品。"
)

GOOD = {
    "mode": "supplement",
    "source_text": SRC,
    "bridge": "先学知识、再学听话、最后学得让人满意，这三步对应的训练如下图。",
    "caption": "预训练 vs 微调 vs RLHF · 编译 SDK → 应用层 → 用户测试",
    "figure": {
        "kind": "t2i",
        "style": "editorial",
        "title": "预训练、微调、RLHF",
        "labels": [
            {"text": "预训练", "strict": True},
            "把整个 SDK 编译好",
            {"text": "Instruction Tuning", "strict": True},
            "开发应用层逻辑",
            {"text": "RLHF", "strict": True},
            "用户测试迭代产品",
        ],
        "prompt": "现代科技编辑插画风格，渲染以上三阶段概念图，无额外文字。",
    },
}

# 1) 好图：结构化 title+labels 无 ERROR
E, W, _ = cl.evaluate(GOOD)
check("好图（结构化 title+labels）无必改", not E, str([(e["code"], e["text"]) for e in E]))

# 2) 坏图 A：图里另起正文没有的比喻（傅马同学）+ 自造英文阶段名 Pretraining + 脱锚内容
bad = {
    **GOOD,
    "figure": {
        "kind": "t2i",
        "style": "editorial",
        "title": "模型是怎么学会的——三阶段流水线",
        "labels": [
            {"text": "Pretraining", "strict": True},
            "背下整个互联网",
            {"text": "傅马同学", "strict": True},
            "Instruction Tuning",
            "RLHF",
        ],
        "prompt": "...",
    },
}
E, W, _ = cl.evaluate(bad)
etexts = " ".join(e["text"] for e in E)
check("坏图抓到另起比喻「傅马同学」", any("傅马" in e["text"] for e in E), etexts)
check("坏图抓到自造术语 Pretraining", any(e["code"] == "E2" for e in E), str(codes(E, "E2")))
check("坏图抓到「背下整个互联网」脱锚", any("背下整个互联网" in e["text"] for e in E), etexts)

# 3) 坏图 B：裸放（无过渡句）
b2 = {**GOOD, "bridge": ""}
E, _, _ = cl.evaluate(b2)
check("无过渡句报 E1", any(e["code"] == "E1" for e in E))

# 4) 坏图 C：空指图（只有"如下图所示"，没点图里东西）
b3 = {**GOOD, "bridge": "如下图所示。"}
E, _, _ = cl.evaluate(b3)
check("空指图报 E1/E5", any(e["code"] in ("E1", "E5") for e in E))

# 5) 坏图 D：过渡句完全不涉及图内标题/标签（E6）
b3b = {**GOOD, "bridge": "下面这张图片帮你梳理核心流程和关键结论。"}
E, _, _ = cl.evaluate(b3b)
check("过渡句不点图内词报 E6", any(e["code"] == "E6" for e in E), str(E))

# 6) 坏图 E：图自造数字（正文没有 90%）
b4 = {
    **GOOD,
    "figure": {
        "kind": "t2i",
        "title": "预训练、微调、RLHF",
        "labels": ["学会 90% 的世界知识", "当输入是问题时，输出应该是回答"],
    },
}
E, _, _ = cl.evaluate(b4)
check("图自造数字 90% 报 E3", any(e["code"] == "E3" for e in E))

# 7) 缺锚定正文
b5 = {
    "mode": "supplement",
    "source_text": "",
    "bridge": "流程如下图",
    "figure": {"kind": "t2i", "title": "测试", "labels": ["a", "b"]},
}
E, _, _ = cl.evaluate(b5)
check("缺锚定正文报 E0", any(e["code"] == "E0" for e in E))

# 8) 封面：无过渡句也放行（title 与 prompt 引号均对账）
cov = {
    "cover": True,
    "mode": "supplement",
    "source_text": SRC,
    "figure": {
        "kind": "cover",
        "style": "narrative",
        "title": "预训练、微调、RLHF",
        "prompt": "叙事插画封面，画面只有引号标题「预训练、微调、RLHF」",
    },
}
E, _, _ = cl.evaluate(cov)
check("封面免过渡句且无必改", not E, str(E))

# 9) 向后兼容：不填 labels 只写 prompt 引号，照样抽取并对账通过
t2i_legacy = {
    **GOOD,
    "figure": {
        "kind": "t2i",
        "prompt": "现代科技编辑插画风格，渲染「预训练」「指令微调」「RLHF」三张卡片，除此不出现其它文字",
    },
}
E, _, _ = cl.evaluate(t2i_legacy)
check("纯 prompt 引号模式兼容通过", not E, str(E))

# 10) replace 模式：图里保留 source 术语通过，kept+图都丢术语时 W5 告警
rep_ok = {
    **GOOD,
    "mode": "replace",
    "kept_text": "先看三阶段训练流程。",
}
E, W, _ = cl.evaluate(rep_ok)
check("replace 模式保留图术语无必改", not E, str(E))
rep_miss = {
    **rep_ok,
    "figure": {
        "kind": "t2i",
        "title": "预训练、微调、RLHF",
        "labels": ["学会了大量世界知识", "当输入是问题时"],
    },
}
_, W_miss, _ = cl.evaluate(rep_miss)
check(
    "replace 模式漏 Instruction 术语触发 W5",
    any(w["code"] == "W5" and "instruction" in w["text"].lower() for w in W_miss),
    str(W_miss),
)

# 11) allow_new 对中文新比喻与数字同样生效
an = {
    "mode": "supplement",
    "source_text": "缓存把热数据留在内存，请求不用每次回源查库。",
    "allow_new": ["图书馆书车", "24小时"],
    "bridge": "把缓存想成图书馆书车，流程如下图。",
    "caption": "图书馆书车比喻",
    "figure": {
        "kind": "t2i",
        "title": "图书馆书车",
        "labels": ["缓存留在内存 24 小时", "书车里没有再查库"],
    },
}
E_an, _, _ = cl.evaluate(an)
check("allow_new 对中文与数字生效", not E_an, str(E_an))

# 12) E7：标签数量超过 6 处被拦
too_many_labels = {
    **GOOD,
    "figure": {
        "kind": "t2i",
        "title": "预训练、微调、RLHF",
        "labels": ["预训练", "海量文本", "教材", "论文", "指令微调", "问答", "RLHF", "打分模型"],
        "prompt": "叙事概念插画",
    },
}
E_lbl, _, _ = cl.evaluate(too_many_labels)
check("超 6 处标签报 E7", any(e["code"] == "E7" for e in E_lbl), str(E_lbl))

# 13) E7：标签虽少于 6 处但总字数超 90 字仍被拦
too_dense_chars = {
    **GOOD,
    "figure": {
        "kind": "t2i",
        "title": "预训练、微调、RLHF",
        "labels": [
            "给模型喂海量文本有新闻有教材有代码有对话有论文学会世界知识但不知怎么听话",
            "用问题回答格式的数据继续训练学会当输入是问题时输出应该是回答的做法",
            "让人类标注员对模型的多个输出排序训练一个打分模型再用强化学习让模型得高分",
        ],
        "prompt": "叙事概念插画",
    },
}
E_char, _, _ = cl.evaluate(too_dense_chars)
check("超 90 字密度报 E7", any(e["code"] == "E7" for e in E_char), str(E_char))

# 14) E8：严谨流程图/架构图/多箭头强转 engineering-docs，且 force_t2i=True 可显式放行
for desc, fig_override in [
    ("prompt含分支流程图", {"kind": "t2i", "title": "预训练、微调、RLHF", "labels": ["预训练"], "prompt": "画出三阶段分支流程图"}),
    ("title含分层架构图", {"kind": "t2i", "title": "分层架构图：预训练与微调", "labels": ["预训练"], "prompt": "现代编辑风"}),
    ("labels含多处箭头", {"kind": "t2i", "title": "预训练、微调、RLHF", "labels": ["预训练 → 微调 → RLHF"], "prompt": "概念插画"}),
]:
    E_e8, _, _ = cl.evaluate({**GOOD, "figure": fig_override})
    check(f"{desc}报 E8", any(e["code"] == "E8" for e in E_e8), str(E_e8))

forced = {
    **GOOD,
    "force_t2i": True,
    "figure": {
        "kind": "t2i",
        "title": "预训练、微调、RLHF",
        "labels": ["预训练", "RLHF"],
        "prompt": "用户明示用文生图绘制三阶段概念流程图",
    },
}
E_forced, _, _ = cl.evaluate(forced)
check("force_t2i=True 可放行 E8", not any(e["code"] == "E8" for e in E_forced), str(E_forced))

print()
if fails:
    print(f"==== {len(fails)} 项失败：{fails}")
    sys.exit(1)
print("ALL LINKAGE TESTS PASSED")
