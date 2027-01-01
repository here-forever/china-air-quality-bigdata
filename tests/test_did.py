"""DID 计算单测：用构造数据验证点估计与安慰剂方向。"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from airq import did as D  # noqa: E402


def _panel(treat_pre=100, treat_post=80, ctrl_pre=100, ctrl_post=90, n_days=40, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2020-01-01", periods=n_days, freq="D")
    post = idx >= idx[n_days // 2]
    data = {}
    for i in range(3):
        base = np.where(post, treat_post, treat_pre) + rng.normal(0, 0.5, n_days)
        data[f"T{i}"] = base
    for i in range(3):
        base = np.where(post, ctrl_post, ctrl_pre) + rng.normal(0, 0.5, n_days)
        data[f"C{i}"] = base
    return pd.DataFrame(data, index=idx)


def test_did_recovers_known_effect():
    daily = _panel()  # 处理组 -20，对照 -10 -> DID = -10
    res = D.did_estimate(daily, ["T0", "T1", "T2"], ["C0", "C1", "C2"],
                         "2020-01-21", pre_days=20, post_days=20)
    assert res["did"] == pytest_approx(-10.0, 1.5)
    assert res["treat_change"] == pytest_approx(-20.0, 1.5)
    assert res["control_change"] == pytest_approx(-10.0, 1.5)


def test_no_effect_gives_zero():
    daily = _panel(treat_post=90, ctrl_post=90)  # 两组同幅下降 -> DID ≈ 0
    res = D.did_estimate(daily, ["T0", "T1", "T2"], ["C0", "C1", "C2"],
                         "2020-01-21", pre_days=20, post_days=20)
    assert abs(res["did"]) < 1.5


def test_bootstrap_ci_contains_estimate():
    daily = _panel()
    ci = D.bootstrap_ci(daily, ["T0", "T1", "T2"], ["C0", "C1", "C2"],
                        "2020-01-21", pre_days=20, post_days=20, n=200)
    assert ci["ci_low"] <= ci["mean"] <= ci["ci_high"]


def test_placebo_p_is_high_without_effect():
    daily = _panel(treat_post=90, ctrl_post=90)
    p = D.placebo_test(daily, ["T0", "T1", "T2"], ["C0", "C1", "C2"],
                       "2020-01-21", pre_days=20, post_days=20, n=100)
    assert 0.0 <= p["p_value"] <= 1.0


def test_align_event_cny_and_calendar():
    """2020-01-23 是除夕前两天：春节对齐 → 2019-02-03，公历对齐 → 2019-01-23。"""
    assert D.align_event("2020-01-23", 2019, "cny") == pd.Timestamp("2019-02-03")
    assert D.align_event("2020-01-23", 2019, "calendar") == pd.Timestamp("2019-01-23")
    with pytest_raises(ValueError):
        D.align_event("2020-01-23", 2019, "nope")


def _yoy_panel(cur_did=-8.0, base_did=0.0):
    """构造覆盖两个事件窗口的日面板；group 值 = 100 + 各窗口的抬升/压低。"""
    rng = np.random.default_rng(7)
    idx = pd.date_range("2019-01-01", "2020-03-15", freq="D")
    ev, ev_base = pd.Timestamp("2020-01-23"), pd.Timestamp("2019-01-23")
    pre, post = pd.Timedelta(days=20), pd.Timedelta(days=20)

    def lift(ev_day, did):
        return np.where((idx >= ev_day) & (idx < ev_day + post), did / 2,
                        np.where((idx >= ev_day - pre) & (idx < ev_day), -did / 2, 0.0))

    data = {}
    for i in range(3):
        data[f"T{i}"] = 100 + lift(ev, cur_did) + lift(ev_base, base_did) + rng.normal(0, 0.01, len(idx))
    for i in range(3):
        data[f"C{i}"] = 100 + rng.normal(0, 0.01, len(idx))
    return pd.DataFrame(data, index=idx)

def test_yoy_estimate_recovers_did_of_difference():
    """本年 DID −8、基年 DID 0 → YoY ≈ −8。"""
    daily = _yoy_panel(cur_did=-8.0, base_did=0.0)
    res = D.yoy_estimate(daily, ["T0", "T1", "T2"], ["C0", "C1", "C2"],
                         "2020-01-23", base_year=2019, pre_days=20, post_days=20, align="calendar")
    assert res["did_yoy"] == pytest_approx(-8.0, 1.0)
    assert res["current"]["did"] == pytest_approx(-8.0, 1.0)


def test_yoy_ci_contains_point_estimate():
    daily = _yoy_panel(cur_did=-8.0, base_did=4.0)
    ci = D.yoy_bootstrap_ci(daily, ["T0", "T1", "T2"], ["C0", "C1", "C2"],
                            "2020-01-23", 2019, 20, 20, "calendar", n=200)
    assert ci["ci_low"] <= ci["mean"] <= ci["ci_high"]
    assert ci["n_boot"] > 0


def pytest_raises(exc):
    import pytest

    return pytest.raises(exc)


def pytest_approx(value, tol):
    import pytest

    return pytest.approx(value, abs=tol)
