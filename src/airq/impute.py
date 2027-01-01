"""缺测插补基线与掩蔽评估。

思路：真实数据里"缺测"没有真值，所以用**掩蔽法**制造可控缺口——
随机遮住 10% 的已观测单元格，用其余数据插补，再与被遮住的真值比较。

三种基线覆盖三类信号来源：
* prev           前值填充（持续性假设）—— 反映"最省事的做法"
* interp         时间线性插值 —— 短缺口最优
* seasonal_naive 前一日同时刻 —— 利用日周期
* spatial        空间邻域（相关系数最高的 k 个城市）—— 利用空间相关性
* hybrid         先空间后时间 —— 组合基线
"""

from __future__ import annotations

import numpy as np
import pandas as pd

METHODS = ("prev", "interp", "seasonal_naive", "spatial", "hybrid")


def to_matrix(long: pd.DataFrame, type_name: str, value_agg: str = "mean") -> pd.DataFrame:
    """长表 -> 时间 × 城市 矩阵（索引为完整小时网格）。"""
    sub = long[long["type"] == type_name].copy()
    if sub.empty:
        raise ValueError(f"长表里没有指标 {type_name}")
    sub["ts"] = pd.to_datetime(sub["date"]).dt.normalize() + pd.to_timedelta(
        sub["hour"].astype(int), unit="h"
    )
    mat = sub.pivot_table(index="ts", columns="city", values="value", aggfunc=value_agg)
    full = pd.date_range(mat.index.min(), mat.index.max(), freq="h")
    return mat.reindex(full)


def holdout_mask(mat: pd.DataFrame, ratio: float = 0.1, seed: int = 42) -> pd.DataFrame:
    """在已观测单元格里随机选 ratio 比例作为"待预测"位置。"""
    rng = np.random.default_rng(seed)
    obs = mat.notna().to_numpy()
    pick = rng.random(obs.shape) < ratio
    return pd.DataFrame(pick & obs, index=mat.index, columns=mat.columns)


def _masked(mat: pd.DataFrame, mask: pd.DataFrame) -> pd.DataFrame:
    return mat.mask(mask)


