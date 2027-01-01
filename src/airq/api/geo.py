"""离线地理数据：全国省界、城市经纬度。

数据由 `scripts/13_build_geo.py` 生成，来源 DataV.GeoAtlas（仅课程展示用）。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
GEO_DIR = ROOT / "data" / "geo"


def _load(name: str) -> dict:
    path = GEO_DIR / name
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def china() -> dict:
    """省级面 FeatureCollection（坐标已简化到两位小数）。"""
    return _load("china.json")


@lru_cache(maxsize=1)
def provinces() -> dict:
    return _load("provinces.json")


@lru_cache(maxsize=1)
def cities() -> dict[str, dict]:
    """city -> {province, lng, lat}。"""
    return _load("city_geo.json")


def locate(city: str) -> dict | None:
    return cities().get(city)


def province_of(city: str) -> str | None:
    hit = cities().get(city)
    return hit["province"] if hit else None


def province_names() -> list[str]:
    return [name for name in provinces() if provinces()[name].get("cities")]
