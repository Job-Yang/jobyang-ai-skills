#!/usr/bin/env python3
"""多仓与单仓 Git Diff 扫描、结构化解析、词级高亮、符号提取与 PR 说明生成（纯标准库）。"""
from __future__ import annotations

import datetime as dt
import difflib
import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path

SKIP_SCAN_DIRS = {
    ".git",
    "Pods",
    "node_modules",
    "build",
    "DerivedData",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "target",
    ".agent-work",
}

NOISE_EXACT_NAMES = {
    "project.pbxproj",
    "Podfile.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "Cargo.lock",
    "poetry.lock",
    "uv.lock",
    "go.sum",
}
NOISE_SUFFIXES = (".xcscheme", ".xcworkspacedata", ".min.js", ".min.css", ".snap")

RISK_PATTERNS = {
    "auth": re.compile(
        r"(?:^|/)(?:auth|oauth|jwt|session|acl|rbac|perm|permission|login|token|security)(?:[/_.-]|$)",
        re.I,
    ),
    "billing": re.compile(
        r"(?:^|/)(?:pay|payment|billing|invoice|order|wallet|ledger|refund|license|pricing)(?:[/_.-]|$)",
        re.I,
    ),
    "migration": re.compile(
        r"(?:^|/)(?:migrat(?:ion|e)s?|schema|alembic|flyway|prisma|ddl)(?:[/_.-]|$)",
        re.I,
    ),
    "ci": re.compile(
        r"(?:^\.github/workflows/|^\.gitlab-ci\.yml$|Makefile$|Dockerfile$|scripts/(?:deploy|release|build|publish))",
        re.I,
    ),
    "lockfile": re.compile(
        r"(?:package-lock\.json|pnpm-lock\.yaml|yarn\.lock|Cargo\.lock|poetry\.lock|uv\.lock|go\.sum|Podfile\.lock)$"
    ),
}
RISK_SIGNAL_ORDER = (
    "permission",
    "concurrency",
    "persistence",
    "bridge",
    "flag",
    "lifecycle",
)
RISK_SIGNAL_PATTERNS = {
    "permission": re.compile(
        r"(?:"
        r"\brequest(?:Full)?Access|\bauthorizationStatusFor|\bEKAuthorizationStatus"
        r"|\bNSCalendars|\bNSReminders|\bNSPrivacyCollectedData|\bPrivacyInfo\.xcprivacy|\bInfoPlist\.strings"
        r"|\b(?:check|request)_?permission\b|\bcheckPermission\b|\brequestPermission\b"
        r"|\bauthorize[A-Z]\w*|\bpermission[A-Z_]\w*|\bauth[A-Z]\w*Status"
        r")"
    ),
    "concurrency": re.compile(
        r"(?:"
        r"\bdispatch_(?:queue|async|sync|once|semaphore|group|barrier|after)\b"
        r"|@synchronized\b|\bNSLock\b|\bNSRecursiveLock\b|\bos_unfair_lock\b|\bpthread_mutex"
        r"|\bserialQueue\b|\bdispatchQueue\b|\bthreading\.|\basyncio\.|\bmutex\b|\bSemaphore\b"
        r")"
    ),
    "persistence": re.compile(
        r"(?:"
        r"\bEKEventStore\b|\bsaveEvent:|\bremoveEvent:|\bsaveReminder:|\bremoveReminder:|\bcommit:\s*(?:YES|NO)\b"
        r"|\bNSUserDefaults\b|\bUserDefaults\b|\bKeychain|\bSecItem|\bsqlite3?\b|\bNSManagedObjectContext"
        r"|\bwriteToFile:|\bNSFileManager\b|\bFileManager\b|\b(?:writeFile|write_text|write_bytes)\b"
        r"|\bopen\([^)]*['\"][wax]|\blocalStorage\b|\bindexedDB\b"
        r"|\bINSERT\s+INTO\b|\bUPDATE\s+[A-Za-z_]+\s+SET\b|\bDELETE\s+FROM\b"
        r")"
    ),
    "bridge": re.compile(
        r"(?:"
        r"\bJsApi(?:Handler)?|\bJSAPI\b|\bWKScriptMessage|\bWKWebView|\bevaluateJavaScript"
        r"|\bCallActionCenter|\bresponseCallback|\bcallback\s*:"
        r"|\bmethodChannel|\bpostMessage\b|\bMessageChannel|\bURLScheme|\bdeep[_-]?link"
        r")"
    ),
    "flag": re.compile(
        r"(?:"
        r"\benable[A-Z][A-Za-z0-9_]*\b|\benable_[a-z0-9_]+\b"
        r"|\bis[A-Z][A-Za-z0-9_]*Enabled\b|\bis_[a-z0-9_]+_enabled\b"
        r"|\bfeature_?[Ff]lag|\bkill_?[Ss]witch|\bgray_?[Ss]witch|\bRemoteConfig\b|\b[A-Z]{2,6}Config\b"
        r"|\bABTest|\bab_test|\brollout\b"
        r")"
    ),
    "lifecycle": re.compile(
        r"(?:"
        r"\bdealloc\b|\baddObserver:|\bremoveObserver\b|\bNSNotificationCenter|\bNotificationCenter"
        r"|\bsharedInstance\b|\bsharedManager\b|\bapplicationDid|\bapplicationWill|\bsceneDid|\bviewDidLoad\b"
        r"|\bNSTimer\b|\bCADisplayLink\b|\bsetInterval\b|\bsetTimeout\b|\batexit\b"
        r")"
    ),
}
TEST_PATH_RE = re.compile(
    r"(?:^|/)(?:tests?|__tests__|spec|specs|fixtures?)(?:/|$)|(?:^|/)test_[^/]+$|(?:_test|\.test|\.spec)\.[^/]+$",
    re.I,
)
CODE_SUFFIXES = (
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
    ".go", ".rs", ".java", ".kt", ".swift", ".m", ".mm",
    ".c", ".cc", ".cpp", ".h", ".hpp", ".cs", ".rb", ".php",
    ".sql", ".sh", ".bash", ".zsh",
)
RENAME_BRACE_RE = re.compile(r"^(.*)\{([^{}]*)\s+=>\s+([^{}]*)\}(.*)$")
HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")

