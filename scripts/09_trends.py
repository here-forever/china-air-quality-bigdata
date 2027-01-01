"""步骤 09：十年尺度趋势（duckdb 直接扫 parquet，不把 5 亿行读进内存）。

    python scripts/09_trends.py

产出：
  results/tables/trend_city_year.csv     城市-年均值（PM2.5）
  results/tables/trend_national.csv      全国年均（PM2.5 与 AQI）
  results/figures/fig_trend_national.png 全国十年曲线（标注政策节点）
  results/figures/fig_trend_regions.png  重点区域十年曲线
  results/figures/fig_trend_drop.png     2014→2025 改善幅度 Top20 城市
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402

from airq import viz  # noqa: E402
from airq.config import load_settings  # noqa: E402

# 重点区域（按城市名手工归组；报告里说明"以城市为单位近似区域"的口径）
REGIONS: dict[str, list[str]] = {
    "京津冀及周边": [
        "北京", "天津", "石家庄", "唐山", "保定", "廊坊", "沧州", "秦皇岛", "邯郸",
        "邢台", "张家口", "承德", "衡水", "太原", "阳泉", "长治", "晋城", "济南",
        "淄博", "济宁", "德州", "聊城", "滨州", "菏泽", "郑州", "安阳", "新乡",
        "焦作", "濮阳", "鹤壁",
    ],
    "长三角": [
        "上海", "南京", "苏州", "无锡", "常州", "南通", "扬州", "镇江", "泰州", "盐城",
        "杭州", "宁波", "温州", "嘉兴", "湖州", "绍兴", "金华", "衢州", "舟山", "台州",
        "丽水", "合肥", "芜湖", "蚌埠", "淮南", "马鞍山", "淮北", "铜陵", "安庆",
        "黄山", "滁州", "阜阳", "宿州", "六安", "亳州", "池州", "宣城",
    ],
    "珠三角": ["广州", "深圳", "珠海", "佛山", "惠州", "东莞", "中山", "江门", "肇庆"],
    "成渝": ["成都", "重庆", "自贡", "泸州", "德阳", "绵阳", "广元", "遂宁", "内江",
             "乐山", "南充", "眉山", "宜宾", "广安", "达州", "雅安", "资阳"],
    "汾渭平原": ["西安", "宝鸡", "咸阳", "渭南", "铜川", "临汾", "运城", "吕梁",
                 "晋中", "洛阳", "三门峡", "天水", "平凉", "庆阳"],
}

PARQUET = "long/year=*/month=*/data-*.parquet"


def load_city_year(st) -> pd.DataFrame:
    glob = (Path(st.paths.parquet_dir) / PARQUET).as_posix()
    con = duckdb.connect()
    con.execute("SET threads=8; SET memory_limit='3GB';")
    q = f"""
        SELECT (date // 10000) AS year,
               city,
               CAST(type AS VARCHAR) AS type,
               avg(value) AS mean_value,
               count(*)   AS n
        FROM read_parquet('{glob}')
        WHERE type IN ('PM2.5', 'AQI') AND value IS NOT NULL
        GROUP BY 1, 2, 3
    """
    df = con.execute(q).fetch_df()
    # 只保留每年有效观测 >= 2000 个时段（约 83 天小时值）的城市-年，
    # 避免"刚加入考核/只上报几个月"的城市拉偏趋势；2014、2026 为部分年份
    df = df[df["n"] >= 2000]
    return df


def main() -> int:
    st = load_settings()
    T, F = st.paths.tables_dir, st.paths.figures_dir
    print("[trends] 扫描全量 parquet（约 5.3 亿行，只取 PM2.5/AQI）……")
    df = load_city_year(st)
    df.to_csv(T / "trend_city_year.csv", index=False, encoding="utf-8-sig")
    print(f"          得到城市-年记录 {len(df):,} 条，覆盖 {df['city'].nunique()} 城、"
          f"{df['year'].min()}–{df['year'].max()} 年")

    pm = df[df["type"] == "PM2.5"]
    nat = pm.groupby("year")["mean_value"].agg(["mean", "median", "count"]).reset_index()
    nat.columns = ["year", "pm25_mean", "pm25_median", "cities"]
    aqi = df[df["type"] == "AQI"].groupby("year")["mean_value"].mean().reset_index()
    aqi.columns = ["year", "aqi_mean"]
    nat = nat.merge(aqi, on="year", how="left")
    nat.to_csv(T / "trend_national.csv", index=False, encoding="utf-8-sig")
    print(nat.round(1).to_string(index=False))

    viz.save(plot_national(nat), F / "fig_trend_national.png")
    viz.save(plot_regions(pm, nat), F / "fig_trend_regions.png")
    viz.save(plot_drop(pm), F / "fig_trend_drop.png")

    first, last = nat["year"].min(), nat["year"].max()
    a = nat.loc[nat.year == first, "pm25_mean"].iloc[0]
    b = nat.loc[nat.year == last, "pm25_mean"].iloc[0]
    print(f"\n[trends] 全国 PM2.5 年均：{first} 年 {a:.1f} → {last} 年 {b:.1f} μg/m³"
          f"（{(b - a) / a:+.1%}）")
    return 0


def plot_national(nat: pd.DataFrame):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9.5, 4.6))
    ax.plot(nat["year"], nat["pm25_mean"], marker="o", color="#C0504D",
            linewidth=2, label="全国城市均值")
    ax.plot(nat["year"], nat["pm25_median"], marker="s", color="#2E5A87",
            linewidth=1.4, linestyle="--", label="中位数（抗极端城市影响）")
    for yr, txt, dy in [(2013, "大气十条", 6), (2018, "蓝天保卫战", -10), (2020, "疫情", 8)]:
        if yr in set(nat["year"]):
            y = nat.loc[nat.year == yr, "pm25_mean"].iloc[0]
            ax.annotate(txt, xy=(yr, y), xytext=(yr, y + dy), fontsize=8,
                        color="#555555", ha="center",
                        arrowprops=dict(arrowstyle="-", color="#999999", lw=0.8))
    ax.set_xlabel("年份")
    ax.set_ylabel(r"PM2.5 年均浓度 ($\mu g/m^3$)")
    ax.set_title(f"全国城市 PM2.5 年均浓度（{int(nat.year.min())}–{int(nat.year.max())}）")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3, linestyle=":")
    return fig


def plot_regions(pm: pd.DataFrame, nat: pd.DataFrame):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    national = nat.set_index("year")["pm25_mean"]
    ax.plot(national.index, national.to_numpy(), color="#333333", linewidth=2.4,
            label=f"全国（{national.index.min()}–{national.index.max()}）", zorder=5)
    colors = ["#C0504D", "#2E5A87", "#4B8B3B", "#B8860B", "#7B5EA7"]
    for (name, cities), color in zip(REGIONS.items(), colors):
        sub = pm[pm["city"].isin(cities)]
        if sub.empty:
            continue
        s = sub.groupby("year")["mean_value"].mean()
        ax.plot(s.index, s.to_numpy(), marker=".", linewidth=1.5, color=color,
                label=f"{name}（{len(set(cities) & set(pm['city']))} 城）")
    ax.set_xlabel("年份")
    ax.set_ylabel(r"PM2.5 年均浓度 ($\mu g/m^3$)")
    ax.set_title("重点区域 PM2.5 十年变化（城市均值近似区域均值）")
    ax.legend(fontsize=8, ncol=2)
    ax.grid(alpha=0.3, linestyle=":")
    return fig


def plot_drop(pm: pd.DataFrame, top: int = 20):
    import matplotlib.pyplot as plt

    pv = pm.pivot_table(index="city", columns="year", values="mean_value")
    years = sorted(pv.columns)
    first, last = years[0], years[-1]
    sub = pv[[first, last]].dropna()
    sub["drop"] = (sub[last] - sub[first]) / sub[first]
    sub = sub.sort_values("drop").head(top).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.2, 6.4))
    ax.barh(sub.index, sub["drop"] * 100, color="#2E5A87")
    for i, (_, r) in enumerate(sub.iterrows()):
        ax.text(r["drop"] * 100 + 1, i, f"{r[first]:.0f}→{r[last]:.0f}", va="center", fontsize=7)
    ax.set_xlabel(f"{first}→{last} 年 PM2.5 降幅（%）")
    ax.set_title(f"改善最大的 {top} 个城市")
    ax.grid(alpha=0.3, axis="x", linestyle=":")
    return fig


if __name__ == "__main__":
    raise SystemExit(main())
