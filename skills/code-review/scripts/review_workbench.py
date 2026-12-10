#!/usr/bin/env python3
"""Code Review 交互工作台后端：会话构建、覆盖校验、仓外决策日志、本地 HTTP 服务与检索 CLI（纯标准库）。"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import signal
import sys
import tempfile
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import review_git as rg  # noqa: E402
import review_html as rh  # noqa: E402

SCHEMA = "code-review-session/v1"
ANNOTATIONS_SCHEMA = "code-review-annotations/v1"
VALID_COMMENT_STATUSES = {"open", "fixed", "resolved", "wontfix"}
VALID_SEVERITIES = {"question", "suggest", "must_fix"}
LOCK = threading.Lock()
_IMPL_EXT_PRIORITY = {
    ".m": 0, ".mm": 0, ".swift": 0, ".py": 0, ".ts": 0, ".tsx": 0,
    ".js": 0, ".jsx": 0, ".go": 0, ".rs": 0, ".java": 0, ".kt": 0,
    ".c": 1, ".cc": 1, ".cpp": 1, ".h": 3, ".hpp": 3,
}


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")


def default_log_root() -> Path:
    env = os.environ.get("CODE_REVIEW_LOG_DIR", "").strip()
    return Path(env).expanduser() if env else (Path.home() / ".local/share/code-review-log")


def _safe_slug(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")
    return cleaned or "workspace"


def ensure_outside_workspace_and_repos(log_dir: Path, root: Path, repos: list[Path]) -> None:
    """硬性防污染：拒绝把评审日志写进工作区或任何 Git 仓库内部。"""
    resolved_log = log_dir.resolve()
    forbidden = [root.resolve(), *[r.resolve() for r in repos]]
    for target in forbidden:
        try:
            resolved_log.relative_to(target)
            raise RuntimeError(f"禁止将评审日志写入代码仓或工作区内部：{resolved_log}")
        except ValueError:
            continue


def workspace_store_dir(log_root: Path, root: Path) -> Path:
    resolved = root.resolve()
    digest = hashlib.sha1(str(resolved).encode("utf-8")).hexdigest()[:8]
    return log_root.resolve() / f"{_safe_slug(resolved.name)}-{digest}"


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _atomic_write_json(path: Path, payload: object) -> None:
    _atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def _resolve_file_lookup(files: list[dict]) -> tuple[dict[str, dict], dict[str, list[str]]]:
    by_id: dict[str, dict] = {}
    by_rel: dict[str, list[str]] = {}
    for f in files:
        by_id[f["id"]] = f
        by_rel.setdefault(f["path"], []).append(f["id"])
    return by_id, by_rel


def _match_file_key(raw_key: str, by_id: dict[str, dict], by_rel: dict[str, list[str]]) -> str | None:
    if raw_key in by_id:
        return raw_key
    cands = by_rel.get(raw_key)
    if cands and len(cands) == 1:
        return cands[0]
    return None


def _infer_verification_status(brief: dict) -> str:
    explicit = str(brief.get("verification_status") or "").strip().lower()
    if explicit in ("passed", "unverified", "failed"):
        return explicit
    text = str(brief.get("verification") or "").strip()
    if not text or any(k in text for k in ("未跑", "尚未", "未运行", "未编译", "未验证", "待验证", "未执行")):
        return "unverified"
    if any(k in text.lower() for k in ("失败", "未通过", "报错", "failed", "fail")):
        return "failed"
    return "passed"


def _normalize_spots(raw_spots: object) -> list[dict]:
    if not isinstance(raw_spots, list):
        return []
    out: list[dict] = []
    for item in raw_spots:
        if not isinstance(item, dict):
            continue
        try:
            start_ln = int(item.get("start_line") or item.get("line") or 0)
            end_ln = int(item.get("end_line") or start_ln)
        except (TypeError, ValueError):
            continue
        if start_ln <= 0:
            continue
        end_ln = max(start_ln, end_ln)
        title = str(item.get("title") or "").strip()
        why = str(item.get("why") or "").strip()
        evidence = str(item.get("evidence") or "").strip()
        ask = str(item.get("ask") or "").strip()
        if not (title or why or evidence or ask):
            continue
        out.append({
            "start_line": start_ln,
            "end_line": end_ln,
            "side": "old" if item.get("side") == "old" else "new",
            "title": title,
            "why": why,
            "evidence": evidence,
            "ask": ask,
        })
    return out


def compute_focus_summary(files: list[dict], brief: dict) -> dict:
    file_notes = brief.get("files") if isinstance(brief.get("files"), dict) else {}
    focus_ids: list[str] = []
    spot_count = 0
    for f in files:
        if f.get("is_noise"):
            continue
        info = file_notes.get(f["id"])
        if not isinstance(info, dict):
            continue
        spots = info.get("spots") if isinstance(info.get("spots"), list) else []
        if info.get("priority") == "focus" or len(spots) > 0:
            focus_ids.append(f["id"])
            spot_count += len(spots)
    return {"file_ids": focus_ids, "spot_count": spot_count}


def _infer_component_stem(rel_path: str) -> str:
    """按类主干或文件名归并配对实现文件（如 .h/.m 归为一个类单元）。"""
    p = Path(rel_path)
    stem = p.stem or p.name
    if stem.lower() in {"index", "mod", "__init__", "main"} and p.parent.name:
        return f"{p.parent.name}/{stem}"
    return stem


def _pick_primary_file_id(matched: list[dict]) -> str:
    if not matched:
        return ""
    best = min(
        matched,
        key=lambda f: (
            _IMPL_EXT_PRIORITY.get(Path(f["path"]).suffix.lower(), 2),
            -(int(f.get("added", 0)) + int(f.get("deleted", 0))),
            f["id"],
        ),
    )
    return best["id"]


def normalize_components(files: list[dict], brief: dict | None = None) -> list[dict]:
    """将显式声明与未覆盖的新增核心文件按类主干聚合成可折叠总览行。"""
    brief = brief or {}
    file_notes = brief.get("files") if isinstance(brief.get("files"), dict) else {}
    by_id, by_rel = _resolve_file_lookup(files)

    def _build_entry(
        name: str,
        matched_ids: list[str],
        role: str = "",
        failure_mode: str = "",
        risk: str = "",
        exposure: str = "",
        auto_generated: bool = False,
    ) -> dict:
        matched = [by_id[fid] for fid in matched_ids]
        added = sum(int(f.get("added", 0)) for f in matched)
        deleted = sum(int(f.get("deleted", 0)) for f in matched)
        sig_set = {s for f in matched for s in (f.get("risk_signals") or [])}
        risk_signals = [s for s in rg.RISK_SIGNAL_ORDER if s in sig_set]
        spot_count = sum(len((file_notes.get(fid) or {}).get("spots") or []) for fid in matched_ids)
        inferred_role = role.strip()
        if not inferred_role:
            whys = [str((file_notes.get(fid) or {}).get("why") or "").strip() for fid in matched_ids]
            whys = [w for w in dict.fromkeys(whys) if w]
            inferred_role = "；".join(whys[:2])
        inferred_fail = failure_mode.strip()
        if not inferred_fail:
            watches = [str((file_notes.get(fid) or {}).get("watch") or "").strip() for fid in matched_ids]
            watches = [w for w in dict.fromkeys(watches) if w]
            inferred_fail = "；".join(watches[:2])
        exp = exposure.strip() if exposure.strip() in {"isolated_new", "touches_existing"} else (
            "touches_existing"
            if any(f.get("status") not in ("added", "untracked") for f in matched)
            else "isolated_new"
        )
        return {
            "name": name,
            "repos": sorted(dict.fromkeys(f["repo"] for f in matched)),
            "exposure": exp,
            "role": inferred_role,
            "failure_mode": inferred_fail,
            "risk": risk.strip(),
            "files": matched_ids,
            "file_count": len(matched),
            "added": added,
            "deleted": deleted,
            "primary_file_id": _pick_primary_file_id(matched),
            "risk_signals": risk_signals,
            "spot_count": spot_count,
            "auto_generated": auto_generated,
        }

    result: list[dict] = []
    covered_ids: set[str] = set()
    for idx, raw_comp in enumerate(brief.get("components") or []):
        if not isinstance(raw_comp, dict):
            continue
        matched_ids: list[str] = []
        seen_local: set[str] = set()
        for raw_ref in raw_comp.get("files") or []:
            fid = _match_file_key(str(raw_ref).strip(), by_id, by_rel)
            if fid and fid in by_id and fid not in seen_local:
                seen_local.add(fid)
                matched_ids.append(fid)
        if not matched_ids:
            continue
        covered_ids.update(matched_ids)
        comp_name = str(raw_comp.get("name") or "").strip() or _infer_component_stem(by_id[matched_ids[0]]["path"])
        result.append(
            _build_entry(
                name=comp_name or f"component-{idx + 1}",
                matched_ids=matched_ids,
                role=str(raw_comp.get("role") or ""),
                failure_mode=str(raw_comp.get("failure_mode") or ""),
                risk=str(raw_comp.get("risk") or ""),
                exposure=str(raw_comp.get("exposure") or ""),
                auto_generated=False,
            )
        )

    auto_buckets: dict[tuple[str, str], list[str]] = {}
    for f in files:
        if f.get("is_noise") or f["id"] in covered_ids:
            continue
        if f.get("status") not in ("added", "untracked"):
            continue
        key = (f["repo"], _infer_component_stem(f["path"]))
        auto_buckets.setdefault(key, []).append(f["id"])

    auto_entries: list[dict] = []
    for (_repo, stem), fids in auto_buckets.items():
        auto_entries.append(_build_entry(name=stem, matched_ids=fids, auto_generated=True))
    auto_entries.sort(key=lambda c: (-(c["added"] + c["deleted"]), c["name"]))
    result.extend(auto_entries)
    return result


_ENTRY_NAME_RE = re.compile(r"(?:JsApi|Handler|ActionCenter|Controller|Router|Endpoint|View|CLI|Entry|Bridge)", re.I)
_ADAPTER_NAME_RE = re.compile(r"(?:Adapter|Store|Repository|Repo|Client|Provider|Providing|Protocol|Gateway|DAO|Cache|Storage)", re.I)
_CONTRACT_NAME_RE = re.compile(r"(?:Defines|Constants|Types|Models|Macros)", re.I)
_EXTERNAL_SYSTEM_BOUNDARIES = (
    ("EKEventStore", "iOS EventKit", ("EKEventStore",)),
    ("WKWebView", "Web 容器桥接", ("WKWebView", "WKScriptMessage")),
    ("UserDefaults", "本地键值存储", ("NSUserDefaults", "UserDefaults")),
    ("Keychain", "系统安全存储", ("SecItem", "Keychain")),
    ("SQLite", "本地关系库", ("sqlite3", "FMDatabase", "WCDB")),
)
_COMMON_METHOD_STOPWORDS = {
    "shared", "sharedInstance", "default", "center", "init", "dealloc",
    "run", "start", "stop", "close", "open", "reset", "clean", "handle",
}
_BOILERPLATE_METHOD_NAMES = {
    "shared", "sharedInstance", "default", "center", "clean",
    "init", "initWithStore", "initWithFrame", "initWithCoder",
    "dealloc", "new",
}
_EDGE_KIND_PRIORITY = {"extends": 0, "call": 1, "protocol": 2, "contract": 3}


def _is_boilerplate_method(sig: str) -> bool:
    head = re.sub(r"^[+-]\s*", "", sig).split(":")[0].split("(")[0].strip()
    return head in _BOILERPLATE_METHOD_NAMES


def _extract_node_methods(matched_files: list[dict]) -> list[str]:
    """从文件符号列表中提炼公开方法与入口签名（业务方法优先，样板方法后置）。"""
    ordered = sorted(
        matched_files,
        key=lambda f: (
            0 if Path(f["path"]).suffix.lower() in {".h", ".hpp"} else 1,
            _IMPL_EXT_PRIORITY.get(Path(f["path"]).suffix.lower(), 2),
        ),
    )
    primary: list[str] = []
    secondary: list[str] = []
    seen: set[str] = set()
    for f in ordered:
        for sym in f.get("symbols") or []:
            s = str(sym).strip()
            if not s or s.startswith(("@interface", "@implementation", "@protocol", "class ", "interface ", "struct ", "enum ", "protocol ", "extension ")):
                continue
            if s in seen:
                continue
            seen.add(s)
            if _is_boilerplate_method(s):
                secondary.append(s)
            else:
                primary.append(s)
            if len(primary) >= 6:
                return primary[:6]
    return (primary + secondary)[:6]


def _classify_node_kind(label: str, matched_files: list[dict]) -> str:
    if "+" in label:
        return "category"
    if re.search(r"(?:Providing|Protocol)$", label):
        return "protocol"
    syms = [str(s) for f in matched_files for s in (f.get("symbols") or [])]
    has_proto = any(s.startswith("@protocol ") or s.startswith("interface ") for s in syms)
    has_impl = any(s.startswith("@implementation ") or s.startswith("class ") for s in syms)
    if has_proto and not has_impl and not any(Path(f["path"]).suffix.lower() in {".m", ".mm"} for f in matched_files):
        return "protocol"
    has_own_class = any(
        re.match(rf"^@(?:interface|implementation)\s+{re.escape(label)}\b(?!\s*\()", s)
        for s in syms
    )
    if not has_own_class and any(re.match(r"^@(?:interface|implementation)\s+\w+\s*\([^)]+\)", s) for s in syms):
        return "category"
    return "class"


def _classify_node_layer(label: str, matched_files: list[dict], exposure: str) -> str:
    if exposure == "external":
        return "external"
    if _ENTRY_NAME_RE.search(label):
        return "entry"
    sigs = {s for f in matched_files for s in (f.get("risk_signals") or [])}
    if exposure == "touches_existing" and "bridge" in sigs:
        return "entry"
    if _ADAPTER_NAME_RE.search(label):
        return "adapter"
    return "service"


def _is_umbrella_header(f: dict) -> bool:
    p = Path(f["path"])
    if p.suffix.lower() not in {".h", ".hpp"}:
        return False
    if p.stem == f.get("repo"):
        return True
    return not (f.get("symbols") or []) and bool(f.get("imports"))


def _clip_display_units(text: str, max_units: int = 40) -> str:
    units = 0
    out: list[str] = []
    for ch in text:
        w = 1 if ord(ch) < 128 else 2
        if units + w > max_units:
            return "".join(out).rstrip() + "…"
        out.append(ch)
        units += w
    return text


def _short_subtitle(role: str, methods: list[str], exposure: str) -> str:
    clean_role = re.sub(r"`([^`\n]+)`", r"\1", role or "")
    clean = re.split(r"[，。；]", clean_role)[0].strip()
    if clean:
        return _clip_display_units(clean, 40)
    non_bp = [m for m in methods if not _is_boilerplate_method(m)]
    pick = non_bp[0] if non_bp else (methods[0] if methods else "")
    if pick:
        return _clip_display_units(pick, 34)
    return "系统 API" if exposure == "external" else ""


def _infer_edge_label(dst_label: str, kind: str) -> str:
    if kind == "extends":
        return "分类扩展"
    if kind == "protocol":
        return "协议解耦"
    if kind == "contract":
        return "契约/定义"
    low = dst_label.lower()
    if "config" in low:
        return "开关校验"
    if "permission" in low:
        return "权限检查"
    if "service" in low:
        return "调度转发"
    if "actioncenter" in low:
        return "请求分发"
    if "adapter" in low:
        return "能力路由"
    if "store" in low:
        return "存储读写"
    return "调用"


def _attach_graph_relations(nodes: list[dict], edges: list[dict], components: list[dict]) -> None:
    by_nid = {n["id"]: n for n in nodes}
    for n in nodes:
        n["callers"] = []
        n["callees"] = []
    for e in edges:
        src = by_nid.get(e["from"])
        dst = by_nid.get(e["to"])
        if not src or not dst:
            continue
        src["callees"].append({"id": dst["id"], "label": dst["label"], "edge_label": e.get("label", ""), "kind": e.get("kind", "call")})
        dst["callers"].append({"id": src["id"], "label": src["label"], "edge_label": e.get("label", ""), "kind": e.get("kind", "call")})

    comp_by_name = {c["name"]: c for c in components}
    comp_by_file: dict[str, dict] = {}
    for c in components:
        for fid in c.get("files") or []:
            comp_by_file[fid] = c
    for n in nodes:
        target_comp = comp_by_name.get(n["label"])
        if not target_comp:
            for fid in n.get("files") or []:
                if fid in comp_by_file:
                    target_comp = comp_by_file[fid]
                    break
        if target_comp:
            target_comp["node_id"] = n["id"]
            target_comp["methods"] = list(n.get("methods") or [])[:4]
            target_comp["callers"] = list(n["callers"])
            target_comp["callees"] = list(n["callees"])


def _sort_nodes_topologically(nodes: list[dict], edges: list[dict]) -> tuple[list[dict], list[str]]:
    """按层内拓扑序排列节点（上游居上、契约/协议沉底），并返回全局入口节点 ID 列表。"""
    if not nodes:
        return [], []
    by_id = {n["id"]: n for n in nodes}
    in_all: dict[str, int] = {n["id"]: 0 for n in nodes}
    out_all: dict[str, int] = {n["id"]: 0 for n in nodes}
    for e in edges:
        fr, to = e["from"], e["to"]
        if fr in by_id and to in by_id and fr != to:
            out_all[fr] += 1
            in_all[to] += 1

    def _prio(n: dict) -> tuple:
        nid = n["id"]
        is_contract_or_proto = 1 if (_CONTRACT_NAME_RE.search(n["label"]) or n.get("kind") == "protocol") else 0
        is_root = 0 if (in_all[nid] == 0 and out_all[nid] > 0) else 1
        is_touches = 0 if n.get("exposure") == "touches_existing" else 1
        return (
            is_contract_or_proto,
            is_root,
            is_touches,
            -out_all[nid],
            -(int(n.get("added", 0)) + int(n.get("deleted", 0))),
            n.get("label", ""),
        )

    ordered: list[dict] = []
    for layer in ("entry", "service", "adapter", "external"):
        layer_nodes = [n for n in nodes if n.get("layer") == layer]
        if not layer_nodes:
            continue
        layer_ids = {n["id"] for n in layer_nodes}
        local_in: dict[str, int] = {nid: 0 for nid in layer_ids}
        local_adj: dict[str, list[str]] = {nid: [] for nid in layer_ids}
        for e in edges:
            fr, to = e["from"], e["to"]
            if fr in layer_ids and to in layer_ids and fr != to:
                local_adj[fr].append(to)
                local_in[to] += 1
        remaining = dict(local_in)
        while remaining:
            ready = [by_id[nid] for nid, deg in remaining.items() if deg == 0]
            if not ready:
                ready = [by_id[nid] for nid in remaining]
            chosen = min(ready, key=_prio)
            cid = chosen["id"]
            ordered.append(chosen)
            remaining.pop(cid, None)
            for nxt in local_adj.get(cid, []):
                if nxt in remaining:
                    remaining[nxt] = max(0, remaining[nxt] - 1)

    extra = [n for n in nodes if n not in ordered]
    ordered.extend(sorted(extra, key=_prio))
    entry_ids = [n["id"] for n in ordered if in_all[n["id"]] == 0 and out_all[n["id"]] > 0]
    if not entry_ids:
        entry_ids = [n["id"] for n in ordered if n.get("layer") == "entry"]
    if not entry_ids and ordered:
        entry_ids = [ordered[0]["id"]]
    return ordered, entry_ids


def build_call_graph(scan_data: dict, brief: dict | None, components: list[dict]) -> dict:
    """构建入口与类调用关系图（优先使用 brief.call_graph，缺省时从静态导入与类型引用自动推断）。"""
    brief = brief or {}
    files = scan_data.get("files", [])
    by_id, by_rel = _resolve_file_lookup(files)
    file_notes = brief.get("files") if isinstance(brief.get("files"), dict) else {}
    comp_by_name = {c["name"]: c for c in components}

    def _format_config_entries(cfg_files: list[dict]) -> list[dict]:
        name_counts: dict[str, int] = {}
        for f in cfg_files:
            bname = Path(f["path"]).name
            name_counts[bname] = name_counts.get(bname, 0) + 1
        configs: list[dict] = []
        for f in cfg_files:
            p = Path(f["path"])
            bname = p.name
            display_name = bname
            if name_counts.get(bname, 0) > 1:
                parent_short = p.parent.name or f["repo"]
                if parent_short.endswith(".lproj"):
                    parent_short = parent_short[:-6] or parent_short
                display_name = f"{parent_short}/{bname}" if parent_short else bname
            fid = f["id"]
            configs.append({
                "file_id": fid,
                "name": display_name,
                "repo": f["repo"],
                "status": f["status"],
                "added": int(f.get("added", 0)),
                "deleted": int(f.get("deleted", 0)),
                "spot_count": len((file_notes.get(fid) or {}).get("spots") or []),
            })
        configs.sort(key=lambda c: (-c["spot_count"], c["repo"], c["name"]))
        return configs

    def _collect_configs(claimed_fids: set[str]) -> list[dict]:
        cfg_files: list[dict] = []
        for f in files:
            if f.get("is_noise") or f["id"] in claimed_fids:
                continue
            ext = Path(f["path"]).suffix.lower()
            if ext not in rg.CODE_SUFFIXES or _is_umbrella_header(f):
                cfg_files.append(f)
        return _format_config_entries(cfg_files)

    raw_cg = brief.get("call_graph")
    if isinstance(raw_cg, dict) and isinstance(raw_cg.get("nodes"), list) and raw_cg.get("nodes"):
        nodes: list[dict] = []
        node_ids: set[str] = set()
        claimed_fids: set[str] = set()
        for raw_n in raw_cg.get("nodes") or []:
            if not isinstance(raw_n, dict):
                continue
            nid = str(raw_n.get("id") or raw_n.get("label") or "").strip()
            label = str(raw_n.get("label") or nid).strip()
            if not nid or nid in node_ids:
                continue
            node_ids.add(nid)
            matched_ids: list[str] = []
            for raw_ref in raw_n.get("files") or []:
                fid = _match_file_key(str(raw_ref).strip(), by_id, by_rel)
                if fid and fid in by_id and fid not in matched_ids:
                    matched_ids.append(fid)
            comp = comp_by_name.get(label) or comp_by_name.get(nid)
            if not matched_ids and comp:
                matched_ids = list(comp.get("files") or [])
            claimed_fids.update(matched_ids)
            matched_files = [by_id[fid] for fid in matched_ids if fid in by_id]
            exposure = str(raw_n.get("exposure") or (comp.get("exposure") if comp else "") or (
                "touches_existing" if any(f.get("status") not in ("added", "untracked") for f in matched_files)
                else ("isolated_new" if matched_files else "external")
            ))
            if exposure not in {"isolated_new", "touches_existing", "external"}:
                exposure = "isolated_new"
            layer = str(raw_n.get("layer") or "").strip()
            if layer not in {"entry", "service", "adapter", "external"}:
                layer = _classify_node_layer(label, matched_files, exposure)
            kind = str(raw_n.get("kind") or "").strip()
            if kind not in {"class", "category", "protocol", "external"}:
                kind = "external" if exposure == "external" else _classify_node_kind(label, matched_files)
            methods = [str(m).strip() for m in (raw_n.get("methods") or []) if str(m).strip()] or _extract_node_methods(matched_files)
            role = str(raw_n.get("role") or (comp.get("role") if comp else "") or "").strip()
            risk = str(raw_n.get("risk") or (comp.get("risk") if comp else "") or "").strip()
            failure_mode = str(raw_n.get("failure_mode") or (comp.get("failure_mode") if comp else "") or "").strip()
            sig_set = {s for f in matched_files for s in (f.get("risk_signals") or [])}
            nodes.append({
                "id": nid,
                "label": label,
                "layer": layer,
                "kind": kind,
                "exposure": exposure,
                "repo": str(raw_n.get("repo") or (matched_files[0]["repo"] if matched_files else "")),
                "subtitle": str(raw_n.get("subtitle") or _short_subtitle(role, methods, exposure)),
                "role": role,
                "risk": risk,
                "failure_mode": failure_mode,
                "files": matched_ids,
                "primary_file_id": _pick_primary_file_id(matched_files),
                "methods": methods[:6],
                "risk_signals": [s for s in rg.RISK_SIGNAL_ORDER if s in sig_set],
                "spot_count": sum(len((file_notes.get(fid) or {}).get("spots") or []) for fid in matched_ids),
                "added": sum(int(f.get("added", 0)) for f in matched_files),
                "deleted": sum(int(f.get("deleted", 0)) for f in matched_files),
            })

        raw_edges = raw_cg.get("edges") if isinstance(raw_cg.get("edges"), list) else []
        edge_map: dict[tuple[str, str], dict] = {}
        for raw_e in raw_edges:
            if not isinstance(raw_e, dict):
                continue
            src_id = str(raw_e.get("from") or "").strip()
            dst_id = str(raw_e.get("to") or "").strip()
            if src_id not in node_ids or dst_id not in node_ids or src_id == dst_id:
                continue
            ekind = str(raw_e.get("kind") or "call").strip()
            if ekind not in _EDGE_KIND_PRIORITY:
                ekind = "call"
            elabel = str(raw_e.get("label") or _infer_edge_label(dst_id, ekind)).strip()
            edge_map[(src_id, dst_id)] = {"from": src_id, "to": dst_id, "label": elabel, "kind": ekind}

        configs: list[dict] = []
        if isinstance(raw_cg.get("configs"), list):
            explicit_cfg_files: list[dict] = []
            seen_cfg: set[str] = set()
            for raw_c in raw_cg["configs"]:
                ref = raw_c.get("file_id") if isinstance(raw_c, dict) else raw_c
                fid = _match_file_key(str(ref).strip(), by_id, by_rel)
                if fid and fid in by_id and fid not in seen_cfg:
                    seen_cfg.add(fid)
                    explicit_cfg_files.append(by_id[fid])
            configs = _format_config_entries(explicit_cfg_files)
        else:
            configs = _collect_configs(claimed_fids)

        edges = list(edge_map.values())
        nodes, entry_ids = _sort_nodes_topologically(nodes, edges)
        _attach_graph_relations(nodes, edges, components)
        return {"nodes": nodes, "edges": edges, "configs": configs, "entry_ids": entry_ids, "auto_generated": False}

    # 自动推断模式：从 components + 变更源码文件构建类调用图
    nodes = []
    node_buckets: dict[str, dict] = {}
    claimed_fids: set[str] = set()

    for comp in components:
        fids = [fid for fid in (comp.get("files") or []) if fid in by_id]
        if not fids:
            continue
        matched_files = [by_id[fid] for fid in fids]
        # 仅当组件至少包含一个源码文件且非纯伞头文件时作为调用类节点
        code_files = [f for f in matched_files if Path(f["path"]).suffix.lower() in rg.CODE_SUFFIXES and not _is_umbrella_header(f)]
        if not code_files:
            continue
        claimed_fids.update(fids)
        nid = comp["name"]
        node_buckets[nid] = {
            "id": nid,
            "label": comp["name"],
            "exposure": comp.get("exposure") or "isolated_new",
            "role": comp.get("role") or "",
            "risk": comp.get("risk") or "",
            "failure_mode": comp.get("failure_mode") or "",
            "files": fids,
            "matched_files": matched_files,
        }

    extra_buckets: dict[tuple[str, str], list[str]] = {}
    for f in files:
        if f.get("is_noise") or f["id"] in claimed_fids:
            continue
        ext = Path(f["path"]).suffix.lower()
        if ext not in rg.CODE_SUFFIXES or _is_umbrella_header(f):
            continue
        stem = _infer_component_stem(f["path"])
        extra_buckets.setdefault((f["repo"], stem), []).append(f["id"])

    for (_repo, stem), fids in extra_buckets.items():
        if stem in node_buckets:
            continue
        claimed_fids.update(fids)
        matched_files = [by_id[fid] for fid in fids]
        whys = [str((file_notes.get(fid) or {}).get("why") or "").strip() for fid in fids]
        whys = [w for w in dict.fromkeys(whys) if w]
        evds = [str((file_notes.get(fid) or {}).get("evidence") or (file_notes.get(fid) or {}).get("watch") or "").strip() for fid in fids]
        evds = [e for e in dict.fromkeys(evds) if e]
        exp = "touches_existing" if any(f.get("status") not in ("added", "untracked") for f in matched_files) else "isolated_new"
        node_buckets[stem] = {
            "id": stem,
            "label": stem,
            "exposure": exp,
            "role": "；".join(whys[:2]),
            "risk": "",
            "failure_mode": "；".join(evds[:2]),
            "files": fids,
            "matched_files": matched_files,
        }

    node_imports: dict[str, set[str]] = {}
    node_types: dict[str, set[str]] = {}
    node_text: dict[str, str] = {}
    for nid, info in node_buckets.items():
        matched_files = info["matched_files"]
        methods = _extract_node_methods(matched_files)
        kind = _classify_node_kind(info["label"], matched_files)
        layer = _classify_node_layer(info["label"], matched_files, info["exposure"])
        sig_set = {s for f in matched_files for s in (f.get("risk_signals") or [])}
        nodes.append({
            "id": nid,
            "label": info["label"],
            "layer": layer,
            "kind": kind,
            "exposure": info["exposure"],
            "repo": matched_files[0]["repo"] if matched_files else "",
            "subtitle": _short_subtitle(info["role"], methods, info["exposure"]),
            "role": info["role"],
            "risk": info["risk"],
            "failure_mode": info["failure_mode"],
            "files": info["files"],
            "primary_file_id": _pick_primary_file_id(matched_files),
            "methods": methods,
            "risk_signals": [s for s in rg.RISK_SIGNAL_ORDER if s in sig_set],
            "spot_count": sum(len((file_notes.get(fid) or {}).get("spots") or []) for fid in info["files"]),
            "added": sum(int(f.get("added", 0)) for f in matched_files),
            "deleted": sum(int(f.get("deleted", 0)) for f in matched_files),
        })
        imps: set[str] = set()
        types: set[str] = set()
        chunks: list[str] = []
        for f in matched_files:
            imps.update(f.get("imports") or [])
            types.update(f.get("mentioned_types") or [])
            for h in f.get("hunks") or []:
                for ln in h.get("lines") or []:
                    if ln.get("type") in ("add", "ctx"):
                        chunks.append(ln.get("text") or "")
        node_imports[nid] = imps
        node_types[nid] = types
        node_text[nid] = "\n".join(chunks)

    # 推断有向边（严格防误连）
    edge_map: dict[tuple[str, str], dict] = {}

    def _put_edge(src_id: str, dst_id: str, kind: str, label: str = "") -> None:
        if src_id == dst_id:
            return
        cur = edge_map.get((src_id, dst_id))
        if cur and _EDGE_KIND_PRIORITY.get(cur["kind"], 9) <= _EDGE_KIND_PRIORITY.get(kind, 9):
            return
        edge_map[(src_id, dst_id)] = {
            "from": src_id,
            "to": dst_id,
            "label": label or _infer_edge_label(dst_id, kind),
            "kind": kind,
        }

    # 提取 Category 特有方法名（用于检测跨类的字符串/selector 调度关联，过滤通用名防误连）
    cat_methods: dict[str, list[str]] = {}
    for n in nodes:
        if n["kind"] == "category":
            ms = []
            for m in n.get("methods") or []:
                clean_m = re.sub(r"^[-+]\s*", "", m).split(":")[0].strip()
                if len(clean_m) >= 8 and clean_m not in _COMMON_METHOD_STOPWORDS and not clean_m.startswith(("init", "handle")):
                    ms.append(clean_m)
            cat_methods[n["id"]] = ms

    for a in nodes:
        aid = a["id"]
        a_imps = node_imports.get(aid, set())
        a_types = node_types.get(aid, set())
        a_txt = node_text.get(aid, "")
        for b in nodes:
            bid = b["id"]
            if aid == bid:
                continue
            blabel = b["label"]
            # Category 归属边：Base -> Base+Cat，绝不反向连 Cat -> Base
            if b["kind"] == "category" and blabel.startswith(a["label"] + "+"):
                _put_edge(aid, bid, "extends", "分类扩展")
                continue
            if a["kind"] == "category" and a["label"].startswith(blabel + "+"):
                continue

            hit = False
            b_stems = {Path(by_id[fid]["path"]).stem for fid in b["files"] if fid in by_id}
            if a_imps & b_stems or blabel in a_imps:
                hit = True
            elif b["kind"] != "category" and (blabel in a_types or re.search(rf"(?<![A-Za-z0-9_]){re.escape(blabel)}(?![A-Za-z0-9_])", a_txt)):
                hit = True
            elif b["kind"] == "category":
                for meth in cat_methods.get(bid, []):
                    if re.search(rf"(?<![A-Za-z0-9_]){re.escape(meth)}(?![A-Za-z0-9_])", a_txt):
                        hit = True
                        break
            if hit:
                if _CONTRACT_NAME_RE.search(blabel):
                    ekind = "contract"
                elif b["kind"] == "protocol":
                    ekind = "protocol"
                else:
                    ekind = "call"
                _put_edge(aid, bid, ekind)

    # 检测外部系统边界节点（仅在被至少一个类引用且图规模适中时挂载）
    if len(nodes) <= 14:
        existing_ids = {n["id"] for n in nodes}
        for ext_id, ext_sub, tokens in _EXTERNAL_SYSTEM_BOUNDARIES:
            if ext_id in existing_ids:
                continue
            referrers: list[str] = []
            for n in nodes:
                nid = n["id"]
                corpus_tokens = node_imports.get(nid, set()) | node_types.get(nid, set())
                if (corpus_tokens & set(tokens)) or any(t in node_text.get(nid, "") for t in tokens):
                    referrers.append(nid)
            if referrers:
                non_proto = [nid for nid in referrers if next((x["kind"] for x in nodes if x["id"] == nid), "") != "protocol"]
                chosen_refs = non_proto or referrers
                nodes.append({
                    "id": ext_id,
                    "label": ext_id,
                    "layer": "external",
                    "kind": "external",
                    "exposure": "external",
                    "repo": "System",
                    "subtitle": ext_sub,
                    "role": f"系统 API：{ext_sub}",
                    "risk": "",
                    "failure_mode": "",
                    "files": [],
                    "primary_file_id": "",
                    "methods": [],
                    "risk_signals": [],
                    "spot_count": 0,
                    "added": 0,
                    "deleted": 0,
                })
                for src_id in chosen_refs[:4]:
                    _put_edge(src_id, ext_id, "call", "系统 API")

    edges = list(edge_map.values())
    nodes, entry_ids = _sort_nodes_topologically(nodes, edges)
    configs = _collect_configs(claimed_fids)
    _attach_graph_relations(nodes, edges, components)
    return {"nodes": nodes, "edges": edges, "configs": configs, "entry_ids": entry_ids, "auto_generated": True}


def merge_brief_and_scan(scan_data: dict, raw_brief: dict | None, title_override: str | None = None) -> tuple[dict, list[dict], dict]:
    """将作者讲解 brief 与扫码结构合并，计算分组顺序、重点圈注统计与核心文件解释覆盖度。"""
    brief = dict(raw_brief or {})
    if title_override:
        brief["title"] = title_override
    brief["verification_status"] = _infer_verification_status(brief)

    files = scan_data.get("files", [])
    by_id, by_rel = _resolve_file_lookup(files)

    # 规范化 brief.files 索引为 canonical file_id，并规范化 spots / priority
    raw_file_notes = brief.get("files") if isinstance(brief.get("files"), dict) else {}
    norm_file_notes: dict[str, dict] = {}
    for k, note in raw_file_notes.items():
        if not isinstance(note, dict):
            continue
        item = dict(note)
        spots = _normalize_spots(item.get("spots"))
        if spots:
            item["spots"] = spots
            item["priority"] = "focus"
        else:
            item["spots"] = []
            item["priority"] = "focus" if item.get("priority") == "focus" else "normal"
        fid = _match_file_key(k, by_id, by_rel)
        if fid:
            norm_file_notes[fid] = item
        else:
            norm_file_notes[k] = item
    brief["files"] = norm_file_notes

    # 按 brief.groups 分组，未归组核心文件归入默认核心组，噪音文件归入底部配置组
    assigned: set[str] = set()
    groups: list[dict] = []
    raw_groups = brief.get("groups") if isinstance(brief.get("groups"), list) else []
    for idx, g in enumerate(raw_groups, start=1):
        if not isinstance(g, dict):
            continue
        gid = str(g.get("id") or f"g{idx}")
        gtitle = str(g.get("title") or f"分组 {idx}")
        gsummary = str(g.get("summary") or "")
        fids: list[str] = []
        for raw_fk in g.get("files", []):
            fid = _match_file_key(str(raw_fk), by_id, by_rel)
            if fid and fid not in assigned and not by_id[fid]["is_noise"]:
                assigned.add(fid)
                fids.append(fid)
        if fids:
            focus_files = [fid for fid in fids if norm_file_notes.get(fid, {}).get("priority") == "focus"]
            focus_spots = sum(len(norm_file_notes.get(fid, {}).get("spots", [])) for fid in fids)
            groups.append({
                "id": gid,
                "index": len(groups) + 1,
                "title": gtitle,
                "summary": gsummary,
                "is_noise": False,
                "file_ids": fids,
                "focus_file_count": len(focus_files),
                "focus_spot_count": focus_spots,
            })

    ungrouped_core = [f["id"] for f in files if not f["is_noise"] and f["id"] not in assigned]
    if ungrouped_core:
        focus_files = [fid for fid in ungrouped_core if norm_file_notes.get(fid, {}).get("priority") == "focus"]
        focus_spots = sum(len(norm_file_notes.get(fid, {}).get("spots", [])) for fid in ungrouped_core)
        groups.append({
            "id": "ungrouped-core",
            "index": len(groups) + 1,
            "title": "核心改动" if not groups else "其他未分组核心改动",
            "summary": "尚未在分组导读中归类的核心源码与配置文件。",
            "is_noise": False,
            "file_ids": ungrouped_core,
            "focus_file_count": len(focus_files),
            "focus_spot_count": focus_spots,
        })

    noise_ids = [f["id"] for f in files if f["is_noise"]]
    if noise_ids:
        groups.append({
            "id": "engineering-noise",
            "index": len(groups) + 1,
            "title": "工程配置与低信噪比（默认折叠）",
            "summary": "工程索引、Scheme 或锁文件等配置变更，默认折叠以突出核心业务逻辑。",
            "is_noise": True,
            "file_ids": noise_ids,
            "focus_file_count": 0,
            "focus_spot_count": 0,
        })

    core_files = [f for f in files if not f["is_noise"]]
    missing_files: list[str] = []
    questionable_files: list[str] = []
    explained = 0
    for f in core_files:
        info = norm_file_notes.get(f["id"])
        why = str(info.get("why", "")).strip() if isinstance(info, dict) else ""
        if why:
            explained += 1
        else:
            missing_files.append(f["id"])
        if isinstance(info, dict) and info.get("self_check") in ("questionable", "removable"):
            questionable_files.append(f["id"])

    coverage = {
        "core_total": len(core_files),
        "explained": explained,
        "missing_files": missing_files,
        "questionable_files": questionable_files,
    }
    return brief, groups, coverage


def render_decision_markdown(session: dict) -> str:
    """将结构化评审会话渲染为可读可检索的 Markdown 决策日志。"""
    brief = session.get("brief", {})
    scan = session.get("scan", {})
    cov = session.get("coverage", {})
    by_id = {f["id"]: f for f in scan.get("files", [])}
    file_notes = brief.get("files", {})

    title = brief.get("title") or f"{session['workspace_name']} 评审记录"
    lines = [
        f"# {title}",
        "",
        f"- **Session**: `{session['session_id']}`",
        f"- **Workspace**: `{session['workspace_root']}` (`{scan.get('mode', '')}`)",
        f"- **Round**: {session.get('round', 1)} | **Updated**: {session.get('updated_at', '')}",
        f"- **Scale**: {scan.get('file_count', 0)} 文件（核心 {scan.get('core_file_count', 0)}），`+{scan.get('added', 0)} / -{scan.get('deleted', 0)}`",
        f"- **解释覆盖率**: {cov.get('explained', 0)} / {cov.get('core_total', 0)}",
        "",
        "## 整体目标与设计",
        f"- **目标**: {brief.get('goal') or '（未填写）'}",
    ]
    if brief.get("design"):
        lines.append(f"- **思路**: {brief['design']}")
    if brief.get("tradeoffs"):
        lines.append("- **关键取舍**:")
        for t in brief["tradeoffs"]:
            if isinstance(t, dict):
                lbl = str(t.get("label") or "").strip()
                det = str(t.get("detail") or "").strip()
                lines.append(f"  - **{lbl}**：{det}" if lbl else f"  - {det}")
            else:
                lines.append(f"  - {t}")
    if brief.get("verification"):
        lines.append(f"- **验证**: {brief['verification']} (`{brief.get('verification_status', 'unverified')}`)")

    lines.extend(["", "## 仓库快照"])
    for r in scan.get("repos", []):
        lines.append(f"- `{r['name']}` (`{r['branch']}` @ `{r['head']}`): {r['file_count']} 文件 (`+{r['added']} / -{r['deleted']}`)")

    components = session.get("components") or []
    if components:
        lines.extend(["", "## 新增核心类总览"])
        for comp in components:
            sigs = ", ".join(comp.get("risk_signals") or []) or "无静态信号"
            lines.append(
                f"- **{comp['name']}**（{comp['file_count']} 文件，+{comp['added']}/-{comp['deleted']} · 风险信号: {sigs}）：{comp.get('role') or '（待补充职责）'}"
            )
            if comp.get("risk"):
                lines.append(f"  - 重点风险: {comp['risk']}")
            if comp.get("failure_mode"):
                lines.append(f"  - 失败兜底与风险面: {comp['failure_mode']}")

    lines.extend(["", "## 分组讲解与逐文件决策"])
    for g in session.get("groups", []):
        lines.append(f"### {g.get('index', '')}. {g.get('title', '')}")
        if g.get("summary"):
            lines.append(f"> {g['summary']}")
        for fid in g.get("file_ids", []):
            f = by_id.get(fid)
            if not f:
                continue
            info = file_notes.get(fid) or {}
            why = info.get("why") or ("（工程配置噪音）" if f["is_noise"] else "（⚠️ 未填写修改理由）")
            focus_tag = " [★ 重点审阅]" if info.get("priority") == "focus" else ""
            lines.append(f"- **`{fid}`** [`{f['status']}` +{f['added']}/-{f['deleted']}]{focus_tag}: {why}")
            if info.get("evidence"):
                lines.append(f"  - 设计依据: {info['evidence']}")
            if info.get("watch"):
                lines.append(f"  - 关注点: {info['watch']}")
            for sp in info.get("spots", []):
                rng = f"L{sp['start_line']}" if sp["end_line"] == sp["start_line"] else f"L{sp['start_line']}-L{sp['end_line']}"
                lines.append(f"  - 圈注 `{rng}` · {sp.get('title') or '重点片段'}: {sp.get('why') or ''}")
                if sp.get("evidence"):
                    lines.append(f"    - 依据: {sp['evidence']}")
                if sp.get("ask"):
                    lines.append(f"    - 需确认: {sp['ask']}")

    comments = session.get("comments", [])
    lines.extend(["", f"## 行级评论与解决记录（共 {len(comments)} 条）"])
    if not comments:
        lines.append("- 暂无评审评论。")
    for c in comments:
        loc = f"{c.get('file_id')}:{c.get('line')}" if c.get("line") else c.get("file_id", "")
        lines.append(f"- **[{c['id']}][{c.get('status')}][{c.get('severity')}]** `{loc}` ({c.get('created_at', '')})")
        lines.append(f"  - 评论: {c.get('text')}")
        if c.get("snippet"):
            lines.append(f"  - 代码: `{c['snippet']}`")
        for rep in c.get("replies", []):
            lines.append(f"  - {rep.get('author', 'ai')} ({rep.get('created_at', '')}): {rep.get('text')}")

    return "\n".join(lines) + "\n"


def _file_diff_hash(file_rec: dict) -> str:
    payload = [
        file_rec.get("status"),
        file_rec.get("added"),
        file_rec.get("deleted"),
        [[ln["type"], ln["text"]] for h in file_rec.get("hunks", []) for ln in h.get("lines", [])],
    ]
    return hashlib.sha1(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def _compute_file_hashes(scan_data: dict) -> dict[str, str]:
    return {f["id"]: _file_diff_hash(f) for f in scan_data.get("files", []) if f.get("id")}


def _compute_round_delta(
    prev_session: dict | None,
    new_hashes: dict[str, str],
    reviewed_files: dict[str, bool],
) -> tuple[dict, dict[str, bool]]:
    """计算本轮相对上一轮的变更文件，并将被重改的已审文件自动标脏。"""
    rev = dict(reviewed_files or {})
    if prev_session is None:
        return {"changed_files": [], "stale_reviewed": []}, rev
    prev_hashes = prev_session.get("file_hashes")
    if not isinstance(prev_hashes, dict) or not prev_hashes:
        prev_hashes = _compute_file_hashes(prev_session.get("scan") or {})
    changed_files = [fid for fid, h in new_hashes.items() if prev_hashes.get(fid) != h]
    stale_reviewed: list[str] = []
    for fid in changed_files:
        if rev.get(fid) is True:
            stale_reviewed.append(fid)
            rev[fid] = False
    return {"changed_files": changed_files, "stale_reviewed": stale_reviewed}, rev


def _diff_fingerprint(scan_data: dict) -> str:
    compact = [
        {
            "id": f["id"],
            "status": f["status"],
            "added": f["added"],
            "deleted": f["deleted"],
            "hunks": [[ln["type"], ln["text"]] for h in f.get("hunks", []) for ln in h.get("lines", [])],
        }
        for f in scan_data.get("files", [])
    ]
    return hashlib.sha1(json.dumps(compact, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _upsert_global_index(log_root: Path, session: dict, md_path: Path) -> None:
    index_path = log_root.resolve() / "INDEX.jsonl"
    existing: dict[str, dict] = {}
    if index_path.is_file():
        for ln in index_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not ln.strip():
                continue
            try:
                rec = json.loads(ln)
                if isinstance(rec, dict) and rec.get("session_id"):
                    existing[rec["session_id"]] = rec
            except json.JSONDecodeError:
                continue

    comments = session.get("comments", [])
    brief = session.get("brief", {})
    scan = session.get("scan", {})
    entry = {
        "session_id": session["session_id"],
        "workspace_name": session["workspace_name"],
        "workspace_root": session["workspace_root"],
        "title": brief.get("title") or session["workspace_name"],
        "summary": brief.get("goal") or brief.get("design") or "",
        "repos": [r["name"] for r in scan.get("repos", [])],
        "files": [f["id"] for f in scan.get("files", []) if not f.get("is_noise")][:200],
        "open_comments": sum(1 for c in comments if c.get("status") == "open"),
        "fixed_comments": sum(1 for c in comments if c.get("status") == "fixed"),
        "resolved_comments": sum(1 for c in comments if c.get("status") == "resolved"),
        "updated_at": session["updated_at"],
        "md_path": str(md_path),
    }
    existing[session["session_id"]] = entry
    rows = sorted(existing.values(), key=lambda r: r.get("updated_at", ""), reverse=True)
    _atomic_write_text(
        index_path,
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + ("\n" if rows else ""),
    )


def annotations_file_path(log_root: Path, root: Path, sid: str) -> Path:
    return workspace_store_dir(log_root, root) / "sessions" / f"{sid}.annotations.json"


def build_annotations_payload(session: dict) -> dict:
    return {
        "schema": ANNOTATIONS_SCHEMA,
        "session_id": session.get("session_id", ""),
        "workspace_root": session.get("workspace_root", ""),
        "updated_at": session.get("updated_at") or now_iso(),
        "reviewed_files": dict(session.get("reviewed_files") or {}),
        "comments": list(session.get("comments") or []),
    }


def load_annotations(log_root: Path, root: Path, sid: str) -> dict | None:
    ann_path = annotations_file_path(log_root, root, sid)
    if not ann_path.is_file():
        return None
    try:
        data = json.loads(ann_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _next_comment_id_num(comments: list[dict]) -> int:
    max_num = 0
    for c in comments:
        m = re.match(r"^c_(\d+)$", str(c.get("id", "")))
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def merge_annotations_into_session(session: dict, ann: dict) -> dict[str, int]:
    """将外部/离线批注文件（评论与已审进度）无损合并进会话。"""
    if not isinstance(ann, dict):
        raise ValueError("批注文件内容必须是 JSON 对象")

    rev_map = session.setdefault("reviewed_files", {})
    reviewed_merged = 0
    raw_rev = ann.get("reviewed_files")
    if isinstance(raw_rev, dict):
        for fid, val in raw_rev.items():
            key = str(fid).strip()
            if not key:
                continue
            bval = bool(val)
            if rev_map.get(key) != bval:
                reviewed_merged += 1
            rev_map[key] = bval

    comments = session.setdefault("comments", [])
    by_id: dict[str, int] = {
        str(c["id"]): idx for idx, c in enumerate(comments) if isinstance(c, dict) and c.get("id")
    }
    next_num = _next_comment_id_num(comments)
    added_comments = 0
    updated_comments = 0

    for raw in ann.get("comments") or []:
        if not isinstance(raw, dict):
            continue
        file_id = str(raw.get("file_id") or "").strip()
        text = str(raw.get("text") or "").strip()
        if not file_id or not text:
            continue
        cid = str(raw.get("id") or "").strip()
        sev = str(raw.get("severity") or "suggest")
        if sev not in VALID_SEVERITIES:
            sev = "suggest"
        st = str(raw.get("status") or "open")
        if st not in VALID_COMMENT_STATUSES:
            st = "open"
        side = "old" if raw.get("side") == "old" else "new"
        try:
            line = int(raw["line"]) if raw.get("line") not in (None, "", 0) else None
        except (TypeError, ValueError):
            line = None
        if line is not None and line <= 0:
            line = None
        try:
            end_line = int(raw["end_line"]) if raw.get("end_line") not in (None, "", 0) else line
        except (TypeError, ValueError):
            end_line = line
        replies = [
            {
                "author": str(r.get("author") or "user"),
                "text": str(r.get("text") or "").strip(),
                "created_at": str(r.get("created_at") or now_iso()),
            }
            for r in (raw.get("replies") or [])
            if isinstance(r, dict) and str(r.get("text") or "").strip()
        ]
        now = now_iso()

        if cid and cid in by_id:
            cur = comments[by_id[cid]]
            same_anchor = (
                cur.get("file_id") == file_id
                and cur.get("line") == line
                and (cur.get("side") or "new") == side
            )
            if same_anchor:
                inc_ts = str(raw.get("updated_at") or "")
                cur_ts = str(cur.get("updated_at") or "")
                changed = False
                if inc_ts >= cur_ts and st != cur.get("status"):
                    cur["status"] = st
                    changed = True
                if inc_ts >= cur_ts and text != cur.get("text"):
                    cur["text"] = text
                    changed = True
                seen_reps = {
                    (r.get("author"), r.get("created_at"), r.get("text"))
                    for r in (cur.get("replies") or [])
                }
                for rep in replies:
                    sig = (rep["author"], rep["created_at"], rep["text"])
                    if sig not in seen_reps:
                        cur.setdefault("replies", []).append(rep)
                        seen_reps.add(sig)
                        changed = True
                if changed:
                    cur["updated_at"] = max(inc_ts, cur_ts, now)
                    updated_comments += 1
                continue
            # 不同位置发生了 ID 冲突（如离线与服务端并行编号），重新分配新 ID
            cid = f"c_{next_num:03d}"
            next_num += 1
        elif not re.match(r"^c_\d+$", cid):
            cid = f"c_{next_num:03d}"
            next_num += 1

        new_item = {
            "id": cid,
            "repo": str(raw.get("repo") or ""),
            "file_id": file_id,
            "side": side,
            "line": line,
            "end_line": end_line,
            "snippet": str(raw.get("snippet") or "")[:200],
            "severity": sev,
            "status": st,
            "author": str(raw.get("author") or "user"),
            "text": text,
            "created_at": str(raw.get("created_at") or now),
            "updated_at": str(raw.get("updated_at") or now),
            "replies": replies,
        }
        by_id[cid] = len(comments)
        comments.append(new_item)
        added_comments += 1

    session["updated_at"] = max(
        str(session.get("updated_at") or ""),
        str(ann.get("updated_at") or ""),
        now_iso(),
    )
    return {
        "added_comments": added_comments,
        "updated_comments": updated_comments,
        "reviewed_merged": reviewed_merged,
    }


def save_session(log_root: Path, root: Path, session: dict) -> dict[str, str]:
    """将画板（JSON / HTML / Markdown）与独立批注（.annotations.json）原子落盘，并更新索引。"""
    ws_dir = workspace_store_dir(log_root, root)
    sessions_dir = ws_dir / "sessions"
    sid = session["session_id"]
    json_path = sessions_dir / f"{sid}.json"
    ann_path = annotations_file_path(log_root, root, sid)
    md_path = sessions_dir / f"{sid}.md"
    html_path = sessions_dir / f"{sid}.html"

    pr_md = rg.render_pr_markdown(session["scan"], session.get("brief"), session.get("comments"))
    md_text = render_decision_markdown(session)
    html_text = rh.render_review_html(session, api_enabled=False, pr_markdown=pr_md)

    _atomic_write_json(json_path, session)
    _atomic_write_json(ann_path, build_annotations_payload(session))
    _atomic_write_text(md_path, md_text)
    _atomic_write_text(html_path, html_text)
    _atomic_write_json(
        ws_dir / "latest.json",
        {
            "latest_session_id": sid,
            "workspace_root": str(root.resolve()),
            "workspace_name": root.resolve().name,
            "updated_at": session["updated_at"],
        },
    )
    _upsert_global_index(log_root, session, md_path)
    return {
        "json": str(json_path),
        "annotations": str(ann_path),
        "md": str(md_path),
        "html": str(html_path),
    }


def resolve_session_id(log_root: Path, root: Path, explicit_session: str | None = None) -> str:
    ws_dir = workspace_store_dir(log_root, root)
    if explicit_session:
        return explicit_session
    latest_path = ws_dir / "latest.json"
    if latest_path.is_file():
        data = json.loads(latest_path.read_text(encoding="utf-8"))
        sid = data.get("latest_session_id")
        if sid:
            return sid
    raise RuntimeError(f"当前工作区尚无评审记录，请先运行 build 或打开评审会：{root}")


def load_session(log_root: Path, root: Path, explicit_session: str | None = None) -> dict:
    sid = resolve_session_id(log_root, root, explicit_session)
    json_path = workspace_store_dir(log_root, root) / "sessions" / f"{sid}.json"
    if not json_path.is_file():
        raise RuntimeError(f"找不到评审会话：{json_path}")
    session = json.loads(json_path.read_text(encoding="utf-8"))
    ann = load_annotations(log_root, root, sid)
    if ann is not None:
        if isinstance(ann.get("reviewed_files"), dict):
            session["reviewed_files"] = dict(ann["reviewed_files"])
        if isinstance(ann.get("comments"), list):
            session["comments"] = list(ann["comments"])
        if ann.get("updated_at"):
            session["updated_at"] = max(str(session.get("updated_at") or ""), str(ann["updated_at"]))
    return session


def build_or_update_session(
    root: Path,
    *,
    base: str | None = None,
    brief_path: Path | None = None,
    session_id: str | None = None,
    title: str | None = None,
    log_root: Path | None = None,
) -> tuple[dict, dict[str, str]]:
    resolved_root = root.resolve()
    resolved_log = (log_root or default_log_root()).resolve()
    _, repos = rg.discover_repos(resolved_root)
    ensure_outside_workspace_and_repos(resolved_log, resolved_root, repos)

    scan_data = rg.collect_workspace_diff(resolved_root, base=base)

    raw_brief: dict | None = None
    if brief_path is not None:
        raw_brief = json.loads(brief_path.read_text(encoding="utf-8"))
        if not isinstance(raw_brief, dict):
            raise RuntimeError("brief JSON 顶层必须是对象")

    prev_session: dict | None = None
    if session_id:
        prev_path = workspace_store_dir(resolved_log, resolved_root) / "sessions" / f"{session_id}.json"
        if prev_path.is_file():
            prev_session = json.loads(prev_path.read_text(encoding="utf-8"))
            prev_ann = load_annotations(resolved_log, resolved_root, session_id)
            if prev_ann is not None:
                if isinstance(prev_ann.get("reviewed_files"), dict):
                    prev_session["reviewed_files"] = dict(prev_ann["reviewed_files"])
                if isinstance(prev_ann.get("comments"), list):
                    prev_session["comments"] = list(prev_ann["comments"])

    if raw_brief is None and prev_session is not None:
        raw_brief = prev_session.get("brief")

    brief, groups, coverage = merge_brief_and_scan(scan_data, raw_brief, title_override=title)
    focus_summary = compute_focus_summary(scan_data.get("files", []), brief)
    components = normalize_components(scan_data.get("files", []), brief)
    call_graph = build_call_graph(scan_data, brief, components)
    new_hashes = _compute_file_hashes(scan_data)
    prev_rev = dict(prev_session.get("reviewed_files", {})) if prev_session else {}
    round_delta, reviewed_files = _compute_round_delta(prev_session, new_hashes, prev_rev)
    now = now_iso()
    sid = session_id or f"{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}-{_safe_slug(resolved_root.name)}"

    session = {
        "schema": SCHEMA,
        "session_id": sid,
        "created_at": prev_session["created_at"] if prev_session else now,
        "updated_at": now,
        "round": (int(prev_session.get("round", 1)) + 1) if prev_session else 1,
        "workspace_root": str(resolved_root),
        "workspace_name": resolved_root.name,
        "mode": scan_data["mode"],
        "base": scan_data["base"],
        "diff_fingerprint": _diff_fingerprint(scan_data),
        "file_hashes": new_hashes,
        "round_delta": round_delta,
        "brief": brief,
        "scan": scan_data,
        "groups": groups,
        "coverage": coverage,
        "focus_summary": focus_summary,
        "components": components,
        "call_graph": call_graph,
        "reviewed_files": reviewed_files,
        "comments": list(prev_session.get("comments", [])) if prev_session else [],
    }
    paths = save_session(resolved_log, resolved_root, session)
    return session, paths


def add_comment(session: dict, payload: dict) -> dict:
    file_id = str(payload.get("file_id") or "").strip()
    text = str(payload.get("text") or "").strip()
    if not file_id or not text:
        raise ValueError("file_id 和 text 不能为空")
    severity = str(payload.get("severity") or "suggest")
    if severity not in VALID_SEVERITIES:
        severity = "suggest"
    side = "old" if payload.get("side") == "old" else "new"
    line_raw = payload.get("line")
    line = int(line_raw) if line_raw is not None and int(line_raw) > 0 else None
    end_raw = payload.get("end_line")
    end_line = int(end_raw) if end_raw is not None and int(end_raw) > 0 else line

    existing_nums = []
    for c in session.get("comments", []):
        m = re.match(r"^c_(\d+)$", str(c.get("id", "")))
        if m:
            existing_nums.append(int(m.group(1)))
    next_num = max(existing_nums, default=0) + 1
    now = now_iso()
    comment = {
        "id": f"c_{next_num:03d}",
        "repo": str(payload.get("repo") or ""),
        "file_id": file_id,
        "side": side,
        "line": line,
        "end_line": end_line,
        "snippet": str(payload.get("snippet") or "")[:200],
        "severity": severity,
        "status": "open",
        "author": "user",
        "text": text,
        "created_at": now,
        "updated_at": now,
        "replies": [],
    }
    session.setdefault("comments", []).append(comment)
    session["updated_at"] = now
    return comment


def update_comment(session: dict, comment_id: str, patch: dict) -> dict:
    for c in session.get("comments", []):
        if c.get("id") != comment_id:
            continue
        now = now_iso()
        if "status" in patch:
            st = str(patch["status"])
            if st not in VALID_COMMENT_STATUSES:
                raise ValueError(f"非法状态：{st}")
            c["status"] = st
        if "text" in patch and str(patch["text"]).strip():
            c["text"] = str(patch["text"]).strip()
        if "reply" in patch and isinstance(patch["reply"], dict):
            rep_text = str(patch["reply"].get("text") or "").strip()
            if rep_text:
                c.setdefault("replies", []).append({
                    "author": str(patch["reply"].get("author") or "ai"),
                    "text": rep_text,
                    "created_at": now,
                })
        c["updated_at"] = now
        session["updated_at"] = now
        return c
    raise KeyError(f"未找到评论：{comment_id}")


def search_history(
    log_root: Path,
    query: str = "",
    *,
    root: Path | None = None,
    file_filter: str = "",
    scope: str = "all",
    limit: int = 20,
) -> list[dict]:
    index_path = log_root.resolve() / "INDEX.jsonl"
    if not index_path.is_file():
        return []
    ws_target = str(root.resolve()) if root is not None else ""
    q_low = query.strip().lower()
    f_low = file_filter.strip().lower()
    hits: list[dict] = []

    for ln in index_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not ln.strip():
            continue
        try:
            rec = json.loads(ln)
        except json.JSONDecodeError:
            continue
        if scope == "workspace" and ws_target and rec.get("workspace_root") != ws_target:
            continue
        if f_low and not any(f_low in fp.lower() for fp in rec.get("files", [])):
            continue
        if q_low:
            haystack = " ".join([
                str(rec.get("title", "")),
                str(rec.get("summary", "")),
                str(rec.get("workspace_name", "")),
                " ".join(rec.get("repos", [])),
                " ".join(rec.get("files", [])),
            ]).lower()
            matched = q_low in haystack
            if not matched:
                md_p = Path(rec.get("md_path", ""))
                if md_p.is_file() and q_low in md_p.read_text(encoding="utf-8", errors="replace").lower():
                    matched = True
            if not matched:
                continue
        hits.append(rec)
        if len(hits) >= limit:
            break
    return hits


class WorkbenchServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address, handler_cls, *, root: Path, log_root: Path, session_id: str):
        self.ws_root = root.resolve()
        self.log_root = log_root.resolve()
        self.session_id = session_id
        super().__init__(server_address, handler_cls)


class WorkbenchHandler(BaseHTTPRequestHandler):
    server_version = "CodeReviewWorkbench/1.0"

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _origin_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin or origin == "null":
            return True
        port = self.server.server_port
        return origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    def _send_bytes(self, body: bytes, content_type: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: object, status: HTTPStatus = HTTPStatus.OK) -> None:
        self._send_bytes(
            json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
            "application/json; charset=utf-8",
            status,
        )

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return data

    def _load(self) -> dict:
        return load_session(self.server.log_root, self.server.ws_root, self.server.session_id)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        qs = parse_qs(parsed.query)

        if path == "/":
            with LOCK:
                session = self._load()
            pr_md = rg.render_pr_markdown(session["scan"], session.get("brief"), session.get("comments"))
            page = rh.render_review_html(session, api_enabled=True, pr_markdown=pr_md)
            self._send_bytes(page.encode("utf-8"), "text/html; charset=utf-8")
            return

        if path == "/api/health":
            self._send_json({
                "status": "ok",
                "schema": SCHEMA,
                "session_id": self.server.session_id,
                "workspace": str(self.server.ws_root),
                "port": self.server.server_port,
                "log_dir": str(self.server.log_root),
            })
            return

        if path == "/api/state":
            with LOCK:
                self._send_json(self._load())
            return

        if path == "/api/comments":
            with LOCK:
                session = self._load()
            cmts = session.get("comments", [])
            self._send_json({
                "comments": cmts,
                "counts": {
                    "open": sum(1 for c in cmts if c.get("status") == "open"),
                    "fixed": sum(1 for c in cmts if c.get("status") == "fixed"),
                    "resolved": sum(1 for c in cmts if c.get("status") == "resolved"),
                },
            })
            return

        if path == "/api/history":
            q = qs.get("q", [""])[0]
            scope = qs.get("scope", ["workspace"])[0]
            items = search_history(
                self.server.log_root,
                query=q,
                root=self.server.ws_root,
                scope=scope,
            )
            self._send_json({"items": items})
            return

        if path.startswith("/api/history/"):
            target_sid = path[len("/api/history/"):].strip("/")
            items = search_history(self.server.log_root, limit=200)
            for it in items:
                if it.get("session_id") == target_sid:
                    md_p = Path(it.get("md_path", ""))
                    if md_p.is_file():
                        self._send_json({
                            "session_id": target_sid,
                            "markdown": md_p.read_text(encoding="utf-8", errors="replace"),
                        })
                        return
            self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
            return

        if path == "/api/export/pr":
            with LOCK:
                session = self._load()
            md = rg.render_pr_markdown(session["scan"], session.get("brief"), session.get("comments"))
            self._send_json({
                "markdown": md,
                "hygiene_warnings": session["scan"].get("hygiene_warnings", []),
                "split_advised": session["scan"].get("split_advised", False),
            })
            return

        self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        if not self._origin_allowed():
            self._send_json({"error": "cross_origin_rejected"}, HTTPStatus.FORBIDDEN)
            return
        path = unquote(urlparse(self.path).path)

        if path == "/api/comments":
            try:
                body = self._read_json()
                with LOCK:
                    session = self._load()
                    created = add_comment(session, body)
                    save_session(self.server.log_root, self.server.ws_root, session)
                self._send_json(created, HTTPStatus.CREATED)
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json({"error": "bad_request", "message": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/refresh":
            with LOCK:
                cur = self._load()
                old_fp = cur.get("diff_fingerprint") or _diff_fingerprint(cur["scan"])
                base_arg = None if cur.get("base") == "HEAD+worktree" else cur.get("base")
                new_scan = rg.collect_workspace_diff(self.server.ws_root, base=base_arg)
                new_fp = _diff_fingerprint(new_scan)
                new_hashes = _compute_file_hashes(new_scan)
                brief, groups, coverage = merge_brief_and_scan(new_scan, cur.get("brief"))
                if new_fp != old_fp:
                    round_delta, reviewed_files = _compute_round_delta(cur, new_hashes, cur.get("reviewed_files") or {})
                    cur["round_delta"] = round_delta
                    cur["reviewed_files"] = reviewed_files
                    cur["round"] = int(cur.get("round", 1)) + 1
                else:
                    cur.setdefault("round_delta", {"changed_files": [], "stale_reviewed": []})
                cur["file_hashes"] = new_hashes
                cur["scan"] = new_scan
                cur["brief"] = brief
                cur["groups"] = groups
                cur["coverage"] = coverage
                cur["focus_summary"] = compute_focus_summary(new_scan.get("files", []), brief)
                cur["components"] = normalize_components(new_scan.get("files", []), brief)
                cur["call_graph"] = build_call_graph(new_scan, brief, cur["components"])
                cur["diff_fingerprint"] = new_fp
                cur["updated_at"] = now_iso()
                save_session(self.server.log_root, self.server.ws_root, cur)
            self._send_json(cur)
            return

        if path == "/api/import-annotations":
            try:
                body = self._read_json()
                with LOCK:
                    session = self._load()
                    stats = merge_annotations_into_session(session, body)
                    save_session(self.server.log_root, self.server.ws_root, session)
                self._send_json({"session": session, "stats": stats})
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json({"error": "bad_request", "message": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)

    def do_PATCH(self) -> None:  # noqa: N802
        if not self._origin_allowed():
            self._send_json({"error": "cross_origin_rejected"}, HTTPStatus.FORBIDDEN)
            return
        path = unquote(urlparse(self.path).path)

        if path == "/api/reviewed":
            try:
                body = self._read_json()
                reviewed_val = bool(body.get("reviewed", False))
                if isinstance(body.get("file_ids"), list):
                    updated_ids = [str(x).strip() for x in body["file_ids"] if str(x).strip()]
                    if not updated_ids:
                        raise ValueError("file_ids 不能为空")
                    with LOCK:
                        session = self._load()
                        rev_map = session.setdefault("reviewed_files", {})
                        for fid in updated_ids:
                            rev_map[fid] = reviewed_val
                        session["updated_at"] = now_iso()
                        save_session(self.server.log_root, self.server.ws_root, session)
                    self._send_json({"file_ids": updated_ids, "reviewed": reviewed_val})
                    return
                fid = str(body.get("file_id") or "").strip()
                if not fid:
                    raise ValueError("file_id 不能为空")
                with LOCK:
                    session = self._load()
                    session.setdefault("reviewed_files", {})[fid] = reviewed_val
                    session["updated_at"] = now_iso()
                    save_session(self.server.log_root, self.server.ws_root, session)
                self._send_json({"file_id": fid, "reviewed": session["reviewed_files"][fid]})
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json({"error": "bad_request", "message": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        if path.startswith("/api/comments/"):
            cid = path[len("/api/comments/"):].strip("/")
            try:
                body = self._read_json()
                with LOCK:
                    session = self._load()
                    updated = update_comment(session, cid, body)
                    save_session(self.server.log_root, self.server.ws_root, session)
                self._send_json(updated)
            except KeyError:
                self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json({"error": "bad_request", "message": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)

    def do_DELETE(self) -> None:  # noqa: N802
        if not self._origin_allowed():
            self._send_json({"error": "cross_origin_rejected"}, HTTPStatus.FORBIDDEN)
            return
        path = unquote(urlparse(self.path).path)
        if path.startswith("/api/comments/"):
            cid = path[len("/api/comments/"):].strip("/")
            with LOCK:
                session = self._load()
                before = len(session.get("comments", []))
                session["comments"] = [c for c in session.get("comments", []) if c.get("id") != cid]
                if len(session["comments"]) == before:
                    self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
                    return
                session["updated_at"] = now_iso()
                save_session(self.server.log_root, self.server.ws_root, session)
            self._send_json({"deleted": cid})
            return
        self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)


def cmd_scan(args: argparse.Namespace) -> int:
    data = rg.collect_workspace_diff(Path(args.root), base=args.base)
    out = rg.compact_scan_summary(data) if args.compact else data
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"工作区: {data['workspace_name']} ({data['mode']}) | 仓库: {len(data['repos'])} | +{data['added']} -{data['deleted']}")
        for r in data["repos"]:
            print(f"  [{r['name']}] ({r['branch']} @ {r['head']}): {r['file_count']} 文件 (+{r['added']} -{r['deleted']})")
        for f in data["files"]:
            tag = " [noise]" if f["is_noise"] else ""
            print(f"  - {f['id']} ({f['status']}, +{f['added']} -{f['deleted']}){tag}")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    log_root = Path(args.log_dir) if args.log_dir else None
    brief_p = Path(args.brief) if args.brief else None
    session, paths = build_or_update_session(
        Path(args.root),
        base=args.base,
        brief_path=brief_p,
        session_id=args.session,
        title=args.title,
        log_root=log_root,
    )
    if getattr(args, "open", False):
        try:
            webbrowser.open(Path(paths["html"]).resolve().as_uri())
        except Exception:
            pass
    payload = {
        "session_id": session["session_id"],
        "round": session["round"],
        "workspace_root": session["workspace_root"],
        "coverage": session["coverage"],
        "paths": paths,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        cov = session["coverage"]
        print(f"会话已保存: {session['session_id']} (Round {session['round']})")
        print(f"解释覆盖率: {cov['explained']} / {cov['core_total']} (漏解释 {len(cov['missing_files'])})")
        print(f"独立批注:   {paths['annotations']}")
        print(f"决策日志:   {paths['md']}")
        print(f"离线画板:   {paths['html']}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    log_root = Path(args.log_dir).resolve() if args.log_dir else default_log_root().resolve()
    _, repos = rg.discover_repos(root)
    ensure_outside_workspace_and_repos(log_root, root, repos)

    try:
        sid = resolve_session_id(log_root, root, args.session)
    except RuntimeError:
        session, _ = build_or_update_session(root, log_root=log_root)
        sid = session["session_id"]

    httpd = WorkbenchServer(("127.0.0.1", args.port), WorkbenchHandler, root=root, log_root=log_root, session_id=sid)
    actual_port = httpd.server_port
    url = f"http://127.0.0.1:{actual_port}/"
    print(f"Code Review 工作台已启动: {url} (session={sid})", flush=True)

    if args.open:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    def _stop(_sig, _frame):
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
    return 0


def cmd_comments(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    log_root = Path(args.log_dir).resolve() if args.log_dir else default_log_root().resolve()
    session = load_session(log_root, root, args.session)
    cmts = session.get("comments", [])
    if args.status != "all":
        cmts = [c for c in cmts if c.get("status") == args.status]
    if args.json:
        print(json.dumps({"session_id": session["session_id"], "comments": cmts}, ensure_ascii=False, indent=2))
    else:
        print(f"会话 {session['session_id']} 评论（{args.status}：{len(cmts)} 条）：")
        for c in cmts:
            loc = f"{c['file_id']}:{c['line']}" if c.get("line") else c["file_id"]
            print(f"  - [{c['id']}][{c['status']}][{c['severity']}] {loc}: {c['text']}")
    return 0


def cmd_reply(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    log_root = Path(args.log_dir).resolve() if args.log_dir else default_log_root().resolve()
    session = load_session(log_root, root, args.session)
    patch: dict = {"reply": {"author": args.author, "text": args.text}}
    if args.status:
        patch["status"] = args.status
    updated = update_comment(session, args.comment_id, patch)
    save_session(log_root, root, session)
    if args.json:
        print(json.dumps(updated, ensure_ascii=False, indent=2))
    else:
        print(f"已更新评论 {updated['id']} -> status={updated['status']}")
    return 0


def cmd_import_annotations(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    log_root = Path(args.log_dir).resolve() if args.log_dir else default_log_root().resolve()
    ann_file = Path(args.file).expanduser().resolve()
    if not ann_file.is_file():
        raise RuntimeError(f"找不到批注文件：{ann_file}")
    ann = json.loads(ann_file.read_text(encoding="utf-8"))
    if not isinstance(ann, dict):
        raise ValueError("批注文件顶层必须是 JSON 对象")

    target_sid = args.session or (str(ann.get("session_id") or "").strip() or None)
    session = load_session(log_root, root, target_sid)
    stats = merge_annotations_into_session(session, ann)
    paths = save_session(log_root, root, session)
    result = {
        "session_id": session["session_id"],
        "stats": stats,
        "paths": paths,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(
            f"已合并离线批注到 {session['session_id']}："
            f"新增评论 {stats['added_comments']} 条，更新 {stats['updated_comments']} 条，"
            f"已审状态变化 {stats['reviewed_merged']} 项"
        )
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    log_root = Path(args.log_dir).resolve() if args.log_dir else default_log_root().resolve()
    root = Path(args.root).resolve() if args.root else None
    items = search_history(
        log_root,
        query=args.query,
        root=root,
        file_filter=args.file or "",
        scope="workspace" if root else "all",
        limit=args.limit,
    )
    if args.json:
        print(json.dumps({"items": items}, ensure_ascii=False, indent=2))
    else:
        if not items:
            print("未找到匹配的历史评审决策记录。")
            return 0
        for it in items:
            print(f"- [{it['session_id']}] {it['title']} ({it['updated_at']}) -> {it['md_path']}")
            if it.get("summary"):
                print(f"  摘要: {it['summary']}")
    return 0


def cmd_pr_export(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    log_root = Path(args.log_dir).resolve() if args.log_dir else default_log_root().resolve()
    session: dict | None = None
    try:
        session = load_session(log_root, root, args.session)
    except RuntimeError:
        session = None

    scan_data = session["scan"] if session else rg.collect_workspace_diff(root, base=args.base)
    brief = session.get("brief") if session else None
    comments = session.get("comments") if session else None
    md = rg.render_pr_markdown(scan_data, brief, comments)

    md_out_path: str | None = None
    if args.out_dir:
        out_dir = Path(args.out_dir).resolve()
        _, repos = rg.discover_repos(root)
        ensure_outside_workspace_and_repos(out_dir, root, repos)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_p = out_dir / f"{dt.date.today().isoformat()}-{_safe_slug(root.name)}-pr.md"
        _atomic_write_text(out_p, md)
        md_out_path = str(out_p)

    if args.json:
        print(json.dumps({
            "markdown": md,
            "hygiene_warnings": scan_data.get("hygiene_warnings", []),
            "split_advised": scan_data.get("split_advised", False),
            "out_path": md_out_path,
        }, ensure_ascii=False, indent=2))
    else:
        if md_out_path:
            print(f"PR 说明已导出: {md_out_path}")
        print(md)
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Code Review 交互工作台与决策日志工具")
    sub = ap.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="扫描单仓或多仓 Git 改动")
    p_scan.add_argument("--root", default=".")
    p_scan.add_argument("--base", default=None)
    p_scan.add_argument("--compact", action="store_true")
    p_scan.add_argument("--json", action="store_true")
    p_scan.set_defaults(func=cmd_scan)

    p_build = sub.add_parser("build", help="构建或刷新评审会话与决策日志")
    p_build.add_argument("--root", default=".")
    p_build.add_argument("--base", default=None)
    p_build.add_argument("--brief", default=None)
    p_build.add_argument("--session", default=None)
    p_build.add_argument("--title", default=None)
    p_build.add_argument("--log-dir", default=None)
    p_build.add_argument("--open", action="store_true", help="生成后自动打开永久离线 HTML 画板")
    p_build.add_argument("--json", action="store_true")
    p_build.set_defaults(func=cmd_build)

    p_serve = sub.add_parser("serve", help="启动本地交互式评审工作台 HTTP 服务")
    p_serve.add_argument("--root", default=".")
    p_serve.add_argument("--session", default=None)
    p_serve.add_argument("--port", type=int, default=0)
    p_serve.add_argument("--open", action="store_true")
    p_serve.add_argument("--log-dir", default=None)
    p_serve.set_defaults(func=cmd_serve)

    p_cmt = sub.add_parser("comments", help="读取当前会话评论")
    p_cmt.add_argument("--root", default=".")
    p_cmt.add_argument("--session", default=None)
    p_cmt.add_argument("--status", choices=["open", "fixed", "resolved", "wontfix", "all"], default="open")
    p_cmt.add_argument("--log-dir", default=None)
    p_cmt.add_argument("--json", action="store_true")
    p_cmt.set_defaults(func=cmd_comments)

    p_rep = sub.add_parser("reply", help="回复评论并更新解决状态")
    p_rep.add_argument("--root", default=".")
    p_rep.add_argument("--comment-id", required=True)
    p_rep.add_argument("--text", required=True)
    p_rep.add_argument("--status", choices=["open", "fixed", "resolved", "wontfix"], default=None)
    p_rep.add_argument("--author", default="ai")
    p_rep.add_argument("--session", default=None)
    p_rep.add_argument("--log-dir", default=None)
    p_rep.add_argument("--json", action="store_true")
    p_rep.set_defaults(func=cmd_reply)

    p_imp = sub.add_parser("import-annotations", help="将离线网页导出的批注 JSON 合并进会话")
    p_imp.add_argument("--root", default=".")
    p_imp.add_argument("--file", required=True, help="导出的 .annotations.json 文件路径")
    p_imp.add_argument("--session", default=None)
    p_imp.add_argument("--log-dir", default=None)
    p_imp.add_argument("--json", action="store_true")
    p_imp.set_defaults(func=cmd_import_annotations)

    p_srch = sub.add_parser("search", help="跨会话检索历史决策日志")
    p_srch.add_argument("query", nargs="?", default="")
    p_srch.add_argument("--root", default=None)
    p_srch.add_argument("--file", default=None)
    p_srch.add_argument("--limit", type=int, default=20)
    p_srch.add_argument("--log-dir", default=None)
    p_srch.add_argument("--json", action="store_true")
    p_srch.set_defaults(func=cmd_search)

    p_pr = sub.add_parser("pr-export", help="导出审阅者友好的 PR/MR Markdown 说明")
    p_pr.add_argument("--root", default=".")
    p_pr.add_argument("--base", default=None)
    p_pr.add_argument("--session", default=None)
    p_pr.add_argument("--out-dir", default=None)
    p_pr.add_argument("--log-dir", default=None)
    p_pr.add_argument("--json", action="store_true")
    p_pr.set_defaults(func=cmd_pr_export)

    return ap


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (RuntimeError, ValueError, KeyError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
