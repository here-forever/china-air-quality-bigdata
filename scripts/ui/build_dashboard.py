#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build web/index.html for Lanxu 岚序 from the inline template + live snapshot.

Usage:  python scripts/ui/build_dashboard.py [--api http://127.0.0.1:8077]

Reads  : web/src/dashboard.template.html, /api/* (falls back to web/src/data.snapshot.json)
Writes : web/index.html, web/src/data.snapshot.json
The generated page embeds all data it renders. No runtime JS libraries.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
TEMPLATE = WEB / "src" / "dashboard.template.html"
CSS_SRC = WEB / "src" / "dashboard.css"
JS_SRC = WEB / "src" / "dashboard.js"
SNAPSHOT = WEB / "src" / "data.snapshot.json"
OUT = WEB / "index.html"

# Map plate registration agreed with the map scout (NASA Blue Marble, 1440x900 world):
# x = 385 + (lon - 70) * 12.5 ; y = 40 + (54.5 - lat) * 12.5
LON0, LAT0, PX = 70.0, 54.5, 12.5
X0, Y0 = 385.0, 40.0

PROVINCE_REGION = {
    "北京市": "华北", "天津市": "华北", "河北省": "华北", "山西省": "华北", "内蒙古自治区": "华北",
    "辽宁省": "东北", "吉林省": "东北", "黑龙江省": "东北",
    "上海市": "华东", "江苏省": "华东", "浙江省": "华东", "安徽省": "华东", "福建省": "华东",
    "江西省": "华东", "山东省": "华东",
    "河南省": "华中", "湖北省": "华中", "湖南省": "华中",
    "广东省": "华南", "广西壮族自治区": "华南", "海南省": "华南",
    "重庆市": "西南", "四川省": "西南", "贵州省": "西南", "云南省": "西南", "西藏自治区": "西南",
    "陕西省": "西北", "甘肃省": "西北", "青海省": "西北", "宁夏回族自治区": "西北", "新疆维吾尔自治区": "西北",
    "台湾省": "港澳台", "香港特别行政区": "港澳台", "澳门特别行政区": "港澳台",
}
GRADE_LEVEL = {"优": 0, "良": 1, "轻度污染": 2, "中度污染": 3, "重度污染": 4, "严重污染": 5}
GRADE_ORDER = ["优", "良", "轻度污染", "中度污染", "重度污染", "严重污染"]


def short_province(name: str) -> str:
    s = name
    for suf in ("维吾尔自治区", "回族自治区", "壮族自治区", "特别行政区", "自治区", "省", "市"):
        if s.endswith(suf):
            s = s[: -len(suf)]
            break
    return s


def fetch(api: str, path: str, timeout: float = 40):
    url = api.rstrip("/") + path
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def rdp(points, eps):
    """Iterative Ramer-Douglas-Peucker for a lon/lat ring."""
    if len(points) <= 4:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = points[a]
        bx, by = points[b]
        dx, dy = bx - ax, by - ay
        denom = dx * dx + dy * dy
        best_i, best_d = -1, eps * eps
        for i in range(a + 1, b):
            px_, py_ = points[i]
            if denom == 0:
                d = (px_ - ax) ** 2 + (py_ - ay) ** 2
            else:
                t = ((px_ - ax) * dx + (py_ - ay) * dy) / denom
                t = max(0.0, min(1.0, t))
                d = (px_ - (ax + t * dx)) ** 2 + (py_ - (ay + t * dy)) ** 2
            if d > best_d:
                best_d, best_i = d, i
        if best_i >= 0:
            keep[best_i] = True
            stack.append((a, best_i))
            stack.append((best_i, b))
    return [p for i, p in enumerate(points) if keep[i]]


def project_features(geo, eps=0.028):
    """Simplify lon/lat rings and project them to the 1440x900 world."""
    out = []
    kept_pts = 0
    total_pts = 0
    for f in geo.get("features", []):
        name = (f.get("properties") or {}).get("name") or ""
        if not name:
            continue  # the nine-dash line feature has an empty name
        g = f.get("geometry") or {}
        if g.get("type") == "Polygon":
            polys = [g.get("coordinates") or []]
        elif g.get("type") == "MultiPolygon":
            polys = g.get("coordinates") or []
        else:
            continue
        rings = []
        for poly in polys:
            for ring in poly:
                total_pts += len(ring)
                simp = rdp(ring, eps)
                if len(simp) < 4:
                    continue
                pts = [[round(X0 + (lon - LON0) * PX, 2), round(Y0 + (LAT0 - lat) * PX, 2)] for lon, lat in simp]
                if len(pts) >= 4:
                    rings.append(pts)
                    kept_pts += len(pts)
        if rings:
            out.append({"n": name, "r": rings})
    return out, total_pts, kept_pts


def build_payload(api: str):
    print(f"[fetch] {api}")
    m = fetch(api, "/api/map?type=AQI")
    date = m.get("date") or "2026-12-11"
    national = m.get("national") or {}
    aqi_cities = m.get("cities") or []

    # Latest pollution values per city, joined by name. Using the map endpoint for each
    # pollutant gives a complete, consistent city-level snapshot without 334 requests.
    extra = {}
    for typ in ("PM2.5", "PM10", "O3_8h"):
        try:
            d = fetch(api, "/api/map?type=" + urllib.parse.quote(typ))
            extra[typ] = {c["name"]: c.get("value") for c in d.get("cities", [])}
        except Exception as exc:  # keep page buildable even if one indicator fails
            print(f"[warn] pollutant {typ}: {exc}")
            extra[typ] = {}

    alerts = fetch(api, "/api/alerts")
    alerts_rows = alerts.get("rows") or []

    cities = []
    for c in aqi_cities:
        grade = c.get("grade") or "—"
        cities.append({
            "n": c["name"],
            "p": c.get("province") or "",
            "lng": c.get("lng"),
            "lat": c.get("lat"),
            "aqi": c.get("value"),
            "g": grade,
            "lv": GRADE_LEVEL.get(grade, c.get("level", 1)),
            "pm25": extra["PM2.5"].get(c["name"]),
            "pm10": extra["PM10"].get(c["name"]),
            "o3": extra["O3_8h"].get(c["name"]),
        })
    cities.sort(key=lambda x: (-(x["aqi"] or 0), x["n"]))

    bad_names = [c["n"] for c in cities if (c.get("aqi") or 0) > 100]
    bad_set = set(bad_names)

    provinces = []
    for p in m.get("provinces") or []:
        nm = p.get("name") or ""
        provinces.append({
            "n": nm,
            "s": short_province(nm),
            "r": PROVINCE_REGION.get(nm, "其他"),
            "v": p.get("value"),
            "c": p.get("cities"),
            "b": p.get("bad", 0),
        })
    provinces.sort(key=lambda x: (-(x["b"] or 0), x["n"]))

    # 12 calendar months of 2026 from the daily national timeline.
    timeline_year = fetch(api, "/api/timeline?type=AQI&days=420")
    tl_pm = fetch(api, "/api/timeline?type=PM2.5&days=420")
    by_month = defaultdict(list)
    for pt in timeline_year.get("points", []):
        if pt["d"].startswith("2026-"):
            by_month[pt["d"][:7]].append(pt)
    pm_month = defaultdict(list)
    for pt in tl_pm.get("points", []):
        if pt["d"].startswith("2026-"):
            pm_month[pt["d"][:7]].append(pt)
    months = [f"2026-{i:02d}" for i in range(1, 13)]
    monthly = {"months": [f"{i}月" for i in range(1, 13)], "aqi": [], "pm25": [], "good": []}
    for mo in months:
        pts = by_month.get(mo, [])
        pts_pm = pm_month.get(mo, [])
        if pts:
            monthly["aqi"].append(round(sum(p["mean"] for p in pts) / len(pts), 1))
            good = sum((p.get("cities") or 0) - (p.get("bad") or 0) for p in pts)
            tot = sum(p.get("cities") or 0 for p in pts)
            monthly["good"].append(round(good / tot * 100, 1) if tot else None)
        else:
            monthly["aqi"].append(None)
        if pts_pm:
            monthly["pm25"].append(round(sum(p["mean"] for p in pts_pm) / len(pts_pm), 1))
        else:
            monthly["pm25"].append(None)

    # 30-day national means (11-12 .. 12-11).
    tl30 = fetch(api, "/api/timeline?type=AQI&days=30")
    tl30p = fetch(api, "/api/timeline?type=PM2.5&days=30")
    tl = {
        "dates": [p["d"] for p in tl30.get("points", [])],
        "aqi": [p["mean"] for p in tl30.get("points", [])],
        "pm25": [p["mean"] for p in tl30p.get("points", [])],
        "bad": [p.get("bad", 0) for p in tl30.get("points", [])],
    }

    quality_raw = {}
    try:
        quality_raw = fetch(api, "/api/analysis/quality")
    except Exception as exc:
        print("[warn] quality:", exc)

    def pick_quality(q):
        out = {"source": "analysis/quality"}
        try:
            one = next(x for x in q.get("aqi_consistency", []) if x.get("scheme") == "1h")
            out["consistency"] = {"n": one["n_ok"], "total": one["n_compared"], "rate": one["rate"]}
        except Exception:
            pass
        try:
            interp = next(x for x in q.get("impute_rmse", []) if x.get("method") == "interp")
            prev = next(x for x in q.get("impute_rmse", []) if x.get("method") == "prev")
            out["impute"] = {"interp": interp["rmse"], "prev": prev["rmse"], "n": interp["n"]}
        except Exception:
            pass
        try:
            lgbm = next(x for x in q.get("predict", []) if x.get("model") == "lgbm")
            pers = next(x for x in q.get("predict", []) if x.get("model", "").startswith("persistence"))
            out["predict"] = {"lgbm": lgbm["rmse"], "persistence": pers["rmse"], "r2": lgbm.get("r2")}
        except Exception:
            pass
        for row in q.get("did", []):
            if row.get("项") == "DID 净效应":
                out["did"] = {"effect": row.get("值")}
            if row.get("项", "").startswith("Bootstrap"):
                out["didCI"] = row.get("值")
        return out

    quality = pick_quality(quality_raw)

    # Province boundaries for the overlay. Simplified + projected to the same world.
    geo_raw = fetch(api, "/api/geo/china", timeout=60)
    geo, total_pts, kept_pts = project_features(geo_raw)
    print(f"[geo] {len(geo)} provinces, {total_pts} -> {kept_pts} points")

    by_name = {c["n"]: c for c in cities}
    featured = []
    for nm in ("石河子", "北京", "汕尾"):
        c = by_name.get(nm)
        if not c:
            continue
        featured.append({
            "n": nm, "p": c["p"], "aqi": c["aqi"], "g": c["g"], "lv": c["lv"],
            "x": round(X0 + (c["lng"] - LON0) * PX, 2),
            "y": round(Y0 + (LAT0 - c["lat"]) * PX, 2),
        })

    # Rich detail (30-day AQI spark, true rank) for the cities the page talks about.
    details = {}
    detail_names = list(dict.fromkeys(["石河子", "昌吉州", "五家渠", "许昌", "菏泽", "北京", "汕尾"]))
    for nm in detail_names:
        try:
            d = fetch(api, "/api/city/" + urllib.parse.quote(nm) + "?type=AQI", timeout=20)
            sp = d.get("spark") or []
            details[nm] = {
                "rank": d.get("rank"),
                "spark": [round(float(p["v"]), 1) for p in sp],
                "dates": [p.get("d") for p in sp],
            }
        except Exception as exc:
            print(f"[warn] city detail {nm}: {exc}")

    payload = {
        "snapshot": date,
        "generated": time.strftime("%Y-%m-%d %H:%M"),
        "source": "quotsoft.net 公开镜像 · 城市空气质量日报（课程学习用途）",
        "plateCredit": "NASA Blue Marble: Next Generation · Oct 2004 · NASA Earth Observatory / Reto Stöckli · public domain",
        "national": national,
        "provinces": provinces,
        "cities": cities,
        "featured": featured,
        "details": details,
        "bad": bad_names,
        "alerts": alerts_rows,
        "monthly": monthly,
        "timeline": tl,
        "quality": quality,
        "geo": geo,
    }
    return payload


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8077")
    ap.add_argument("--offline", action="store_true", help="use web/src/data.snapshot.json instead of live API")
    args = ap.parse_args()

    t0 = time.time()
    if args.offline:
        payload = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        print("[offline] loaded snapshot", SNAPSHOT)
    else:
        payload = build_payload(args.api)
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    if not TEMPLATE.exists():
        print(f"[fatal] template missing: {TEMPLATE}")
        return 1
    template = TEMPLATE.read_text(encoding="utf-8")
    data_js = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    for marker in ("/*__LANXU_DATA__*/", "/*__LANXU_CSS__*/", "/*__LANXU_JS__*/"):
        if marker not in template:
            print(f"[fatal] template marker {marker} missing")
            return 1
    css = CSS_SRC.read_text(encoding="utf-8")
    js = JS_SRC.read_text(encoding="utf-8")
    if "</script" in js.lower():
        print("[fatal] JS source must not contain a literal closing script tag")
        return 1
    html = (template.replace("/*__LANXU_CSS__*/", css)
            .replace("/*__LANXU_JS__*/", js)
            .replace("/*__LANXU_DATA__*/", data_js))
    OUT.write_text(html, encoding="utf-8")
    print(f"[ok] wrote {OUT.relative_to(ROOT)} in {time.time() - t0:.1f}s — {len(html.encode('utf-8')) / 1024:.0f} KB, "
          f"cities={len(payload['cities'])}, provinces={len(payload['provinces'])}, geo={len(payload['geo'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
