#!/usr/bin/env python3
"""Check that a Markdown engineering doc reads top-down with clear layering.

The skim layer is what a busy reader actually reads: the title, optional opening summary,
every H2 heading and the first paragraph under it. Two modes are supported:
- design / auto (default): fits standard background-first tech design & team templates
  where H1 goes straight into ``## 背景与目标`` and open TODOs live at the end.
- rfc: strict single-decision RFC/ADR mode requiring a pre-H2 executive summary.

    python3 doc_check.py doc.md               # check in default design/auto mode
    python3 doc_check.py doc.md --mode rfc    # enforce pre-H2 conclusion/decision block
    python3 doc_check.py doc.md --skim        # print the skim layer to proofread it
    python3 doc_check.py doc.md --json        # machine-readable
    python3 doc_check.py doc.md --source brief.md   # domain words from the brief are not jargon

Exit code 1 means a structural error (missing title, or missing first screen in rfc mode).
Warnings never fail the run unless --strict is given.
"""
import argparse
import json
import re
import sys
from pathlib import Path

BUDGET = {
    "first_screen_max": 450,   # chars before the first H2: conclusion, decision ask, overview figure
    "h2_min": 3, "h2_max": 9,  # main-line chapters, appendix excluded
    "h2_title_max": 20,
    "lead_max": 150,           # optional short lead paragraph under H2
    "para_max": 125,           # visual chars (inline code capped at 8 chars) before suggesting split
    "prose_run_max": 2,        # consecutive plain paragraphs before readers lose the shape
    "section_needs_structure": 300,  # a chapter body this long needs at least one table or list
    "prose_share_max": 0.55,   # plain-paragraph chars / all chars: above this the doc reads as an essay
    "skim_ratio_min": 0.08, "skim_ratio_max": 0.45,
    "ai_per_1k": 3.0, "bold_per_1k": 25.0, "bold_len_max": 16, "bold_per_block": 2,
    "arrows_per_1k": 12.0, "bullet_line_share": 0.8,
}
GENERIC_H2 = {"概述", "简介", "总结", "其他", "说明", "介绍", "正文", "详情", "方案", "设计",
              "概要", "小结", "结论", "附注", "备注"}
# Headings are a short topic word, like a TOC entry — no numbering, no sentence.
HEADING_NUMBER_RE = re.compile(
    r"^\s*(?:第\s*[0-9０-９一二三四五六七八九十百]+\s*[步阶段部分章节条款]"
    r"|[0-9０-９]+[\.、\)）]"
    r"|[（(][0-9０-９]+[）)]"
    r"|[一二三四五六七八九十]+[、\.])\s*"
)
HEADING_SENTENCE_END = ("是什么", "怎么样", "怎么办", "为什么", "怎么做", "如何", "多少", "哪些")
HEADING_SENTENCE_RE = re.compile(
    r"(?:怎么|怎样|如何|为什么)|的[^，。]{1,10}旅程"
)
# Conversation provenance and personal data never belong in the document.
CONVERSATION_LEAK_RE = re.compile(
    r"老板(?:[和跟与](?:同事|同学))?(?:问|说|要求|让|提|催|反馈)"
    r"|(?:同事|同学|领导|评审|对方)(?:问|说|要求|让|提|催|反馈)"
    r"|你(?:问|说|要求|让|提|催|反馈|之前|刚才)"
    r"|我跟他说|我和他说|跟你说过|前面说过|上次说"
)
# name+title anchored on a common surname so a preceding verb (找李明老师) does not
# get swallowed; role words 老板/同事/同学/领导 are never personal data.
_SURNAME = ("赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜戚谢邹喻柏水窦章云苏潘葛"
            "奚范彭郎鲁韦昌马苗凤花方俞任袁柳酆鲍史唐费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康")
PERSONAL_INFO_RE = re.compile(
    r"1[3-9]\d{9}|[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
    rf"|[{_SURNAME}][一-龥]{{1,2}}(?:老师|先生|女士)"
)
LEX = {
    "套话连接": r"值得注意的是|需要注意的是|需要指出的是|与此同时|综上所述|总而言之|总的来说|换句话说|事实上|本质上|从根本上|在此基础上|不难发现|显而易见|由此可见|可以看出",
    "空泛强调": r"至关重要|非常重要|关键在于|核心在于|全方位|多维度|体系化|一站式|无缝|极大地|显著地|有效地",
    "互联网黑话": r"赋能|抓手|打通|沉淀|拉通|颗粒度|组合拳|心智|抓住|闭环",
    "句式套路": r"不是[^。；\n]{1,24}而是|不仅[^。；\n]{1,24}(?:还|也|而且)",
    "元叙述": r"本文将|本节将|下面将|接下来(?:我们|将)|本章(?:将|介绍)|如下所示|详见下文|让我们",
}
JARGON = ["黑盒", "下钻", "横切", "章首", "口径", "收口", "读者动作", "主线层", "证据层", "扫读层"]
# the writer's inputs showing through; readers do not have them
SOURCE_TALK = (r"素材包|素材信息|(?:素材|材料)(?:里|中)?(?:没有|未提|未给|未提供|未说明|未注明|缺失|未核实)"
               r"|不在(?:素材|材料)(?:里|中)|(?:给定|提供|所给)的(?:素材|材料)")
