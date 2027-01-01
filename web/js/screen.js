/* 中国城市空气质量时空大数据分析系统 · 大屏交互
   纯原生 JS，无第三方依赖；所有数字来自后端 SQL，不造数。 */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

  const fmt = (v, d = 0) => (v === null || v === undefined || Number.isNaN(v) ? "—" : Number(v).toFixed(d));
  const fmtCompact = (v) => {
    if (v === null || v === undefined) return "—";
    if (v >= 1e8) return (v / 1e8).toFixed(2) + " 亿";
    if (v >= 1e4) return (v / 1e4).toFixed(1) + " 万";
    return String(v);
  };
  const WEEK = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
  const GRADES = [
    { text: "优", color: "#6fe0c4" },
    { text: "良", color: "#cfe08a" },
    { text: "轻度污染", color: "#f0c184" },
    { text: "中度污染", color: "#ff9b8c" },
    { text: "重度污染", color: "#b794f6" },
    { text: "严重污染", color: "#a06a8f" },
  ];
  const METRICS = [
    ["AQI", "AQI"], ["PM2.5", "PM2.5"], ["PM10", "PM10"],
    ["O3_8h", "臭氧"], ["NO2", "NO₂"], ["CO", "CO"],
  ];
  // 语义辅色：每个污染物一个固定色相，只用于该污染物的线/条/标签
  const POLL_HUES = {
    "PM2.5": "#ff9b8c", PM10: "#b794f6", SO2: "#7cc8ff",
    NO2: "#f0c184", "O3_8h": "#cbe88f", CO: "#79e2cd",
  };
  const REDUCE_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const aqiGrade = (value) => {
    if (value == null) return GRADES[0];
    if (value <= 50) return GRADES[0];
    if (value <= 100) return GRADES[1];
    if (value <= 150) return GRADES[2];
    if (value <= 200) return GRADES[3];
    if (value <= 300) return GRADES[4];
    return GRADES[5];
  };

  const state = {
    type: "AQI",
    date: null,          // 当前地图日期
    latest: null,        // 最新可用日期
    city: "北京",
    map: null,
    timeline: null,
    playing: false,
    section: "home",
    sort: "desc",
    query: "",
    reqId: 0,
  };

  const api = async (path, params = {}) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== null && v !== undefined && v !== ""));
    const url = `/api${path}${qs.toString() ? "?" + qs : ""}`;
    const res = await fetch(url, { headers: { Accept: "application/json" } });
    if (!res.ok) {
      let detail = res.statusText;
      try { detail = (await res.json()).detail || detail; } catch { /* ignore */ }
      throw new Error(detail);
    }
    return res.json();
  };

  /* ------------------------------------------------------------------ */
  /* 投影：墨卡托，把经纬度铺进 940×620 的地图画布                       */
  /* ------------------------------------------------------------------ */
  const MAP_W = 940, MAP_H = 620;
  const BOUNDS = { west: 73.4, east: 135.2, south: 17.6, north: 53.7 };
  // 墨卡托 y 换成"度"为单位，才能和经度共用同一个比例尺
  const merc = (lat) => (Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) * 180) / Math.PI;
  const x0 = BOUNDS.west, x1 = BOUNDS.east;
  const yTop = merc(BOUNDS.north), yBot = merc(BOUNDS.south);
  const PAD = 26;
  const sx = (MAP_W - PAD * 2) / (x1 - x0);
  const sy = (MAP_H - PAD * 2) / (yTop - yBot);
  const k = Math.min(sx, sy);
  const offX = PAD + ((MAP_W - PAD * 2) - (x1 - x0) * k) / 2;
  const offY = PAD + ((MAP_H - PAD * 2) - (yTop - yBot) * k) / 2;

  const project = ([lng, lat]) => [offX + (lng - x0) * k, offY + (yTop - merc(lat)) * k];

  const toPath = (geometry) => {
    const polys = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
    let d = "";
    for (const poly of polys) {
      for (const ring of poly) {
        ring.forEach((pt, i) => {
          const [x, y] = project(pt);
          d += `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`;
        });
        d += "Z";
      }
    }
    return d;
  };

  /* ------------------------------------------------------------------ */
  /* 地图渲染                                                            */
  /* ------------------------------------------------------------------ */
  const mapSvg = $("#mapSvg");
  const gProv = $("#mapProvinces");
  const gHeat = $("#mapHeat");
  const gBeam = $("#mapBeams");
  const gDots = $("#mapDots");
  const gFocus = $("#mapFocus");
  const tooltip = $("#tooltip");

  const ensureDefs = () => {
    const defs = mapSvg.querySelector("defs");
    if ($("#dotGrads", defs)) return;
    const wrap = document.createElementNS("http://www.w3.org/2000/svg", "g");
    wrap.setAttribute("id", "dotGrads");
    GRADES.forEach((g, i) => {
      const grad = document.createElementNS("http://www.w3.org/2000/svg", "radialGradient");
      grad.setAttribute("id", `dotG${i}`);
      const stop1 = document.createElementNS("http://www.w3.org/2000/svg", "stop");
      stop1.setAttribute("offset", "0%");
      stop1.setAttribute("stop-color", g.color);
      stop1.setAttribute("stop-opacity", ".95");
      const stop2 = document.createElementNS("http://www.w3.org/2000/svg", "stop");
      stop2.setAttribute("offset", "85%");
      stop2.setAttribute("stop-color", g.color);
      stop2.setAttribute("stop-opacity", ".18");
      grad.append(stop1, stop2);
      wrap.append(grad);
    });
    defs.append(wrap);
  };

  const renderProvinces = (featureCollection) => {
    const frag = document.createDocumentFragment();
    for (const feature of featureCollection.features || []) {
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", toPath(feature.geometry));
      path.setAttribute("fill", "rgba(150,172,225,.05)");
      path.setAttribute("stroke", "rgba(176,196,240,.20)");
      path.setAttribute("stroke-width", "0.8");
      path.dataset.province = feature.properties.name;
      frag.append(path);
    }
    gProv.append(frag);
  };

  const provinceFill = (value, limit) => {
    if (value == null) return "rgba(150,172,225,.05)";
    const ratio = Math.min(1.8, value / limit);
    return `rgba(168,190,250,${(0.035 + ratio * 0.105).toFixed(3)})`;
  };

  const renderMap = (map) => {
    state.map = map;
    const { cities, provinces, national, limit } = map;

    // 省份底色随省均值轻微加深，作为"热力底图"
    const provMap = Object.fromEntries(provinces.map((p) => [p.name, p.value]));
    $$("path", gProv).forEach((p) => {
      p.setAttribute("fill", provinceFill(provMap[p.dataset.province], limit));
    });

    // 轻量热力光斑：避免大范围泛光遮蔽城市分布
    const heat = cities.map((c) => {
      const [x, y] = project([c.lng, c.lat]);
      const r = 4 + Math.min(1.4, c.value / limit) * 9 + c.level * 0.8;
      return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}" fill="url(#dotG${Math.max(0, c.level)})" opacity=".16"/>`;
    }).join("");
    gHeat.innerHTML = heat;

    // 高值城市的细光柱（克制的 HUD 提示，不做射线扫描）
    const beams = cities.filter((c) => c.level >= 2).map((c) => {
      const [x, y] = project([c.lng, c.lat]);
      const h = 12 + c.level * 9;
      const color = GRADES[Math.max(0, c.level)].color;
      return `<line x1="${x.toFixed(1)}" y1="${(y - 4).toFixed(1)}" x2="${x.toFixed(1)}" y2="${(y - h).toFixed(1)}" stroke="${color}" stroke-opacity=".5" stroke-width="1"/>
              <circle cx="${x.toFixed(1)}" cy="${(y - h).toFixed(1)}" r="1.7" fill="${color}" fill-opacity=".85"/>`;
    }).join("");
    gBeam.innerHTML = beams;

    // 城市点：实心核心 + 很轻的光晕，保持 dense 数据下的边界
    gDots.innerHTML = cities.map((c) => {
      const [x, y] = project([c.lng, c.lat]);
      const r = 2.5 + Math.min(1.4, c.value / limit) * 2.5;
      const color = GRADES[Math.max(0, c.level)].color;
      return `<g class="city-dot" data-city="${c.name}" data-x="${x.toFixed(1)}" data-y="${y.toFixed(1)}">
        <circle class="halo" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${(r + 4).toFixed(1)}" fill="${color}" fill-opacity=".1" stroke="none"/>
        <circle class="core" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}"
          fill="${color}" fill-opacity=".94" stroke="rgba(13,20,15,.72)" stroke-width=".8"/>
        <circle class="hit" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${(r + 6).toFixed(1)}" fill="transparent" stroke="none"/>
      </g>`;
    }).join("");

    // 顶部指标
    $("#chipMean").textContent = fmt(national.mean, 1);
    $("#chipBad").textContent = national.bad;
    $("#chipWorst").textContent = `${national.worst.name} ${fmt(national.worst.value, 0)}`;
    $("#mapDate").textContent = map.date;
    $("#kpiDate").textContent = map.date;
    $("#kpiMean").textContent = fmt(national.mean, 1);
    $("#kpiUnit").textContent = state.type === "AQI" ? "AQI" : (state.type === "CO" ? "mg/m³" : "μg/m³");
    const gradeEl = $("#kpiGrade");
    if (state.type === "AQI") {
      const grade = aqiGrade(national.mean);
      gradeEl.textContent = `${grade.text} · 全国整体`;
      gradeEl.style.color = grade.color;
    } else {
      const metricLabel = METRICS.find(([key]) => key === state.type)?.[1] || state.type;
      gradeEl.textContent = `${metricLabel} · 全国日均`;
      gradeEl.style.color = "var(--ink-2)";
    }
    $("#kpiCities").textContent = national.cities;
    $("#kpiBad").textContent = national.bad;
    $("#kpiWorst").innerHTML = `${national.worst.name}<em>${fmt(national.worst.value, 0)}</em>`;
    $("#kpiBest").innerHTML = `${national.best.name}<em>${fmt(national.best.value, 0)}</em>`;
    $("#gradeNote").textContent = `限值 ${limit}`;

    // 六档等级占比条
    const counts = [0, 0, 0, 0, 0, 0];
    cities.forEach((c) => { counts[Math.max(0, Math.min(5, c.level))] += 1; });
    const total = cities.length || 1;
    $("#gradeBar").innerHTML = counts.map((n, i) =>
      n ? `<i style="width:${((n / total) * 100).toFixed(2)}%;background:${GRADES[i].color}" title="${GRADES[i].text} ${n}"></i>` : "").join("");

    if (state.date === null) state.date = map.date;
    if (state.latest === null) state.latest = map.latest;
    updateFocus();
  };

  const updateFocus = () => {
    const target = state.map?.cities.find((c) => c.name === state.city);
    if (!target) { gFocus.innerHTML = ""; return; }
    const [x, y] = project([target.lng, target.lat]);
    const color = GRADES[Math.max(0, target.level)].color;
    const width = Math.max(96, state.city.length * 13 + 58);
    const placeLeft = x > MAP_W - width - 34;
    const tagX = placeLeft ? x - width - 20 : x + 20;
    const tagY = Math.max(14, y - 42);
    const lineEndX = placeLeft ? tagX + width : tagX;
    const pulse = REDUCE_MOTION ? "" : '<animate attributeName="r" values="10;16;10" dur="3.2s" repeatCount="indefinite"/>';
    gFocus.innerHTML = `
      <circle cx="${x}" cy="${y}" r="12" fill="none" stroke="${color}" stroke-opacity=".85" stroke-width="1.1">${pulse}</circle>
      <circle cx="${x}" cy="${y}" r="3.2" fill="${color}" stroke="rgba(9,14,28,.85)" stroke-width="1"/>
      <line x1="${x + (placeLeft ? -7 : 7)}" y1="${y - 7}" x2="${lineEndX}" y2="${tagY + 14}" stroke="${color}" stroke-opacity=".42" stroke-width=".8"/>
      <g class="focus-tag" pointer-events="none">
        <rect x="${tagX}" y="${tagY}" width="${width}" height="28" rx="14" fill="rgba(16,23,41,.92)" stroke="${color}" stroke-opacity=".32" stroke-width=".8"/>
        <circle cx="${tagX + 13}" cy="${tagY + 14}" r="3" fill="${color}" stroke="none"/>
        <text x="${tagX + 23}" y="${tagY + 18}" fill="#eef4ff" stroke="none" font-size="11.5" font-family="Aptos, Segoe UI, sans-serif" font-weight="500">${state.city} · ${fmt(target.value, 0)}</text>
      </g>`;
  };

  /* 地图交互 */
  const stage = $("#mapStage");
  const showTip = (html, ev) => {
    const rect = stage.getBoundingClientRect();
    tooltip.innerHTML = html;
    tooltip.style.left = `${ev.clientX - rect.left}px`;
    tooltip.style.top = `${ev.clientY - rect.top}px`;
    tooltip.classList.add("show");
  };

  mapSvg.addEventListener("mousemove", (ev) => {
    const dot = ev.target.closest(".city-dot");
    if (!dot) {
      const prov = ev.target.closest("path[data-province]");
      if (prov && state.map) {
        const p = state.map.provinces.find((x) => x.name === prov.dataset.province);
        if (p) {
          showTip(`<b>${p.name}</b>
            <div class="row"><span>${state.type} 均值</span><span>${fmt(p.value, 1)}</span></div>
            <div class="row"><span>覆盖 / 超标</span><span>${p.cities} / ${p.bad}</span></div>`, ev);
          return;
        }
      }
      tooltip.classList.remove("show");
      return;
    }
    const city = state.map?.cities.find((c) => c.name === dot.dataset.city);
    if (!city) return;
    showTip(`<b>${city.name}</b>
      <div class="row"><span>${state.type}</span><span>${fmt(city.value, 1)}</span></div>
      <div class="row"><span>${city.province}</span><span style="color:${GRADES[Math.max(0, city.level)].color}">${city.grade}</span></div>`, ev);
  });
  mapSvg.addEventListener("mouseleave", () => tooltip.classList.remove("show"));
  mapSvg.addEventListener("click", (ev) => {
    const dot = ev.target.closest(".city-dot");
    if (dot) selectCity(dot.dataset.city);
  });

  /* ------------------------------------------------------------------ */
  /* 时间轴                                                              */
  /* ------------------------------------------------------------------ */
  const tlSvg = $("#tlSvg");
  const tlRange = $("#tlRange");

  const renderTimeline = (tl) => {
    state.timeline = tl;
    const pts = tl.points;
    if (!pts.length) return;
    const W = 900, H = 44;
    const vals = pts.map((p) => p.mean);
    const min = Math.min(...vals), max = Math.max(...vals);
    const span = Math.max(1, max - min);
    const X = (i) => (i / Math.max(1, pts.length - 1)) * W;
    const Y = (v) => H - 4 - ((v - min) / span) * (H - 10);
    const line = pts.map((p, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(p.mean).toFixed(1)}`).join("");
    const area = `${line}L${W},${H}L0,${H}Z`;
    tlSvg.innerHTML = `
      <defs><linearGradient id="tlArea" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#79e2cd" stop-opacity=".30"/>
        <stop offset="100%" stop-color="#79c8ff" stop-opacity="0"/>
      </linearGradient></defs>
      <path d="${area}" fill="url(#tlArea)" stroke="none"/>
      <path d="${line}" fill="none" stroke="#8fe9d8" stroke-opacity=".8" stroke-width="1.2"/>
      <line id="tlCursor" x1="0" y1="0" x2="0" y2="${H}" stroke="#dbe7ff" stroke-opacity=".6" stroke-width="1" stroke-dasharray="2 3"/>
      <circle id="tlDot" cx="0" cy="0" r="3.4" fill="#79e2cd"/>`;
    tlRange.max = String(pts.length - 1);
    $("#tlStart").textContent = pts[0].d;
    $("#tlEnd").textContent = pts[pts.length - 1].d;
    setTimelineIndex(pts.findIndex((p) => p.d === state.date));
  };

  const setTimelineIndex = (idx) => {
    const tl = state.timeline;
    if (!tl || !tl.points.length) return;
    const i = Math.max(0, Math.min(tl.points.length - 1, idx));
    tlRange.value = String(i);
    const p = tl.points[i];
    const cursor = $("#tlCursor"), dot = $("#tlDot");
    if (cursor && dot) {
      const x = (i / Math.max(1, tl.points.length - 1)) * 900;
      const vals = tl.points.map((q) => q.mean);
      const min = Math.min(...vals), max = Math.max(...vals);
      const y = 44 - 4 - ((p.mean - min) / Math.max(1, max - min)) * 34;
      cursor.setAttribute("x1", x); cursor.setAttribute("x2", x);
      dot.setAttribute("cx", x); dot.setAttribute("cy", y);
    }
    $("#tlDate").textContent = p.d;
    $("#tlWeek").textContent = `${WEEK[new Date(p.d + "T00:00:00").getDay()]} · 全国均值 ${fmt(p.mean, 1)}`;
  };

  tlRange.addEventListener("input", () => {
    const tl = state.timeline;
    if (!tl) return;
    const p = tl.points[Number(tlRange.value)];
    setTimelineIndex(Number(tlRange.value));
    if (p) scheduleDate(p.d);
  });

  let dateTimer = null;
  const scheduleDate = (date) => {
    clearTimeout(dateTimer);
    dateTimer = setTimeout(() => setDate(date), 140);
  };

  const playBtn = $("#playBtn");
  let timer = null;
  const togglePlay = () => {
    state.playing = !state.playing;
    playBtn.innerHTML = `<svg><use href="#i-${state.playing ? "pause" : "play"}"/></svg>`;
    if (state.playing) {
      const speed = Number($("#speedSel").value) || 450;
      timer = setInterval(() => {
        const tl = state.timeline;
        if (!tl) return;
        let i = Number(tlRange.value) + 1;
        if (i >= tl.points.length) i = 0;
        setTimelineIndex(i);
        setDate(tl.points[i].d, true);
      }, speed);
    } else {
      clearInterval(timer);
      timer = null;
    }
  };
  playBtn.addEventListener("click", togglePlay);

  /* ------------------------------------------------------------------ */
  /* 左列：列表 / 预警 / 报表                                            */
  /* ------------------------------------------------------------------ */
  const leftTitle = $("#leftTitle");
  const leftTag = $("#leftTag");
  const leftBody = $("#leftBody");

  const stationRow = (row, i) => `
    <div class="station-row ${row.name === state.city ? "is-active" : ""}" data-city="${row.name}">
      <span class="idx">${String(i + 1).padStart(2, "0")}</span>
      <span class="city">${row.name}<small>${row.province || "—"}</small></span>
      <span class="val" style="color:${GRADES[Math.max(0, row.level)]?.color || "#eaf5f2"}">
        ${fmt(row.value, 1)}<small>${row.grade}</small>
      </span>
    </div>`;

  const renderStations = async () => {
    const data = await api("/stations", { type: state.type, date: state.date, order: state.sort, limit: 24, q: state.query });
    leftTitle.textContent = state.section === "stations" ? "监测站点" : "监测站点";
    leftTag.textContent = state.sort === "desc" ? "浓度最高" : "浓度最低";
    leftBody.innerHTML = data.rows.map(stationRow).join("") || '<div class="empty">没有匹配的城市</div>';
  };

  const renderAlerts = async () => {
    const data = await api("/alerts", { date: state.date, limit: 30 });
    leftTitle.textContent = "预警城市";
    leftTag.textContent = `AQI>100 · ${data.total}`;
    leftBody.innerHTML = data.rows.length ? data.rows.map((r) => `
      <div class="alert-row" data-city="${r.name}">
        <div class="t">${r.name}<small>${r.province || "—"}</small></div>
        <div class="v" style="color:${r.color}">${fmt(r.value, 0)}<small>${r.grade}</small></div>
      </div>`).join("") : '<div class="empty">当日无超标城市</div>';
  };

  const renderReports = async () => {
    const data = await api("/reports");
    leftTitle.textContent = "报表与产物";
    leftTag.textContent = `${data.items.length} 个文件`;
    const sum = data.summary;
    leftBody.innerHTML = `
      <div class="kpi-cell" style="margin-bottom:8px">
        <span>${fmtCompact(sum.obs)}</span><label>小时观测 · ${fmtCompact(sum.days)} 天 · ${sum.cities} 城</label>
      </div>` + data.items.slice(0, 40).map((it) => `
      <div class="report-row">
        <a href="${it.url}" target="_blank" rel="noopener">${it.name}</a>
        <span>${it.kind} · ${(it.size / 1024).toFixed(0)}KB</span>
      </div>`).join("");
  };

  const renderProvincesPanel = async () => {
    const data = state.map || await api("/map", { type: state.type, date: state.date });
    leftTitle.textContent = "省份热力排行";
    leftTag.textContent = `${state.type} 均值`;
    leftBody.innerHTML = data.provinces.slice(0, 16).map((p, i) => `
      <div class="station-row" data-province="${p.name}">
        <span class="idx">${String(i + 1).padStart(2, "0")}</span>
        <span class="city">${p.name}<small>${p.cities} 城 · 超标 ${p.bad}</small></span>
        <span class="val">${fmt(p.value, 1)}<small>${state.type}</small></span>
      </div>`).join("");
  };

  const renderLeft = () => {
    const stationView = state.section === "home" || state.section === "stations";
    $("#sortBtn").hidden = !stationView;
    if (searchInput) searchInput.hidden = !stationView;
    if (state.section === "alerts") return renderAlerts();
    if (state.section === "reports") return renderReports();
    if (state.section === "analysis") return renderProvincesPanel();
    return renderStations();
  };

  /* 左栏城市选择 */
  document.addEventListener("click", (ev) => {
    const cityEl = ev.target.closest("[data-city]");
    if (cityEl && leftBody.contains(cityEl)) selectCity(cityEl.dataset.city);
  });

  /* ------------------------------------------------------------------ */
  /* 城市详情                                                            */
  /* ------------------------------------------------------------------ */
  const pollMax = { "PM2.5": 150, PM10: 300, SO2: 300, NO2: 160, "O3_8h": 300, CO: 8 };

  const renderCity = (d) => {
    $("#cityName").textContent = d.city;
    $("#cityProvince").textContent = d.province || "—";
    $("#cityDate").textContent = d.date;
    $("#cityAqi").textContent = fmt(d.value, 0);
    $("#cityGrade").textContent = d.grade.text;
    $("#cityGrade").style.color = d.grade.color;
    const ring = $("#aqiRing");
    const ratio = Math.max(0.02, Math.min(1, (d.value || 0) / 300));
    ring.style.strokeDashoffset = String(327 * (1 - ratio));
    ring.style.stroke = d.grade.color;
    $("#cityRank").innerHTML = `全国 <b>${d.rank ?? "—"}</b> / ${d.cities ?? "—"} 位`;
    $("#cityCov").textContent = `近 14 天有效 ${d.coverage14} 天`;
    $("#cityFootDate").textContent = `${state.type} · ${d.date}`;

    const w = d.weather;
    $("#wTemp").textContent = w ? `${fmt(w.temp, 1)}°` : "—";
    $("#wHum").textContent = w ? `${fmt(w.humidity, 0)}%` : "—";
    $("#wWind").textContent = w && w.wind != null ? `${fmt(w.wind, 0)}km/h` : "—";
    $("#wText").textContent = w ? w.text : "暂缺";

    const unit = (k) => (k === "CO" ? "mg/m³" : "μg/m³");
    const order = ["PM2.5", "PM10", "SO2", "NO2", "O3_8h", "CO"];
    $("#pollGrid").innerHTML = order.map((k) => {
      const item = d.pollutants[k];
      const v = item?.value;
      const pct = v == null ? 0 : Math.min(100, (v / (pollMax[k] || 100)) * 100);
      const over = item?.grade === "超标" || item?.grade === "明显超标" || item?.grade === "严重超标";
      const color = over ? "#ff9b8c" : (POLL_HUES[k] || "#79e2cd");
      const label = { "PM2.5": "PM2.5", PM10: "PM10", SO2: "SO₂", NO2: "NO₂", "O3_8h": "O₃ 8h", CO: "CO" }[k];
      return `<div class="poll">
        <div class="poll-top"><label style="color:${POLL_HUES[k] || "var(--ink-2)"}">${label}</label><b style="${over ? "color:#ff9b8c" : ""}">${fmt(v, k === "CO" ? 2 : 1)}<small>${unit(k)}</small></b></div>
        <div class="poll-bar"><i style="width:${pct.toFixed(1)}%;background:${color}"></i></div>
      </div>`;
    }).join("");

    drawSpark($("#citySpark"), d.spark.map((p) => p.v), d.grade.color);
    const vals = d.spark.map((p) => p.v).filter((v) => v != null);
    const delta = vals.length >= 2 ? vals.at(-1) - vals.at(-2) : null;
    $("#sparkHint").textContent = d.spark.length
      ? `较前日 ${delta == null ? "—" : (delta >= 0 ? "+" : "") + delta.toFixed(1)}`
      : "—";
  };

  const drawSpark = (svg, values, color = "#79e2cd") => {
    const W = 320, H = 70, pad = 4;
    const vals = values.filter((v) => v != null);
    if (vals.length < 2) { svg.innerHTML = ""; return; }
    const lastVal = [...values].reverse().find((v) => v != null);
    const min = Math.min(...vals), max = Math.max(...vals);
    const span = Math.max(1, max - min);
    const X = (i) => pad + (i / (values.length - 1)) * (W - pad * 2);
    const Y = (v) => H - pad - ((v - min) / span) * (H - pad * 2);
    const line = values.map((v, i) => (v == null ? null : `${i && values[i - 1] != null ? "L" : "M"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`)).filter(Boolean).join("");
    const area = `${line}L${X(values.length - 1)},${H}L${X(0)},${H}Z`;
    svg.innerHTML = `
      <line x1="0" y1="18" x2="${W}" y2="18" stroke="rgba(168,186,224,.075)" stroke-width=".8"/>
      <line x1="0" y1="35" x2="${W}" y2="35" stroke="rgba(168,186,224,.075)" stroke-width=".8"/>
      <line x1="0" y1="52" x2="${W}" y2="52" stroke="rgba(168,186,224,.075)" stroke-width=".8"/>
      <defs><linearGradient id="sparkFill" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="${color}" stop-opacity=".26"/>
        <stop offset="100%" stop-color="${color}" stop-opacity="0"/>
      </linearGradient></defs>
      <path d="${area}" fill="url(#sparkFill)" stroke="none"/>
      <path d="${line}" fill="none" stroke="${color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
      <circle cx="${X(values.length - 1)}" cy="${Y(lastVal)}" r="6" fill="${color}" fill-opacity=".1" stroke="none"/>
      <circle cx="${X(values.length - 1)}" cy="${Y(lastVal)}" r="2.8" fill="${color}" stroke="none"/>`;
  };

  const selectCity = async (city) => {
    state.city = city;
    updateFocus();
    $$(".station-row").forEach((el) => el.classList.toggle("is-active", el.dataset.city === city));
    try {
      const d = await api(`/city/${encodeURIComponent(city)}`, { type: state.type, date: state.date });
      renderCity(d);
    } catch (err) {
      $("#cityProvince").textContent = `加载失败：${err.message}`;
    }
  };

  /* ------------------------------------------------------------------ */
  /* 污染物趋势（4 条全国日均迷你折线）                                  */
  /* ------------------------------------------------------------------ */
  const TREND_METRICS = [["PM2.5", "PM2.5", "μg/m³"], ["PM10", "PM10", "μg/m³"], ["NO2", "NO₂", "μg/m³"], ["CO", "CO", "mg/m³"]];
  const trendSvg = $("#trendSvg");

  const renderTrend = async () => {
    const results = await Promise.all(TREND_METRICS.map(([key]) =>
      api("/timeline", { type: key, days: 30 }).catch(() => ({ points: [] }))));
    const W = 340, rowH = 33, padL = 46, padR = 42;
    let inner = "";
    TREND_METRICS.forEach(([key, label, unit], idx) => {
      const pts = results[idx].points || [];
      const y0 = idx * rowH + 6;
      if (pts.length < 2) return;
      const hue = POLL_HUES[key] || "#79e2cd";
      const vals = pts.map((p) => p.mean);
      const min = Math.min(...vals), max = Math.max(...vals);
      const span = Math.max(0.5, max - min);
      const X = (i) => padL + (i / (pts.length - 1)) * (W - padL - padR);
      const Y = (v) => y0 + rowH - 9 - ((v - min) / span) * (rowH - 14);
      const line = pts.map((p, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(p.mean).toFixed(1)}`).join("");
      inner += `
        <text x="0" y="${y0 + 12}" fill="${hue}" fill-opacity=".92" font-size="10.5" letter-spacing=".04em">${label}</text>
        <path d="${line}" fill="none" stroke="${hue}" stroke-opacity=".85" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>
        <circle cx="${X(pts.length - 1)}" cy="${Y(vals.at(-1))}" r="2.2" fill="${hue}" stroke="none"/>
        <text x="${W - 2}" y="${y0 + 12}" fill="#f1f5fc" font-size="11" text-anchor="end" font-family="Bahnschrift, sans-serif">${fmt(vals.at(-1), key === "CO" ? 2 : 1)}</text>
        <text x="${W - 2}" y="${y0 + 24}" fill="rgba(139,151,174,.92)" font-size="8" text-anchor="end">${unit}</text>`;
      if (idx) inner += `<line x1="${padL}" y1="${y0 - 2}" x2="${W - padR}" y2="${y0 - 2}" stroke="rgba(255,255,255,.05)"/>`;
    });
    trendSvg.innerHTML = inner;
  };

  /* ------------------------------------------------------------------ */
  /* 顶栏 / 指标切换 / 日期                                               */
  /* ------------------------------------------------------------------ */
  const setType = async (type) => {
    state.type = type;
    $$("#metricSeg button").forEach((b) => b.classList.toggle("on", b.dataset.type === type));
    await refreshAll();
  };

  const renderMetricSeg = () => {
    $("#metricSeg").innerHTML = METRICS.map(([key, label]) =>
      `<button data-type="${key}" class="${key === state.type ? "on" : ""}">${label}</button>`).join("");
    $$("#metricSeg button").forEach((b) => b.addEventListener("click", () => setType(b.dataset.type)));
  };

  const setDate = async (date, fromPlay = false) => {
    if (!date || date === state.date) return;
    state.date = date;
    $("#topDate").value = date;
    await Promise.all([refreshMap(), fromPlay ? Promise.resolve() : refreshLeft()]);
    selectCity(state.city);
  };

  /* ------------------------------------------------------------------ */
  /* 数据刷新                                                            */
  /* ------------------------------------------------------------------ */
  const withLoading = async (fn) => {
    const box = $("#mapLoading");
    box.classList.add("show");
    try { return await fn(); } finally { box.classList.remove("show"); }
  };

  const refreshMap = async () => {
    const id = ++state.reqId;
    try {
      const map = await withLoading(() => api("/map", { type: state.type, date: state.date }));
      if (id !== state.reqId) return;
      renderMap(map);
      if (state.latest === null) state.latest = map.latest;
    } catch (err) {
      console.error("map failed", err);
    }
  };

  const refreshLeft = async () => { try { await renderLeft(); } catch (err) { console.error(err); } };

  const refreshAll = async () => {
    await refreshMap();
    refreshLeft();
    renderTrend();
    selectCity(state.city);
    if (state.section === "analysis") renderProvincesPanel();
  };

  /* ------------------------------------------------------------------ */
  /* AI 助手                                                             */
  /* ------------------------------------------------------------------ */
  const aiLog = $("#aiLog");
  const pushMsg = (text, me = false, table = null) => {
    const div = document.createElement("div");
    div.className = `ai-msg${me ? " me" : ""}`;
    div.textContent = text;
    if (table?.rows?.length) {
      const tbl = document.createElement("table");
      tbl.innerHTML = table.rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("");
      div.append(tbl);
    }
    aiLog.append(div);
    aiLog.scrollTop = aiLog.scrollHeight;
  };

  const askAI = async (question) => {
    pushMsg(question, true);
    try {
      const r = await api("/ask", { q: question });
      pushMsg(r.answer, false, r.table);
      if (r.city) selectCity(r.city);
    } catch (err) {
      pushMsg(`暂时答不上来：${err.message}`);
    }
  };

  $("#aiForm").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const q = $("#aiInput").value.trim();
    if (!q) return;
    $("#aiInput").value = "";
    askAI(q);
  });

  const CHIPS = ["今天全国 AQI 多少", "PM2.5 最差的城市", "近 30 天趋势", "哪些城市在预警"];
  $("#aiChips").innerHTML = CHIPS.map((c) => `<button>${c}</button>`).join("");
  $$("#aiChips button").forEach((b) => b.addEventListener("click", () => askAI(b.textContent)));

  /* ------------------------------------------------------------------ */
  /* 导航                                                                */
  /* ------------------------------------------------------------------ */
  const sectionTitles = { home: "监测站点", stations: "监测站点", analysis: "省份热力排行", alerts: "预警城市", reports: "报表与产物" };
  $$(".rail-btn").forEach((btn) => btn.addEventListener("click", async () => {
    state.section = btn.dataset.section;
    $$(".rail-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
    if (state.section === "analysis") document.body.classList.add("focus-map");
    else document.body.classList.remove("focus-map");
    await renderLeft();
    leftTitle.textContent = sectionTitles[state.section] || "监测站点";
  }));

  /* 搜索：仅在监测站点页显示 */
  let searchInput = null;
  const ensureSearch = () => {
    if (searchInput) return;
    searchInput = document.createElement("input");
    searchInput.type = "search";
    searchInput.placeholder = "搜索城市或省份…";
    searchInput.setAttribute("aria-label", "搜索城市或省份");
    searchInput.className = "station-search";
    searchInput.addEventListener("input", () => {
      state.query = searchInput.value.trim();
      clearTimeout(searchInput._t);
      searchInput._t = setTimeout(() => renderStations(), 220);
    });
    leftBody.before(searchInput);
  };

  /* ------------------------------------------------------------------ */
  /* 启动                                                                */
  /* ------------------------------------------------------------------ */
  const boot = async () => {
    ensureDefs();
    renderMetricSeg();
    ensureSearch();
    $("#sortBtn").addEventListener("click", () => {
      state.sort = state.sort === "desc" ? "asc" : "desc";
      renderStations().catch((err) => console.error("station sort failed", err));
    });
    $("#topDate").addEventListener("change", (ev) => setDate(ev.target.value));
    $("#resetBtn").addEventListener("click", async () => {
      state.date = null;
      await refreshAll();
    });
    $("#cityLatest").addEventListener("click", async () => {
      state.date = null;
      $("#topDate").value = "";
      await refreshAll();
    });
    $("#speedSel").addEventListener("change", () => {
      if (state.playing) { togglePlay(); togglePlay(); }
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && state.playing) togglePlay();
    });

    const [chinaGeo, meta] = await Promise.all([
      api("/geo/china").catch(() => ({ features: [] })),
      api("/meta").catch(() => null),
    ]);
    renderProvinces(chinaGeo);
    if (meta) {
      $("#topRange").textContent = `${meta.date_min} 至 ${meta.date_max}`;
      $("#topRows").textContent = `${fmtCompact(meta.obs_rows)} 小时观测 · ${fmtCompact(meta.daily_rows)} 城市-日`;
      $("#mapSub").textContent = `${meta.date_min} 至 ${meta.date_max} · ${fmtCompact(meta.obs_rows)} 小时观测`;
      state.latest = meta.date_max;
    }

    const tl = await api("/timeline", { type: "AQI", days: 180 }).catch(() => null);
    if (tl) {
      state.date = tl.latest;
      renderTimeline(tl);
      $("#topDate").value = tl.latest;
      $("#mapDate").textContent = tl.latest;
    }
    await refreshMap();
    await Promise.all([refreshLeft(), renderTrend()]);
    await selectCity(state.city);
    $("#tlDate").textContent = state.date || "—";
  };

  boot().catch((err) => {
    console.error(err);
    $("#mapSub").textContent = `初始化失败：${err.message}`;
  });
})();


