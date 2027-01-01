"""所有 SQL 与业务逻辑集中在这里：路由层只做参数校验和组装响应。

约定：
- 日期参数统一用 ISO 字符串（YYYY-MM-DD），SQL 里 CAST 成 DATE；
- 指标必须来自 TYPES（AQI、PM2.5、PM10、SO2、NO2、O3、CO 及其 24h/8h 派生）；
- 聚合一律基于 daily 表（城市-日），不出小时级全量数据，避免一次请求拉几十万行。
"""

from __future__ import annotations

import functools
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import duckdb

from airq import did as did_mod
from airq.config import load_settings
from airq.parse import TYPES

MAX_POINTS = 12000  # 单条序列上限，超出按"按月/按年"提示前端降频

# 训练脚本 12_train_model.py 里用的特征定义，推理时必须完全一致
LAGS = (1, 2, 3, 6, 12, 24)
ROLLING = (3, 6, 24)


class NotFound(ValueError):
    """参数合法但库里没有对应数据。"""


def _check_type(type_: str) -> str:
    if type_ not in TYPES:
        raise NotFound(f"未知指标 {type_}，可选：{', '.join(TYPES)}")
    return type_


def city_list(con: duckdb.DuckDBPyConnection, q: str | None, limit: int) -> list[dict]:
    sql = """
        SELECT city,
               min(d) AS first_date,
               max(d) AS last_date,
               count(*) AS days,
               avg(value) FILTER (WHERE type = ?) AS pm25
        FROM daily
        {where}
        GROUP BY city
        ORDER BY city
        LIMIT ?
    """
    where = "WHERE city LIKE ?" if q else ""
    params: list = ["PM2.5"]
    if q:
        params.append(f"%{q}%")
    params.append(limit)
    rows = con.execute(sql.format(where=where), params).fetchall()
    return [
        {
            "city": r[0],
            "first_date": r[1].isoformat(),
            "last_date": r[2].isoformat(),
            "days": int(r[3]),
            "pm25": None if r[4] is None else round(float(r[4]), 2),
        }
        for r in rows
    ]


def series(
    con: duckdb.DuckDBPyConnection,
    city: str | None,
    type_: str,
    start: str | None,
    end: str | None,
    freq: str,
) -> list[dict]:
    _check_type(type_)
    if freq == "daily":
        if not city:
            raise NotFound("daily 频率必须指定 city")
        sql = """
            SELECT d, value FROM daily
            WHERE type = ? AND city = ?
              AND (?::DATE IS NULL OR d >= ?::DATE)
              AND (?::DATE IS NULL OR d <= ?::DATE)
            ORDER BY d
        """
        rows = con.execute(sql, [type_, city, start, start, end, end]).fetchall()
    elif freq == "monthly":
        sql = """
            SELECT date_trunc('month', d) AS t, avg(value) AS v
            FROM daily
            WHERE type = ?
              AND (?::VARCHAR IS NULL OR city = ?)
              AND (?::DATE IS NULL OR d >= ?::DATE)
              AND (?::DATE IS NULL OR d <= ?::DATE)
            GROUP BY 1 ORDER BY 1
        """
        rows = con.execute(sql, [type_, city, city, start, start, end, end]).fetchall()
    else:  # yearly
        sql = """
            SELECT year, avg(value) FROM daily
            WHERE type = ?
              AND (?::VARCHAR IS NULL OR city = ?)
              AND (?::DATE IS NULL OR d >= ?::DATE)
              AND (?::DATE IS NULL OR d <= ?::DATE)
            GROUP BY 1 ORDER BY 1
        """
        rows = con.execute(sql, [type_, city, city, start, start, end, end]).fetchall()
    if not rows:
        raise NotFound(f"{city or '全国'} 没有 {type_} 在 {start}~{end} 的数据")
    if len(rows) > MAX_POINTS:
        raise NotFound(f"结果 {len(rows)} 个点超过上限 {MAX_POINTS}，请改用更高频率聚合")
    out = []
    for r in rows:
        t = r[0]
        if isinstance(t, int):
            out.append({"t": f"{t}", "v": round(float(r[1]), 3)})
        else:
            out.append({"t": t.isoformat()[:10], "v": round(float(r[1]), 3)})
    return out


