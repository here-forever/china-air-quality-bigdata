"""绘图工具：统一中文字体、统一保存路径，避免每张图重复设置。"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 120
plt.rcParams["savefig.bbox"] = "tight"

C_MAIN = "#2E5A87"
C_ACCENT = "#C0504D"
C_GREY = "#8C8C8C"


def save(fig, path: str | Path, dpi: int = 150) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path


def ts_line(s: "pd.Series", title: str, ylabel: str = "", color: str = C_MAIN):
    fig, ax = plt.subplots(figsize=(10, 3.2))
    ax.plot(s.index, s.values, color=color, linewidth=1.1)
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.grid(alpha=0.3, linestyle=":")
    return fig


def bar(x, y, title: str, ylabel: str = "", color: str = C_MAIN, rotate: int = 0):
    fig, ax = plt.subplots(figsize=(10, 3.4))
    ax.bar(range(len(x)), y, color=color)
    ax.set_xticks(range(len(x)))
    ax.set_xticklabels(list(x), rotation=rotate, ha="right" if rotate else "center")
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", alpha=0.3, linestyle=":")
    return fig


def heatmap(mat, title: str, xlabel: str = "", ylabel: str = "", cmap: str = "YlOrRd"):
    fig, ax = plt.subplots(figsize=(max(6, 0.5 * mat.shape[1] + 2), 0.45 * mat.shape[0] + 1.6))
    im = ax.imshow(mat.to_numpy(dtype="float64"), aspect="auto", cmap=cmap)
    ax.set_xticks(range(mat.shape[1]))
    ax.set_xticklabels([str(c) for c in mat.columns], rotation=45, ha="right", fontsize=8)
    ax.set_yticks(range(mat.shape[0]))
    ax.set_yticklabels([str(i) for i in mat.index], fontsize=8)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    return fig
