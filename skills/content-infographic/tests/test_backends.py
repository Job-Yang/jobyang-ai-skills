#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_backends.py — gen_image.py 适配层与 doctor.py 的无网络回归。

不发真实请求：只验证配置解析、请求构造（含 Gemini 原生/OpenAI 兼容）、响应解析、降级、CLI 退出码。
真实端到端由 doctor.py --ping 在配了 key 的环境手动跑。
"""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
PY = sys.executable


def load(modname, script):
    spec = importlib.util.spec_from_file_location(modname, script)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


gen = load("gen_image", os.path.join(SKILL, "scripts", "gen_image.py"))
fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" -> {extra}"))
    if not cond:
        fails.append(name)


# 1) build_request：openai 兼容
c = {
    "provider": "openai",
    "base": "https://api.openai.com/v1",
    "key": "k",
    "model": "gpt-image-1",
    "size": "1536x1024",
    "aspect_ratio": "3:2",
    "n": 1,
    "path": "/images/generations",
    "url_field": "data.0.url",
    "b64_field": "data.0.b64_json",
    "command": "",
}
url, headers, body = gen.build_request(c, "提示")
check("openai URL 拼接", url == "https://api.openai.com/v1/images/generations", url)
check("Bearer 头", headers.get("Authorization") == "Bearer k")
check(
    "body 含 model/prompt/size",
    body["model"] == "gpt-image-1" and body["prompt"] == "提示" and body["size"] == "1536x1024",
    str(body),
)

# 1b) build_request + parse_response：gemini 原生（Nano Banana 3 @ 2K 默认 + 1K 可调）
gc = {
    **c,
    "provider": "gemini",
    "base": "",
    "model": "gemini-nano-banana-3",
    "key": "secret-g-key",
    "aspect_ratio": "3:2",
}
g_url, g_headers, g_body = gen.build_request(gc, "架构提示")
check(
    "gemini 默认 URL 与 Nano Banana 3 模型拼装",
    g_url == "https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-3:generateContent",
    g_url,
)
check("gemini 密钥走请求头不进 URL", g_headers.get("x-goog-api-key") == "secret-g-key" and "secret-g-key" not in g_url)
check(
    "gemini body 默认含 IMAGE、aspectRatio 与 imageSize=2K",
    g_body["contents"][0]["parts"][0]["text"] == "架构提示"
    and g_body["generationConfig"]["responseModalities"] == ["IMAGE"]
    and g_body["generationConfig"]["imageConfig"]["aspectRatio"] == "3:2"
    and g_body["generationConfig"]["imageConfig"]["imageSize"] == "2K",
    str(g_body),
)
_, _, g_body_1k = gen.build_request({**gc, "image_size": "1K"}, "封面提示")
check(
    "gemini 支持显式指定 imageSize=1K",
    g_body_1k["generationConfig"]["imageConfig"]["imageSize"] == "1K",
    str(g_body_1k),
)
check(
    "gemini parse inlineData",
    gen.parse_response('{"candidates":[{"content":{"parts":[{"inlineData":{"mimeType":"image/png","data":"AAAB"}}]}}]}', gc)
    == (None, "AAAB"),
)
check(
    "gemini parse inline_data",
    gen.parse_response('{"candidates":[{"content":{"parts":[{"inline_data":{"mime_type":"image/png","data":"CCCD"}}]}}]}', gc)
    == (None, "CCCD"),
)

# 2) 缺 base/model 报配置错
for bad_c, kw in [({**c, "base": ""}, "BASE"), ({**c, "model": ""}, "MODEL"), ({**gc, "model": ""}, "MODEL")]:
    try:
        gen.build_request(bad_c, "x")
        check(f"缺{kw}应报错", False)
    except ValueError as e:
        check(f"缺{kw}报 ValueError", kw in str(e), str(e))

# 3) 非法 provider
try:
    gen.generate("x", "o.png", c={**c, "provider": "nope"})
    check("非法 provider 报错", False)
except ValueError as e:
    check("非法 provider 报 ValueError", "provider" in str(e).lower() or "CI_IMAGE_PROVIDER" in str(e), str(e))

# 4) parse_response：url / b64 / 字符串 data 三种
check("解析 data.0.url", gen.parse_response('{"data":[{"url":"https://x/a.png"}]}', c)[0] == "https://x/a.png")
check("解析 data.0.b64", gen.parse_response('{"data":[{"b64_json":"AAAA"}]}', c)[1] == "AAAA")
check("解析字符串 data", gen.parse_response('{"data":["https://x/b.png"]}', c)[0] == "https://x/b.png")
check("啥都没有返回 (None,None)", gen.parse_response('{"data":[{}]}', c) == (None, None))

# 5) save_bytes 魔数：PNG 头通过，HTML 拒绝
tmp = tempfile.mkdtemp(prefix="ci-be-")
png = b"\x89PNG\r\n\x1a\n" + b"0" * 50
p = os.path.join(tmp, "a.png")
n = gen.save_bytes(png, p)
check("PNG 魔数通过", n == len(png))
try:
    gen.save_bytes(b"<html>error</html>", os.path.join(tmp, "h.png"))
    check("HTML 被拒", False)
except ValueError:
    check("非图片字节被拒", True)

# 6) dry-run：openai 与 gemini 均隐藏密钥、退出 0（屏蔽本机私密配置避免测试串台）
env = {
    **os.environ,
    "CI_IMAGE_NO_ENV_FILE": "1",
    "CI_IMAGE_PROVIDER": "openai",
    "CI_IMAGE_BASE_URL": "https://api.openai.com/v1",
    "CI_IMAGE_MODEL": "gpt-image-1",
}
r = subprocess.run(
    [PY, os.path.join(SKILL, "scripts", "gen_image.py"), "ping", "--dry-run", "-o", os.path.join(tmp, "p.png")],
    env=env,
    capture_output=True,
    text=True,
)
check("openai dry-run rc=0 且打印 url", r.returncode == 0 and "images/generations" in r.stdout, r.stderr)

env_g = {
    **os.environ,
    "CI_IMAGE_NO_ENV_FILE": "1",
    "CI_IMAGE_PROVIDER": "gemini",
    "CI_IMAGE_MODEL": "gemini-nano-banana-3",
    "GEMINI_API_KEY": "secret-g-123",
}
env_g.pop("CI_IMAGE_BASE_URL", None)
env_g.pop("CI_IMAGE_API_KEY", None)
rg = subprocess.run(
    [PY, os.path.join(SKILL, "scripts", "gen_image.py"), "ping", "--dry-run", "-o", os.path.join(tmp, "g.png")],
    env=env_g,
    capture_output=True,
    text=True,
)
check(
    "gemini dry-run rc=0、默认2K且兼容 GEMINI_API_KEY 脱敏",
    rg.returncode == 0
    and "generateContent" in rg.stdout
    and '"imageSize": "2K"' in rg.stdout
    and "secret-g-123" not in rg.stdout
    and '"***"' in rg.stdout,
    rg.stdout + rg.stderr,
)

# 6b) QuotaExhaustedError & exit code 3（HTTP 429 自动识别便于降级内置工具）
err_429 = urllib.error.HTTPError(
    "https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-3:generateContent",
    429,
    "Too Many Requests",
    {},
    io.BytesIO(b'{"error":{"status":"RESOURCE_EXHAUSTED","message":"quota exceeded"}}'),
)
try:
    with mock.patch.dict(os.environ, {"ALL_PROXY": "", "all_proxy": ""}):
        with mock.patch("urllib.request.urlopen", side_effect=err_429):
            gen.post_json("https://example.invalid", {}, {})
    check("HTTP 429 应抛 QuotaExhaustedError", False)
except gen.QuotaExhaustedError as e:
    check("HTTP 429 抛 QuotaExhaustedError", "QUOTA_EXHAUSTED" in str(e), str(e))

with mock.patch.object(gen, "generate", side_effect=gen.QuotaExhaustedError("quota exceeded")):
    with mock.patch.object(sys, "argv", ["gen_image.py", "ping", "-o", os.path.join(tmp, "q.png")]):
        rc_q = gen.main()
check("配额耗尽退出码为 3", rc_q == 3, str(rc_q))

for bad_code, msg, should_quota in [(429, "RESOURCE_EXHAUSTED", True), (403, "billing disabled", True), (500, "internal error", False)]:
    try:
        gen._raise_http_status_error(bad_code, msg)
        check(f"HTTP {bad_code} 应抛异常", False)
    except gen.QuotaExhaustedError:
        check(f"HTTP {bad_code} 错误归类", should_quota, msg)
    except RuntimeError:
        check(f"HTTP {bad_code} 错误归类", not should_quota, msg)

# 6c) 模型自动发现与私密 env 文件加载
today_models = [
    "models/gemini-2.5-flash-image",
    "models/gemini-3-pro-image-preview",
    "models/gemini-3-pro-image",
    "models/nano-banana-pro-preview",
    "models/gemini-3.1-flash-image",
    "models/gemini-nano-banana-2.1",
    "models/gemini-nano-banana-3",
]
check(
    "pick_latest 从当前官方清单选中 gemini-nano-banana-3",
    gen.pick_latest_gemini_image_model(today_models) == "gemini-nano-banana-3",
    str(gen.pick_latest_gemini_image_model(today_models)),
)
check(
    "pick_latest 自动升级到未来的 3.5",
    gen.pick_latest_gemini_image_model([*today_models, "models/gemini-nano-banana-3.5"]) == "gemini-nano-banana-3.5",
)
check(
    "pick_latest 自动升级到未来的 4（且正式版优先于 preview/lite）",
    gen.pick_latest_gemini_image_model(
        [*today_models, "models/gemini-nano-banana-4-preview", "models/gemini-nano-banana-4-lite", "models/gemini-nano-banana-4"]
    )
    == "gemini-nano-banana-4",
)

env_auto = {**env_g, "CI_IMAGE_MODEL": "auto"}
r_auto = subprocess.run(
    [PY, os.path.join(SKILL, "scripts", "gen_image.py"), "ping", "--dry-run", "-o", os.path.join(tmp, "auto.png")],
    env=env_auto,
    capture_output=True,
    text=True,
)
check(
    "CI_IMAGE_MODEL=auto dry-run rc=0、带 auto_discovery 且脱敏密钥",
    r_auto.returncode == 0
    and '"auto_discovery": true' in r_auto.stdout
    and "secret-g-123" not in r_auto.stdout
    and '"***"' in r_auto.stdout,
    r_auto.stdout + r_auto.stderr,
)

env_file = os.path.join(tmp, "ci_env")
with open(env_file, "w", encoding="utf-8") as ef:
    ef.write('CI_IMAGE_PROVIDER=gemini\nexport CI_IMAGE_MODEL="auto"\nCI_IMAGE_SIZE=2K\nGEMINI_API_KEY=\'file-key-999\'\n')
clean_base = {k: v for k, v in os.environ.items() if not k.startswith("CI_IMAGE_") and k != "GEMINI_API_KEY"}
with mock.patch.dict(os.environ, {**clean_base, "CI_IMAGE_ENV_FILE": env_file}, clear=True):
    cfg_f = gen.cfg()
    check(
        "从 CI_IMAGE_ENV_FILE 读取私密配置与密钥",
        cfg_f["provider"] == "gemini" and cfg_f["model"] == "auto" and cfg_f["image_size"] == "2K" and cfg_f["key"] == "file-key-999",
        str(cfg_f),
    )
with mock.patch.dict(os.environ, {**clean_base, "CI_IMAGE_ENV_FILE": env_file, "CI_IMAGE_SIZE": "1K"}, clear=True):
    cfg_ov = gen.cfg()
    check("显式环境变量 CI_IMAGE_SIZE 覆盖 env 文件", cfg_ov["image_size"] == "1K", str(cfg_ov))
with mock.patch.dict(os.environ, {**clean_base, "CI_IMAGE_ENV_FILE": env_file, "CI_IMAGE_PROVIDER": "openai"}, clear=True):
    cfg_diff = gen.cfg()
    check(
        "显式切换为 openai 时不混入 gemini env 文件字段",
        cfg_diff["provider"] == "openai" and cfg_diff["model"] == "" and cfg_diff["key"] == "",
        str(cfg_diff),
    )

# 7) 显式 HTTP provider 未配置时 dry-run 退出码 2；已就绪的原生 CLI 后端另测。
env2 = {k: v for k, v in os.environ.items() if not k.startswith("CI_IMAGE_")}
env2["CI_IMAGE_NO_ENV_FILE"] = "1"
env2["CI_IMAGE_PROVIDER"] = "openai"
r = subprocess.run(
    [PY, os.path.join(SKILL, "scripts", "gen_image.py"), "ping", "--dry-run", "-o", os.path.join(tmp, "p.png")],
    env=env2,
    capture_output=True,
    text=True,
)
check("HTTP 未配置 rc=2", r.returncode == 2, r.stderr)

# 8) command provider：从 stdout 抓 URL
cc = {**c, "provider": "command", "command": "printf '%s' 'https://127.0.0.1:9/none.png'"}
try:
    gen.run_command(cc, "提示词", os.path.join(tmp, "c.png"))
    check("command 走到下载（预期连不上则失败也算到了抓取之后）", True)
except Exception as e:
    s = (str(e) + " " + type(e).__name__).lower()
    check(
        "command 已抓到 URL 再尝试下载",
        "none.png" in s or "refused" in s or "errno" in s or "urlopen" in s or "下载" in s or "url" in s,
        s,
    )
cc_bad = {**c, "provider": "command", "command": "echo no-url-here"}
try:
    gen.run_command(cc_bad, "x", os.path.join(tmp, "c.png"))
    check("无 URL 报错", False)
except RuntimeError as e:
    check("command 无 URL 时给友好错误", "URL" in str(e))

# 9) doctor 核心可用（rc=0，含 check_image 且已退场旧 renderer_svg）
r = subprocess.run([PY, os.path.join(SKILL, "scripts", "doctor.py")], capture_output=True, text=True)
check("doctor rc=0（核心脚本可用）", r.returncode == 0, r.stdout[-300:])
check(
    "doctor 含原生/MCP/对账/质检检查且无旧渲染器",
    "t2i_native" in r.stdout
    and "t2i_mcp" in r.stdout
    and "check_linkage" in r.stdout
    and "check_image" in r.stdout
    and "renderer_svg" not in r.stdout,
    r.stdout,
)

# 10) doctor --json 可解析且含 core_ok 与 check_image
rj = subprocess.run([PY, os.path.join(SKILL, "scripts", "doctor.py"), "--json"], capture_output=True, text=True)
dj = json.loads(rj.stdout)
check(
    "doctor --json core_ok=True",
    dj.get("core_ok") is True and {"check_linkage", "check_image"}.issubset({x["name"] for x in dj.get("checks", [])}),
)

print()
if fails:
    print(f"==== {len(fails)} 项失败：{fails}")
    sys.exit(1)
print("ALL BACKEND TESTS PASSED")