def national(con: duckdb.DuckDBPyConnection, type_: str, freq: str) -> list[dict]:
    _check_type(type_)
    if freq == "yearly":
        rows = con.execute(
            "SELECT year, value FROM v_national_year WHERE type = ? ORDER BY 1", [type_]
        ).fetchall()
        return [{"t": str(r[0]), "v": round(float(r[1]), 3)} for r in rows]
    rows = con.execute(
        "SELECT month, value FROM v_national_month WHERE type = ? ORDER BY 1", [type_]
    ).fetchall()
    return [{"t": r[0].isoformat()[:7], "v": round(float(r[1]), 3)} for r in rows]


REGIONS: dict[str, tuple[str, ...]] = {
    "京津冀及周边": (
        "北京", "天津", "石家庄", "唐山", "保定", "廊坊", "沧州", "秦皇岛", "邯郸",
        "邢台", "张家口", "承德", "衡水", "太原", "阳泉", "长治", "晋城", "济南",
        "淄博", "济宁", "德州", "聊城", "滨州", "菏泽", "郑州", "安阳", "新乡",
        "焦作", "濮阳", "鹤壁",
    ),
    "长三角": (
        "上海", "南京", "苏州", "无锡", "常州", "南通", "扬州", "镇江", "泰州", "盐城",
        "杭州", "宁波", "温州", "嘉兴", "湖州", "绍兴", "金华", "衢州", "舟山", "台州",
        "丽水", "合肥", "芜湖", "蚌埠", "淮南", "马鞍山", "淮北", "铜陵", "安庆",
        "黄山", "滁州", "阜阳", "宿州", "六安", "亳州", "池州", "宣城",
    ),
    "珠三角": ("广州", "深圳", "珠海", "佛山", "惠州", "东莞", "中山", "江门", "肇庆"),
    "成渝": (
        "成都", "重庆", "自贡", "泸州", "德阳", "绵阳", "广元", "遂宁", "内江",
        "乐山", "南充", "眉山", "宜宾", "广安", "达州", "雅安", "资阳",
    ),
    "汾渭平原": ("西安", "宝鸡", "咸阳", "渭南", "铜川", "临汾", "运城", "吕梁", "晋中", "三门峡"),
}


def regions(con: duckdb.DuckDBPyConnection, type_: str) -> dict:
    """重点区域与国家年均浓度：先算城市-年均值，再对区域内的城市等权平均。"""
    _check_type(type_)
    rows = con.execute(
        """
        SELECT city, CAST(year(d) AS INTEGER) AS yr, avg(value) AS v
        FROM daily
        WHERE type = ? AND value IS NOT NULL
        GROUP BY 1, 2
        """,
        [type_],
    ).fetchall()
    city_year: dict[str, dict[int, float]] = defaultdict(dict)
    for city, yr, v in rows:
        city_year[city][int(yr)] = float(v)
    years = sorted({y for per in city_year.values() for y in per})

    def mean_series(cities: list[str]) -> list[dict]:
        pts = []
        for yr in years:
            vs = [city_year[c][yr] for c in cities if yr in city_year[c]]
            if vs:
                pts.append({"t": str(yr), "v": round(sum(vs) / len(vs), 3), "n": len(vs)})
        return pts

    shapes = {
        name: mean_series([c for c in cities if c in city_year])
        for name, cities in REGIONS.items()
    }
    shapes = {k: v for k, v in shapes.items() if v}
    return {
        "type": type_,
        "freq": "yearly",
        "regions": shapes,
        "national": mean_series(sorted(city_year)),
    }


def ranking(
    con: duckdb.DuckDBPyConnection,
    type_: str,
    year: int,
    order: str,
    limit: int,
    min_days: int,
) -> list[dict]:
    _check_type(type_)
    direction = "ASC" if order == "asc" else "DESC"
    rows = con.execute(
        f"""
        SELECT city, avg(value) AS value, count(*) AS days
        FROM daily
        WHERE type = ? AND year = ?
        GROUP BY city
        HAVING count(*) >= ?
        ORDER BY value {direction} LIMIT ?
        """,
        [type_, year, min_days, limit],
    ).fetchall()
    return [
        {"city": r[0], "value": round(float(r[1]), 2), "days": int(r[2])} for r in rows
    ]


