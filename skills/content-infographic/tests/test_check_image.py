#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_check_image.py — check_image.py 清晰度、尺寸、格式与裁边检测回归。"""
import importlib.util
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
CI_PATH = os.path.join(SKILL, "scripts", "check_image.py")

spec = importlib.util.spec_from_file_location("check_image", CI_PATH)
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)

fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" -> {extra}"))
    if not cond:
        fails.append(name)


def make_minimal_png_header(w: int, h: int) -> bytes:
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr + b"\x00\x00\x00\x00"


def make_minimal_jpeg_header(w: int, h: int) -> bytes:
    sof0 = b"\xff\xc0" + struct.pack(">HBHH", 11, 8, h, w) + b"\x01\x01\x11\x00"
    return b"\xff\xd8" + sof0 + b"\xff\xd9"


tmp = tempfile.mkdtemp(prefix="ci-img-check-")

# 1) Header parsing pure stdlib
h_png = ci.inspect_header(make_minimal_png_header(2496, 1664))
check("PNG 头解析 2496x1664", h_png == {"format": "png", "width": 2496, "height": 1664}, str(h_png))

h_jpg = ci.inspect_header(make_minimal_jpeg_header(1248, 832))
check("JPEG 头解析 1248x832", h_jpg == {"format": "jpeg", "width": 1248, "height": 832}, str(h_jpg))

# 2) Valid 2496x1664 PNG vs 1248x832 JPEG vs 640x480 tiny vs bad bytes
bad_file = os.path.join(tmp, "bad.png")
with open(bad_file, "wb") as f:
    f.write(b"not an image at all")
res_bad = ci.evaluate_image(bad_file)
check("无效图片报 I0", not res_bad["ok"] and any(e["code"] == "I0" for e in res_bad["errors"]), str(res_bad))

tiny_file = os.path.join(tmp, "tiny.png")
with open(tiny_file, "wb") as f:
    f.write(make_minimal_png_header(640, 480))
res_tiny = ci.evaluate_image(tiny_file)
check("过小尺寸 640x480 报 I1", not res_tiny["ok"] and any(e["code"] == "I1" for e in res_tiny["errors"]), str(res_tiny))

# 3) edit_count > 0 triggers I3
one_k_jpg = os.path.join(tmp, "1k.jpg")
with open(one_k_jpg, "wb") as f:
    f.write(make_minimal_jpeg_header(1248, 832))
res_edit = ci.evaluate_image(one_k_jpg, edit_count=1)
check("edit_count=1 报 I3 禁止叠改", any(e["code"] == "I3" for e in res_edit["errors"]), str(res_edit))

# 4) 1K JPEG triggers IW1 + IW2 warnings without errors when non-PIL or unclipped
res_1k = ci.evaluate_image(one_k_jpg)
w_codes = {w["code"] for w in res_1k["warnings"]}
check("1248x832 JPEG 提醒 IW1+IW2", {"IW1", "IW2"}.issubset(w_codes), str(res_1k))

# 5) Synthetic PIL image tests (2K clean margin pass, clipped x=0 fail I2, full_bleed skip I2, 1:1 crops)
try:
    from PIL import Image, ImageDraw  # type: ignore[import-not-found]
    pil_ok = True
except ImportError:
    pil_ok = False

if pil_ok:
    clean_2k = os.path.join(tmp, "clean_2k.png")
    im = Image.new("RGB", (2496, 1664), (250, 249, 246))
    draw = ImageDraw.Draw(im)
    draw.rectangle([160, 140, 2320, 1520], fill=(37, 99, 235))
    im.save(clean_2k, format="PNG")
    crops_dir = os.path.join(tmp, "crops")
    res_2k = ci.evaluate_image(clean_2k, crop_dir=crops_dir)
    check(
        "2K 清晰留白 PNG 零报错零警告且切出 5 张 1:1 切片",
        res_2k["ok"] and not res_2k["warnings"] and len(res_2k["crops"]) == 5,
        str(res_2k),
    )

    clipped_img = os.path.join(tmp, "clipped.png")
    im_clip = Image.new("RGB", (1248, 832), (250, 249, 246))
    draw_clip = ImageDraw.Draw(im_clip)
    draw_clip.rectangle([0, 200, 500, 600], fill=(232, 106, 51))
    im_clip.save(clipped_img, format="PNG")
    res_clip = ci.evaluate_image(clipped_img)
    check("贴边图形触发 I2 裁切拦截", not res_clip["ok"] and any(e["code"] == "I2" for e in res_clip["errors"]), str(res_clip))

    res_bleed = ci.evaluate_image(clipped_img, full_bleed=True)
    check("--full-bleed 跳过浅底留白 I2", not any(e["code"] == "I2" for e in res_bleed["errors"]), str(res_bleed))

print()
if fails:
    print(f"==== {len(fails)} 项失败：{fails}")
    sys.exit(1)
print("ALL CHECK_IMAGE TESTS PASSED")
