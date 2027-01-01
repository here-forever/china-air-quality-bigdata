"""大屏服务层：地市快照、城市详情、时间轴、榜单、预警、智能问数与报表。

与 services.py 的区别：这里只服务"大屏"，输出是给图层的紧凑结构；
所有数值都来自 daily/obs 表，不做任何伪造。
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import duckdb

from airq.api import geo, weather

ROOT = Path(__file__).resolve().parents[3]
RESULTS = ROOT / "results"

# 六项污染物与国标二级日均限值（CO 为 mg/m³，其余 μg/m³）
LIMITS = {"AQI": 100, "PM2.5": 75, "PM10": 150, "SO2": 150, "NO2": 80, "CO": 4, "O3_8h": 160}
POLLUTANTS = ["PM2.5", "PM10", "SO2", "NO2", "O3_8h", "CO"]

GRADES = [
    (50, "优", 0, "#7fd8c3"),
    (100, "良", 1, "#b9d69b"),
    (150, "轻度污染", 2, "#f2cf8d"),
    (200, "中度污染", 3, "#efa878"),
    (300, "重度污染", 4, "#e58b8b"),
    (10**9, "严重污染", 5, "#c47b96"),
]


class NotFound(Exception):
    pass


def grade_of(value: float | None, type_: str = "AQI") -> dict:
    """AQI 走六级；其它指标按限值折算成优劣，便于统一着色。"""
    if value is None:
        return {"text": "—", "level": -1, "color": "#7c8f8c"}
    v = float(value)
    if type_ == "AQI":
        for cap, text, level, color in GRADES:
            if v <= cap:
                return {"text": text, "level": level, "color": color}
    ratio = v / LIMITS.get(type_, 100)
    for cap, text, level, color in ((0.5, "很清洁", 0, "#7fd8c3"), (0.75, "清洁", 1, "#b9d69b"),
                                    (1.0, "接近限值", 2, "#f2cf8d"), (1.5, "超标", 3, "#efa878"),
                                    (2.0, "明显超标", 4, "#e58b8b")):
        if ratio <= cap:
            return {"text": text, "level": level, "color": color}
    return {"text": "严重超标", "level": 5, "color": "#c47b96"}


def _as_date(value: str | None) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def latest_date(con: duckdb.DuckDBPyConnection, type_: str = "AQI") -> dt.date:
    row = con.execute("SELECT max(d) FROM daily WHERE type = ?", [type_]).fetchone()
    if not row or row[0] is None:
        raise NotFound(f"指标 {type_} 没有数据")
    return row[0]


def _resolve(con: duckdb.DuckDBPyConnection, type_: str, date: str | None) -> dt.date:
    d = _as_date(date)
    return d or latest_date(con, type_)


# --------------------------------------------------------------------------- #
# 地图快照
# --------------------------------------------------------------------------- #

def map_snapshot(con: duckdb.DuckDBPyConnection, type_: str, date: str | None) -> dict:
    day = _resolve(con, type_, date)
    rows = con.execute(
        "SELECT city, value FROM daily WHERE d = ? AND type = ? AND value IS NOT NULL",
        [day, type_],
    ).fetchall()
    if not rows:
        raise NotFound(f"{day} 没有 {type_} 的记录")

    located, missing = [], 0
    for city, value in rows:
        spot = geo.locate(city)
        if not spot:
            missing += 1
            continue
        g = grade_of(value, type_)
        located.append({
            "name": city,
            "province": spot["province"],
            "lng": spot["lng"],
            "lat": spot["lat"],
            "value": round(float(value), 1),
            "level": g["level"],
            "grade": g["text"],
        })

    buckets: dict[str, list[float]] = {}
    for item in located:
        buckets.setdefault(item["province"], []).append(item["value"])
    limit = LIMITS.get(type_, 100)
    provinces = [{
        "name": name,
        "value": round(sum(vals) / len(vals), 1),
        "cities": len(vals),
        "bad": sum(1 for v in vals if v > limit),
    } for name, vals in buckets.items()]

    values = [x["value"] for x in located]
    worst = max(located, key=lambda x: x["value"])
    best = min(located, key=lambda x: x["value"])
    return {
        "date": day.isoformat(),
        "type": type_,
        "latest": latest_date(con, type_).isoformat(),
        "national": {
            "mean": round(sum(values) / len(values), 1) if values else None,
            "cities": len(located),
            "bad": sum(1 for v in values if v > limit),
            "worst": {"name": worst["name"], "value": worst["value"], "grade": worst["grade"]},
            "best": {"name": best["name"], "value": best["value"], "grade": best["grade"]},
        },
        "provinces": sorted(provinces, key=lambda p: p["value"], reverse=True),
        "cities": located,
        "missing_geo": missing,
        "limit": limit,
    }


# --------------------------------------------------------------------------- #
# 城市详情
# --------------------------------------------------------------------------- #

def city_detail(con: duckdb.DuckDBPyConnection, city: str, type_: str, date: str | None) -> dict:
    spot = geo.locate(city)
    if not spot:
        raise NotFound(f"没有 {city} 的坐标数据")
    day = _resolve(con, type_, date)

    row = con.execute(
        "SELECT value FROM daily WHERE city = ? AND type = ? AND d = ?",
        [city, type_, day],
    ).fetchone()
    value = round(float(row[0]), 1) if row and row[0] is not None else None

    pollutants = {}
    for name in POLLUTANTS + ["AQI"]:
        r = con.execute(
            "SELECT value FROM daily WHERE city = ? AND type = ? AND d = ? AND value IS NOT NULL",
            [city, name, day],
        ).fetchone()
        if r and r[0] is not None:
            v = float(r[0])
            pollutants[name] = {
                "value": round(v, 2 if name == "CO" else 1),
                "limit": LIMITS.get(name),
                "grade": grade_of(v if name != "AQI" else v, name)["text"],
            }

    spark = con.execute(
        "SELECT d, value FROM daily WHERE city = ? AND type = ? AND d <= ? AND value IS NOT NULL "
        "ORDER BY d DESC LIMIT 30",
        [city, type_, day],
    ).fetchall()
    spark = [{"d": d.isoformat(), "v": round(float(v), 1)} for d, v in reversed(spark)]

    peers = con.execute(
        "SELECT city, value FROM daily WHERE d = ? AND type = ? AND value IS NOT NULL",
        [day, type_],
    ).fetchall()
    rank = cities = None
    if peers:
        cities = len(peers)
        rank = 1 + sum(1 for _, v in peers if v > (value if value is not None else -1))

    # 最近 14 天有效天数（观测覆盖）
    cov = con.execute(
        "SELECT count(*) FROM daily WHERE city = ? AND type = ? AND d <= ? AND d >= ?",
        [city, type_, day, day - dt.timedelta(days=13)],
    ).fetchone()

    return {
        "city": city,
        "province": spot["province"],
        "lng": spot["lng"],
        "lat": spot["lat"],
        "date": day.isoformat(),
        "latest": latest_date(con, type_).isoformat(),
        "type": type_,
        "value": value,
        "grade": grade_of(value, type_),
        "rank": rank,
        "cities": cities,
        "pollutants": pollutants,
        "spark": spark,
        "coverage14": cov[0] if cov else 0,
        "weather": weather.current(city),
    }


# --------------------------------------------------------------------------- #
# 时间轴 / 榜单 / 预警
# --------------------------------------------------------------------------- #

def timeline(con: duckdb.DuckDBPyConnection, type_: str, days: int = 120) -> dict:
    end = latest_date(con, type_)
    start = end - dt.timedelta(days=max(2, min(days, 2000)) - 1)
    rows = con.execute(
        "SELECT d, avg(value) AS mean, count(*) AS n FROM daily "
        "WHERE type = ? AND d BETWEEN ? AND ? AND value IS NOT NULL GROUP BY d ORDER BY d",
        [type_, start, end],
    ).fetchall()
    limit = LIMITS.get(type_, 100)
    pts = [{"d": d.isoformat(), "mean": round(float(m), 1), "cities": int(n)} for d, m, n in rows]
    bads = con.execute(
        "SELECT d, count(*) FROM daily WHERE type = ? AND d BETWEEN ? AND ? AND value > ? GROUP BY d",
        [type_, start, end, limit],
    ).fetchall()
    bad_by_day = {d.isoformat(): int(n) for d, n in bads}
    for p in pts:
        p["bad"] = bad_by_day.get(p["d"], 0)
    return {
        "type": type_,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "latest": end.isoformat(),
        "points": pts,
    }


def stations(con: duckdb.DuckDBPyConnection, type_: str, date: str | None,
             order: str = "desc", limit: int = 80, q: str | None = None) -> dict:
    day = _resolve(con, type_, date)
    sql = "SELECT city, value FROM daily WHERE d = ? AND type = ? AND value IS NOT NULL"
    params: list = [day, type_]
    if q:
        sql += " AND city LIKE ?"
        params.append(f"%{q}%")
    sql += " ORDER BY value DESC" if order != "asc" else " ORDER BY value ASC"
    sql += " LIMIT ?"
    params.append(max(1, min(limit, 391)))
    rows = con.execute(sql, params).fetchall()
    total = con.execute("SELECT count(*) FROM daily WHERE d = ? AND type = ? AND value IS NOT NULL",
                        [day, type_]).fetchone()[0]
    items = []
    for city, value in rows:
        spot = geo.locate(city)
        g = grade_of(value, type_)
        items.append({
            "name": city,
            "province": spot["province"] if spot else None,
            "value": round(float(value), 1),
            "grade": g["text"],
            "level": g["level"],
        })
    return {"date": day.isoformat(), "type": type_, "total": total, "rows": items}


def alerts(con: duckdb.DuckDBPyConnection, date: str | None, limit: int = 40,
           type_: str = "AQI") -> dict:
    """超过该指标限值的城市。AQI 的限值是 100，其余取 screen.LIMITS。"""
    if type_ not in LIMITS:
        raise NotFound(f"未知指标 {type_}")
    day = _resolve(con, type_, date)
    limit_value = LIMITS[type_]
    rows = con.execute(
        "SELECT city, value FROM daily WHERE d = ? AND type = ? AND value > ? "
        "AND value IS NOT NULL ORDER BY value DESC LIMIT ?",
        [day, type_, limit_value, limit],
    ).fetchall()
    total = con.execute(
        "SELECT count(*) FROM daily WHERE d = ? AND type = ? AND value > ?",
        [day, type_, limit_value],
    ).fetchone()[0]
    items = []
    for city, value in rows:
        spot = geo.locate(city)
        g = grade_of(value)
        items.append({
            "name": city,
            "province": spot["province"] if spot else None,
            "value": round(float(value), 1),
            "grade": g["text"],
            "level": g["level"],
            "color": g["color"],
        })
    return {"date": day.isoformat(), "type": type_, "limit": limit_value,
            "total": total, "rows": items}


# --------------------------------------------------------------------------- #
# 智能问数（本地规则引擎：不连大模型也能答，答案全部来自 SQL 结果）
# --------------------------------------------------------------------------- #

_CITY_NAMES: list[str] | None = None


def _city_vocab(con: duckdb.DuckDBPyConnection) -> list[str]:
    global _CITY_NAMES
    if _CITY_NAMES is None:
        _CITY_NAMES = [r[0] for r in con.execute("SELECT DISTINCT city FROM daily").fetchall()]
    return _CITY_NAMES


def _metric_of(text: str) -> str | None:
    """问句里显式提到的指标；没提到返回 None，由调用方决定兜底。"""
    t = text.lower().replace(" ", "")
    for key, name in (("pm2.5", "PM2.5"), ("pm25", "PM2.5"), ("细颗粒", "PM2.5"),
                      ("pm10", "PM10"), ("臭氧", "O3_8h"), ("o3", "O3_8h"),
                      ("二氧化氮", "NO2"), ("no2", "NO2"), ("二氧化硫", "SO2"), ("so2", "SO2"),
                      ("一氧化碳", "CO"), ("co", "CO")):
        if key in t:
            return name
    return None


def _date_of(text: str) -> str | None:
    m = re.search(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})", text)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return None


def ask(con: duckdb.DuckDBPyConnection, question: str, type_: str = "AQI") -> dict:
    q = (question or "").strip()
    if not q:
        return {"answer": "问点什么吧，比如「今天全国 AQI 多少」「pm2.5 最差的城市」「京津冀近 30 天趋势」。"}
    metric = _metric_of(q) or (type_ if type_ in LIMITS else "AQI")
    day = _date_of(q) or latest_date(con, metric).isoformat()
    limit = LIMITS.get(metric, 100)

    hit_city = None
    for name in sorted(_city_vocab(con), key=len, reverse=True):
        if name and name in q:
            hit_city = name
            break

    if "预警" in q or "超标" in q:
        data = alerts(con, day, limit=10, type_=metric)
        if not data["total"]:
            return {"answer": f"{day} 全国没有 AQI>100 的城市，空气整体不错。"}
        names = "、".join(f"{r['name']} {r['value']:.0f}" for r in data["rows"][:6])
        return {
            "answer": f"{day} 全国共 {data['total']} 个城市 AQI 超标，最重的是{names}。",
            "table": {"title": f"{day} 预警城市（AQI>100）", "columns": ["城市", "省份", "AQI", "等级"],
                      "rows": [[r["name"], r["province"] or "—", f"{r['value']:.0f}", r["grade"]] for r in data["rows"][:8]]},
        }

    if hit_city:
        d = city_detail(con, hit_city, metric if metric != "O3_8h" else "O3_8h", day)
        if d["value"] is None:
            return {"answer": f"{day} 没有 {hit_city} 的 {metric} 记录，可以换个日期试试。"}
        extra = ""
        if d.get("weather"):
            extra = f"，当前气温 {d['weather']['temp']}°C、湿度 {d['weather']['humidity']}%"
        return {
            "answer": f"{hit_city}（{d['province']}）在 {day} 的 {metric} 为 {d['value']:.0f}，"
                      f"等级「{d['grade']['text']}」，全国第 {d['rank']}/{d['cities']} 位{extra}。",
            "city": hit_city,
        }

    if any(k in q for k in ("最差", "最脏", "最高", "最重", "污染最")):
        data = stations(con, metric, day, "desc", 8)
        names = "、".join(f"{r['name']} {r['value']:.0f}" for r in data["rows"][:3])
        return {
            "answer": f"{day} {metric} 最高的城市是{names}。",
            "table": {"title": f"{day} {metric} 前十", "columns": ["城市", "省份", metric, "等级"],
                      "rows": [[r["name"], r["province"] or "—", f"{r['value']:.1f}", r["grade"]] for r in data["rows"]]},
        }

    if any(k in q for k in ("最好", "最干净", "最低")):
        data = stations(con, metric, day, "asc", 8)
        names = "、".join(f"{r['name']} {r['value']:.0f}" for r in data["rows"][:3])
        return {
            "answer": f"{day} {metric} 最低的城市是{names}。",
            "table": {"title": f"{day} {metric} 最低十个", "columns": ["城市", "省份", metric, "等级"],
                      "rows": [[r["name"], r["province"] or "—", f"{r['value']:.1f}", r["grade"]] for r in data["rows"]]},
        }

    if "趋势" in q or "近" in q:
        m = re.search(r"近\s*(\d+)\s*天", q)
        days = int(m.group(1)) if m else 30
        t = timeline(con, metric, days)
        pts = t["points"]
        if len(pts) >= 2:
            delta = pts[-1]["mean"] - pts[0]["mean"]
            trend = "上升" if delta > 0 else "下降"
            return {
                "answer": f"近 {len(pts)} 天全国 {metric} 均值从 {pts[0]['mean']:.1f} 变为 {pts[-1]['mean']:.1f}，"
                          f"整体{trend} {abs(delta):.1f}；其中 {t['points'][-1]['d']} 有 {t['points'][-1]['bad']} 个城市超标。",
                "series": {"name": f"全国 {metric} 日均", "points": pts[-60:]},
            }
        return {"answer": f"近 {days} 天没有足够的 {metric} 记录。"}

    data = map_snapshot(con, metric, day)
    nat = data["national"]
    return {
        "answer": f"{day} 全国 {nat['cities']} 个城市 {metric} 均值 {nat['mean']}，"
                  f"{nat['bad']} 个城市超过限值 {limit}，最重的是 {nat['worst']['name']}（{nat['worst']['value']:.0f}）。",
        "table": {"title": f"{day} 省份 {metric} 均值前十", "columns": ["省份", metric, "城市数", "超标数"],
                  "rows": [[p["name"], f"{p['value']:.1f}", p["cities"], p["bad"]] for p in data["provinces"][:10]]},
    }


# --------------------------------------------------------------------------- #
# 报表
# --------------------------------------------------------------------------- #

def reports(con: duckdb.DuckDBPyConnection) -> dict:
    items = []
    for pattern, kind in (("tables/*.csv", "表格"), ("figures/*.png", "图"), ("models/*", "模型")):
        for path in sorted(RESULTS.glob(pattern)):
            if path.is_file():
                items.append({
                    "name": path.name,
                    "kind": kind,
                    "size": path.stat().st_size,
                    "mtime": dt.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                    "url": "/files/" + path.relative_to(RESULTS).as_posix(),
                })
    obs = con.execute("SELECT count(*) FROM obs").fetchone()[0]
    days = con.execute("SELECT count(DISTINCT d) FROM daily").fetchone()[0]
    cities = con.execute("SELECT count(DISTINCT city) FROM daily").fetchone()[0]
    return {"items": items[:80], "summary": {"obs": obs, "days": days, "cities": cities}}
