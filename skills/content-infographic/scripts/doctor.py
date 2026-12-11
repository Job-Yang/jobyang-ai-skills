#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
doctor.py — 进场自检：当前环境 content-infographic 的图文对账与文生图后端能力。

脚本本身只依赖 Python 标准库，可探测对账/下载/生图脚本、Ferry＋Codex、command 与
Gemini/OpenAI/方舟 HTTP 后端；宿主直接提供的原生图像工具/生图子代理与 MCP 是否可用，
仍由调用方（agent）看工具清单，报告中标为 needs_agent_check。

检查项：
  python            版本（≥3.8）
  check_linkage     check_linkage.py 在位、可执行
  check_image       check_image.py 在位、可执行
  fetch_image       fetch_image.py 在位、可执行
  gen_image         gen_image.py 在位、可执行
  t2i_native        宿主原生文生图工具或内置生图子代理：needs_agent_check
  t2i_mcp           文生图 MCP：needs_agent_check（列出建议找的 MCP 名）
  t2i_ferry_codex   本机 Ferry＋官方 Codex 原生后端是否就绪
  t2i_http          command / gemini / openai / ark / generic HTTP 的 CI_IMAGE_* 配置
用法：
  python3 doctor.py             # 人类可读
  python3 doctor.py --json      # 机器可读
  python3 doctor.py --ping      # 对已就绪后端真发最小图验证端到端（耗额度）
退出码：0 核心脚本完备；1 核心脚本缺失。文生图后端缺失不致命（按缺口契约降级）。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)


