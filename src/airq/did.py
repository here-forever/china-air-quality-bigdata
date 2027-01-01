"""双重差分（DID）因果评估的最小实现。

为什么需要它：描述性统计只能说"封控期间 PM2.5 降了"，但降多少是封控造成的、
多少是"正好赶上冬春季转换"，需要反事实。DID 用未受政策影响的城市作对照，
把"共同的时间趋势"扣掉，剩下的差值才是政策效应。

本模块提供：
  did_estimate     点估计（两组前后均值差之差）
  bootstrap_ci     按城市重抽样的置信区间
  placebo_test     随机伪造处理组，得到"零效应"分布与 p 值
  parallel_trend   分组的逐日均值，用于画平行趋势图（视觉检验前提假设）

  同比 DID（YoY-DID，见文件后半段）：用上一年的同一窗口再扣一次趋势。
  align_event / yoy_estimate / yoy_bootstrap_ci / yoy_placebo_test / yoy_parallel_trend

局限（报告里要写）：DID 假设"若无政策，两组会平行变化"；封控同时伴随气象变化、
周边城市溢出效应，因此结论应表述为"与控制组相比的净变化"。
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd


def daily_mean(mat: pd.DataFrame, how: str = "mean") -> pd.DataFrame:
    """小时矩阵 -> 日均矩阵。"""
    return getattr(mat.resample("D"), how)()


def _window(daily: pd.DataFrame, event_date, pre_days: int, post_days: int) -> pd.DataFrame:
    ev = pd.Timestamp(event_date).normalize()
    lo, hi = ev - pd.Timedelta(days=pre_days), ev + pd.Timedelta(days=post_days)
    w = daily.loc[(daily.index >= lo) & (daily.index < hi)].copy()
    w["_post"] = w.index >= ev
    return w


def _group_means(w: pd.DataFrame, cities: list[str]) -> tuple[float, float]:
    s = w[cities].mean(axis=1)
    pre, post = s[~w["_post"]], s[w["_post"]]
    return float(pre.mean()), float(post.mean())


def did_estimate(
    daily: pd.DataFrame,
    treat: list[str],
    control: list[str],
    event_date,
    pre_days: int = 30,
    post_days: int = 30,
) -> dict:
    w = _window(daily, event_date, pre_days, post_days)
    treat = [c for c in treat if c in w.columns]
    control = [c for c in control if c in w.columns and c not in treat]
    if not treat or not control:
        raise ValueError("处理组或对照组为空（城市名不匹配？）")
    t_pre, t_post = _group_means(w, treat)
    c_pre, c_post = _group_means(w, control)
    return {
        "treat_cities": len(treat),
        "control_cities": len(control),
        "treat_pre": t_pre,
        "treat_post": t_post,
        "control_pre": c_pre,
        "control_post": c_post,
        "treat_change": t_post - t_pre,
        "control_change": c_post - c_pre,
        "did": (t_post - t_pre) - (c_post - c_pre),
        "n_days": int(len(w)),
        "post_share": float(w["_post"].mean()),
    }


def bootstrap_ci(
    daily: pd.DataFrame,
    treat: list[str],
    control: list[str],
    event_date,
    pre_days: int = 30,
    post_days: int = 30,
    n: int = 1000,
    seed: int = 42,
) -> dict:
    """按城市重抽样（保留组内城市间异质性），返回百分位置信区间。"""
    rng = np.random.default_rng(seed)
    w = _window(daily, event_date, pre_days, post_days)
    treat = [c for c in treat if c in w.columns]
    control = [c for c in control if c in w.columns and c not in treat]
    tr = w[treat].to_numpy()
    co = w[control].to_numpy()
    post = w["_post"].to_numpy()
    ests = []
    for _ in range(n):
        it = rng.integers(0, len(treat), len(treat))
        ic = rng.integers(0, len(control), len(control))
        t = np.nanmean(tr[:, it], axis=1)
        c = np.nanmean(co[:, ic], axis=1)
        ests.append((t[post].mean() - t[~post].mean()) - (c[post].mean() - c[~post].mean()))
    ests = np.asarray([e for e in ests if np.isfinite(e)])
    if ests.size == 0:
        return {"mean": np.nan, "ci_low": np.nan, "ci_high": np.nan, "sd": np.nan, "n_boot": 0}
    return {
        "mean": float(ests.mean()),
        "ci_low": float(np.percentile(ests, 2.5)),
        "ci_high": float(np.percentile(ests, 97.5)),
        "sd": float(ests.std(ddof=1)),
        "n_boot": int(ests.size),
    }


def placebo_test(
    daily: pd.DataFrame,
    treat: list[str],
    control: list[str],
    event_date,
    pre_days: int = 30,
    post_days: int = 30,
    n: int = 500,
    seed: int = 42,
) -> dict:
    """随机把等量城市标成'处理组'，得到零假设下的 DID 分布。"""
    rng = np.random.default_rng(seed)
    obs = did_estimate(daily, treat, control, event_date, pre_days, post_days)["did"]
    pool = [c for c in treat + control if c in daily.columns]
    k = len([c for c in treat if c in daily.columns])
    null = []
    for _ in range(n):
        pick = rng.choice(pool, size=k, replace=False).tolist()
        rest = [c for c in pool if c not in pick]
        try:
            null.append(did_estimate(daily, pick, rest, event_date, pre_days, post_days)["did"])
        except ValueError:
            continue
    null = np.asarray([v for v in null if np.isfinite(v)])
    p = float((np.abs(null) >= abs(obs)).mean()) if null.size else float("nan")
    return {"observed": float(obs), "null_mean": float(null.mean()) if null.size else np.nan,
            "null_sd": float(null.std(ddof=1)) if null.size else np.nan,
            "p_value": p, "n_perm": int(null.size)}


def parallel_trend(
    daily: pd.DataFrame, treat: list[str], control: list[str], event_date,
    pre_days: int = 30, post_days: int = 30,
) -> pd.DataFrame:
    """两组逐日均值 + 差值，用于画平行趋势与事件窗口图。"""
    w = _window(daily, event_date, pre_days, post_days)
    treat = [c for c in treat if c in w.columns]
    control = [c for c in control if c in w.columns and c not in treat]
    t = w[treat].mean(axis=1)
    c = w[control].mean(axis=1)
    return pd.DataFrame({"treat": t, "control": c, "gap": t - c, "post": w["_post"]})


# ---------------------------------------------------------------------------
# 同比 DID（YoY-DID）：用上一年的"同一事件窗口"再扣掉一次共同趋势
# ---------------------------------------------------------------------------

# 春节（农历正月初一）。做同比时按"距春节天数"对齐，比按公历月日对齐更干净：
# 2020 年封城是除夕前两天（CNY 1/25 → 事件 1/23 = CNY-2），
# 2019 年对应的"除夕前两天"是 2/3，而公历同期 1/23 还在春运前，两者不可比。
CNY = {
    2014: "2014-01-31", 2015: "2015-02-19", 2016: "2016-02-08", 2017: "2017-01-28",
    2018: "2018-02-16", 2019: "2019-02-05", 2020: "2020-01-25", 2021: "2021-02-12",
    2022: "2022-02-01", 2023: "2023-01-22", 2024: "2024-02-10", 2025: "2025-01-29",
    2026: "2026-02-17",
}


def align_event(event_date, base_year: int, align: str = "cny"):
    """把 base_year 的对照事件日对齐到与事件日相同的"日历位置"或"春节位置"。"""
    ev = pd.Timestamp(event_date).normalize()
    if align == "calendar":
        return ev.replace(year=base_year)
    if align != "cny":
        raise ValueError(f"不支持的 align：{align}")
    cny_ev, cny_base = CNY.get(ev.year), CNY.get(base_year)
    if not cny_ev or not cny_base:
        raise ValueError(f"CNY 表里没有 {ev.year} 或 {base_year} 的春节日期，请用 --align calendar")
    offset = (ev - pd.Timestamp(cny_ev)).days
    return pd.Timestamp(cny_base) + pd.Timedelta(days=offset)


def yoy_estimate(
    daily: pd.DataFrame,
    treat: list[str],
    control: list[str],
    event_date,
    base_year: int = 2019,
    pre_days: int = 30,
    post_days: int = 30,
    align: str = "cny",
) -> dict:
    """YoY-DID = 本年 DID − 基年 DID。

    本年的 DID 里混着"全国同步封控 + 春节 + 气象"等共同变化；基年（封控前一年）
    的同一窗口只有后两者。相减就把"冬春季本来就会发生的那部分"扣掉了，
    剩下的是"本年才出现的、处理组特有的变化"。
    """
    ev = pd.Timestamp(event_date).normalize()
    ev_base = align_event(ev, base_year, align)
    cur = did_estimate(daily, treat, control, ev, pre_days, post_days)
    base = did_estimate(daily, treat, control, ev_base, pre_days, post_days)
    return {
        "event": str(ev.date()),
        "base_event": str(ev_base.date()),
        "align": align,
        "current": cur,
        "base": base,
        "did_yoy": cur["did"] - base["did"],
    }


def _did_from_mat(X: np.ndarray, post: np.ndarray, is_t: np.ndarray) -> float:
    """X: 天×城市；post: 天是否在事件后；is_t: 哪些列是处理组。

    全程 nan-aware：某个城市某天缺报不应让整组均值变成 NaN。
    """
    if is_t.sum() == 0 or (~is_t).sum() == 0:
        raise ValueError("处理组或对照组为空")
    with warnings.catch_warnings(), np.errstate(invalid="ignore"):
        warnings.simplefilter("ignore", RuntimeWarning)
        t = np.nanmean(X[:, is_t], axis=1)
        c = np.nanmean(X[:, ~is_t], axis=1)
        out = (np.nanmean(t[post]) - np.nanmean(t[~post])) - \
              (np.nanmean(c[post]) - np.nanmean(c[~post]))
    return float(out)


def _yoy_mats(daily, treat, control, event_date, base_year, pre_days, post_days, align):
    ev = pd.Timestamp(event_date).normalize()
    ev_base = align_event(ev, base_year, align)
    w0 = _window(daily, ev, pre_days, post_days)
    w1 = _window(daily, ev_base, pre_days, post_days)
    cols_t = [c for c in treat if c in w0.columns and c in w1.columns]
    cols_c = [c for c in control if c in w0.columns and c in w1.columns and c not in cols_t]
    # 两年窗口里至少有一个缺报严重的城市直接剔除，否则 nanmean 会产生全 NaN 行
    cols_t = [c for c in cols_t if not (w0[c].isna().all() or w1[c].isna().all())]
    cols_c = [c for c in cols_c if not (w0[c].isna().all() or w1[c].isna().all())]
    if not cols_t or not cols_c:
        raise ValueError("处理组或对照组为空（城市名不匹配？）")
    cols = cols_t + cols_c
    # 全国都没有数据的日期（源站缺报）直接丢掉，否则整行为 NaN
    ok0 = w0[cols].notna().any(axis=1).to_numpy()
    ok1 = w1[cols].notna().any(axis=1).to_numpy()
    return (
        w0.loc[ok0, cols].to_numpy(), w0.loc[ok0, "_post"].to_numpy(),
        w1.loc[ok1, cols].to_numpy(), w1.loc[ok1, "_post"].to_numpy(),
        len(cols_t), len(cols_c),
    )


def yoy_bootstrap_ci(
    daily, treat, control, event_date, base_year=2019, pre_days=30, post_days=30,
    align="cny", n: int = 1000, seed: int = 42,
) -> dict:
    rng = np.random.default_rng(seed)
    X0, p0, X1, p1, nt, nc = _yoy_mats(
        daily, treat, control, event_date, base_year, pre_days, post_days, align)
    is_t = np.r_[np.ones(nt, dtype=bool), np.zeros(nc, dtype=bool)]
    ests = []
    for _ in range(n):
        it = rng.integers(0, nt, nt)
        ic = rng.integers(0, nc, nc) + nt
        # 两组各自按城市重抽样，再算两年的 DID 之差（全程 nan-aware）
        idx = np.r_[it, ic]
        ests.append(_did_from_mat(X0[:, idx], p0, is_t) - _did_from_mat(X1[:, idx], p1, is_t))
    ests = np.asarray([e for e in ests if np.isfinite(e)])
    if ests.size == 0:
        return {"mean": np.nan, "ci_low": np.nan, "ci_high": np.nan, "sd": np.nan, "n_boot": 0}
    return {
        "mean": float(ests.mean()),
        "ci_low": float(np.percentile(ests, 2.5)),
        "ci_high": float(np.percentile(ests, 97.5)),
        "sd": float(ests.std(ddof=1)),
        "n_boot": int(ests.size),
    }


def yoy_placebo_test(
    daily, treat, control, event_date, base_year=2019, pre_days=30, post_days=30,
    align="cny", n: int = 300, seed: int = 42,
) -> dict:
    """随机伪造处理组，得到 YoY-DID 的零分布与 p 值（同一套窗口，排除窗口选择偏差）。"""
    rng = np.random.default_rng(seed)
    obs = yoy_estimate(daily, treat, control, event_date, base_year,
                       pre_days, post_days, align)["did_yoy"]
    X0, p0, X1, p1, nt, nc = _yoy_mats(
        daily, treat, control, event_date, base_year, pre_days, post_days, align)
    ncol = nt + nc
    # 只从对照城市里抽"伪处理组"：真处理城市必须留在处理组，
    # 否则抽中它本身就能复现观测效应，p 值下界会被抬到 nt/ncol
    null = []
    for _ in range(n):
        idx = rng.choice(np.arange(nt, nt + nc), size=nt, replace=False)
        is_t = np.zeros(ncol, dtype=bool)
        is_t[idx] = True
        null.append(_did_from_mat(X0, p0, is_t) - _did_from_mat(X1, p1, is_t))
    null = np.asarray([v for v in null if np.isfinite(v)])
    p = float((np.abs(null) >= abs(obs)).mean()) if null.size else float("nan")
    return {
        "observed": float(obs),
        "null_mean": float(null.mean()) if null.size else np.nan,
        "null_sd": float(null.std(ddof=1)) if null.size else np.nan,
        "p_value": p,
        "n_perm": int(null.size),
    }


def yoy_parallel_trend(
    daily, treat, control, event_date, base_year=2019, pre_days=30, post_days=30, align="cny",
) -> pd.DataFrame:
    """两年同一相对窗口的组间差（按距事件日天数对齐），用于画同比图。"""
    ev = pd.Timestamp(event_date).normalize()
    ev_base = align_event(ev, base_year, align)
    w0 = _window(daily, ev, pre_days, post_days)
    w1 = _window(daily, ev_base, pre_days, post_days)
    cols_t = [c for c in treat if c in w0.columns and c in w1.columns]
    cols_c = [c for c in control if c in w0.columns and c in w1.columns and c not in cols_t]
    n = pre_days + post_days
    # 按日期重排到统一的相对窗口，避免源站缺日时位置错位
    idx0 = pd.date_range(ev - pd.Timedelta(days=pre_days),
                         ev + pd.Timedelta(days=post_days - 1), freq="D")
    idx1 = pd.date_range(ev_base - pd.Timedelta(days=pre_days),
                         ev_base + pd.Timedelta(days=post_days - 1), freq="D")
    g0 = (w0[cols_t].mean(axis=1) - w0[cols_c].mean(axis=1)).reindex(idx0)
    g1 = (w1[cols_t].mean(axis=1) - w1[cols_c].mean(axis=1)).reindex(idx1)
    return pd.DataFrame({
        "rel": np.arange(n) - pre_days,
        "gap_current": g0.to_numpy(),
        "gap_base": g1.to_numpy(),
    })