def coverage(con: duckdb.DuckDBPyConnection, year: int | None) -> list[dict]:
    sql = """
        SELECT CAST(date // 10000 AS INTEGER) AS year,
               count(*) AS city_days,
               count(DISTINCT city) AS cities,
               sum(cells) AS hours_expected,
               sum(valid) AS hours_valid
        FROM coverage
        {where}
        GROUP BY 1 ORDER BY 1
    """
    where = "WHERE date // 10000 = ?" if year else ""
    params = [year] if year else []
    rows = con.execute(sql.format(where=where), params).fetchall()
    out = []
    for y, cd, c, he, hv in rows:
        out.append({
            "year": int(y),
            "city_days": int(cd),
            "cities": int(c),
            "hours_expected": int(he or 0),
            "hours_valid": int(hv or 0),
            "valid_ratio": round(float(hv or 0) / float(he), 4) if he else 0.0,
        })
    return out


def _daily_wide(con: duckdb.DuckDBPyConnection, type_: str, lo, hi) -> pd.DataFrame:
    df = con.execute(
        "SELECT d, city, value FROM daily WHERE type = ? AND d >= ?::DATE AND d < ?::DATE",
        [type_, lo, hi],
    ).fetch_df()
    if df.empty:
        raise NotFound(f"{lo}~{hi} 窗口没有 {type_} 数据")
    wide = df.pivot(index="d", columns="city", values="value")
    wide.index = pd.to_datetime(wide.index)
    return wide.sort_index()


def run_did(
    con: duckdb.DuckDBPyConnection,
    treatment: str,
    controls: list[str] | None,
    event: str,
    pre: int,
    post: int,
    metric: str,
    placebos: int,
) -> dict:
    _check_type(metric)
    ev = pd.Timestamp(event).normalize()
    lo, hi = ev - pd.Timedelta(days=pre), ev + pd.Timedelta(days=post)
    wide = _daily_wide(con, metric, lo.date(), hi.date())
    if treatment not in wide.columns:
        raise NotFound(f"城市 {treatment} 在窗口内没有 {metric} 数据")
    treat = [treatment]
    control = controls or [c for c in wide.columns if c not in treat]
    if not control:
        raise NotFound("对照组为空")

    est = did_mod.did_estimate(wide, treat, control, ev, pre, post)
    boot = did_mod.bootstrap_ci(wide, treat, control, ev, pre, post, n=500)
    placebo = did_mod.placebo_test(wide, treat, control, ev, pre, post, n=placebos)
    base = est["treat_pre"]
    return {
        "treatment": treatment,
        "control_cities": int(est["control_cities"]),
        "event": ev.date().isoformat(),
        "pre": pre,
        "post": post,
        "metric": metric,
        "diff_before": round(est["treat_pre"] - est["control_pre"], 3),
        "diff_after": round(est["treat_post"] - est["control_post"], 3),
        "effect": round(float(est["did"]), 3),
        "ci_low": round(float(boot["ci_low"]), 3),
        "ci_high": round(float(boot["ci_high"]), 3),
        "effect_pct": round(float(est["did"]) / base, 4) if base else float("nan"),
        "placebo_p": round(float(placebo["p_value"]), 4),
    }


