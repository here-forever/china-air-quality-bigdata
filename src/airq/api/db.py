"""duckdb 连接与元信息缓存。

每个请求开一个只读连接：duckdb 2.x 支持同进程多 reader 打开同一文件，
开销约 1 ms，比维护连接池 + 线程锁简单可靠。
"""

from __future__ import annotations

import functools
from pathlib import Path

import duckdb

from airq.config import load_settings


def db_path() -> Path:
    return Path(load_settings().paths.parquet_dir).parent / "airq.duckdb"


def connect() -> duckdb.DuckDBPyConnection:
    path = db_path()
    if not path.exists():
        raise RuntimeError(
            f"缺少数据库 {path}，先运行 `python scripts/10_load_db.py`"
        )
    con = duckdb.connect(str(path), read_only=True)
    con.execute("SET threads=4;")
    return con


def get_db():
    """FastAPI 依赖：yield 一个只读连接，请求结束关闭。"""
    con = connect()
    try:
        yield con
    finally:
        con.close()


@functools.lru_cache(maxsize=1)
def meta() -> dict:
    """数据窗口、城市/指标清单——启动后不变，进程内缓存。"""
    con = connect()
    try:
        row = con.execute(
            "SELECT min(d), max(d), count(*) FROM obs"
        ).fetchone()
        cities = [r[0] for r in con.execute(
            "SELECT DISTINCT city FROM daily ORDER BY city"
        ).fetchall()]
        types = [r[0] for r in con.execute(
            "SELECT DISTINCT type FROM daily ORDER BY type"
        ).fetchall()]
        years = [r[0] for r in con.execute(
            "SELECT DISTINCT year FROM daily ORDER BY year"
        ).fetchall()]
        n_daily = con.execute("SELECT count(*) FROM daily").fetchone()[0]
        try:
            n_days = con.execute("SELECT count(DISTINCT date) FROM coverage").fetchone()[0]
        except Exception:  # noqa: BLE001 - 测试库可能没有 coverage 表
            n_days = 0
    finally:
        con.close()
    return {
        "date_min": row[0].isoformat(),
        "date_max": row[1].isoformat(),
        "days": (row[1] - row[0]).days + 1,
        "observed_days": int(n_days),
        "obs_rows": int(row[2]),
        "daily_rows": int(n_daily),
        "cities": cities,
        "types": types,
        "years": [int(y) for y in years],
    }