MAX_DIFF_BYTES = 6 * 1024 * 1024
MAX_FILE_DIFF_LINES = 1200
MAX_READ_TEXT_BYTES = 512 * 1024
MAX_COMMITS = 60

DEBUG_LINE_RE = re.compile(r"^\+.*(?:pdb\.set_trace\(|breakpoint\(|dbg!\(|console\.log\()")
SECRET_LINE_RE = re.compile(
    r"(?:"
    r"(?:api[_-]?key|secret|access[_-]?token|auth[_-]?token|private[_-]?key|password|passwd|client[_-]?secret|bearer)\s*[:=]\s*[\"'`][A-Za-z0-9_\-./+=]{12,}[\"'`]"
    r"|bearer\s+[A-Za-z0-9_\-./+=]{12,}"
    r"|[a-z][a-z0-9+.-]*://[^\s/@\"'`]*:[^\s/@\"'`]{4,}@"
    r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    r"|-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
    r"|(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|sk_(?:live|test)_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}"
    r")",
    re.I,
)
DEBUG_LITERAL_RE = re.compile(
    r'"(?:\\.|[^"\\]){4,}"|\'(?:\\.|[^\'\\]){4,}\'|`(?:\\.|[^`\\]){4,}`'
)
URL_CRED_RE = re.compile(r"([a-z][a-z0-9+.-]*://)[^\s/@\"'`<>]*:[^\s/@\"'`<>]+@", re.I)
KV_TOKEN_RE = re.compile(
    r"(\b(?:api[_-]?key|secret|access[_-]?token|auth[_-]?token|private[_-]?key|password|passwd|client[_-]?secret|token|bearer)\s*[:=]\s*)([^\s,;)\]}]+)",
    re.I,
)

LANG_BY_SUFFIX = {
    ".m": "objc",
    ".mm": "objc",
    ".h": "objc",
    ".hpp": "cpp",
    ".c": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".swift": "swift",
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".kt": "kotlin",
    ".json": "json",
    ".plist": "xml",
    ".xml": "xml",
    ".xcprivacy": "xml",
    ".xcscheme": "xml",
    ".storyboard": "xml",
    ".xib": "xml",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".md": "markdown",
    ".sh": "bash",
    ".bash": "bash",
    ".zsh": "bash",
    ".strings": "strings",
    ".podspec": "ruby",
    ".rb": "ruby",
    ".sql": "sql",
}


def sanitize_debug_snippet(line_body: str) -> str:
    """对调试残留行做字面量、URL 凭据与 key=val 兜底脱敏。"""
    s = DEBUG_LITERAL_RE.sub(lambda m: f"{m.group(0)[0]}<REDACTED>{m.group(0)[0]}", line_body.strip())
    s = URL_CRED_RE.sub(r"\1<REDACTED>@", s)
    s = KV_TOKEN_RE.sub(
        lambda m: m.group(0) if "<REDACTED>" in m.group(2) else f"{m.group(1)}<REDACTED>",
        s,
    )
    return s[:80]


def _clean_rel_path(p: str) -> str:
    return re.sub(r"/+", "/", p.strip()).strip("/")


def expand_numstat_path(raw_path: str) -> tuple[str, list[str]]:
    """展开 git diff --numstat 中的重命名语法 `{old => new}` / `old => new`。"""
    m = RENAME_BRACE_RE.match(raw_path)
    if m:
        prefix, old_seg, new_seg, suffix = m.groups()
        old_p = _clean_rel_path(prefix + old_seg + suffix)
        new_p = _clean_rel_path(prefix + new_seg + suffix)
        paths = [p for p in dict.fromkeys((old_p, new_p)) if p]
        return new_p or old_p, paths
    if " => " in raw_path:
        old_seg, new_seg = raw_path.split(" => ", 1)
        old_p = _clean_rel_path(old_seg)
        new_p = _clean_rel_path(new_seg)
        paths = [p for p in dict.fromkeys((old_p, new_p)) if p]
        return new_p or old_p, paths
    p = _clean_rel_path(raw_path)
    return p, [p] if p else []


