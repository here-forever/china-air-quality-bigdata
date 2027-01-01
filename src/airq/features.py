"""特征工程：把 时间×城市 矩阵转成监督学习样本。

特征分四组，对应报告里的"特征设计"：
* 历史项    lag1/2/3/6/12/24、roll3/6/24（只用 t 及以前，避免泄漏）
* 周期项    小时、星期、年内正余弦（捕捉日变化与季节）
* 邻域项    全国"昨日同时刻"均值（预测未来 h 小时时恰好在观测范围内，既无泄漏、
            又能在递归推理时严格对齐；用"同时刻"会让训练/推理特征分布不一致）
* 目标项    预测目标 = 未来 horizon 小时的浓度

注意：滞后项一律 `shift(正数)` 或先 `shift(1)` 再 rolling，保证特征只含过去信息。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

FEATURE_COLS = ["hour_sin", "hour_cos", "dow", "doy_sin", "doy_cos", "nat_mean"]
STATIC_COLS = ["lag", "roll"]


def build_features(
    mat: pd.DataFrame,
    lags: tuple[int, ...] = (1, 2, 3, 6, 12, 24),
    rolling: tuple[int, ...] = (3, 6, 24),
    horizon: int = 24,
    cities: list[str] | None = None,
) -> pd.DataFrame:
    """返回长表：ts, city, y, 以及 lag*/roll*/*_cos 等特征列。"""
    cols = cities or list(mat.columns)
    # 全国均值取 t-24h：预测 t+h（h≤24）时该值一定已观测，训练与在线推理口径一致
    nat = mat[cols].mean(axis=1).shift(24)
    idx = mat.index

    base = pd.DataFrame(
        {
            "hour_sin": np.sin(2 * np.pi * idx.hour / 24),
            "hour_cos": np.cos(2 * np.pi * idx.hour / 24),
            "dow": idx.dayofweek.astype("int8"),
            "doy_sin": np.sin(2 * np.pi * idx.dayofyear / 365.25),
            "doy_cos": np.cos(2 * np.pi * idx.dayofyear / 365.25),
            "nat_mean": nat.to_numpy(),
        },
        index=idx,
    )

    frames = []
    for c in cols:
        s = mat[c]
        f = base.copy()
        f["city"] = c
        f["y"] = s.shift(-horizon).to_numpy()   # 目标：未来第 horizon 小时
        f["lag1"] = s.shift(1).to_numpy()        # 最近一次观测（预测的"锚点"）
        for L in lags:
            f[f"lag{L}"] = s.shift(L).to_numpy()
        for w in rolling:
            f[f"roll{w}"] = s.shift(1).rolling(w, min_periods=max(2, w // 2)).mean().to_numpy()
        frames.append(f)

    out = pd.concat(frames, ignore_index=False)
    out.index.name = "ts"
    return out.reset_index()


def feature_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c.startswith(("lag", "roll")) or c in FEATURE_COLS]


def clean_xy(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    """去掉目标或核心特征缺失的行。"""
    fcols = feature_columns(df)
    need = ["y", "lag1"] + fcols
    ok = df[need].notna().all(axis=1)
    sub = df.loc[ok]
    return sub[fcols], sub["y"], sub[["ts", "city"]]


def time_split(df: pd.DataFrame, test_days: int) -> tuple[pd.Series, pd.Series]:
    cut = df["ts"].max() - pd.Timedelta(days=test_days)
    return df["ts"] <= cut, df["ts"] > cut