def yoy_did(
    con: duckdb.DuckDBPyConnection,
    treatment: str,
    controls: list[str] | None,
    event: str,
    base_year: int,
    align: str,
    pre: int,
    post: int,
    metric: str,
    placebos: int,
) -> dict:
    """同比 DID：本年 DID 减去基年同一窗口的 DID。

    基年窗口按 align（cny=距春节天数 / calendar=公历月日）对齐；返回值里
    特意保留 did_current 与 did_base 两个分量，方便使用者看出"净效应"
    到底是被本年还是被基年拉出来的。
    """
    _check_type(metric)
    ev = pd.Timestamp(event).normalize()
    try:
        ev_base = did_mod.align_event(ev, base_year, align)
    except ValueError as e:
        raise NotFound(str(e)) from e
    lo = min(ev, ev_base) - pd.Timedelta(days=pre + 3)
    hi = max(ev, ev_base) + pd.Timedelta(days=post + 3)
    wide = _daily_wide(con, metric, lo.date(), hi.date())
    if treatment not in wide.columns:
        raise NotFound(f"城市 {treatment} 在窗口内没有 {metric} 数据")
    treat = [treatment]
    control = controls or [c for c in wide.columns if c not in treat]
    if not control:
        raise NotFound("对照组为空")

    est = did_mod.yoy_estimate(wide, treat, control, ev, base_year, pre, post, align)
    boot = did_mod.yoy_bootstrap_ci(wide, treat, control, ev, base_year, pre, post, align, n=400)
    placebo = did_mod.yoy_placebo_test(wide, treat, control, ev, base_year, pre, post,
                                       align, n=placebos)
    pt = did_mod.yoy_parallel_trend(wide, treat, control, ev, base_year, pre, post, align)
    points = [
        {"rel": int(r.rel),
         "gap_current": None if pd.isna(r.gap_current) else round(float(r.gap_current), 2),
         "gap_base": None if pd.isna(r.gap_base) else round(float(r.gap_base), 2)}
        for r in pt.itertuples()
    ]
    return {
        "treatment": treatment,
        "control_cities": int(est["current"]["control_cities"]),
        "event": ev.date().isoformat(),
        "base_event": str(est["base_event"]),
        "align": align,
        "metric": metric,
        "did_current": round(float(est["current"]["did"]), 3),
        "did_base": round(float(est["base"]["did"]), 3),
        "yoy_effect": round(float(est["did_yoy"]), 3),
        "ci_low": round(float(boot["ci_low"]), 3),
        "ci_high": round(float(boot["ci_high"]), 3),
        "placebo_p": round(float(placebo["p_value"]), 4),
        "points": points,
    }


def quality_bundle() -> dict:
    """读取 04/05/07/08 已产出的 CSV，给前端"分析结论"页一个聚合接口。"""
    st = load_settings()
    tables = Path(st.paths.tables_dir)
    files = {
        "aqi_consistency": "quality_aqi_check.csv",
        "impute_rmse": "impute_benchmark.csv",
        "predict": "predict_metrics.csv",
        "did": "did_main.csv",
    }
    out: dict = {"available": []}
    for key, name in files.items():
        p = tables / name
        if p.exists():
            df = pd.read_csv(p, encoding="utf-8-sig")
            out[key] = df.where(df.notna(), None).to_dict(orient="records")[:50]
            out["available"].append(key)
    return out


# ---------------------------------------------------------------------------
# 小时级：单日曲线、日变化曲线、未来 24h 预测
# ---------------------------------------------------------------------------

def hourly_day(con: duckdb.DuckDBPyConnection, city: str, type_: str, date: str) -> list[dict]:
    _check_type(type_)
    rows = con.execute(
        "SELECT hour, value FROM obs WHERE city = ? AND type = ? AND d = ?::DATE ORDER BY hour",
        [city, type_, date],
    ).fetchall()
    if not rows:
        raise NotFound(f"{city} 在 {date} 没有 {type_} 小时数据")
    got = {int(h): float(v) for h, v in rows}
    return [{"t": f"{h:02d}:00", "v": round(got.get(h), 2) if got.get(h) is not None else None}
            for h in range(24)]


def diurnal(
    con: duckdb.DuckDBPyConnection,
    city: str,
    type_: str,
    year: int | None,
) -> list[dict]:
    """逐小时（0–23 点）的平均浓度，用来看早晚高峰。"""
    _check_type(type_)
    rows = con.execute(
        """
        SELECT hour, avg(value) AS v, count(*) AS n FROM obs
        WHERE city = ? AND type = ? AND (?::INTEGER IS NULL OR year = ?::INTEGER)
        GROUP BY hour ORDER BY hour
        """,
        [city, type_, year, year],
    ).fetchall()
    if not rows:
        raise NotFound(f"{city} 没有 {type_} 小时数据")
    return [{"t": f"{int(h):02d}:00", "v": round(float(v), 2)} for h, v, _ in rows]


@functools.lru_cache(maxsize=4)
def _load_model(metric: str, horizon: int) -> dict | None:
    import joblib

    st = load_settings()
    path = Path(st.paths.results_dir) / "models" / f"{metric.lower()}_h{horizon}.joblib"
    if not path.exists():
        return None
    return joblib.load(path)


