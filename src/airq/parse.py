"""CSV 宽表 -> 长表。

原始文件形态（实测）：

    date,hour,type,北京,天津,石家庄,...
    20200601,0,AQI,32.0,50.0,59.0,...
    20200601,0,PM2.5,11.0,17.0,22.0,...

即 **行 = (date, hour, type)**，**列 = 城市**，单元格 = 浓度/AQI。
正常一天应有 24 × 15 = 360 行；早期数据会缺行（2014-05-13 缺 hour=16）。

本模块一次读取同时产出三样东西：
1. long DataFrame（city × hour × type × value），已剔除空值，供 DWD 层落 parquet；
2. 每个城市的有效值个数（用于覆盖度统计，避免二次读盘）；
3. meta 字典（行数、城市数、缺失单元格数、缺失的小时/指标）。
"""

from __future__ import annotations

import datetime as dt
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

# 15 个指标，顺序与源文件一致；前三列是键
TYPES: tuple[str, ...] = (
    "AQI",
    "PM2.5", "PM2.5_24h",
    "PM10", "PM10_24h",
    "SO2", "SO2_24h",
    "NO2", "NO2_24h",
    "O3", "O3_24h", "O3_8h", "O3_8h_24h",
    "CO", "CO_24h",
)
KEY_COLS: tuple[str, ...] = ("date", "hour", "type")
# AQI 是综合指数不是污染物；带 _24h / _8h 的是滑动平均口径
POLLUTANTS: tuple[str, ...] = ("PM2.5", "PM10", "SO2", "NO2", "O3", "CO")
HOURLY_BASE: tuple[str, ...] = ("PM2.5", "PM10", "SO2", "NO2", "O3", "CO", "AQI")

LONG_COLUMNS = ["date", "hour", "type", "city", "value"]


def ts_of(x) -> pd.Timestamp:
    """把 20200601 / '20200601' / date / Timestamp 统一成 Timestamp。"""
    if isinstance(x, (pd.Timestamp, dt.date, dt.datetime)):
        return pd.Timestamp(x).normalize()
    s = str(x).strip()
    if len(s) == 8 and s.isdigit():
        return pd.to_datetime(s, format="%Y%m%d")
    return pd.Timestamp(s).normalize()


@dataclass
class DayData:
    long: pd.DataFrame
    valid_by_city: pd.Series          # index=city, value=有效单元格数
    valid_by_type: pd.Series          # index=type, value=有效单元格数（全城合计）
    meta: dict


def _norm_date(col: pd.Series) -> pd.Series:
    """兼容 20200601 / '20200601' / '2020-06-01' 三种写法。"""
    if pd.api.types.is_numeric_dtype(col):
        return col.astype("int32")
    s = col.astype(str).str.strip()
    if s.str.len().eq(8).all():
        return pd.to_numeric(s, errors="coerce").astype("Int32")
    return pd.to_datetime(s, errors="coerce").dt.strftime("%Y%m%d").astype("Int32")


def read_day(path: str | Path, *, drop_null: bool = True) -> DayData:
    """读取单日原始 CSV，返回长表 + 城市覆盖 + 元数据。"""
    path = Path(path)
    wide = pd.read_csv(path, encoding="utf-8", dtype=str)
    wide.columns = [str(c).strip() for c in wide.columns]

    missing_keys = [c for c in KEY_COLS if c not in wide.columns]
    if missing_keys:
        raise ValueError(f"{path.name} 缺少关键列 {missing_keys}，实际列：{list(wide.columns[:6])}")

    city_cols = [c for c in wide.columns if c not in KEY_COLS]
    if not city_cols:
        raise ValueError(f"{path.name} 没有城市列")

    wide["date"] = _norm_date(wide["date"])
    wide["hour"] = pd.to_numeric(wide["hour"], errors="coerce").astype("Int8")
    wide["type"] = wide["type"].astype(str).str.strip()

    # 数值转换：非数字（空串、'-' 等）一律视为缺失
    vals = wide[city_cols].apply(pd.to_numeric, errors="coerce").astype("float32")

    dup = wide.duplicated(subset=list(KEY_COLS)).sum()
    if dup:
        warnings.warn(f"{path.name}: 键重复 {dup} 行，保留首行", RuntimeWarning, stacklevel=2)
        keep = ~wide.duplicated(subset=list(KEY_COLS))
        wide, vals = wide[keep].reset_index(drop=True), vals[keep].reset_index(drop=True)

    notnull = vals.notna()
    valid_by_city = notnull.sum().rename("valid_cells")
    valid_by_type = (
        notnull.groupby(wide["type"].to_numpy(), sort=False).sum().sum(axis=1).rename("valid_cells")
    )

    hours_present = sorted(wide["hour"].dropna().unique().tolist())
    types_present = wide["type"].dropna().unique().tolist()
    rows_by_type = wide["type"].value_counts().to_dict()
    meta = {
        "date": int(wide["date"].iloc[0]) if len(wide) else None,
        "file": path.name,
        "n_rows": int(len(wide)),
        "n_city": len(city_cols),
        "n_hours": len(hours_present),
        "n_types": len(types_present),
        "cells": int(len(wide) * len(city_cols)),
        "nulls": int(vals.isna().sum().sum()),
        "dup_rows": int(dup),
        "missing_hours": ",".join(str(h) for h in range(24) if h not in hours_present),
        "missing_types": ",".join(t for t in TYPES if t not in types_present),
        "unknown_types": ",".join(t for t in types_present if t not in TYPES),
        "rows_by_type": rows_by_type,
    }

    # melt：比重建索引快，且内存可控（单日 ~13.5 万行）
    long = wide.melt(
        id_vars=list(KEY_COLS), value_vars=city_cols, var_name="city", value_name="value"
    )
    long["value"] = long["value"].astype("float32")
    if drop_null:
        long = long.dropna(subset=["value"])
    long = long[LONG_COLUMNS].sort_values(["date", "hour", "type", "city"], ignore_index=True)
    long["hour"] = long["hour"].astype("int8")

    return DayData(
        long=long, valid_by_city=valid_by_city, valid_by_type=valid_by_type, meta=meta
    )