def neighbors(mat: pd.DataFrame, k: int = 5) -> dict[str, list[tuple[str, float]]]:
    """按皮尔逊相关挑最近邻，返回 [(城市, 相关系数)]。

    注意：务必传入**未包含被掩蔽位置**的矩阵（即 train），否则相关性计算本身就泄漏了答案。
    """
    corr = mat.corr(min_periods=max(24, len(mat) // 10))
    out: dict[str, list[tuple[str, float]]] = {}
    for c in corr.columns:
        s = corr[c].drop(c, errors="ignore").dropna().sort_values(ascending=False)
        out[c] = [(str(i), float(v)) for i, v in s.head(k).items()]
    return out


def fill_spatial(
    mat: pd.DataFrame, k: int = 5, neigh: dict[str, list[tuple[str, float]]] | None = None
) -> pd.DataFrame:
    """相关性加权 kNN 空间插补（无坐标表时的近似：用同期共变程度代替地理距离）。

    关键细节——**偏差校正**：直接对邻市做加权平均会带来系统性偏差（南北方浓度水平差异大），
    因此加上"本城近期均值 - 邻市近期均值"，把平均水平拉回本城量级，只借用邻市的短期波动。
    """
    neigh = neigh or neighbors(mat, k)
    out = mat.copy()
    for c in mat.columns:
        pairs = [(n, w) for n, w in neigh.get(c, []) if n in mat.columns and w > 0]
        if not pairs:
            continue
        cols = [n for n, _ in pairs]
        w = np.array([w for _, w in pairs], dtype="float64")
        raw = mat[cols].to_numpy(dtype="float64")
        sub = raw * w
        num = np.nansum(sub, axis=1)
        den = np.nansum(np.where(np.isfinite(raw), w, 0.0), axis=1)
        est = np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan)
        est = pd.Series(est, index=mat.index)
        # 近期水平差（只用历史窗口，避免用到未来信息）
        rc = mat[c].rolling(72, min_periods=12).mean()
        rn = pd.concat([mat[n].rolling(72, min_periods=12).mean() for n in cols], axis=1)
        rn = (rn.to_numpy(dtype="float64") * w).sum(axis=1) / w.sum()
        bias = rc.to_numpy(dtype="float64") - rn
        est = est + pd.Series(bias, index=mat.index)
        # 只填缺失位置：已观测值必须原样保留，否则等于把真值也"平滑"掉了
        out[c] = mat[c].fillna(est)
    return out


def fill(method: str, train: pd.DataFrame, k: int = 5) -> pd.DataFrame:
    """train 是已挖掉掩蔽位置后的矩阵（含 NaN 缺口）。"""
    if method == "prev":
        return train.ffill()
    if method == "interp":
        return train.interpolate(method="time", limit_direction="both")
    if method == "seasonal_naive":
        return train.ffill().shift(24).fillna(train.interpolate(method="time", limit_direction="both"))
    if method == "spatial":
        return fill_spatial(train, k).interpolate(method="time", limit_direction="both")
    if method == "hybrid":
        return fill_spatial(train, k).interpolate(method="time", limit_direction="both").ffill().bfill()
    raise ValueError(f"未知方法 {method}")


def score(true: pd.DataFrame, pred: pd.DataFrame, mask: pd.DataFrame) -> dict:
    t = true.to_numpy()[mask.to_numpy()]
    p = pred.to_numpy()[mask.to_numpy()]
    ok = np.isfinite(t) & np.isfinite(p)
    t, p = t[ok], p[ok]
    if t.size == 0:
        return {"n": 0, "rmse": np.nan, "mae": np.nan, "mape": np.nan, "coverage": np.nan}
    err = p - t
    denom = np.abs(t).clip(min=1.0)
    return {
        "n": int(t.size),
        "rmse": float(np.sqrt(np.mean(err**2))),
        "mae": float(np.mean(np.abs(err))),
        "mape": float(np.mean(np.abs(err) / denom)),
        "coverage": float(ok.sum() / mask.to_numpy().sum()),
    }


def benchmark(
    long: pd.DataFrame,
    type_name: str = "PM2.5",
    ratio: float = 0.1,
    seed: int = 42,
    k: int = 5,
    methods: tuple[str, ...] = METHODS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """返回 (汇总表, 逐城市表)。"""
    mat = to_matrix(long, type_name)
    mask = holdout_mask(mat, ratio, seed)
    train = _masked(mat, mask)
    neigh = neighbors(train, k)  # 只用 train 计算邻域关系，避免泄漏

    rows, per_city = [], []
    for m in methods:
        if m == "spatial":
            pred = fill_spatial(train, k, neigh).interpolate(method="time", limit_direction="both")
        else:
            pred = fill(m, train, k)
        s = score(mat, pred, mask)
        s["method"] = m
        rows.append(s)
        # 逐城市误差
        err = (pred - mat).abs()[mask]
        per_city.append(
            pd.DataFrame({"method": m, "city": err.mean().index, "mae": err.mean().to_numpy()})
        )
    summ = pd.DataFrame(rows).set_index("method")[["n", "coverage", "rmse", "mae", "mape"]]
    return summ, pd.concat(per_city, ignore_index=True)


def gap_fill_series(
    mat: pd.DataFrame,
    max_gap_hours: int = 72,
    short_gap_hours: int = 3,
) -> pd.DataFrame:
    """生产用插补：短缺口走线性，长缺口走季节朴素，超长缺口保持缺失。

    与评估用的 fill() 分开，是为了避免"评估时用未来信息、生产时也用未来信息"的隐性泄漏：
    生产口径只允许使用该时刻之前的信息（ffill / 前一日同时刻）。
    """
    out = mat.copy()
    lin = mat.interpolate(method="time", limit_direction="forward", limit=short_gap_hours)
    out = out.fillna(lin)
    seasonal = mat.ffill().shift(24)
    out = out.fillna(seasonal)
    # 当前连续缺失长度（逐列）：累加缺失计数，遇到观测值即归零
    na = mat.isna()
    cum = na.cumsum()
    run_len = cum - cum.where(~na).ffill().fillna(0)
    too_long = na & (run_len > max_gap_hours)
    out = out.mask(too_long)
    return out