def run_git(args: list[str], cwd: Path) -> tuple[int, str, str]:
    r = subprocess.run(
        ["git", "-c", "core.quotePath=false", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
    )
    return r.returncode, r.stdout, r.stderr.strip()


def _is_unborn_empty_git_repo(repo: Path) -> bool:
    rc_head, _, _ = run_git(["rev-parse", "--verify", "HEAD"], repo)
    if rc_head == 0:
        return False
    rc_ls, ls_out, _ = run_git(["ls-files"], repo)
    return rc_ls == 0 and not ls_out.strip()


def _walk_child_repos(resolved: Path, max_depth: int) -> list[Path]:
    repos: list[Path] = []
    seen: set[Path] = set()

    def _walk(cur: Path, depth: int) -> None:
        if depth > max_depth:
            return
        try:
            entries = sorted(cur.iterdir(), key=lambda p: p.name)
        except OSError:
            return
        for entry in entries:
            if entry.is_symlink() or not entry.is_dir():
                continue
            name = entry.name
            if name.startswith(".") or name in SKIP_SCAN_DIRS:
                continue
            if (entry / ".git").exists():
                repo_resolved = entry.resolve()
                if repo_resolved not in seen:
                    seen.add(repo_resolved)
                    repos.append(repo_resolved)
                continue
            if depth < max_depth:
                _walk(entry, depth + 1)

    _walk(resolved, 1)
    return sorted(repos)


def discover_repos(root: Path, max_depth: int = 2) -> tuple[str, list[Path]]:
    """自动识别单仓或外层多子仓工作区（兼容空壳 .git 伞目录，跳过 Pods/node_modules 等非源码目录）。"""
    resolved = root.resolve()
    if not resolved.exists() or not resolved.is_dir():
        raise RuntimeError(f"工作区路径不存在或不是目录：{root}")

    home_dir = Path.home().resolve()
    broad_blocked = {
        Path(resolved.anchor).resolve(),
        home_dir,
        home_dir.parent,
        Path("/tmp").resolve(),
    }

    rc, top, _ = run_git(["rev-parse", "--show-toplevel"], resolved)
    if rc == 0 and top.strip():
        top_path = Path(top.strip()).resolve()
        if resolved not in broad_blocked and top_path == resolved and _is_unborn_empty_git_repo(top_path):
            children = _walk_child_repos(resolved, max_depth)
            if children:
                return "multi-repo", children
        return "single-repo", [top_path]

    if resolved in broad_blocked:
        raise RuntimeError(
            f"拒绝将系统或家目录 {resolved} 当作多仓工作区盲扫；请传入具体项目目录，或先用 search 查看最近评审工作区"
        )

    repos = _walk_child_repos(resolved, max_depth)
    if not repos:
        raise RuntimeError(f"未在 {root} 及其子目录（深度 ≤ {max_depth}）发现任何 Git 仓库")
    return "multi-repo", repos


def validate_ref(ref: str, repo: Path) -> None:
    """校验 Git 引用或范围参数，拒绝以 `-` 开头的选项注入。"""
    if not ref or ref.startswith("-"):
        raise RuntimeError(f"非法的 Git 引用参数：{ref!r}")
    sep = "..." if "..." in ref else (".." if ".." in ref else None)
    if sep:
        left, right = ref.split(sep, 1)
        sides = [s for s in (left, right) if s]
        if not sides:
            raise RuntimeError(f"非法的 diff 范围：{ref!r}")
        for side in sides:
            if side.startswith("-"):
                raise RuntimeError(f"非法的 Git 引用：{side!r}")
            rc, _, err = run_git(["rev-parse", "--verify", side], repo)
            if rc != 0:
                raise RuntimeError(f"{repo.name} 中无效的 Git 引用 {side!r}：{err}")
    else:
        rc, _, err = run_git(["rev-parse", "--verify", ref], repo)
        if rc != 0:
            raise RuntimeError(f"{repo.name} 中无效的 Git 引用 {ref!r}：{err}")


def is_noise_file(rel_path: str) -> bool:
    name = Path(rel_path).name
    low = rel_path.lower()
    if name in NOISE_EXACT_NAMES:
        return True
    return low.endswith(NOISE_SUFFIXES)


def detect_language(rel_path: str) -> str:
    low_name = Path(rel_path).name.lower()
    if low_name == "podfile":
        return "ruby"
    if low_name == "dockerfile":
        return "bash"
    return LANG_BY_SUFFIX.get(Path(rel_path).suffix.lower(), "text")


def extract_symbols(text: str, ext: str) -> list[str]:
    """轻量提取关键类/协议/函数符号，帮助大段新增代码快速建立结构速览。"""
    ext = ext.lower()
    symbols: list[str] = []
    seen: set[str] = set()

    def _add(sym: str) -> None:
        sym = re.sub(r"\s+", " ", sym).strip()
        if sym and sym not in seen:
            seen.add(sym)
            symbols.append(sym)

    lines = text.splitlines()[:1500]
    if ext in {".h", ".m", ".mm"}:
        for ln in lines:
            s = ln.strip()
            m_type = re.match(r"^@(?:interface|implementation|protocol)\s+([A-Za-z_][A-Za-z0-9_]*(?:\s*\([^)]*\))?)", s)
            if m_type:
                _add(m_type.group(0))
                continue
            m_meth = re.match(r"^([-+])\s*\([^)]+\)\s*([A-Za-z_][A-Za-z0-9_:]*)", s)
            if m_meth and not s.endswith(";") or (m_meth and ext == ".h"):
                _add(f"{m_meth.group(1)} {m_meth.group(2)}")
    elif ext == ".swift":
        for ln in lines:
            m = re.match(r"^\s*(?:public|private|internal|fileprivate|open|final|static|class|override|\s)*(class|struct|enum|protocol|extension|func)\s+([A-Za-z_][A-Za-z0-9_]*)", ln)
            if m:
                _add(f"{m.group(1)} {m.group(2)}")
    elif ext == ".py":
        for ln in lines:
            m = re.match(r"^(?:async\s+)?(class|def)\s+([A-Za-z_][A-Za-z0-9_]*)", ln)
            if m:
                _add(f"{m.group(1)} {m.group(2)}")
    elif ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
        for ln in lines:
            m = re.match(r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(class|function|interface|type)\s+([A-Za-z_$][A-Za-z0-9_$]*)", ln)
            if m:
                _add(f"{m.group(1)} {m.group(2)}")
                continue
            m_fn = re.match(r"^\s*(?:export\s+)?(?:const|let)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*=>", ln)
            if m_fn:
                _add(f"fn {m_fn.group(1)}")
    elif ext == ".go":
        for ln in lines:
            m = re.match(r"^type\s+([A-Za-z_][A-Za-z0-9_]*)\s+(?:struct|interface)\b", ln)
            if m:
                _add(f"type {m.group(1)}")
                continue
            m_fn = re.match(r"^func\s+(?:\([^)]+\)\s*)?([A-Za-z_][A-Za-z0-9_]*)", ln)
            if m_fn:
                _add(f"func {m_fn.group(1)}")
    elif ext in {".java", ".kt"}:
        for ln in lines:
            m = re.match(r"^\s*(?:public|private|protected|internal|open|abstract|sealed|data|\s)*(class|interface|enum|object|fun)\s+([A-Za-z_][A-Za-z0-9_]*)", ln)
            if m:
                _add(f"{m.group(1)} {m.group(2)}")

    return symbols[:20]


_TYPE_IDENT_RE = re.compile(r"\b(?:[A-Z]{2,}[a-z][A-Za-z0-9_]*|[A-Z][a-z0-9]+(?:[A-Z][A-Za-z0-9]*)+)\b")
_NOISE_TYPES = {
    "NSObject", "NSString", "NSMutableString", "NSArray", "NSMutableArray",
    "NSDictionary", "NSMutableDictionary", "NSSet", "NSMutableSet",
    "NSNumber", "NSError", "NSInteger", "NSUInteger", "NSData", "NSDate",
    "NSURL", "NSBundle", "NSThread", "CGFloat", "NSTimeInterval",
    "Foundation", "CoreGraphics", "CoreFoundation", "UIKit", "AppKit",
    "String", "Number", "Boolean", "Object", "Array", "Promise", "Error",
    "Date", "Map", "Set", "List", "Dict", "Tuple", "Optional", "Path",
}


def extract_imports(text: str, ext: str) -> list[str]:
    """跨语言轻量提取当前源码导入的模块或头文件主干，用于调用图骨架构建。"""
    ext = ext.lower()
    if ext not in CODE_SUFFIXES:
        return []
    out: list[str] = []
    seen: set[str] = set()

    def _add(item: str) -> None:
        item = item.strip()
        if item and item not in seen:
            seen.add(item)
            out.append(item)

    lines = text.splitlines()[:1500]
    if ext in {".h", ".m", ".mm", ".c", ".cc", ".cpp", ".hpp"}:
        for ln in lines:
            s = ln.strip()
            m_q = re.match(r'^#(?:import|include)\s+"([^"]+)"', s)
            if m_q:
                _add(Path(m_q.group(1)).stem)
                continue
            m_a = re.match(r"^#(?:import|include)\s+<([^>]+)>", s)
            if m_a:
                raw = m_a.group(1)
                parts = [p for p in raw.split("/") if p]
                if len(parts) >= 2:
                    _add(parts[0])
                _add(Path(raw).stem)
    elif ext == ".py":
        for ln in lines:
            s = ln.strip()
            m_from = re.match(r"^from\s+([A-Za-z0-9_.]+)\s+import\s+(.+)$", s)
            if m_from:
                mod_tail = m_from.group(1).strip(".").split(".")[-1]
                if mod_tail:
                    _add(mod_tail)
                for sym in m_from.group(2).split(","):
                    sym_clean = sym.strip().split(" as ")[0].strip()
                    if sym_clean and sym_clean != "*":
                        _add(sym_clean)
                continue
            m_imp = re.match(r"^import\s+(.+)$", s)
            if m_imp:
                for mod in m_imp.group(1).split(","):
                    mod_clean = mod.strip().split(" as ")[0].strip()
                    if mod_clean:
                        _add(mod_clean.split(".")[-1])
    elif ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
        for ln in lines:
            s = ln.strip()
            for m in re.finditer(r"""(?:from\s+|import\s+|require\s*\(\s*)['"]([^'"]+)['"]""", s):
                target = m.group(1).rstrip("/")
                tail = target.split("/")[-1]
                if tail in {"index", "index.ts", "index.tsx", "index.js"} and len(target.split("/")) >= 2:
                    tail = target.split("/")[-2]
                _add(Path(tail).stem if "." in tail else tail)
    elif ext in {".swift", ".java", ".kt", ".go"}:
        for ln in lines:
            s = ln.strip()
            m = re.match(r"^import\s+(?:static\s+)?([A-Za-z0-9_.*]+)", s)
            if m:
                parts = [p for p in m.group(1).split(".") if p and p != "*"]
                if parts:
                    _add(parts[-1])

    return out[:40]


def extract_mentioned_types(text: str, ext: str) -> list[str]:
    """提取源码中出现的驼峰类名/协议名/外部边界类型，控制体积并去噪。"""
    if ext.lower() not in CODE_SUFFIXES:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for m in _TYPE_IDENT_RE.finditer(text[: 256 * 1024]):
        tok = m.group(0)
        if tok in _NOISE_TYPES or tok in seen:
            continue
        seen.add(tok)
        out.append(tok)
        if len(out) >= 80:
            break
    return out


def detect_risk_signals(text: str, rel_path: str = "") -> list[str]:
    """扫描源码与路径中的确定性高风险信号（权限、并发、持久化、跨端桥接、灰度开关、生命周期）。"""
    sample = f"{rel_path}\n{text}"[:MAX_READ_TEXT_BYTES]
    return [sig for sig in RISK_SIGNAL_ORDER if RISK_SIGNAL_PATTERNS[sig].search(sample)]


_TOKEN_RE = re.compile(r"\w+|\s+|[^\w\s]")


def _tokenize_with_offsets(text: str) -> tuple[list[str], list[tuple[int, int]]]:
    tokens: list[str] = []
    offsets: list[tuple[int, int]] = []
    for m in _TOKEN_RE.finditer(text):
        tokens.append(m.group(0))
        offsets.append((m.start(), m.end()))
    return tokens, offsets


def _merge_spans(spans: list[list[int]]) -> list[list[int]]:
    if not spans:
        return []
    merged = [list(spans[0])]
    for s, e in spans[1:]:
        if s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return merged


def compute_line_word_spans(old_text: str, new_text: str) -> tuple[list[list[int]], list[list[int]]]:
    """计算一对删/增代码行之间的词级变更区间 [[start, end], ...]。"""
    if len(old_text) > 500 or len(new_text) > 500:
        return [], []
    old_toks, old_off = _tokenize_with_offsets(old_text)
    new_toks, new_off = _tokenize_with_offsets(new_text)
    sm = difflib.SequenceMatcher(None, old_toks, new_toks, autojunk=False)
    if sm.ratio() < 0.25:
        return [], []
    old_spans: list[list[int]] = []
    new_spans: list[list[int]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "delete") and i2 > i1:
            old_spans.append([old_off[i1][0], old_off[i2 - 1][1]])
        if tag in ("replace", "insert") and j2 > j1:
            new_spans.append([new_off[j1][0], new_off[j2 - 1][1]])
    return _merge_spans(old_spans), _merge_spans(new_spans)


def annotate_hunk_word_spans(hunks: list[dict]) -> None:
    """为每个 hunk 中成对出现的 del/add 行补充词级行内高亮区间。"""
    for h in hunks:
        lines = h.get("lines", [])
        i = 0
        n = len(lines)
        while i < n:
            if lines[i]["type"] != "del":
                i += 1
                continue
            d_start = i
            while i < n and lines[i]["type"] == "del":
                i += 1
            a_start = i
            while i < n and lines[i]["type"] == "add":
                i += 1
            d_cnt = a_start - d_start
            a_cnt = i - a_start
            pair_cnt = min(d_cnt, a_cnt)
            if 0 < pair_cnt <= 24:
                for k in range(pair_cnt):
                    dl = lines[d_start + k]
                    al = lines[a_start + k]
                    o_sp, n_sp = compute_line_word_spans(dl["text"], al["text"])
                    if o_sp:
                        dl["spans"] = o_sp
                    if n_sp:
                        al["spans"] = n_sp


def _compute_file_risks(all_paths: list[str], added: int, deleted: int) -> list[str]:
    prod_paths = [cp for cp in all_paths if not TEST_PATH_RE.search(cp)]
    tags: list[str] = []
    for cp in prod_paths:
        for tag, pat in RISK_PATTERNS.items():
            if pat.search(cp):
                tags.append(tag)
    if deleted > 0 and added == 0 and any(cp.lower().endswith(CODE_SUFFIXES) for cp in prod_paths):
        tags.append("delete")
    return sorted(set(tags))


def _scan_line_hygiene(cur_file: str, line_body: str, warnings: list[str]) -> None:
    if SECRET_LINE_RE.search(line_body):
        warnings.append(f"疑似硬编码凭证 ({cur_file}): <已脱敏>")
    elif DEBUG_LINE_RE.match("+" + line_body):
        safe_snippet = sanitize_debug_snippet(line_body)
        warnings.append(f"疑似调试残留 ({cur_file}): {safe_snippet}")


def _read_bounded_diff(args: list[str], cwd: Path) -> tuple[int, str, bool]:
    proc = subprocess.Popen(
        ["git", "-c", "core.quotePath=false", *args],
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    chunks: list[bytes] = []
    total_bytes = 0
    truncated = False
    try:
        assert proc.stdout is not None
        while True:
            chunk = proc.stdout.read(65536)
            if not chunk:
                break
            remain = MAX_DIFF_BYTES - total_bytes
            if remain <= 0:
                truncated = True
                proc.terminate()
                break
            if len(chunk) > remain:
                chunks.append(chunk[:remain])
                total_bytes += remain
                truncated = True
                proc.terminate()
                break
            chunks.append(chunk)
            total_bytes += len(chunk)
    finally:
        if proc.stdout is not None:
            proc.stdout.close()
        try:
            rc = proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            rc = proc.wait()
    text = b"".join(chunks).decode("utf-8", errors="replace")
    return rc, text, truncated


def _parse_unified_diff(
    patch_text: str,
    repo_dir: Path,
    repo_name: str,
    hygiene_warnings: list[str],
) -> list[dict]:
    """解析 unified diff 为结构化文件与 hunk 列表。"""
    records: list[dict] = []
    cur: dict | None = None
    cur_hunk: dict | None = None
    old_ln = 0
    new_ln = 0
    kept_lines = 0

    def _finalize(rec: dict | None) -> None:
        if rec is None:
            return
        if not rec["path"]:
            rec["path"] = rec["b_path"] or rec["a_path"]
        if not rec["all_paths"]:
            rec["all_paths"] = [p for p in dict.fromkeys((rec["a_path"], rec["b_path"], rec["path"])) if p]
        annotate_hunk_word_spans(rec["hunks"])
        records.append(rec)

    for ln in patch_text.splitlines():
        if ln.startswith("diff --git "):
            _finalize(cur)
            rest = ln[len("diff --git "):]
            a_p, b_p = "", ""
            m_ab = re.match(r'^a/(.+?)\s+b/(.+)$', rest)
            if m_ab:
                a_p, b_p = _clean_rel_path(m_ab.group(1)), _clean_rel_path(m_ab.group(2))
            cur = {
                "repo": repo_name,
                "a_path": a_p,
                "b_path": b_p,
                "path": b_p or a_p,
                "old_path": "",
                "status": "modified",
                "is_binary": False,
                "hunks": [],
                "added": 0,
                "deleted": 0,
                "truncated": False,
                "all_paths": [],
            }
            cur_hunk = None
            kept_lines = 0
            continue

        if cur is None:
            continue

        if ln.startswith("new file mode "):
            cur["status"] = "added"
        elif ln.startswith("deleted file mode "):
            cur["status"] = "deleted"
        elif ln.startswith("rename from "):
            cur["status"] = "renamed"
            cur["old_path"] = _clean_rel_path(ln[len("rename from "):])
        elif ln.startswith("rename to "):
            cur["status"] = "renamed"
            cur["path"] = _clean_rel_path(ln[len("rename to "):])
        elif ln.startswith("--- a/"):
            cur["a_path"] = _clean_rel_path(ln[6:])
        elif ln.startswith("+++ b/"):
            p = _clean_rel_path(ln[6:])
            cur["b_path"] = p
            cur["path"] = p
        elif ln.startswith("Binary files ") or ln == "GIT binary patch":
            cur["is_binary"] = True
            cur_hunk = None
        elif cur_hunk is None and not ln.startswith("@@ "):
            # diff meta header lines before first hunk
            continue
        elif ln.startswith("@@ "):
            m_h = HUNK_HEADER_RE.match(ln)
            if m_h:
                old_ln = int(m_h.group(1))
                old_cnt = int(m_h.group(2) or "1")
                new_ln = int(m_h.group(3))
                new_cnt = int(m_h.group(4) or "1")
                ctx = m_h.group(5).strip()
                if kept_lines >= MAX_FILE_DIFF_LINES:
                    cur["truncated"] = True
                    cur_hunk = None
                else:
                    cur_hunk = {
                        "header": ln,
                        "context": ctx,
                        "old_start": old_ln,
                        "old_count": old_cnt,
                        "new_start": new_ln,
                        "new_count": new_cnt,
                        "lines": [],
                    }
                    cur["hunks"].append(cur_hunk)
            continue
        else:
            if ln.startswith("\\"):
                continue
            if ln.startswith("+"):
                cur["added"] += 1
                body = ln[1:]
                _scan_line_hygiene(f"{repo_name}/{cur['path']}", body, hygiene_warnings)
                if cur_hunk is not None:
                    if kept_lines < MAX_FILE_DIFF_LINES:
                        cur_hunk["lines"].append(
                            {"type": "add", "old": None, "new": new_ln, "text": body}
                        )
                        kept_lines += 1
                    else:
                        cur["truncated"] = True
                new_ln += 1
            elif ln.startswith("-"):
                cur["deleted"] += 1
                body = ln[1:]
                if cur_hunk is not None:
                    if kept_lines < MAX_FILE_DIFF_LINES:
                        cur_hunk["lines"].append(
                            {"type": "del", "old": old_ln, "new": None, "text": body}
                        )
                        kept_lines += 1
                    else:
                        cur["truncated"] = True
                old_ln += 1
            elif ln.startswith(" "):
                body = ln[1:]
                if cur_hunk is not None:
                    if kept_lines < MAX_FILE_DIFF_LINES:
                        cur_hunk["lines"].append(
                            {"type": "ctx", "old": old_ln, "new": new_ln, "text": body}
                        )
                        kept_lines += 1
                    else:
                        cur["truncated"] = True
                old_ln += 1
                new_ln += 1

    _finalize(cur)

    # 补充读取磁盘源码以提取符号、导入与引用类型（适用于未删除的文件）
    for rec in records:
        rec["is_noise"] = is_noise_file(rec["path"])
        rec["language"] = detect_language(rec["path"])
        rec["symbols"] = []
        rec["risk_signals"] = []
        rec["imports"] = []
        rec["mentioned_types"] = []
        if not rec["is_binary"] and not rec["is_noise"]:
            disk_text = ""
            ext = Path(rec["path"]).suffix
            if rec["status"] != "deleted":
                disk = repo_dir / rec["path"]
                if disk.is_file():
                    try:
                        raw = disk.read_bytes()[:MAX_READ_TEXT_BYTES]
                        if b"\x00" not in raw[:8192]:
                            disk_text = raw.decode("utf-8", errors="replace")
                            rec["symbols"] = extract_symbols(disk_text, ext)
                    except OSError:
                        pass
            diff_source = "\n".join(
                ln["text"]
                for h in rec.get("hunks", [])
                for ln in h.get("lines", [])
                if ln.get("type") in ("add", "ctx")
            )
            source_for_deps = disk_text or diff_source
            if source_for_deps and ext.lower() in CODE_SUFFIXES:
                rec["imports"] = extract_imports(source_for_deps, ext)
                rec["mentioned_types"] = extract_mentioned_types(source_for_deps, ext)
            if rec["status"] in ("added", "copied") and disk_text:
                rec["risk_signals"] = detect_risk_signals(disk_text, rec["path"])
            else:
                changed_text = "\n".join(
                    ln["text"]
                    for h in rec.get("hunks", [])
                    for ln in h.get("lines", [])
                    if ln.get("type") in ("add", "del")
                )
                if changed_text:
                    rec["risk_signals"] = detect_risk_signals(changed_text, rec["path"])
    return records


def _build_untracked_record(
    repo_dir: Path,
    repo_name: str,
    rel_path: str,
    hygiene_warnings: list[str],
) -> dict | None:
    p = repo_dir / rel_path
    if not p.is_file():
        return None
    try:
        file_size = p.stat().st_size
        raw_head = p.read_bytes()[:MAX_READ_TEXT_BYTES]
    except OSError:
        return None

    is_bin = b"\x00" in raw_head[:8192]
    is_noise = is_noise_file(rel_path)
    lang = detect_language(rel_path)
    lines: list[str] = []
    symbols: list[str] = []
    risk_signals: list[str] = []
    imports: list[str] = []
    mentioned_types: list[str] = []
    hunks: list[dict] = []
    total_lines = 0
    truncated = False

    if not is_bin:
        text = raw_head.decode("utf-8", errors="replace")
        lines = text.splitlines()
        total_lines = len(lines)
        for ln_body in lines:
            _scan_line_hygiene(f"{repo_name}/{rel_path}", ln_body, hygiene_warnings)
        ext = Path(rel_path).suffix
        if not is_noise:
            symbols = extract_symbols(text, ext)
            risk_signals = detect_risk_signals(text, rel_path)
            if ext.lower() in CODE_SUFFIXES:
                imports = extract_imports(text, ext)
                mentioned_types = extract_mentioned_types(text, ext)
        kept = lines[:MAX_FILE_DIFF_LINES]
        truncated = (file_size > MAX_READ_TEXT_BYTES) or (len(lines) > MAX_FILE_DIFF_LINES)
        if kept:
            hunks.append(
                {
                    "header": f"@@ -0,0 +1,{len(kept)} @@ 新增未跟踪文件",
                    "context": "新文件",
                    "old_start": 0,
                    "old_count": 0,
                    "new_start": 1,
                    "new_count": len(kept),
                    "lines": [
                        {"type": "add", "old": None, "new": idx, "text": line_txt}
                        for idx, line_txt in enumerate(kept, start=1)
                    ],
                }
            )

    return {
        "repo": repo_name,
        "a_path": "",
        "b_path": rel_path,
        "path": rel_path,
        "old_path": "",
        "status": "untracked",
        "is_binary": is_bin,
        "is_noise": is_noise,
        "language": lang,
        "symbols": symbols,
        "risk_signals": [] if (is_bin or is_noise) else risk_signals,
        "imports": imports,
        "mentioned_types": mentioned_types,
        "hunks": hunks,
        "added": total_lines,
        "deleted": 0,
        "truncated": truncated,
        "all_paths": [rel_path],
    }


def collect_workspace_diff(
    root: Path,
    base: str | None = None,
    include_untracked: bool = True,
    max_depth: int = 2,
) -> dict:
    """扫描单仓或多仓工作区的结构化改动，默认包含暂存、未暂存与未跟踪新文件。"""
    resolved_root = root.resolve()
    mode, repos = discover_repos(resolved_root, max_depth=max_depth)

    all_files: list[dict] = []
    repo_summaries: list[dict] = []
    modules: dict[str, dict] = defaultdict(lambda: {"files": 0, "added": 0, "deleted": 0})
    risk_hits: dict[str, list[str]] = defaultdict(list)
    hygiene_warnings: list[str] = []
    all_commits: list[dict] = []

    for repo_dir in repos:
        repo_name = (
            repo_dir.name
            if mode == "single-repo"
            else repo_dir.relative_to(resolved_root).as_posix()
        )
        rc_b, b_out, _ = run_git(["rev-parse", "--abbrev-ref", "HEAD"], repo_dir)
        branch = b_out.strip() if rc_b == 0 and b_out.strip() else "HEAD"
        rc_h, h_out, _ = run_git(["rev-parse", "--short", "HEAD"], repo_dir)
        has_head = rc_h == 0 and bool(h_out.strip())
        head_sha = h_out.strip() if has_head else "unborn"

        repo_records: list[dict] = []
        if base is not None:
            validate_ref(base, repo_dir)
            diff_cmds = [["diff", "--no-ext-diff", "-U3", "--src-prefix=a/", "--dst-prefix=b/", base, "--"]]
            scan_untracked = include_untracked and (".." not in base)
            if ".." in base:
                commit_range = base if "..." not in base else base.replace("...", "..", 1)
                rc_c, c_out, _ = run_git(
                    ["log", "-n", str(MAX_COMMITS), "--format=%h\t%ad\t%s", "--date=short", commit_range],
                    repo_dir,
                )
                if rc_c == 0:
                    for ln in c_out.splitlines():
                        ps = ln.split("\t", 2)
                        if len(ps) == 3:
                            all_commits.append({"repo": repo_name, "sha": ps[0], "date": ps[1], "subject": ps[2]})
        else:
            scan_untracked = include_untracked
            if has_head:
                diff_cmds = [["diff", "--no-ext-diff", "-U3", "--src-prefix=a/", "--dst-prefix=b/", "HEAD", "--"]]
            else:
                diff_cmds = [
                    ["diff", "--no-ext-diff", "-U3", "--src-prefix=a/", "--dst-prefix=b/", "--cached", "--"],
                    ["diff", "--no-ext-diff", "-U3", "--src-prefix=a/", "--dst-prefix=b/", "--"],
                ]

        seen_paths: set[str] = set()
        for cmd in diff_cmds:
            rc_d, patch_text, trunc = _read_bounded_diff(cmd, repo_dir)
            if trunc:
                hygiene_warnings.append(f"{repo_name} diff 体积超过上限，部分内容已截断")
            if rc_d == 0 or trunc:
                for rec in _parse_unified_diff(patch_text, repo_dir, repo_name, hygiene_warnings):
                    if rec["path"] in seen_paths:
                        continue
                    seen_paths.add(rec["path"])
                    repo_records.append(rec)

        if scan_untracked:
            rc_u, u_out, _ = run_git(["ls-files", "--others", "--exclude-standard"], repo_dir)
            if rc_u == 0:
                for rel in sorted(x.strip() for x in u_out.splitlines() if x.strip()):
                    rel_clean = _clean_rel_path(rel)
                    if rel_clean in seen_paths:
                        continue
                    rec = _build_untracked_record(repo_dir, repo_name, rel_clean, hygiene_warnings)
                    if rec is not None:
                        seen_paths.add(rel_clean)
                        repo_records.append(rec)

        repo_added = 0
        repo_deleted = 0
        for rec in repo_records:
            file_id = f"{repo_name}/{rec['path']}"
            display_path = rec["path"] if mode == "single-repo" else file_id
            tags = _compute_file_risks(rec["all_paths"], rec["added"], rec["deleted"])
            for t in tags:
                risk_hits[t].append(display_path)
            for cp in rec["all_paths"]:
                if ".agent-work/" in cp or ".agent-work" in Path(cp).parts:
                    hygiene_warnings.append(f"禁止入库路径进入 diff：{file_id}")

            mod_key = f"{repo_name}/{rec['path'].split('/', 1)[0]}" if mode == "multi-repo" else (
                rec["path"].split("/", 1)[0] if "/" in rec["path"] else "(root)"
            )
            modules[mod_key]["files"] += 1
            modules[mod_key]["added"] += rec["added"]
            modules[mod_key]["deleted"] += rec["deleted"]

            repo_added += rec["added"]
            repo_deleted += rec["deleted"]

            all_files.append(
                {
                    "id": file_id,
                    "repo": repo_name,
                    "path": rec["path"],
                    "display_path": display_path,
                    "old_path": rec["old_path"],
                    "status": rec["status"],
                    "added": rec["added"],
                    "deleted": rec["deleted"],
                    "is_binary": rec["is_binary"],
                    "is_noise": rec["is_noise"],
                    "language": rec["language"],
                    "risk_tags": tags,
                    "risk_signals": rec.get("risk_signals", []),
                    "symbols": rec["symbols"],
                    "imports": rec.get("imports", []),
                    "mentioned_types": rec.get("mentioned_types", []),
                    "hunks": rec["hunks"],
                    "truncated": rec["truncated"],
                }
            )

        repo_summaries.append(
            {
                "name": repo_name,
                "path": str(repo_dir),
                "branch": branch,
                "head": head_sha,
                "file_count": len(repo_records),
                "added": repo_added,
                "deleted": repo_deleted,
            }
        )

    added_total = sum(f["added"] for f in all_files)
    deleted_total = sum(f["deleted"] for f in all_files)
    core_files = [f for f in all_files if not f["is_noise"]]
    noise_files = [f for f in all_files if f["is_noise"]]
    total_lines = added_total + deleted_total
    split_advised = total_lines > 600 or len(modules) >= 4
    signal_counts: dict[str, int] = {}
    modified_core = 0
    added_core = 0
    for f in core_files:
        if f["status"] in ("added", "untracked"):
            added_core += 1
        else:
            modified_core += 1
        for sig in f.get("risk_signals", []):
            signal_counts[sig] = signal_counts.get(sig, 0) + 1
    blast_radius = {
        "modified_core": modified_core,
        "added_core": added_core,
        "signal_counts": signal_counts,
    }

    return {
        "mode": mode,
        "workspace_name": resolved_root.name,
        "workspace_root": str(resolved_root),
        "base": base or "HEAD+worktree",
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "repos": repo_summaries,
        "file_count": len(all_files),
        "core_file_count": len(core_files),
        "noise_file_count": len(noise_files),
        "added": added_total,
        "deleted": deleted_total,
        "total_lines": total_lines,
        "blast_radius": blast_radius,
        "modules": [
            {"name": k, **v}
            for k, v in sorted(modules.items(), key=lambda kv: (-(kv[1]["added"] + kv[1]["deleted"]), kv[0]))
        ],
        "files": all_files,
        "commits": all_commits[:MAX_COMMITS],
        "risk_tags": {k: sorted(set(v)) for k, v in sorted(risk_hits.items())},
        "hygiene_warnings": sorted(set(hygiene_warnings)),
        "split_advised": split_advised,
    }


def compact_scan_summary(scan_data: dict) -> dict:
    """裁剪逐行 diff 正文，保留文件元数据、hunk 头与关键符号，方便 AI 快速阅读建立导览。"""
    compact_files = []
    for f in scan_data.get("files", []):
        compact_files.append(
            {
                "id": f["id"],
                "repo": f["repo"],
                "path": f["path"],
                "display_path": f["display_path"],
                "status": f["status"],
                "added": f["added"],
                "deleted": f["deleted"],
                "is_binary": f["is_binary"],
                "is_noise": f["is_noise"],
                "language": f["language"],
                "risk_tags": f["risk_tags"],
                "risk_signals": f.get("risk_signals", []),
                "symbols": f["symbols"],
                "imports": f.get("imports", [])[:20],
                "hunks": [h["header"] for h in f.get("hunks", [])][:12],
            }
        )
    return {
        k: v
        for k, v in scan_data.items()
        if k != "files"
    } | {"files": compact_files}


def render_pr_markdown(scan_data: dict, brief: dict | None = None, comments: list[dict] | None = None) -> str:
    """结合扫码统计与作者评审简报，生成审阅者友好的 PR/MR Markdown 说明。"""
    brief = brief or {}
    title = brief.get("title") or f"{scan_data['workspace_name']} 变更说明"
    goal = brief.get("goal") or brief.get("summary") or "<补充本次改动解决的业务或工程问题>"
    design = brief.get("design") or ""
    tradeoffs = brief.get("tradeoffs") or []
    verification = brief.get("verification") or ""

    lines = [
        f"## {title}",
        "",
        f"- **工作区**：`{scan_data['workspace_name']}`（{scan_data['mode']} · 基线 `{scan_data['base']}`）",
        f"- **规模**：{scan_data['file_count']} 个文件（核心 {scan_data['core_file_count']} / 配置噪音 {scan_data['noise_file_count']}），`+{scan_data['added']} / -{scan_data['deleted']}`",
        "",
        "### 背景与目标",
        f"- {goal}",
    ]
    if design:
        lines.extend(["", "### 整体设计思路", f"- {design}"])
    if tradeoffs:
        lines.extend(["", "### 关键取舍"])
        for t in tradeoffs:
            if isinstance(t, dict):
                lbl = str(t.get("label") or "").strip()
                det = str(t.get("detail") or "").strip()
                lines.append(f"- **{lbl}**：{det}" if lbl else f"- {det}")
            else:
                lines.append(f"- {t}")

    lines.extend(["", "### 仓库与模块变更摘要"])
    for r in scan_data.get("repos", []):
        lines.append(f"- 仓库 `{r['name']}`（`{r['branch']}` @ `{r['head']}`）：{r['file_count']} 文件（`+{r['added']} / -{r['deleted']}`）")
    for m in scan_data.get("modules", [])[:15]:
        lines.append(f"  - 模块 `{m['name']}`：{m['files']} 文件（`+{m['added']} / -{m['deleted']}`）")

    lines.extend(["", "### 重点人工审阅风险"])
    if scan_data.get("risk_tags"):
        for tag, paths in scan_data["risk_tags"].items():
            more = f" 等共 {len(paths)} 个文件" if len(paths) > 6 else ""
            lines.append(f"- **{tag}**：{', '.join(f'`{p}`' for p in paths[:6])}{more}")
    else:
        lines.append("- 未命中鉴权/计费/迁移/CI/删文件高危路径")

    if scan_data.get("hygiene_warnings"):
        lines.extend(["", "### 合入前拦截提醒"])
        for w in scan_data["hygiene_warnings"][:40]:
            lines.append(f"- ⚠️ {w}")

    if comments:
        unresolved = [c for c in comments if c.get("status") != "resolved"]
        if unresolved:
            lines.extend(["", f"### 尚未关闭的评审意见（{len(unresolved)} 条）"])
            for c in unresolved[:20]:
                loc = f"{c.get('file_id', '')}:{c.get('line')}" if c.get("line") else c.get("file_id", "")
                lines.append(f"- [{c.get('status')}] `{loc}`：{c.get('text')}")

    lines.extend([
        "",
        "### 验证证据",
        f"- {verification or '<填入实际执行的构建/单测命令、范围及结果>'}",
        "",
        "### 灰度与回滚预案",
        "- 灰度开关 / 影响面：<说明开关或影响边界>",
        "- 回滚步骤：<说明直接回滚提交或需配套回滚顺序>",
    ])
    return "\n".join(lines) + "\n"
