"""解析层单测：日期陷阱、单日读取、AQI 反算。"""

from __future__ import annotations

import gzip
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from airq.aqi import consistency, iaqi  # noqa: E402
from airq.parse import read_day, ts_of  # noqa: E402

SAMPLE = ROOT / "data" / "sample"


def _sample_file(stem: str = "china_cities_20200601.csv") -> Path:
    for cand in (SAMPLE / stem, SAMPLE / f"{stem}.gz"):
        if cand.exists():
            return cand
    pytest.skip(f"缺少样本文件 {SAMPLE / stem}[.gz]")


def test_ts_of_accepts_int_and_str():
    # 核心回归：pd.to_datetime(20200123) 会被当成纳秒 -> 1970 年
    assert ts_of(20200123) == pd.Timestamp("2020-01-23")
    assert ts_of("20200123") == pd.Timestamp("2020-01-23")
    assert ts_of("2020-01-23") == pd.Timestamp("2020-01-23")
    assert ts_of(pd.Timestamp("2020-01-23 13:00")) == pd.Timestamp("2020-01-23")


def test_read_day_shape():
    d = read_day(_sample_file())
    assert len(d.long) > 0
    assert set(d.long.columns) >= {"date", "hour", "type", "city", "value"}
    assert d.meta["n_city"] > 300
    # 一天最多 24 小时 × 15 指标
    assert 0 < d.meta["n_rows"] <= 360


def test_read_day_no_negative_values():
    d = read_day(_sample_file())
    assert (d.long["value"].dropna() >= 0).all()


def test_iaqi_boundaries():
    # HJ 633—2012：PM2.5 24h，35 -> 50，75 -> 100
    assert iaqi("PM2.5_24h", 35) == pytest.approx(50, abs=1e-6)
    assert iaqi("PM2.5_24h", 75) == pytest.approx(100, abs=1e-6)
    # HJ 633—2012 CO：1 小时口径 10 mg/m³ -> 100；24 小时口径 4 mg/m³ -> 100
    assert iaqi("CO_1h", 10) == pytest.approx(100, abs=1e-6)
    assert iaqi("CO_1h", 5) == pytest.approx(50, abs=1e-6)
    assert iaqi("CO_24h", 4) == pytest.approx(100, abs=1e-6)


def test_consistency_on_real_day():
    """真实数据：源站 AQI 应与 1 小时口径高度自洽（样本日应 > 90%）。"""
    d = read_day(_sample_file())
    res = consistency(d.long, tol=10, scheme="1h")
    assert res["n_compared"] > 100
    assert res["rate"] > 0.9, f"1h 口径自洽率异常偏低: {res}"
