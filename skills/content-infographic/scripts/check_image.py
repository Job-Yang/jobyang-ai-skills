#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_image.py — 文生图出图后的清晰度、像素尺寸、四边裁切与防叠改门禁。

用法：
  python3 check_image.py <image_path> [--min-width 1000] [--target-width 1500]
                         [--edit-count 0] [--full-bleed] [--crop-dir DIR] [--json]
退出码：0 通过；1 存在必改（I0-I3）；2 用法错误。
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import sys
from pathlib import Path

JPEG_SOF_MARKERS = frozenset({
    0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
    0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
})


def _parse_jpeg_dims(data: bytes) -> tuple[int, int] | tuple[None, None]:
    if not data.startswith(b"\xff\xd8"):
        return None, None
    i = 2
    n = len(data)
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
        seg_len = struct.unpack(">H", data[i : i + 2])[0]
        if seg_len < 2 or i + seg_len > n:
            break
        if marker in JPEG_SOF_MARKERS and seg_len >= 7:
            height, width = struct.unpack(">HH", data[i + 3 : i + 7])
            return int(width), int(height)
        i += seg_len
    return None, None


def _parse_webp_dims(data: bytes) -> tuple[int, int] | tuple[None, None]:
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None, None
    chunk = data[12:16]
    if chunk == b"VP8X" and len(data) >= 30:
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
        return w, h
    if chunk == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
        bits = int.from_bytes(data[21:25], "little")
        w = (bits & 0x3FFF) + 1
        h = ((bits >> 14) & 0x3FFF) + 1
        return w, h
    if chunk == b"VP8 " and len(data) >= 30:
        w = struct.unpack("<H", data[26:28])[0] & 0x3FFF
        h = struct.unpack("<H", data[28:30])[0] & 0x3FFF
        return w, h
    return None, None


def inspect_header(data: bytes) -> dict:
    """用纯标准库识别真实图片格式与像素尺寸。"""
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return {"format": "png", "width": int(w), "height": int(h)}
    if data.startswith(b"\xff\xd8\xff"):
        w, h = _parse_jpeg_dims(data)
        return {"format": "jpeg", "width": w, "height": h}
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        w, h = _parse_webp_dims(data)
        return {"format": "webp", "width": w, "height": h}
    return {"format": None, "width": None, "height": None}


def _corner_mean(px, x0: int, y0: int, x1: int, y1: int) -> tuple[float, float, float]:
    rs, gs, bs, cnt = 0, 0, 0, 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            r, g, b = px[x, y]
            rs += r
            gs += g
            bs += b
            cnt += 1
    if not cnt:
        return (255.0, 255.0, 255.0)
    return (rs / cnt, gs / cnt, bs / cnt)


def _rgb_dist(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])


