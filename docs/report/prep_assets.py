# -*- coding: utf-8 -*-
"""Prepare report artwork: figures -> JPEG, screenshot composites, and the pipeline diagram.

Run with the Anaconda Python (needs Pillow + matplotlib):
    D:\\ProgramData\\anaconda3\\python.exe -X utf8 docs/report/prep_assets.py
"""
from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties, fontManager
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "report" / "assets"
OUT.mkdir(parents=True, exist_ok=True)
FIG = ROOT / "results" / "figures"
DOCS = ROOT / "docs"

for f in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyhl.ttc"):
    if os.path.exists(f):
        fontManager.addfont(f)
FONT = "Microsoft YaHei"
plt.rcParams["font.family"] = FONT
plt.rcParams["font.sans-serif"] = [FONT, "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

# ---------- 1. result figures: real content (webp under a png extension) -> JPEG ----------
FIGURES = [
    "fig_valid_ratio_by_year",
    "fig_type_coverage",
    "fig_trend_national",
    "fig_trend_regions",
    "fig_trend_drop",
    "fig_impute_rmse",
    "fig_predict_scatter",
    "fig_did_window",
    "fig_did_yoy",
    "fig_did_yoy_sensitivity",
    "fig_city_count_bar",
]
for name in FIGURES:
    src = FIG / (name + ".png")
    im = Image.open(src).convert("RGB")
    # Keep a crisp but document-sized raster (about 1800px wide for full-width figures).
    if im.width > 1800:
        im = im.resize((1800, round(im.height * 1800 / im.width)), Image.LANCZOS)
    im.save(OUT / (name + ".jpg"), quality=92, subsampling=0)
    print("figure", name, im.size)

# ---------- 2. screenshots -> JPEG ----------
def shot_to_jpg(src_name: str, dst_name: str, target_w: int = 1440) -> Image.Image:
    src = DOCS / src_name
    im = Image.open(src).convert("RGB")
    if im.width > target_w:
        im = im.resize((target_w, round(im.height * target_w / im.width)), Image.LANCZOS)
    im.save(OUT / dst_name, quality=92, subsampling=0)
    print("shot", src_name, "->", dst_name, im.size)
    return im

shot_to_jpg("lanxu-desktop.png", "lanxu-desktop.jpg")
shot_to_jpg("lanxu-reviewed.png", "lanxu-reviewed.jpg")
shot_to_jpg("lanxu-brief-issued.png", "lanxu-brief-issued.jpg")
shot_to_jpg("lanxu-ledger.png", "lanxu-ledger.jpg")
shot_to_jpg("lanxu-cityfile-forecast.png", "lanxu-cityfile-forecast.jpg")
a = shot_to_jpg("lanxu-pan-detail.png", "lanxu-pan-detail.jpg", 900)
b = shot_to_jpg("lanxu-zoom.png", "lanxu-zoom.jpg", 900)

# two-up: pan + zoom, with a calm warm gutter
def two_up(left: Image.Image, right: Image.Image, path: Path, pad=22, bg="#F4EFE6"):
    h = max(left.height, right.height)
    w = left.width + right.width + pad * 3
    canvas = Image.new("RGB", (w, h + pad * 2), bg)
    canvas.paste(left, (pad, pad))
    canvas.paste(right, (pad * 2 + left.width, pad))
    canvas.save(path, quality=92, subsampling=0)
    print("two_up", path.name, canvas.size)

two_up(a, b, OUT / "lanxu-pan-zoom.jpg")

# mobile pair: full still + issued brief page (same 390x844 source)
m1 = Image.open(DOCS / "lanxu-mobile.png").convert("RGB")
m2 = Image.open(DOCS / "lanxu-mobile-brief.png").convert("RGB")
# both 390 wide? lanxu-mobile.png is 780x1688 (2x) — normalise to 390x844 slots then 2x render
m1 = m1.resize((390 * 2, 844 * 2), Image.LANCZOS)
m2 = m2.convert("RGB")
if m2.size != (390, 844):
    m2 = m2.resize((390, 844), Image.LANCZOS)
m2 = m2.resize((390 * 2, 844 * 2), Image.LANCZOS)
two_up(m1, m2, OUT / "lanxu-mobile-pair.jpg", pad=36)

# ---------- 3. architecture diagram (vector-drawn with matplotlib) ----------
INK = "#1C2A24"
MUTED = "#66716A"
ACCENT = "#B88545"
ACCENT_D = "#8E632C"
SAND = "#F6F1E8"
LINE = "#DCD2C2"
BG = "#FBF9F4"

fig = plt.figure(figsize=(14.6, 6.3), dpi=200, facecolor=BG)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 14.6)
ax.set_ylim(0, 6.3)
ax.axis("off")

ax.text(0.45, 5.92, "端到端数据管道", fontsize=18, fontweight="bold", color=INK, va="center")
ax.text(0.45, 5.58, "一次构建，多层复用：从 4,567 个日分区到可交互的值班台",
        fontsize=10.2, color=MUTED, va="center")
# right meta
ax.text(14.15, 5.92, "LANXU  /  DATA PIPELINE", fontsize=9, color=ACCENT_D,
        ha="right", va="center", fontweight="bold")
ax.text(14.15, 5.60, "数据快照 2026-12-11  ·  全量 2014-05-13 — 2026-12-11", fontsize=8.8,
        color=MUTED, ha="right", va="center")

