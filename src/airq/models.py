"""预测基线与评估。

两个模型，一个基线：
* persistence  预测值 = 当前值（lag1）—— 时间序列里最顽固的基线，必须打过它
* hgb          sklearn HistGradientBoostingRegressor（零额外依赖）
* lgbm         LightGBM（若已安装，通常略优且能给出增益重要性）

评估口径：按时间切分（前段训练、最近 test_days 测试），指标 RMSE / MAE / MAPE / R²，
并按"未来第几小时"分解，输出可直接进报告的误差衰减曲线。
"""

from __future__ import annotations

import importlib.util

import numpy as np
import pandas as pd

from .features import build_features, clean_xy, feature_columns, time_split


def has_lightgbm() -> bool:
    return importlib.util.find_spec("lightgbm") is not None


def metrics(y_true, y_pred) -> dict:
    t = np.asarray(y_true, dtype="float64")
    p = np.asarray(y_pred, dtype="float64")
    ok = np.isfinite(t) & np.isfinite(p)
    t, p = t[ok], p[ok]
    if t.size == 0:
        return {"n": 0}
    err = p - t
    ss_res = float(np.sum(err**2))
    ss_tot = float(np.sum((t - t.mean()) ** 2)) or np.nan
    return {
        "n": int(t.size),
        "rmse": float(np.sqrt(np.mean(err**2))),
        "mae": float(np.mean(np.abs(err))),
        "mape": float(np.mean(np.abs(err) / np.abs(t).clip(min=1.0))),
        "r2": float(1 - ss_res / ss_tot) if np.isfinite(ss_tot) else np.nan,
    }


def fit_model(X: pd.DataFrame, y: pd.Series, kind: str = "auto", seed: int = 42):
    if kind in ("auto", "lgbm") and has_lightgbm():
        import lightgbm as lgb

        model = lgb.LGBMRegressor(
            n_estimators=400, learning_rate=0.05, num_leaves=63,
            subsample=0.8, colsample_bytree=0.8, random_state=seed,
            n_jobs=-1, verbose=-1,
        )
        model.fit(X, y)
        model._kind = "lgbm"  # type: ignore[attr-defined]
        return model
    from sklearn.ensemble import HistGradientBoostingRegressor

    model = HistGradientBoostingRegressor(
        max_iter=300, learning_rate=0.06, max_leaf_nodes=31, random_state=seed,
        early_stopping=True, validation_fraction=0.1,
    )
    model.fit(X, y)
    model._kind = "hgb"  # type: ignore[attr-defined]
    return model


def importance(model, cols: list[str], top: int = 15) -> pd.DataFrame:
    if hasattr(model, "feature_importances_"):
        imp = model.feature_importances_
    elif hasattr(model, "feature_importances_"):
        imp = model.feature_importances_
    else:
        return pd.DataFrame(columns=["feature", "importance"])
    s = pd.Series(imp, index=cols).sort_values(ascending=False).head(top)
    return pd.DataFrame({"feature": s.index, "importance": s.to_numpy()})


def run_predict(
    mat: pd.DataFrame,
    cfg: dict,
    cities: list[str] | None = None,
    kind: str = "auto",
) -> dict:
    """完整流程：建特征 -> 切分 -> 训练 -> 评估 -> 与持续性基线对比。"""
    horizon = int(cfg.get("horizon_hours", 24))
    df = build_features(
        mat,
        lags=tuple(cfg.get("lags", (1, 2, 3, 6, 12, 24))),
        rolling=tuple(cfg.get("rolling", (3, 6, 24))),
        horizon=horizon,
        cities=cities,
    )
    test_days = int(cfg.get("test_days", 180))
    tr, te = time_split(df, test_days)
    Xtr, ytr, _ = clean_xy(df[tr])
    Xte, yte, meta_te = clean_xy(df[te])
    if len(Xtr) == 0 or len(Xte) == 0:
        raise ValueError("训练集或测试集为空，请检查时间窗口是否太短（至少需要 horizon + test_days + 若干天）")

    model = fit_model(Xtr, ytr, kind=kind, seed=int(cfg.get("seed", 42)))
    pred = model.predict(Xte)

    out = {
        "model": getattr(model, "_kind", kind),
        "n_train": int(len(Xtr)),
        "n_test": int(len(Xte)),
        "feature_cols": feature_columns(df),
        "metrics_model": metrics(yte, pred),
        "metrics_persistence": metrics(yte, Xte["lag1"]),
        "importance": importance(model, list(Xte.columns)),
        "predictions": meta_te.assign(
            y_true=yte.to_numpy(), y_pred=pred, y_persist=Xte["lag1"].to_numpy()
        ),
    }
    return out


def by_city(res: dict, top: int = 20) -> pd.DataFrame:
    p = res["predictions"]
    rows = []
    for city, g in p.groupby("city"):
        m = metrics(g["y_true"], g["y_pred"])
        b = metrics(g["y_true"], g["y_persist"])
        rows.append({"city": city, **{f"m_{k}": v for k, v in m.items()},
                     "base_rmse": b.get("rmse"), "skill": 1 - m.get("rmse", np.nan) / b.get("rmse", np.nan)})
    return pd.DataFrame(rows).sort_values("m_rmse", ascending=False).head(top)
