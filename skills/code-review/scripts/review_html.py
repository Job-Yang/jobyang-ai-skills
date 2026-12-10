#!/usr/bin/env python3
"""渲染零外链、高可读、带白板行内圈注与左右联动的 Code Review 工作台 HTML。"""
from __future__ import annotations

import html
import json


def _safe_json_for_script(obj: object) -> str:
    raw = json.dumps(obj, ensure_ascii=False)
    return raw.replace("</", "<\\/").replace("<!--", "<\\!--")


def render_review_html(session: dict, *, api_enabled: bool = True, pr_markdown: str = "") -> str:
    """将完整评审会话渲染为单文件自包含 HTML（零外部资源依赖）。"""
    title = session.get("brief", {}).get("title") or f"{session.get('workspace_name', 'Workspace')} · Code Review"
    payload = {
        "session": session,
        "apiEnabled": api_enabled,
        "prMarkdown": pr_markdown,
    }
    state_json = _safe_json_for_script(payload)
    esc_title = html.escape(title)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{esc_title} · Code Review</title>
<style>
  :root {{
    --bg: #f5f7fa;
    --surface: #ffffff;
    --surface-2: #f8fafc;
    --surface-hover: #f1f5f9;
    --ink: #0f172a;
    --ink-2: #334155;
    --muted: #64748b;
    --line: #e2e8f0;
    --line-strong: #cbd5e1;
    --accent: #2563eb;
    --accent-soft: #eff6ff;
    --accent-border: #bfdbfe;
    --ok: #15803d;
    --ok-soft: #f0fdf4;
    --ok-border: #bbf7d0;
    --warn: #b45309;
    --warn-bright: #d97706;
    --warn-soft: #fffbeb;
    --warn-border: #fde68a;
    --spot-bg: #fef7e0;
    --spot-title: #92400e;
    --spot-ask-bg: #ffffff;
    --danger: #b91c1c;
    --danger-soft: #fef2f2;
    --danger-border: #fecaca;
    --add-bg: #dafbe1;
    --add-gutter: #aceebb;
    --add-gutter-ink: #116329;
    --add-accent: #1a7f37;
    --add-mark: #82e596;
    --del-bg: #ffebe9;
    --del-gutter: #ffd7d5;
    --del-gutter-ink: #a40e26;
    --del-accent: #cf222e;
    --del-mark: #ffb3b0;
    --ctx-bg: #ffffff;
    --syn-kw: #9b2393;
    --syn-str: #b33a00;
    --syn-cmt: #5d6c79;
    --syn-num: #1c00cf;
    --syn-type: #0b698b;
    --syn-prep: #643820;
    --syn-fn: #2b6cb0;
    --syn-tag: #0b698b;
    --shadow: 0 1px 3px rgba(15, 23, 42, 0.06), 0 1px 2px rgba(15, 23, 42, 0.04);
    --shadow-lg: 0 14px 36px rgba(15, 23, 42, 0.14);
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Segoe UI", Helvetica, Arial, sans-serif;
  }}
  [data-theme="dark"] {{
    --bg: #0b1120;
    --surface: #111827;
    --surface-2: #1e293b;
    --surface-hover: #1f2937;
    --ink: #f1f5f9;
    --ink-2: #cbd5e1;
    --muted: #94a3b8;
    --line: #1f2937;
    --line-strong: #334155;
    --accent: #60a5fa;
    --accent-soft: #172554;
    --accent-border: #1d4ed8;
    --ok: #4ade80;
    --ok-soft: #052e16;
    --ok-border: #166534;
    --warn: #fbbf24;
    --warn-bright: #f59e0b;
    --warn-soft: #451a03;
    --warn-border: #92400e;
    --spot-bg: #3b2207;
    --spot-title: #fde68a;
    --spot-ask-bg: #1e293b;
    --danger: #f87171;
    --danger-soft: #450a0a;
    --danger-border: #991b1b;
    --add-bg: rgba(46, 160, 67, 0.22);
    --add-gutter: rgba(46, 160, 67, 0.36);
    --add-gutter-ink: #7ee787;
    --add-accent: #3fb950;
    --add-mark: rgba(46, 160, 67, 0.52);
    --del-bg: rgba(248, 81, 73, 0.22);
    --del-gutter: rgba(248, 81, 73, 0.36);
    --del-gutter-ink: #ffa198;
    --del-accent: #f85149;
    --del-mark: rgba(248, 81, 73, 0.50);
    --ctx-bg: #111827;
    --syn-kw: #fc5fa3;
    --syn-str: #fc6a5d;
    --syn-cmt: #7f8c98;
    --syn-num: #d0bf69;
    --syn-type: #5dd8ff;
    --syn-prep: #fd8f3f;
    --syn-fn: #67b7a4;
    --syn-tag: #5dd8ff;
    --shadow: 0 1px 3px rgba(0, 0, 0, 0.35);
    --shadow-lg: 0 14px 36px rgba(0, 0, 0, 0.55);
  }}
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; padding: 0; background: var(--bg); color: var(--ink); font-family: var(--sans); font-size: 14px; line-height: 1.55; overflow-x: clip; }}
  button, input, textarea, select {{ font-family: inherit; }}

  /* Topbar */
  .topbar {{
    position: sticky; top: 0; z-index: 40;
    background: var(--surface); border-bottom: 1px solid var(--line);
    padding: 8px 16px; display: flex; align-items: center; justify-content: space-between; gap: 10px;
    flex-wrap: nowrap; box-shadow: var(--shadow);
  }}
  .top-left {{ display: flex; align-items: center; gap: 8px; flex: 1 1 auto; min-width: 0; flex-wrap: nowrap; }}
  .mode-dot {{ width: 8px; height: 8px; border-radius: 50%; flex: 0 0 auto; background: var(--accent); }}
  .mode-dot.is-live {{ background: var(--ok); box-shadow: 0 0 0 3px var(--ok-soft); }}
  .mode-dot.is-offline {{ background: var(--accent); }}
  .brand-title {{ font-weight: 700; font-size: 14px; max-width: 260px; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .pill {{
    display: inline-flex; align-items: center; gap: 4px;
    padding: 2px 9px; border-radius: 999px; font-size: 12px; font-weight: 600;
    border: 1px solid var(--line); background: var(--surface-2); color: var(--ink-2); white-space: nowrap;
  }}
  .pill.accent {{ background: var(--accent-soft); color: var(--accent); border-color: var(--accent-border); }}
  .pill.ok {{ background: var(--ok-soft); color: var(--ok); border-color: var(--ok-border); }}
  .pill.warn {{ background: var(--warn-soft); color: var(--warn); border-color: var(--warn-border); }}
  .pill.danger {{ background: var(--danger-soft); color: var(--danger); border-color: var(--danger-border); }}
  .pill.delta {{ cursor: pointer; background: var(--accent-soft); color: var(--accent); border-color: var(--accent-border); }}
  .pill.delta:hover {{ filter: brightness(0.96); }}
  .pill.stat-pill {{ font-family: var(--mono); gap: 6px; }}
  .top-mid [data-filter-jump] {{ cursor: pointer; }}

  .top-mid {{ display: flex; align-items: center; gap: 6px; flex: 0 0 auto; flex-wrap: nowrap; }}
  .top-mid .pill {{ padding: 2px 7px; font-size: 11.5px; }}
  .progress-wrap {{ display: flex; align-items: center; gap: 6px; font-size: 11.5px; color: var(--muted); white-space: nowrap; }}
  .progress-bar {{ width: 74px; height: 6px; border-radius: 999px; background: var(--line); overflow: hidden; }}
  .progress-fill {{ height: 100%; background: var(--ok); transition: width 0.2s ease; }}

  .top-actions {{ display: flex; align-items: center; gap: 6px; flex: 0 0 auto; flex-wrap: nowrap; }}
  .more-wrap {{ position: relative; }}
  .more-menu {{
    position: absolute; top: calc(100% + 6px); right: 0; min-width: 248px; z-index: 70;
    background: var(--surface); border: 1px solid var(--line-strong); border-radius: 10px;
    padding: 6px; box-shadow: var(--shadow-lg); display: none; flex-direction: column; gap: 2px;
  }}
  .more-menu.open {{ display: flex; }}
  .menu-item {{
    width: 100%; text-align: left; border: none; background: transparent; color: var(--ink-2);
    padding: 7px 10px; border-radius: 7px; font-size: 12.5px; font-weight: 500; cursor: pointer;
    display: flex; align-items: center; justify-content: space-between;
  }}
  .menu-item:hover {{ background: var(--surface-hover); color: var(--ink); }}
  .menu-divider {{ height: 1px; background: var(--line); margin: 4px 2px; }}
  .kbd-hint {{ padding: 5px 10px 3px; font-size: 11px; color: var(--muted); line-height: 1.5; }}
  .btn {{
    display: inline-flex; align-items: center; gap: 5px;
    padding: 5px 10px; border-radius: 7px; font-size: 12px; font-weight: 600;
    border: 1px solid var(--line-strong); background: var(--surface); color: var(--ink-2);
    cursor: pointer; transition: background 0.12s, border-color 0.12s; white-space: nowrap;
  }}
  @media (max-width: 1360px) {{
    .brand-title {{ max-width: 165px; }}
    .progress-bar {{ width: 52px; }}
    .top-actions .btn {{ padding: 4px 7px; font-size: 11.5px; }}
  }}
  @media (max-width: 1120px) {{
    .topbar {{ flex-wrap: wrap; }}
  }}
  .btn:hover {{ background: var(--surface-hover); }}
  .btn.primary {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  .btn.primary:hover {{ filter: brightness(0.95); }}
  .btn.ok {{ background: var(--ok); color: #fff; border-color: var(--ok); }}
  .btn.sm {{ padding: 3px 8px; font-size: 11px; border-radius: 6px; }}

  /* Shell Layout */
  .shell {{ display: grid; grid-template-columns: 295px minmax(0, 1fr); gap: 18px; max-width: 1580px; margin: 0 auto; padding: 16px 20px 60px; }}
  .shell.sidebar-collapsed {{ grid-template-columns: minmax(0, 1fr); }}
  .shell.sidebar-collapsed .sidebar {{ display: none; }}
  .icon-btn {{ padding: 4px 7px; display: inline-flex; align-items: center; justify-content: center; }}
  .icon-btn.active {{ background: var(--accent-soft); color: var(--accent); border-color: var(--accent-border); }}
  .side-hint {{ font-size: 11px; color: var(--muted); padding: 2px 4px 4px; border-bottom: 1px solid var(--line); margin-bottom: 4px; }}
  @media (max-width: 1020px) {{
    .shell {{ grid-template-columns: 1fr; }}
    .sidebar {{ position: static !important; max-height: none !important; }}
  }}

  /* Sidebar with Scroll-Spy */
  .sidebar {{
    position: sticky; top: 68px; align-self: start;
    max-height: calc(100vh - 84px); overflow-y: auto;
    background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
    padding: 12px; box-shadow: var(--shadow);
  }}
  .side-search {{
    width: 100%; padding: 7px 10px; border-radius: 8px; border: 1px solid var(--line-strong);
    background: var(--surface-2); color: var(--ink); font-size: 12.5px; outline: none;
  }}
  .side-search:focus {{ border-color: var(--accent); }}
  .chip-row {{ display: flex; flex-wrap: wrap; gap: 5px; margin: 9px 0; }}
  .chip {{
    padding: 3px 8px; border-radius: 999px; font-size: 11px; font-weight: 600;
    border: 1px solid var(--line); background: var(--surface-2); color: var(--muted); cursor: pointer;
  }}
  .chip.active {{ background: var(--accent-soft); color: var(--accent); border-color: var(--accent-border); }}

  .tree-group {{ margin-top: 10px; }}
  .tree-group-title {{
    display: flex; align-items: center; justify-content: space-between;
    font-size: 11.5px; font-weight: 700; color: var(--muted); padding: 4px 6px; border-radius: 6px;
  }}
  .tree-group-title.is-active-group {{ color: var(--accent); background: var(--accent-soft); }}
  .tree-file {{
    display: flex; align-items: center; justify-content: space-between; gap: 6px;
    padding: 6px 7px 6px 8px; border-radius: 7px; cursor: pointer; font-size: 12px; color: var(--ink-2);
    text-decoration: none; border-left: 3px solid transparent; margin-top: 1px;
  }}
  .tree-file:hover {{ background: var(--surface-hover); }}
  .tree-file.is-active {{
    background: var(--accent-soft); border-left-color: var(--accent); color: var(--accent); font-weight: 700;
  }}
  .tree-file.reviewed {{ opacity: 0.72; }}
  .tree-file.reviewed.is-active {{ opacity: 1; }}
  .tree-file-left {{ display: flex; align-items: center; gap: 6px; min-width: 0; flex: 1 1 auto; overflow: hidden; }}
  .st-dot {{
    flex: 0 0 auto; width: 17px; height: 17px; border-radius: 4px; font-size: 10px; font-weight: 700;
    display: inline-flex; align-items: center; justify-content: center;
  }}
  .st-M {{ background: var(--warn-soft); color: var(--warn); }}
  .st-N {{ background: var(--ok-soft); color: var(--ok); }}
  .st-D {{ background: var(--danger-soft); color: var(--danger); }}
  .st-R {{ background: var(--accent-soft); color: var(--accent); }}
  .tree-name {{ display: flex; align-items: baseline; min-width: 0; flex: 1 1 auto; overflow: hidden; }}
  .tree-name-stem {{ flex: 0 1 auto; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .tree-name-ext {{ flex: 0 0 auto; white-space: nowrap; }}
  .tree-meta {{ display: flex; align-items: center; gap: 4px; flex: 0 0 auto; font-size: 11px; color: var(--muted); font-variant-numeric: tabular-nums; }}
  .focus-star {{
    display: inline-flex; align-items: center; gap: 2px; padding: 0 5px; border-radius: 999px;
    background: var(--warn-soft); color: var(--warn); border: 1px solid var(--warn-border); font-size: 10px; font-weight: 700;
  }}
  .cmt-dot {{ background: var(--accent); color: #fff; border-radius: 999px; padding: 0 5px; font-size: 10px; font-weight: 700; }}
  .stale-dot {{
    display: inline-flex; align-items: center; padding: 0 5px; border-radius: 999px;
    background: var(--warn-soft); color: var(--warn); border: 1px solid var(--warn-border); font-size: 10px; font-weight: 700;
  }}
  .delta-dot {{
    display: inline-flex; align-items: center; padding: 0 5px; border-radius: 999px;
    background: var(--accent-soft); color: var(--accent); border: 1px solid var(--accent-border); font-size: 10px; font-weight: 700;
  }}
  .miss-dot {{ width: 7px; height: 7px; border-radius: 50%; background: var(--danger); display: inline-block; }}

  /* Main stream */
  .main {{ display: flex; flex-direction: column; gap: 16px; min-width: 0; }}
  .card {{ background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px; box-shadow: var(--shadow); }}

  /* Lean Top Briefing */
  .card.brief-card {{ padding: 13px 16px; }}
  .brief-head {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }}
  .brief-title {{ margin: 0; font-size: 18.5px; font-weight: 750; letter-spacing: -0.01em; }}
  .brief-goal {{ margin: 4px 0 0; font-size: 13.5px; color: var(--ink-2); font-weight: 500; }}
  .brief-badges {{ display: flex; align-items: center; gap: 7px; flex-wrap: wrap; max-width: 100%; min-width: 0; }}
  .ver-strip {{
    margin-top: 9px; padding: 7px 11px; border-radius: 8px;
    border: 1px solid var(--warn-border); border-left: 4px solid var(--warn-bright);
    background: var(--warn-soft); color: var(--ink);
    font-size: 12.5px; line-height: 1.5; max-width: 100%;
    white-space: normal; word-break: break-word; overflow-wrap: anywhere;
    display: flex; flex-direction: column; gap: 4px;
  }}
  .ver-strip.ver-ok {{ border-color: var(--ok-border); border-left-color: var(--ok); background: var(--ok-soft); }}
  .ver-strip.ver-danger {{ border-color: var(--danger-border); border-left-color: var(--danger); background: var(--danger-soft); }}
  .ver-row {{ display: flex; align-items: baseline; gap: 7px; flex-wrap: wrap; min-width: 0; }}
  .ver-row-txt {{ flex: 1 1 220px; min-width: 0; }}
  .ver-tag {{
    flex: 0 0 auto; font-size: 11px; font-weight: 700; padding: 1px 7px; border-radius: 5px; white-space: nowrap;
  }}
  .ver-tag.done {{ background: var(--ok-soft); color: var(--ok); border: 1px solid var(--ok-border); }}
  .ver-tag.todo {{ background: var(--surface); color: var(--warn); border: 1px solid var(--warn-bright); }}
  .ver-tag.fail {{ background: var(--danger-soft); color: var(--danger); border: 1px solid var(--danger-border); }}

  .flow-wrap {{ margin-top: 12px; padding: 10px 12px; background: var(--surface-2); border: 1px solid var(--line); border-radius: 10px; }}
  .flow-title {{ font-size: 12px; font-weight: 700; color: var(--ink-2); display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }}
  .flow-title.is-open {{ margin-bottom: 6px; }}
  .flow-node {{ cursor: pointer; }}
  .flow-node:hover rect.node-box {{ stroke: var(--accent); stroke-width: 2; }}

  /* Sticky Right-Side Module Tabs (High-Contrast Segmented Bar) */
  .workspace-tabs {{
    position: sticky; top: 50px; z-index: 30;
    display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
    background: var(--surface-2); border: 1px solid var(--line-strong); border-bottom: 2px solid var(--line-strong);
    border-radius: 11px; padding: 7px 10px;
    box-shadow: 0 4px 12px rgba(15, 23, 42, 0.08);
  }}
  .tab-list {{ display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }}
  .tab-btn {{
    display: inline-flex; align-items: center; gap: 6px;
    padding: 7px 14px; border-radius: 8px; font-size: 13px; font-weight: 700;
    border: 1px solid var(--line-strong); background: var(--surface); color: var(--ink-2); cursor: pointer;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    transition: background 0.14s, color 0.14s, border-color 0.14s, box-shadow 0.14s;
  }}
  .tab-btn svg {{ width: 14px; height: 14px; flex: 0 0 auto; opacity: 0.85; }}
  .tab-btn:hover {{ border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }}
  .tab-btn.active {{
    background: var(--accent); color: #ffffff; border-color: var(--accent);
    box-shadow: 0 2px 8px rgba(37, 99, 235, 0.28);
  }}
  .tab-btn.active svg {{ opacity: 1; }}
  .tab-cnt {{
    font-family: var(--mono); font-size: 11px; padding: 0 6px; border-radius: 999px;
    background: var(--surface-2); color: var(--ink-2); border: 1px solid var(--line);
  }}
  .tab-btn.active .tab-cnt {{ background: rgba(255, 255, 255, 0.22); color: #ffffff; border-color: transparent; }}
  .tab-kbd {{
    display: none; font-family: var(--mono); font-size: 10px; padding: 0 4px; border-radius: 4px;
    opacity: 0.72; border: 1px solid currentColor; line-height: 1.35;
  }}
  .tab-btn:hover .tab-kbd, .tab-btn:focus-visible .tab-kbd {{ display: inline-block; }}

  /* Call Graph Card + 3 Views + Linked Inspector */
  .cg-card {{ padding: 14px 16px; }}
  .cg-head {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }}
  .cg-head-left {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .cg-head-right {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .cg-title {{ margin: 0; font-size: 14.5px; font-weight: 700; color: var(--ink); }}
  .cg-mode-switch {{
    display: inline-flex; align-items: center; gap: 3px; padding: 3px;
    background: var(--surface-2); border: 1px solid var(--line-strong); border-radius: 8px;
  }}
  .cg-mode-btn {{
    border: none; background: transparent; color: var(--muted); font-size: 12px; font-weight: 600;
    padding: 4px 10px; border-radius: 6px; cursor: pointer; transition: background 0.12s, color 0.12s;
  }}
  .cg-mode-btn:hover {{ color: var(--ink); }}
  .cg-mode-btn.active {{
    background: var(--surface); color: var(--accent); box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
  }}
  .cg-legend {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 11px; color: var(--muted); margin-top: 8px; }}
  .cg-leg-item {{ display: inline-flex; align-items: center; gap: 4px; }}
  .cg-swatch {{ width: 10px; height: 10px; border-radius: 3px; border: 1.5px solid var(--line-strong); background: var(--surface); }}
  .cg-swatch.ext {{ border-left: 3px solid var(--warn-bright); }}
  .cg-swatch.new {{ border-left: 3px solid var(--ok); }}
  .cg-swatch.proto {{ border-style: dashed; border-color: var(--accent); }}
  .cg-swatch.sys {{ border-style: dashed; border-color: var(--muted); background: var(--surface-2); }}
  .cg-svg-wrap {{
    margin-top: 10px; background: var(--surface-2); border: 1px solid var(--line);
    border-radius: 10px; padding: 10px; overflow-x: auto;
  }}
  .cg-lane {{ fill: var(--surface); stroke: var(--line); stroke-width: 1; opacity: 0.72; }}
  .cg-node {{ cursor: pointer; transition: opacity 0.14s ease; }}
  .cg-node.cg-dim {{ opacity: 0.22; }}
  .cg-node:hover rect.cg-box {{ stroke: var(--accent); stroke-width: 2; }}
  .cg-node.is-selected rect.cg-box {{ stroke: var(--accent); stroke-width: 2.2; fill: var(--accent-soft); }}
  .cg-edge {{ transition: opacity 0.14s ease; pointer-events: none; }}
  .cg-edge.cg-quiet {{ opacity: 0.26; }}
  .cg-edge.cg-sel-edge {{ opacity: 0.94; }}
  .cg-edge.cg-hi {{ opacity: 1 !important; }}
  .cg-edge.cg-dim {{ opacity: 0.08 !important; }}
  .cg-edge-lbl {{ pointer-events: none; }}
  .cg-edge-lbl.cg-quiet {{ display: none; }}
  .cg-edge-lbl.cg-sel-edge {{ display: block; }}
  .cg-edge-lbl.cg-hi {{ display: block !important; }}
  .cg-edge-lbl.cg-dim {{ display: none !important; }}

  /* View B: Call Hierarchy Tree */
  .cg-tree {{ margin-top: 10px; display: flex; flex-direction: column; gap: 12px; }}
  .cg-tree-root {{
    background: var(--surface-2); border: 1px solid var(--line); border-radius: 10px; padding: 12px;
  }}
  .cg-tree-children {{
    margin-left: 16px; padding-left: 16px; border-left: 2px solid var(--line-strong);
    display: flex; flex-direction: column; gap: 6px; margin-top: 6px;
  }}
  .cg-tree-branch {{ position: relative; }}
  .cg-tree-branch::before {{
    content: ""; position: absolute; left: -16px; top: 18px; width: 14px; height: 2px; background: var(--line-strong);
  }}
  .cg-tree-node {{
    display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: nowrap;
    background: var(--surface); border: 1px solid var(--line-strong); border-left: 4px solid var(--ok);
    border-radius: 8px; padding: 7px 11px; cursor: pointer; transition: border-color 0.12s, background 0.12s;
  }}
  .cg-tree-node.is-ext-touch {{ border-left-color: var(--warn-bright); }}
  .cg-tree-node.is-proto {{ border-style: dashed; border-left-style: solid; border-left-color: var(--accent); }}
  .cg-tree-node.is-sys {{ border-style: dashed; border-left-color: var(--muted); background: var(--surface-2); }}
  .cg-tree-node:hover {{ border-color: var(--accent); }}
  .cg-tree-node.is-selected {{ background: var(--accent-soft); border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent-border); }}
  .cg-tree-left {{ display: flex; align-items: center; gap: 7px; flex-wrap: wrap; min-width: 0; flex: 1 1 auto; }}
  .cg-edge-pill {{
    font-size: 10.5px; font-weight: 700; padding: 1px 6px; border-radius: 4px;
    background: var(--accent-soft); color: var(--accent); border: 1px solid var(--accent-border); white-space: nowrap;
  }}
  .cg-tree-name {{ font-family: var(--mono); font-size: 12.5px; font-weight: 700; color: var(--ink); }}
  .cg-tree-sub {{ font-size: 12px; color: var(--muted); }}
  .cg-tree-reuse {{
    display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
    padding: 5px 9px; border-radius: 7px; border: 1px dashed var(--line-strong); background: var(--surface);
  }}
  .cg-tree-reuse-lbl {{ font-size: 11px; color: var(--muted); font-weight: 600; }}
  .cg-tree-ref {{
    display: inline-flex; align-items: center; gap: 4px; padding: 2px 7px; border-radius: 5px;
    border: 1px solid var(--line); background: var(--surface-2); font-size: 11.5px; font-family: var(--mono); color: var(--ink-2); cursor: pointer;
  }}
  .cg-tree-ref:hover {{ border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }}

  .cg-inspector {{
    margin-top: 12px; background: var(--surface); border: 1px solid var(--line-strong);
    border-left: 4px solid var(--accent); border-radius: 10px; padding: 12px 14px;
    display: flex; flex-direction: column; gap: 9px;
  }}
  .cg-insp-head {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }}
  .cg-insp-title {{ display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }}
  .cg-insp-name {{ font-family: var(--mono); font-size: 14px; font-weight: 700; color: var(--ink); }}
  .cg-insp-row {{ display: flex; align-items: flex-start; gap: 8px; font-size: 12.5px; color: var(--ink-2); flex-wrap: wrap; }}
  .cg-insp-lbl {{
    flex: 0 0 auto; font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 5px;
    background: var(--surface-2); color: var(--muted); border: 1px solid var(--line); min-width: 68px; text-align: center;
  }}
  .cg-chip-list {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; flex: 1 1 auto; }}
  .cg-rel-btn {{
    display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px; border-radius: 6px;
    font-size: 11.5px; border: 1px solid var(--line-strong); background: var(--surface-2); color: var(--ink-2); cursor: pointer;
  }}
  .cg-rel-btn:hover {{ border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }}
  .cg-rel-edge {{ font-size: 10.5px; color: var(--muted); }}
  .cg-method-chip {{
    font-family: var(--mono); font-size: 11.5px; padding: 2px 7px; border-radius: 5px;
    background: var(--surface-2); border: 1px solid var(--line); color: var(--syn-fn); font-weight: 600;
  }}
  .cg-configs {{
    margin-top: 10px; padding: 8px 10px; border-radius: 8px;
    background: var(--surface-2); border: 1px solid var(--line);
    display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 11.5px;
  }}
  .comp-rel-row {{ display: flex; flex-direction: column; gap: 4px; margin-top: 7px; font-size: 11px; color: var(--muted); }}
  .comp-rel-grp {{ display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }}
  .comp-rel-dir {{ font-weight: 700; color: var(--muted); flex: 0 0 auto; }}
  .comp-row.is-comp-highlight {{ background: var(--accent-soft); outline: 2px solid var(--accent); }}
  .focus-queue-bar {{
    padding: 10px 14px; background: var(--surface); border: 1px solid var(--line);
    border-left: 4px solid var(--warn-bright); border-radius: 10px; display: flex; flex-direction: column; gap: 7px;
  }}

  .tradeoff-strip {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 7px; margin-top: 9px; }}
  .tradeoff-item {{
    background: var(--surface-2); border: 1px solid var(--line); border-radius: 8px;
    padding: 6px 10px; font-size: 12px; color: var(--ink-2); line-height: 1.48;
  }}
  .tradeoff-tag {{
    display: inline-block; font-size: 11px; font-weight: 700; padding: 1px 6px; border-radius: 5px;
    background: var(--surface); border: 1px solid var(--line-strong); color: var(--ink); margin-right: 6px;
  }}
  .inline-anchor {{
    font-family: var(--mono); font-size: 0.9em; padding: 1px 5px; border-radius: 4px;
    background: var(--surface-2); border: 1px solid var(--line); color: var(--ink); font-weight: 600;
  }}
  .hl-risk {{
    background: var(--warn-soft); color: var(--warn); padding: 0 4px; border-radius: 4px;
    border-bottom: 1px solid var(--warn-border); font-weight: 650;
  }}
  .risk-callout {{
    margin-bottom: 6px; padding: 5px 8px; border-radius: 6px;
    background: var(--warn-soft); border: 1px solid var(--warn-border);
    color: var(--warn); font-size: 12px; line-height: 1.5;
  }}
  .risk-badge {{
    display: inline-block; font-size: 10.5px; font-weight: 700; padding: 0 5px; border-radius: 4px;
    background: var(--warn-bright); color: #fff; margin-right: 6px; vertical-align: 1px;
  }}

  /* Alert Banner */
  .alert-banner {{
    border: 1px solid var(--danger-border); background: var(--danger-soft); color: var(--danger);
    border-radius: 10px; padding: 10px 14px; font-size: 12.5px;
  }}

  /* Group Header */
  .group-section {{ display: flex; flex-direction: column; gap: 12px; scroll-margin-top: 118px; }}
  .group-section.pulse .group-header {{ box-shadow: 0 0 0 3px var(--accent-soft); border-color: var(--accent); }}
  .group-header {{
    display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
    background: var(--surface); border: 1px solid var(--line); border-left: 4px solid var(--accent);
    border-radius: 10px; padding: 10px 15px; box-shadow: var(--shadow);
  }}
  .group-num {{ font-family: var(--mono); font-size: 12px; font-weight: 700; color: var(--accent); margin-right: 8px; }}
  .group-title {{ font-size: 15px; font-weight: 700; }}
  .group-summary {{ font-size: 12.5px; color: var(--muted); margin-top: 2px; }}

  /* File Card */
  .file-card {{
    background: var(--surface); border: 1px solid var(--line); border-radius: 11px;
    overflow: hidden; box-shadow: var(--shadow); scroll-margin-top: 118px;
  }}
  .file-card.is-focus {{ border-left: 4px solid var(--warn-bright); }}
  .file-card.kbd-focus {{ box-shadow: 0 0 0 2px var(--accent-border), var(--shadow); }}
  .file-card.missing-why {{ border-color: var(--danger-border); }}
  .file-head {{
    display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
    padding: 10px 14px; background: var(--surface-2); border-bottom: 1px solid var(--line);
  }}
  .file-head-left {{ display: flex; align-items: center; gap: 7px; flex-wrap: wrap; min-width: 220px; flex: 1 1 auto; }}
  .repo-tag {{ font-family: var(--mono); font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 5px; background: var(--accent-soft); color: var(--accent); }}
  .file-path {{ font-family: var(--mono); font-size: 12.5px; font-weight: 600; color: var(--ink); word-break: break-all; }}
  .stat-add {{ color: var(--ok); font-family: var(--mono); font-size: 12px; font-weight: 700; }}
  .stat-del {{ color: var(--danger); font-family: var(--mono); font-size: 12px; font-weight: 700; }}
  .file-head-actions {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; flex: 0 0 auto; }}
  .review-check {{ display: inline-flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 600; cursor: pointer; padding: 4px 8px; border-radius: 6px; border: 1px solid var(--line-strong); background: var(--surface); }}
  .review-check.done {{ background: var(--ok-soft); color: var(--ok); border-color: var(--ok-border); }}

  /* Structured Reason + Evidence Strip */
  .explain-strip {{
    padding: 10px 14px; background: var(--surface); border-bottom: 1px solid var(--line);
    display: flex; flex-direction: column; gap: 6px;
  }}
  .explain-row {{ display: flex; align-items: baseline; gap: 8px; font-size: 13px; color: var(--ink-2); }}
  .explain-tag {{
    flex: 0 0 auto; font-size: 11px; font-weight: 700; padding: 1px 7px; border-radius: 5px;
    background: var(--surface-2); color: var(--ink-2); border: 1px solid var(--line);
  }}
  .explain-tag.why {{ background: var(--accent-soft); color: var(--accent); border-color: var(--accent-border); }}
  .explain-tag.evd {{ background: var(--ok-soft); color: var(--ok); border-color: var(--ok-border); }}
  .explain-tag.miss {{ background: var(--danger-soft); color: var(--danger); border-color: var(--danger-border); }}
  .spot-jump-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 2px; }}
  .spot-jump-chip {{
    display: inline-flex; align-items: center; gap: 4px; padding: 2px 9px; border-radius: 999px;
    background: var(--warn-soft); color: var(--warn); border: 1px solid var(--warn-border);
    font-size: 11.5px; font-weight: 600; cursor: pointer;
  }}
  .spot-jump-chip:hover {{ filter: brightness(0.96); }}

  /* Diff Table */
  .diff-body {{ overflow-x: auto; }}
  .diff-collapsed-bar {{
    padding: 12px 14px; display: flex; align-items: center; justify-content: space-between;
    background: var(--surface-2); font-size: 12.5px; color: var(--muted);
  }}
  .hunk-hdr {{
    background: var(--surface-2); color: var(--muted); font-family: var(--mono); font-size: 11.5px;
    padding: 5px 14px; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line);
  }}
  table.diff-tbl {{ width: 100%; border-collapse: collapse; font-family: var(--mono); font-size: 12px; line-height: 1.5; table-layout: fixed; tab-size: 4; -moz-tab-size: 4; }}
  table.diff-tbl td {{ padding: 0; vertical-align: top; }}
  td.ln {{
    width: 48px; text-align: right; padding: 1px 8px 1px 4px !important;
    color: var(--muted); user-select: none; position: relative; font-size: 11px;
    border-right: 1px solid var(--line);
  }}
  td.sign {{ width: 20px; text-align: center; user-select: none; color: var(--muted); }}
  td.code {{ padding: 1px 10px !important; white-space: pre-wrap; word-break: break-word; overflow-wrap: anywhere; }}
  tr.l-ctx td.code {{ background: var(--ctx-bg); }}
  tr.l-add td.code {{ background: var(--add-bg); }}
  tr.l-add td.ln, tr.l-add td.sign {{ background: var(--add-gutter); color: var(--add-gutter-ink); font-weight: 600; }}
  tr.l-add td.ln:first-child {{ box-shadow: inset 3px 0 0 var(--add-accent); }}
  tr.l-del td.code {{ background: var(--del-bg); }}
  tr.l-del td.ln, tr.l-del td.sign {{ background: var(--del-gutter); color: var(--del-gutter-ink); font-weight: 600; }}
  tr.l-del td.ln:first-child {{ box-shadow: inset 3px 0 0 var(--del-accent); }}
  mark.wd-add {{ background: var(--add-mark); color: inherit; border-radius: 2px; padding: 0 1px; }}
  mark.wd-del {{ background: var(--del-mark); color: inherit; border-radius: 2px; padding: 0 1px; }}

  /* Whiteboard Spot Marker (strictly preserves red/green code backgrounds) */
  tr.in-spot td.ln:first-child {{ box-shadow: inset 5px 0 0 var(--warn-bright); }}
  tr.in-spot td.sign {{ border-right: 2px solid var(--warn-bright); }}
  table.diff-tbl.sbs tr.in-spot td.ln {{ border-right: 2px solid var(--warn-bright); }}
  tr.spot-start td.ln:first-child::before {{
    content: "★"; position: absolute; left: 6px; top: 1px; font-size: 9px; color: var(--warn-bright);
  }}
  tr.spot-end td {{ border-bottom: 2px dashed var(--warn-bright); }}
  .spot-row {{ scroll-margin-top: 122px; }}
  td.spot-cell {{
    padding: 10px 14px !important;
    background: var(--spot-bg);
    border-left: 5px solid var(--warn-bright);
    border-top: 2px solid var(--warn-bright);
    border-bottom: 1.5px solid var(--warn-border);
    font-family: var(--sans);
  }}
  .spot-fallback {{
    padding: 10px 14px;
    background: var(--spot-bg);
    border-left: 5px solid var(--warn-bright);
    border-top: 2px solid var(--warn-bright);
    border-bottom: 1.5px solid var(--warn-border);
    font-family: var(--sans);
    display: flex; flex-direction: column; gap: 8px;
  }}
  .spot-card {{
    display: flex; flex-direction: column; gap: 7px;
  }}
  .spot-card-head {{
    display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
  }}
  .spot-head-left {{ display: flex; align-items: center; gap: 7px; flex-wrap: wrap; min-width: 0; }}
  .spot-badge {{
    display: inline-flex; align-items: center; padding: 1px 8px; border-radius: 5px;
    background: var(--warn-bright); color: #ffffff; font-size: 11px; font-weight: 800; white-space: nowrap;
  }}
  .spot-rng {{
    font-family: var(--mono); font-size: 11.5px; font-weight: 700; padding: 1px 7px; border-radius: 5px;
    background: var(--surface); color: var(--spot-title); border: 1px solid var(--warn-border);
  }}
  .spot-title {{ font-size: 13.5px; font-weight: 800; color: var(--spot-title); }}
  .spot-card-lines {{
    display: flex; flex-direction: column; gap: 5px; font-size: 13px; color: var(--ink);
  }}
  .spot-line {{ display: flex; align-items: baseline; gap: 8px; line-height: 1.55; }}
  .spot-txt {{ flex: 1 1 auto; min-width: 0; color: var(--ink); font-weight: 500; }}
  .spot-lbl {{
    flex: 0 0 auto; font-size: 11px; font-weight: 700; padding: 1px 7px; border-radius: 5px; white-space: nowrap;
  }}
  .spot-lbl.why {{ background: var(--surface); color: var(--ink-2); border: 1px solid var(--line-strong); }}
  .spot-lbl.evd {{ background: var(--ok-soft); color: var(--ok); border: 1px solid var(--ok-border); }}
  .spot-lbl.ask {{ background: var(--warn-bright); color: #ffffff; border: 1px solid var(--warn-bright); }}
  .spot-ask-box {{
    display: flex; align-items: baseline; gap: 8px; margin-top: 2px;
    padding: 7px 10px; border-radius: 7px;
    background: var(--spot-ask-bg); border: 1.5px solid var(--warn-bright);
    border-left: 4px solid var(--warn-bright); line-height: 1.55;
  }}
  .spot-ask-txt {{ flex: 1 1 auto; min-width: 0; color: var(--ink); font-weight: 650; }}

  /* Syntax classes (IDE-aligned) */
  .skw {{ color: var(--syn-kw); font-weight: 600; }}
  .sstr {{ color: var(--syn-str); }}
  .scmt {{ color: var(--syn-cmt); font-style: italic; }}
  .snum {{ color: var(--syn-num); }}
  .stype {{ color: var(--syn-type); }}
  .sprep {{ color: var(--syn-prep); font-weight: 600; }}
  .sfn {{ color: var(--syn-fn); }}
  .stag {{ color: var(--syn-tag); font-weight: 600; }}

  /* Gutter + button */
  .add-cmt-btn {{
    display: none; position: absolute; left: 3px; top: 1px;
    width: 17px; height: 17px; border-radius: 4px; border: none;
    background: var(--accent); color: #fff; font-size: 12px; font-weight: 700; line-height: 1;
    cursor: pointer; align-items: center; justify-content: center;
  }}
  tr:hover .add-cmt-btn {{ display: inline-flex; }}

  /* Side-by-Side */
  table.diff-tbl.sbs td.ln {{ width: 44px; }}
  table.diff-tbl.sbs td.code {{ width: calc(50% - 44px); border-right: 1px solid var(--line); }}
  table.diff-tbl.sbs td.code:nth-child(2) {{ border-right: 1px solid var(--line-strong); }}
  table.diff-tbl.sbs td.empty {{ background: var(--surface-2); }}
  table.diff-tbl.sbs td.sbs-add-ln {{ background: var(--add-gutter); color: var(--add-gutter-ink); font-weight: 600; box-shadow: inset 3px 0 0 var(--add-accent); }}
  table.diff-tbl.sbs td.sbs-add-code {{ background: var(--add-bg); }}
  table.diff-tbl.sbs td.sbs-del-ln {{ background: var(--del-gutter); color: var(--del-gutter-ink); font-weight: 600; box-shadow: inset 3px 0 0 var(--del-accent); }}
  table.diff-tbl.sbs td.sbs-del-code {{ background: var(--del-bg); }}
  table.diff-tbl.sbs td.sbs-ctx-code {{ background: var(--ctx-bg); }}

  /* Inline Comments */
  .cmt-slot {{ padding: 8px 14px; background: var(--surface-2); border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }}
  .cmt-card {{
    background: var(--surface); border: 1px solid var(--line-strong); border-left: 4px solid var(--accent);
    border-radius: 8px; padding: 10px 12px; margin: 6px 0; font-family: var(--sans);
  }}
  .cmt-card.sev-must_fix {{ border-left-color: var(--danger); }}
  .cmt-card.st-fixed {{ border-left-color: var(--warn); background: var(--warn-soft); }}
  .cmt-card.st-resolved {{ border-left-color: var(--ok); padding: 6px 10px; background: var(--ok-soft); }}
  .cmt-meta {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; font-size: 11.5px; color: var(--muted); }}
  .cmt-body {{ margin: 6px 0; font-size: 13px; color: var(--ink); white-space: pre-wrap; }}
  .cmt-snippet {{ font-family: var(--mono); font-size: 11px; background: var(--surface-2); padding: 3px 7px; border-radius: 4px; border: 1px solid var(--line); margin-top: 4px; overflow-x: auto; }}
  .cmt-replies {{ margin-top: 8px; padding-left: 10px; border-left: 2px solid var(--line-strong); display: flex; flex-direction: column; gap: 6px; }}
  .cmt-reply {{ font-size: 12.5px; color: var(--ink-2); }}
  .cmt-actions {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 7px; }}

  .composer {{
    background: var(--surface); border: 1px solid var(--accent-border); border-radius: 8px;
    padding: 10px 12px; margin: 6px 0; font-family: var(--sans);
  }}
  .composer textarea {{
    width: 100%; min-height: 68px; padding: 8px; border-radius: 6px; border: 1px solid var(--line-strong);
    background: var(--surface-2); color: var(--ink); font-size: 13px; resize: vertical;
  }}
  .composer-foot {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 8px; flex-wrap: wrap; }}

  /* Drawer & Modal */
  .overlay {{ position: fixed; inset: 0; background: rgba(15, 23, 42, 0.45); z-index: 60; display: none; justify-content: flex-end; }}
  .overlay.open {{ display: flex; }}
  .drawer {{
    width: min(640px, 96vw); height: 100%; background: var(--surface); border-left: 1px solid var(--line);
    box-shadow: var(--shadow-lg); display: flex; flex-direction: column;
  }}
  .drawer-head {{ padding: 14px 18px; border-bottom: 1px solid var(--line); display: flex; justify-content: space-between; align-items: center; }}
  .drawer-body {{ padding: 16px 18px; overflow-y: auto; flex: 1; display: flex; flex-direction: column; gap: 12px; }}
  .modal-center {{ justify-content: center; align-items: center; }}
  .modal-box {{
    width: min(760px, 95vw); max-height: 88vh; background: var(--surface); border-radius: 12px;
    border: 1px solid var(--line); box-shadow: var(--shadow-lg); display: flex; flex-direction: column;
  }}
  pre.md-view {{
    white-space: pre-wrap; word-break: break-word; background: var(--surface-2); border: 1px solid var(--line);
    border-radius: 8px; padding: 12px; font-family: var(--mono); font-size: 12px; line-height: 1.55; margin: 0;
  }}
  .hist-item {{
    border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px; cursor: pointer; background: var(--surface-2);
  }}
  .hist-item:hover {{ border-color: var(--accent); }}
  .toast {{
    position: fixed; bottom: 20px; right: 20px; z-index: 90;
    background: var(--ink); color: var(--surface); padding: 9px 14px; border-radius: 8px;
    font-size: 12.5px; font-weight: 600; box-shadow: var(--shadow-lg); display: none;
  }}
  .toast.show {{ display: block; }}
  .card, .file-card {{ min-width: 0; max-width: 100%; }}

  /* Component Overview & Deterministic Risk Radar */
  .comp-card {{ padding: 14px 18px; }}
  .comp-head {{
    display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
  }}
  .comp-head-left {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .comp-title {{ font-size: 14px; font-weight: 700; color: var(--ink); margin: 0; }}
  .comp-head-right {{ display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }}
  .radar-bar {{
    display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
    margin-top: 10px; padding: 8px 10px; border-radius: 8px;
    background: var(--surface-2); border: 1px solid var(--line);
  }}
  .radar-label {{ font-size: 11.5px; font-weight: 700; color: var(--muted); margin-right: 4px; }}
  .comp-table-wrap {{ margin-top: 10px; overflow-x: auto; border: 1px solid var(--line); border-radius: 9px; }}
  .comp-table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; table-layout: fixed; }}
  .comp-table th {{
    text-align: left; padding: 8px 10px; font-size: 11.5px; font-weight: 700; color: var(--muted);
    background: var(--surface-2); border-bottom: 1px solid var(--line);
  }}
  .comp-table td {{
    padding: 9px 10px; border-bottom: 1px solid var(--line); vertical-align: top; color: var(--ink-2); overflow-wrap: break-word; word-break: normal;
  }}
  .comp-table tr:last-child td {{ border-bottom: none; }}
  .comp-row {{ cursor: pointer; transition: background 0.12s; }}
  .comp-row:hover {{ background: var(--surface-hover); }}
  .comp-row.is-signal-match {{ background: var(--accent-soft); }}
  .comp-name {{ font-weight: 700; color: var(--ink); font-family: var(--mono); font-size: 12px; }}
  .comp-meta {{ display: flex; align-items: center; gap: 5px; flex-wrap: wrap; margin-top: 4px; font-size: 11px; color: var(--muted); }}
  .sig-list {{ display: flex; flex-wrap: wrap; gap: 4px; }}
  .sig-pill {{
    display: inline-flex; align-items: center; gap: 3px;
    padding: 1px 6px; border-radius: 5px; font-size: 10.5px; font-weight: 600;
    border: 1px solid var(--line); background: var(--surface-2); color: var(--ink-2); white-space: nowrap;
  }}
  .sig-pill.sig-permission {{ background: var(--danger-soft); color: var(--danger); border-color: var(--danger-border); }}
  .sig-pill.sig-concurrency {{ background: var(--warn-soft); color: var(--warn); border-color: var(--warn-border); }}
  .sig-pill.sig-persistence {{ background: var(--warn-soft); color: var(--warn); border-color: var(--warn-border); }}
  .sig-pill.sig-bridge {{ background: var(--accent-soft); color: var(--accent); border-color: var(--accent-border); }}
  .sig-pill.sig-flag {{ background: var(--accent-soft); color: var(--accent); border-color: var(--accent-border); }}
  .sig-pill.sig-lifecycle {{ background: var(--surface-2); color: var(--ink-2); border-color: var(--line-strong); }}
  .active-filter-bar {{
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 8px 12px; border-radius: 8px; background: var(--accent-soft); border: 1px solid var(--accent-border);
    color: var(--accent); font-size: 12.5px; font-weight: 600;
  }}
