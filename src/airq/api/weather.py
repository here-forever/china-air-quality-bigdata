"""实时天气：Open-Meteo（免费、无需 key），15 分钟缓存。

大屏右侧"温湿度"用实时值，取不到就返回 None，前端显示"暂缺"，绝不编数。
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

from airq.api import geo

_URL = "https://api.open-meteo.com/v1/forecast"
_TTL = 15 * 60
_cache: dict[str, tuple[float, dict | None]] = {}

_CODES = {
    0: "晴", 1: "大致晴朗", 2: "多云", 3: "阴",
    45: "雾", 48: "雾凇",
    51: "小毛毛雨", 53: "毛毛雨", 55: "大毛毛雨",
    56: "冻毛毛雨", 57: "冻毛毛雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "冻雨", 67: "冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "米雪",
    80: "阵雨", 81: "强阵雨", 82: "暴雨",
    85: "阵雪", 86: "强阵雪",
    95: "雷阵雨", 96: "雷阵雨伴冰雹", 99: "强雷暴伴冰雹",
}


def _fetch(lat: float, lon: float) -> dict | None:
    query = urllib.parse.urlencode({
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
        "timezone": "Asia/Shanghai",
    })
    try:
        req = urllib.request.Request(f"{_URL}?{query}", headers={"User-Agent": "airq-course-project"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:  # noqa: BLE001 - 网络不可用时静默降级
        return None
    cur = data.get("current") or {}
    if "temperature_2m" not in cur:
        return None
    return {
        "temp": cur.get("temperature_2m"),
        "humidity": cur.get("relative_humidity_2m"),
        "code": cur.get("weather_code"),
        "text": _CODES.get(cur.get("weather_code"), "—"),
        "wind": cur.get("wind_speed_10m"),
        "time": cur.get("time"),
    }


def current(city: str) -> dict | None:
    spot = geo.locate(city)
    if not spot:
        return None
    key = f"{spot['lat']:.2f},{spot['lng']:.2f}"
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < _TTL:
        return hit[1]
    payload = _fetch(spot["lat"], spot["lng"])
    _cache[key] = (now, payload)
    return payload