def check_margins_pil(path: str, border_ratio: float = 0.02, color_tol: int = 35) -> dict:
    """用 Pillow 检测纯色/浅底图形是否存在四边留白不足或贴边裁切。"""
    try:
        from PIL import Image  # type: ignore[import-not-found]
    except ImportError:
        return {"available": False}

    try:
        with Image.open(path) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
    except OSError as exc:
        return {"available": False, "error": str(exc)}

    if w < 20 or h < 20:
        return {"available": True, "uniform_bg": False, "margins": {}, "clipped_sides": [], "tight_sides": []}
    px = rgb.load()
    corners = [
        _corner_mean(px, 2, 2, 7, 7),
        _corner_mean(px, w - 7, 2, w - 2, 7),
        _corner_mean(px, 2, h - 7, 7, h - 2),
        _corner_mean(px, w - 7, h - 7, w - 2, h - 2),
    ]
    max_corner_diff = max(
        _rgb_dist(corners[i], corners[j])
        for i in range(4)
        for j in range(i + 1, 4)
    )
    if max_corner_diff >= 40:
        return {
            "available": True,
            "uniform_bg": False,
            "margins": {},
            "clipped_sides": [],
            "tight_sides": [],
        }
    bg = tuple(sum(c[k] for c in corners) / 4.0 for k in range(3))
    step = 2 if w >= 400 and h >= 400 else 1
    minx, miny, maxx, maxy = w, h, -1, -1
    for y in range(0, h, step):
        for x in range(0, w, step):
            r, g, b = px[x, y]
            if abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2]) > color_tol:
                if x < minx:
                    minx = x
                if x > maxx:
                    maxx = x
                if y < miny:
                    miny = y
                if y > maxy:
                    maxy = y
    if maxx < 0:
        return {
            "available": True,
            "uniform_bg": True,
            "margins": {"left": w, "right": w, "top": h, "bottom": h},
            "clipped_sides": [],
            "tight_sides": [],
        }
    margins = {
        "left": int(minx),
        "right": int(w - 1 - maxx),
        "top": int(miny),
        "bottom": int(h - 1 - maxy),
    }
    min_x_border = max(6, int(round(w * border_ratio)))
    min_y_border = max(6, int(round(h * border_ratio)))
    tight_x_border = max(10, int(round(w * 0.03)))
    tight_y_border = max(10, int(round(h * 0.03)))
    thresholds = {
        "left": (3, min_x_border, tight_x_border),
        "right": (3, min_x_border, tight_x_border),
        "top": (3, min_y_border, tight_y_border),
        "bottom": (3, min_y_border, tight_y_border),
    }
    clipped = []
    tight = []
    for side, val in margins.items():
        touch_px, req_px, tight_px = thresholds[side]
        if val <= touch_px or val < req_px:
            clipped.append(side)
        elif val < tight_px:
            tight.append(side)
    return {
        "available": True,
        "uniform_bg": True,
        "margins": margins,
        "clipped_sides": clipped,
        "tight_sides": tight,
    }


