"""步骤 05：缺测插补基线对比（掩蔽评估）。

    python scripts/05_impute.py --start 2019-10-01 --end 2020-03-31 --type PM2.5 --cities 60

输出：results/tables/impute_benchmark.csv、impute_by_city.csv，以及 RMSE 对比图。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from airq import impute as I  # noqa: E402
from airq import viz  # noqa: E402
from airq.config import load_settings, resolve_date_range  # noqa: E402
from airq.parse import read_long  # noqa: E402


def pick_cities(mat: pd.DataFrame, n: int) -> list[str]:
    """按观测完整度取前 n 个城市，避免把全网都缺的西部小城混进评估。"""
    if n <= 0 or n >= mat.shape[1]:
        return list(mat.columns)
    return mat.notna().mean().sort_values(ascending=False).head(n).index.tolist()


def main() -> int:
    st = load_settings()
    ap = argparse.ArgumentParser(description="插补基线对比")
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--type", default="PM2.5")
    ap.add_argument("--cities", type=int, default=60, help="使用观测最完整的 N 个城市（0=全部）")
    ap.add_argument("--ratio", type=float, default=None, help="掩蔽比例，默认取配置")
    args = ap.parse_args()

    s, e = resolve_date_range(args.start, args.end, st)
    long = read_long(st.paths.parquet_dir, s, e, columns=["date", "hour", "type", "city", "value"])
    long = long[long["type"] == args.type]
    mat = I.to_matrix(long.assign(type=args.type), args.type)
    cities = pick_cities(mat, args.cities)
    mat = mat[cities]
    ratio = args.ratio or st.impute.get("holdout_ratio", 0.1)
    print(f"[impute] {s.date()}~{e.date()} 指标 {args.type}：矩阵 {mat.shape[0]} 小时 × {mat.shape[1]} 城，"
          f"观测率 {mat.notna().mean().mean():.2%}，掩蔽 {ratio:.0%}")

    summ, per_city = I.benchmark(
        long.assign(type=args.type), args.type, ratio=ratio, seed=int(st.impute.get("seed", 42))
    )
    summ.to_csv(st.paths.tables_dir / "impute_benchmark.csv", encoding="utf-8-sig")
    per_city.to_csv(st.paths.tables_dir / "impute_by_city.csv", index=False, encoding="utf-8-sig")

    print("\n插补效果（掩蔽位置上的误差）：")
    print(summ.to_string())
    best = summ["rmse"].idxmin()
    print(f"\n最佳方法：{best}（RMSE {summ.loc[best, 'rmse']:.2f}）")

    viz.save(
        viz.bar(summ.index.tolist(), summ["rmse"].to_numpy(), f"{args.type} 插补 RMSE 对比（越低越好）", "RMSE"),
        st.paths.figures_dir / "fig_impute_rmse.png",
    )

    # 逐城市差距：谁最难插补
    pv = per_city.pivot_table(index="city", columns="method", values="mae").dropna()
    if len(pv):
        pv["difficulty"] = pv.mean(axis=1)
        pv.sort_values("difficulty", ascending=False).to_csv(
            st.paths.tables_dir / "impute_hard_cities.csv", encoding="utf-8-sig"
        )
        print(f"最难插补的城市 Top5：{pv.sort_values('difficulty', ascending=False).index[:5].tolist()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
