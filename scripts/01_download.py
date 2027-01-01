"""步骤 01：下载原始空气质量 CSV（ODS 层）。

示例
----
全量下载（约 4,596 天 / 2.4 GB gz / 视网络 40~90 分钟）：
    python scripts/01_download.py

先跑通小样本（推荐首次执行）：
    python scripts/01_download.py --start 2020-06-01 --limit 5

增量拉取（每天定时跑一次即可）：
    python scripts/01_download.py --start 2026-12-01
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from airq.config import load_settings, resolve_date_range  # noqa: E402
from airq.download import download_range  # noqa: E402


def main() -> int:
    st = load_settings()
    ap = argparse.ArgumentParser(description="下载全国城市空气质量原始 CSV")
    ap.add_argument("--start", default=st.source.get("start_date"), help="起始日期 YYYY-MM-DD")
    ap.add_argument("--end", default=st.source.get("end_date"), help="结束日期，默认昨天")
    ap.add_argument("--workers", type=int, default=st.source.get("concurrency", 6))
    ap.add_argument("--limit", type=int, default=None, help="只下前 N 天（smoke test）")
    ap.add_argument("--kind", default="city", choices=["city", "site"], help="city=地级市，site=国控站点")
    ap.add_argument("--force", action="store_true", help="覆盖已存在文件")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不发请求")
    args = ap.parse_args()

    s, e = resolve_date_range(args.start, args.end, st)
    if args.dry_run:
        n = (e - s).days + 1
        n = min(n, args.limit or n)
        print(f"[dry-run] 计划下载 {n} 天：{s.date()} ~ {e.date()}；"
              f"URL 模板 {st.url_for(s, args.kind)}；目标目录 {st.paths.raw_dir}")
        return 0

    out = download_range(
        st, args.start, args.end, workers=args.workers, limit=args.limit,
        kind=args.kind, force=args.force,
    )
    bad = out[~out["status"].isin(["downloaded", "exists", "missing"])]
    if len(bad):
        print(f"[warn] {len(bad)} 天失败，可重跑同一命令（已成功的天会自动跳过）")
        print(bad[["date", "status"]].head(10).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