def sh(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode == 0, (p.stdout + p.stderr).strip()


def sh_rc(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, (p.stdout + "\n" + p.stderr).strip()


def check_python():
    ok = sys.version_info >= (3, 8)
    return {"name": "python", "status": "pass" if ok else "fail",
            "detail": f"{sys.version_info.major}.{sys.version_info.minor}."
                      f"{sys.version_info.micro}（需 ≥3.8）"}


def check_script(name, filename, desc):
    p = os.path.join(HERE, filename)
    ok = os.path.exists(p)
    return {"name": name, "status": "pass" if ok else "fail",
            "detail": f"{desc}在位" if ok else f"缺 scripts/{filename}"}


def check_native():
    # 脚本无法知道宿主有没有原生图像工具或生图子代理；交给 agent 自查工具清单。
    return {"name": "t2i_native", "status": "needs_agent_check",
            "detail": "宿主是否有原生文生图工具或内置生图子代理（如 Antigravity image-generator / "
                      "豆包 image_gen / Codex gpt-image / Trae 视觉模型），"
                      "由 agent 看自身工具与子代理清单；有就优先直调"}


def check_mcp():
    return {"name": "t2i_mcp", "status": "needs_agent_check",
            "detail": "是否已接文生图 MCP（seedream_generate_image / OpenAI images / Imagen 等），"
                      "由 agent 查 MCP 配置；接了就用 MCP 工具"}


def _load_gen_image():
    import importlib.util
    path = os.path.join(HERE, "gen_image.py")
    spec = importlib.util.spec_from_file_location("ci_gen_image", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_http(ping=False):
    gi = _load_gen_image()
    c = gi.cfg()
    eff_env = gi.effective_env()
    # Respect explicit HTTP probe when no explicit provider is configured in env or config file
    provider = eff_env.get("CI_IMAGE_PROVIDER", "openai").strip().lower() or "openai"
    base = c.get("base", "")
    key = c.get("key", "")
    model = c.get("model", "")
    if provider == "command":
        cmd = c.get("command", "")
        ok = bool(cmd)
        return {"name": "t2i_http", "status": "pass" if ok else "warn",
                "detail": f"provider=command，外部命令{'已配' if ok else '未配 CI_IMAGE_COMMAND'}"}
    img_size = ""
    if provider == "gemini":
        img_size = c.get("image_size") or "2K"
        missing = [k for k, v in (("CI_IMAGE_MODEL", model),) if not v]
    else:
        missing = [k for k, v in (("CI_IMAGE_BASE_URL", base),
                                  ("CI_IMAGE_MODEL", model)) if not v]
    if missing:
        return {"name": "t2i_http", "status": "warn",
                "detail": "未配 HTTP 文生图（缺 " + "、".join(missing) + "）；"
                          "若宿主已有原生/MCP 文生图可忽略，否则见 references/backends.md 配置"}
    # 配置齐全：dry-run 验证请求能构造；可选 --ping 真发一张
    if ping and key:
        out = os.path.join(tempfile.mkdtemp(prefix="ci-ping-"), "ping.png")
        rc, msg = sh_rc([sys.executable, os.path.join(HERE, "gen_image.py"),
                         "一只简洁的橙色对勾图标，白底，无文字", "-o", out])
        ok = rc == 0 and os.path.exists(out)
        if rc == 3:
            return {"name": "t2i_http", "status": "warn",
                    "detail": "接口与自动选模已连通，但当前项目配额不足/处于 Free Tier（exit=3），运行时会自动降级至宿主内置生图工具；绑定计费或领取 Ultra 额度后即可直出 2K：" + msg[-240:]}
        dim_info = ""
        if ok:
            try:
                fmt, w, h = gi.inspect_image_meta(open(out, "rb").read(65536))
                if fmt and w and h:
                    dim_info = f" ({w}x{h} {fmt})"
            except OSError:
                pass
        return {"name": "t2i_http", "status": "pass" if ok else "fail",
                "detail": ("端到端生图成功：" + out + dim_info + (f" | {msg.splitlines()[-1]}" if msg else "")) if ok else "端到端失败：" + msg[-350:]}
    ok, msg = sh([sys.executable, os.path.join(HERE, "gen_image.py"), "ping",
                  "--dry-run", "-o", os.path.join(tempfile.gettempdir(), "ping.png")])
    key_hint = "未配 key，--ping 前需补 CI_IMAGE_API_KEY 或 GEMINI_API_KEY" if provider == "gemini" else "未配 key，--ping 前需补 CI_IMAGE_API_KEY"
    model_desc = f"{provider} / {model} / {img_size}" if img_size else f"{provider} / {model}"
    return {"name": "t2i_http",
            "status": "pass" if ok else ("warn" if not key else "fail"),
            "detail": (f"HTTP 配置齐全（{model_desc}），dry-run 通过；"
                       + (key_hint if not key else "可 --ping 实测"))
                      if ok else "请求构造失败：" + msg[-200:]}


def check_ferry_codex(ping=False):
    module = _load_gen_image()
    backend = module.native_ferry()
    if not backend.available():
        return {"name": "t2i_ferry_codex", "status": "skip",
                "detail": "可选本地 CLI 适配器未启用（通用环境无需配置；如需本机接入见 references/backends.md）"}
    try:
        backend.isolated_config()
        if ping:
            out = os.path.join(tempfile.mkdtemp(prefix="ci-native-ping-"), "ping.png")
            backend.generate("一只橙色对勾，白底，无文字；调用原生文生图工具", out)
            return {"name": "t2i_ferry_codex", "status": "pass",
                    "detail": "原生图像已生成并保存：" + out}
        return {"name": "t2i_ferry_codex", "status": "pass",
                "detail": "已验证的 Ferry＋Codex CLI 后端已就绪，不需要额外图片 API Key；视觉验收另做"}
    except Exception as exc:
        return {"name": "t2i_ferry_codex", "status": "fail", "detail": str(exc)[:300]}


def run(ping=False):
    checks = [
        check_python(),
        check_script("check_linkage", "check_linkage.py", "图文咬合对账脚本"),
        check_script("check_image", "check_image.py", "出图清晰度与留白质检脚本"),
        check_script("fetch_image", "fetch_image.py", "签名图下载脚本"),
        check_script("gen_image", "gen_image.py", "跨平台文生图适配脚本"),
        check_native(),
        check_mcp(),
        check_ferry_codex(ping=ping),
        check_http(ping=ping),
    ]
    core_ok = all(c["status"] == "pass"
                  for c in checks if c["name"] in ("python", "check_linkage", "check_image", "fetch_image", "gen_image"))
    return checks, core_ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--ping", action="store_true")
    args = ap.parse_args()
    checks, core_ok = run(args.ping)
    if args.json:
        print(json.dumps({"core_ok": core_ok, "checks": checks}, ensure_ascii=False, indent=2))
    else:
        print("content-infographic · 进场自检\n")
        icon = {"pass": "✅", "fail": "❌", "warn": "⚠️ ", "skip": "⏭ ", "needs_agent_check": "🔎"}
        for c in checks:
            print(f"{icon.get(c['status'],'·')} {c['name']:15} {c['detail']}")
        print("\n核心脚本（对账与适配层）：", "可用" if core_ok else "不可用")
        print("生图路由：用户显式配好的高配接口（如 Nano Banana 3 @ 2K）或 MCP（缺额自动降级） → 宿主原生工具/生图子代理（零配置，单次少字） → Ferry/CLI 桥接；全无按缺口契约交提示词或转 engineering-docs。")
    return 0 if core_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