</style>
</head>
<body>
<header class="topbar">
  <div class="top-left">
    <button class="btn sm icon-btn" id="btnToggleSidebar" title="收起/展开左侧目录 (b)" aria-expanded="true">
      <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="1.8" y="2.5" width="12.4" height="11" rx="2"/><path d="M6 2.5v11"/></svg>
    </button>
    <span class="mode-dot is-offline" id="modeDot" title="离线画板模式：评论与已审状态实时存本机浏览器"></span>
    <span class="brand-title" id="hdrTitle" title="{esc_title}">{esc_title}</span>
    <span class="pill" id="hdrRound">第 1 版</span>
  </div>
  <div class="top-mid">
    <div class="progress-wrap" title="已审核心文件进度">
      <div class="progress-bar"><div class="progress-fill" id="progressFill" style="width:0%"></div></div>
      <span id="progressText">0/0</span>
    </div>
    <span class="pill accent" id="cntOpen" data-filter-jump="commented" title="点击筛选有评论文件" style="display:none">待处理 0</span>
    <span class="pill warn" id="cntFixed" data-filter-jump="commented" title="点击筛选有评论文件" style="display:none">待确认 0</span>
    <span class="pill ok" id="cntResolved" data-filter-jump="commented" title="点击筛选有评论文件" style="display:none">已解决 0</span>
  </div>
  <div class="top-actions">
    <button class="btn" id="btnViewMode" title="切换并排/单栏 Diff">单栏 Diff</button>
    <button class="btn" id="btnRefresh" title="重新扫描本地最新 Git Diff">刷新</button>
    <button class="btn" id="btnCopyComments" title="复制所有未解决评论供 CLI 粘贴">复制评论</button>
    <div class="more-wrap">
      <button class="btn" id="btnMoreMenu" title="更多操作与快捷键" aria-expanded="false">···</button>
      <div class="more-menu" id="moreMenu">
        <button class="menu-item" id="btnPrExport"><span>导出 PR 说明</span></button>
        <button class="menu-item" id="btnHistory"><span>历史决策日志</span></button>
        <div class="menu-divider"></div>
        <button class="menu-item" id="btnExportAnn"><span>导出批注 JSON</span></button>
        <button class="menu-item" id="btnImportAnn"><span>导入批注 JSON</span></button>
        <div class="menu-divider"></div>
        <button class="menu-item" id="btnTheme"><span>切换浅色 / 深色主题</span></button>
        <div class="menu-divider"></div>
        <div class="kbd-hint">快捷键: 1-5 切视图 · b 折目录 · j/k 切文件<br/>n/p 跳重点 · v 标已审 · Shift+行号 多行</div>
      </div>
    </div>
  </div>
</header>

<div class="shell" id="shellWrap">
  <aside class="sidebar">
    <input class="side-search" id="fileSearch" type="search" placeholder="搜索文件、仓库或路径..." />
    <div class="chip-row" id="filterChips">
      <button class="chip active" data-filter="all">全部</button>
      <button class="chip" data-filter="focus">★ 重点</button>
      <button class="chip" data-filter="unreviewed">未审</button>
      <button class="chip" data-filter="commented">有评论</button>
    </div>
    <div class="chip-row" id="repoChips" style="display:none"></div>
    <div class="side-hint">点击文件直接定位源码 Diff</div>
    <div id="fileTree"></div>
  </aside>

  <main class="main" id="mainArea"></main>
</div>

<!-- 历史决策抽屉 -->
<div class="overlay" id="historyOverlay">
  <div class="drawer">
    <div class="drawer-head">
      <strong>历史评审与决策日志</strong>
      <button class="btn sm" id="closeHistory">关闭</button>
    </div>
    <div class="drawer-body">
      <div style="display:flex;gap:8px;">
        <input class="side-search" id="histQuery" placeholder="按文件名、功能或关键词检索历史决策..." />
        <select id="histScope" class="btn sm">
          <option value="workspace">当前工作区</option>
          <option value="all">全部工作区</option>
        </select>
        <button class="btn primary sm" id="btnHistSearch">搜索</button>
      </div>
      <div id="histResults"></div>
    </div>
  </div>
