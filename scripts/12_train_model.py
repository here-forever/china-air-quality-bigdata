"""步骤 12：训练"未来 24 小时 PM2.5"模型并落盘，供 Web 后端在线推理。

    python scripts/12_train_model.py                          # 默认 2024-01-01 ~ 2025-12-31，260 城
    python scripts/12_train_model.py --cities 120 --test-days 30

与 07_predict.py 的区别：07 是"回测"（跑完就结束），本脚本把模型 + 特征列 + 指标
存到 results/models/pm25_h24.joblib，API 启动时加载一次，之后每个请求只做推理。

为什么窗口选近两年：全国浓度水平逐年下降，用 2014–2017 训练会让模型系统性偏高；
用最近两年能把 level shift 风险降到最低（报告里可以拿这个做"训练窗口敏感性"讨论）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from airq import models  # noqa: E402
from airq.config import load_settings  # noqa: E402
from airq.features import build_features, clean_xy, feature_columns, time_split  # noqa: E402


def load_hourly_matrix(con, start: str, end: str, cities: list[str], metric: str) -> pd.DataFrame:
    ph = ",".join("?" for _ in cities)
    df = con.execute(
        f"""
        SELECT d, hour, city, value FROM obs
        WHERE type = ? AND d >= ?::DATE AND d <= ?::DATE AND city IN ({ph})
        """,
        [metric, start, end, *cities],
    ).fetch_df()
    df["ts"] = pd.to_datetime(df["d"]) + pd.to_timedelta(df["hour"], unit="h")
    wide = df.pivot_table(index="ts", columns="city", values="value", aggfunc="mean")
    return wide.sort_index()


def pick_cities(con, metric: str, start: str, end: str, n: int) -> list[str]:
    rows = con.execute(
        """
        SELECT city, count(*) AS days FROM daily
        WHERE type = ? AND d >= ?::DATE AND d <= ?::DATE
        GROUP BY city ORDER BY days DESC, city LIMIT ?
        """,
        [metric, start, end, n],
    ).fetchall()
    return [r[0] for r in rows]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2024-01-01")
    ap.add_argument("--end", default="2025-12-31")
    ap.add_argument("--cities", type=int, default=260)
    ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--test-days", type=int, default=60)
    ap.add_argument("--metric", default="PM2.5")
    args = ap.parse_args()

    st = load_settings()
    db = Path(st.paths.parquet_dir).parent / "airq.duckdb"
    if not db.exists():
        print(f"[train] 缺少 {db}，先运行 scripts/10_load_db.py")
        return 1

    import duckdb

    t0 = time.time()
    con = duckdb.connect(str(db), read_only=True)
    con.execute("SET threads=8;")
    cities = pick_cities(con, args.metric, args.start, args.end, args.cities)
    print(f"[train] {len(cities)} 个城市，窗口 {args.start} ~ {args.end}")
    mat = load_hourly_matrix(con, args.start, args.end, cities, args.metric)
    con.close()
    print(f"[train] 小时矩阵 {mat.shape[0]:,} 行 × {mat.shape[1]} 城（{time.time() - t0:.0f}s）")

    df = build_features(mat, horizon=args.horizon, cities=cities)
    tr, te = time_split(df, args.test_days)
    Xtr, ytr, _ = clean_xy(df[tr])
    Xte, yte, meta_te = clean_xy(df[te])
    print(f"[train] 训练 {len(Xtr):,} 样本，测试 {len(Xte):,} 样本")

    model = models.fit_model(Xtr, ytr, kind="auto", seed=42)
    pred = model.predict(Xte)
    m_model = models.metrics(yte, pred)
    m_persist = models.metrics(yte, Xte["lag1"])
    skill = 1 - m_model["rmse"] / m_persist["rmse"]
    print(f"[train] 模型 {getattr(model, '_kind', '?')}: RMSE {m_model['rmse']:.2f} "
          f"vs 持续性 {m_persist['rmse']:.2f}，skill = {skill:.3f}，R² = {m_model['r2']:.3f}")
    print(f"[train] 训练耗时 {time.time() - t0:.0f}s")

    out_dir = Path(st.paths.results_dir) / "models"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{args.metric.lower()}_h{args.horizon}.joblib"
    joblib.dump(
        {
            "model": model,
            "feature_cols": feature_columns(df),
            "cities": cities,
            "metric": args.metric,
            "horizon": args.horizon,
            "window": [args.start, args.end],
            "metrics": {"model": m_model, "persistence": m_persist, "skill": skill},
            "trained_at": pd.Timestamp.now().isoformat(timespec="seconds"),
        },
        path,
        compress=3,
    )
    print(f"[train] 已保存 {path}（{path.stat().st_size / 1e6:.1f} MB）")
    (out_dir / "pm25_h24.json").write_text(
        json.dumps(
            {"rmse": m_model["rmse"], "persistence_rmse": m_persist["rmse"],
             "skill": skill, "r2": m_model["r2"], "n_train": int(len(Xtr)),
             "n_test": int(len(Xte)), "window": [args.start, args.end],
             "horizon": args.horizon, "metric": args.metric},
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
