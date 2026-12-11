#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen_image.py — 跨平台文生图的「薄适配层」，零三方依赖（仅标准库）。

定位：内容信息图以「高自由度文生图 + 同文风格统一 + 事前对账与事后质检」为主路径；
换平台只换原生工具或环境变量/本地配置文件，技能主干不绑定任何单一模型或静态版本号。

优先级：
  1) 用户显式配置的高配文生图接口（如 Gemini `CI_IMAGE_MODEL=auto` @ `2K`，或 `~/.config/content-infographic/env`）
     或文生图 MCP（遇配额耗尽退出码 3 时自动降级至 2）；
  2) 宿主原生图像工具或内置生图子代理（零配置，吃宿主会员额度，严格单次少字不重绘）；
  3) 本脚本未显式配置 HTTP 时，自动探测本机可用的 Ferry＋官方 Codex 原生后端或外部命令。

支持的 provider：
  gemini      : POST {base}/models/{model}:generateContent (x-goog-api-key, inlineData b64)；
                `CI_IMAGE_MODEL=auto` 会实时查 `:models` 接口自动挑选最高代次（如 Nano Banana 3 → 3.5 → 4）
  ferry_codex : 独立 CODEX_HOME，通过本机 Ferry 账号调用官方 Codex 原生图片工具
  openai      : POST {base}/images/generations            data[0].url|b64_json
  ark         : 火山方舟，同 OpenAI 兼容，model=doubao-seedream-*
  generic     : 自定义 base + path + 响应里图片字段的 JSON 路径
  command     : 不发 HTTP，执行一条外部命令（厂商 CLI 等），从 stdout 抓第一个 http(s) 图片 URL
配置走环境变量或本机私密配置文件 `~/.config/content-infographic/env`（mode 600，不写进仓库）：
  CI_IMAGE_PROVIDER      gemini|ferry_codex|openai|ark|generic|command（未配置时自动探测 Ferry）
  CI_IMAGE_BASE_URL      如 https://generativelanguage.googleapis.com/v1beta 、https://api.openai.com/v1
  CI_IMAGE_API_KEY       Bearer 或 Gemini API 密钥（provider=gemini 时亦自动兼容 GEMINI_API_KEY）
  CI_IMAGE_MODEL         推荐 auto（自动追新），或指定如 gemini-nano-banana-3 / gpt-image-1 / doubao-seedream-5-0
  CI_IMAGE_SIZE          Gemini 默认 2K（3:2 对应 2496x1664，支持 512/1K/2K/4K/8K）；OpenAI/方舟默认 1536x1024
  CI_IMAGE_ASPECT_RATIO  Gemini 默认 3:2
  CI_IMAGE_N             出几张，默认 1
  CI_IMAGE_PATH          generic 模式自定义请求路径，默认 /images/generations
  CI_IMAGE_URL_FIELD     generic 模式响应里 URL 的 JSON 路径，如 data.0.url（默认 data.0.url）
  CI_IMAGE_COMMAND       command 模式执行的命令；{prompt} 占位符会被替换并经 shell 转义

用法：
  python3 gen_image.py "一句画面提示词（图上中文用引号写全）" -o out.png
  echo "提示词" | python3 gen_image.py --stdin -o out.png
  python3 gen_image.py "..." --dry-run          # 只打印将发出的请求，不联网（自检/排错用）
