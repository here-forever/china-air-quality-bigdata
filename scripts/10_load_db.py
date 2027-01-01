"""步骤 10：把 parquet 长表灌进单文件 duckdb，作为 Web 后端的查询底座。

    python scripts/10_load_db.py            # 全量重建（已有则跳过，--force 重建）
    python scripts/10_load_db.py --force

产物：data/airq.duckdb，含三张表
  obs       原始小时观测（5.44 亿行，按 city/type/date 排序，利于 zonemap 裁剪）
  daily     城市-日聚合（约 2500 万行，接口默认查这张）
  coverage  城市-日覆盖度（来自 02_build 的 _coverage.csv，用于"数据可得性"）
  nat_hour  全国逐小时均值（158 万行，预测模型的特征"全国同型"用它避免全表扫描）
并建几个视图：v_national_year / v_national_month。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb  # noqa: E402

from airq.config import load_settings  # noqa: E402

PARQUET = "long/year=*/month=*/data-*.parquet"


def main() -> int:
    force = "--force" in sys.argv
    st = load_settings()
    db_path = Path(st.paths.parquet_dir).parent / "airq.duckdb"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(st.paths.parquet_dir).parent / "tmp"
    tmp.mkdir(exist_ok=True)
    if db_path.exists() and not force:
        print(f"[load-db] 已存在 {db_path}（{db_path.stat().st_size / 1e9:.2f} GB），"
              f"如需重建加 --force")
        return 0

    t0 = time.time()
    if db_path.exists():
        db_path.unlink()
    glob = (Path(st.paths.parquet_dir) / PARQUET).as_posix()
    cov_csv = Path(st.paths.coverage)

    con = duckdb.connect(str(db_path))
    con.execute(f"SET threads=8; SET memory_limit='6GB'; SET temp_directory='{tmp.as_posix()}';")
    con.execute("SET preserve_insertion_order=false;")

    print("[load-db] 写 obs（小时级，按 city/type/date 排序）……")
    con.execute(f"""
        CREATE TABLE obs AS
        SELECT CAST(strptime(CAST(date AS VARCHAR), '%Y%m%d') AS DATE) AS d,
               CAST(date // 10000 AS SMALLINT)  AS year,
               CAST(city AS VARCHAR)            AS city,
               CAST(type AS VARCHAR)            AS type,
               CAST(hour AS UTINYINT)           AS hour,
               CAST(value AS FLOAT)             AS value
        FROM read_parquet('{glob}', union_by_name=true)
        WHERE value IS NOT NULL
        ORDER BY city, type, d
    """)
    n_obs = con.execute("SELECT count(*) FROM obs").fetchone()[0]
    print(f"           obs {n_obs:,} 行（{time.time() - t0:.0f}s）")

    print("[load-db] 写 daily（城市-日聚合）……")
    con.execute("""
        CREATE TABLE daily AS
        SELECT d, year, city, type,
               avg(value)  AS value,
               count(*)    AS n
        FROM obs GROUP BY ALL
        ORDER BY city, type, d
    """)
    n_daily = con.execute("SELECT count(*) FROM daily").fetchone()[0]
    print(f"           daily {n_daily:,} 行")

    print("[load-db] 写 coverage……")
    if cov_csv.exists():
        con.execute(f"""
            CREATE TABLE coverage AS
            SELECT CAST(date AS INTEGER) AS date, city,
                   CAST(cells AS INTEGER) AS cells,
                   CAST(valid AS INTEGER) AS valid
            FROM read_csv('{cov_csv.as_posix()}', header=true)
        """)
        print(f"           coverage {con.execute('SELECT count(*) FROM coverage').fetchone()[0]:,} 行")

    print("[load-db] 写 nat_hour（全国逐小时均值）……")
    con.execute("""
        CREATE TABLE nat_hour AS
        SELECT d, year, hour, type, avg(value) AS value, count(*) AS n
        FROM obs GROUP BY ALL
    """)
    print(f"           nat_hour {con.execute('SELECT count(*) FROM nat_hour').fetchone()[0]:,} 行")

    con.execute("""
        CREATE VIEW v_national_year AS
        SELECT year, type, avg(value) AS value, count(*) AS city_days
        FROM daily GROUP BY year, type;

        CREATE VIEW v_national_month AS
        SELECT date_trunc('month', d) AS month, type, avg(value) AS value
        FROM daily GROUP BY ALL;
    """)
    con.close()

    print(f"[load-db] 完成：{db_path}（{db_path.stat().st_size / 1e9:.2f} GB，"
          f"总计 {time.time() - t0:.0f}s）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
