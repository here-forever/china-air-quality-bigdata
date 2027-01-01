"""步骤 03：数据画像（回答"数据有多大、覆盖怎么样、城市怎么变"）。

只读覆盖度与清单，不读长表，秒级完成。产出表格 + 图，可直接进报告"数据概况"。

    python scripts/03_profile.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from airq import quality, viz  # noqa: E402
from airq.config import load_settings  # noqa: E402
from airq.parse import TYPES  # noqa: E402


def main() -> int:
    st = load_settings()
    cov_f = st.paths.coverage
    type_f = st.paths.coverage.with_name("_coverage_type.csv")
    if not cov_f.exists():
        print("[profile] 缺少覆盖度文件，请先运行 scripts/02_build.py")
        return 1

    cov = pd.read_csv(cov_f, dtype={"date": "int32"})
    cov = quality.coverage_with_ratio(cov)
    cov["year"] = cov["date"] // 10000
    T, F = st.paths.tables_dir, st.paths.figures_dir

    print("=" * 72)
    print("数据画像")
    print("=" * 72)
    print(f"日期跨度      : {cov.date.min()} ~ {cov.date.max()}  共 {cov.date.nunique()} 天")
    print(f"城市数        : {cov.city.nunique()}（历年出现过的不同城市）")
    print(f"城市-日记录   : {len(cov):,}")
    print(f"有效单元格    : {int(cov.valid.sum()):,} / {int(cov.cells.sum()):,}"
          f"（{cov.valid.sum()/cov.cells.sum():.2%}）")

    # ---- 年度覆盖
    by_year = quality.coverage_by_year(cov, st.quality.get("min_valid_ratio", 0.75))
    by_year.to_csv(T / "profile_by_year.csv", index=False, encoding="utf-8-sig")
    print("\n各年覆盖：")
    print(by_year.to_string(index=False))

    # ---- 指标覆盖（按年 × 指标）
    if type_f.exists():
        ty = pd.read_csv(type_f, dtype={"date": "int32"})
        ty["year"] = ty.date // 10000
        ty["ratio"] = (ty["valid"] / ty["cells"]).round(4)
        mat = ty.pivot_table(index="type", columns="year", values="ratio", aggfunc="mean")
        mat = mat.reindex([t for t in TYPES if t in mat.index]).round(3)
        mat.to_csv(T / "profile_type_coverage.csv", encoding="utf-8-sig")
        viz.save(viz.heatmap(mat, "各指标逐年有效率（有效单元格 / 应有单元格）", "年份", "指标"),
                 F / "fig_type_coverage.png")
        print(f"\n指标覆盖率矩阵已保存：{T / 'profile_type_coverage.csv'}")

    # ---- 城市增减
    year_city = cov.groupby("year")["city"].nunique()
    year_city.to_csv(T / "profile_city_count_by_year.csv", encoding="utf-8-sig")
    viz.save(viz.ts_line(year_city, "每年出现的城市数量（城市口径变化）", "城市数"),
             F / "fig_city_count.png")

    # 新增/退出城市
    first = cov.groupby("city")["date"].min() // 10000
    last = cov.groupby("city")["date"].max() // 10000
    new_by_year = first.value_counts().sort_index()
    retired = last[last < cov.date.max() // 10000].sort_values()
    print(f"\n不再出现的城市 {len(retired)} 个：{', '.join(retired.index[:15].tolist())}"
          f"{' ...' if len(retired) > 15 else ''}")
    viz.save(viz.bar(year_city.index, year_city.to_numpy(), "城市数变化", "城市数"),
             F / "fig_city_count_bar.png")
    new_by_year.to_csv(T / "profile_new_cities_by_year.csv", encoding="utf-8-sig")

    # ---- 逐年有效单元格
    viz.save(
        viz.bar(by_year["year"], by_year["valid_ratio"], "各年有效值占比", "有效率"),
        F / "fig_valid_ratio_by_year.png",
    )

    # ---- 下载清单
    if st.paths.manifest.exists():
        m = pd.read_csv(st.paths.manifest)
        m = m.drop_duplicates(subset=["date"], keep="last")
        print(f"\n下载清单：{len(m):,} 天，累计 {m.bytes_gz.sum()/1024**2:.0f} MB（gz）")
        print(m["status"].str.split(":").str[0].value_counts().to_string())

    print(f"\n表格目录：{T}\n图目录  ：{F}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