# ---------------------------------------------------------------- 批量遍历

def raw_file(raw_dir: str | Path, date: dt.date | str) -> Path:
    """原始文件名：china_cities_YYYYMMDD.csv(.gz)。支持两种后缀。"""
    d = ts_of(date).strftime("%Y%m%d")
    base = Path(raw_dir) / f"china_cities_{d}"
    for suffix in (".csv.gz", ".csv"):
        if Path(str(base) + suffix).exists():
            return Path(str(base) + suffix)
    return Path(str(base) + ".csv.gz")


def iter_days(raw_dir: str | Path, start, end):
    """按天产出已存在的原始文件路径（缺的自动跳过）。"""
    for d in pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq="D"):
        f = raw_file(raw_dir, d)
        if f.exists() and f.stat().st_size > 0:
            yield f


def partition_path(parquet_dir: str | Path, date: dt.date | str) -> Path:
    d = ts_of(date)
    return Path(parquet_dir) / "long" / f"year={d.year}" / f"month={d.month:02d}" / f"data-{d:%Y%m%d}.parquet"


def write_day(day: DayData, parquet_dir: str | Path) -> Path:
    p = partition_path(parquet_dir, day.meta["date"] if day.meta["date"] else day.long["date"].iloc[0])
    p.parent.mkdir(parents=True, exist_ok=True)
    day.long.to_parquet(p, engine="pyarrow", compression="zstd", index=False)
    return p


def read_long(parquet_dir: str | Path, start, end, columns: list[str] | None = None) -> pd.DataFrame:
    """读取 [start, end] 的长表。注意全量约 6 亿行，务必限定时间窗。"""
    s, e = pd.Timestamp(start), pd.Timestamp(end)
    files = []
    for d in pd.date_range(s, e, freq="D"):
        p = partition_path(parquet_dir, d)
        if p.exists():
            files.append(p)
    if not files:
        raise FileNotFoundError(f"{s.date()}~{e.date()} 之间没有 parquet 分区，请先运行 02_build")
    frames = [pd.read_parquet(f, columns=columns) for f in files]
    out = pd.concat(frames, ignore_index=True)
    if "date" in out.columns:
        # 分区里 date 可能是 YYYYMMDD 整数或字符串，统一成 Timestamp（避免被当成纳秒）
        # 注意用向量化转换：几千万行上逐个 map(ts_of) 会慢到分钟级
        if not pd.api.types.is_datetime64_any_dtype(out["date"]):
            out["date"] = pd.to_datetime(
                out["date"].astype("string").str.strip(), format="%Y%m%d"
            )
    return out


def read_wide_day(parquet_dir: str | Path, date, type_keep: str = "PM2.5") -> pd.DataFrame:
    """把某天的长表还原成 城市×小时 矩阵（分析常用视图）。"""
    df = read_long(parquet_dir, date, date)
    df = df[df["type"] == type_keep]
    return df.pivot_table(index="city", columns="hour", values="value", aggfunc="mean")