boxes = [
    ("01", "原始层 ODS", ["4,567 个日分区", "gzip CSV · 0.56 GB", "manifest 9,022 条尝试"], "抓取"),
    ("02", "清洗层 DWD", ["5.44 亿行长表", "有效值 90.73%", "Parquet · 667 MB"], "解析"),
    ("03", "查询底座", ["DuckDB · 1.57 GB", "obs 5.44 亿行", "daily 2,344 万 · cover 169 万"], "入库"),
    ("04", "分析层", ["画像·质量·插补", "预测·DID·趋势", "13 图 · 24 表"], "分析"),
    ("05", "服务与交互", ["FastAPI · 27 接口", "岚序 Web（单页）", "592 断言 · 72 测试"], "交付"),
]

bw, bh = 2.42, 2.16
gap = 0.33
x0 = 0.45
y0 = 3.03
for i, (num, title, lines, tag) in enumerate(boxes):
    x = x0 + i * (bw + gap)
    shadow = FancyBboxPatch((x + 0.035, y0 - 0.04), bw, bh,
                            boxstyle="round,pad=0,rounding_size=0.15",
                            linewidth=0, facecolor="#E7DFD1", zorder=1)
    ax.add_patch(shadow)
    box = FancyBboxPatch((x, y0), bw, bh, boxstyle="round,pad=0,rounding_size=0.15",
                         linewidth=1.0, edgecolor=LINE, facecolor="#FFFFFF", zorder=2)
    ax.add_patch(box)
    # accent strip
    ax.add_patch(FancyBboxPatch((x, y0 + bh - 0.11), bw, 0.11,
                                boxstyle="round,pad=0,rounding_size=0.05",
                                linewidth=0, facecolor=ACCENT, zorder=3))
    ax.text(x + 0.2, y0 + bh - 0.42, num, fontsize=11, color=ACCENT_D, fontweight="bold", va="center")
    ax.text(x + 0.56, y0 + bh - 0.42, title, fontsize=12.4, color=INK, fontweight="bold", va="center")
    for j, line in enumerate(lines):
        ax.text(x + 0.22, y0 + bh - 0.92 - j * 0.36, line, fontsize=9.5, color=MUTED if j else INK,
                va="center")
    # small tag pill
    ax.text(x + bw - 0.16, y0 + 0.2, tag, fontsize=8.5, color=ACCENT_D, ha="right", va="center")
    if i < 4:
        ax.add_patch(FancyArrowPatch((x + bw + 0.045, y0 + bh / 2), (x + bw + gap - 0.045, y0 + bh / 2),
                                     arrowstyle="-|>", mutation_scale=12, linewidth=1.2,
                                     color=ACCENT_D, zorder=4))

# arrows annotations between boxes
labels = ["下载 / 校验", "列转行 / 按年分区", "只读查询", "服务化"]
for i, lab in enumerate(labels):
    xc = x0 + i * (bw + gap) + bw + gap / 2
    ax.text(xc, y0 + bh / 2 + 0.27, lab, fontsize=7.8, color=MUTED, ha="center", va="bottom")

# bottom band
ax.add_patch(FancyBboxPatch((0.45, 0.32), 13.7, 1.95,
                            boxstyle="round,pad=0,rounding_size=0.14",
                            linewidth=0, facecolor=SAND, zorder=1))
ax.plot([0.45, 14.15], [1.84, 1.84], color=LINE, lw=0.7, zorder=2)

# left block: two quality gates
ax.text(0.72, 2.13, "两条质量闸门", fontsize=9.2, fontweight="bold", color=ACCENT_D, va="center")
gate_lines = [
    (0.72, 1.70, "口径闸门", "城市-日可用 ≥ 18 h   ·   日均 ≥ 20 h   ·   AQI 自洽误差 ≤ 10"),
    (0.72, 1.25, "物理/统计闸门", "六项污染物边界   ·   稳健 Z > 6 且 偏离 > 25%   ·   卡住 ≥ 12 h"),
]
for gx, gy, tag, txt in gate_lines:
    ax.text(gx, gy, tag, fontsize=9.8, fontweight="bold", color=INK, va="center")
    ax.text(gx + 1.42, gy, txt, fontsize=8.9, color=MUTED, va="center")

# right block: evidence strip
ev_x = 8.34
ax.plot([8.24, 8.24], [0.62, 1.62], color=LINE, lw=0.8)
ax.text(ev_x, 1.70, "可复现证据", fontsize=9.2, fontweight="bold", color=ACCENT_D, va="center")
ax.text(ev_x, 1.28, "9 个 Playwright 套件 · 592 项断言 · 全部通过", fontsize=9.3, color=INK, va="center")
ax.text(ev_x, 0.93, "后端 pytest 72 项 · 全链路重建脚本 · 固定随机种子", fontsize=8.9, color=MUTED, va="center")
ax.text(ev_x, 0.62, "复现入口：python scripts/01_download.py → … → build_dashboard.py",
        fontsize=8.2, color=MUTED, va="center")

# footer tiny note
ax.text(14.15, 0.1, "图内数字均取自本项目实测结果与数据快照（2026-12-11）", fontsize=7.8, color="#8A8F88", ha="right")

diag_path = OUT / "fig_pipeline.png"
fig.savefig(diag_path, facecolor=BG, dpi=200)
plt.close(fig)
im = Image.open(diag_path).convert("RGB")
if im.width > 1800:
    im = im.resize((1800, round(im.height * 1800 / im.width)), Image.LANCZOS)
im.save(OUT / "fig_pipeline.jpg", quality=93, subsampling=0)
print("pipeline diagram", im.size)

print("done ->", OUT)
