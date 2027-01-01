/* 图表：手写 SVG 折线。不引第三方库，离线可用；尺寸随版心变化，重绘一次即可。 */
(function () {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const registry = new WeakMap();

  function el(tag, attrs, parent) {
    const node = document.createElementNS(NS, tag);
    Object.entries(attrs || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null) node.setAttribute(k, v);
    });
    if (parent) parent.appendChild(node);
    return node;
  }

  function fmt(v, digits) {
    if (v === null || v === undefined || Number.isNaN(v)) return "—";
    const d = digits === undefined ? (Math.abs(v) >= 100 ? 0 : 1) : digits;
    return Number(v).toFixed(d);
  }

  /* 轴域贴着数据，刻度取 1/2/5 × 10^n，只画落在轴域内的刻度 */
  function scaleOf(lo, hi, count) {
    if (!Number.isFinite(lo) || !Number.isFinite(hi)) return { lo: 0, hi: 1, ticks: [0, 1] };
    if (hi - lo < 1e-9) { hi = lo + 1; }
    const raw = (hi - lo) / Math.max(1, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const norm = raw / mag;
    const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10) * mag;
    const ticks = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step / 1000; v += step) {
      ticks.push(Number(v.toFixed(10)));
    }
    if (!ticks.length) ticks.push(Number(lo.toFixed(6)));
    return { lo, hi, ticks, step };
  }

  function measure(host) {
    const w = host.clientWidth || host.parentElement.clientWidth || 640;
    return Math.max(280, Math.round(w));
  }

  function draw(host, spec) {
    if (!host) return;
    const width = measure(host);
    const height = spec.height || 260;
    const pad = { l: 44, r: spec.limit ? 48 : 16, t: 14, b: 26 };
    const series = (spec.series || []).filter(s => s && s.points && s.points.length);
    host.classList.add("chart");

    host.innerHTML = "";
    if (!series.length) {
      const p = document.createElement("p");
      p.className = "loading";
      p.textContent = spec.empty || "暂无数据";
      host.appendChild(p);
      return;
    }

    const n = series[0].points.length;
    const values = [];
    series.forEach(s => s.points.forEach(p => { if (Number.isFinite(p.v)) values.push(p.v); }));
    let lo = Math.min(...values);
    let hi = Math.max(...values);
    if (spec.limit && Number.isFinite(spec.limit.v)) {
      lo = Math.min(lo, spec.limit.v);
      hi = Math.max(hi, spec.limit.v);
    }
    if (spec.zero === true) lo = 0;
    const padV = (hi - lo) * 0.1 || 1;
    const scale = scaleOf(spec.zero === true ? 0 : lo - padV, hi + padV, 4);

    const iw = width - pad.l - pad.r;
    const ih = height - pad.t - pad.b;
    const x = (i) => pad.l + (n === 1 ? iw / 2 : (i / (n - 1)) * iw);
    const y = (v) => pad.t + ih - ((v - scale.lo) / (scale.hi - scale.lo)) * ih;

    const svg = el("svg", {
      viewBox: `0 0 ${width} ${height}`,
      width: width,
      height: height,
      role: "img",
      "aria-label": spec.label || "折线图",
    }, host);

    /* 横向发丝线 + 纵轴刻度 */
    const grid = el("g", { class: "grid" }, svg);
    const axis = el("g", { class: "axis" }, svg);
    scale.ticks.forEach(t => {
      el("line", { x1: pad.l, x2: pad.l + iw, y1: y(t), y2: y(t) }, grid);
      const label = el("text", { x: pad.l - 8, y: y(t) + 3.5, "text-anchor": "end" }, axis);
      const digits = scale.step >= 1 ? 0 : Math.abs(t) < 10 ? 1 : 0;
      label.textContent = fmt(t, digits);
    });

    /* 横轴标签：抽稀到 5–7 个 */
    const labels = series[0].points.map(p => p.t);
    const tickCount = spec.xTicks || (width < 480 ? 4 : 6);
    const every = Math.max(1, Math.ceil(n / tickCount));
    labels.forEach((t, i) => {
      if (i % every !== 0 && i !== n - 1) return;
      const label = el("text", { x: x(i), y: height - 8, "text-anchor": i === 0 ? "start" : i === n - 1 ? "end" : "middle" }, axis);
      label.textContent = spec.xFormat ? spec.xFormat(t) : t;
    });

    /* 限值线 —— 全站唯一的签名动作 */
    if (spec.limit && Number.isFinite(spec.limit.v)) {
      const ly = y(spec.limit.v);
      if (ly > pad.t && ly < pad.t + ih) {
        el("line", { class: "limit", x1: pad.l, x2: pad.l + iw, y1: ly, y2: ly }, svg);
        const cap = el("text", { class: "limit-label", x: pad.l + iw + 6, y: ly + 3 }, svg);
        cap.textContent = spec.limit.label || "限值";
      }
    }

    /* 数据线 */
    series.forEach((s) => {
      const pts = s.points.filter(p => Number.isFinite(p.v));
      if (!pts.length) return;
      let d = "";
      s.points.forEach((p, i) => {
        if (!Number.isFinite(p.v)) { d += " M"; return; }
        d += (d === "" || d.endsWith("M") ? "M" : "L") + x(i).toFixed(1) + " " + y(p.v).toFixed(1) + " ";
      });
      el("path", {
        class: "series",
        d: d.trim(),
        stroke: s.color,
        "stroke-dasharray": s.dash ? "4 4" : null,
        "stroke-linejoin": "round",
        "stroke-linecap": "round",
        opacity: s.opacity === undefined ? 1 : s.opacity,
      }, svg);
      if (!s.dash && n <= 40) {
        s.points.forEach((p, i) => {
          if (!Number.isFinite(p.v)) return;
          el("circle", { class: "dot", cx: x(i), cy: y(p.v), r: 2.2, fill: s.color }, svg);
        });
      }
    });

    /* 悬停十字线 + 提示 */
    const cross = el("g", { class: "cross", style: "opacity:0" }, svg);
    const vline = el("line", { y1: pad.t, y2: pad.t + ih }, cross);
    const marks = series.map(s => el("circle", { r: 3, fill: s.color }, cross));

    const tip = document.createElement("div");
    tip.className = "tip";
    host.appendChild(tip);

    const hit = el("rect", {
      x: pad.l - 6, y: pad.t, width: iw + 12, height: ih, fill: "transparent",
      style: "cursor:crosshair",
    }, svg);

    const show = (event) => {
      const box = svg.getBoundingClientRect();
      const px = ((event.clientX - box.left) / box.width) * width;
      let idx = Math.round(((px - pad.l) / iw) * (n - 1));
      idx = Math.max(0, Math.min(n - 1, idx));
      const cx = x(idx);
      vline.setAttribute("x1", cx);
      vline.setAttribute("x2", cx);
      series.forEach((s, k) => {
        const p = s.points[idx];
        if (!p || !Number.isFinite(p.v)) { marks[k].setAttribute("opacity", 0); return; }
        marks[k].setAttribute("opacity", s.dash ? 0.75 : 1);
        marks[k].setAttribute("cx", cx);
        marks[k].setAttribute("cy", y(p.v));
      });
      cross.style.opacity = 1;
      const title = spec.xFormat ? spec.xFormat(series[0].points[idx].t) : series[0].points[idx].t;
      tip.innerHTML = "<b>" + title + "</b><br>" + series.map(s => {
        const p = s.points[idx];
        return (s.name || "") + " " + (p && Number.isFinite(p.v) ? fmt(p.v) : "—");
      }).join("<br>");
      const hostBox = host.getBoundingClientRect();
      tip.style.left = (event.clientX - hostBox.left) + "px";
      tip.style.top = Math.max(14, event.clientY - hostBox.top - 6) + "px";
      tip.classList.add("on");
    };

    hit.addEventListener("mousemove", show);
    hit.addEventListener("mouseleave", () => {
      cross.style.opacity = 0;
      tip.classList.remove("on");
    });
    hit.addEventListener("touchmove", (e) => { if (e.touches[0]) show(e.touches[0]); }, { passive: true });
  }

  function render(host, spec) {
    if (!host) return;
    registry.set(host, spec);
    draw(host, spec);
    if (!host.__wired) {
      host.__wired = true;
      let timer = null;
      const ro = new ResizeObserver(() => {
        clearTimeout(timer);
        timer = setTimeout(() => {
          const latest = registry.get(host);
          if (latest) draw(host, latest);
        }, 120);
      });
      ro.observe(host);
    }
  }

  window.Chart = { render, fmt };
})();