CJK = re.compile(r"[\u4e00-\u9fff]")
APPENDIX = re.compile(r"^(附录|appendix|参考|references?)\b", re.I)

NON_CODE_BACKTICK_RE = re.compile(
    r"^(?:"
    r"\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?"
    r"|\d{1,2}:\d{2}(?::\d{2})?(?:\s*[—–-]\s*\d{1,2}:\d{2}(?::\d{2})?)?"
    r"|\d{1,3}(?:,\d{3})*"
    r"|\d+\.\d+(?:\.\d+)?"
    r"|(?:iOS|iPadOS|macOS|watchOS|Android|HarmonyOS|Xcode)\s+\d+(?:\.\d+)?(?:\s*[–—-]\s*\d+(?:\.\d+)?|\+)?"
    r")$"
)
SOURCE_LINE_RE = re.compile(
    r"(?:[A-Za-z0-9_.-]+\.[A-Za-z0-9_]+`?\s*(?:L\d+(?:[-–]\d+)?|第\s*\d+\s*行))"
    r"|(?<![A-Za-z0-9_])L\d{2,}(?:[-–]\d{2,})?\b"
)
LABELED_ID_RE = re.compile(
    r"(?:语雀|文档|工单|需求单|构建单?|logId|moduleId|repoId)\s*[:：]?\s*`?\d{7,}`?"
)
ENG_JARGON_RE = re.compile(
    r"(?:构建|编译|测试|发布|打包|产物)制品|制品(?=\s*`?[0-9vV])"
    r"|(?:发布|质量|自检|审查|准入|合并|验证|静态|自动|跳过|权限|上线)门禁"
    r"|门禁(?:检查|校验|卡点|状态|放行|阻断|拦截)"
    r"|(?:请求|消息|事件|报文|接口|数据|关键|协议|回调|推送|异常|webhook|JSON|HTTP|RPC|API)\s*载荷"
    r"|实锤|解阻|稳妥解"
)
ZERO_TERM_WHITELIST_RE = re.compile(
    r"^零(?:拷贝|信任|知识|样本|填充|延迟|下|星|碎|头|点|件|散)"
)
LOCAL_PATH_RE = re.compile(
    r"(?:~|/Users|/home)/[^\s`）)，。；]+|\bdiagrams/[^\s`）)，。；]+\.(?:json|mmd|py)\b"
)


def nospace(s):
    return re.sub(r"\s", "", s)


def visual_nospace_len(s):
    """Cap inline code tokens to 8 chars so long symbol names don't trigger false paragraph splits."""
    shrunk = re.sub(r"`([^`\n]+)`", lambda m: m.group(1)[:8], s)
    return len(nospace(shrunk))


def visual_bullet_len(s):
    """Cap inline code tokens to 16 chars when auditing overstuffed list items."""
    shrunk = re.sub(r"`([^`\n]+)`", lambda m: m.group(1)[:16], s)
    return len(nospace(shrunk))


def strip_urls(s):
    """Strip Markdown link URLs and bare URLs while preserving anchor/alt text."""
    s = re.sub(r"!\[([^\]]*)\]\((?:[^()\n]|\([^()\n]*\))+\)", r"\1", s)
    s = re.sub(r"\[([^\]]*)\]\((?:[^()\n]|\([^()\n]*\))+\)", r"\1", s)
    return re.sub(r"https?://\S+", " ", s)


def extract_list_items(text):
    """Collect logical list items (combining indented continuation lines)."""
    items = []
    cur = []
    in_item = False
    for ln in text.splitlines():
        m = re.match(r"^\s*(?:[-*+]|\d+[.)])\s+(.+)$", ln)
        if m:
            if cur:
                items.append(" ".join(cur))
            cur = [m.group(1).strip()]
            in_item = True
        elif in_item and ln.strip() and not ln.lstrip().startswith(("#", "|", ">", "![")) and re.match(r"^\s{2,}\S", ln):
            cur.append(ln.strip())
        else:
            if cur:
                items.append(" ".join(cur))
                cur = []
            in_item = False
    if cur:
        items.append(" ".join(cur))
    return items