def slice_crops_pil(path: str, crop_dir: str) -> list[str]:
    """按 1:1 原始像素切出四角与中心切片，避免看缩略图误判小字糊边。"""
    try:
        from PIL import Image  # type: ignore[import-not-found]
    except ImportError:
        return []
    out_dir = Path(crop_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    try:
        with Image.open(path) as im:
            w, h = im.size
            cw = min(w, max(400, w // 2))
            ch = min(h, max(300, h // 2))
            boxes = {
                "crop_top_left.png": (0, 0, cw, ch),
                "crop_top_right.png": (max(0, w - cw), 0, w, ch),
                "crop_bottom_left.png": (0, max(0, h - ch), cw, h),
                "crop_bottom_right.png": (max(0, w - cw), max(0, h - ch), w, h),
                "crop_center.png": (max(0, (w - cw) // 2), max(0, (h - ch) // 2), min(w, (w + cw) // 2), min(h, (h + ch) // 2)),
            }
            for fname, box in boxes.items():
                dest = out_dir / fname
                im.crop(box).save(dest, format="PNG")
                saved.append(str(dest))
    except OSError:
        return []
    return saved


def evaluate_image(
    path: str,
    *,
    min_width: int = 1000,
    target_width: int = 1500,
    edit_count: int = 0,
    full_bleed: bool = False,
    crop_dir: str | None = None,
) -> dict:
    errors: list[dict] = []
    warnings: list[dict] = []

    def err(code: str, detail: str) -> None:
        errors.append({"code": code, "detail": detail})

    def warn(code: str, detail: str) -> None:
        warnings.append({"code": code, "detail": detail})

    fp = Path(path)
    if not fp.is_file():
        err("I0", f"图片文件不存在：{path}")
        return {
            "ok": False,
            "path": str(path),
            "format": None,
            "width": None,
            "height": None,
            "errors": errors,
            "warnings": warnings,
            "margins": {},
            "crops": [],
        }

    data = fp.read_bytes()
    info = inspect_header(data)
    fmt = info["format"]
    w = info["width"]
    h = info["height"]
    if not fmt or not w or not h:
        err("I0", f"文件不是受支持的有效图片（PNG/JPEG/WEBP）或文件头损坏：{path}")
        return {
            "ok": False,
            "path": str(path),
            "format": fmt,
            "width": w,
            "height": h,
            "errors": errors,
            "warnings": warnings,
            "margins": {},
            "crops": [],
        }

    if edit_count > 0:
        err("I3", f"检测到以图改图叠改次数 edit_count={edit_count}；严禁对含文字生成图做以图改图叠改，必须修改提示词从头重出")

    ratio = w / h if h else 0.0
    if w < min_width or h < 500 or ratio < 0.5 or ratio > 2.6:
        err(
            "I1",
            f"图片尺寸或比例不达标（{w}x{h}, 宽高比 {ratio:.2f}；要求宽 ≥ {min_width}、高 ≥ 500 且比例在 0.5–2.6 之间）",
        )

    if w < target_width:
        warn(
            "IW1",
            f"当前宽度 {w}px 低于推荐 {target_width}px（属 1K 快图档，仅适合封面与极少大字隐喻；较密文字请升级 2K Nano Banana 3 API 或改用 diagram_kit）",
        )

    ext = fp.suffix.lower().lstrip(".")
    ext_norm = "jpeg" if ext == "jpg" else ext
    if fmt == "jpeg" or (ext_norm and ext_norm != fmt):
        warn(
            "IW2",
            f"真实格式为 {fmt.upper()}（扩展名 .{ext or '?'}）；有损压缩易诱发小字发糊，重要配图建议 2K 无损 PNG",
        )

    margin_info = check_margins_pil(str(fp))
    margins = margin_info.get("margins", {})
    if not full_bleed and margin_info.get("available") and margin_info.get("uniform_bg"):
        clipped = margin_info.get("clipped_sides") or []
        tight = margin_info.get("tight_sides") or []
        if clipped:
            err(
                "I2",
                f"浅底/纯色画布边缘过窄或被裁切（{', '.join(clipped)} 边距：{margins}）；需加大四周安全留白并重出",
            )
        elif tight:
            warn(
                "IW3",
                f"画布边缘留白偏紧（{', '.join(tight)} < 3%，边距：{margins}），建议提示词强调四周留白",
            )

    crops = slice_crops_pil(str(fp), crop_dir) if crop_dir else []
    return {
        "ok": len(errors) == 0,
        "path": str(path),
        "format": fmt,
        "width": w,
        "height": h,
        "errors": errors,
        "warnings": warnings,
        "margins": margins,
        "uniform_bg": margin_info.get("uniform_bg"),
        "crops": crops,
    }


def format_report(res: dict) -> str:
    lines = [
        f"图片质检 · {res['path']} · {res.get('width')}x{res.get('height')} · 格式={res.get('format')}",
    ]
    for e in res["errors"]:
        lines.append(f"  [必改·{e['code']}] {e['detail']}")
    for w in res["warnings"]:
        lines.append(f"  [提醒·{w['code']}] {w['detail']}")
    if res.get("margins"):
        lines.append(f"  [边距] {res['margins']}")
    if res.get("crops"):
        lines.append(f"  [1:1 切片] {len(res['crops'])} 张 -> {Path(res['crops'][0]).parent}")
    lines.append(f"必改 {len(res['errors'])} 项，提醒 {len(res['warnings'])} 项")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="待检测图片路径")
    ap.add_argument("--min-width", type=int, default=1000)
    ap.add_argument("--target-width", type=int, default=1500)
    ap.add_argument("--edit-count", type=int, default=0)
    ap.add_argument("--full-bleed", action="store_true")
    ap.add_argument("--crop-dir", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    res = evaluate_image(
        args.image,
        min_width=args.min_width,
        target_width=args.target_width,
        edit_count=args.edit_count,
        full_bleed=args.full_bleed,
        crop_dir=args.crop_dir,
    )
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(format_report(res))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
