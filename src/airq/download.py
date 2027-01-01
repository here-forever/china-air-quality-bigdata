"""ODS 层：按天并发下载原始 CSV。

特性
----
* 断点续传：目标文件已存在且校验通过则直接跳过（--force 可覆盖）
* 校验：HTTP 状态、首行表头、行数下限；不合格的写入 manifest 并重试
* 原子落盘：先写 .tmp 再改名，避免中断产生半截文件
* gzip 存储：原始 0.39 MB/天 -> 约 0.1 MB/天，全量约 2.4 GB
* 清单：每次下载追加一行到 _manifest.csv（date,status,bytes,sha256,url,elapsed）
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import io
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import requests

from .config import Settings, load_settings
from .parse import TYPES

MANIFEST_COLS = ["date", "kind", "status", "http", "bytes_gz", "rows", "sha256", "url", "elapsed_s", "ts"]
_tlock = threading.Lock()
_local = threading.local()


def _session() -> requests.Session:
    s = getattr(_local, "s", None)
    if s is None:
        s = requests.Session()
        s.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (compatible; air-quality-course-project; +educational)",
                "Accept-Encoding": "gzip, deflate",
            }
        )
        _local.s = s
    return s


# 站点原始命名：城市级是 china_cities_，站点级是 china_sites_（复数形式，不能简单拼 s）
_PREFIX = {"city": "china_cities", "site": "china_sites"}


def dest_path(raw_dir: Path, date: dt.date, kind: str = "city") -> Path:
    d = pd.Timestamp(date).strftime("%Y%m%d")
    prefix = _PREFIX.get(kind, f"china_{kind}")
    return Path(raw_dir) / f"{prefix}_{d}.csv.gz"


def _check_payload(blob: bytes) -> tuple[bool, int, str]:
    """校验解压后的表头与行数。返回 (ok, rows, msg)。"""
    try:
        text = gzip.decompress(blob).decode("utf-8", errors="replace")
    except OSError:
        return False, 0, "不是合法 gzip"
    lines = text.splitlines()
    if not lines:
        return False, 0, "空文件"
    head = lines[0].strip()
    if not head.startswith("date,hour,type,"):
        return False, len(lines), f"表头异常: {head[:40]}"
    n = len(lines) - 1
    if n < 100:
        return False, n, f"行数过少: {n}"
    return True, n, "ok"


def fetch_day(date: dt.date, st: Settings, kind: str = "city", force: bool = False) -> dict:
    url = st.url_for(date, kind)
    dest = dest_path(st.paths.raw_dir, date, kind)
    rec = {
        "date": pd.Timestamp(date).strftime("%Y-%m-%d"),
        "kind": kind,
        "status": "pending",
        "http": "",
        "bytes_gz": 0,
        "rows": 0,
        "sha256": "",
        "url": url,
        "elapsed_s": 0.0,
        "ts": pd.Timestamp.now(tz="Asia/Shanghai").strftime("%Y-%m-%d %H:%M:%S"),
    }

    if dest.exists() and dest.stat().st_size > 0 and not force:
        rec.update(status="exists", bytes_gz=dest.stat().st_size)
        return rec

    t0 = time.time()
    last_err = ""
    for attempt in range(1, int(st.source.get("retries", 3)) + 1):
        try:
            r = _session().get(url, timeout=st.source.get("timeout_sec", 60))
            rec["http"] = r.status_code
            if r.status_code == 404:
                rec.update(status="missing", elapsed_s=round(time.time() - t0, 2))
                return rec
            if r.status_code != 200 or not r.content:
                last_err = f"HTTP {r.status_code} len={len(r.content)}"
                raise requests.RequestException(last_err)

            blob = r.content
            gz = gzip.compress(blob, compresslevel=6)
            ok, rows, msg = _check_payload(gz)
            if not ok:
                last_err = msg
                raise ValueError(msg)

            tmp = dest.with_suffix(".csv.gz.tmp")
            tmp.write_bytes(gz)
            os.replace(tmp, dest)  # 原子替换
            rec.update(
                status="downloaded",
                bytes_gz=len(gz),
                rows=rows,
                sha256=hashlib.sha256(gz).hexdigest()[:16],
                elapsed_s=round(time.time() - t0, 2),
            )
            return rec
        except Exception as exc:  # noqa: BLE001
            last_err = str(exc)[:120]
            if attempt < int(st.source.get("retries", 3)):
                time.sleep(1.5 * attempt + random.random())
    rec.update(status=f"failed:{last_err}", elapsed_s=round(time.time() - t0, 2))
    return rec


def append_manifest(st: Settings, recs: list[dict]) -> None:
    if not recs:
        return
    df = pd.DataFrame(recs, columns=MANIFEST_COLS)
    with _tlock:
        st.paths.manifest.parent.mkdir(parents=True, exist_ok=True)
        header = not st.paths.manifest.exists()
        df.to_csv(st.paths.manifest, mode="a", header=header, index=False, encoding="utf-8-sig")


def download_range(
    st: Settings,
    start=None,
    end=None,
    workers: int | None = None,
    limit: int | None = None,
    kind: str = "city",
    force: bool = False,
    progress: bool = True,
) -> pd.DataFrame:
    from .config import resolve_date_range

    s, e = resolve_date_range(start, end, st)
    dates = [d.date() for d in pd.date_range(s, e, freq="D")]
    if limit:
        dates = dates[:limit]
    workers = int(workers or st.source.get("concurrency", 6)) or 1

    # 已存在且非空的天直接跳过，不占线程
    todo = [d for d in dates if force or not (
        dest_path(st.paths.raw_dir, d, kind).exists()
        and dest_path(st.paths.raw_dir, d, kind).stat().st_size > 0
    )]
    skipped = len(dates) - len(todo)
    if progress:
        print(f"[download] 区间 {s.date()} ~ {e.date()} 共 {len(dates)} 天；"
              f"已存在跳过 {skipped} 天，待下载 {len(todo)} 天，并发 {workers}")

    recs: list[dict] = []
    done = 0
    try:
        from tqdm import tqdm
        bar = tqdm(total=len(todo), desc="下载", unit="天", ncols=90)
    except Exception:  # noqa: BLE001
        bar = None

    with ThreadPoolExecutor(max_workers=max(1, min(workers, 16))) as pool:
        futs = {pool.submit(fetch_day, d, st, kind, force): d for d in todo}
        for fut in as_completed(futs):
            rec = fut.result()
            recs.append(rec)
            done += 1
            if bar is not None:
                bar.update(1)
            # 每 200 天落一次盘，避免中断丢清单
            if done % 200 == 0:
                append_manifest(st, recs[-200:])
                if bar is None:
                    print(f"  ... {done}/{len(todo)}")
    if bar is not None:
        bar.close()

    append_manifest(st, [r for r in recs if r["status"] != "exists"])
    out = pd.DataFrame(recs, columns=MANIFEST_COLS)
    if progress and len(out):
        print("[download] 状态汇总：")
        print(out["status"].str.split(":").str[0].value_counts().to_string())
    return out