def _features_for(
    ts: pd.Timestamp, hist: dict, nat: dict, last_nat: float
) -> dict:
    vals = {
        "hour_sin": math.sin(2 * math.pi * ts.hour / 24),
        "hour_cos": math.cos(2 * math.pi * ts.hour / 24),
        "dow": ts.dayofweek,
        "doy_sin": math.sin(2 * math.pi * ts.dayofyear / 365.25),
        "doy_cos": math.cos(2 * math.pi * ts.dayofyear / 365.25),
        "nat_mean": nat.get(ts - pd.Timedelta(hours=24), last_nat),
    }
    for lag in LAGS:
        vals[f"lag{lag}"] = hist.get(ts - pd.Timedelta(hours=lag))
    for w in ROLLING:
        win = [hist.get(ts - pd.Timedelta(hours=i)) for i in range(1, w + 1)]
        win = [v for v in win if v is not None]
        vals[f"roll{w}"] = float(np.mean(win)) if win else None
    return vals


def forecast(
    con: duckdb.DuckDBPyConnection,
    city: str,
    type_: str = "PM2.5",
    hours: int = 24,
) -> dict:
    """递归多步预测：先把未来 24h 的天气/人为周期特征按日历算好，
    滞后项用"已观测 + 已预测"的值滚动填充（一步错步步错，这是诚实的天花板）。"""
    _check_type(type_)
    art = _load_model(type_, hours)
    if art is None:
        raise RuntimeError(
            f"模型未训练：先运行 `python scripts/12_train_model.py`（产出 "
            f"results/models/{type_.lower()}_h{hours}.joblib）"
        )

    last = con.execute(
        "SELECT max(d) FROM obs WHERE city = ? AND type = ?", [city, type_]
    ).fetchone()[0]
    if last is None:
        raise NotFound(f"城市 {city} 没有 {type_} 数据")
    last = pd.Timestamp(last)
    lo = last - pd.Timedelta(days=4)
    rows = con.execute(
        "SELECT d, hour, value FROM obs WHERE city = ? AND type = ? AND d >= ?::DATE ORDER BY d, hour",
        [city, type_, lo.date()],
    ).fetchall()
    hist: dict = {}
    for d, h, v in rows:
        if v is not None:
            hist[pd.Timestamp(d) + pd.Timedelta(hours=int(h))] = float(v)
    series = pd.Series(hist).sort_index()
    series = series.asfreq("h").ffill(limit=6)
    hist = {k: float(v) for k, v in series.dropna().items()}

    nat_rows = con.execute(
        "SELECT d, hour, value FROM nat_hour WHERE type = ? AND d >= ?::DATE",
        [type_, lo.date()],
    ).fetchall()
    nat = {
        pd.Timestamp(d) + pd.Timedelta(hours=int(h)): float(v)
        for d, h, v in nat_rows if v is not None
    }
    last_nat = nat[max(nat)] if nat else float(series.iloc[-1])

    anchor_ts = max(hist)
    anchor_v = hist[anchor_ts]
    cols = list(art["feature_cols"])
    model = art["model"]
    preds: list[dict] = []
    for k in range(1, hours + 1):
        ts = anchor_ts + pd.Timedelta(hours=k)
        feat = _features_for(ts, hist, nat, last_nat)
        x = pd.DataFrame([{c: feat.get(c) for c in cols}], columns=cols)
        v = float(model.predict(x)[0])
        v = max(v, 0.0)
        hist[ts] = v
        preds.append({"t": ts.isoformat()[:13].replace("T", " "), "v": round(v, 2)})

    m = art["metrics"]
    return {
        "city": city,
        "type": type_,
        "hours": hours,
        "method": getattr(model, "_kind", art.get("model_kind", "model")),
        "trained_at": art.get("trained_at"),
        "window": art.get("window"),
        "metrics": {
            "rmse": round(float(m["model"]["rmse"]), 2),
            "persistence_rmse": round(float(m["persistence"]["rmse"]), 2),
            "skill": round(float(m["skill"]), 3),
            "r2": round(float(m["model"]["r2"]), 3),
        },
        "anchor": {"t": anchor_ts.isoformat()[:13].replace("T", " "), "v": round(anchor_v, 2)},
        "points": preds,
        "persistence": [{"t": p["t"], "v": round(anchor_v, 2)} for p in preds],
    }