</div>

<!-- PR 导出弹窗 -->
<div class="overlay modal-center" id="prOverlay">
  <div class="modal-box">
    <div class="drawer-head">
      <strong>PR / MR 合入说明与卫生检查</strong>
      <div style="display:flex;gap:6px;">
        <button class="btn primary sm" id="btnCopyPr">复制 Markdown</button>
        <button class="btn sm" id="closePr">关闭</button>
      </div>
    </div>
    <div class="drawer-body">
      <div id="prWarnings"></div>
      <pre class="md-view" id="prMdText"></pre>
    </div>
  </div>
</div>

<input type="file" id="annFileInput" accept="application/json,.json" style="display:none" />
<div class="toast" id="toast"></div>
<script id="cr-state" type="application/json">{state_json}</script>
<script>
(function() {{
  const BOOT = JSON.parse(document.getElementById("cr-state").textContent);
  let SESSION = BOOT.session;
  let apiLive = Boolean(BOOT.apiEnabled) && location.protocol.startsWith("http");
  let pollFailCount = 0;
  let PR_MD = BOOT.prMarkdown || "";
  const LOCAL_ANN_KEY = "cr_ann_v1:" + (SESSION.session_id || SESSION.workspace_name || "default");

  function nowIsoLocal() {{
    return new Date().toISOString();
  }}

  function nextLocalCommentId() {{
    let maxNum = 0;
    for (const c of (SESSION.comments || [])) {{
      const m = /^c_(\\d+)$/.exec(String((c && c.id) || ""));
      if (m) maxNum = Math.max(maxNum, parseInt(m[1], 10));
    }}
    return "c_" + String(maxNum + 1).padStart(3, "0");
  }}

  function buildAnnotationsPayload() {{
    return {{
      schema: "code-review-annotations/v1",
      session_id: SESSION.session_id || "",
      workspace_root: SESSION.workspace_root || "",
      updated_at: nowIsoLocal(),
      reviewed_files: Object.assign({{}}, SESSION.reviewed_files || {{}}),
      comments: Array.isArray(SESSION.comments) ? SESSION.comments : [],
    }};
  }}

  function saveLocalAnnotations() {{
    try {{
      localStorage.setItem(LOCAL_ANN_KEY, JSON.stringify(buildAnnotationsPayload()));
    }} catch (_) {{}}
  }}

  function mergeAnnotationsIntoMemory(ann) {{
    if (!ann || typeof ann !== "object") return {{ added: 0, updated: 0, reviewedMerged: 0 }};
    SESSION.reviewed_files = SESSION.reviewed_files || {{}};
    let reviewedMerged = 0;
    if (ann.reviewed_files && typeof ann.reviewed_files === "object") {{
      for (const [fid, val] of Object.entries(ann.reviewed_files)) {{
        const b = Boolean(val);
        if (Boolean(SESSION.reviewed_files[fid]) !== b) reviewedMerged++;
        SESSION.reviewed_files[fid] = b;
      }}
    }}
    SESSION.comments = Array.isArray(SESSION.comments) ? SESSION.comments : [];
    const byId = new Map();
    SESSION.comments.forEach((c, idx) => {{ if (c && c.id) byId.set(String(c.id), idx); }});
    let added = 0;
    let updated = 0;
    for (const raw of (Array.isArray(ann.comments) ? ann.comments : [])) {{
      if (!raw || typeof raw !== "object" || !raw.file_id || !raw.text) continue;
      let cid = String(raw.id || "").trim();
      const side = raw.side === "old" ? "old" : "new";
      const line = raw.line ? Number(raw.line) : null;
      if (cid && byId.has(cid)) {{
        const cur = SESSION.comments[byId.get(cid)];
        const sameAnchor = cur.file_id === raw.file_id && (cur.line || null) === line && (cur.side || "new") === side;
        if (sameAnchor) {{
          const incTs = String(raw.updated_at || "");
          const curTs = String(cur.updated_at || "");
          let changed = false;
          if (incTs >= curTs && raw.status && raw.status !== cur.status) {{
            cur.status = raw.status;
            changed = true;
          }}
          if (incTs >= curTs && raw.text !== cur.text) {{
            cur.text = raw.text;
            changed = true;
          }}
          const curReps = Array.isArray(cur.replies) ? cur.replies : (cur.replies = []);
          const seen = new Set(curReps.map(r => `${{r.author}}|${{r.created_at}}|${{r.text}}`));
          for (const rep of (Array.isArray(raw.replies) ? raw.replies : [])) {{
            if (!rep || !rep.text) continue;
            const sig = `${{rep.author || "user"}}|${{rep.created_at || ""}}|${{rep.text}}`;
            if (!seen.has(sig)) {{
              curReps.push(rep);
              seen.add(sig);
              changed = true;
            }}
          }}
          if (changed) {{
            cur.updated_at = incTs > curTs ? incTs : nowIsoLocal();
            updated++;
          }}
          continue;
        }}
        cid = nextLocalCommentId();
      }} else if (!/^c_\\d+$/.test(cid)) {{
        cid = nextLocalCommentId();
      }}
      const item = {{
        id: cid,
        repo: String(raw.repo || ""),
        file_id: String(raw.file_id),
        side,
        line,
        end_line: raw.end_line ? Number(raw.end_line) : line,
        snippet: String(raw.snippet || "").slice(0, 200),
        severity: raw.severity || "suggest",
        status: raw.status || "open",
        author: raw.author || "user",
        text: String(raw.text),
        created_at: raw.created_at || nowIsoLocal(),
        updated_at: raw.updated_at || nowIsoLocal(),
        replies: Array.isArray(raw.replies) ? raw.replies : [],
      }};
      byId.set(cid, SESSION.comments.length);
      SESSION.comments.push(item);
      added++;
    }}
    return {{ added, updated, reviewedMerged }};
  }}

  function hydrateLocalAnnotations() {{
    if (apiLive) return;
    try {{
      const raw = localStorage.getItem(LOCAL_ANN_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      mergeAnnotationsIntoMemory(parsed);
    }} catch (_) {{}}
  }}

  function degradeToOffline(msg) {{
    if (!apiLive) return;
    apiLive = false;
    saveLocalAnnotations();
    renderAll();
    toast(msg || "本地服务已断开，已切入离线暂存模式（可复制评论或导出批注）");
  }}

  async function copyTextSafe(txt) {{
    if (navigator.clipboard && window.isSecureContext) {{
      try {{
        await navigator.clipboard.writeText(txt);
        return true;
      }} catch (_) {{}}
    }}
    const ta = document.createElement("textarea");
    ta.value = txt;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try {{ ok = document.execCommand("copy"); }} catch (_) {{}}
    document.body.removeChild(ta);
    if (!ok && navigator.clipboard) {{
      await navigator.clipboard.writeText(txt);
      ok = true;
    }}
    return ok;
  }}

  let viewMode = localStorage.getItem("cr_view_mode") || "unified";
  let activeFilter = "all";
  let activeRepo = "all";
  let activeSignal = "all";
  let searchQuery = "";
  let activeScrollFileId = "";
  let spyPausedUntil = 0;
  let spyObserver = null;
  let compOverviewOpen = true;
  let flowOpen = localStorage.getItem("cr_flow_open") !== "0";
  let sidebarCollapsed = localStorage.getItem("cr_sidebar_collapsed") === "1";
  let graphViewMode = localStorage.getItem("cr_cg_mode") || "layered";
  if (!["layered", "tree"].includes(graphViewMode)) graphViewMode = "layered";
  let activeTab = "";
  let selectedGraphNodeId = "";
  let highlightCompNodeId = "";
  let lastComposerAnchor = null;
  let kbdSpotIndex = -1;

  const RISK_SIGNAL_META = {{
    permission: {{ label: "权限隐私", short: "权限" }},
    concurrency: {{ label: "并发队列", short: "并发" }},
    persistence: {{ label: "系统/存储写", short: "写入" }},
    bridge: {{ label: "跨端桥接", short: "桥接" }},
    flag: {{ label: "灰度开关", short: "开关" }},
    lifecycle: {{ label: "生命周期", short: "周期" }},
  }};

  function renderSignalPills(f, shortMode) {{
    const sigs = Array.isArray(f && f.risk_signals) ? f.risk_signals : [];
    if (!sigs.length) return "";
    return sigs.map(s => {{
      const meta = RISK_SIGNAL_META[s] || {{ label: s, short: s }};
      return `<span class="sig-pill sig-${{esc(s)}}" title="静态识别信号: ${{esc(meta.label)}}">${{esc(shortMode ? meta.short : meta.label)}}</span>`;
    }}).join("");
  }}

  const expandedFiles = new Set();
  const collapsedFiles = new Set();
  const fullFocusFiles = new Set();
  const expandedResolved = new Set();
  const openComposers = new Map();

  function esc(s) {{
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }}

  function formatIdentifierWbr(name) {{
    return esc(name)
      .replace(/\\+/g, "<wbr>+")
      .replace(/([a-z0-9])([A-Z])/g, "$1<wbr>$2");
  }}

  const ANCHOR_TOKEN_RE = /`([^`\\n]+)`|「[^」\\n]{{2,20}}」|\\b(?:__[A-Za-z0-9_]+|L\\d+(?:[-–]L?\\d+)?|\\d{{1,2}}:\\d{{2}}(?::\\d{{2}})?|\\d+(?:\\.\\d+)?\\/\\d+(?:\\.\\d+)?|[A-Za-z0-9_+-]+\\.(?:plist|strings|xcprivacy|h|m|mm|swift|py|ts|tsx|js|jsx|go|rs|java|kt|json|ya?ml|podspec|xcconfig|xcworkspace)|[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+|[A-Z][a-z0-9]+(?:[A-Z][A-Za-z0-9]*)+(?:\\+[A-Za-z0-9_]+)?|[A-Z]{{2,}}[a-z][A-Za-z0-9_]*(?:\\+[A-Za-z0-9_]+)?|[a-z]{{2,}}[a-z0-9]*(?:[A-Z][A-Za-z0-9]*)+|[a-z][a-z0-9]*_[a-z0-9_]+(?:\\(\\))?|\\d+(?:\\.\\d+)?\\s*(?:秒|分钟|小时|天|年|ms|s|MB|KB))(?![A-Za-z0-9_])/g;
  const RISK_PHRASE_RE = /(上线前须确认|上线前|发版提审前|法务审核(?:后的终稿文案)?|超时可能阻塞串行队列|超时阻塞|阻塞串行队列|堵住串行队列(?:后续)?|显式拒绝重复事件|显式拒绝|默认值为\\s*(?:YES|NO)|默认(?:全开|全量开启|NO|开启)|全量开启|误放行|误报|保持关闭|死锁|并发竞争|内存快照回滚|未校验|不可逆|崩溃|泄露|截断|多算一天|严禁(?:放入)?|未完成|超时)/;

  function highlightRichText(rawText, opts) {{
    const text = String(rawText == null ? "" : rawText);
    if (!text) return "";
    const renderAnchors = (seg) => {{
      let out = "";
      let last = 0;
      ANCHOR_TOKEN_RE.lastIndex = 0;
      let m;
      while ((m = ANCHOR_TOKEN_RE.exec(seg)) !== null) {{
        if (m.index > last) out += esc(seg.slice(last, m.index));
        const val = m[1] != null ? m[1] : m[0];
        out += `<code class="inline-anchor">${{esc(val)}}</code>`;
        last = m.index + m[0].length;
      }}
      if (last < seg.length) out += esc(seg.slice(last));
      return out;
    }};
    if (!opts || !opts.highlightRisk) return renderAnchors(text);
    const re = new RegExp(RISK_PHRASE_RE.source, "g");
    let out = "";
    let last = 0;
    let m;
    while ((m = re.exec(text)) !== null) {{
      if (m.index > last) out += renderAnchors(text.slice(last, m.index));
      out += `<span class="hl-risk">${{esc(m[0])}}</span>`;
      last = m.index + m[0].length;
    }}
    if (last < text.length) out += renderAnchors(text.slice(last));
    return out;
  }}

  function getRoundDeltaSets() {{
    const delta = SESSION.round_delta || {{}};
    return {{
      changed: new Set(Array.isArray(delta.changed_files) ? delta.changed_files : []),
      stale: new Set(Array.isArray(delta.stale_reviewed) ? delta.stale_reviewed : []),
    }};
  }}

  function formatCompactTime(isoStr) {{
    const m = /T(\\d{{2}}:\\d{{2}})/.exec(String(isoStr || ""));
    return m ? m[1] : "";
  }}

  function toast(msg) {{
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => el.classList.remove("show"), 2400);
  }}

  function fileMap() {{
    const m = new Map();
    for (const f of (SESSION.scan.files || [])) m.set(f.id, f);
    return m;
  }}

  function fileNote(f) {{
    const map = (SESSION.brief && SESSION.brief.files) || {{}};
    return map[f.id] || map[f.path] || null;
  }}

  function fileSpots(f) {{
    const info = fileNote(f);
    return (info && Array.isArray(info.spots)) ? info.spots : [];
  }}

  function isFocusFile(f) {{
    if (f.is_noise) return false;
    const info = fileNote(f);
    return Boolean(info && (info.priority === "focus" || (info.spots && info.spots.length > 0)));
  }}

  function commentsForFile(fileId) {{
    return (SESSION.comments || []).filter(c => c.file_id === fileId);
  }}

  function fileMatchesFilters(f) {{
    if (activeRepo !== "all" && f.repo !== activeRepo) return false;
    if (searchQuery) {{
      const q = searchQuery.toLowerCase();
      if (!f.id.toLowerCase().includes(q) && !f.path.toLowerCase().includes(q)) return false;
    }}
    const reviewed = Boolean((SESSION.reviewed_files || {{}})[f.id]);
    const cmts = commentsForFile(f.id);
    if (activeFilter === "focus" && !isFocusFile(f)) return false;
    if (activeFilter === "unreviewed" && reviewed) return false;
    if (activeFilter === "commented" && cmts.length === 0) return false;
    if (activeFilter === "delta" && !getRoundDeltaSets().changed.has(f.id)) return false;
    if (activeSignal !== "all") {{
      const sigs = Array.isArray(f.risk_signals) ? f.risk_signals : [];
      if (!sigs.includes(activeSignal)) return false;
    }}
    return true;
  }}

  // Safe IDE-aligned multi-language syntax tokenizer + character-offset word diff <mark> merger
  const KW_RE = /\\b(?:if|else|elif|for|while|do|switch|case|default|break|continue|return|import|from|export|class|struct|enum|protocol|interface|extension|implements|extends|func|def|async|await|yield|try|catch|except|finally|throw|throws|raise|with|as|in|is|not|and|or|let|var|const|val|mut|pub|fn|package|self|super|this|nil|null|nullptr|None|True|False|true|false|YES|NO|public|private|protected|internal|open|final|static|extern|inline|typedef|sizeof|typeof|NS_ENUM|NS_OPTIONS|NS_ASSUME_NONNULL_BEGIN|NS_ASSUME_NONNULL_END|nullable|nonnull|weak|strong|copy|assign|nonatomic|atomic|readonly|readwrite|property|instancetype|__weak|__strong|__block)\\b|@(?:interface|implementation|protocol|property|synthesize|dynamic|end|class|selector|available|synchronized|autoreleasepool|required|optional|encode|try|catch|finally|throw)\\b/g;
  const TYPE_RE = /\\b(?:void|id|BOOL|NSInteger|NSUInteger|CGFloat|NSTimeInterval|SEL|Class|IMP|dispatch_queue_t|dispatch_semaphore_t|dispatch_once_t|int|float|double|long|short|char|unsigned|signed|size_t|uint8_t|uint16_t|uint32_t|uint64_t|int32_t|int64_t|bool|str|dict|list|tuple|set|bytes|any|number|string|boolean|unknown|never|error|[A-Z]{{2,}}[a-z][A-Za-z0-9_]*|[A-Z][a-z0-9]+(?:[A-Z][A-Za-z0-9]*)+)\\b/g;
  const NUM_RE = /\\b(?:0x[0-9a-fA-F]+|\\d+(?:\\.\\d+)?)\\b/g;
  const PREP_LINE_RE = /^\\s*(#(?:import|include|pragma|define|undef|if|ifdef|ifndef|elif|else|endif)\\b)(.*)$/;
  const FN_CALL_RE = /\\b([a-z_][A-Za-z0-9_]*)\\s*(?=\\(|:)/g;

  function _fillMarks(marks, s, e, cls, override) {{
    for (let i = Math.max(0, s); i < Math.min(marks.length, e); i++) {{
      if (override || !marks[i]) marks[i] = cls;
    }}
  }}

  function tokenizeSyntax(text, lang) {{
    const marks = new Array(text.length).fill("");
    if (!text || lang === "text") return marks;

    if (lang === "xml") {{
      const xmlCmtRe = /<!--.*?-->/g;
      let xm;
      while ((xm = xmlCmtRe.exec(text)) !== null) _fillMarks(marks, xm.index, xm.index + xm[0].length, "scmt", true);
      const xmlStrRe = /"(?:\\\\.|[^"\\\\])*"|'(?:\\\\.|[^'\\\\])*'/g;
      while ((xm = xmlStrRe.exec(text)) !== null) _fillMarks(marks, xm.index, xm.index + xm[0].length, "sstr", false);
      const xmlTagRe = /<\\/?([A-Za-z0-9_:-]+)|\\/?>/g;
      while ((xm = xmlTagRe.exec(text)) !== null) {{
        const start = xm.index + (xm[0].startsWith("</") ? 2 : (xm[0].startsWith("<") ? 1 : 0));
        if (xm[1]) _fillMarks(marks, start, start + xm[1].length, "stag", false);
      }}
      return marks;
    }}

    const isHashComment = lang === "python" || lang === "bash" || lang === "yaml" || lang === "ruby" || lang === "strings";
    if (!isHashComment) {{
      const pm = PREP_LINE_RE.exec(text);
      if (pm) {{
        const dirStart = text.indexOf(pm[1]);
        _fillMarks(marks, dirStart, dirStart + pm[1].length, "sprep", true);
        const angleM = /<[^>]+>/.exec(text.slice(dirStart + pm[1].length));
        if (angleM) {{
          const aStart = dirStart + pm[1].length + angleM.index;
          _fillMarks(marks, aStart, aStart + angleM[0].length, "sstr", true);
        }}
      }}
      if (/^\\s*\\*+(?:\\s|$)/.test(text) && !/^\\s*\\*\\s*=/.test(text)) {{
        _fillMarks(marks, 0, text.length, "scmt", true);
        return marks;
      }}
    }}

    const strOrCmtRe = isHashComment
      ? /(?:@?"(?:\\\\.|[^"\\\\])*"|@?'(?:\\\\.|[^'\\\\])*'|`(?:\\\\.|[^`\\\\])*`)|(#.*)$/g
      : /(?:@?"(?:\\\\.|[^"\\\\])*"|@?'(?:\\\\.|[^'\\\\])*'|`(?:\\\\.|[^`\\\\])*`)|(\\/\\/.*$|\\/\\*[\\s\\S]*?\\*\\/)/g;
    let m;
    while ((m = strOrCmtRe.exec(text)) !== null) {{
      if (m[1] != null) {{
        _fillMarks(marks, m.index, m.index + m[0].length, "scmt", false);
      }} else {{
        _fillMarks(marks, m.index, m.index + m[0].length, "sstr", false);
      }}
    }}

    KW_RE.lastIndex = 0;
    while ((m = KW_RE.exec(text)) !== null) _fillMarks(marks, m.index, m.index + m[0].length, "skw", false);

    TYPE_RE.lastIndex = 0;
    while ((m = TYPE_RE.exec(text)) !== null) _fillMarks(marks, m.index, m.index + m[0].length, "stype", false);

    NUM_RE.lastIndex = 0;
    while ((m = NUM_RE.exec(text)) !== null) _fillMarks(marks, m.index, m.index + m[0].length, "snum", false);

    FN_CALL_RE.lastIndex = 0;
    while ((m = FN_CALL_RE.exec(text)) !== null) _fillMarks(marks, m.index, m.index + m[1].length, "sfn", false);

    return marks;
  }}

  function renderCodeLine(text, spans, lang, lineType) {{
    if (!text) return "";
    const syn = tokenizeSyntax(text, lang);
    const wd = new Array(text.length).fill(false);
    for (const sp of (spans || [])) {{
      const s = Math.max(0, sp[0]), e = Math.min(text.length, sp[1]);
      for (let i = s; i < e; i++) wd[i] = true;
    }}
    const wdCls = lineType === "del" ? "wd-del" : "wd-add";
    let out = "";
    let i = 0;
    while (i < text.length) {{
      const curSyn = syn[i];
      const curWd = wd[i];
      let j = i + 1;
      while (j < text.length && syn[j] === curSyn && wd[j] === curWd) j++;
      let chunk = esc(text.slice(i, j));
      if (curSyn) chunk = `<span class="${{curSyn}}">${{chunk}}</span>`;
      if (curWd) chunk = `<mark class="${{wdCls}}">${{chunk}}</mark>`;
      out += chunk;
      i = j;
    }}
    return out;
  }}

  function buildFlowNodes() {{
    const brief = SESSION.brief || {{}};
    if (Array.isArray(brief.flow) && brief.flow.length > 0) return brief.flow;
    return (SESSION.groups || [])
      .filter(g => !g.is_noise)
      .map((g, idx, arr) => ({{
        id: g.id,
        label: g.title,
        subtitle: (g.summary || "").slice(0, 18),
        group_id: g.id,
        repo: "",
        next: idx + 1 < arr.length ? [arr[idx + 1].id] : [],
      }}));
  }}

  function renderFlowSvg() {{
    const nodes = buildFlowNodes();
    if (!nodes.length) return "";
    const fMap = fileMap();
    const gMap = new Map((SESSION.groups || []).map(g => [g.id, g]));
    const nCnt = nodes.length;
    const totalW = Math.max(820, nCnt * 212);
    const PAD = 12, GAP = 24, TOP_PAD = 18;
    const W = Math.floor((totalW - PAD * 2 - Math.max(0, nCnt - 1) * GAP) / nCnt);
    const H = 82;
    const totalH = TOP_PAD + H + 12;

    const pos = new Map();
    nodes.forEach((n, idx) => {{
      pos.set(n.id, {{ x: PAD + idx * (W + GAP), y: TOP_PAD }});
    }});

    let arrows = "";
    nodes.forEach(n => {{
      const p1 = pos.get(n.id);
      for (const nxt of (n.next || [])) {{
        const p2 = pos.get(nxt);
        if (!p1 || !p2) continue;
        const x1 = p1.x + W, y1 = p1.y + H / 2;
        const x2 = p2.x, y2 = p2.y + H / 2;
        if (x2 > x1) {{
          arrows += `<line x1="${{x1}}" y1="${{y1}}" x2="${{x2 - 4}}" y2="${{y2}}" stroke="var(--line-strong)" stroke-width="2" marker-end="url(#arrow)" />`;
        }} else {{
          const mx = (x1 + x2) / 2;
          arrows += `<path d="M ${{x1}} ${{y1}} C ${{mx}} ${{y1 + 36}}, ${{mx}} ${{y2 + 36}}, ${{x2}} ${{y2}}" fill="none" stroke="var(--line-strong)" stroke-width="1.6" marker-end="url(#arrow)" />`;
        }}
      }}
    }});

    let boxes = "";
    nodes.forEach(n => {{
      const p = pos.get(n.id);
      const grp = gMap.get(n.group_id || n.id);
      const files = grp ? grp.file_ids.map(id => fMap.get(id)).filter(Boolean) : [];
      const add = files.reduce((a, f) => a + f.added, 0);
      const del = files.reduce((a, f) => a + f.deleted, 0);
      const focusFiles = grp && grp.focus_file_count != null ? grp.focus_file_count : files.filter(isFocusFile).length;
      const focusSpots = grp && grp.focus_spot_count != null ? grp.focus_spot_count : files.reduce((a, f) => a + fileSpots(f).length, 0);
      const hasFocus = focusFiles > 0 || focusSpots > 0;
      const label = (n.label || grp?.title || n.id).slice(0, 14);
      const subLine = (n.subtitle || "").slice(0, 18);
      const statLine = grp ? `${{files.length}} 文件 · +${{add}} / -${{del}}` : (n.repo || "");
      const gid = esc(n.group_id || n.id);

      let badge = "";
      if (hasFocus) {{
        const badgeText = focusSpots > 0 ? `★ 重点 · ${{focusSpots}} 处` : `★ 重点 · ${{focusFiles}} 文件`;
        const bw = Math.min(W - 12, Math.max(78, badgeText.length * 9 + 14));
        badge = `
          <rect x="${{p.x + 8}}" y="${{p.y - 10}}" width="${{bw}}" height="19" rx="9" fill="var(--warn-bright)" />
          <text x="${{p.x + 15}}" y="${{p.y + 3}}" font-size="10.5" font-weight="700" fill="#ffffff">${{esc(badgeText)}}</text>`;
      }}

      boxes += `
        <g class="flow-node" data-jump-group="${{gid}}">
          <rect class="node-box" x="${{p.x}}" y="${{p.y}}" width="${{W}}" height="${{H}}" rx="10" fill="var(--surface)" stroke="${{hasFocus ? "var(--warn-bright)" : "var(--line-strong)"}}" stroke-width="${{hasFocus ? "2" : "1.5"}}" />
          ${{badge}}
          <text x="${{p.x + 12}}" y="${{p.y + 27}}" font-size="13" font-weight="700" fill="var(--ink)">${{esc(label)}}</text>
          <text x="${{p.x + 12}}" y="${{p.y + 47}}" font-size="11.5" fill="var(--ink-2)">${{esc(subLine || statLine)}}</text>
          <text x="${{p.x + 12}}" y="${{p.y + 68}}" font-size="10.5" fill="var(--muted)">${{esc(statLine)}}</text>
        </g>`;
    }});

    const repoCnt = (SESSION.scan.repos || []).length;
    const repoMeta = repoCnt > 1 ? `<span style="color:var(--muted);font-weight:600;">${{repoCnt}} 仓</span>` : "";
    const svgHtml = flowOpen
      ? `<svg width="${{totalW}}" height="${{totalH}}" viewBox="0 0 ${{totalW}} ${{totalH}}" preserveAspectRatio="xMidYMid meet" style="display:block;width:100%;max-width:${{totalW}}px;height:auto;margin:0 auto;">
          <defs>
            <marker id="arrow" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--muted)" />
            </marker>
          </defs>
          ${{arrows}}
          ${{boxes}}
        </svg>`
      : "";
    return `
      <div class="flow-wrap">
        <div class="flow-title ${{flowOpen ? "is-open" : ""}}">
          <span>模块链路与重点分布</span>
          <span style="display:flex;align-items:center;gap:8px;">
            ${{repoMeta}}
            <button class="btn sm" id="btnToggleFlow">${{flowOpen ? "收起" : "展开"}}</button>
          </span>
        </div>
        ${{svgHtml}}
      </div>`;
  }}

  function applySidebarCollapsed() {{
    const shell = document.getElementById("shellWrap");
    const btn = document.getElementById("btnToggleSidebar");
    if (shell) shell.classList.toggle("sidebar-collapsed", sidebarCollapsed);
    if (btn) {{
      btn.setAttribute("aria-expanded", sidebarCollapsed ? "false" : "true");
      btn.classList.toggle("active", !sidebarCollapsed);
      btn.title = sidebarCollapsed ? "展开左侧目录 (b)" : "收起左侧目录 (b)";
    }}
  }}

  function syncViewModeBtn() {{
    const btn = document.getElementById("btnViewMode");
    if (!btn) return;
    const curTab = resolveActiveTab();
    btn.textContent = viewMode === "sbs" ? "并排 Diff" : "单栏 Diff";
    btn.style.display = (curTab === "diff" || curTab === "focus" || curTab === "all") ? "inline-flex" : "none";
  }}

  function renderHeader() {{
    const brief = SESSION.brief || {{}};
    const title = brief.title || `${{SESSION.workspace_name}} · Code Review`;
    const titleEl = document.getElementById("hdrTitle");
    titleEl.textContent = title;
    titleEl.title = title;

    const dot = document.getElementById("modeDot");
    if (dot) {{
      dot.className = "mode-dot " + (apiLive ? "is-live" : "is-offline");
      dot.title = apiLive
        ? "实时同步模式：批注实时写入独立 annotations.json"
        : "离线画板模式：评论与已审状态实时存本机浏览器，关终端也能慢慢看";
    }}

    const tm = formatCompactTime(SESSION.updated_at);
    const roundEl = document.getElementById("hdrRound");
    roundEl.textContent = `第 ${{SESSION.round || 1}} 版${{tm ? ` · ${{tm}}` : ""}}`;
    roundEl.title = SESSION.updated_at ? `更新于 ${{SESSION.updated_at}}` : "";

    const core = (SESSION.scan.files || []).filter(f => !f.is_noise);
    const revMap = SESSION.reviewed_files || {{}};
    const doneCnt = core.filter(f => revMap[f.id]).length;
    const pct = core.length ? Math.round((doneCnt / core.length) * 100) : 0;
    document.getElementById("progressFill").style.width = `${{pct}}%`;
    document.getElementById("progressText").textContent = `${{doneCnt}}/${{core.length}}`;

    const cmts = SESSION.comments || [];
    const openCnt = cmts.filter(c => c.status === "open").length;
    const fixedCnt = cmts.filter(c => c.status === "fixed").length;
    const resolvedCnt = cmts.filter(c => c.status === "resolved").length;
    const setPill = (id, label, cnt) => {{
      const el = document.getElementById(id);
      if (!el) return;
      el.textContent = `${{label}} ${{cnt}}`;
      el.style.display = cnt > 0 ? "inline-flex" : "none";
    }};
    setPill("cntOpen", "待处理", openCnt);
    setPill("cntFixed", "待确认", fixedCnt);
    setPill("cntResolved", "已解决", resolvedCnt);

    applySidebarCollapsed();
    syncViewModeBtn();
    document.getElementById("btnRefresh").style.display = apiLive ? "inline-flex" : "none";

    const unresolvedCnt = cmts.filter(c => c.status !== "resolved").length;
    const copyBtn = document.getElementById("btnCopyComments");
    if (copyBtn) {{
      copyBtn.textContent = unresolvedCnt > 0 ? `复制评论 (${{unresolvedCnt}})` : "复制评论";
      copyBtn.classList.toggle("primary", unresolvedCnt > 0);
    }}
  }}

  function updateSidebarActive(fileId) {{
    if (!fileId || activeScrollFileId === fileId) return;
    activeScrollFileId = fileId;
    document.querySelectorAll(".tree-file.is-active").forEach(el => el.classList.remove("is-active"));
    document.querySelectorAll(".tree-group-title.is-active-group").forEach(el => el.classList.remove("is-active-group"));
    const target = document.querySelector(`.tree-file[data-jump-file="${{CSS.escape(fileId)}}"]`);
    if (target) {{
      target.classList.add("is-active");
      const grpTitle = target.closest(".tree-group")?.querySelector(".tree-group-title");
      if (grpTitle) grpTitle.classList.add("is-active-group");
      target.scrollIntoView({{ block: "nearest" }});
    }}
  }}

  function setupScrollSpy() {{
    if (spyObserver) {{
      spyObserver.disconnect();
      spyObserver = null;
    }}
    const cards = Array.from(document.querySelectorAll(".file-card[data-file-id]"));
    if (!cards.length) return;
    if (!activeScrollFileId || !cards.some(c => c.dataset.fileId === activeScrollFileId)) {{
      updateSidebarActive(cards[0].dataset.fileId);
    }} else {{
      const prev = activeScrollFileId;
      activeScrollFileId = "";
      updateSidebarActive(prev);
    }}

    if (typeof IntersectionObserver !== "undefined") {{
      const visible = new Map();
      spyObserver = new IntersectionObserver((entries) => {{
        if (Date.now() < spyPausedUntil) return;
        for (const ent of entries) {{
          const fid = ent.target.dataset.fileId;
          if (ent.isIntersecting) visible.set(fid, ent.boundingClientRect.top);
          else visible.delete(fid);
        }}
        if (visible.size > 0) {{
          let bestId = "";
          let bestDist = Infinity;
          for (const [fid, top] of visible.entries()) {{
            const dist = Math.abs(top - 88);
            if (dist < bestDist) {{ bestDist = dist; bestId = fid; }}
          }}
          if (bestId) updateSidebarActive(bestId);
        }}
      }}, {{ rootMargin: "-84px 0px -58% 0px", threshold: [0, 0.1, 0.5] }});
      cards.forEach(c => spyObserver.observe(c));
    }}
  }}

  let scrollTicking = false;
  window.addEventListener("scroll", () => {{
    if (scrollTicking || Date.now() < spyPausedUntil) return;
    scrollTicking = true;
    requestAnimationFrame(() => {{
      scrollTicking = false;
      if (Date.now() < spyPausedUntil) return;
      const cards = Array.from(document.querySelectorAll(".file-card[data-file-id]"));
      if (!cards.length) return;
      let bestId = cards[0].dataset.fileId;
      let bestDist = Infinity;
      for (const c of cards) {{
        const dist = Math.abs(c.getBoundingClientRect().top - 92);
        if (dist < bestDist) {{ bestDist = dist; bestId = c.dataset.fileId; }}
      }}
      if (bestId) updateSidebarActive(bestId);
    }});
  }}, {{ passive: true }});

  function renderSidebar() {{
    const allFiles = SESSION.scan.files || [];
    const revMap = SESSION.reviewed_files || {{}};
    const deltaSets = getRoundDeltaSets();
    const focusTotal = allFiles.filter(isFocusFile).length;
    const unrevTotal = allFiles.filter(f => !f.is_noise && !revMap[f.id]).length;
    const cmtTotal = allFiles.filter(f => commentsForFile(f.id).length > 0).length;
    const deltaTotal = deltaSets.changed.size;
    const filterChips = [
      {{ id: "all", label: "全部" }},
      {{ id: "focus", label: focusTotal ? `★ 重点 ${{focusTotal}}` : "★ 重点" }},
      {{ id: "unreviewed", label: `未审 ${{unrevTotal}}` }},
      {{ id: "commented", label: cmtTotal ? `有评论 ${{cmtTotal}}` : "有评论" }},
    ];
    if (deltaTotal > 0) filterChips.push({{ id: "delta", label: `↻ 本轮变动 ${{deltaTotal}}` }});
    const filterRow = document.getElementById("filterChips");
    if (filterRow) {{
      filterRow.innerHTML = filterChips.map(ch =>
        `<button class="chip ${{activeFilter === ch.id ? "active" : ""}}" data-filter="${{ch.id}}">${{esc(ch.label)}}</button>`
      ).join("");
    }}

    const repos = SESSION.scan.repos || [];
    const repoBox = document.getElementById("repoChips");
    if (repos.length > 1) {{
      repoBox.style.display = "flex";
      repoBox.innerHTML = [`<button class="chip ${{activeRepo === "all" ? "active" : ""}}" data-repo="all">全仓</button>`]
        .concat(repos.map(r => `<button class="chip ${{activeRepo === r.name ? "active" : ""}}" data-repo="${{esc(r.name)}}">${{esc(r.name)}}</button>`))
        .join("");
    }} else {{
      repoBox.style.display = "none";
    }}

    const fMap = fileMap();
    const missingSet = new Set(SESSION.coverage.missing_files || []);
    const nameCounts = new Map();
    for (const sf of allFiles) {{
      const b = sf.path.split("/").pop();
      nameCounts.set(b, (nameCounts.get(b) || 0) + 1);
    }}
    let htmlStr = "";

    for (const g of (SESSION.groups || [])) {{
      const files = g.file_ids.map(id => fMap.get(id)).filter(Boolean).filter(fileMatchesFilters);
      if (!files.length) continue;
      htmlStr += `<div class="tree-group"><div class="tree-group-title"><span>${{g.is_noise ? "⚙ " : ""}}${{esc(g.title)}}</span><span>${{files.length}}</span></div>`;
      for (const f of files) {{
        const stCode = f.status === "deleted" ? "D" : (f.status === "renamed" ? "R" : (f.status === "added" || f.status === "untracked" ? "N" : "M"));
        const cCnt = commentsForFile(f.id).filter(c => c.status !== "resolved").length;
        const isRev = Boolean(revMap[f.id]);
        const focus = isFocusFile(f);
        const spotCnt = fileSpots(f).length;
        const isStale = deltaSets.stale.has(f.id);
        const isDelta = deltaSets.changed.has(f.id);
        const parts = f.path.split("/");
        const baseName = parts[parts.length - 1];
        const rawParent = parts.length >= 2 ? parts[parts.length - 2] : f.repo;
        const parentName = rawParent.endsWith(".lproj") ? (rawParent.slice(0, -6) || rawParent) : rawParent;
        const name = (nameCounts.get(baseName) || 0) > 1 ? `${{parentName}}/${{baseName}}` : baseName;
        const plusIdx = name.indexOf("+");
        const dotIdx = name.lastIndexOf(".");
        const suffixStart = (plusIdx > 2 && (name.length - plusIdx) <= 18)
          ? plusIdx
          : (dotIdx > 0 && (name.length - dotIdx) <= 12 ? dotIdx : -1);
        const nameStem = suffixStart > 0 ? name.slice(0, suffixStart) : name;
        const nameExt = suffixStart > 0 ? name.slice(suffixStart) : "";
        htmlStr += `
          <a class="tree-file ${{isRev ? "reviewed" : ""}} ${{activeScrollFileId === f.id ? "is-active" : ""}}" href="#file-${{encodeURIComponent(f.id)}}" data-jump-file="${{esc(f.id)}}">
            <span class="tree-file-left">
              <span class="st-dot st-${{stCode}}">${{stCode}}</span>
              <span class="tree-name" title="${{esc(f.id)}} · 点击跳看源码 Diff"><span class="tree-name-stem">${{esc(nameStem)}}</span>${{nameExt ? `<span class="tree-name-ext">${{esc(nameExt)}}</span>` : ""}}</span>
            </span>
            <span class="tree-meta">
              ${{isStale ? '<span class="stale-dot" title="已审文件在本轮有新改动，需重审">重审</span>' : (isDelta ? '<span class="delta-dot" title="本轮有改动">改</span>' : '')}}
              ${{focus ? `<span class="focus-star" title="重点审阅">★${{spotCnt > 0 ? spotCnt : ""}}</span>` : ""}}
              ${{missingSet.has(f.id) ? '<span class="miss-dot" title="AI 未说明理由"></span>' : ''}}
              ${{cCnt > 0 ? `<span class="cmt-dot">${{cCnt}}</span>` : ''}}
              <span>${{isRev ? "✓" : `+${{f.added}}`}}</span>
            </span>
          </a>`;
      }}
      htmlStr += `</div>`;
    }}
    document.getElementById("fileTree").innerHTML = htmlStr || `<div style="color:var(--muted);font-size:12px;padding:12px;">无匹配文件</div>`;
  }}

  function renderCommentCard(c) {{
    const st = c.status || "open";
    if (st === "resolved" && !expandedResolved.has(c.id)) {{
      return `
        <div class="cmt-card st-resolved">
          <div class="cmt-meta">
            <span>✓ <strong>已解决</strong> · ${{esc(c.text.slice(0, 60))}}${{c.text.length > 60 ? "…" : ""}}</span>
            <button class="btn sm" data-expand-resolved="${{esc(c.id)}}">展开</button>
          </div>
        </div>`;
    }}
    const sevLabel = c.severity === "must_fix" ? "必须改" : (c.severity === "question" ? "疑问" : "建议改");
    const stLabel = st === "fixed" ? "AI 已改 · 待确认" : (st === "resolved" ? "已解决" : (st === "wontfix" ? "暂不修改" : "待处理"));
    const repliesHtml = (c.replies || []).map(r =>
      `<div class="cmt-reply"><strong>${{r.author === "ai" ? "AI" : "我"}}</strong> · <span style="color:var(--muted);font-size:11px;">${{esc(r.created_at || "")}}</span><div>${{esc(r.text)}}</div></div>`
    ).join("");

    let actBtns = "";
    if (st === "fixed") {{
      actBtns += `<button class="btn ok sm" data-cmt-status="${{esc(c.id)}}:resolved">✓ 确认解决</button>`;
      actBtns += `<button class="btn sm" data-cmt-status="${{esc(c.id)}}:open">↩ 重新打开</button>`;
    }} else if (st === "open") {{
      actBtns += `<button class="btn sm" data-cmt-status="${{esc(c.id)}}:resolved">标为已解决</button>`;
    }} else {{
      actBtns += `<button class="btn sm" data-cmt-status="${{esc(c.id)}}:open">重新打开</button>`;
    }}
    actBtns += `<button class="btn sm" data-cmt-reply-open="${{esc(c.id)}}">追问/回复</button>`;
    actBtns += `<button class="btn sm" data-cmt-del="${{esc(c.id)}}">删除</button>`;
    const locLabel = c.line
      ? (c.end_line && c.end_line > c.line ? `L${{c.line}}–L${{c.end_line}}` : `L${{c.line}}`)
      : "整文件";
    return `
      <div class="cmt-card sev-${{esc(c.severity || "suggest")}} st-${{esc(st)}}">
        <div class="cmt-meta">
          <span><span class="pill ${{st === "fixed" ? "warn" : (st === "resolved" ? "ok" : "accent")}}">${{stLabel}}</span> <strong>${{sevLabel}}</strong> · ${{locLabel}}</span>
          <span>${{esc(c.created_at || "")}}</span>
        </div>
        <div class="cmt-body">${{esc(c.text)}}</div>
        ${{c.snippet ? `<div class="cmt-snippet">${{esc(c.snippet)}}</div>` : ""}}
        ${{repliesHtml ? `<div class="cmt-replies">${{repliesHtml}}</div>` : ""}}
        ${{actBtns ? `<div class="cmt-actions">${{actBtns}}</div>` : ""}}
      </div>`;
  }}

  function renderComposerHtml(key, lineNum, endLineNum) {{
    const rngLabel = lineNum
      ? (endLineNum && endLineNum > lineNum ? `L${{lineNum}}–L${{endLineNum}}` : `L${{lineNum}}`)
      : "文件级评论";
    return `
      <div class="composer" data-comp-key="${{esc(key)}}">
        <textarea placeholder="写下你的疑问、修改建议或要求（Cmd/Ctrl + Enter 提交；Shift+点击另一行可框选多行）..."></textarea>
        <div class="composer-foot">
          <div style="display:flex;gap:6px;align-items:center;">
            <span style="font-size:12px;color:var(--muted);">${{rngLabel}}</span>
            <select class="btn sm comp-sev">
              <option value="suggest">建议改</option>
              <option value="question">疑问</option>
              <option value="must_fix">必须改</option>
            </select>
          </div>
          <div style="display:flex;gap:6px;">
            <button class="btn sm" data-comp-cancel="${{esc(key)}}">取消</button>
            <button class="btn primary sm" data-comp-submit="${{esc(key)}}">提交评论</button>
          </div>
        </div>
      </div>`;
  }}

  function renderLineSlots(fileId, side, lineNum, allComments) {{
    const matched = allComments.filter(c => c.line === lineNum && (c.side || "new") === side);
    const compKey = `${{fileId}}|${{side}}|${{lineNum || 0}}`;
    const hasComp = openComposers.has(compKey);
    if (!matched.length && !hasComp) return "";
    const meta = hasComp ? openComposers.get(compKey) : null;
    const endLineNum = meta && meta.endLine ? meta.endLine : lineNum;
    const inner = matched.map(renderCommentCard).join("") + (hasComp ? renderComposerHtml(compKey, lineNum, endLineNum) : "");
    return `<tr><td colspan="4" class="cmt-slot">${{inner}}</td></tr>`;
  }}

  function renderSpotCardInner(f, sp) {{
    const rng = sp.end_line > sp.start_line ? `L${{sp.start_line}}–L${{sp.end_line}}` : `L${{sp.start_line}}`;
    const compKey = `${{f.id}}|${{sp.side || "new"}}|${{sp.start_line}}`;
    const lines = [];
    if (sp.why) lines.push(`<div class="spot-line"><span class="spot-lbl why">为什么这样写</span><span class="spot-txt">${{highlightRichText(sp.why, {{ highlightRisk: true }})}}</span></div>`);
    if (sp.evidence) lines.push(`<div class="spot-line"><span class="spot-lbl evd">依据</span><span class="spot-txt">${{highlightRichText(sp.evidence)}}</span></div>`);
    if (sp.ask) lines.push(`<div class="spot-ask-box"><span class="spot-lbl ask">需确认</span><span class="spot-ask-txt">${{highlightRichText(sp.ask, {{ highlightRisk: true }})}}</span></div>`);
    return `
      <div class="spot-card">
        <div class="spot-card-head">
          <div class="spot-head-left">
            <span class="spot-badge">★ 重点看这段</span>
            <span class="spot-rng">${{rng}}</span>
            ${{sp.title ? `<span class="spot-title">${{esc(sp.title)}}</span>` : ""}}
          </div>
          <button class="btn sm" data-open-comp="${{esc(compKey)}}" data-snippet="${{esc(sp.title || rng)}}">评论此段</button>
        </div>
        <div class="spot-card-lines">${{lines.join("")}}</div>
      </div>`;
  }}

  function renderSpotCalloutRow(f, sp) {{
    const anchorId = `spot-${{encodeURIComponent(f.id)}}-${{sp.side || "new"}}-${{sp.start_line}}`;
    return `
      <tr class="spot-row" id="${{anchorId}}">
        <td colspan="4" class="spot-cell">${{renderSpotCardInner(f, sp)}}</td>
      </tr>`;
  }}

  function lineSpotState(spots, side, lineNo) {{
    if (!lineNo || !spots.length) return {{ inSpot: false, starts: [], isEnd: false }};
    const starts = spots.filter(sp => (sp.side || "new") === side && sp.start_line === lineNo);
    const inSpot = spots.some(sp => (sp.side || "new") === side && lineNo >= sp.start_line && lineNo <= sp.end_line);
    const isEnd = spots.some(sp => (sp.side || "new") === side && lineNo === sp.end_line);
    return {{ inSpot, starts, isEnd }};
  }}

  function renderUnifiedHunks(f, allComments, renderedSpots) {{
    const spots = fileSpots(f);
    let out = "";
    for (const h of (f.hunks || [])) {{
      out += `<div class="hunk-hdr">${{esc(h.header)}}</div><table class="diff-tbl"><colgroup><col style="width:48px"><col style="width:48px"><col style="width:20px"><col></colgroup>`;
      for (const ln of (h.lines || [])) {{
        const side = ln.type === "del" ? "old" : "new";
        const lineNo = ln.type === "del" ? ln.old : ln.new;
        const st = lineSpotState(spots, side, lineNo);
        for (const sp of st.starts) {{
          renderedSpots.add(sp);
          out += renderSpotCalloutRow(f, sp);
        }}
        const sign = ln.type === "add" ? "+" : (ln.type === "del" ? "-" : " ");
        const plusBtn = lineNo
          ? `<button class="add-cmt-btn" data-open-comp="${{esc(f.id)}}|${{side}}|${{lineNo}}" data-snippet="${{esc(ln.text.slice(0, 140))}}" title="在此行添加评论">+</button>`
          : "";
        const spotCls = (st.inSpot ? (st.starts.length ? " in-spot spot-start" : " in-spot") : "") + (st.isEnd ? " spot-end" : "");
        out += `<tr class="l-${{ln.type}}${{spotCls}}">
          <td class="ln">${{plusBtn}}${{ln.old != null ? ln.old : ""}}</td>
          <td class="ln">${{ln.new != null ? ln.new : ""}}</td>
          <td class="sign">${{sign}}</td>
          <td class="code">${{renderCodeLine(ln.text, ln.spans, f.language, ln.type)}}</td>
        </tr>`;
        if (lineNo) out += renderLineSlots(f.id, side, lineNo, allComments);
      }}
      out += `</table>`;
    }}
    return out;
  }}

  function pairSbsRows(lines) {{
    const rows = [];
    let i = 0;
    while (i < lines.length) {{
      if (lines[i].type === "ctx") {{
        rows.push([lines[i], lines[i]]);
        i++;
      }} else {{
        const dels = [];
        const adds = [];
        while (i < lines.length && lines[i].type === "del") dels.push(lines[i++]);
        while (i < lines.length && lines[i].type === "add") adds.push(lines[i++]);
        const n = Math.max(dels.length, adds.length);
        for (let k = 0; k < n; k++) rows.push([dels[k] || null, adds[k] || null]);
      }}
    }}
    return rows;
  }}

  function renderSbsHunks(f, allComments, renderedSpots) {{
    const spots = fileSpots(f);
    let out = "";
    for (const h of (f.hunks || [])) {{
      out += `<div class="hunk-hdr">${{esc(h.header)}}</div><table class="diff-tbl sbs"><colgroup><col style="width:44px"><col style="width:calc(50% - 44px)"><col style="width:44px"><col style="width:calc(50% - 44px)"></colgroup>`;
      for (const [left, right] of pairSbsRows(h.lines || [])) {{
        const lSt = left && left.type === "del" ? lineSpotState(spots, "old", left.old) : {{ inSpot: false, starts: [], isEnd: false }};
        const rSt = right ? lineSpotState(spots, "new", right.new) : {{ inSpot: false, starts: [], isEnd: false }};
        for (const sp of [...lSt.starts, ...rSt.starts]) {{
          if (!renderedSpots.has(sp)) {{
            renderedSpots.add(sp);
            out += renderSpotCalloutRow(f, sp);
          }}
        }}
        const anyIn = lSt.inSpot || rSt.inSpot;
        const anyStart = lSt.starts.length > 0 || rSt.starts.length > 0;
        const anyEnd = lSt.isEnd || rSt.isEnd;
        const spotCls = (anyIn ? (anyStart ? "in-spot spot-start" : "in-spot") : "") + (anyEnd ? " spot-end" : "");
        const lLnCls = left && left.type === "del" ? "sbs-del-ln" : "";
        const lCodeCls = left && left.type === "del" ? "sbs-del-code" : "sbs-ctx-code";
        const rLnCls = right && right.type === "add" ? "sbs-add-ln" : "";
        const rCodeCls = right && right.type === "add" ? "sbs-add-code" : "sbs-ctx-code";
        out += `<tr class="${{spotCls}}">
          ${{left ? `<td class="ln ${{lLnCls}}">${{left.old ? `<button class="add-cmt-btn" data-open-comp="${{esc(f.id)}}|old|${{left.old}}" data-snippet="${{esc(left.text.slice(0, 140))}}">+</button>` : ""}}${{left.old}}</td><td class="code ${{lCodeCls}}">${{renderCodeLine(left.text, left.spans, f.language, left.type)}}</td>` : `<td class="ln empty"></td><td class="code empty"></td>`}}
          ${{right ? `<td class="ln ${{rLnCls}}">${{right.new ? `<button class="add-cmt-btn" data-open-comp="${{esc(f.id)}}|new|${{right.new}}" data-snippet="${{esc(right.text.slice(0, 140))}}">+</button>` : ""}}${{right.new}}</td><td class="code ${{rCodeCls}}">${{renderCodeLine(right.text, right.spans, f.language, right.type)}}</td>` : `<td class="ln empty"></td><td class="code empty"></td>`}}
        </tr>`;
        if (left && left.type === "del" && left.old) out += renderLineSlots(f.id, "old", left.old, allComments);
        if (right && right.new) out += renderLineSlots(f.id, "new", right.new, allComments);
      }}
      out += `</table>`;
    }}
    return out;
  }}

  function isCodeCollapsed(f, cmts) {{
    if (expandedFiles.has(f.id)) return false;
    if (collapsedFiles.has(f.id)) return true;
    if (isFocusFile(f)) return false;
    if (cmts.some(c => c.status === "open" || c.status === "fixed")) return false;
    if (f.is_noise) return true;
    if ((f.status === "added" || f.status === "untracked") && f.added > 220) return true;
    return false;
  }}

  function isLowWeightFile(f) {{
    if (isFocusFile(f)) return false;
    const p = String((f && f.path) || "").toLowerCase();
    if (p.endsWith(".strings") || p.endsWith(".xcconfig") || p.endsWith(".podspec")) return true;
    if (p.endsWith(".h") && Number(f.added || 0) <= 50) return true;
    return false;
  }}

  const CONFIG_SUFFIX_RE = /\\.(?:plist|strings|xcprivacy|json|ya?ml|podspec|xcconfig|pbxproj|md|txt)$/i;

  function focusFileScore(f) {{
    const isCfg = CONFIG_SUFFIX_RE.test(f.path || "");
    let score = isCfg ? 10 : 100;
    const sigW = {{ concurrency: 35, persistence: 30, permission: 20, flag: 20, bridge: 15, lifecycle: 10 }};
    for (const s of (f.risk_signals || [])) score += (sigW[s] || 5);
    const spots = fileSpots(f);
    score += spots.length * 10;
    if (spots.some(sp => Boolean(sp.ask) || RISK_PHRASE_RE.test(sp.why || ""))) score += 25;
    score += Math.min((f.added || 0) + (f.deleted || 0), 400) / 20;
    return score;
  }}

  function statusBadgeHtml(st) {{
    if (st === "modified") return `<span class="pill warn">更新</span>`;
    if (st === "added" || st === "untracked") return `<span class="pill ok">新增</span>`;
    if (st === "deleted") return `<span class="pill danger">删除</span>`;
    if (st === "renamed") return `<span class="pill accent">重命名</span>`;
    return `<span class="pill">${{esc(st || "更新")}}</span>`;
  }}

  function sliceFocusHunks(f, spots, allComments, padBefore, padAfter) {{
    const origHunks = f.hunks || [];
    if (!spots.length || !origHunks.length) return {{ hunks: origHunks, omittedLines: 0, sliced: false }};
    const openCmts = (allComments || []).filter(c => c.status !== "resolved" && c.line);
    let totalLines = 0;
    let keptLines = 0;
    const result = [];

    for (const h of origHunks) {{
      const lines = h.lines || [];
      totalLines += lines.length;
      const ranges = [];
      for (const sp of spots) {{
        const targetSide = sp.side || "new";
        let minIdx = Infinity, maxIdx = -1;
        for (let i = 0; i < lines.length; i++) {{
          const ln = lines[i];
          const lineNo = targetSide === "old" ? ln.old : (ln.type === "del" ? null : ln.new);
          if (lineNo != null && lineNo >= sp.start_line && lineNo <= sp.end_line) {{
            if (i < minIdx) minIdx = i;
            if (i > maxIdx) maxIdx = i;
          }}
        }}
        if (minIdx <= maxIdx) {{
          ranges.push([Math.max(0, minIdx - padBefore), Math.min(lines.length - 1, maxIdx + padAfter)]);
        }}
      }}
      for (const c of openCmts) {{
        const targetSide = c.side || "new";
        const cEnd = c.end_line || c.line;
        for (let i = 0; i < lines.length; i++) {{
          const ln = lines[i];
          const lineNo = targetSide === "old" ? ln.old : (ln.type === "del" ? null : ln.new);
          if (lineNo != null && lineNo >= c.line && lineNo <= cEnd) {{
            ranges.push([Math.max(0, i - 3), Math.min(lines.length - 1, i + 3)]);
          }}
        }}
      }}
      if (!ranges.length) continue;
      ranges.sort((a, b) => a[0] - b[0]);
      const merged = [];
      for (const r of ranges) {{
        if (!merged.length || r[0] > merged[merged.length - 1][1] + 4) merged.push([r[0], r[1]]);
        else merged[merged.length - 1][1] = Math.max(merged[merged.length - 1][1], r[1]);
      }}
      for (const [s, e] of merged) {{
        const slice = lines.slice(s, e + 1);
        keptLines += slice.length;
        const firstLn = slice.find(l => l.new != null || l.old != null);
        const lastLn = [...slice].reverse().find(l => l.new != null || l.old != null);
        const sNo = firstLn ? (firstLn.new != null ? firstLn.new : firstLn.old) : 1;
        const eNo = lastLn ? (lastLn.new != null ? lastLn.new : lastLn.old) : sNo;
        result.push({{ header: `@@ 聚焦片段 L${{sNo}}–L${{eNo}} @@`, lines: slice }});
      }}
    }}

    const omittedLines = Math.max(0, totalLines - keptLines);
    if (!result.length || omittedLines < 12) {{
      return {{ hunks: origHunks, omittedLines: 0, sliced: false }};
    }}
    return {{ hunks: result, omittedLines, sliced: true }};
  }}

  function renderFileCard(f, opts) {{
    const focusTabMode = Boolean(opts && opts.focusTab);
    const info = fileNote(f);
    const spots = fileSpots(f);
    const focus = isFocusFile(f);
    const isMissing = !f.is_noise && (!info || !info.why);
    const isRev = Boolean((SESSION.reviewed_files || {{}})[f.id]);
    const cmts = commentsForFile(f.id);
    const fileLevelCmts = cmts.filter(c => !c.line);
    const fileCompKey = `${{f.id}}|new|0`;
    const collapsed = focusTabMode ? false : isCodeCollapsed(f, cmts);
    const deltaSets = getRoundDeltaSets();
    const isStale = deltaSets.stale.has(f.id);
    const isDelta = deltaSets.changed.has(f.id);
    const dispPath = (f.repo && f.path.startsWith(f.repo + "/")) ? f.path.slice(f.repo.length + 1) : f.path;

    const riskBadges = (f.risk_tags || []).map(t => `<span class="pill danger">${{esc(t)}}</span>`).join("");
    const focusBadge = focus ? `<span class="pill warn">★ 重点审阅${{spots.length ? ` · ${{spots.length}} 处` : ""}}</span>` : "";
    const deltaBadge = isStale
      ? `<span class="pill warn" title="上次已审后本轮又有新改动">↻ 本轮有变动·需重审</span>`
      : (isDelta ? `<span class="pill accent">本轮改</span>` : "");

    let explainHtml = "";
    if (!f.is_noise) {{
      const whyRow = isMissing
        ? `<div class="explain-row"><span class="explain-tag miss">未说明</span><span style="color:var(--danger);font-weight:600;">AI 未说明本次修改理由</span></div>`
        : `<div class="explain-row"><span class="explain-tag why">为什么改</span><span>${{highlightRichText(info.why)}}</span></div>`;
      const evdText = (info && (info.evidence || info.watch)) || "";
      const showEvd = Boolean(evdText) && !isLowWeightFile(f) && (!info || evdText !== info.why) && !(focusTabMode && spots.length > 0);
      const evdRow = showEvd
        ? `<div class="explain-row"><span class="explain-tag evd">设计依据</span><span>${{highlightRichText(evdText)}}</span></div>` : "";
      const jumpRow = (!focusTabMode && spots.length)
        ? `<div class="spot-jump-row">${{spots.map(sp => {{
            const rng = sp.end_line > sp.start_line ? `L${{sp.start_line}}–${{sp.end_line}}` : `L${{sp.start_line}}`;
            const anchorId = `spot-${{encodeURIComponent(f.id)}}-${{sp.side || "new"}}-${{sp.start_line}}`;
            return `<button class="spot-jump-chip" data-jump-spot="${{esc(f.id)}}|${{esc(anchorId)}}">★ ${{rng}} ${{esc(sp.title || "重点片段")}} →</button>`;
          }}).join("")}}</div>`
        : "";
      explainHtml = `<div class="explain-strip">${{whyRow}}${{evdRow}}${{jumpRow}}</div>`;
    }}

    const fileSlot = (fileLevelCmts.length || openComposers.has(fileCompKey))
      ? `<div class="cmt-slot">${{fileLevelCmts.map(renderCommentCard).join("")}}${{openComposers.has(fileCompKey) ? renderComposerHtml(fileCompKey, 0, 0) : ""}}</div>`
      : "";

    let diffBody = "";
    if (f.is_binary) {{
      diffBody = `<div class="diff-collapsed-bar"><span>二进制文件，已跳过文本 Diff 渲染</span></div>`;
    }} else if (collapsed) {{
      diffBody = `<div class="diff-collapsed-bar">
        <span>${{f.is_noise ? "低信噪比工程配置默认折叠" : `非重点大型新增文件（${{f.added}} 行）默认折叠，可按需展开`}}</span>
        <button class="btn sm" data-toggle-expand="${{esc(f.id)}}">展开源码 (${{f.added + f.deleted}} 行)</button>
      </div>`;
    }} else {{
      const isFocusSliced = focusTabMode && spots.length > 0 && !fullFocusFiles.has(f.id);
      const sliceInfo = isFocusSliced ? sliceFocusHunks(f, spots, cmts, 6, 8) : {{ hunks: f.hunks || [], omittedLines: 0, sliced: false }};
      const fileForDiff = sliceInfo.sliced ? Object.assign({{}}, f, {{ hunks: sliceInfo.hunks }}) : f;
      const renderedSpots = new Set();
      const inner = viewMode === "sbs" ? renderSbsHunks(fileForDiff, cmts, renderedSpots) : renderUnifiedHunks(fileForDiff, cmts, renderedSpots);
      const unanchored = spots.filter(sp => !renderedSpots.has(sp));
      const fallbackSpotTable = unanchored.length
        ? `<div class="spot-fallback">${{unanchored.map(sp => `<div id="spot-${{encodeURIComponent(f.id)}}-${{sp.side || "new"}}-${{sp.start_line}}">${{renderSpotCardInner(f, sp)}}</div>`).join("")}}</div>`
        : "";
      const focusToggleBar = sliceInfo.sliced
        ? `<div class="diff-collapsed-bar"><span>当前聚焦 ${{spots.length}} 处重点片段（已折叠其余 ${{sliceInfo.omittedLines}} 行）</span><button class="btn sm" data-toggle-focus-full="${{esc(f.id)}}">展开此文件完整 Diff</button></div>`
        : ((focusTabMode && fullFocusFiles.has(f.id) && spots.length > 0)
            ? `<div class="diff-collapsed-bar"><span>已展开此文件完整 Diff</span><button class="btn sm" data-toggle-focus-full="${{esc(f.id)}}">收起为仅看重点片段</button></div>`
            : "");
      const truncNote = (!sliceInfo.sliced && f.truncated) ? `<div class="diff-collapsed-bar"><span>单文件展示上限 1200 行，其余内容请查看原文件</span></div>` : "";
      diffBody = `<div class="diff-body">${{fallbackSpotTable}}${{inner || `<div class="diff-collapsed-bar">无文本内容变化</div>`}}${{focusToggleBar}}${{truncNote}}</div>`;
    }}

    return `
      <article class="file-card ${{focus ? "is-focus" : ""}} ${{isMissing ? "missing-why" : ""}}" id="file-${{encodeURIComponent(f.id)}}" data-file-id="${{esc(f.id)}}">
        <div class="file-head">
          <div class="file-head-left">
            ${{focusBadge}}
            ${{deltaBadge}}
            <span class="repo-tag">${{esc(f.repo)}}</span>
            <span class="file-path" title="${{esc(f.id)}}">${{esc(dispPath)}}</span>
            ${{statusBadgeHtml(f.status)}}
            ${{riskBadges}}
            ${{renderSignalPills(f, true)}}
            <span class="stat-add">+${{f.added}}</span>
            <span class="stat-del">-${{f.deleted}}</span>
          </div>
          <div class="file-head-actions">
            <button class="btn sm" data-open-comp="${{esc(fileCompKey)}}" data-snippet="">评论文件</button>
            ${{(!f.is_binary && !focusTabMode) ? `<button class="btn sm" data-toggle-expand="${{esc(f.id)}}">${{collapsed ? "展开" : "折叠"}}</button>` : ""}}
            <button class="review-check ${{isRev ? "done" : ""}}" data-toggle-rev="${{esc(f.id)}}">${{isRev ? "✓ 已审" : "标记已审"}}</button>
          </div>
        </div>
        ${{explainHtml}}
        ${{fileSlot}}
        ${{diffBody}}
      </article>`;
  }}

  function getCallGraphData() {{
    const cg = SESSION.call_graph;
    if (cg && Array.isArray(cg.nodes)) return cg;
    return {{ nodes: [], edges: [], configs: [] }};
  }}

  function getAvailableTabs() {{
    const cg = getCallGraphData();
    const brief = SESSION.brief || {{}};
    const comps = Array.isArray(SESSION.components) ? SESSION.components : [];
    const scan = SESSION.scan || {{}};
    const br = scan.blast_radius || {{}};
    const hasSignals = Object.values(br.signal_counts || {{}}).some(c => Number(c) > 0);
    const hasGraph = cg.nodes.length >= 2 || (Array.isArray(brief.flow) && brief.flow.length > 0);
    const hasComps = comps.length > 0 || hasSignals;
    const allFiles = scan.files || [];
    const focusFiles = allFiles.filter(isFocusFile);
    const totalSpots = focusFiles.reduce((a, f) => a + fileSpots(f).length, 0);
    const coreCount = allFiles.filter(f => !f.is_noise).length;

    const tabs = [];
    if (hasGraph) tabs.push({{ id: "graph", label: "类图调用", count: cg.nodes.length || brief.flow.length }});
    if (hasComps) tabs.push({{ id: "components", label: "类分析", count: comps.length || null }});
    if (focusFiles.length > 0) tabs.push({{ id: "focus", label: "重点", count: totalSpots || focusFiles.length }});
    tabs.push({{ id: "diff", label: "代码 Diff", count: coreCount }});
    tabs.push({{ id: "all", label: "全部平铺", count: null }});
    return tabs;
  }}

  function resolveActiveTab() {{
    const tabs = getAvailableTabs();
    if (activeTab && tabs.some(t => t.id === activeTab)) return activeTab;
    const cg = getCallGraphData();
    activeTab = cg.nodes.length >= 2 ? "graph" : "diff";
    if (!tabs.some(t => t.id === activeTab)) activeTab = "diff";
    return activeTab;
  }}

  function ensureDiffTabVisible(fid) {{
    const cur = resolveActiveTab();
    if (cur === "all") return;
    if (cur === "focus") {{
      const f = fid ? fileMap().get(fid) : null;
      if (f && isFocusFile(f)) return;
    }}
    if (cur !== "diff") activeTab = "diff";
  }}

  function jumpToFileDiff(fid, anchorId) {{
    if (!fid) return;
    const fObj = fileMap().get(fid);
    if (fObj && !fileMatchesFilters(fObj)) {{
      activeFilter = "all";
      activeSignal = "all";
      activeRepo = "all";
      searchQuery = "";
      const searchEl = document.getElementById("fileSearch");
      if (searchEl) searchEl.value = "";
      renderSidebar();
    }}
    ensureDiffTabVisible(fid);
    expandedFiles.add(fid);
    collapsedFiles.delete(fid);
    renderMain();
    if (anchorId) {{
      spyPausedUntil = Date.now() + 700;
      updateSidebarActive(fid);
      const aEl = document.getElementById(anchorId);
      if (aEl) aEl.scrollIntoView({{ behavior: "smooth", block: "center" }});
    }} else {{
      focusFileCard(fid);
    }}
  }}

  function tabIconSvg(id) {{
    if (id === "graph") return `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="3" cy="8" r="2"/><circle cx="13" cy="4" r="2"/><circle cx="13" cy="12" r="2"/><path d="M5 7.2L11 4.6M5 8.8L11 11.4"/></svg>`;
    if (id === "components") return `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="2" y="2.5" width="12" height="11" rx="2"/><path d="M2 6.5h12M6.5 6.5v7"/></svg>`;
    if (id === "focus") return `<svg viewBox="0 0 16 16" fill="currentColor"><path d="M8 1.5l2 4.2 4.6.6-3.3 3.2.8 4.6L8 12l-4.1 2.1.8-4.6L1.4 6.3 6 5.7z"/></svg>`;
    if (id === "diff") return `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M5.5 4.5L2 8l3.5 3.5M10.5 4.5L14 8l-3.5 3.5M9 3L7 13"/></svg>`;
    return `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M2.5 4h11M2.5 8h11M2.5 12h11"/></svg>`;
  }}

  function nodeTone(n) {{
    const isExt = n.exposure === "external";
    const isTouch = n.exposure === "touches_existing";
    const isProto = n.kind === "protocol";
    return {{
      kindLabel: n.kind === "category" ? "分类扩展" : (isProto ? "协议" : (isExt ? "系统 API" : "")),
      expBadge: isTouch
        ? `<span class="pill warn">更新</span>`
        : (isExt ? `<span class="pill">系统 API</span>` : `<span class="pill ok">新增</span>`),
      treeCls: isExt ? "is-sys" : (isProto ? "is-proto" : (isTouch ? "is-ext-touch" : "")),
      accentBar: isTouch ? "var(--warn-bright)" : (isExt ? "var(--muted)" : "var(--ok)"),
    }};
  }}

  function renderInspectorHtml(sel, opts) {{
    const tone = nodeTone(sel);
    const sigHtml = (sel.risk_signals || []).map(s => {{
      const meta = RISK_SIGNAL_META[s] || {{ short: s, label: s }};
      return `<span class="sig-pill sig-${{esc(s)}}">${{esc(meta.label)}}</span>`;
    }}).join("");
    const methodsHtml = (sel.methods || []).length
      ? `<div class="cg-insp-row"><span class="cg-insp-lbl">入口/方法</span><div class="cg-chip-list">${{sel.methods.map(m => `<span class="cg-method-chip">${{esc(m)}}</span>`).join("")}}</div></div>`
      : "";
    const filesHtml = (sel.files || []).length
      ? `<div class="cg-insp-row"><span class="cg-insp-lbl">包含文件</span><div class="cg-chip-list">${{sel.files.map(fid => `<button class="cg-rel-btn" data-jump-diff-file="${{esc(fid)}}">${{esc(fid.split("/").pop())}}</button>`).join("")}}</div></div>`
      : "";
    const hasCompMatch = (SESSION.components || []).some(c => c.node_id === sel.id || c.name === sel.label);

    let relRows = "";
    if (!opts || !opts.omitRelations) {{
      const callersHtml = (sel.callers || []).length
        ? sel.callers.map(c => `<button class="cg-rel-btn" data-select-cg-node="${{esc(c.id)}}">${{esc(c.label)}}<span class="cg-rel-edge">${{esc(c.edge_label)}}</span></button>`).join("")
        : `<span style="color:var(--muted);">最外层入口（无上级调用）</span>`;
      const calleesHtml = (sel.callees || []).length
        ? sel.callees.map(c => `<button class="cg-rel-btn" data-select-cg-node="${{esc(c.id)}}">${{esc(c.label)}}<span class="cg-rel-edge">${{esc(c.edge_label)}}</span></button>`).join("")
        : `<span style="color:var(--muted);">末端边界（无下级调用）</span>`;
      relRows = `
        <div class="cg-insp-row"><span class="cg-insp-lbl">← 被谁调</span><div class="cg-chip-list">${{callersHtml}}</div></div>
        <div class="cg-insp-row"><span class="cg-insp-lbl">→ 调用谁</span><div class="cg-chip-list">${{calleesHtml}}</div></div>`;
    }}

    return `
      <div class="cg-inspector">
        <div class="cg-insp-head">
          <div class="cg-insp-title">
            <span class="cg-insp-name">${{esc(sel.label)}}</span>
            ${{tone.expBadge}}
            ${{tone.kindLabel ? `<span class="pill">${{tone.kindLabel}}</span>` : ""}}
            ${{sel.repo ? `<span class="repo-tag">${{esc(sel.repo)}}</span>` : ""}}
            ${{sigHtml}}
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            ${{hasCompMatch ? `<button class="btn sm" data-jump-comp-row="${{esc(sel.id)}}">在类分析查看</button>` : ""}}
            ${{sel.primary_file_id ? `<button class="btn primary sm" data-jump-diff-file="${{esc(sel.primary_file_id)}}">查看源码 Diff →</button>` : ""}}
          </div>
        </div>
        ${{sel.role ? `<div class="cg-insp-row"><span class="cg-insp-lbl">职责说明</span><div style="flex:1 1 auto;">${{highlightRichText(sel.role)}}</div></div>` : ""}}
        ${{sel.risk ? `<div class="cg-insp-row"><span class="cg-insp-lbl">重点风险</span><div class="risk-callout" style="margin:0;flex:1 1 auto;">${{highlightRichText(sel.risk)}}</div></div>` : ""}}
        ${{sel.failure_mode ? `<div class="cg-insp-row"><span class="cg-insp-lbl">兜底策略</span><div style="flex:1 1 auto;">${{highlightRichText(sel.failure_mode, {{ highlightRisk: !sel.risk }})}}</div></div>` : ""}}
        ${{methodsHtml}}
        ${{relRows}}
        ${{filesHtml}}
      </div>`;
  }}

  function clipDisplayUnits(text, maxUnits) {{
    const s = String(text || "");
    let units = 0;
    let out = "";
    for (const ch of s) {{
      const w = ch.charCodeAt(0) < 128 ? 1 : 2;
      if (units + w > maxUnits) return out.replace(/\\s+$/, "") + "…";
      out += ch;
      units += w;
    }}
    return s;
  }}

  function estimateTextPx(text, fontSize) {{
    const s = String(text || "");
    let w = 0;
    for (const ch of s) {{
      if (ch.charCodeAt(0) < 128) {{
        if (/[ilI1.,:\\/()\\- ]/.test(ch)) w += 0.36;
        else if (/[A-ZMW]/.test(ch)) w += 0.68;
        else w += 0.56;
      }} else {{
        w += 1.02;
      }}
    }}
    return w * fontSize;
  }}

  function clipTextByPx(text, fontSize, maxPx) {{
    const s = String(text || "").trim();
    if (!s || estimateTextPx(s, fontSize) <= maxPx) return s;
    const ellipsisW = estimateTextPx("…", fontSize);
    let out = "";
    let used = 0;
    for (const ch of s) {{
      const cw = estimateTextPx(ch, fontSize);
      if (used + cw + ellipsisW > maxPx) {{
        return (out.replace(/\\s+$/, "") || out) + "…";
      }}
      out += ch;
      used += cw;
    }}
    return s;
  }}

  function wrapClassName(name, maxFirstLine) {{
    const str = String(name || "");
    if (str.length <= maxFirstLine) return [str];
    const plusIdx = str.indexOf("+");
    if (plusIdx > 0 && plusIdx <= maxFirstLine && str.length - plusIdx <= 28) {{
      return [str.slice(0, plusIdx), str.slice(plusIdx)];
    }}
    let splitAt = -1;
    for (let i = Math.min(maxFirstLine, str.length - 1); i >= 6; i--) {{
      if (/[a-z0-9]/.test(str[i - 1]) && /[A-Z]/.test(str[i])) {{
        splitAt = i;
        break;
      }}
    }}
    if (splitAt > 0) {{
      const l1 = str.slice(0, splitAt);
      let l2 = str.slice(splitAt);
      if (l2.length > 28) l2 = l2.slice(0, 27) + "…";
      return [l1, l2];
    }}
    return [str.slice(0, maxFirstLine), str.slice(maxFirstLine, maxFirstLine + 26) + (str.length > maxFirstLine + 26 ? "…" : "")];
  }}

  function renderLayeredSvg(nodes, edges, selectedId) {{
    const layerOrder = ["entry", "service", "adapter", "external"];
    const layerTitle = {{
      entry: "① 入口与接入",
      service: "② 核心调度与配置",
      adapter: "③ 适配与存储",
      external: "④ 系统 API",
    }};
    const cols = layerOrder
      .map(layer => ({{ layer, title: layerTitle[layer], items: nodes.filter(n => n.layer === layer) }}))
      .filter(col => col.items.length > 0);
    if (!cols.length) return "";

    const PAD_X = 16, RIGHT_PAD = 24, TOP_PAD = 46, BOTTOM_PAD = 22;
    const COL_GAP = cols.length <= 2 ? 140 : (cols.length === 3 ? 120 : 108);
    const NODE_H = 82, ROW_GAP = 32;
    const maxLabelTextPx = Math.max(68, COL_GAP - 32);
    const colWidths = cols.map(col => {{
      if (col.layer === "external" && col.items.length <= 2 && col.items.every(n => (n.label || n.id).length <= 16)) {{
        return 160;
      }}
      return 284;
    }});
    const colX = [];
    let curX = PAD_X;
    for (let i = 0; i < cols.length; i++) {{
      colX.push(curX);
      curX += colWidths[i] + (i + 1 < cols.length ? COL_GAP : 0);
    }}
    const totalW = curX + RIGHT_PAD;
    const maxRows = Math.max(...cols.map(c => c.items.length));
    const totalH = TOP_PAD + maxRows * NODE_H + Math.max(0, maxRows - 1) * ROW_GAP + BOTTOM_PAD;

    const pos = new Map();
    let lanesSvg = "";
    cols.forEach((col, cIdx) => {{
      const x = colX[cIdx];
      const cw = colWidths[cIdx];
      lanesSvg += `
        <rect class="cg-lane" x="${{x - 8}}" y="8" width="${{cw + 16}}" height="${{totalH - 14}}" rx="12" />
        <text x="${{x + 4}}" y="28" font-size="11.5" font-weight="700" fill="var(--ink-2)">${{esc(col.title)}}</text>`;
      col.items.forEach((n, rIdx) => {{
        const y = TOP_PAD + rIdx * (NODE_H + ROW_GAP);
        pos.set(n.id, {{ x, y, w: cw, col: cIdx, row: rIdx }});
      }});
    }});

    // 同侧端口统一按对端纵坐标聚合排序，防止入边与出边交叉
    const sidePorts = new Map();
    function addSidePort(nodeId, side, item) {{
      const key = `${{nodeId}}:${{side}}`;
      if (!sidePorts.has(key)) sidePorts.set(key, []);
      sidePorts.get(key).push(item);
    }}
    for (const e of edges) {{
      const p1 = pos.get(e.from), p2 = pos.get(e.to);
      if (!p1 || !p2 || p1.col === p2.col) continue;
      const goRight = p1.col < p2.col;
      addSidePort(e.from, goRight ? "R" : "L", {{ edge: e, otherY: p2.y, isOut: true }});
      addSidePort(e.to, goRight ? "L" : "R", {{ edge: e, otherY: p1.y, isOut: false }});
    }}
    sidePorts.forEach(list => list.sort((a, b) => a.otherY - b.otherY || (a.isOut ? 1 : 0) - (b.isOut ? 1 : 0)));

    function portOffset(nodeId, side, edge) {{
      const list = sidePorts.get(`${{nodeId}}:${{side}}`);
      if (!list || list.length <= 1) return 0;
      const idx = list.findIndex(it => it.edge === edge);
      if (idx < 0) return 0;
      const step = Math.min(10, 44 / list.length);
      return (idx - (list.length - 1) / 2) * step;
    }}

    const edgeItems = [];
    for (const e of edges) {{
      const p1 = pos.get(e.from);
      const p2 = pos.get(e.to);
      if (!p1 || !p2) continue;
      const isSelEdge = e.from === selectedId || e.to === selectedId;
      const isContract = e.kind === "contract";
      const isDashed = e.kind === "protocol" || e.kind === "extends";
      let pathD = "";
      let mx = 0, my = 0;
      if (p1.col === p2.col && p2.row === p1.row + 1) {{
        const x1 = p1.x + p1.w / 2, y1 = p1.y + NODE_H;
        const x2 = p2.x + p2.w / 2, y2 = p2.y - 2;
        pathD = `M ${{x1}} ${{y1}} L ${{x2}} ${{y2}}`;
        mx = x1;
        my = (y1 + y2) / 2;
      }} else if (p1.col === p2.col && p1.row === p2.row + 1) {{
        const x1 = p1.x + p1.w / 2 - 14, y1 = p1.y;
        const x2 = p2.x + p2.w / 2 - 14, y2 = p2.y + NODE_H + 2;
        pathD = `M ${{x1}} ${{y1}} L ${{x2}} ${{y2}}`;
        mx = x1 - 12;
        my = (y1 + y2) / 2;
      }} else if (p1.col === p2.col) {{
        const goLeft = p1.col > 0;
        const arc = 22 + Math.abs(p1.row - p2.row) * 8;
        if (goLeft) {{
          const x1 = p1.x, y1 = p1.y + NODE_H - 16;
          const x2 = p2.x, y2 = p2.y + 18;
          pathD = `M ${{x1}} ${{y1}} C ${{x1 - arc}} ${{y1}}, ${{x2 - arc}} ${{y2}}, ${{x2}} ${{y2}}`;
          mx = x1 - arc * 0.78;
          my = (y1 + y2) / 2;
        }} else {{
          const x1 = p1.x + p1.w, y1 = p1.y + NODE_H / 2;
          const x2 = p2.x + p2.w, y2 = p2.y + NODE_H / 2;
          pathD = `M ${{x1}} ${{y1}} C ${{x1 + arc}} ${{y1}}, ${{x2 + arc}} ${{y2}}, ${{x2}} ${{y2}}`;
          mx = x1 + arc * 0.72;
          my = (y1 + y2) / 2;
        }}
      }} else {{
        const goRight = p1.col < p2.col;
        const fromSide = goRight ? "R" : "L";
        const toSide = goRight ? "L" : "R";
        const x1 = goRight ? p1.x + p1.w : p1.x;
        const x2 = goRight ? p2.x : p2.x + p2.w;
        const y1 = p1.y + NODE_H / 2 + portOffset(e.from, fromSide, e);
        const y2 = p2.y + NODE_H / 2 + portOffset(e.to, toSide, e);
        const dx = Math.max(34, Math.abs(x2 - x1) * 0.44);
        const cx1 = goRight ? x1 + dx : x1 - dx;
        const cx2 = goRight ? x2 - dx : x2 + dx;
        pathD = `M ${{x1}} ${{y1}} C ${{cx1}} ${{y1}}, ${{cx2}} ${{y2}}, ${{x2}} ${{y2}}`;
        let t = 0.5;
        if (Math.abs(p2.col - p1.col) > 1) {{
          const targetX = goRight ? (p2.x - COL_GAP / 2) : (p2.x + p2.w + COL_GAP / 2);
          let lo = 0, hi = 1;
          for (let step = 0; step < 10; step++) {{
            const mid = (lo + hi) / 2;
            const mm = 1 - mid;
            const bx = mm*mm*mm*x1 + 3*mm*mm*mid*cx1 + 3*mm*mid*mid*cx2 + mid*mid*mid*x2;
            if (goRight ? (bx < targetX) : (bx > targetX)) lo = mid;
            else hi = mid;
          }}
          t = (lo + hi) / 2;
        }}
        const mt = 1 - t;
        mx = mt*mt*mt*x1 + 3*mt*mt*t*cx1 + 3*mt*t*t*cx2 + t*t*t*x2;
        my = mt*mt*mt*y1 + 3*mt*mt*t*y1 + 3*mt*t*t*y2 + t*t*t*y2;
      }}
      const lblText = e.label ? clipTextByPx(e.label, 9.5, maxLabelTextPx) : "";
      const lblW = lblText ? Math.ceil(estimateTextPx(lblText, 9.5) + 14) : 0;
      edgeItems.push({{ e, pathD, mx, my, lblText, lblW, isSelEdge, isContract, isDashed }});
    }}

    // 边标签防碰撞与边界保护：夹紧画布并错开重叠标签
    const labeled = edgeItems.filter(it => it.lblText).sort((a, b) => a.my - b.my || a.mx - b.mx);
    for (let i = 0; i < labeled.length; i++) {{
      const cur = labeled[i];
      const halfW = cur.lblW / 2;
      cur.mx = Math.max(halfW + 4, Math.min(totalW - halfW - 4, cur.mx));
      cur.my = Math.max(16, Math.min(totalH - 14, cur.my));
      for (let j = 0; j < i; j++) {{
        const prev = labeled[j];
        if (Math.abs(cur.mx - prev.mx) < (cur.lblW + prev.lblW) / 2 + 6 && cur.my - prev.my < 21) {{
          cur.my = prev.my + 21;
        }}
      }}
      if (cur.my > totalH - 12) cur.my = totalH - 12;
    }}

    const renderEdgeItem = (it) => {{
      const {{ e, pathD, isSelEdge, isContract, isDashed }} = it;
      const stroke = isSelEdge ? "var(--accent)" : (isDashed ? "var(--accent-border)" : "var(--line-strong)");
      const sw = isSelEdge ? "2.1" : "1.4";
      const dashAttr = isDashed ? ' stroke-dasharray="5 3"' : "";
      const marker = (isSelEdge || isDashed) ? "url(#cg-arrow-accent)" : "url(#cg-arrow)";
      const edgeStateCls = isSelEdge ? "cg-sel-edge" : (isContract ? "cg-quiet cg-contract" : "cg-quiet");
      return `<g class="cg-edge ${{edgeStateCls}}" data-from="${{esc(e.from)}}" data-to="${{esc(e.to)}}"><path d="${{pathD}}" fill="none" stroke="${{stroke}}" stroke-width="${{sw}}"${{dashAttr}} marker-end="${{marker}}" /></g>`;
    }};
    const renderEdgeLabel = (it) => {{
      if (!it.lblText) return "";
      const {{ e, mx, my, lblText, lblW, isSelEdge, isContract }} = it;
      const edgeStateCls = isSelEdge ? "cg-sel-edge" : (isContract ? "cg-quiet cg-contract" : "cg-quiet");
      return `<g class="cg-edge-lbl ${{edgeStateCls}}" data-from="${{esc(e.from)}}" data-to="${{esc(e.to)}}"><rect x="${{mx - lblW / 2}}" y="${{my - 9}}" width="${{lblW}}" height="18" rx="4.5" fill="var(--surface)" stroke="var(--accent-border)" stroke-width="0.9" /><text x="${{mx}}" y="${{my + 3.2}}" text-anchor="middle" font-size="9.5" font-weight="700" fill="var(--accent)">${{esc(lblText)}}</text></g>`;
    }};
    const edgesSvg = edgeItems.filter(it => !it.isSelEdge).map(renderEdgeItem).join("")
      + edgeItems.filter(it => it.isSelEdge).map(renderEdgeItem).join("");
    const edgeLabelsSvg = edgeItems.filter(it => !it.isSelEdge).map(renderEdgeLabel).join("")
      + edgeItems.filter(it => it.isSelEdge).map(renderEdgeLabel).join("");

    let nodesSvg = "";
    for (const n of nodes) {{
      const p = pos.get(n.id);
      if (!p) continue;
      const isSel = n.id === selectedId;
      const tone = nodeTone(n);
      const isProto = n.kind === "protocol";
      const isExt = n.exposure === "external";
      const strokeColor = isSel ? "var(--accent)" : (isProto ? "var(--accent-border)" : "var(--line-strong)");
      const dashAttr = (isProto || isExt) ? ' stroke-dasharray="5 3"' : "";
      const cw = p.w;
      const maxFirst = cw < 200 ? 18 : (n.spot_count > 0 ? 22 : 28);
      const nameLines = wrapClassName(n.label || n.id, maxFirst);
      const subUnits = cw < 200 ? 22 : 40;
      const sub = clipDisplayUnits(n.subtitle || "", subUnits);
      const meta = isExt
        ? "系统 API"
        : `${{n.repo || ""}}${{n.repo ? " · " : ""}}+${{n.added || 0}}/-${{n.deleted || 0}}`;
      const spotTag = n.spot_count > 0
        ? `<rect x="${{p.x + cw - 44}}" y="${{p.y + 8}}" width="36" height="16" rx="8" fill="var(--warn-soft)" stroke="var(--warn-border)" /><text x="${{p.x + cw - 26}}" y="${{p.y + 19.5}}" text-anchor="middle" font-size="10" font-weight="700" fill="var(--warn)" pointer-events="none">★${{n.spot_count}}</text>`
        : "";
      const titleSvg = nameLines.length >= 2
        ? `<text x="${{p.x + 12}}" y="${{p.y + 21}}" font-size="12" font-weight="700" fill="var(--ink)" font-family="var(--mono)" pointer-events="none">${{esc(nameLines[0])}}</text><text x="${{p.x + 12}}" y="${{p.y + 36}}" font-size="12" font-weight="700" fill="var(--ink)" font-family="var(--mono)" pointer-events="none">${{esc(nameLines[1])}}</text>`
        : `<text x="${{p.x + 12}}" y="${{p.y + 25}}" font-size="12" font-weight="700" fill="var(--ink)" font-family="var(--mono)" pointer-events="none">${{esc(nameLines[0])}}</text>`;
      const subY = nameLines.length >= 2 ? p.y + 54 : p.y + 47;
      const metaY = nameLines.length >= 2 ? p.y + 71 : p.y + 66;
      nodesSvg += `
        <g class="cg-node ${{isSel ? "is-selected" : ""}}" data-cg-node="${{esc(n.id)}}">
          <title>${{esc(n.label)}}</title>
          <rect class="cg-box" x="${{p.x}}" y="${{p.y}}" width="${{cw}}" height="${{NODE_H}}" rx="9" fill="${{isExt ? "var(--surface-2)" : "var(--surface)"}}" stroke="${{strokeColor}}" stroke-width="${{isSel ? "2.2" : "1.4"}}"${{dashAttr}} />
          <rect x="${{p.x}}" y="${{p.y + 7}}" width="4" height="${{NODE_H - 14}}" rx="2" fill="${{tone.accentBar}}" pointer-events="none" />
          ${{spotTag}}
          ${{titleSvg}}
          <text x="${{p.x + 12}}" y="${{subY}}" font-size="11" fill="var(--ink-2)" pointer-events="none">${{esc(sub)}}</text>
          <text x="${{p.x + 12}}" y="${{metaY}}" font-size="10" fill="var(--muted)" pointer-events="none">${{esc(meta)}}</text>
        </g>`;
    }}

    const minSvgW = Math.min(totalW, Math.max(520, Math.round(totalW * 0.78)));
    return `<div class="cg-svg-wrap">
      <svg id="cgSvg" width="${{totalW}}" height="${{totalH}}" viewBox="0 0 ${{totalW}} ${{totalH}}" preserveAspectRatio="xMidYMid meet" style="display:block;width:100%;max-width:${{totalW}}px;min-width:${{minSvgW}}px;height:auto;margin:0 auto;">
        <defs>
          <marker id="cg-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--muted)" />
          </marker>
          <marker id="cg-arrow-accent" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--accent)" />
          </marker>
        </defs>
        ${{lanesSvg}}
        ${{edgesSvg}}
        ${{nodesSvg}}
        ${{edgeLabelsSvg}}
      </svg>
    </div>`;
  }}

  const BOILERPLATE_METHODS = new Set(["shared", "sharedInstance", "default", "center", "clean", "init", "initWithStore", "initWithFrame", "initWithCoder", "dealloc", "new"]);
  function pickBusinessMethod(methods) {{
    const list = Array.isArray(methods) ? methods : [];
    return list.find(m => !BOILERPLATE_METHODS.has(String(m || "").replace(/^[+-]\\s*/, "").split(":")[0].split("(")[0].trim())) || "";
  }}

  function renderCallTreeView(nodes, edges, entryIds, selectedId) {{
    const byId = new Map(nodes.map(n => [n.id, n]));
    const adj = new Map(nodes.map(n => [n.id, []]));
    const prio = {{ extends: 0, call: 1, protocol: 2, contract: 3 }};
    for (const e of edges) {{
      if (byId.has(e.from) && byId.has(e.to)) {{
        adj.get(e.from).push(e);
      }}
    }}
    function reachable(startId, targetId, seen) {{
      if (seen.has(startId)) return false;
      seen.add(startId);
      for (const e of (adj.get(startId) || [])) {{
        if (e.to === targetId || reachable(e.to, targetId, seen)) return true;
      }}
      return false;
    }}
    adj.forEach((list) => {{
      list.sort((a, b) => (prio[a.kind] ?? 9) - (prio[b.kind] ?? 9));
    }});

    const roots = (Array.isArray(entryIds) && entryIds.length ? entryIds : [nodes[0].id]).filter(id => byId.has(id));
    if (!roots.length && nodes.length) roots.push(nodes[0].id);

    function sortChildren(nid, rawCh) {{
      return rawCh.slice().sort((a, b) => {{
        const aViaB = reachable(b.to, a.to, new Set([nid]));
        const bViaA = reachable(a.to, b.to, new Set([nid]));
        if (aViaB && !bViaA) return 1;
        if (bViaA && !aViaB) return -1;
        return (prio[a.kind] ?? 9) - (prio[b.kind] ?? 9);
      }});
    }}

    function renderNodeCard(n, edgeLabel) {{
      const tone = nodeTone(n);
      const isSel = n.id === selectedId;
      const m0 = pickBusinessMethod(n.methods);
      const roleClean = String(n.role || n.subtitle || "").replace(/`([^`\\n]+)`/g, "$1").split(/[，。；]/)[0].trim();
      let roleShort = "";
      if (n.exposure === "external") {{
        roleShort = n.subtitle || "";
      }} else if (roleClean && roleClean !== m0 && !roleClean.startsWith("系统 API")) {{
        roleShort = roleClean.slice(0, 56) + (roleClean.length > 56 ? "…" : "");
      }}
      return `
        <div class="cg-tree-node ${{tone.treeCls}} ${{isSel ? "is-selected" : ""}}" data-cg-node="${{esc(n.id)}}">
          <div class="cg-tree-left">
            ${{edgeLabel ? `<span class="cg-edge-pill">${{esc(edgeLabel)}}</span>` : `<span class="cg-edge-pill">入口起点</span>`}}
            ${{tone.expBadge}}
            <span class="cg-tree-name">${{esc(n.label)}}</span>
            ${{m0 ? `<span class="cg-method-chip">${{esc(m0)}}</span>` : ""}}
            ${{roleShort ? `<span class="cg-tree-sub">${{esc(roleShort)}}</span>` : ""}}
          </div>
          <div style="display:flex;align-items:center;gap:6px;flex:0 0 auto;">
            ${{n.spot_count > 0 ? `<span class="pill warn">★${{n.spot_count}}</span>` : ""}}
            ${{n.risk ? `<span class="pill warn" title="${{esc(n.risk)}}">⚠ 风险</span>` : ""}}
            ${{n.primary_file_id ? `<button class="btn sm" data-jump-diff-file="${{esc(n.primary_file_id)}}">源码</button>` : ""}}
          </div>
        </div>`;
    }}

    function renderChildrenBlock(children, pathStack, expandedInRoot) {{
      if (!children.length || pathStack.size >= 8) return "";
      let freshHtml = "";
      const reused = [];
      for (const ch of children) {{
        if (expandedInRoot.has(ch.to) && !pathStack.has(ch.to)) {{
          reused.push(ch);
        }} else {{
          freshHtml += renderSubtree(ch.to, ch.label, pathStack, expandedInRoot);
        }}
      }}
      let reuseHtml = "";
      if (reused.length) {{
        const btns = reused.map(ch => {{
          const target = byId.get(ch.to);
          const lbl = target ? target.label : ch.to;
          return `<button class="cg-tree-ref" data-select-cg-node="${{esc(ch.to)}}" title="已在上方链路展开，点击查看详情">↗ ${{esc(lbl)}}</button>`;
        }}).join("");
        reuseHtml = `<div class="cg-tree-branch"><div class="cg-tree-reuse"><span class="cg-tree-reuse-lbl">↳ 复用已展开节点：</span>${{btns}}</div></div>`;
      }}
      return `<div class="cg-tree-children">${{freshHtml}}${{reuseHtml}}</div>`;
    }}

    function renderSubtree(nid, edgeLabel, pathStack, expandedInRoot) {{
      const n = byId.get(nid);
      if (!n) return "";
      if (pathStack.has(nid)) {{
        return `<div class="cg-tree-branch"><button class="cg-tree-ref" data-select-cg-node="${{esc(nid)}}">↻ ${{esc(n.label)}}（循环引用）</button></div>`;
      }}
      if (expandedInRoot.has(nid)) {{
        return `<div class="cg-tree-branch"><button class="cg-tree-ref" data-select-cg-node="${{esc(nid)}}">↗ ${{esc(n.label)}}</button></div>`;
      }}
      expandedInRoot.add(nid);
      pathStack.add(nid);
      const children = sortChildren(nid, adj.get(nid) || []);
      const childHtml = renderChildrenBlock(children, pathStack, expandedInRoot);
      pathStack.delete(nid);
      return `<div class="cg-tree-branch">${{renderNodeCard(n, edgeLabel)}}${{childHtml}}</div>`;
    }}

    return `<div class="cg-tree">${{roots.map(rid => {{
      const rNode = byId.get(rid);
      const expanded = new Set([rid]);
      const stack = new Set([rid]);
      const children = sortChildren(rid, adj.get(rid) || []);
      const chHtml = renderChildrenBlock(children, stack, expanded);
      return `<div class="cg-tree-root">${{renderNodeCard(rNode, "")}}${{chHtml}}</div>`;
    }}).join("")}}</div>`;
  }}

  function renderCallGraphCard(isAllTab) {{
    const cg = getCallGraphData();
    const nodes = cg.nodes || [];
    if (!nodes.length) {{
      const fallback = renderFlowSvg();
      return fallback ? `<section class="card">${{fallback}}</section>` : "";
    }}
    const edges = cg.edges || [];
    const configs = cg.configs || [];

    if (!selectedGraphNodeId || !nodes.some(n => n.id === selectedGraphNodeId)) {{
      const entryWithEdge = nodes.find(n => n.layer === "entry" && (n.callees || []).length > 0);
      const focusNode = nodes.find(n => (n.spot_count || 0) > 0);
      selectedGraphNodeId = (entryWithEdge || focusNode || nodes[0]).id;
    }}
    const sel = nodes.find(n => n.id === selectedGraphNodeId) || nodes[0];
    const showGraph = isAllTab ? flowOpen : true;

    let bodyHtml = "";
    if (showGraph) {{
      if (graphViewMode === "tree") {{
        bodyHtml = renderCallTreeView(nodes, edges, cg.entry_ids || [], selectedGraphNodeId) + renderInspectorHtml(sel, {{}});
      }} else {{
        bodyHtml = renderLayeredSvg(nodes, edges, selectedGraphNodeId) + renderInspectorHtml(sel, {{}});
      }}
    }} else {{
      bodyHtml = renderInspectorHtml(sel, {{}});
    }}

    const configsHtml = configs.length
      ? `<div class="cg-configs">
          <span style="font-weight:700;color:var(--muted);">配套配置与声明 (${{configs.length}})：</span>
          ${{configs.map(cfg => `<button class="cg-rel-btn" data-jump-diff-file="${{esc(cfg.file_id)}}" title="${{esc(cfg.file_id)}}">${{cfg.spot_count ? `★ ` : ""}}${{esc(cfg.name)}} <span class="cg-rel-edge">+${{cfg.added}}</span></button>`).join("")}}
        </div>`
      : "";

    const modeSwitchHtml = `
      <div class="cg-mode-switch" role="tablist" aria-label="类图表现模式">
        <button class="cg-mode-btn ${{graphViewMode === "layered" ? "active" : ""}}" data-cg-mode="layered">全貌泳道图</button>
        <button class="cg-mode-btn ${{graphViewMode === "tree" ? "active" : ""}}" data-cg-mode="tree">入口调用树</button>
      </div>`;

    return `
      <section class="card cg-card">
        <div class="cg-head">
          <div class="cg-head-left">
            <h2 class="cg-title">入口与类调用关系</h2>
            <span class="pill accent">${{nodes.length}} 类 · ${{edges.length}} 调用</span>
          </div>
          <div class="cg-head-right">
            ${{modeSwitchHtml}}
            ${{isAllTab ? `<button class="btn sm" id="btnToggleFlow">${{flowOpen ? "收起类图" : "展开类图"}}</button>` : ""}}
          </div>
        </div>
        <div class="cg-legend">
          <span class="cg-leg-item"><span class="cg-swatch ext"></span>更新</span>
          <span class="cg-leg-item"><span class="cg-swatch new"></span>新增</span>
          <span class="cg-leg-item"><span class="cg-swatch proto"></span>协议</span>
          <span class="cg-leg-item"><span class="cg-swatch sys"></span>系统 API</span>
          <span style="margin-left:auto;">${{graphViewMode === "layered" ? "点选或悬停节点仅亮当前调用链" : "从入口按调用顺序逐级展开"}}</span>
        </div>
        ${{bodyHtml}}
        ${{configsHtml}}
      </section>`;
  }}

  function renderComponentsCard(isAllTab) {{
    const comps = Array.isArray(SESSION.components) ? SESSION.components : [];
    const scan = SESSION.scan || {{}};
    const br = scan.blast_radius || {{}};
    const deletedCnt = Number(br.deleted_core != null ? br.deleted_core : (scan.files || []).filter(f => !f.is_noise && f.status === "deleted").length);
    const modCnt = br.deleted_core != null ? Number(br.modified_core || 0) : Math.max(0, Number(br.modified_core || 0) - deletedCnt);
    const addCnt = Number(br.added_core || 0);
    const sigCounts = br.signal_counts || {{}};
    const sigEntries = Object.entries(sigCounts).filter(([, cnt]) => cnt > 0);
    if (!comps.length && !sigEntries.length) return "";

    const radarChips = sigEntries.length
      ? `
        <div class="radar-bar">
          <span class="radar-label" title="统计包含对应信号的核心文件数">按文件风险筛选</span>
          <button class="chip ${{activeSignal === "all" ? "active" : ""}}" data-signal="all">全部</button>
          ${{sigEntries.map(([sig, cnt]) => {{
            const meta = RISK_SIGNAL_META[sig] || {{ label: sig }};
            return `<button class="chip ${{activeSignal === sig ? "active" : ""}}" data-signal="${{esc(sig)}}" title="含「${{esc(meta.label)}}」信号的文件数（${{cnt}} 文件）">${{esc(meta.label)}} · ${{cnt}}</button>`;
          }}).join("")}}
        </div>`
      : "";

    const rowsHtml = comps.map(c => {{
      const expPill = c.exposure === "touches_existing"
        ? `<span class="pill warn">更新</span>`
        : `<span class="pill ok">新增</span>`;
      const focusPill = c.spot_count > 0 ? `<span class="pill warn">★ ${{c.spot_count}} 处</span>` : "";
      const repoLabel = (c.repos || []).join("/");
      const sigHtml = (c.risk_signals || []).map(s => {{
        const meta = RISK_SIGNAL_META[s] || {{ short: s, label: s }};
        return `<span class="sig-pill sig-${{esc(s)}}" title="${{esc(meta.label)}}">${{esc(meta.short)}}</span>`;
      }}).join("") || `<span style="color:var(--muted);font-size:11px;">无静态信号</span>`;
      const sigMatch = activeSignal !== "all" && (c.risk_signals || []).includes(activeSignal);
      const compHi = highlightCompNodeId && (c.node_id === highlightCompNodeId || c.name === highlightCompNodeId);
      const riskBlock = c.risk
        ? `<div class="risk-callout"><span class="risk-badge">风险</span>${{highlightRichText(c.risk, {{ highlightRisk: true }})}}</div>`
        : "";
      const failHtml = c.failure_mode
        ? `<div>${{highlightRichText(c.failure_mode, {{ highlightRisk: !c.risk }})}}</div>`
        : (c.risk ? "" : `<div>按常规调用链校验，无额外状态风险</div>`);
      const callers = Array.isArray(c.callers) ? c.callers : [];
      const callees = Array.isArray(c.callees) ? c.callees : [];
      const relParts = [];
      if (callers.length) relParts.push(`<div class="comp-rel-grp"><span class="comp-rel-dir">← 上游</span>${{callers.slice(0, 3).map(x => `<button class="cg-rel-btn" data-jump-graph-node="${{esc(x.id)}}">${{esc(x.label)}}</button>`).join("")}}${{callers.length > 3 ? ` +${{callers.length - 3}}` : ""}}</div>`);
      if (callees.length) relParts.push(`<div class="comp-rel-grp"><span class="comp-rel-dir">→ 下游</span>${{callees.slice(0, 3).map(x => `<button class="cg-rel-btn" data-jump-graph-node="${{esc(x.id)}}">${{esc(x.label)}}</button>`).join("")}}${{callees.length > 3 ? ` +${{callees.length - 3}}` : ""}}</div>`);
      const relHtml = relParts.length ? `<div class="comp-rel-row">${{relParts.join("")}}</div>` : "";
      const graphJumpBtn = c.node_id
        ? `<button class="btn sm" data-jump-graph-node="${{esc(c.node_id)}}" title="在类图调用中查看上下游">类图定位</button>`
        : "";
      return `
        <tr class="comp-row ${{sigMatch ? "is-signal-match" : ""}} ${{compHi ? "is-comp-highlight" : ""}}" data-jump-component="${{esc(c.primary_file_id || "")}}" title="点击跳转并展开 ${{esc(c.primary_file_id || c.name)}}">
          <td>
            <div class="comp-name">${{formatIdentifierWbr(c.name)}}</div>
            <div class="comp-meta">
              ${{expPill}}
              ${{focusPill}}
              <span>${{esc(repoLabel)}} · ${{c.file_count}} 文件 · +${{c.added}}</span>
              ${{graphJumpBtn}}
            </div>
          </td>
          <td><div>${{highlightRichText(c.role || "（暂未填写职责说明）")}}</div>${{relHtml}}</td>
          <td>${{riskBlock}}${{failHtml}}</td>
          <td>
            <div class="sig-list">${{sigHtml}}</div>
          </td>
        </tr>`;
    }}).join("");

    const showBody = isAllTab ? compOverviewOpen : true;
    const bodyHtml = showBody
      ? `
        ${{radarChips}}
        ${{comps.length ? `
          <div class="comp-table-wrap">
            <table class="comp-table">
              <colgroup>
                <col style="width:27%" />
                <col style="width:29%" />
                <col style="width:30%" />
                <col style="width:14%" />
              </colgroup>
              <thead>
                <tr>
                  <th>类 / 组件</th>
                  <th>核心职责</th>
                  <th>风险与兜底</th>
                  <th>风险标签</th>
                </tr>
              </thead>
              <tbody>${{rowsHtml}}</tbody>
            </table>
          </div>` : ""}}`
      : "";

    return `
      <section class="card comp-card">
        <div class="comp-head">
          <div class="comp-head-left">
            <h2 class="comp-title">核心类总览</h2>
            ${{comps.length ? `<span class="pill accent">${{comps.length}} 个类/组件</span>` : ""}}
            <span class="pill warn" title="修改已有代码的文件数">更新 ${{modCnt}} 文件</span>
            <span class="pill ok" title="新创建的核心文件数">新增 ${{addCnt}} 文件</span>
            ${{deletedCnt > 0 ? `<span class="pill danger" title="删除的核心文件数">删除 ${{deletedCnt}} 文件</span>` : ""}}
          </div>
          <div class="comp-head-right">
            ${{isAllTab ? `<button class="btn sm" id="btnToggleComponents">${{compOverviewOpen ? "收起总览" : "展开总览"}}</button>` : ""}}
          </div>
        </div>
        ${{bodyHtml}}
      </section>`;
  }}

  function renderVerificationStrip(rawVer, verSt) {{
    const txt = String(rawVer || "尚未运行编译与单测").trim();
    const stripCls = verSt === "passed" ? "ver-ok" : (verSt === "failed" ? "ver-danger" : "ver-warn");
    const doneM = /(?:已完成|已通过)[:：]([\\s\\S]*?)(?=(?:[。；;\\s]*(?:未完成|尚未)))/.exec(txt);
    const todoM = /(未完成[:：]?|尚未)([\\s\\S]*)/.exec(txt);
    if (doneM && todoM) {{
      const doneBody = doneM[1].replace(/^[：:\\s]+|[。；;\\s]+$/g, "");
      const todoPrefix = todoM[1].startsWith("未完成") ? "" : todoM[1];
      const todoBody = (todoPrefix + todoM[2]).replace(/^[：:\\s]+/, "");
      return {{
        shortBadge: verSt === "passed" ? "✓ 验证通过" : (verSt === "failed" ? "✕ 验证失败" : "⚠ 部分验证"),
        stripHtml: `<div class="ver-strip ${{stripCls}}">
          <div class="ver-row"><span class="ver-tag done">已完成</span><span class="ver-row-txt">${{highlightRichText(doneBody)}}</span></div>
          <div class="ver-row"><span class="ver-tag todo">未完成</span><span class="ver-row-txt">${{highlightRichText(todoBody, {{ highlightRisk: true }})}}</span></div>
        </div>`,
      }};
    }}
    const tagCls = verSt === "passed" ? "done" : (verSt === "failed" ? "fail" : "todo");
    const tagLabel = verSt === "passed" ? "已验证" : (verSt === "failed" ? "验证失败" : "待验证");
    return {{
      shortBadge: verSt === "passed" ? "✓ 验证通过" : (verSt === "failed" ? "✕ 验证失败" : "⚠ 待验证"),
      stripHtml: `<div class="ver-strip ${{stripCls}}"><div class="ver-row"><span class="ver-tag ${{tagCls}}">${{tagLabel}}</span><span class="ver-row-txt">${{highlightRichText(txt, {{ highlightRisk: verSt !== "passed" }})}}</span></div></div>`,
    }};
  }}

  function renderMain() {{
    const brief = SESSION.brief || {{}};
    const cov = SESSION.coverage || {{}};
    const scan = SESSION.scan || {{}};
    const fMap = fileMap();

    const verSt = brief.verification_status || "unverified";
    const verCls = verSt === "passed" ? "ok" : (verSt === "failed" ? "danger" : "warn");
    const rawVer = brief.verification || "尚未运行编译与单测";
    const verView = renderVerificationStrip(rawVer, verSt);

    const deltaSets = getRoundDeltaSets();
    const deltaCnt = deltaSets.changed.size;
    const deltaChip = deltaCnt > 0
      ? `<button class="pill delta" data-filter-jump="delta" title="只看本轮新改动的 ${{deltaCnt}} 个文件">↻ 本轮变动 ${{deltaCnt}}</button>`
      : "";
    const baseChip = scan.base && scan.base !== "HEAD+worktree"
      ? `<span class="pill">基线 ${{esc(scan.base)}}</span>`
      : "";
    const statBadge = `<span class="pill stat-pill" title="工作区 ${{esc(SESSION.workspace_name)}} · ${{(scan.repos || []).length}} 仓 · 核心 ${{scan.core_file_count}} / 配置 ${{scan.noise_file_count}}"><span class="stat-add">+${{scan.added}}</span><span class="stat-del">-${{scan.deleted}}</span></span>`;

    const tradeoffs = (brief.tradeoffs || []).map(t => {{
      if (t && typeof t === "object") {{
        const lbl = t.label ? `<span class="tradeoff-tag">${{esc(t.label)}}</span>` : "";
        return `<div class="tradeoff-item">${{lbl}}${{highlightRichText(t.detail || "", {{ highlightRisk: true }})}}</div>`;
      }}
      return `<div class="tradeoff-item">${{highlightRichText(t, {{ highlightRisk: true }})}}</div>`;
    }}).join("");

    const briefCard = `
      <section class="card brief-card">
        <div class="brief-head">
          <div>
            <h1 class="brief-title">${{esc(brief.title || `${{SESSION.workspace_name}} 变更评审`)}}</h1>
            <p class="brief-goal">${{highlightRichText(brief.goal || "AI 尚未填写一句话改动目标")}}</p>
          </div>
          <div class="brief-badges">
            ${{statBadge}}
            ${{baseChip}}
            <span class="pill ${{verCls}}" title="${{esc(rawVer)}}">${{esc(verView.shortBadge)}}</span>
            ${{deltaChip}}
          </div>
        </div>
        ${{verView.stripHtml}}
        ${{tradeoffs ? `<div class="tradeoff-strip">${{tradeoffs}}</div>` : ""}}
      </section>`;

    const tabs = getAvailableTabs();
    const curTab = resolveActiveTab();
    const isAllTab = curTab === "all";
    const leftTabs = tabs.filter(t => t.id !== "all");
    const allTab = tabs.find(t => t.id === "all");
    const tabsBar = `
      <nav class="workspace-tabs" aria-label="评审视图切换">
        <div class="tab-list">
          ${{leftTabs.map((t, idx) => `<button class="tab-btn ${{curTab === t.id ? "active" : ""}}" data-tab="${{t.id}}">${{tabIconSvg(t.id)}}<span>${{esc(t.label)}}</span>${{t.count != null ? `<span class="tab-cnt">${{t.count}}</span>` : ""}}<span class="tab-kbd">${{idx + 1}}</span></button>`).join("")}}
        </div>
        ${{allTab ? `<button class="tab-btn ${{curTab === "all" ? "active" : ""}}" data-tab="all" title="按传统上下顺序一次性展开全部模块">${{tabIconSvg("all")}}<span>全部平铺</span><span class="tab-kbd">${{tabs.length}}</span></button>` : ""}}
      </nav>`;

    const callGraphCard = (curTab === "graph" || isAllTab) ? renderCallGraphCard(isAllTab) : "";
    const componentsCard = (curTab === "components" || isAllTab) ? renderComponentsCard(isAllTab) : "";

    const signalFilterBanner = activeSignal !== "all"
      ? `<div class="active-filter-bar"><span>当前按风险信号过滤：${{esc((RISK_SIGNAL_META[activeSignal] || {{ label: activeSignal }}).label)}}</span><button class="btn sm" data-signal="all">清除信号筛选</button></div>`
      : "";

    const missing = cov.missing_files || [];
    const hygiene = scan.hygiene_warnings || [];
    let alertHtml = "";
    if (missing.length || hygiene.length) {{
      const items = [];
      if (missing.length) {{
        items.push(`<li><strong>${{missing.length}} 个核心文件缺少作者说明：</strong>${{missing.slice(0, 5).map(id => esc(id)).join("、")}}</li>`);
      }}
      for (const w of hygiene.slice(0, 6)) items.push(`<li>${{esc(w)}}</li>`);
      alertHtml = `<div class="alert-banner"><strong>阻断级拦截提醒</strong><ul style="margin:6px 0 0;padding-left:18px;">${{items.join("")}}</ul></div>`;
    }}

    const revMap = SESSION.reviewed_files || {{}};
    let focusQueueHtml = "";
    let focusCardsHtml = "";
    if (curTab === "focus") {{
      const focusSortedFiles = (scan.files || [])
        .filter(isFocusFile)
        .slice()
        .sort((a, b) => (focusFileScore(b) - focusFileScore(a)) || ((b.added - a.added)) || a.id.localeCompare(b.id));
      const focusChips = [];
      for (const f of focusSortedFiles) {{
        const spots = fileSpots(f);
        if (spots.length) {{
          for (const sp of spots) {{
            const rng = sp.end_line > sp.start_line ? `L${{sp.start_line}}–${{sp.end_line}}` : `L${{sp.start_line}}`;
            const anchorId = `spot-${{encodeURIComponent(f.id)}}-${{sp.side || "new"}}-${{sp.start_line}}`;
            focusChips.push(`<button class="spot-jump-chip" data-jump-spot="${{esc(f.id)}}|${{esc(anchorId)}}">★ ${{esc(f.path.split("/").pop())}} · ${{rng}} ${{esc(sp.title || "重点")}}</button>`);
          }}
        }} else {{
          focusChips.push(`<button class="spot-jump-chip" data-jump-diff-file="${{esc(f.id)}}">★ ${{esc(f.path.split("/").pop())}}</button>`);
        }}
      }}
      if (focusChips.length) {{
        focusQueueHtml = `<div class="focus-queue-bar"><div style="font-size:12px;font-weight:700;color:var(--warn);">重点片段速跳（按风险优先级排序）</div><div class="spot-jump-row">${{focusChips.join("")}}</div></div>`;
      }}
      focusCardsHtml = focusSortedFiles.map(f => renderFileCard(f, {{ focusTab: true }})).join("");
    }}

    let groupsHtml = "";
    if (curTab === "diff" || isAllTab) {{
      for (const g of (SESSION.groups || [])) {{
        const files = g.file_ids
          .map(id => fMap.get(id))
          .filter(Boolean)
          .filter(fileMatchesFilters);
        if (!files.length) continue;
        const gAdd = files.reduce((a, f) => a + f.added, 0);
        const gDel = files.reduce((a, f) => a + f.deleted, 0);
        const gFocusCnt = files.filter(isFocusFile).length;
        const allGroupRev = files.every(f => Boolean(revMap[f.id]));
        const groupRevBtn = !g.is_noise
          ? `<button class="review-check ${{allGroupRev ? "done" : ""}}" data-group-rev="${{esc(g.id)}}" title="批量标记本组可见文件已审/未审">${{allGroupRev ? "✓ 整组已审" : "整组已审"}}</button>`
          : "";
        groupsHtml += `
          <section class="group-section" id="group-${{esc(g.id)}}">
            <div class="group-header">
              <div>
                <div>
                  <span class="group-num">${{String(g.index || 1).padStart(2, "0")}}</span>
                  <span class="group-title">${{esc(g.title)}}</span>
                  ${{gFocusCnt ? `<span class="pill warn" style="margin-left:8px;">★ 含 ${{gFocusCnt}} 个重点文件</span>` : ""}}
                </div>
                ${{g.summary ? `<div class="group-summary">${{esc(g.summary)}}</div>` : ""}}
              </div>
              <div style="display:flex;gap:8px;align-items:center;">
                <span class="pill">${{files.length}} 文件</span>
                <span class="stat-add">+${{gAdd}}</span>
                <span class="stat-del">-${{gDel}}</span>
                ${{groupRevBtn}}
              </div>
            </div>
            ${{files.map(f => renderFileCard(f)).join("")}}
          </section>`;
      }}
    }}

    let tabBody = "";
    if (curTab === "graph") {{
      tabBody = callGraphCard;
    }} else if (curTab === "components") {{
      tabBody = componentsCard + signalFilterBanner;
    }} else if (curTab === "focus") {{
      tabBody = focusQueueHtml + (focusCardsHtml || `<div class="card">当前没有标为重点的文件。</div>`);
    }} else if (curTab === "diff") {{
      tabBody = signalFilterBanner + alertHtml + (groupsHtml || `<div class="card">当前筛选条件下无文件。</div>`);
    }} else {{
      tabBody = callGraphCard + componentsCard + signalFilterBanner + alertHtml + (groupsHtml || `<div class="card">当前筛选条件下无文件。</div>`);
    }}

    document.getElementById("mainArea").innerHTML = briefCard + tabsBar + tabBody;
    syncViewModeBtn();
    setupScrollSpy();
  }}

  function renderAll() {{
    renderHeader();
    renderSidebar();
    renderMain();
  }}

  async function apiJson(url, opts) {{
    const resp = await fetch(url, opts);
    if (!resp.ok) {{
      const err = new Error(`HTTP ${{resp.status}}`);
      err.isHttp = true;
      throw err;
    }}
    return resp.json();
  }}

  function closeMoreMenu() {{
    const menu = document.getElementById("moreMenu");
    const btn = document.getElementById("btnMoreMenu");
    if (menu) menu.classList.remove("open");
    if (btn) btn.setAttribute("aria-expanded", "false");
  }}

  function focusFileCard(fid) {{
    if (!fid) return;
    document.querySelectorAll(".file-card.kbd-focus").forEach(el => el.classList.remove("kbd-focus"));
    spyPausedUntil = Date.now() + 700;
    updateSidebarActive(fid);
    const el = document.getElementById(`file-${{encodeURIComponent(fid)}}`);
    if (el) {{
      el.classList.add("kbd-focus");
      el.scrollIntoView({{ behavior: "smooth", block: "start" }});
    }}
  }}

  async function setFileReviewed(fid, next) {{
    SESSION.reviewed_files = SESSION.reviewed_files || {{}};
    SESSION.reviewed_files[fid] = Boolean(next);
    saveLocalAnnotations();
    renderHeader();
    renderSidebar();
    renderMain();
    if (apiLive) {{
      try {{
        await apiJson("/api/reviewed", {{
          method: "PATCH",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{ file_id: fid, reviewed: Boolean(next) }}),
        }});
      }} catch (err) {{
        if (!err.isHttp) degradeToOffline();
        else toast("保存已审状态失败: " + err.message);
      }}
    }}
  }}

  async function setGroupReviewed(fids, next) {{
    if (!fids.length) return;
    SESSION.reviewed_files = SESSION.reviewed_files || {{}};
    for (const fid of fids) SESSION.reviewed_files[fid] = Boolean(next);
    saveLocalAnnotations();
    renderHeader();
    renderSidebar();
    renderMain();
    if (apiLive) {{
      try {{
        await apiJson("/api/reviewed", {{
          method: "PATCH",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{ file_ids: fids, reviewed: Boolean(next) }}),
        }});
      }} catch (err) {{
        if (!err.isHttp) degradeToOffline();
        else toast("保存整组状态失败: " + err.message);
      }}
    }}
  }}

  // Event delegation
  document.addEventListener("click", async (e) => {{
    if (e.target.closest("#btnMoreMenu")) {{
      e.stopPropagation();
      const menu = document.getElementById("moreMenu");
      const btn = document.getElementById("btnMoreMenu");
      if (menu) {{
        const open = menu.classList.toggle("open");
        if (btn) btn.setAttribute("aria-expanded", open ? "true" : "false");
      }}
      return;
    }}
    if (!e.target.closest("#moreMenu")) closeMoreMenu();
    else if (e.target.closest(".menu-item")) closeMoreMenu();

    if (e.target.closest("#btnImportAnn")) {{
      const inp = document.getElementById("annFileInput");
      if (inp) {{ inp.value = ""; inp.click(); }}
      return;
    }}

    if (e.target.closest("#btnToggleSidebar")) {{
      sidebarCollapsed = !sidebarCollapsed;
      localStorage.setItem("cr_sidebar_collapsed", sidebarCollapsed ? "1" : "0");
      applySidebarCollapsed();
      return;
    }}

    if (e.target.closest("#btnToggleFlow")) {{
      flowOpen = !flowOpen;
      localStorage.setItem("cr_flow_open", flowOpen ? "1" : "0");
      renderMain();
      return;
    }}

    const toggleFocusFull = e.target.closest("[data-toggle-focus-full]");
    if (toggleFocusFull) {{
      const fid = toggleFocusFull.dataset.toggleFocusFull;
      if (fid) {{
        if (fullFocusFiles.has(fid)) fullFocusFiles.delete(fid);
        else fullFocusFiles.add(fid);
        renderMain();
      }}
      return;
    }}

    const tabBtn = e.target.closest("[data-tab]");
    if (tabBtn) {{
      activeTab = tabBtn.dataset.tab || "diff";
      if (activeTab === "components") compOverviewOpen = true;
      highlightCompNodeId = "";
      renderMain();
      return;
    }}

    const jumpDiffFileBtn = e.target.closest("[data-jump-diff-file]");
    if (jumpDiffFileBtn) {{
      e.stopPropagation();
      jumpToFileDiff(jumpDiffFileBtn.dataset.jumpDiffFile, "");
      return;
    }}

    const cgModeBtn = e.target.closest("[data-cg-mode]");
    if (cgModeBtn) {{
      graphViewMode = cgModeBtn.dataset.cgMode || "layered";
      localStorage.setItem("cr_cg_mode", graphViewMode);
      flowOpen = true;
      renderMain();
      return;
    }}

    const cgNodeEl = e.target.closest("[data-cg-node], [data-select-cg-node]");
    if (cgNodeEl) {{
      selectedGraphNodeId = cgNodeEl.dataset.cgNode || cgNodeEl.dataset.selectCgNode || "";
      renderMain();
      return;
    }}

    const jumpGraphNodeBtn = e.target.closest("[data-jump-graph-node]");
    if (jumpGraphNodeBtn) {{
      e.stopPropagation();
      selectedGraphNodeId = jumpGraphNodeBtn.dataset.jumpGraphNode || "";
      activeTab = "graph";
      flowOpen = true;
      renderMain();
      const cgCard = document.querySelector(".cg-card");
      if (cgCard) cgCard.scrollIntoView({{ behavior: "smooth", block: "start" }});
      return;
    }}

    const jumpCompRowBtn = e.target.closest("[data-jump-comp-row]");
    if (jumpCompRowBtn) {{
      highlightCompNodeId = jumpCompRowBtn.dataset.jumpCompRow || "";
      activeTab = "components";
      compOverviewOpen = true;
      renderMain();
      const hiRow = document.querySelector(".comp-row.is-comp-highlight");
      if (hiRow) hiRow.scrollIntoView({{ behavior: "smooth", block: "center" }});
      return;
    }}

    if (e.target.closest("#btnToggleComponents")) {{
      compOverviewOpen = !compOverviewOpen;
      renderMain();
      return;
    }}

    const sigChip = e.target.closest("[data-signal]");
    if (sigChip) {{
      const nextSig = sigChip.dataset.signal || "all";
      activeSignal = (nextSig !== "all" && activeSignal === nextSig) ? "all" : nextSig;
      if (activeSignal !== "all" && resolveActiveTab() === "graph") activeTab = "diff";
      renderSidebar();
      renderMain();
      return;
    }}

    const jumpComp = e.target.closest("[data-jump-component]");
    if (jumpComp) {{
      const fid = jumpComp.dataset.jumpComponent;
      if (fid) jumpToFileDiff(fid, "");
      return;
    }}

    const filterJump = e.target.closest("[data-filter-jump]");
    if (filterJump) {{
      const targetFilter = filterJump.dataset.filterJump || "all";
      activeFilter = activeFilter === targetFilter ? "all" : targetFilter;
      if (resolveActiveTab() !== "all") activeTab = "diff";
      renderSidebar();
      renderMain();
      const firstGrp = document.querySelector(".group-section");
      if (firstGrp) firstGrp.scrollIntoView({{ behavior: "smooth", block: "start" }});
      return;
    }}

    const chip = e.target.closest("[data-filter]");
    if (chip) {{
      activeFilter = chip.dataset.filter;
      const curTab = resolveActiveTab();
      if (curTab !== "all" && curTab !== "diff") activeTab = "diff";
      renderSidebar();
      renderMain();
      return;
    }}

    const rChip = e.target.closest("[data-repo]");
    if (rChip) {{
      activeRepo = rChip.dataset.repo;
      renderSidebar();
      renderMain();
      return;
    }}

    const jumpGrp = e.target.closest("[data-jump-group]");
    if (jumpGrp) {{
      ensureDiffTabVisible("");
      renderMain();
      const el = document.getElementById(`group-${{jumpGrp.dataset.jumpGroup}}`);
      if (el) {{
        el.scrollIntoView({{ behavior: "smooth", block: "start" }});
        el.classList.add("pulse");
        setTimeout(() => el.classList.remove("pulse"), 1400);
      }}
      return;
    }}

    const jumpSpot = e.target.closest("[data-jump-spot]");
    if (jumpSpot) {{
      const raw = jumpSpot.dataset.jumpSpot;
      const sep = raw.lastIndexOf("|");
      const fid = sep >= 0 ? raw.slice(0, sep) : raw;
      const anchorId = sep >= 0 ? raw.slice(sep + 1) : "";
      if (fid) jumpToFileDiff(fid, anchorId);
      return;
    }}

    const jumpFile = e.target.closest("[data-jump-file]");
    if (jumpFile) {{
      e.preventDefault();
      const fid = jumpFile.dataset.jumpFile;
      ensureDiffTabVisible(fid);
      renderMain();
      focusFileCard(fid);
      return;
    }}

    const toggleExp = e.target.closest("[data-toggle-expand]");
    if (toggleExp) {{
      const fid = toggleExp.dataset.toggleExpand;
      const f = fileMap().get(fid);
      if (f) {{
        if (isCodeCollapsed(f, commentsForFile(fid))) {{
          expandedFiles.add(fid);
          collapsedFiles.delete(fid);
        }} else {{
          collapsedFiles.add(fid);
          expandedFiles.delete(fid);
        }}
        renderMain();
      }}
      return;
    }}

    const grpRevBtn = e.target.closest("[data-group-rev]");
    if (grpRevBtn) {{
      const gid = grpRevBtn.dataset.groupRev;
      const grp = (SESSION.groups || []).find(g => g.id === gid);
      if (grp) {{
        const fMap = fileMap();
        const fids = (grp.file_ids || []).map(id => fMap.get(id)).filter(Boolean).filter(fileMatchesFilters).map(f => f.id);
        const revMap = SESSION.reviewed_files || {{}};
        const allDone = fids.length > 0 && fids.every(fid => Boolean(revMap[fid]));
        await setGroupReviewed(fids, !allDone);
        toast(!allDone ? `已标记本组 ${{fids.length}} 个文件为已审` : `已取消本组已审标记`);
      }}
      return;
    }}

    const toggleRev = e.target.closest("[data-toggle-rev]");
    if (toggleRev) {{
      const fid = toggleRev.dataset.toggleRev;
      const next = !Boolean((SESSION.reviewed_files || {{}})[fid]);
      await setFileReviewed(fid, next);
      return;
    }}

    const openComp = e.target.closest("[data-open-comp]");
    if (openComp) {{
      const key = openComp.dataset.openComp;
      const p2 = key.lastIndexOf("|");
      const p1 = key.lastIndexOf("|", p2 - 1);
      const fid = p1 >= 0 ? key.slice(0, p1) : key;
      const side = p1 >= 0 && p2 > p1 ? key.slice(p1 + 1, p2) : "new";
      const line = p2 >= 0 ? parseInt(key.slice(p2 + 1) || "0", 10) : 0;
      const f = fileMap().get(fid);
      if (e.shiftKey && line > 0 && lastComposerAnchor && lastComposerAnchor.fileId === fid && lastComposerAnchor.side === side && lastComposerAnchor.line > 0) {{
        const prevKey = lastComposerAnchor.key;
        if (openComposers.has(prevKey)) {{
          const startLn = Math.min(lastComposerAnchor.line, line);
          const endLn = Math.max(lastComposerAnchor.line, line);
          const prevMeta = openComposers.get(prevKey);
          openComposers.delete(prevKey);
          const rangeKey = `${{fid}}|${{side}}|${{startLn}}`;
          openComposers.set(rangeKey, {{
            ...prevMeta,
            line: startLn,
            endLine: endLn,
          }});
          lastComposerAnchor = {{ key: rangeKey, fileId: fid, side, line: startLn }};
          renderMain();
          const ta = document.querySelector(`[data-comp-key="${{CSS.escape(rangeKey)}}"] textarea`);
          if (ta) ta.focus();
          toast(`已框选多行范围 L${{startLn}}–L${{endLn}}`);
          return;
        }}
      }}
      openComposers.set(key, {{
        repo: f ? f.repo : "",
        fileId: fid,
        side: side || "new",
        line: line > 0 ? line : null,
        endLine: line > 0 ? line : null,
        snippet: openComp.dataset.snippet || "",
      }});
      if (line > 0) lastComposerAnchor = {{ key, fileId: fid, side, line }};
      renderMain();
      const ta = document.querySelector(`[data-comp-key="${{CSS.escape(key)}}"] textarea`);
      if (ta) ta.focus();
      return;
    }}

    const cancelComp = e.target.closest("[data-comp-cancel]");
    if (cancelComp) {{
      openComposers.delete(cancelComp.dataset.compCancel);
      renderMain();
      return;
    }}

    const subComp = e.target.closest("[data-comp-submit]");
    if (subComp) {{
      await submitComposer(subComp.dataset.compSubmit);
      return;
    }}

    const expRes = e.target.closest("[data-expand-resolved]");
    if (expRes) {{
      expandedResolved.add(expRes.dataset.expandResolved);
      renderMain();
      return;
    }}

    const stBtn = e.target.closest("[data-cmt-status]");
    if (stBtn) {{
      const [cid, nextStatus] = stBtn.dataset.cmtStatus.split(":");
      const applyStatusLocal = () => {{
        const c = (SESSION.comments || []).find(item => item.id === cid);
        if (c) {{
          c.status = nextStatus;
          c.updated_at = nowIsoLocal();
          saveLocalAnnotations();
        }}
      }};
      if (apiLive) {{
        try {{
          const updated = await apiJson(`/api/comments/${{encodeURIComponent(cid)}}`, {{
            method: "PATCH",
            headers: {{ "Content-Type": "application/json" }},
            body: JSON.stringify({{ status: nextStatus }}),
          }});
          const idx = SESSION.comments.findIndex(c => c.id === cid);
          if (idx >= 0) SESSION.comments[idx] = updated;
          saveLocalAnnotations();
          renderAll();
          toast(nextStatus === "resolved" ? "已确认解决" : "状态已更新");
          return;
        }} catch (err) {{
          if (err.isHttp) return toast("更新失败: " + err.message);
          applyStatusLocal();
          degradeToOffline("本地服务已断开，状态修改已暂存浏览器");
          return;
        }}
      }}
      applyStatusLocal();
      renderAll();
      toast(nextStatus === "resolved" ? "已离线标为解决" : "已离线更新状态");
      return;
    }}

    const replyBtn = e.target.closest("[data-cmt-reply-open]");
    if (replyBtn) {{
      const cid = replyBtn.dataset.cmtReplyOpen;
      const text = prompt("输入追问或补充说明：");
      if (!text || !text.trim()) return;
      const trimmed = text.trim();
      const applyReplyLocal = () => {{
        const c = (SESSION.comments || []).find(item => item.id === cid);
        if (c) {{
          const now = nowIsoLocal();
          c.replies = Array.isArray(c.replies) ? c.replies : [];
          c.replies.push({{ author: "user", text: trimmed, created_at: now }});
          c.updated_at = now;
          saveLocalAnnotations();
        }}
      }};
      if (apiLive) {{
        try {{
          const updated = await apiJson(`/api/comments/${{encodeURIComponent(cid)}}`, {{
            method: "PATCH",
            headers: {{ "Content-Type": "application/json" }},
            body: JSON.stringify({{ reply: {{ author: "user", text: trimmed }} }}),
          }});
          const idx = SESSION.comments.findIndex(c => c.id === cid);
          if (idx >= 0) SESSION.comments[idx] = updated;
          saveLocalAnnotations();
          renderAll();
          toast("已追加回复");
          return;
        }} catch (err) {{
          if (err.isHttp) return toast("回复失败: " + err.message);
          applyReplyLocal();
          degradeToOffline("本地服务已断开，回复已暂存浏览器");
          return;
        }}
      }}
      applyReplyLocal();
      renderAll();
      toast("已离线追加回复");
      return;
    }}

    const delBtn = e.target.closest("[data-cmt-del]");
    if (delBtn) {{
      const cid = delBtn.dataset.cmtDel;
      const applyDelLocal = () => {{
        SESSION.comments = (SESSION.comments || []).filter(c => c.id !== cid);
        saveLocalAnnotations();
      }};
      if (apiLive) {{
        try {{
          await apiJson(`/api/comments/${{encodeURIComponent(cid)}}`, {{ method: "DELETE" }});
          applyDelLocal();
          renderAll();
          toast("已删除评论");
          return;
        }} catch (err) {{
          if (err.isHttp) return toast("删除失败: " + err.message);
          applyDelLocal();
          degradeToOffline("本地服务已断开，删除记录已暂存浏览器");
          return;
        }}
      }}
      applyDelLocal();
      renderAll();
      toast("已离线删除评论");
    }}
  }});

  async function submitComposer(key) {{
    const meta = openComposers.get(key);
    const box = document.querySelector(`[data-comp-key="${{CSS.escape(key)}}"]`);
    if (!meta || !box) return;
    const text = box.querySelector("textarea").value.trim();
    const sev = box.querySelector(".comp-sev").value;
    if (!text) return toast("请输入评论内容");
    if (apiLive) {{
      try {{
        const created = await apiJson("/api/comments", {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{
            repo: meta.repo,
            file_id: meta.fileId,
            side: meta.side,
            line: meta.line,
            end_line: meta.endLine || meta.line,
            snippet: meta.snippet,
            severity: sev,
            text,
          }}),
        }});
        SESSION.comments.push(created);
        saveLocalAnnotations();
        openComposers.delete(key);
        if (lastComposerAnchor && lastComposerAnchor.key === key) lastComposerAnchor = null;
        renderAll();
        toast("评论已保存，回到 CLI 让 AI 处理即可");
        return;
      }} catch (err) {{
        if (err.isHttp) return toast("保存失败: " + err.message);
        apiLive = false;
      }}
    }}
    const now = nowIsoLocal();
    SESSION.comments = Array.isArray(SESSION.comments) ? SESSION.comments : [];
    SESSION.comments.push({{
      id: nextLocalCommentId(),
      repo: meta.repo || "",
      file_id: meta.fileId,
      side: meta.side || "new",
      line: meta.line || null,
      end_line: meta.endLine || meta.line || null,
      snippet: String(meta.snippet || "").slice(0, 200),
      severity: sev,
      status: "open",
      author: "user",
      text,
      created_at: now,
      updated_at: now,
      replies: [],
    }});
    saveLocalAnnotations();
    openComposers.delete(key);
    if (lastComposerAnchor && lastComposerAnchor.key === key) lastComposerAnchor = null;
    renderAll();
    toast("批注已离线保存，看完点「复制评论」或「导出批注」交给 AI");
  }}

  document.addEventListener("keydown", async (e) => {{
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {{
      const comp = e.target.closest("[data-comp-key]");
      if (comp) {{
        e.preventDefault();
        submitComposer(comp.dataset.compKey);
      }}
      return;
    }}
    if (e.key === "Escape") {{
      closeMoreMenu();
      document.getElementById("historyOverlay").classList.remove("open");
      document.getElementById("prOverlay").classList.remove("open");
      return;
    }}
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.target.closest("input, textarea, select, [contenteditable]")) return;
    if (document.getElementById("historyOverlay").classList.contains("open") || document.getElementById("prOverlay").classList.contains("open")) return;

    const key = e.key.toLowerCase();
    if (key === "b") {{
      e.preventDefault();
      sidebarCollapsed = !sidebarCollapsed;
      localStorage.setItem("cr_sidebar_collapsed", sidebarCollapsed ? "1" : "0");
      applySidebarCollapsed();
      return;
    }}
    if (/^[1-5]$/.test(key)) {{
      const tabs = getAvailableTabs();
      const t = tabs[Number(key) - 1];
      if (t) {{
        e.preventDefault();
        activeTab = t.id;
        if (activeTab === "components") compOverviewOpen = true;
        renderMain();
      }}
      return;
    }}
    if (key === "j" || key === "k") {{
      const curTab = resolveActiveTab();
      if (curTab !== "diff" && curTab !== "focus" && curTab !== "all") {{
        activeTab = "diff";
        renderMain();
      }}
      const cards = Array.from(document.querySelectorAll(".file-card[data-file-id]"));
      if (!cards.length) return;
      e.preventDefault();
      let idx = cards.findIndex(c => c.dataset.fileId === activeScrollFileId);
      if (idx < 0) idx = key === "j" ? 0 : cards.length - 1;
      else idx = key === "j" ? Math.min(cards.length - 1, idx + 1) : Math.max(0, idx - 1);
      focusFileCard(cards[idx].dataset.fileId);
      return;
    }}
    if (key === "n" || key === "p") {{
      const curTab = resolveActiveTab();
      const spotList = [];
      if (curTab === "focus") {{
        const focusSorted = (SESSION.scan.files || [])
          .filter(isFocusFile)
          .slice()
          .sort((a, b) => (focusFileScore(b) - focusFileScore(a)) || ((b.added - a.added)) || a.id.localeCompare(b.id));
        for (const f of focusSorted) {{
          for (const sp of fileSpots(f)) {{
            spotList.push({{
              fid: f.id,
              anchorId: `spot-${{encodeURIComponent(f.id)}}-${{sp.side || "new"}}-${{sp.start_line}}`,
              title: sp.title || `L${{sp.start_line}}`,
            }});
          }}
        }}
      }} else {{
        const fMap = fileMap();
        for (const g of (SESSION.groups || [])) {{
          for (const fid of (g.file_ids || [])) {{
            const f = fMap.get(fid);
            if (!f || !fileMatchesFilters(f)) continue;
            for (const sp of fileSpots(f)) {{
              spotList.push({{
                fid,
                anchorId: `spot-${{encodeURIComponent(fid)}}-${{sp.side || "new"}}-${{sp.start_line}}`,
                title: sp.title || `L${{sp.start_line}}`,
              }});
            }}
          }}
        }}
      }}
      if (!spotList.length) return toast("当前筛选条件下没有重点片段");
      e.preventDefault();
      if (kbdSpotIndex < 0) kbdSpotIndex = key === "n" ? 0 : spotList.length - 1;
      else kbdSpotIndex = key === "n" ? (kbdSpotIndex + 1) % spotList.length : (kbdSpotIndex - 1 + spotList.length) % spotList.length;
      const target = spotList[kbdSpotIndex];
      jumpToFileDiff(target.fid, target.anchorId);
      toast(`重点 ${{kbdSpotIndex + 1}}/${{spotList.length}}: ${{target.title}}`);
      return;
    }}
    if (key === "v") {{
      const curTab = resolveActiveTab();
      if (curTab !== "diff" && curTab !== "focus" && curTab !== "all") {{
        activeTab = "diff";
        renderMain();
      }}
      const cards = Array.from(document.querySelectorAll(".file-card[data-file-id]"));
      if (!cards.length) return;
      e.preventDefault();
      const ids = cards.map(c => c.dataset.fileId);
      const curId = activeScrollFileId && ids.includes(activeScrollFileId) ? activeScrollFileId : ids[0];
      const curIdx = ids.indexOf(curId);
      await setFileReviewed(curId, true);
      const revMap = SESSION.reviewed_files || {{}};
      let nextId = "";
      for (let i = curIdx + 1; i < ids.length; i++) {{
        if (!revMap[ids[i]]) {{ nextId = ids[i]; break; }}
      }}
      if (!nextId) {{
        for (let i = 0; i < curIdx; i++) {{
          if (!revMap[ids[i]]) {{ nextId = ids[i]; break; }}
        }}
      }}
      if (nextId) {{
        focusFileCard(nextId);
        toast("已标已审，跳至下一未审文件");
      }} else {{
        toast("当前筛选列表已全部审完 ✓");
      }}
    }}
  }});

  function clearCallGraphHover() {{
    const svg = document.getElementById("cgSvg");
    if (!svg) return;
    svg.querySelectorAll(".cg-dim, .cg-hi").forEach(el => {{
      el.classList.remove("cg-dim", "cg-hi");
    }});
  }}

  document.addEventListener("mouseover", (e) => {{
    const node = e.target.closest(".cg-node[data-cg-node]");
    if (!node) return;
    const svg = document.getElementById("cgSvg");
    if (!svg) return;
    const nid = node.dataset.cgNode;
    const related = new Set([nid]);
    svg.querySelectorAll(".cg-edge, .cg-edge-lbl").forEach(edge => {{
      const fr = edge.dataset.from;
      const to = edge.dataset.to;
      if (fr === nid || to === nid) {{
        edge.classList.add("cg-hi");
        edge.classList.remove("cg-dim");
        related.add(fr);
        related.add(to);
      }} else {{
        edge.classList.add("cg-dim");
        edge.classList.remove("cg-hi");
      }}
    }});
    svg.querySelectorAll(".cg-node").forEach(nEl => {{
      if (related.has(nEl.dataset.cgNode)) nEl.classList.remove("cg-dim");
      else nEl.classList.add("cg-dim");
    }});
  }});

  document.addEventListener("mouseout", (e) => {{
    const node = e.target.closest(".cg-node[data-cg-node]");
    if (!node) return;
    if (e.relatedTarget && node.contains(e.relatedTarget)) return;
    clearCallGraphHover();
  }});

  document.getElementById("fileSearch").addEventListener("input", (e) => {{
    searchQuery = e.target.value.trim();
    const curTab = resolveActiveTab();
    if (searchQuery && curTab !== "diff" && curTab !== "all") activeTab = "diff";
    renderSidebar();
    renderMain();
  }});

  document.getElementById("btnViewMode").addEventListener("click", () => {{
    viewMode = viewMode === "sbs" ? "unified" : "sbs";
    localStorage.setItem("cr_view_mode", viewMode);
    renderHeader();
    renderMain();
  }});

  document.getElementById("btnTheme").addEventListener("click", () => {{
    const next = document.documentElement.dataset.theme === "dark" ? "" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("cr_theme", next);
  }});
  if (localStorage.getItem("cr_theme") === "dark") document.documentElement.dataset.theme = "dark";

  document.getElementById("btnRefresh").addEventListener("click", async () => {{
    if (!apiLive) return;
    try {{
      SESSION = await apiJson("/api/refresh", {{ method: "POST" }});
      saveLocalAnnotations();
      renderAll();
      toast("已刷新本地最新 Diff");
    }} catch (err) {{
      if (!err.isHttp) degradeToOffline();
      else toast("刷新失败: " + err.message);
    }}
  }});

  document.getElementById("btnExportAnn").addEventListener("click", () => {{
    const payload = buildAnnotationsPayload();
    const blob = new Blob([JSON.stringify(payload, null, 2)], {{ type: "application/json;charset=utf-8" }});
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${{SESSION.session_id || "review"}}.annotations.json`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast(`已导出批注 JSON（${{(payload.comments || []).length}} 条评论）`);
  }});

  document.getElementById("annFileInput").addEventListener("change", async (e) => {{
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    try {{
      const parsed = JSON.parse(await file.text());
      if (!parsed || typeof parsed !== "object") throw new Error("格式无效");
      if (apiLive) {{
        try {{
          const res = await apiJson("/api/import-annotations", {{
            method: "POST",
            headers: {{ "Content-Type": "application/json" }},
            body: JSON.stringify(parsed),
          }});
          SESSION = res.session;
          saveLocalAnnotations();
          renderAll();
          toast(`已导入并同步（新增 ${{res.stats.added_comments}} 条，更新 ${{res.stats.updated_comments}} 条）`);
          return;
        }} catch (err) {{
          if (err.isHttp) return toast("导入失败: " + err.message);
          apiLive = false;
        }}
      }}
      const st = mergeAnnotationsIntoMemory(parsed);
      saveLocalAnnotations();
      renderAll();
      toast(`已合并批注（新增 ${{st.added}} 条，更新 ${{st.updated}} 条）`);
    }} catch (err) {{
      toast("读取批注 JSON 失败: " + err.message);
    }}
  }});

  document.getElementById("btnCopyComments").addEventListener("click", async () => {{
    const active = (SESSION.comments || []).filter(c => c.status !== "resolved");
    if (!active.length) return toast("当前没有未解决的评论");
    const lines = [
      `请处理以下 Code Review 评论（工作区：${{SESSION.workspace_root}} ，会话：${{SESSION.session_id}}）：`,
      "",
    ];
    for (const c of active) {{
      const loc = c.line ? (c.end_line && c.end_line > c.line ? `${{c.file_id}}:${{c.line}}-${{c.end_line}}` : `${{c.file_id}}:${{c.line}}`) : c.file_id;
      lines.push(`- [${{c.id}}][${{c.severity || "suggest"}}][${{c.status || "open"}}] \\`${{loc}}\\` — ${{c.text}}`);
      if (c.snippet) lines.push(`  代码片段: \\`${{c.snippet}}\\``);
      for (const r of (c.replies || [])) {{
        lines.push(`  - [${{r.author === "ai" ? "AI" : "我"}}] ${{r.text}}`);
      }}
    }}
    await copyTextSafe(lines.join("\\n"));
    toast(`已复制 ${{active.length}} 条未解决评论，直接贴进 CLI 对话即可`);
  }});

  async function loadHistory() {{
    const resBox = document.getElementById("histResults");
    if (!apiLive) {{
      resBox.innerHTML = `<p style="color:var(--muted)">离线画板模式不直接扫描本机索引文件，请在终端运行：<code>code-review search &lt;关键词&gt;</code></p>`;
      return;
    }}
    const q = document.getElementById("histQuery").value.trim();
    const scope = document.getElementById("histScope").value;
    try {{
      const data = await apiJson(`/api/history?q=${{encodeURIComponent(q)}}&scope=${{encodeURIComponent(scope)}}`);
      if (!data.items || !data.items.length) {{
        resBox.innerHTML = `<p style="color:var(--muted)">没有匹配的历史评审日志。</p>`;
        return;
      }}
      resBox.innerHTML = data.items.map(it => `
        <div class="hist-item" data-hist-id="${{esc(it.session_id)}}">
          <div style="display:flex;justify-content:space-between;gap:8px;">
            <strong>${{esc(it.title || it.session_id)}}</strong>
            <span class="pill">${{esc((it.updated_at || "").slice(0, 16))}}</span>
          </div>
          <div style="font-size:12px;color:var(--muted);margin-top:4px;">${{esc(it.workspace_name)}} · ${{esc((it.repos || []).join(", "))}} · 待处理 ${{it.open_comments || 0}} / 已解决 ${{it.resolved_comments || 0}}</div>
          ${{it.summary ? `<div style="font-size:12.5px;margin-top:5px;">${{esc(it.summary)}}</div>` : ""}}
        </div>`).join("");
    }} catch (err) {{
      resBox.innerHTML = `<p style="color:var(--danger)">加载失败: ${{esc(err.message)}}</p>`;
    }}
  }}

  document.getElementById("btnHistory").addEventListener("click", () => {{
    document.getElementById("historyOverlay").classList.add("open");
    loadHistory();
  }});
  document.getElementById("closeHistory").addEventListener("click", () => {{
    document.getElementById("historyOverlay").classList.remove("open");
  }});
  document.getElementById("btnHistSearch").addEventListener("click", loadHistory);
  document.getElementById("histResults").addEventListener("click", async (e) => {{
    const card = e.target.closest("[data-hist-id]");
    if (!card || !apiLive) return;
    try {{
      const detail = await apiJson(`/api/history/${{encodeURIComponent(card.dataset.histId)}}`);
      document.getElementById("histResults").innerHTML =
        `<button class="btn sm" id="histBack">← 返回列表</button><pre class="md-view">${{esc(detail.markdown || "")}}</pre>`;
      document.getElementById("histBack").addEventListener("click", loadHistory);
    }} catch (err) {{
      toast("读取日志失败: " + err.message);
    }}
  }});

  document.getElementById("btnPrExport").addEventListener("click", async () => {{
    document.getElementById("prOverlay").classList.add("open");
    let data = {{ markdown: PR_MD, hygiene_warnings: SESSION.scan.hygiene_warnings || [], split_advised: SESSION.scan.split_advised }};
    if (apiLive) {{
      try {{ data = await apiJson("/api/export/pr"); PR_MD = data.markdown; }} catch (_) {{}}
    }}
    const warnHtml = [];
    if (data.split_advised) warnHtml.push(`<div class="pill warn" style="margin-bottom:6px;">建议拆包：总变更行或模块数较大，发 PR 前建议按边界拆分</div>`);
    for (const w of (data.hygiene_warnings || [])) warnHtml.push(`<div class="pill danger" style="margin:2px 4px 2px 0;">${{esc(w)}}</div>`);
    document.getElementById("prWarnings").innerHTML = warnHtml.join("");
    document.getElementById("prMdText").textContent = data.markdown || "";
  }});
  document.getElementById("closePr").addEventListener("click", () => document.getElementById("prOverlay").classList.remove("open"));
  document.getElementById("btnCopyPr").addEventListener("click", async () => {{
    await copyTextSafe(document.getElementById("prMdText").textContent || "");
    toast("已复制 PR 说明 Markdown");
  }});

  if (apiLive) {{
    setInterval(async () => {{
      if (!apiLive || document.hidden) return;
      const ae = document.activeElement;
      if (ae && (ae.tagName === "TEXTAREA" || ae.tagName === "INPUT")) return;
      try {{
        const fresh = await apiJson("/api/state");
        pollFailCount = 0;
        if (fresh.updated_at !== SESSION.updated_at || fresh.round !== SESSION.round) {{
          SESSION = fresh;
          saveLocalAnnotations();
          renderAll();
        }}
      }} catch (err) {{
        if (!err.isHttp) {{
          pollFailCount++;
          if (pollFailCount >= 2) {{
            degradeToOffline("本地服务已停止，已无缝切回离线画板模式");
          }}
        }}
      }}
    }}, 4000);
  }}

  hydrateLocalAnnotations();
  renderAll();
}})();
</script>
</body>
</html>
"""
