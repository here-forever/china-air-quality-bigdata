"""DWD 层质量规则。

四类规则，对应报告"数据治理"一章：
1. 覆盖度：城市-日有效值占比（阈值见 settings.quality.min_valid_ratio）
2. 异常值：物理边界越界 + 分位数离群
3. 自洽性：AQI 是否等于各分指数最大值（见 airq.aqi）
4. 僵死值：长时间连续相同的读数（传感器卡死/传输重放的典型特征）

每个函数都返回可直接落 CSV 的 DataFrame，便于在报告里给出"规则命中率"。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import aqi as aqi_mod


# ---------------------------------------------------------------- 覆盖度

def coverage_with_ratio(cov: pd.DataFrame) -> pd.DataFrame:
    out = cov.copy()
    out["ratio"] = (out["valid"] / out["cells"]).round(4)
    return out


def coverage_by_year(cov: pd.DataFrame, min_ratio: float = 0.75) -> pd.DataFrame:
    c = coverage_with_ratio(cov)
    c["year"] = c["date"] // 10000
    c["usable"] = c["ratio"] >= min_ratio
    g = c.groupby("year").agg(
        city_days=("date", "count"),
        cities=("city", "nunique"),
        days=("date", "nunique"),
        valid_cells=("valid", "sum"),
        cells=("cells", "sum"),
        usable_city_days=("usable", "sum"),
    )
    g["valid_ratio"] = (g["valid_cells"] / g["cells"]).round(4)
    g["usable_ratio"] = (g["usable_city_days"] / g["city_days"]).round(4)
    return g.reset_index()


def unusable_city_days(cov: pd.DataFrame, min_ratio: float = 0.75) -> pd.DataFrame:
    c = coverage_with_ratio(cov)
    bad = c[c["ratio"] < min_ratio].copy()
    return bad.sort_values(["date", "ratio"]).reset_index(drop=True)


def city_rank(cov: pd.DataFrame) -> pd.DataFrame:
    c = coverage_with_ratio(cov)
    g = c.groupby("city").agg(
        first_date=("date", "min"),
        last_date=("date", "max"),
        n_days=("date", "nunique"),
        valid_ratio=("ratio", "mean"),
        min_ratio=("ratio", "min"),
    )
    return g.sort_values("valid_ratio", ascending=False).reset_index()


# ---------------------------------------------------------------- 异常值

def outlier_scan(
    long: pd.DataFrame,
    bounds: dict[str, list[float]],
    sigma: float = 6.0,
    rel_min: float = 0.25,
) -> pd.DataFrame:
    """物理越界 + 城市内稳健离群（双条件）。

    直接用全国池化分布算 z 会把"另一个污染城市"误判为异常，
    因此先减去城市自身中位数，再用残差 MAD 归一化（中位数/MAD 不受极端值影响）。
    两个条件同时满足才判异常：
      ① |稳健 z| > sigma       —— 统计上离群
      ② |残差| / 中位数 > rel_min —— 幅度上确实偏离（避免近常数序列把微小波动放大成"异常"）
    """
    rows = []
    for t, (lo, hi) in bounds.items():
        sub = long[long["type"] == t]
        if sub.empty:
            continue
        g = sub.groupby("city", observed=True)["value"]
        v = sub["value"].astype("float64")
        med = g.transform("median")
        q1 = g.transform("quantile", 0.25)
        q3 = g.transform("quantile", 0.75)
        # 每个城市自己的稳健尺度（IQR/1.349 ≈ 正态标准差），并设 5% 中位数的下限
        scale = np.maximum((q3 - q1) / 1.349, 0.05 * med.abs()).clip(lower=1e-6)
        rel = (v - med).abs() / med.abs().clip(lower=1e-6)
        z = (v - med) / scale

        bad = (v < lo) | (v > hi)
        if bad.any():
            rows.append(sub.loc[bad].assign(reason="physical_bound"))
        out = (z.abs() > sigma).fillna(False) & (rel > rel_min).fillna(False) & ~bad
        if out.any():
            rows.append(sub.loc[out].assign(reason="robust_zscore"))
    if not rows:
        return pd.DataFrame(columns=["date", "hour", "type", "city", "value", "reason"])
    return pd.concat(rows, ignore_index=True)


def stuck_runs(long: pd.DataFrame, type_name: str, min_len: int = 12) -> pd.DataFrame:
    """检测 (city, type) 日内连续相同读数达到 min_len 小时的片段。"""
    sub = long[long["type"] == type_name].sort_values(["city", "hour"])
    if sub.empty:
        return pd.DataFrame(columns=["date", "city", "type", "start_hour", "end_hour", "value", "length"])
    out = []
    for (date, city), g in sub.groupby(["date", "city"], observed=True):
        v = g["value"].to_numpy()
        h = g["hour"].to_numpy()
        if len(v) < min_len:
            continue
        # 连续相同的起点
        change = np.r_[True, v[1:] != v[:-1]]
        grp = np.cumsum(change)
        for gid in np.unique(grp):
            idx = np.flatnonzero(grp == gid)
            if len(idx) >= min_len:
                out.append({
                    "date": date, "city": city, "type": type_name,
                    "start_hour": int(h[idx[0]]), "end_hour": int(h[idx[-1]]),
                    "value": float(v[idx[0]]), "length": int(len(idx)),
                })
    return pd.DataFrame(out)


# ---------------------------------------------------------------- 自洽性

def aqi_selfcheck(long: pd.DataFrame, scheme: str = "1h", tol: float = 10.0) -> dict:
    return aqi_mod.consistency(long, tol=tol, scheme=scheme)


def quality_report(
    long: pd.DataFrame,
    cov: pd.DataFrame,
    bounds: dict[str, list[float]],
    sigma: float = 6.0,
    min_ratio: float = 0.75,
) -> dict:
    """一次性跑完四类规则，返回可直接写表的汇总。"""
    out = {
        "coverage_by_year": coverage_by_year(cov, min_ratio),
        "unusable": unusable_city_days(cov, min_ratio),
        "outliers": outlier_scan(long, bounds, sigma),
        "aqi_1h": aqi_selfcheck(long, "1h"),
        "aqi_24h": aqi_selfcheck(long, "24h"),
    }
    return out