退出码：0 成功并落地图片；1 请求/下载失败；2 参数或配置错；3 配额/限流耗尽（可安全降级至宿主内置工具）。
"""
import argparse
import http.client
import importlib.util
import json
import os
import re
import shlex
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path
from types import ModuleType

PROVIDERS = {"gemini", "openai", "ark", "generic", "command", "ferry_codex"}
GEMINI_IMAGE_SIZES = {"512", "1K", "2K", "4K", "8K"}
DEFAULT_PATH = "/images/generations"
DEFAULT_GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"


class QuotaExhaustedError(RuntimeError):
    """远端生图接口额度或限流耗尽，可由调用方安全降级到宿主内置工具。"""


def default_env_file(env: dict[str, str] | None = None) -> Path:
    src = env if env is not None else os.environ
    override = src.get("CI_IMAGE_ENV_FILE", "").strip()
    if override:
        return Path(override).expanduser()
    xdg = src.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else (Path.home() / ".config")
    return base / "content-infographic" / "env"


def load_env_file(path: Path | None = None, env: dict[str, str] | None = None) -> dict[str, str]:
    src = env if env is not None else os.environ
    if src.get("CI_IMAGE_NO_ENV_FILE") == "1":
        return {}
    fp = path or default_env_file(src)
    try:
        text = fp.read_text(encoding="utf-8")
    except OSError:
        return {}
    parsed: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip()
        if len(v) >= 2 and ((v[0] == '"' and v[-1] == '"') or (v[0] == "'" and v[-1] == "'")):
            v = v[1:-1]
        if k:
            parsed[k] = v
    return parsed


def effective_env(env: dict[str, str] | None = None) -> dict[str, str]:
    merged = dict(os.environ if env is None else env)
    file_env = load_env_file(env=merged)
    if not file_env:
        return merged
    explicit_prov = merged.get("CI_IMAGE_PROVIDER", "").strip().lower()
    file_prov = file_env.get("CI_IMAGE_PROVIDER", "").strip().lower()
    if explicit_prov and file_prov and explicit_prov != file_prov:
        return merged
    for k, v in file_env.items():
        if not merged.get(k):
            merged[k] = v
    return merged


@lru_cache(maxsize=1)
def native_ferry() -> ModuleType:
    # Works with python -I: load only this trusted sibling, never a CWD module.
    path = Path(__file__).resolve().with_name("ferry_codex.py")
    spec = importlib.util.spec_from_file_location("ci_ferry_codex", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载 Ferry/Codex 后端：{path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cfg():
    env = effective_env()
    provider = env.get("CI_IMAGE_PROVIDER", "").strip().lower()
    if not provider:
        http_keys = ("CI_IMAGE_BASE_URL", "CI_IMAGE_MODEL", "CI_IMAGE_API_KEY")
        explicit_http = any(env.get(key) for key in http_keys)
        provider = "ferry_codex" if not explicit_http and native_ferry().available() else "openai"
    key = env.get("CI_IMAGE_API_KEY", "")
    image_size = ""
    if provider == "gemini":
        key = key or env.get("GEMINI_API_KEY", "")
        raw_size = env.get("CI_IMAGE_SIZE", "").strip().upper()
        image_size = raw_size if raw_size in GEMINI_IMAGE_SIZES else "2K"
    return {
        "provider": provider,
        "base": env.get("CI_IMAGE_BASE_URL", "").rstrip("/"),
        "key": key,
        "model": env.get("CI_IMAGE_MODEL", ""),
        "size": env.get("CI_IMAGE_SIZE", "1536x1024"),
        "image_size": image_size,
        "aspect_ratio": env.get("CI_IMAGE_ASPECT_RATIO", "3:2"),
        "n": int(env.get("CI_IMAGE_N", "1")),
        "path": env.get("CI_IMAGE_PATH", DEFAULT_PATH),
        "url_field": env.get("CI_IMAGE_URL_FIELD", "data.0.url"),
        "b64_field": env.get("CI_IMAGE_B64_FIELD", "data.0.b64_json"),
        "command": env.get("CI_IMAGE_COMMAND", ""),
    }


def pick_latest_gemini_image_model(model_names: list[str]) -> str | None:
    """从 `:models` 列表中选最新旗舰图像模型（优先 Nano Banana 系列按代次降序）。"""
    best_key = None
    best_name: str | None = None
    for raw in model_names:
        name = str(raw or "").strip()
        if name.startswith("models/"):
            name = name[len("models/"):]
        low = name.lower()
        if not name or "imagen" in low:
            continue
        is_nano = "nano-banana" in low
        is_gemini_img = "gemini-" in low and "image" in low
        if not (is_nano or is_gemini_img):
            continue
        ver_src = low[low.index("nano-banana"):] if is_nano else low
        nums = [int(x) for x in re.findall(r"\d+", ver_src)[:3]]
        while len(nums) < 3:
            nums.append(0)
        ver_tuple = tuple(nums)
        stability_rank = 0 if any(t in low for t in ("exp", "preview", "alpha", "beta")) else 1
        if "lite" in low:
            tier_rank = 0
        elif "flash" in low:
            tier_rank = 1
        elif "pro" in low:
            tier_rank = 3
        else:
            tier_rank = 2
        canonical_rank = 1 if low.startswith("gemini-nano-banana-") else 0
        rank = (1 if is_nano else 0, ver_tuple, stability_rank, tier_rank, canonical_rank, low)
        if best_key is None or rank > best_key:
            best_key = rank
            best_name = name
    return best_name


def _uses_socks_proxy() -> bool:
    ap = (os.environ.get("ALL_PROXY") or os.environ.get("all_proxy") or "").strip().lower()
    return ap.startswith("socks")


def _raise_http_status_error(status: int, detail: str) -> None:
    short = detail[:600]
    low = short.lower()
    if status == 429 or (
        status in (402, 403, 429)
        and any(tok in low for tok in ("resource_exhausted", "quota", "rate limit", "billing"))
    ):
        raise QuotaExhaustedError(f"QUOTA_EXHAUSTED (HTTP {status})：{short}") from None
    raise RuntimeError(f"HTTP {status}：{short}") from None


def _ssl_context() -> ssl.SSLContext:
    env_ca = os.environ.get("SSL_CERT_FILE", "").strip()
    for candidate in (env_ca, "/etc/ssl/cert.pem", "/private/etc/ssl/cert.pem"):
        if candidate and os.path.isfile(candidate):
            return ssl.create_default_context(cafile=candidate)
    try:
        import certifi  # type: ignore[import-not-found]
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _socks5_tunnel(proxy_host: str, proxy_port: int, dest_host: str, dest_port: int, timeout: int) -> socket.socket:
    sock = socket.create_connection((proxy_host, proxy_port), timeout=timeout)
    try:
        sock.sendall(b"\x05\x01\x00")
        greeting = sock.recv(2)
        if greeting != b"\x05\x00":
            raise RuntimeError(f"SOCKS5 握手失败：{greeting!r}")
        hb = dest_host.encode("idna")
        sock.sendall(b"\x05\x01\x00\x03" + bytes([len(hb)]) + hb + struct.pack(">H", dest_port))
        hdr = sock.recv(4)
        if len(hdr) < 4 or hdr[1] != 0:
            raise RuntimeError(f"SOCKS5 建连失败：{hdr!r}")
        atyp = hdr[3]
        if atyp == 1:
            sock.recv(4)
        elif atyp == 3:
            ln = sock.recv(1)[0]
            sock.recv(ln)
        elif atyp == 4:
            sock.recv(16)
        sock.recv(2)
        return sock
    except Exception:
        sock.close()
        raise


def _socks5_request(method: str, url: str, headers: dict | None = None,
                    body_bytes: bytes | None = None, timeout: int = 180) -> bytes:
    proxy_url = (os.environ.get("ALL_PROXY") or os.environ.get("all_proxy") or "").strip()
    pu = urllib.parse.urlsplit(proxy_url)
    phost = pu.hostname or "127.0.0.1"
    pport = pu.port or 1080
    ctx = _ssl_context()

    cur_url = url
    cur_method = method
    cur_body = body_bytes
    cur_headers = dict(headers or {})
    for _ in range(4):
        parts = urllib.parse.urlsplit(cur_url)
        scheme = parts.scheme.lower()
        dest_host = parts.hostname or ""
        dest_port = parts.port or (443 if scheme == "https" else 80)
        target_path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")

        class _SocksHTTP(http.client.HTTPConnection):
            def connect(self_inner):
                self_inner.sock = _socks5_tunnel(phost, pport, self_inner.host, self_inner.port, self_inner.timeout)

        class _SocksHTTPS(http.client.HTTPSConnection):
            def connect(self_inner):
                raw = _socks5_tunnel(phost, pport, self_inner.host, self_inner.port, self_inner.timeout)
                self_inner.sock = self_inner._context.wrap_socket(raw, server_hostname=self_inner.host)

        conn = (
            _SocksHTTPS(dest_host, dest_port, timeout=timeout, context=ctx)
            if scheme == "https"
            else _SocksHTTP(dest_host, dest_port, timeout=timeout)
        )
        try:
            conn.request(cur_method, target_path, body=cur_body, headers=cur_headers)
            resp = conn.getresponse()
            payload = resp.read()
            if resp.status in (301, 302, 303, 307, 308) and resp.getheader("Location") and cur_method == "GET":
                cur_url = urllib.parse.urljoin(cur_url, resp.getheader("Location"))
                cur_headers = {"User-Agent": "Mozilla/5.0"}
                cur_body = None
                continue
            if resp.status >= 400:
                _raise_http_status_error(resp.status, payload.decode("utf-8", "replace"))
            return payload
        finally:
            conn.close()
    raise RuntimeError(f"重定向次数过多：{url}")


def get_json(url: str, headers: dict | None = None, timeout: int = 30) -> str:
    if _uses_socks_proxy():
        return _socks5_request("GET", url, headers=headers, timeout=timeout).decode("utf-8")
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        _raise_http_status_error(e.code, e.read().decode("utf-8", "replace"))


def discover_gemini_image_model(base: str, key: str, timeout: int = 30) -> str:
    if not key:
        raise ValueError("自动选模型需要先配置 GEMINI_API_KEY 或 CI_IMAGE_API_KEY")
    raw = get_json(f"{base.rstrip('/')}/models?pageSize=200", headers={"x-goog-api-key": key}, timeout=timeout)
    data = json.loads(raw)
    all_names = []
    gen_names = []
    for item in data.get("models", []):
        if not isinstance(item, dict):
            continue
        name = item.get("name", "")
        if not name:
            continue
        all_names.append(name)
        methods = item.get("supportedGenerationMethods")
        if not isinstance(methods, list) or "generateContent" in methods:
            gen_names.append(name)
    chosen = pick_latest_gemini_image_model(gen_names) or pick_latest_gemini_image_model(all_names)
    if not chosen:
        raise RuntimeError("当前 API Key 的可用模型列表中未发现 Gemini/Nano Banana 图像生成模型")
    return chosen


def build_request(c: dict, prompt: str):
    """纯函数：构造 (url, headers, body)。便于不联网单测。"""
    if c["provider"] in {"command", "ferry_codex"}:
        return None
    if c["provider"] == "gemini":
        if not c["model"]:
            raise ValueError("缺 CI_IMAGE_MODEL")
        base = (c.get("base") or DEFAULT_GEMINI_BASE).rstrip("/")
        url = f"{base}/models/{c['model']}:generateContent"
        headers = {"Content-Type": "application/json"}
        if c["key"]:
            headers["x-goog-api-key"] = c["key"]
        img_size = str(c.get("image_size") or "").strip().upper()
        if img_size not in GEMINI_IMAGE_SIZES:
            candidate = str(c.get("size") or "").strip().upper()
            img_size = candidate if candidate in GEMINI_IMAGE_SIZES else "2K"
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseModalities": ["IMAGE"],
                "imageConfig": {
                    "aspectRatio": c.get("aspect_ratio", "3:2"),
                    "imageSize": img_size,
                },
            },
        }
        return url, headers, body
    if not c["base"]:
        raise ValueError("缺 CI_IMAGE_BASE_URL")
    if not c["model"]:
        raise ValueError("缺 CI_IMAGE_MODEL")
    url = c["base"] + (c["path"] if c["path"].startswith("/") else "/" + c["path"])
    headers = {"Content-Type": "application/json"}
    if c["key"]:
        headers["Authorization"] = "Bearer " + c["key"]
    body = {"model": c["model"], "prompt": prompt, "size": c["size"], "n": c["n"]}
    body["response_format"] = "url"
    return url, headers, body


def _dig(obj, dotted: str):
    cur = obj
    for part in dotted.split("."):
        if part == "":
            continue
        if isinstance(cur, list):
            cur = cur[int(part)]
        elif isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
        if cur is None:
            return None
    return cur


def parse_response(raw: str, c: dict):
    """纯函数：从响应 JSON 取 (url, b64)。"""
    d = json.loads(raw)
    if c.get("provider") == "gemini":
        for cand in d.get("candidates", []):
            parts = cand.get("content", {}).get("parts", [])
            for part in parts:
                inline = part.get("inlineData") or part.get("inline_data")
                if isinstance(inline, dict) and inline.get("data"):
                    return None, inline["data"]
        return None, None
    url = _dig(d, c["url_field"])
    b64 = _dig(d, c["b64_field"])
    if not url and not b64:
        if isinstance(d.get("data"), list) and d["data"] and isinstance(d["data"][0], str):
            url = d["data"][0]
        elif isinstance(d.get("url"), str):
            url = d["url"]
    return url, b64


def is_image(head: bytes):
    return (head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff")
            or head[:4] == b"RIFF" and head[8:12] == b"WEBP")


def inspect_image_meta(data: bytes) -> tuple[str | None, int | None, int | None]:
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return "png", int(w), int(h)
    if data.startswith(b"\xff\xd8\xff"):
        i, n = 2, len(data)
        while i < n:
            while i < n and data[i] == 0xFF:
                i += 1
            if i >= n:
                break
            marker = data[i]
            i += 1
            if marker in (0xD8, 0xD9, 0x00) or (0xD0 <= marker <= 0xD7):
                continue
            if i + 2 > n:
                break
            seg_len = struct.unpack(">H", data[i:i + 2])[0]
            if seg_len < 2 or i + seg_len > n:
                break
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF) and seg_len >= 7:
                h, w = struct.unpack(">HH", data[i + 3:i + 7])
                return "jpeg", int(w), int(h)
            i += seg_len
        return "jpeg", None, None
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", None, None
    return None, None, None


def save_bytes(data: bytes, out: str):
    if not is_image(data[:16]):
        raise ValueError("返回内容不是图片（可能是错误页/鉴权失败）")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        f.write(data)
    return len(data)


def download(url: str, out: str, headers=None):
    url = quote_url(url)
    hdrs = headers or {"User-Agent": "Mozilla/5.0"}
    if _uses_socks_proxy():
        return save_bytes(_socks5_request("GET", url, headers=hdrs, timeout=120), out)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=120) as r:
        return save_bytes(r.read(), out)


def quote_url(url: str) -> str:
    """对 URL 的 host 做 IDNA、path/query 做百分号编码，保留已编码的 %XX 与保留字符。"""
    import urllib.parse as up
    parts = up.urlsplit(url)
    host = parts.hostname.encode("idna").decode("ascii") if parts.hostname else ""
    if parts.port:
        host = f"{host}:{parts.port}"
    path = up.quote(parts.path, safe="/%")
    query = up.quote(parts.query, safe="=&%?+")
    return up.urlunsplit((parts.scheme, host, path, query, parts.fragment))


def post_json(url, headers, body, timeout=180):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    if _uses_socks_proxy():
        return _socks5_request("POST", url, headers=headers, body_bytes=data, timeout=timeout).decode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        _raise_http_status_error(e.code, e.read().decode("utf-8", "replace"))


def run_command(c: dict, prompt: str, out: str):
    if not c["command"]:
        raise ValueError("provider=command 但没配 CI_IMAGE_COMMAND")
    if "{prompt}" in c["command"]:
        cmd = c["command"].replace("{prompt}", shlex.quote(prompt))
    else:
        cmd = c["command"] + " " + shlex.quote(prompt)
    proc = subprocess.run(cmd.encode("utf-8"), shell=True, capture_output=True, timeout=300)
    stdout = proc.stdout.decode("utf-8", "replace")
    stderr = proc.stderr.decode("utf-8", "replace")
    if proc.returncode != 0:
        raise RuntimeError("外部命令失败：" + stderr.strip()[:400])
    m = re.search(r"https?://[^\s\"'<>]+?\.(?:png|jpe?g|webp)[^\s\"'<>]*", stdout)
    if m:
        return download(m.group(0), out)
    if os.path.exists(out):
        data = open(out, "rb").read()
        if is_image(data[:16]):
            return len(data)
    raise RuntimeError("没在命令输出里找到图片 URL，也没生成 out 文件：" + stdout.strip()[:300])


def generate(prompt: str, out: str, dry_run=False, c=None):
    c = c or cfg()
    if c["provider"] not in PROVIDERS:
        raise ValueError(f"CI_IMAGE_PROVIDER 必须是 {sorted(PROVIDERS)}，得到 {c['provider']}")
    if c["provider"] == "ferry_codex":
        return native_ferry().generate(prompt, out, dry_run=dry_run)
    if c["provider"] == "command":
        if dry_run:
            print("[dry-run] 将执行外部命令（prompt 已转义传入）")
            return None
        return run_command(c, prompt, out)

    auto_discovery = False
    if c["provider"] == "gemini" and str(c.get("model", "")).strip().lower() in ("auto", "latest"):
        auto_discovery = True
        if not dry_run:
            base = (c.get("base") or DEFAULT_GEMINI_BASE).rstrip("/")
            resolved = discover_gemini_image_model(base, c.get("key", ""))
            print(f"自动选取最新模型：{resolved}", file=sys.stderr)
            c = {**c, "model": resolved}

    req = build_request(c, prompt)
    if req is None:
        raise ValueError("内部错误")
    url, headers, body = req
    if dry_run:
        masked_headers = {}
        for k, v in headers.items():
            kl = k.lower()
            if kl == "authorization":
                masked_headers[k] = "Bearer ***"
            elif kl == "x-goog-api-key":
                masked_headers[k] = "***"
            else:
                masked_headers[k] = v
        preview = {"url": url, "headers": masked_headers, "body": body}
        if auto_discovery:
            preview["auto_discovery"] = True
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return None
    raw = post_json(url, headers, body)
    img_url, b64 = parse_response(raw, c)
    import base64
    if img_url:
        dl_headers = ({"Authorization": "Bearer " + c["key"]}
                      if c["key"] and os.environ.get("CI_IMAGE_DOWNLOAD_AUTH") == "1" else None)
        n = download(img_url, out, headers=dl_headers)
    elif b64:
        n = save_bytes(base64.b64decode(b64), out)
    else:
        raise RuntimeError("响应里既没有图片 URL 也没有 b64：" + raw[:400])
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="?")
    ap.add_argument("--stdin", action="store_true")
    ap.add_argument("-o", "--out")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    prompt = sys.stdin.read().strip() if args.stdin else (args.prompt or "")
    if not prompt:
        print("需要提示词（参数或 --stdin）", file=sys.stderr)
        return 2
    out_path = args.out or "out.png"
    try:
        n = generate(prompt, out_path, dry_run=args.dry_run)
    except QuotaExhaustedError as e:
        print(f"配额不足（可降级宿主内置生图）：{e}", file=sys.stderr)
        return 3
    except ValueError as e:
        print(f"配置错：{e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"生图失败：{e}", file=sys.stderr)
        return 1
    if not args.dry_run:
        meta = ""
        try:
            fmt, w, h = inspect_image_meta(Path(out_path).read_bytes()[:65536])
            if fmt and w and h:
                meta = f", {w}x{h} {fmt}"
            elif fmt:
                meta = f", {fmt}"
        except OSError:
            pass
        print(f"OK: 已保存图片 -> {out_path} ({n} bytes{meta})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
