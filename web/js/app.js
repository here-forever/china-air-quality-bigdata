/* 看板装配：状态、取数、渲染、滚动定位 */
(function () {
  "use strict";

  const $ = (sel, root) => (root || document).querySelector(sel);
  const f = (v, d) => Chart.fmt(v, d);

  /* 年均限值与 24h 限值分开：图头刻度用年均，小时/预报用日均 */
  const ANNUAL = { "PM2.5": 35, PM10: 70, SO2: 60, NO2: 40, CO: 4, O3: 160, AQI: null };
  const DAILY = { "PM2.5": 75, PM10: 150, SO2: 150, NO2: 80, CO: 4, O3: 160, AQI: 100 };

  const COLORS = {
    全国: "#1a1714",
    京津冀及周边: "#b3352a",
    长三角: "#2b4c78",
    珠三角: "#3d6b60",
    成渝: "#8a6a1f",
    汾渭平原: "#6b4a72",
  };

  const state = {
    meta: null,
    type: "PM2.5",
    year: 2026,
    city: "北京",
    hourCity: "北京",
    hourDate: "",
    rankOrder: "worst",
  };

  const el = (id) => document.getElementById(id);
  const num = (v) => (Number.isFinite(v) ? f(v) : "—");

  function limitOf(type, scope) {
    const map = scope === "daily" ? DAILY : ANNUAL;
    return Number.isFinite(map[type]) ? map[type] : null;
  }

  function shortDate(t) { return t && t.length >= 10 ? t.slice(5) : t; }

  /* ------------------------------------------------------------------ */
  /* 启动                                                                */
  /* ------------------------------------------------------------------ */

  async function boot() {
    const qs = new URLSearchParams(location.search);
    if (qs.get("still") === "1") document.documentElement.classList.add("still");
    const meta = await AQ.meta();
    state.meta = meta;

    /* 指标（只列有数据的类型，优先健康提示里的口径） */
    const types = (meta.types || []).slice();
    const prefer = ["PM2.5", "AQI", "O3", "PM10", "NO2", "SO2", "CO"];
    types.sort((a, b) => prefer.indexOf(a) - prefer.indexOf(b));
    el("fType").innerHTML = types.map(t => `<option value="${t}">${t}</option>`).join("");
    el("fType").value = state.type;

    /* 年份：升序，默认最新完整年（2026 为 1–11 月，但看板与报告一致取 2026） */
    const years = (meta.years || []).slice().sort((a, b) => b - a);
    el("fYear").innerHTML = years.map(y => `<option value="${y}">${y}</option>`).join("");
    state.year = years[0] || 2026;
    el("fYear").value = state.year;

    /* 城市 */
    const cities = meta.cities || [];
    const cityOpts = cities.map(c => `<option value="${c}">${c}</option>`).join("");
    ["cityPick", "hourCity", "fcCity"].forEach(id => { el(id).innerHTML = cityOpts; });
    el("cityPick").value = state.city;
    el("hourCity").value = state.hourCity;
    el("fcCity").value = state.city;

    /* 头部与页脚的事实 */
    const start = meta.date_min || "2014-05-13";
    const end = meta.date_max || "";
    const obs = Number(meta.obs_rows || 0);
    const days = Number(meta.daily_rows || 0);
    el("metaLine").textContent =
      `${start} 至 ${end} · ${obs.toLocaleString("en-US")} 小时观测 · ${days.toLocaleString("en-US")} 城市-日`;
    el("footSpan").textContent = `${start} — ${end}`;
    el("footRows").textContent = `${(days / 1e4).toFixed(0)} 万城市-日`;
    el("provEnd").textContent = end;
    el("provObs").textContent = obs.toLocaleString("en-US");
    el("provDay").textContent = days.toLocaleString("en-US");

    /* 记录号：对元数据做一个短哈希，便于"同一份记录"被复述 */
    const seed = JSON.stringify([obs, days, end, (meta.cities || []).length]);
    let h = 0;
    for (let i = 0; i < seed.length; i++) h = (h * 31 + seed.charCodeAt(i)) % 0xffffffff;
    const rec = "AQ-" + h.toString(16).toUpperCase().padStart(8, "0").slice(0, 8);
    el("footRec").textContent = rec;
    el("provRec").textContent = rec;
    el("provTs").textContent = new Date().toISOString().slice(0, 16).replace("T", " ");

    /* 概览与趋势 */
    loadOverview();
    loadRegions();
    loadCitySeries();
    loadCities();

    el("didCity").value = "武汉";
    el("hourDate").value = end;

    wire();
    observeReveal();
    observeNav();
    if (qs.get("demo") === "1") {
      runHourly();
      runPredict();
      runDid();
    }
  }

  /* ------------------------------------------------------------------ */
  /* 概览：全国年均 + 记录摘要                                            */
  /* ------------------------------------------------------------------ */

  async function loadOverview() {
    const trend = await AQ.national({ type: state.type, freq: "yearly" });
    const pts = (trend.points || []).map(p => ({ t: String(p.t).slice(0, 4), v: p.v }));
    const first = pts[0], last = pts[pts.length - 1];
    const drop = first && last && first.v ? (last.v - first.v) / first.v : null;

    el("ovMeta").textContent = first ? `${first.t} — ${last.t}` : "—";
    Chart.render(el("ovChart"), {
      series: [{ name: "城市均值", points: pts, color: "#b3352a" }],
      height: 286,
      limit: limitOf(state.type, "annual") ? { v: limitOf(state.type, "annual"), label: "限值 " + limitOf(state.type, "annual") } : null,
      xFormat: (t) => t,
      label: "全国城市" + state.type + "年均浓度",
    });

    const meta = state.meta || {};
    const rows = [
      ["记录跨度", `${first ? first.t : "—"} — ${last ? last.t : "—"}`],
      ["最新年均", `${num(last && last.v)} <small>μg/m³</small>`],
      ["十二年变化", drop === null ? "—" : `${drop > 0 ? "+" : ""}${(drop * 100).toFixed(1)}%`],
      ["城市数", `${(meta.cities || []).length || "—"}`],
      ["小时观测", Number(meta.obs_rows || 0).toLocaleString("en-US")],
      ["城市-日", Number(meta.daily_rows || 0).toLocaleString("en-US")],
      ["数据窗口", `${meta.days || "—"} 天`],
      ["有效天数", `${meta.observed_days || 0} 天`],
    ];
    el("ledger").innerHTML = rows.map(([k, v]) => `<div><dt>${k}</dt><dd class="num">${v}</dd></div>`).join("");
  }

  /* ------------------------------------------------------------------ */
  /* 趋势：区域 + 单城                                                   */
  /* ------------------------------------------------------------------ */

  async function loadRegions() {
    const r = await AQ.regions({ type: state.type });
    const shapes = Object.assign({ "全国": r.national || [] }, r.regions || {});
    const names = Object.keys(shapes).sort((a, b) => (a === "全国" ? -1 : b === "全国" ? 1 : 0));
    el("regionLegend").innerHTML = names.map(n =>
      `<span><i style="background:${COLORS[n] || "#7b7265"}"></i>${n}</span>`).join("");
    Chart.render(el("regionChart"), {
      series: names.map(n => ({
        name: n,
        color: COLORS[n] || "#7b7265",
        points: shapes[n].map(p => ({ t: String(p.t).slice(0, 4), v: p.v })),
        opacity: n === "全国" ? 1 : 0.9,
      })),
      height: 286,
      xFormat: (t) => t,
      label: "区域年均浓度对比",
    });
  }

  async function loadCitySeries() {
    const city = el("cityPick").value || state.city;
    state.city = city;
    const s = await AQ.series({ city, type: state.type, freq: "yearly" });
    const first = s.points && s.points[0] ? String(s.points[0].t).slice(0, 4) : "—";
    const lastP = s.points && s.points[s.points.length - 1] ? String(s.points[s.points.length - 1].t).slice(0, 4) : "—";
    el("cityMeta").textContent = `${city} · ${first} — ${lastP}`;
    const pts = (s.points || []).map(p => ({ t: String(p.t).slice(0, 4), v: p.v }));
    Chart.render(el("cityChart"), {
      series: [{ name: city, points: pts, color: "#3d6b60" }],
      height: 286,
      zero: true,
      limit: limitOf(state.type, "annual") ? { v: limitOf(state.type, "annual"), label: "年均限值" } : null,
      xFormat: (t) => t,
      label: city + state.type + "年均序列",
    });
  }

  /* ------------------------------------------------------------------ */
  /* 城市：排名 + 覆盖率                                                 */
  /* ------------------------------------------------------------------ */

  async function loadCities() {
    const [rank, cov] = await Promise.all([
      AQ.ranking({
        year: state.year, type: state.type, limit: 12, min_days: 330,
        order: state.rankOrder === "worst" ? "desc" : "asc",
      }),
      AQ.coverage({ type: state.type }),
    ]);
    el("rankTitle").textContent = state.year + " 年 " + (state.rankOrder === "worst" ? "浓度最高" : "浓度最低");
    el("rankTh").textContent = state.year + " 年均";
    el("rankTable").querySelector("tbody").innerHTML = (rank.items || []).map((r, i) => `
      <tr>
        <td><span class="rank">${String(i + 1).padStart(2, "0")}</span><span class="name">${r.city}</span></td>
        <td class="n">${num(r.value)}</td>
        <td class="n">${r.days}</td>
      </tr>`).join("");
    el("rankNote").textContent = `样本 ${(rank.items || []).length} 城 · 有效天数 ≥ 330 · 口径 ${state.type}`;

    el("covTable").querySelector("tbody").innerHTML = (cov || []).slice().reverse().map(r => {
      const pct = r.valid_ratio;
      return `<tr>
        <td class="name">${r.year}</td>
        <td class="n">${r.cities}</td>
        <td><div class="bar-cell"><i style="width:${Math.max(2, Math.round(pct * 72))}px;background:${pct < 0.9 ? "var(--verm)" : "var(--ink)"}"></i><span>${(pct * 100).toFixed(1)}%</span></div></td>
      </tr>`;
    }).join("");
  }

  /* ------------------------------------------------------------------ */
  /* 判定：DID / 同比 DID                                                */
  /* ------------------------------------------------------------------ */

  async function runDid() {
    const payload = {
      treatment: el("didCity").value.trim() || "武汉",
      event: el("didDate").value || "2020-01-23",
      pre: Number(el("didPre").value) || 30,
      post: Number(el("didPost").value) || 30,
      metric: ["PM2.5", "PM10", "NO2", "SO2", "AQI"].includes(state.type) ? state.type : "PM2.5",
      placebos: 200,
      base_year: 2019,
      align: "cny",
    };
    el("didOut").innerHTML = '<p class="loading">重跑事件研究…</p>';
    try {
      if (el("didMode").value === "yoy") {
        const r = await AQ.yoyDid(payload);
        el("didOut").innerHTML = `
          <table>
            <tbody>
              <tr><td>本年 DID（${r.event}）</td><td class="n" style="color:var(--verm)">${f(r.did_current)}</td></tr>
              <tr><td>基年 DID（${r.base_event}）</td><td class="n">${f(r.did_base)}</td></tr>
              <tr><td>同比 DID（本年 − 基年）</td><td class="n" style="color:var(--verm);font-weight:600">${f(r.yoy_effect)}</td></tr>
              <tr><td>95% CI</td><td class="n">[${f(r.ci_low)}, ${f(r.ci_high)}]</td></tr>
              <tr><td>安慰剂 p（同区域 ${r.control_cities} 城）</td><td class="n">${f(r.placebo_p, 3)}</td></tr>
            </tbody>
          </table>
          <p class="note">${r.align} 对齐、处理组 ${r.treatment}、对照 ${r.control_cities} 城。
          本年 DID 与基年 DID 之差就是同比效应：基年不为 0 说明这个窗口本身有系统变化，
          扣掉它之后剩下的部分，才是与"死城般的封控"绑定在一起的那部分变化。</p>`;
      } else {
        const r = await AQ.did(payload);
        el("didOut").innerHTML = `
          <table>
            <tbody>
              <tr><td>DID 估计</td><td class="n" style="color:var(--verm);font-weight:600">${f(r.effect)}</td></tr>
              <tr><td>95% CI</td><td class="n">[${f(r.ci_low)}, ${f(r.ci_high)}]</td></tr>
              <tr><td>相对事件前水平</td><td class="n">${f(r.effect_pct)}%</td></tr>
              <tr><td>安慰剂 p</td><td class="n">${f(r.placebo_p, 3)}</td></tr>
              <tr><td>对照城市数</td><td class="n">${r.control_cities}</td></tr>
            </tbody>
          </table>
          <p class="note">处理组 ${r.treatment}；前窗 ${r.pre} 天、后窗 ${r.post} 天。p 不小于 0.05 时不能拒绝"与全国同步趋势无差异"。</p>`;
      }
    } catch (err) {
      el("didOut").innerHTML = `<p class="err">${err.message}</p>`;
    }
  }

  /* ------------------------------------------------------------------ */
  /* 逐时                                                                */
  /* ------------------------------------------------------------------ */

  async function runHourly() {
    const city = el("hourCity").value || state.hourCity;
    const date = el("hourDate").value;
    state.hourCity = city;
    el("hourMeta").textContent = `${city} · ${date || "最新"}`;
    el("hourChart").innerHTML = '<p class="loading">读取逐小时记录…</p>';
    try {
      const h = await AQ.hourly({ city, type: state.type, date });
      const year = (date || h.date || "").slice(0, 4);
      let prof = null;
      try { prof = await AQ.profile({ city, year, type: state.type }); } catch (_) { prof = null; }

      const pts = h.points.map(p => ({ t: p.t, v: p.v }));
      const series = [{ name: "当日", points: pts, color: "#2b4c78" }];
      if (prof && prof.points) {
        const map = Object.fromEntries(prof.points.map(p => [p.t, p.v]));
        series.push({ name: "全年均值", points: pts.map(p => ({ t: p.t, v: map[p.t] })), color: "#7b7265", dash: true });
      }
      Chart.render(el("hourChart"), {
        series,
        height: 264,
        limit: limitOf(state.type, "daily") ? { v: limitOf(state.type, "daily"), label: "日均限值" } : null,
        xFormat: (t) => t,
        label: city + " 逐小时浓度",
      });

      const vals = pts.map(p => p.v).filter(Number.isFinite);
      const limit = limitOf(state.type, "daily");
      const ok = limit ? vals.filter(v => v <= limit).length : null;
      el("hourStats").innerHTML = `<tr>
        <td class="n">${num(vals.length ? Math.max(...vals) : null)}</td>
        <td class="n">${num(vals.length ? Math.min(...vals) : null)}</td>
        <td class="n">${num(vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null)}</td>
        <td class="n">${24 - vals.length}</td>
      </tr>`;
      if (ok !== null) {
        el("hourGaugeV").textContent = ok + " / " + 24;
        el("hourGaugeBar").style.width = (ok / 24) * 100 + "%";
      } else {
        el("hourGaugeV").textContent = "—";
        el("hourGaugeBar").style.width = "0";
      }
    } catch (err) {
      el("hourChart").innerHTML = `<p class="err">${err.message}</p>`;
    }
  }

  /* ------------------------------------------------------------------ */
  /* 预报                                                                */
  /* ------------------------------------------------------------------ */

  async function runPredict() {
    const city = el("fcCity").value || state.city;
    el("fcMeta").textContent = city;
    el("fcChart").innerHTML = '<p class="loading">模型推理中…</p>';
    try {
      const r = await AQ.predict({ city, type: state.type });
      const short = (t) => t.slice(11, 16);
      Chart.render(el("fcChart"), {
        series: [
          { name: "预测", points: r.points.map(p => ({ t: short(p.t), v: p.v })), color: "#b3352a" },
          { name: "持续性", points: r.persistence.map(p => ({ t: short(p.t), v: p.v })), color: "#7b7265", dash: true },
        ],
        height: 264,
        limit: limitOf(state.type, "daily") ? { v: limitOf(state.type, "daily"), label: "日均限值" } : null,
        xFormat: (t) => t,
        label: city + " 24 小时预测",
      });
      const vals = r.points.map(p => p.v);
      const peak = Math.max(...vals), low = Math.min(...vals);
      el("fcMeta").textContent = `${city} · 起点 ${r.anchor.t} · RMSE ${f(r.metrics.rmse)} / 持续性 ${f(r.metrics.persistence_rmse)}`;
      el("fcStats").innerHTML = `<tr>
        <td class="n">${num(r.anchor.v)}</td>
        <td class="n">${num(peak)}</td>
        <td class="n">${num(low)}</td>
        <td class="n">${(r.metrics.skill * 100).toFixed(0)}%</td>
        <td class="n">${f(r.metrics.r2, 2)}</td>
      </tr>`;
      const limit = limitOf(state.type, "daily");
      if (limit) {
        const ok = vals.filter(v => v <= limit).length;
        el("fcGaugeV").textContent = ok + " / 24";
        el("fcGaugeBar").style.width = (ok / 24) * 100 + "%";
      }
      el("fcNote").textContent = `训练窗口 ${r.window ? r.window[0] + " — " + r.window[1] : "—"} · 回测 ${r.window ? "" : ""}` +
        `RMSE ${f(r.metrics.rmse)} vs 持续性 ${f(r.metrics.persistence_rmse)} · skill ${(r.metrics.skill * 100).toFixed(0)}% · R² ${f(r.metrics.r2, 2)}`;
    } catch (err) {
      el("fcChart").innerHTML = `<p class="err">${err.message}</p>`;
    }
  }

  /* ------------------------------------------------------------------ */
  /* 交互绑定                                                            */
  /* ------------------------------------------------------------------ */

  function wire() {
    el("fType").addEventListener("change", (e) => {
      state.type = e.target.value;
      loadOverview(); loadRegions(); loadCitySeries(); loadCities();
      el("hourChart").innerHTML = '<p class="loading">切换指标后重新查看</p>';
      el("fcChart").innerHTML = '<p class="loading">切换指标后点「预测」</p>';
    });
    el("fYear").addEventListener("change", (e) => { state.year = Number(e.target.value); loadCities(); });
    el("rankOrder").addEventListener("change", (e) => { state.rankOrder = e.target.value; loadCities(); });
    el("cityPick").addEventListener("change", loadCitySeries);
    el("hourRun").addEventListener("click", runHourly);
    el("fcRun").addEventListener("click", runPredict);
    el("didRun").addEventListener("click", runDid);
  }

  /* 滚动定位：当前区块在目录上留一道朱红短线 */
  function observeNav() {
    const links = Array.from(document.querySelectorAll("[data-nav]"));
    const map = new Map(links.map(a => [a.getAttribute("href").slice(1), a]));
    const io = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        links.forEach(a => a.removeAttribute("aria-current"));
        const link = map.get(entry.target.id);
        if (link) link.setAttribute("aria-current", "true");
      });
    }, { rootMargin: "-20% 0px -60% 0px", threshold: 0 });
    document.querySelectorAll("main section[id]").forEach(s => io.observe(s));
  }

  /* 首屏入场只编排一次：元素进入视口才落位 */
  function observeReveal() {
    const items = document.querySelectorAll(".reveal");
    if (!("IntersectionObserver" in window)) { items.forEach(i => i.classList.add("in")); return; }
    const io = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) { entry.target.classList.add("in"); io.unobserve(entry.target); }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.06 });
    items.forEach(i => io.observe(i));
  }

  boot().catch((err) => {
    el("metaLine").textContent = "后端未就绪：" + err.message;
    el("metaLine").classList.add("err");
  });
})();
