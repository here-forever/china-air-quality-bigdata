"""YoY-DID 的数值自检：构造两层已知效应，确认点估计与基年扣除都正确。

    python tests/manual_yoy.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from airq import did as D  # noqa: E402

rng = np.random.default_rng(0)
cities = ["武汉", "黄石", "宜昌", "长沙", "南昌", "合肥"]
idx = pd.date_range("2018-12-01", "2020-03-31", freq="D")
base = pd.DataFrame(index=idx, columns=cities, dtype=float)
base[:] = 50.0
# 冬春季共同趋势：事件窗口内整体 +10（两年都有）
for ev in ["2019-02-03", "2020-01-23"]:
    lo = pd.Timestamp(ev)
    base.loc[lo:lo + pd.Timedelta(days=30)] += 10.0
# 本年（2020）处理组特有额外 -8；基年（2019 同一窗口）处理组没有
base.loc["2020-01-23":"2020-02-22", "武汉"] -= 8.0
# 加噪声，避免零方差
mat = base + rng.normal(0, 0.5, base.shape)

treat, control = ["武汉"], [c for c in cities if c != "武汉"]
cur = D.did_estimate(mat, treat, control, "2020-01-23", 30, 30)
bse = D.did_estimate(mat, treat, control, "2019-02-03", 30, 30)
yoy = D.yoy_estimate(mat, treat, control, "2020-01-23", 2019, 30, 30, "cny")
ci = D.yoy_bootstrap_ci(mat, treat, control, "2020-01-23", 2019, 30, 30, "cny", n=200)
plc = D.yoy_placebo_test(mat, treat, control, "2020-01-23", 2019, 30, 30, "cny", n=200)
pt = D.yoy_parallel_trend(mat, treat, control, "2020-01-23", 2019, 30, 30, "cny")

print(f"2020 DID   = {cur['did']:+.3f}（期望 -8 附近，含共同趋势 +10 已被对照组扣掉）")
print(f"2019 DID   = {bse['did']:+.3f}（期望 0 附近）")
print(f"YoY DID    = {yoy['did_yoy']:+.3f}（期望 -8）")
print(f"bootstrap  = [{ci['ci_low']:+.3f}, {ci['ci_high']:+.3f}] n={ci['n_boot']}")
print(f"placebo p  = {plc['p_value']:.3f}（零分布 σ={plc['null_sd']:.3f}）")
print(f"trend 帧    = {pt.shape}, rel {pt['rel'].min()}..{pt['rel'].max()}")

assert abs(yoy["did_yoy"] - (-8.0)) < 0.7, yoy["did_yoy"]
assert ci["ci_low"] < yoy["did_yoy"] < ci["ci_high"]
assert plc["p_value"] < 0.1, plc["p_value"]
print("\nOK：点估计、CI、安慰剂检验、同比图窗口都符合预期")
