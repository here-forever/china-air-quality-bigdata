"""步骤 07：预测基线（未来 N 小时 PM2.5）× 与持续性基线对比。

    python scripts/07_predict.py --start 2019-06-01 --end 2020-03-31 --cities 40

先跑通再看效果：数据窗口要大于 horizon + test_days，否则会报"测试集为空"。
输出：results/tables/predict_metrics.csv、predict_by_city.csv、predict_importance.csv、
      results/figures/fig_predict_scatter.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from airq import impute as I  # noqa: E402
from airq import models as M  # noqa: E402
from airq import viz  # noqa: E402
from airq.config import load_settings, resolve_date_range  # noqa: E402
from airq.parse import read_long  # noqa: E402


def main() -> int:
    st = load_settings()
    cfg = st.predict
    ap = argparse.ArgumentParser(description="预测基线")
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--type", default=cfg.get("target", "PM2.5"))
    ap.add_argument("--cities", type=int, default=40, help="使用观测最完整的 N 个城市（0=全部）")
    ap.add_argument("--kind", default="auto", choices=["auto", "lgbm", "hgb"])
    ap.add_argument("--test-days", type=int, default=int(cfg.get("test_days", 180)))
    args = ap.parse_args()

    s, e = resolve_date_range(args.start, args.end, st)
    long = read_long(st.paths.parquet_dir, s, e, columns=["date", "hour", "type", "city", "value"])
    long = long[long["type"] == args.type]
    mat = I.to_matrix(long.assign(type=args.type), args.type)
    if args.cities and args.cities < mat.shape[1]:
        keep = mat.notna().mean().sort_values(ascending=False).head(args.cities).index
        mat = mat[keep]
    print(f"[predict] 指标 {args.type}：{mat.shape[0]} 小时 × {mat.shape[1]} 城，"
          f"观测率 {mat.notna().mean().mean():.2%}，horizon={cfg.get('horizon_hours')}h，"
          f"test={args.test_days} 天")

    # 生产口径插补（只用过去信息），避免把未来值喂进特征
    mat = I.gap_fill_series(mat, max_gap_hours=int(st.impute.get("max_gap_hours", 72)))

    res = M.run_predict(mat, {**cfg, "test_days": args.test_days}, kind=args.kind)
    mm, mp = res["metrics_model"], res["metrics_persistence"]
    out = pd.DataFrame([
        {"model": res["model"], **mm},
        {"model": "persistence(lag1)", **mp},
    ])
    out.to_csv(st.paths.tables_dir / "predict_metrics.csv", index=False, encoding="utf-8-sig")
    res["importance"].to_csv(st.paths.tables_dir / "predict_importance.csv", index=False, encoding="utf-8-sig")
    bc = M.by_city(res)
    bc.to_csv(st.paths.tables_dir / "predict_by_city.csv", index=False, encoding="utf-8-sig")

    print("\n整体指标：")
    print(out.to_string(index=False))
    skill = 1 - mm["rmse"] / mp["rmse"]
    print(f"\n相对持续性基线的技能分数 skill = 1 - rmse/base = {skill:.3f}"
          f"（>0 说明模型确实学到了东西；≈0 说明特征不够）")
    print(f"特征数 {len(res['feature_cols'])}，训练样本 {res['n_train']:,}，测试样本 {res['n_test']:,}")
    if len(res["importance"]):
        print("\nTop 特征：")
        print(res["importance"].head(8).to_string(index=False))
    print("\n最难预测的城市 Top5（RMSE 降序）：")
    print(bc[["city", "m_rmse", "base_rmse", "skill"]].head(5).to_string(index=False))

    # 散点：预测 vs 真值（抽样 3000 点）
    p = res["predictions"].dropna(subset=["y_true", "y_pred"]).sample(
        n=min(3000, len(res["predictions"])), random_state=0
    )
    fig, ax = plt_scatter(p)
    viz.save(fig, st.paths.figures_dir / "fig_predict_scatter.png")
    return 0


def plt_scatter(p: pd.DataFrame):
    import matplotlib.pyplot as plt

    unit = r"$\mu g/m^3$"
    fig, ax = plt.subplots(figsize=(5.2, 5))
    ax.scatter(p["y_true"], p["y_pred"], s=6, alpha=0.35, color="#2E5A87", edgecolors="none")
    lo = min(p["y_true"].min(), p["y_pred"].min())
    hi = max(p["y_true"].max(), p["y_pred"].max())
    ax.plot([lo, hi], [lo, hi], color="#C0504D", linewidth=1, linestyle="--", label="y = x")
    ax.set_xlabel("实际 PM2.5 (" + unit + ")")
    ax.set_ylabel("预测 PM2.5 (" + unit + ")")
    ax.set_title("预测值 vs 实际值（测试集抽样）")
    ax.legend()
    ax.grid(alpha=0.3, linestyle=":")
    return fig, ax


if __name__ == "__main__":
    raise SystemExit(main())