def strip_frontmatter(md):
    lines = md.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, min(len(lines), 60)):
            if lines[i].strip() in ("---", "..."):
                return "\n".join(lines[i + 1 :])
    return md


def strip_code(md):
    md = strip_frontmatter(md)
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    return re.sub(r"```.*?```", "", md, flags=re.S)


def blocks(text):
    return [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]


def is_prose(b):
    return not (b.startswith(("#", "|", "- ", "* ", "+ ", "> ", "![", "<", "```")) or re.match(r"^\d+[.)]\s", b))


def is_structure(b):
    """table or list — the shapes that let a reader scan instead of read"""
    return b.startswith(("|", "- ", "* ", "+ ")) or bool(re.match(r"^\d+[.)]\s", b))


def is_label_line(b):
    """`**待拍板：**` style one-line labels introduce a list; they are not prose"""
    return bool(re.fullmatch(r"\*\*[^*\n]{1,18}\*\*[：:]?|[^\n]{1,30}[：:]", b))


# `- **保留期**：` / `> **结论**：` / `**待拍板：**` are structural keys, not emphasis
BOLD_LABEL_RE = re.compile(r"(?m)^(\s*(?:[-*+]|\d+[.)]|>)?\s*)\*\*[^*\n]{1,18}?[：:]?\*\*[：:]?")


def split_h2(text):
    parts = re.split(r"(?m)^##[ \t]+(.*)$", text)
    head, chapters = parts[0], []
    for i in range(1, len(parts), 2):
        chapters.append((parts[i].strip(), parts[i + 1] if i + 1 < len(parts) else ""))
    return head, chapters


