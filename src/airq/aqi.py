"""HJ 633-2012 分指数（IAQI）表与 AQI 口径校验。

用途：原始文件同时给了 AQI 与各污染物浓度，可以用官方分段函数反算 IAQI，
检验 "AQI 是否等于各分指数的最大值"。不一致的比例本身就是一个数据质量指标，
也能反推数据提供方用的是 1 小时口径还是 24 小时滑动口径。

注意：这里只做**近似复现**。实时报 AQI 的严格口径为
    PM2.5 / PM10 用 24 小时滑动平均，SO2 / NO2 / CO / O3 用 1 小时平均；
部分平台会用 24 小时滑动平均替代 1 小时值，因此两种口径都要算一遍。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# 浓度分段点（与 IAQI 分段点一一对应）
_IAQI = [0, 50, 100, 150, 200, 300, 400, 500]

TABLES: dict[str, tuple[list[float], list[float]]] = {
    # 1 小时口径
    "SO2_1h": ([0, 150, 500, 650, 800], [0, 50, 100, 150, 200]),
    "NO2_1h": ([0, 100, 200, 700, 1200, 2340, 3090, 3840], _IAQI),
    "CO_1h": ([0, 5, 10, 35, 60, 90, 120, 150], _IAQI),
    "O3_1h": ([0, 160, 200, 300, 400, 800, 1000, 1200], _IAQI),
    # 24 小时口径
    "SO2_24h": ([0, 50, 150, 475, 800, 1600, 2100, 2620], _IAQI),
    "NO2_24h": ([0, 40, 80, 180, 280, 565, 750, 940], _IAQI),
    "CO_24h": ([0, 2, 4, 14, 24, 36, 48, 60], _IAQI),
    "PM2.5_24h": ([0, 35, 75, 115, 150, 250, 350, 500], _IAQI),
    "PM10_24h": ([0, 50, 150, 250, 350, 420, 500, 600], _IAQI),
    "O3_8h": ([0, 100, 160, 215, 265, 800], [0, 50, 100, 150, 200, 300]),
}

# 实测 AQI 的组成（顺序即优先级，AQI = max）
COMPONENTS_1H = {
    "PM2.5": "PM2.5_24h",
    "PM10": "PM10_24h",
    "SO2": "SO2_1h",
    "NO2": "NO2_1h",
    "CO": "CO_1h",
    "O3": "O3_1h",
}
COMPONENTS_24H = {
    "PM2.5": "PM2.5_24h",
    "PM10": "PM10_24h",
    "SO2": "SO2_24h",
    "NO2": "NO2_24h",
    "CO": "CO_24h",
    "O3": "O3_8h",
}


def iaqi(table: str, conc) -> np.ndarray:
    """按分段线性插值把浓度换算成 IAQI，超上限返回 500，缺失返回 NaN。"""
    bp, iq = TABLES[table]
    x = np.asarray(conc, dtype="float64")
    out = np.full(x.shape, np.nan)
    ok = np.isfinite(x)
    if not ok.any():
        return out
    out[ok] = np.interp(x[ok], bp, iq, left=0.0, right=np.nan)
    out[~np.isfinite(out) & ok] = 500.0  # 超出最后一段上限，按 500 计
    return np.minimum(out, 500.0)


def pivot_by_type(long: pd.DataFrame) -> pd.DataFrame:
    """(date,hour,city) × type 的宽表。"""
    return long.pivot_table(index=["date", "hour", "city"], columns="type", values="value")


def expected_aqi(wide: pd.DataFrame, scheme: str = "1h") -> tuple[pd.Series, pd.DataFrame]:
    """由浓度反算 AQI。返回 (AQI_max, 各分指数)。"""
    comp = COMPONENTS_1H if scheme == "1h" else COMPONENTS_24H
    parts = {}
    for pollutant, table in comp.items():
        col = "O3_8h" if table == "O3_8h" else pollutant
        if col not in wide.columns:
            continue
        parts[pollutant] = iaqi(table, wide[col].to_numpy())
    if not parts:
        raise ValueError("宽表缺少计算 IAQI 所需列")
    parts_df = pd.DataFrame(parts, index=wide.index)
    return parts_df.max(axis=1, skipna=True), parts_df


def consistency(long: pd.DataFrame, tol: float = 10.0, scheme: str = "1h") -> dict:
    """AQI 自洽性检查：|报告 AQI - 反算 AQI| <= tol 视为一致。

    返回 dict(rate, n, n_ok, n_aqi_missing, by_pollutant_share, sample)
    """
    wide = pivot_by_type(long)
    if "AQI" not in wide.columns:
        raise ValueError("宽表缺少 AQI 列")
    calc, parts = expected_aqi(wide, scheme=scheme)
    rep = wide["AQI"]
    both = rep.notna() & calc.notna()
    diff = (rep - calc).abs()
    ok = both & (diff <= tol)
    n_both = int(both.sum())
    # 谁最容易成为 AQI 的决定项
    share = parts.idxmax(axis=1)[both].value_counts(normalize=True).round(4).to_dict()
    sample = pd.DataFrame({"reported": rep, "calc": calc, "diff": diff})[both & ~ok].head(10)
    return {
        "scheme": scheme,
        "tol": tol,
        "n_reported": int(rep.notna().sum()),
        "n_compared": n_both,
        "n_ok": int(ok.sum()),
        "rate": round(float(ok.sum() / n_both), 4) if n_both else float("nan"),
        "share_of_max": share,
        "sample_mismatch": sample,
    }
