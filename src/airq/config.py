"""配置加载与路径解析。

用法
----
>>> from airq.config import load_settings, resolve_date_range
>>> st = load_settings()
>>> st.paths.raw_dir
PosixPath('D:/.../data/raw')
>>> resolve_date_range("2014-05-13", None)[0]
Timestamp('2014-05-13 00:00:00')

环境变量
--------
AIRQ_ROOT   项目根目录（默认由本文件位置推断，便于换机复现）
AIRQ_CONFIG 指定 settings.yaml 路径
"""

from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

# ---------------------------------------------------------------- 路径

def project_root() -> Path:
    env = os.environ.get("AIRQ_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    # src/airq/config.py -> parents[0]=airq [1]=src [2]=项目根
    return Path(__file__).resolve().parents[2]


P = project_root()
TAIL = "Asia/Shanghai"


def _as_path(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else (P / p)


@dataclass(frozen=True)
class Paths:
    root: Path = P
    raw_dir: Path = P / "data/raw"
    parquet_dir: Path = P / "data/parquet"
    sample_dir: Path = P / "data/sample"
    results_dir: Path = P / "results"
    tables_dir: Path = P / "results/tables"
    figures_dir: Path = P / "results/figures"
    manifest: Path = P / "data/raw/_manifest.csv"
    coverage: Path = P / "data/raw/_coverage.csv"

    def ensure(self) -> "Paths":
        for d in (
            self.raw_dir, self.parquet_dir, self.sample_dir,
            self.results_dir, self.tables_dir, self.figures_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)
        return self


@dataclass
class Settings:
    raw: dict[str, Any] = field(default_factory=dict)
    paths: Paths = field(default_factory=Paths)

    # ---- 顶层快捷访问
    @property
    def source(self) -> dict[str, Any]:
        return self.raw.get("source", {})

    @property
    def quality(self) -> dict[str, Any]:
        return self.raw.get("quality", {})

    @property
    def impute(self) -> dict[str, Any]:
        return self.raw.get("impute", {})

    @property
    def predict(self) -> dict[str, Any]:
        return self.raw.get("predict", {})

    @property
    def did(self) -> dict[str, Any]:
        return self.raw.get("did", {})

    @property
    def seed(self) -> int:
        return int(self.raw.get("project", {}).get("seed", 42))

    def url_for(self, date: dt.date | str, kind: str = "city") -> str:
        tpl = self.source.get(f"{kind}_template", "china_{kind}s_{date}.csv")
        d = pd.Timestamp(date).strftime("%Y%m%d")
        return f"{self.source['base_url'].rstrip('/')}/{tpl.format(date=d)}"


def load_settings(path: str | Path | None = None) -> Settings:
    path = Path(path or os.environ.get("AIRQ_CONFIG") or (P / "config" / "settings.yaml"))
    if not path.exists():
        raise FileNotFoundError(f"找不到配置文件：{path}")
    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    pdict = raw.get("paths", {})
    paths = Paths(
        root=P,
        raw_dir=_as_path(pdict.get("raw", "data/raw")),
        parquet_dir=_as_path(pdict.get("parquet", "data/parquet")),
        sample_dir=_as_path(pdict.get("sample", "data/sample")),
        results_dir=_as_path(pdict.get("results", "results")),
        tables_dir=_as_path(pdict.get("results", "results")) / "tables",
        figures_dir=_as_path(pdict.get("results", "results")) / "figures",
        manifest=_as_path(pdict.get("manifest", "data/raw/_manifest.csv")),
        coverage=_as_path(pdict.get("coverage", "data/raw/_coverage.csv")),
    )
    st = Settings(raw=raw, paths=paths)
    st.paths.ensure()
    return st


# ---------------------------------------------------------------- 日期

def today_shanghai() -> dt.date:
    return pd.Timestamp.now(tz=TAIL).date()


def yesterday_shanghai() -> dt.date:
    return pd.Timestamp.now(tz=TAIL).date() - dt.timedelta(days=1)


def to_ts(x: str | dt.date | pd.Timestamp) -> pd.Timestamp:
    return pd.Timestamp(x).normalize()


def resolve_date_range(
    start: str | dt.date | None = None,
    end: str | dt.date | None = None,
    settings: Settings | None = None,
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """把配置里的默认值补全为 [start, end] 闭区间。"""
    st = settings or load_settings()
    s = start or st.source.get("start_date", "2014-05-13")
    e = end or st.source.get("end_date") or str(yesterday_shanghai())
    ts = to_ts(s)
    te = to_ts(e)
    if te < ts:
        raise ValueError(f"end({te.date()}) 早于 start({ts.date()})")
    return ts, te


def date_list(start: str | dt.date, end: str | dt.date) -> list[dt.date]:
    return [d.date() for d in pd.date_range(to_ts(start), to_ts(end), freq="D")]
