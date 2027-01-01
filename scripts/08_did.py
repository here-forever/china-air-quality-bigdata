"""步骤 08：封控政策的 DID（双重差分）+ 同比 DID（YoY-DID）因果评估。

问题：2020 年初的封控让 PM2.5 降了多少？——不能只看武汉自己的"前后对比"，
因为冬春季本身在变、全国同期也在变。DID 用未封控城市作对照，扣掉共同趋势。

    python scripts/08_did.py --event 2020-01-23 --pre 30 --post 30 --treat 武汉

但 2020 年的 DID 里还混着"春节 + 全国同步停工"这类两年都有的共同变化，
用 --base-year 2019 再做一次同一窗口的 DID 与之相减，就是 YoY-DID：

    python scripts/08_did.py --base-year 2019 --align cny

align=cny 按"距春节天数"对齐（2020 封城 = 除夕前两天 ↔ 2019 的 2/3），
align=calendar 按公历月日对齐（2019-01-23）。默认为 cny。

默认对照组 = 除处理组外的全部城市（可用 --exclude 剔除湖北省内城市，规避溢出效应）。
输出：results/tables/did_*.csv、results/figures/fig_did_window.png（或 fig_did_yoy.png）
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from airq import did as D  # noqa: E402
from airq import viz  # noqa: E402
from airq.config import load_settings, to_ts  # noqa: E402
from airq.parse import read_long  # noqa: E402

HUBEI = [
    "武汉", "黄石", "十堰", "宜昌", "襄阳", "鄂州", "荆门", "孝感",
    "荆州", "黄冈", "咸宁", "随州", "恩施州", "恩施土家族苗族自治州",
]


def split_csv(s: str) -> list[str]:
    return [x.strip() for x in (s or "").replace("，", ",").split(",") if x.strip()]


def daily_by_city(long: pd.DataFrame, type_name: str, how: str = "mean") -> pd.DataFrame:
    d = long[long["type"] == type_name].dropna(subset=["value"]).copy()
    day = pd.to_datetime(d["date"]).dt.normalize()
    g = d.groupby([day, "city"])["value"].agg(how).unstack()
    g.index = pd.DatetimeIndex(g.index, name="date")
    return g


def daily_from_db(db_path, type_name: str, start, end) -> pd.DataFrame | None:
    """优先从 airq.duckdb 的 daily 表取日均（同比要跨年，比逐日读 parquet 快两个数量级）。"""
    if not db_path.exists():
        return None
    import duckdb

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        df = con.execute(
            "SELECT d AS date, city, value FROM daily "
            "WHERE type = ? AND d BETWEEN ?::DATE AND ?::DATE",
            [type_name, str(pd.Timestamp(start).date()), str(pd.Timestamp(end).date())],
        ).fetch_df()
    finally:
        con.close()
    if df.empty:
        return None
    g = df.pivot_table(index="date", columns="city", values="value", aggfunc="mean")
    g.index = pd.DatetimeIndex(g.index, name="date")
    return g


def main() -> int:
    st = load_settings()
    ap = argparse.ArgumentParser(description="封控政策 DID")
    ap.add_argument("--event", default=str(st.did.get("event_date", "2020-01-23")))
    ap.add_argument("--pre", type=int, default=int(st.did.get("pre_days", 30)))
    ap.add_argument("--post", type=int, default=int(st.did.get("post_days", 30)))
    ap.add_argument("--treat", default="武汉", help="处理组城市，逗号分隔")
    ap.add_argument("--exclude", default=",".join(HUBEI), help="对照池中剔除的城市，逗号分隔（默认剔除湖北全省）")
    ap.add_argument("--type", default="PM2.5")
    ap.add_argument("--how", default="mean", choices=["mean", "median"])
    ap.add_argument("--bootstrap", type=int, default=int(st.did.get("bootstrap", 1000)))
    ap.add_argument("--placebo", type=int, default=500)
    ap.add_argument("--base-year", type=int, default=None,
                    help="同比 DID 的基年（如 2019），不给则只做单年 DID")
    ap.add_argument("--align", default="cny", choices=["cny", "calendar"],
                    help="基年窗口对齐方式：cny=按距春节天数（默认），calendar=按公历月日")
    ap.add_argument("--sensitivity", action="store_true",
                    help="同比稳健性：遍历基年 × 对齐方式，看估计值是否稳定（出表+图，不解释单一数值）")
    args = ap.parse_args()

    ev = to_ts(args.event).normalize()
    ev_base = None
    if args.base_year:
        ev_base = D.align_event(ev, args.base_year, args.align)
    if args.sensitivity:
        # 稳健性要覆盖最近三个基年，窗口从最早基年的春节前开始
        win_start = ev.replace(year=ev.year - 3) - pd.Timedelta(days=args.pre + 40)
        win_end = ev + pd.Timedelta(days=args.post + 7)
    elif ev_base:
        win_start = min(ev, ev_base) - pd.Timedelta(days=args.pre + 7)
        win_end = max(ev, ev_base) + pd.Timedelta(days=args.post + 7)
    else:
        win_start = ev - pd.Timedelta(days=args.pre + 7)
        win_end = ev + pd.Timedelta(days=args.post + 7)

    treat = split_csv(args.treat)
    exclude = set(split_csv(args.exclude)) | set(treat)
    db_path = Path(st.paths.parquet_dir).parent / "airq.duckdb"
    daily = daily_from_db(db_path, args.type, win_start, win_end) if args.how == "mean" else None
    if daily is None:
        long = read_long(st.paths.parquet_dir, win_start, win_end,
                         columns=["date", "hour", "type", "city", "value"])
        daily = daily_by_city(long, args.type, args.how)
    daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max(), freq="D"))
    control = [c for c in daily.columns if c not in exclude]
    print(f"[did] 事件 {ev.date()}，窗口前后各 {args.pre}/{args.post} 天；指标 {args.type}")
    print(f"      处理组 {treat}（{len([c for c in treat if c in daily.columns])} 城）"
          f"，对照池 {len(control)} 城（已剔除湖北 {len(exclude)} 城）")

    if args.base_year:
        if args.sensitivity:
            return _run_sensitivity(st, daily, treat, control, ev, args)
        return _run_yoy(st, daily, treat, control, ev, ev_base, args)

    est = D.did_estimate(daily, treat, control, ev, args.pre, args.post)
    ci = D.bootstrap_ci(daily, treat, control, ev, args.pre, args.post, n=args.bootstrap)
    plc = D.placebo_test(daily, treat, control, ev, args.pre, args.post, n=args.placebo)

    rows = [
        {"项": "处理组 前/后", "值": f"{est['treat_pre']:.2f} → {est['treat_post']:.2f}",
         "变化": f"{est['treat_change']:+.2f}"},
        {"项": "对照组 前/后", "值": f"{est['control_pre']:.2f} → {est['control_post']:.2f}",
         "变化": f"{est['control_change']:+.2f}"},
        {"项": "DID 净效应", "值": f"{est['did']:+.2f} μg/m³", "变化": ""},
        {"项": f"Bootstrap 95%CI（{ci['n_boot']} 次）",
         "值": f"[{ci['ci_low']:+.2f}, {ci['ci_high']:+.2f}]", "变化": ""},
        {"项": f"安慰剂检验（{plc['n_perm']} 次）",
         "值": f"p = {plc['p_value']:.4f}；零分布 μ={plc['null_mean']:+.2f}, σ={plc['null_sd']:.2f}",
         "变化": ""},
    ]
    tab = pd.DataFrame(rows)
    tab.to_csv(st.paths.tables_dir / "did_main.csv", index=False, encoding="utf-8-sig")
    print("\n" + tab.to_string(index=False))

    pt = D.parallel_trend(daily, treat, control, ev, args.pre, args.post)
    pt.to_csv(st.paths.tables_dir / "did_parallel_trend.csv", encoding="utf-8-sig")

    fig = plot_window(pt, est, ev, args.type)
    viz.save(fig, st.paths.figures_dir / "fig_did_window.png")

    _print_reading(est, ci, plc, args.type)
    return 0


def _print_reading(est, ci, plc, type_name) -> None:
    did = est["did"]
    ci_excludes_0 = (ci["ci_low"] > 0) or (ci["ci_high"] < 0)
    placebo_ok = np.isfinite(plc["p_value"]) and plc["p_value"] < 0.05
    if ci_excludes_0 and placebo_ok:
        verdict = "显著，且通过安慰剂检验"
    elif ci_excludes_0:
        verdict = "置信区间不含 0，但未通过安慰剂检验（很可能被全国同步变化污染）"
    else:
        verdict = "不显著"
    print(f"\n【结论口吻参考】与控制组相比，处理组在事件后 {type_name} 的净变化为 "
          f"{did:+.2f} μg/m³（95%CI [{ci['ci_low']:+.2f}, {ci['ci_high']:+.2f}]），"
          f"安慰剂检验 p={plc['p_value']:.3f}，该效应{verdict}。")
    print("  报告里务必同时交代：①平行趋势假设（见 fig_did_window 左图）；"
          "②封控同期还有气象、春节、周边城市溢出等混杂；③对照组是否受其他政策影响。")


def _run_yoy(st, daily, treat, control, ev, ev_base, args) -> int:
    yoy = D.yoy_estimate(daily, treat, control, ev, args.base_year,
                         args.pre, args.post, args.align)
    ci = D.yoy_bootstrap_ci(daily, treat, control, ev, args.base_year,
                            args.pre, args.post, args.align, n=args.bootstrap)
    plc = D.yoy_placebo_test(daily, treat, control, ev, args.base_year,
                             args.pre, args.post, args.align, n=args.placebo)
    cur, base = yoy["current"], yoy["base"]
    print(f"\n[did] 同比口径：本年事件 {ev.date()}，基年事件 {ev_base.date()}（align={args.align}）")
    rows = [
        {"项": f"{ev.date()} 本年 DID（处理组净变化）", "值": f"{cur['did']:+.2f} μg/m³", "变化": ""},
        {"项": f"{ev_base.date()} 基年 DID（同期对照）", "值": f"{base['did']:+.2f} μg/m³", "变化": ""},
        {"项": "YoY-DID（本年 − 基年）", "值": f"{yoy['did_yoy']:+.2f} μg/m³", "变化": ""},
        {"项": f"Bootstrap 95%CI（{ci['n_boot']} 次）",
         "值": f"[{ci['ci_low']:+.2f}, {ci['ci_high']:+.2f}]", "变化": ""},
        {"项": f"安慰剂检验（{plc['n_perm']} 次）",
         "值": f"p = {plc['p_value']:.4f}；零分布 μ={plc['null_mean']:+.2f}, σ={plc['null_sd']:.2f}",
         "变化": ""},
        {"项": "本年 处理组 前→后", "值": f"{cur['treat_pre']:.2f} → {cur['treat_post']:.2f}",
         "变化": f"{cur['treat_change']:+.2f}"},
        {"项": "本年 对照组 前→后", "值": f"{cur['control_pre']:.2f} → {cur['control_post']:.2f}",
         "变化": f"{cur['control_change']:+.2f}"},
        {"项": "基年 处理组 前→后", "值": f"{base['treat_pre']:.2f} → {base['treat_post']:.2f}",
         "变化": f"{base['treat_change']:+.2f}"},
        {"项": "基年 对照组 前→后", "值": f"{base['control_pre']:.2f} → {base['control_post']:.2f}",
         "变化": f"{base['control_change']:+.2f}"},
    ]
    tab = pd.DataFrame(rows)
    tab.to_csv(st.paths.tables_dir / "did_yoy.csv", index=False, encoding="utf-8-sig")
    print("\n" + tab.to_string(index=False))

    pt = D.yoy_parallel_trend(daily, treat, control, ev, args.base_year,
                              args.pre, args.post, args.align)
    pt.to_csv(st.paths.tables_dir / "did_yoy_trend.csv", index=False, encoding="utf-8-sig")
    fig = plot_yoy(pt, yoy, ev, ev_base, args.type)
    viz.save(fig, st.paths.figures_dir / "fig_did_yoy.png")

    lo, hi = ci["ci_low"], ci["ci_high"]
    sig = "显著" if (lo > 0 or hi < 0) else "不显著"
    base_close0 = abs(base["did"]) < 0.5
    print(f"\n【YoY 读法】{ev.date()} 的 DID 为 {cur['did']:+.2f}；"
          f"把 {args.base_year} 年同期（{ev_base.date()}）的 DID {base['did']:+.2f} 再扣掉后，"
          f"YoY-DID = {yoy['did_yoy']:+.2f}（95%CI [{lo:+.2f}, {hi:+.2f}]，{sig}）。")
    if base_close0:
        print("  基年 DID 接近 0：说明该窗口本身不存在系统性变化，扣它不会把真实效应扣没，"
              "这正是 YoY-DID 可以放心用的前提。")
    else:
        print("  基年 DID 不为 0：该窗口在基年就有系统变化（可能是春节/天气/其他政策），"
              "YoY 正是在扣这部分，请结合 fig_did_yoy.png 检查两年来窗口形态是否可比。")
    print("  仍需交代：①处理组与对照组是否平行；②对齐方式对结论的敏感性（可加 --align calendar 对比）；"
          "③安慰剂 p 值与 Bootstrap CI 要一起报。")
    return 0


def _run_sensitivity(st, daily, treat, control, ev, args) -> int:
    """遍历基年 × 对齐方式：任何单一数字都靠不住时，就把"靠不住"本身写进结论。"""
    rows = []
    base_years = [y for y in (ev.year - 3, ev.year - 2, ev.year - 1) if y in D.CNY]
    for align in ("cny", "calendar"):
        for by in base_years:
            try:
                yoy = D.yoy_estimate(daily, treat, control, ev, by, args.pre, args.post, align)
                ci = D.yoy_bootstrap_ci(daily, treat, control, ev, by, args.pre, args.post,
                                        align, n=min(args.bootstrap, 300))
                plc = D.yoy_placebo_test(daily, treat, control, ev, by, args.pre, args.post,
                                         align, n=min(args.placebo, 300))
            except ValueError as e:
                print(f"  [skip] 基年 {by} / {align}：{e}")
                continue
            rows.append({
                "align": align,
                "base_year": by,
                "base_event": str(yoy["base_event"]),
                "did_2020": round(yoy["current"]["did"], 2),
                "did_base": round(yoy["base"]["did"], 2),
                "yoy": round(yoy["did_yoy"], 2),
                "ci_low": round(ci["ci_low"], 2),
                "ci_high": round(ci["ci_high"], 2),
                "placebo_p": round(plc["p_value"], 3),
            })
    tab = pd.DataFrame(rows)
    tab.to_csv(st.paths.tables_dir / "did_yoy_sensitivity.csv", index=False, encoding="utf-8-sig")
    print("\n" + tab.to_string(index=False))

    # 额外做一次"无政策年份"的伪回归：2019 相对 2018（封控尚未发生）
    try:
        fake_ev, fake_base = "2019-01-23", 2018
        fake = D.yoy_estimate(daily, treat, control, fake_ev, fake_base, args.pre, args.post, "calendar")
        print(f"\n[伪处理年份] 2019-01-23 相对 {fake_base} 年同期的 YoY-DID = {fake['did_yoy']:+.2f} μg/m³"
              f"（基年窗口 {fake['base_event']}）；这一年封控并不存在，若量级同样很大，"
              f"说明该设计主要捕捉跨年气象差异，而非政策。")
    except ValueError as e:
        print(f"[伪处理年份] 跳过：{e}")

    fig = plot_sensitivity(tab)
    viz.save(fig, st.paths.figures_dir / "fig_did_yoy_sensitivity.png")
    spread = tab["yoy"].max() - tab["yoy"].min()
    sig = tab[tab["placebo_p"] < 0.05]
    print(f"\n【稳健性结论】YoY 估计在 {tab['yoy'].min():+.2f} ~ {tab['yoy'].max():+.2f} 之间"
          f"（极差 {spread:.1f} μg/m³），且只有 {len(sig)}/{len(tab)} 个组合通过安慰剂检验（p<0.05）。")
    if len(sig) == 0:
        print("  → 不同基年/对齐方式能给出相反符号的'效应'，说明城市日度均值层面无法识别封控的独立空气效应；"
              "报告里应写成识别边界与稳健性讨论，而不是宣布一个数字。")
    return 0


def plot_sensitivity(tab: pd.DataFrame):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 4.2))
    labels, vals, lows, highs, colors = [], [], [], [], []
    for _, r in tab.iterrows():
        labels.append(f"{r['base_year']}\n{r['align']}")
        vals.append(r["yoy"])
        lows.append(r["yoy"] - r["ci_low"])
        highs.append(r["ci_high"] - r["yoy"])
        colors.append("#C0504D" if r["placebo_p"] < 0.05 else "#8B9BAB")
    x = np.arange(len(labels))
    ax.bar(x, vals, color=colors, width=0.6)
    ax.errorbar(x, vals, yerr=[lows, highs], fmt="none", ecolor="#333333", capsize=4)
    for xi, r in zip(x, tab.itertuples()):
        y_text = vals[xi] + (highs[xi] + 1.5 if vals[xi] >= 0 else -(lows[xi] + 1.8))
        ax.annotate(f"p={r.placebo_p:.2f}", (xi, y_text), ha="center", va="center",
                    fontsize=8, color="#555555")
    ax.margins(y=0.18)
    ax.axhline(0, color="#555555", linewidth=1)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel(r"YoY-DID 估计（$\mu g/m^3$）")
    ax.set_title("同比 DID 的基年/对齐敏感性：同一事件，不同基年给出不同符号")
    ax.grid(alpha=0.3, linestyle=":", axis="y")
    fig.tight_layout()
    return fig


def plot_yoy(pt: pd.DataFrame, yoy: dict, ev, ev_base, type_name: str):
    import matplotlib.pyplot as plt

    unit = r"$\mu g/m^3$"
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.plot(pt["rel"], pt["gap_current"], color="#C0504D", linewidth=1.5,
            label=f"{ev.date()} 组间差（本年）")
    ax.plot(pt["rel"], pt["gap_base"], color="#2E5A87", linewidth=1.5, linestyle="--",
            label=f"{ev_base.date()} 组间差（基年，{yoy['align']} 对齐）")
    ax.axvline(0, color="#555555", linewidth=1.1, linestyle=":")
    ax.axvspan(0, pt["rel"].max() + 1, color="#C0504D", alpha=0.06)
    ax.set_xlabel("距事件日天数")
    ax.set_ylabel(f"处理组 − 对照组（{unit}）")
    ax.set_title(f"YoY-DID：本年 DID {yoy['current']['did']:+.2f}，基年 DID {yoy['base']['did']:+.2f}"
                 f" → 净效应 {yoy['did_yoy']:+.2f} {unit}")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3, linestyle=":")
    fig.tight_layout()
    return fig


def plot_window(pt: pd.DataFrame, est: dict, ev, type_name: str):
    import matplotlib.pyplot as plt

    unit = r"$\mu g/m^3$"
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    ax = axes[0]
    ax.plot(pt.index, pt["treat"], color="#C0504D", linewidth=1.6,
            label=f"处理组（{est['treat_cities']} 城）")
    ax.plot(pt.index, pt["control"], color="#2E5A87", linewidth=1.4, label="对照组均值")
    ax.axvline(ev, color="#555555", linestyle="--", linewidth=1.2)
    ax.axvspan(ev, pt.index.max(), color="#C0504D", alpha=0.07)
    ax.set_title(f"{type_name} 日均值：平行趋势与事件窗口")
    ax.set_ylabel(unit)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3, linestyle=":")

    ax2 = axes[1]
    ax2.plot(pt.index, pt["gap"], color="#7F7F7F", linewidth=1.3, label="组间差（处理-对照）")
    ax2.axvline(ev, color="#555555", linestyle="--", linewidth=1.2)
    ax2.axhline(est["treat_pre"] - est["control_pre"], color="#2E5A87",
                linestyle=":", linewidth=1.0, label="基期组间差")
    ax2.set_title(f"组间差变化：DID = {est['did']:+.2f} " + unit)
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3, linestyle=":")
    fig.autofmt_xdate()
    return fig


if __name__ == "__main__":
    raise SystemExit(main())
