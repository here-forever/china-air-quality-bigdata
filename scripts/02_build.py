"""步骤 02：原始 CSV -> 长表 parquet（DWD 层），同时产出覆盖度统计。

输出
----
data/parquet/long/year=YYYY/month=MM/data-YYYYMMDD.parquet
    列：date(int32) hour(int8) type(str) city(str) value(float32)，仅保留非空值
data/raw/_coverage.csv        每 城市-日：有效单元格数 / 应有单元格数
data/raw/_coverage_type.csv   每 指标-日：有效单元格数 / 应有单元格数
data/parquet/cities.parquet   城市字典：首末出现日期、天数、有效率

已存在的分区默认跳过，可断点续跑。

示例
----
    python scripts/02_build.py --start 2020-06-01 --end 2020-06-05
    python scripts/02_build.py --workers 4        # 多线程
    python scripts/02_build.py --force            # 重建
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from airq.config import load_settings, resolve_date_range  # noqa: E402
from airq.parse import DayData, partition_path, raw_file, read_day, write_day  # noqa: E402


def build_one(path: Path, st, force: bool) -> dict:
    d: DayData = read_day(path)
    date = d.meta["date"]
    p = partition_path(st.paths.parquet_dir, date)
    wrote = False
    if force or not p.exists():
        write_day(d, st.paths.parquet_dir)
        wrote = True

    n_city = d.meta["n_city"]
    cov_city = pd.DataFrame(
        {"date": date, "city": d.valid_by_city.index, "valid": d.valid_by_city.to_numpy()}
    ).assign(cells=d.meta["n_rows"])

    rows_by_type = d.meta["rows_by_type"]
    cov_type = pd.DataFrame(
        {
            "date": date,
            "type": d.valid_by_type.index,
            "valid": d.valid_by_type.to_numpy(),
            "cells": [rows_by_type.get(t, 0) * n_city for t in d.valid_by_type.index],
        }
    )
    return {"date": date, "meta": d.meta, "cov": cov_city, "cov_type": cov_type,
            "wrote": wrote, "rows": len(d.long)}


def upsert(path: Path, new: pd.DataFrame, keys: list[str]) -> int:
    if path.exists():
        old = pd.read_csv(path, dtype={"date": "int32"})
        keep = ~old.set_index(keys).index.isin(new.set_index(keys).index)
        merged = pd.concat([old[keep], new], ignore_index=True)
    else:
        merged = new
    merged = merged.drop_duplicates(subset=keys, keep="last").sort_values(keys)
    merged.to_csv(path, index=False, encoding="utf-8-sig")
    return len(merged)


def main() -> int:
    st = load_settings()
    ap = argparse.ArgumentParser(description="构建长表 parquet（宽表转长表）")
    ap.add_argument("--start", default=st.source.get("start_date"))
    ap.add_argument("--end", default=None)
    ap.add_argument("--workers", type=int, default=1, help="线程数（写盘会释放 GIL）")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    s, e = resolve_date_range(args.start, args.end, st)
    dates = [d.date() for d in pd.date_range(s, e, freq="D")]
    have_raw = [(d, raw_file(st.paths.raw_dir, d)) for d in dates]
    have_raw = [(d, f) for d, f in have_raw if f.exists() and f.stat().st_size > 0]
    if not have_raw:
        print(f"[build] {s.date()}~{e.date()} 没有原始文件，请先运行 scripts/01_download.py")
        return 1
    todo = [
        (d, f) for d, f in have_raw
        if args.force or not partition_path(st.paths.parquet_dir, d).exists()
    ]
    if args.limit:
        todo = todo[: args.limit]
    print(f"[build] 区间 {s.date()} ~ {e.date()}：原始 {len(have_raw)} 天，待构建 {len(todo)} 天，线程 {args.workers}")
    if not todo:
        print("[build] 全部已构建，无需处理（--force 可重建）")
        return 0

    t0 = time.time()
    covs, cov_types, metas, built, rows_total = [], [], [], 0, 0
    errors: list[tuple[str, str]] = []

    def _collect(r: dict) -> None:
        nonlocal built, rows_total, covs, cov_types, metas
        covs.append(r["cov"]); cov_types.append(r["cov_type"]); metas.append(r["meta"])
        built += int(r["wrote"]); rows_total += r["rows"]

    if args.workers > 1:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(build_one, f, st, args.force): f for _, f in todo}
            for i, fut in enumerate(as_completed(futs), 1):
                try:
                    _collect(fut.result())
                except Exception as exc:  # noqa: BLE001
                    errors.append((str(futs[fut].name), repr(exc)[:160]))
                if i % 100 == 0:
                    print(f"  ... {i}/{len(todo)} 天，累计长表 {rows_total:,} 行，{time.time()-t0:.0f}s")
    else:
        for i, (_, f) in enumerate(todo, 1):
            try:
                _collect(build_one(f, st, args.force))
            except Exception as exc:  # noqa: BLE001
                errors.append((f.name, repr(exc)[:160]))
            if i % 200 == 0:
                print(f"  ... {i}/{len(todo)} 天，累计长表 {rows_total:,} 行，{time.time()-t0:.0f}s")

    n1 = n2 = 0
    if covs:
        n1 = upsert(st.paths.coverage, pd.concat(covs, ignore_index=True), ["date", "city"])
        n2 = upsert(st.paths.coverage.with_name("_coverage_type.csv"),
                    pd.concat(cov_types, ignore_index=True), ["date", "type"])

        cv = pd.read_csv(st.paths.coverage, dtype={"date": "int32"})
        cities = (
            cv.groupby("city")
            .agg(first_date=("date", "min"), last_date=("date", "max"),
                 n_days=("date", "nunique"), valid_total=("valid", "sum"),
                 cells_total=("cells", "sum"))
            .reset_index()
        )
        cities["valid_ratio"] = (cities["valid_total"] / cities["cells_total"]).round(4)
        cities.to_parquet(st.paths.parquet_dir / "cities.parquet", index=False)

    took = time.time() - t0
    print(
        f"[build] 完成：新写分区 {built} 天，长表 {rows_total:,} 行，耗时 {took/60:.1f} 分钟"
        f"（{rows_total/max(took,1e-9):,.0f} 行/秒）；覆盖度累计 {n1} 城市-日 / {n2} 指标-日"
    )
    if errors:
        print(f"[warn] {len(errors)} 个文件失败：")
        for name, err in errors[:5]:
            print(f"  - {name}: {err}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