def check(md, source_text="", mode="auto"):
    text = strip_code(md)
    errors, warns = [], []
    total = len(nospace(text))
    cjk = len(CJK.findall(text)) or 1
    per1k = lambda n: round(n * 1000 / cjk, 2)

    head, chapters = split_h2(text)
    title = re.search(r"(?m)^#\s+(.+)$", head)
    if not title:
        errors.append("缺少一级标题（# 标题）")
    first_screen = re.sub(r"(?m)^#\s+.*$", "", head)
    first_screen = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", first_screen)
    fs_chars = len(nospace(first_screen))
    if fs_chars == 0 and mode == "rfc":
        errors.append("第一个二级标题之前没有正文：RFC 模式下首屏应先给结论、要读者做的决定和总览")
    elif fs_chars > BUDGET["first_screen_max"]:
        warns.append(f"首屏 {fs_chars} 字，超过 {BUDGET['first_screen_max']}：只留简短导语或核心结论，其余下沉到章节")

    main = [(t, body) for t, body in chapters if not APPENDIX.match(t)]
    appendix = [t for t, _ in chapters if APPENDIX.match(t)]
    # H3 headings: short topics, no numbering, no sentence phrasing.
    h3_titles = re.findall(r"(?m)^###\s+(.+?)\s*$", text)
    numbered, sentence = [], []
    for ht in h3_titles + [t for t, _ in main]:
        bare = HEADING_NUMBER_RE.sub("", ht).strip(" ：:、. ")
        if HEADING_NUMBER_RE.match(ht):
            numbered.append(ht)
        if bare.endswith(HEADING_SENTENCE_END) or HEADING_SENTENCE_RE.search(bare):
            sentence.append(ht)
    if total > 1500 and not (BUDGET["h2_min"] <= len(main) <= BUDGET["h2_max"]):
        warns.append(f"正文二级标题 {len(main)} 个，建议 {BUDGET['h2_min']}–{BUDGET['h2_max']} 个：太少说明没有分章，太多说明主线被细节打散")
    skim = [title.group(0) if title else "", first_screen.strip()]
    leads_bad, generic, long_titles, unstructured = [], [], [], []
    for t, body in main:
        clean_t = re.sub(r"^[\d.、\s]+", "", t)
        if clean_t in GENERIC_H2:
            generic.append(t)
        if len(nospace(clean_t)) > BUDGET["h2_title_max"]:
            long_titles.append(t)
        bs = [b for b in blocks(body)]
        lead = bs[0] if bs else ""
        is_sub_heading = bool(re.match(r"^###\s+", lead))
        is_visual_or_table = lead.startswith(("![", "|"))
        lead_ok = bool(lead) and (is_prose(lead) or lead.startswith(">") or is_sub_heading or is_visual_or_table)
        skim += ["## " + t, lead if (lead_ok and not is_sub_heading and not is_visual_or_table) else ""]
        if not lead_ok:
            leads_bad.append(f"{t}（首块是{'空' if not lead else '列表/表格/图'}）")
        elif not is_sub_heading and not is_visual_or_table and len(nospace(lead)) > BUDGET["lead_max"]:
            leads_bad.append(f"{t}（首段 {len(nospace(lead))} 字）")
        # a long chapter written only as paragraphs has no shape to scan
        body_chars = len(nospace(re.sub(r"(?m)^#{3,}\s.*$", "", body)))
        if body_chars > BUDGET["section_needs_structure"] and not any(is_structure(b) for b in bs):
            unstructured.append(f"{t}（{body_chars} 字）")
    if generic:
        warns.append("二级标题只写了类别，没写本章结论或对象：" + "、".join(generic))
    if long_titles:
        errors.append(f"二级标题超过 {BUDGET['h2_title_max']} 字（标题写短关键词，结论放正文）：" + "、".join(long_titles))
    if numbered:
        errors.append("标题不要编号（不写“第 N 步/1./一、”），顺序由目录表达：" + "、".join(sorted(set(numbered))))
    if sentence:
        errors.append("标题写成了一句话或把作用域/结论塞进标题，改成短关键词（如“聚合校验”而非“聚合校验是什么、为什么调整它”）："
                      + "、".join(sorted(set(sentence))))
    conv = sorted(set(CONVERSATION_LEAK_RE.findall(text)))
    if conv:
        errors.append("不要把对话来源/提问者写进技术文档（如“老板/同事问”“你让我”），直接陈述事实：" + "、".join(conv[:6]))
    pi = sorted(set(PERSONAL_INFO_RE.findall(strip_urls(text))))
    if pi:
        errors.append("出现手机号/邮箱/姓名称谓等个人信息，删除或脱敏：" + "、".join(pi[:6]))
    if leads_bad:
        warns.append(f"这些章节标题后缺少简短引导段（≤{BUDGET['lead_max']} 字，避免直接顶着孤立列表或表格）：" + "；".join(leads_bad))

    skim_text = "\n\n".join(s for s in skim if s)
    skim_ratio = round(len(nospace(skim_text)) / max(1, total), 2)
    if mode == "rfc" and total > 3000 and not (BUDGET["skim_ratio_min"] <= skim_ratio <= BUDGET["skim_ratio_max"]):
        hint = "主线太薄，读者只看标题和首段拼不出全貌" if skim_ratio < BUDGET["skim_ratio_min"] else \
            "几乎没有下沉的细节，主次没有拉开"
        warns.append(f"速读层占比 {skim_ratio}（建议 {BUDGET['skim_ratio_min']}–{BUDGET['skim_ratio_max']}）：{hint}")

    if mode == "rfc" and main:
        top_has_ask = bool(re.search(r"待拍板|待确认|决策请求", first_screen))
        if top_has_ask:
            top_items = {re.sub(r"[\W_]+", "", ln)[:14] for ln in first_screen.splitlines()
                         if re.match(r"^\s*(?:\d+[.)]|[-*])\s+\S", ln)}
            for ch_t, ch_b in main[-2:]:
                if re.search(r"待拍板|待评审拍板", ch_t) or re.search(r"(?m)^\s*(?:###\s+.*待拍板|>?\s*\*\*待拍板)", ch_b):
                    bot_items = {re.sub(r"[\W_]+", "", ln)[:14] for ln in ch_b.splitlines()
                                 if re.match(r"^\s*(?:\d+[.)]|[-*])\s+\S", ln)}
                    if len(top_items & bot_items) >= 1 or re.search(r"(?m)^(?:###\s+.*待拍板|\*\*待拍板)", ch_b):
                        warns.append("RFC 首屏已置顶核心待拍板项，文末不要再重复列出同一组待拍板（文末仅放非阻塞执行待办）")
                        break

    body_blocks = [b for b in blocks(re.sub(r"(?m)^#\s+.*$", "", text))]
    prose_blocks = [b for b in body_blocks if is_prose(b) and not is_label_line(b)]
    long_paras = [b for b in prose_blocks if visual_nospace_len(b) > BUDGET["para_max"]]
    if long_paras:
        sample = "；".join(nospace(b)[:24] + "…" for b in long_paras[:3])
        warns.append(f"{len(long_paras)} 个段落超过 {BUDGET['para_max']} 字（约 3 行）：按 formatting.md 形状表"
                     f"改成列表、表格或引用块：{sample}")
    long_quotes = []
    for b in body_blocks:
        if not b.startswith(">"):
            continue
        q_paras, cur_q = [], []
        for ln in b.splitlines() + [">"]:
            inner = re.sub(r"^\s*>\s?", "", ln).strip()
            if inner:
                cur_q.append(inner)
            elif cur_q:
                q_paras.append(cur_q)
                cur_q = []
        for qp in q_paras:
            if qp[0].startswith(("#", "|", "- ", "* ", "+ ", "![", "<")) or re.match(r"^\d+[.)]\s", qp[0]):
                continue
            q_txt = "".join(qp)
            if CJK.search(q_txt) and visual_nospace_len(q_txt) > 160:
                long_quotes.append(q_txt)
    if long_quotes:
        sample_q = "；".join(nospace(q)[:24] + "…" for q in long_quotes[:2])
        warns.append(f"{len(long_quotes)} 处引用块单段超过 160 字：引用块只留一句核心结论或提醒，"
                     f"长解释移回列表或表格（{sample_q}）")
    # walls: runs of plain paragraphs with no table/list/quote between them (headings break a run)
    walls, run = [], []
    for b in body_blocks + ["#"]:
        if is_prose(b) and not is_label_line(b):
            run.append(b)
            continue
        if len(run) > BUDGET["prose_run_max"]:
            walls.append(f"{nospace(run[0])[:20]}…（连续 {len(run)} 段）")
        run = []
    if walls:
        warns.append(f"{len(walls)} 处段落墙（超过 {BUDGET['prose_run_max']} 段纯段落连排）：中间换成列表/表格/引用块，"
                     "或删掉不改变决定的段：" + "；".join(walls[:3]))
    if unstructured:
        warns.append(f"这些章节超过 {BUDGET['section_needs_structure']} 字却没有一个表格或列表，读者只能逐字读："
                     + "、".join(unstructured))
    prose_chars = sum(len(nospace(b)) for b in prose_blocks)
    prose_share = round(prose_chars / max(1, total), 2)
    if total > 800 and prose_share > BUDGET["prose_share_max"]:
        warns.append(f"纯段落占全文 {int(prose_share * 100)}%（建议 ≤ {int(BUDGET['prose_share_max'] * 100)}%）："
                     "整篇在写散文，回到 formatting.md 先判断每块内容的形状")
    h4 = len(re.findall(r"(?m)^####+\s", text))
    if h4:
        warns.append(f"出现 {h4} 个四级及以下标题：层级太深，改成表格、列表或合并小节")

    lex = {k: re.findall(v, text) for k, v in LEX.items()}
    ai_total = sum(len(v) for v in lex.values())
    if ai_total >= 3 and per1k(ai_total) > BUDGET["ai_per_1k"]:
        top = sorted(((k, len(v), sorted(set(v))[:4]) for k, v in lex.items() if v), key=lambda x: -x[1])
        warns.append(f"套话密度 {per1k(ai_total)}/千字：" + "；".join(f"{k}{n}处（{'、'.join(e)}）" for k, n, e in top))
    jargon = [w for w in JARGON if w in text and w not in source_text]
    if jargon:
        warns.append("出现写作方法里的内部术语，读者看不懂，换成直白说法：" + "、".join(jargon))
    source_talk = re.findall(SOURCE_TALK, text)
    if source_talk:
        warns.append(f"正文提到写作用的素材 {len(source_talk)} 处（{'、'.join(sorted(set(source_talk))[:4])}）："
                     "读者手里没有这份素材，改写成事实状态，例如“未核实”“目前没有数据”")
    labels = BOLD_LABEL_RE.sub(r"\1", text)  # structural keys are not emphasis
    labels = "\n".join(l for l in labels.splitlines() if not l.lstrip().startswith("|"))  # table cells
    bolds = re.findall(r"\*\*([^*\n]+)\*\*", labels)
    bold = len(bolds)
    long_bold = [b for b in bolds if len(nospace(b)) > BUDGET["bold_len_max"]]
    if long_bold:
        warns.append(f"{len(long_bold)} 处整句加粗（超过 {BUDGET['bold_len_max']} 字）：只加粗关键词或数字，"
                     "如“**25 分钟**”而非整句：" + "；".join(nospace(b)[:16] + "…" for b in long_bold[:3]))
    crowded = [b for b in blocks(labels) if not b.startswith("|")
               for items in [re.split(r"(?m)^\s*(?:[-*+]|\d+[.)])\s", b)]
               if any(len(re.findall(r"\*\*[^*\n]+\*\*", it)) > BUDGET["bold_per_block"] for it in items)]
    if crowded:
        warns.append(f"{len(crowded)} 段/项里加粗超过 {BUDGET['bold_per_block']} 处：一段只突出一个点，"
                     "两个都重要说明该拆：" + "；".join(nospace(b)[:20] + "…" for b in crowded[:3]))
    if bold >= 5 and per1k(bold) > BUDGET["bold_per_1k"]:
        warns.append(f"加粗 {bold} 处（{per1k(bold)}/千字）：加粗太多等于没有重点，只留结论、数字和风险")
    arrows = text.count("→")
    if arrows >= 5 and per1k(arrows) > BUDGET["arrows_per_1k"]:
        warns.append(f"箭头 {arrows} 处（{per1k(arrows)}/千字）：长箭头串说不清流程，超过三步的流程画图或写成有序列表")
    lines = [l for l in text.splitlines() if l.strip() and not l.strip().startswith(("#", "|"))]
    bullet_share = round(sum(1 for l in lines if re.match(r"^\s*([-*+]|\d+[.)])\s", l)) / max(1, len(lines)), 2)
    if total > 2000 and bullet_share > BUDGET["bullet_line_share"]:
        warns.append(f"{int(bullet_share * 100)}% 的行是列表且几乎没有引导句：每组列表前用一句话说明它证明了什么")

    # 图型提示：正文讲状态/一来一回/对象模型，图的说明里却看不到对应图型。
    imgs = re.findall(r"!\[([^\]]*)\]\(", md)
    alts = " ".join(imgs)
    state_table = re.search(r"(?m)^\|\s*[^|\n]*状态[^|\n]*\|", text) and len(re.findall(r"(?m)^\|", text)) > 0
    hints = []
    if state_table and imgs and not re.search(r"状态图|状态机|生命周期", alts):
        hints.append("正文有状态表，却没有状态图（图说明里没出现“状态图/生命周期”）")
    if re.search(r"一对多|1\s*[:：]\s*n|多个执行实例|每个[^，。\n]{1,8}有多个", text) and imgs \
            and not re.search(r"ER|实体|对象模型|类图", alts):
        hints.append("正文描述了一对多的对象模型，却没有 ER/类图")
    if hints:
        warns.append("图型可能选错：" + "；".join(hints) + "。按 references/diagram-selection.md 选图型，"
                     "时序/状态/ER 不要画成卡片图")
    typed = re.findall(r"时序|状态图|状态机|生命周期|ER|实体|数据流|泳道|部署|甘特|里程碑|依赖", alts)
    if len(imgs) >= 4 and len(typed) <= 1:
        warns.append(f"本文有 {len(imgs)} 张图，图说明里几乎看不出图型差异：逐张对一遍 references/diagram-selection.md，"
                     "多张卡片架构图通常说明时序、状态或实体关系被画成了卡片")

    # 降噪体检（仅检查非附录正文，附录用于存放溯源坐标）
    main_text = "\n\n".join([head] + [f"## {t}\n{body}" for t, body in main])
    main_nourl = strip_urls(main_text)
    main_cjk = len(CJK.findall(main_nourl))
    main_per1k = lambda n: round(n * 1000 / max(1, main_cjk), 2)

    sha40 = sorted(set(re.findall(r"\b(?=[0-9a-fA-F]{40}\b)(?![0-9]{40}\b)[0-9a-fA-F]{40}\b", main_nourl)))
    uuids = sorted(set(re.findall(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b", main_nourl)))
    long_ids = sorted({
        n for n in re.findall(r"(?<![.\w-])\d{8,}(?![.\w-])", main_nourl)
        if not re.fullmatch(r"(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])", n)
    })
    ts_vers = sorted(set(re.findall(r"(?:^|(?<![.\d]))\d+\.\d+\.\d+\.\d{8,}\b", main_nourl)))
    sprint_ids = sorted(set(re.findall(r"\b[A-Za-z][A-Za-z0-9_-]*_\d{7,}\b", main_nourl)))
    source_line_refs = sorted(set(SOURCE_LINE_RE.findall(main_nourl)))
    labeled_ids = sorted(set(LABELED_ID_RE.findall(main_nourl)))
    local_paths = sorted(set(LOCAL_PATH_RE.findall(main_nourl)))
    exact_bytes = re.findall(r"\b\d{1,3}(?:,\d{3})+\s*B\b", main_nourl)
    id_issues = []
    if sha40:
        id_issues.append(f"40位SHA {len(sha40)}个（{sha40[0][:10]}…）")
    if uuids:
        id_issues.append(f"UUID {len(uuids)}个（{uuids[0][:13]}…）")
    if ts_vers:
        id_issues.append(f"长时间戳版本串 {len(ts_vers)}个（如 {ts_vers[0]}）")
    if sprint_ids:
        id_issues.append(f"机器迭代号 {len(sprint_ids)}个（如 {sprint_ids[0]}）")
    if len(long_ids) >= 4:
        id_issues.append(f"8位以上裸单号 {len(long_ids)}个（如 {'、'.join(long_ids[:3])}）")
    elif len(labeled_ids) >= 2:
        id_issues.append(f"带标签裸编号 {len(labeled_ids)}个（如 {'、'.join(labeled_ids[:3])}）")
    if len(source_line_refs) >= 2:
        id_issues.append(f"源码行号引用 {len(source_line_refs)}处（如 {source_line_refs[0]}）")
    if local_paths:
        id_issues.append(f"本机或未发布路径 {len(local_paths)}处（如 {local_paths[0]}）")
    if len(exact_bytes) >= 2:
        id_issues.append(f"精确字节数 {len(exact_bytes)}处（改用 KB/MB 量级）")
    machine_id_hits = (
        len(sha40) + len(uuids) + len(ts_vers) + len(sprint_ids)
        + (len(long_ids) if len(long_ids) >= 4 else (len(labeled_ids) if len(labeled_ids) >= 2 else 0))
        + (len(source_line_refs) if len(source_line_refs) >= 2 else 0)
        + len(local_paths) + (len(exact_bytes) if len(exact_bytes) >= 2 else 0)
    )
    if id_issues:
        warns.append("正文裸铺机器溯源坐标（有链接藏进语义链接，无链接沉文末附录）：" + "；".join(id_issues))

    main_inline_codes = re.findall(r"`([^`\n]+)`", main_nourl)
    non_code_bt = [t for t in main_inline_codes if NON_CODE_BACKTICK_RE.match(t.strip())]
    if len(non_code_bt) >= 3:
        sample_bt = "、".join(f"`{t}`" for t in list(dict.fromkeys(non_code_bt))[:4])
        warns.append(f"正文有 {len(non_code_bt)} 处日期、时刻、版本号或纯整数误套了反引号（如 {sample_bt}）："
                     "反引号只包代码、字段与命令，日期、常见版本号和数字用正常文本")
    pills_per_100 = round(len(main_inline_codes) * 100 / max(1, main_cjk), 2)
    if main_cjk >= 800 and len(main_inline_codes) >= 40 and pills_per_100 > 4.5:
        warns.append(f"行内代码灰框过密（{len(main_inline_codes)} 处 / {main_cjk} 汉字，约 {pills_per_100}/百字）："
                     "减少非代码反引号，长串标识用自然表述或沉入附录")

    overstuffed_bullets = [it for it in extract_list_items(main_nourl) if visual_bullet_len(it) > 130]
    if len(overstuffed_bullets) >= 2:
        sample_b = "；".join(nospace(b)[:20] + "…" for b in overstuffed_bullets[:2])
        warns.append(f"{len(overstuffed_bullets)} 条列表项超过 130 字（拿列表充段落）："
                     f"按 formatting.md 拆短、转表格或改写为短段（{sample_b}）")

    paren_overloads = []
    for ln in main_nourl.splitlines():
        st = ln.strip()
        if not st or st.startswith("#") or re.match(r"^\|[\s:\-|]+\|$", st):
            continue
        segs = [c.strip() for c in st.strip("|").split("|")] if st.startswith("|") else re.split(r"。", st)
        for seg in segs:
            if not seg:
                continue
            seg_clean = re.sub(r"`[^`\n]+`", " ", seg)
            seg_clean = re.sub(r"[A-Za-z_]\w*\(\)", "", seg_clean)
            if len(re.findall(r"[（(]", seg_clean)) >= 3:
                paren_overloads.append(nospace(seg)[:26] + "…")
    if len(paren_overloads) >= 3:
        warns.append(f"{len(paren_overloads)} 处单句或单元格堆叠 ≥3 层括号补丁（如 {'；'.join(paren_overloads[:2])}）："
                     "主句只留因果，括号细节进链接或附录")

    eng_jargon = sorted(set(ENG_JARGON_RE.findall(main_nourl)))
    if eng_jargon:
        warns.append("出现软件机翻或战报黑话（换平实中文或通用工程词）：" + "、".join(eng_jargon))

    xu_hits = re.findall(r"(?<![必无不何仍])须(?![知要])", main_nourl) if main_cjk >= 600 else []
    if len(xu_hits) >= 6 and main_per1k(len(xu_hits)) > 1.5:
        warns.append(f"公文体「须」过密（{len(xu_hits)} 处，{main_per1k(len(xu_hits))}/千字）："
                     "改用具体主语和直白动作（如“需要”“要”“必须”）")
    zero_hits = [
        z for z in (re.findall(r"零[\u4e00-\u9fffA-Za-z]{1,6}", main_nourl) if main_cjk >= 600 else [])
        if not ZERO_TERM_WHITELIST_RE.match(z)
    ]
    if len(zero_hits) >= 6 and main_per1k(len(zero_hits)) > 2.5:
        sample_z = "、".join(list(dict.fromkeys(zero_hits))[:4])
        warns.append(f"修辞排比「零 XX」过密（{len(zero_hits)} 处，如 {sample_z}）："
                     "改写为明确的技术状态（如“无影响”“不会崩溃”）")

    metrics = {"mode": mode, "chars": total, "first_screen_chars": fs_chars, "h2_main": len(main), "appendix_h2": len(appendix),
               "skim_ratio": skim_ratio, "long_paragraphs": len(long_paras), "long_quotes": len(long_quotes), "h4plus": h4,
               "prose_walls": len(walls), "unstructured_sections": len(unstructured), "prose_share": prose_share,
               "long_bold": len(long_bold),
               "h2_without_lead": len(leads_bad),
               "ai_phrases_per_1k": per1k(ai_total), "jargon": jargon, "source_talk": len(source_talk),
               "bold_per_1k": per1k(bold),
               "arrows_per_1k": per1k(arrows), "bullet_line_share": bullet_share,
               "machine_id_hits": machine_id_hits, "non_code_backticks": len(non_code_bt),
               "inline_code_per_100_cjk": pills_per_100, "overstuffed_bullets": len(overstuffed_bullets),
               "paren_overloads": len(paren_overloads), "xu_count": len(xu_hits),
               "zero_rhetoric_count": len(zero_hits), "eng_jargon_hits": len(eng_jargon)}
    return {"ok": not errors, "errors": errors, "warnings": warns, "metrics": metrics, "skim": skim_text}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("document")
    ap.add_argument("--source", help="brief or notes; words that appear there are not reported as jargon")
    ap.add_argument("--mode", choices=["auto", "design", "rfc"], default="auto",
                    help="opening check mode: auto/design allow background-first headings; rfc requires pre-H2 summary")
    ap.add_argument("--skim", action="store_true", help="print the skim layer")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="fail on warnings too")
    args = ap.parse_args(argv)
    md = Path(args.document).read_text(encoding="utf-8")
    src = Path(args.source).read_text(encoding="utf-8") if args.source else ""
    r = check(md, src, mode=args.mode)
    base_dir = Path(args.document).resolve().parent
    stripped_md = re.sub(r"```.*?```", "", md, flags=re.S)
    for alt, img_ref in re.findall(r"!\[([^\]]*)\]\(([^)\s]+)", stripped_md):
        clean_ref = img_ref.strip("<>").split("?", 1)[0].split("#", 1)[0]
        if clean_ref and not re.match(r"^(?:https?://|data:|#)", clean_ref, re.I):
            target = Path(clean_ref) if Path(clean_ref).is_absolute() else (base_dir / clean_ref)
            if not target.is_file():
                r["warnings"].append(f"本地图片不存在 `{clean_ref}`（{alt[:16]}）：无静态图文件时改用文字示意占位，勿伪造死链")
    if args.json:
        out = dict(r)
        if not args.skim:
            out.pop("skim")
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        m = r["metrics"]
        print(f"{args.document}: {m['chars']} 字，首屏 {m['first_screen_chars']} 字，正文章节 {m['h2_main']} 个，"
              f"速读层占比 {m['skim_ratio']}，套话 {m['ai_phrases_per_1k']}/千字")
        for e in r["errors"]:
            print(f"  错误：{e}")
        for w in r["warnings"]:
            print(f"  提醒：{w}")
        if not r["errors"] and not r["warnings"]:
            print("  结构检查通过")
        if args.skim:
            print("\n----- 速读层（只读这些能否讲清全文？）-----\n" + r["skim"])
    failed = r["errors"] or (args.strict and r["warnings"])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
