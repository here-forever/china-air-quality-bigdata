"""步骤 04：质量规则（异常值 / AQI 自洽性 / 僵死值 / 不可用城市-日）。

    python scripts/04_quality.py --start 2020-06-01 --end 2020-06-30
    python scripts/04_quality.py --start 2020-06-01 --end 2020-06-30 --no-stuck

输出（results/tables/）：
    quality_by_year.csv        逐年覆盖与可用率
    quality_unusable.csv       标为不可用的城市-日
    quality_outliers.csv       越界/离群值
    quality_aqi_check.csv      两种口径的 AQI 自洽率
    quality_stuck.csv          连续相同读数片段
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from airq import quality as Q  # noqa: E402
from airq.config import load_settings, resolve_date_range  # noqa: E402
from airq.parse import read_long  # noqa: E402


def main() -> int:
    st = load_settings()
    ap = argparse.ArgumentParser(description="质量规则")
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--stuck-type", default="PM2.5")
    ap.add_argument("--no-stuck", action="store_true")
    args = ap.parse_args()

    s, e = resolve_date_range(args.start, args.end, st)
    long = read_long(st.paths.parquet_dir, s, e)
    print(f"[quality] {s.date()} ~ {e.date()}：长表 {len(long):,} 行，"
          f"{long.city.nunique()} 城 × {long.type.nunique()} 指标")

    cov = pd.read_csv(st.paths.coverage, dtype={"date": "int32"})
    cov = cov[(cov.date >= int(s.strftime("%Y%m%d"))) & (cov.date <= int(e.strftime("%Y%m%d")))]

    T = st.paths.tables_dir
    by_year = Q.coverage_by_year(cov, st.quality.get("min_valid_ratio", 0.75))
    by_year.to_csv(T / "quality_by_year.csv", index=False, encoding="utf-8-sig")

    bad = Q.unusable_city_days(cov, st.quality.get("min_valid_ratio", 0.75))
    bad.to_csv(T / "quality_unusable.csv", index=False, encoding="utf-8-sig")

    out = Q.outlier_scan(long, st.quality.get("physical_bounds", {}),
                         sigma=st.quality.get("max_outlier_sigma", 6.0),
                         rel_min=st.quality.get("min_relative_deviation", 0.25))
    out.to_csv(T / "quality_outliers.csv", index=False, encoding="utf-8-sig")

    r1 = Q.aqi_selfcheck(long, "1h")
    r24 = Q.aqi_selfcheck(long, "24h")
    pd.DataFrame([
        {"scheme": r["scheme"], "n_compared": r["n_compared"], "n_ok": r["n_ok"], "rate": r["rate"]}
        for r in (r1, r24)
    ]).to_csv(T / "quality_aqi_check.csv", index=False, encoding="utf-8-sig")

    stuck = pd.DataFrame()
    if not args.no_stuck:
        stuck = Q.stuck_runs(long, args.stuck_type, min_len=12)
        stuck.to_csv(T / "quality_stuck.csv", index=False, encoding="utf-8-sig")

    print("\n---- 汇总 ----")
    print(f"城市-日不可用（有效率<{st.quality.get('min_valid_ratio', 0.75)}）："
          f"{len(bad):,} / {len(cov):,}（{len(bad)/max(len(cov),1):.2%}）")
    print(f"异常值命中：{len(out):,} 个", end="")
    if len(out):
        print("，按指标：", out["type"].value_counts().head(5).to_dict())
    else:
        print()
    print(f"AQI 自洽率（1h 口径）：{r1['rate']:.2%}（比较 {r1['n_compared']:,} 个城市-小时）")
    print(f"AQI 自洽率（24h 口径）：{r24['rate']:.2%}")
    print(f"AQI 决定项占比：{r1['share_of_max']}")
    if len(stuck):
        print(f"僵死片段（{args.stuck_type} 连续≥12h 读数不变）：{len(stuck):,} 段，涉及 {stuck.city.nunique()} 个城市")
    print(f"\n结果已写入 {T}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
