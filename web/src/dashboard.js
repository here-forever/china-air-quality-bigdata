/* ═══════════════════════════════════════════════════════════════════
   岚序 Lanxu — 全国空气质量值班台
   Plain JavaScript. No libraries. Motion uses the Web Animations API.
   Data: the inlined JSON snapshot rendered by scripts/ui/build_dashboard.py.
   ═══════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const EASE = 'cubic-bezier(.22,1,.36,1)';
  const NS = 'http://www.w3.org/2000/svg';
  const DATA = JSON.parse($('#lanxuData').textContent);
  const N = DATA.cities.length;
  const SNAP = DATA.snapshot || '2026-12-11';
  const SNAP_MD = SNAP.slice(5).replace('-', '.');
  const motionOK = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const STILL = new URLSearchParams(location.search).has('still') || !motionOK;

  const GC = {
    '优': '#a6c0a4',
    '良': '#e5c17f',
    '轻度污染': '#e59a63',
    '中度污染': '#d57a56',
    '重度污染': '#b75e46',
    '严重污染': '#8e473a'
  };
  const GRADE_ORDER = ['优', '良', '轻度污染', '中度污染', '重度污染', '严重污染'];

  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const num1 = v => (Math.round((+v || 0) * 10) / 10).toFixed(1);
  const r2 = v => Math.round(v * 100) / 100;
  const pad2 = n => String(n).padStart(2, '0');
  const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  const shortDate = s => (s ? String(s).slice(5) : '');
  const cssUnit = () => {
    const m = window.matchMedia('(max-width:820px), (max-aspect-ratio:4/5)').matches;
    return m ? Math.min(window.innerWidth, 520) / 430 : Math.min(window.innerWidth / 1440, window.innerHeight / 900);
  };
  const isMobile = () => window.matchMedia('(max-width:820px), (max-aspect-ratio:4/5)').matches;
  const fmtPct = p => (Math.round(p * 100) / 100) + '%';
  const svgEl = (tag, attrs) => {
    const e = document.createElementNS(NS, tag);
    if (attrs) Object.keys(attrs).forEach(k => e.setAttribute(k, attrs[k]));
    return e;
  };
  function lerpHex(a, b, t) {
    const pa = [parseInt(a.slice(1, 3), 16), parseInt(a.slice(3, 5), 16), parseInt(a.slice(5, 7), 16)];
    const pb = [parseInt(b.slice(1, 3), 16), parseInt(b.slice(3, 5), 16), parseInt(b.slice(5, 7), 16)];
    return 'rgb(' + pa.map((v, i) => Math.round(v + (pb[i] - v) * t)).join(',') + ')';
  }

  /* ───────────── Reference maps ───────────── */
  const cityByName = new Map(DATA.cities.map(c => [c.n, c]));
  const provByFull = new Map(DATA.provinces.map(p => [p.n, p]));
  const sortedBad = DATA.alerts.slice().sort((a, b) => b.value - a.value);
  const ranked = DATA.cities.slice().sort((a, b) => b.aqi - a.aqi || a.n.localeCompare(b.n));
  const rankBySort = new Map(ranked.map((c, i) => [c.n, i + 1]));
  const rankFor = name => (DATA.details[name] && DATA.details[name].rank) || rankBySort.get(name) || 1;
  const PRIMARY = (sortedBad[0] && sortedBad[0].name) || '石河子';
  const TOP_BAD = sortedBad.slice(0, 11);
  const BAD_COUNT = DATA.alerts.length;
  const goodCount = DATA.cities.filter(c => c.aqi <= 100).length;
  const goodRate = goodCount / N * 100;
  const meanOf = key => DATA.cities.reduce((s, c) => s + (+c[key] || 0), 0) / N;
  const pmMean = DATA.national.pm25 != null ? +DATA.national.pm25 : meanOf('pm25');
  const PEAK_MONTH = DATA.monthly.aqi.reduce((best, v, i, arr) => (v != null && v > arr[best] ? i : best), 0);
  const groupMap = new Map();
  DATA.alerts.forEach(a => {
    const s = shortProv(a.province);
    if (!groupMap.has(s)) groupMap.set(s, []);
    groupMap.get(s).push(a);
  });
  const groupEntries = Array.from(groupMap.entries()).sort((a, b) => b[1].length - a[1].length);
  const groupColors = ['#f2b25c', '#c98a3a', '#f6ead8'];
  const GROUPS = [];
  groupEntries.slice(0, Math.max(0, groupEntries.length - 1)).slice(0, 2).forEach(([key, arr]) => {
    GROUPS.push({ key, count: arr.length, cities: arr.map(a => a.name), color: groupColors[GROUPS.length] });
  });
  if (groupEntries.length > 2) {
    const rest = groupEntries.slice(2).reduce((m, e) => m.concat(e[1]), []);
    GROUPS.push({ key: '其他', count: rest.length, cities: rest.map(a => a.name), color: groupColors[2] });
  }
  function shortProv(p) {
    const hit = provByFull.get(p);
    if (hit) return hit.s;
    return String(p || '').replace(/(维吾尔自治区|回族自治区|壮族自治区|特别行政区|自治区|省|市)$/, '');
  }
  function regionOfProv(p) {
    const hit = provByFull.get(p);
    return hit && hit.r ? hit.r : '全国';
  }
  function colorFor(c) { return GC[c.g] || '#e59a63'; }
  function cityGroup(c) {
    if (!c || c.aqi <= 100) return null;
    const s = shortProv(c.p);
    return GROUPS.some(g => g.key === s) ? s : '其他';
  }
  function groupByName(name) { const c = cityByName.get(name); return c ? cityGroup(c) : null; }
  const ALIASES = {
    '石河子': 'shihezi shz', '北京': 'beijing bj', '汕尾': 'shanwei sw', '许昌': 'xuchang xc',
    '菏泽': 'heze hz', '昌吉州': 'changji', '五家渠': 'wujiaqu', '阿克苏地区': 'akesu', '吐鲁番地区': 'tulufan'
  };

  /* ───────────── State & element handles ───────────── */
  let introActive = document.documentElement.classList.contains('intro');
  let introStarted = false;
  let introAnims = [];
  let introTimeouts = [];
  let pingAnim = null;
  let ambientAnims = [];
  let resizeRaf = 0;
  let litTicks = [];
  let arcs = [];
  let groupsMeta = GROUPS;
  let infoBtn = null;
  let reviewToken = 0;
  let reviewTimers = [];
  let reviewAnims = [];
  let liveTimer = 0;
  let desktopSearch = null;
  let dialogSearch = null;

  const state = {
    selected: PRIMARY,
    open: false,
    reviewed: new Set(),
    issued: new Set(),
    ops: { orders: [], events: [] },
    opsLoaded: false,
    opsError: '',
    brief: null,
    issueBusy: false,
    cityFile: null,
    inProgress: null,
    metric: 'aqi',
    trendBase: PEAK_MONTH,
    trendSel: PEAK_MONTH,
    limit: false,
    wash: true,
    borders: true,
    feed: [],
    introDone: !introActive
  };

  const el = {};
  ['app', 'map', 'world', 'plate', 'wash', 'mistA', 'mistB', 'overlay', 'provs', 'citydots', 'markers',
    'chips', 'chipWash', 'chipBorders', 'searchForm', 'q', 'searchRes', 'msearch', 'bell', 'profile', 'profileMenu',
    'detail', 'dplate', 'dChip', 'dChipTxt', 'dCoords', 'dClose', 'dCity', 'dRank', 'dProv', 'dRankMini', 'dVal',
    'dNote', 'dPm25', 'dPm10', 'dO3', 'dTrend', 'go', 'goA', 'goB', 'goBText', 'ov', 'ovMeta', 'expand',
    'tileAqi', 'tileBad', 'tilePm', 'tileGood', 'ovAqi', 'ovAqiChip', 'aqiSvg', 'aqiClip', 'aqiLine', 'aqiArea',
    'badCount', 'badChip', 'lolliSvg', 'limitlab', 'ovPm', 'pmChip', 'pmClip', 'pmLine', 'pmArea', 'pmDots',
    'gaugeSvg', 'goodVal', 'goodSub', 'wo', 'woNo', 'woCity', 'woGrade', 'woRegion', 'woProgress', 'woStep',
    'woProgLab', 'woSegs', 'woSteps', 'feed', 'feedList', 'allAlerts', 'feedBadge', 'comp', 'compLegend',
    'donut', 'donutTotal', 'trend', 'trendSub', 'metricDd', 'metricBtn', 'metricLab', 'metricMenu', 'limitBtn',
    'ycol', 'plot', 'grid', 'bars', 'limline', 'limLab', 'ttip', 'xaxis', 'rail', 'act', 'hi', 'infoPop', 'live',
    'dlgAlerts', 'alertsList', 'dlgAlertsSub', 'dlgMethod', 'mqRmse', 'mqCons', 'mqImp', 'mqDid', 'dlgOverview',
    'ovDlgBody', 'dlgSearch', 'msForm', 'q2', 'searchRes2', 'ovgrid', 'trendFrame', 'mapReset',
    'zoomCtl', 'zoomIn', 'zoomOut', 'zoomPct'].forEach(id => { el[id] = document.getElementById(id); });
  ['dFile', 'goBIcon', 'ledgerBtn', 'ledgerCount', 'menuLedgerCount', 'dlgBrief', 'briefTitle', 'briefSub', 'briefStatus',
    'briefBody', 'briefHint', 'briefDownload', 'briefIssue', 'briefCloseS', 'dlgLedger', 'ledgerSub', 'ledgerBody',
    'dlgCityFile', 'cfTitle', 'cfSub', 'cfTabYear', 'cfTabDay', 'cfHint', 'cfBody', 'cfFoot'].forEach(id => { el[id] = document.getElementById(id); });
  el.brandgroup = $('.brandgroup');
  el.usergroup = $('.usergroup');
  el.woProg = $('.woprog');
  el.woLab = $('#woProgLab .woprog-lab');
  el.lolliBox = $('.lolli-box');
  el.dialogs = $$('dialog.dlg');

  const ANNOUNCE = msg => {
    if (!el.live) return;
    window.clearTimeout(liveTimer);
    el.live.textContent = '';
    liveTimer = window.setTimeout(() => { el.live.textContent = msg; }, 30);
  };

  /* ───────────── Map geometry ───────────── */
  const cityXY = c => ({ x: c.x != null ? c.x : 385 + (c.lng - 70) * 12.5, y: c.y != null ? c.y : 40 + (54.5 - c.lat) * 12.5 });

  function drawProvinces() {
    let html = '';
    DATA.geo.forEach(f => {
      let d = '';
      (f.r || []).forEach(ring => {
        ring.forEach((pt, i) => { d += (i ? 'L' : 'M') + r2(pt[0]) + ' ' + r2(pt[1]); });
        d += 'Z';
      });
      const bad = DATA.alerts.some(a => shortProv(a.province) === shortProv(f.n));
      html += '<path class="prov' + (bad ? ' bad' : '') + '" data-prov="' + esc(f.n) + '" d="' + d + '"/>';
    });
    el.provs.innerHTML = html;
  }

  function buildCityDots() {
    let html = '';
    DATA.cities.forEach(c => {
      const p = cityXY(c);
      const bad = c.aqi > 100;
      html += '<g class="cdotg' + (bad ? ' bad' : '') + '" data-city="' + esc(c.n) + '" transform="translate(' + r2(p.x) + ' ' + r2(p.y) + ')">' +
        '<circle class="cdot-hit" r="7"/><circle class="cdot" r="1.8"/>' +
        '<title>' + esc(c.n) + ' · AQI ' + num1(c.aqi) + ' · ' + esc(c.g) + '</title></g>';
    });
    el.citydots.innerHTML = html;
  }

  /* AQI concentration field: soft, clipped-grade colour blooms for every
     reporting city (stronger for exceedances), painted at a reduced raster
     and stretched so the result reads as haze rather than dots. The layer
     chip only fades this canvas via .off, so switching is instant. */
  function drawWash() {
    const cv = el.wash;
    if (!cv || !cv.getContext) return;
    const W = 960, H = 600;
    cv.width = W; cv.height = H;
    const ctx = cv.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, W, H);
    ctx.scale(W / 1440, H / 900);
    let clip = null;
    $$('#provs path').forEach(p => {
      const d = p.getAttribute('d');
      if (!d) return;
      try {
        const path = new Path2D(d);
        if (!clip) clip = new Path2D();
        clip.addPath(path);
      } catch (e) { /* older engines: draw without the land clip */ }
    });
    ctx.save();
    if (clip) ctx.clip(clip);
    ctx.globalCompositeOperation = 'screen';
    const RGB = {
      '优': [139, 177, 151], '良': [227, 187, 116], '轻度污染': [236, 145, 84],
      '中度污染': [214, 103, 67], '重度污染': [179, 83, 60], '严重污染': [143, 64, 52]
    };
    DATA.cities.forEach(c => {
      const p = cityXY(c);
      const t = clamp((c.aqi - 25) / 100, 0, 1);
      const col = RGB[c.g] || RGB['良'];
      const alpha = c.aqi <= 50 ? 0.022 : c.aqi <= 100 ? 0.034 + 0.042 * t : 0.16 + 0.10 * t;
      const rad = c.aqi <= 50 ? 54 : 62 + 26 * t;
      const grad = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, rad);
      grad.addColorStop(0, 'rgba(' + col[0] + ',' + col[1] + ',' + col[2] + ',' + alpha.toFixed(3) + ')');
      grad.addColorStop(0.48, 'rgba(' + col[0] + ',' + col[1] + ',' + col[2] + ',' + (alpha * 0.46).toFixed(3) + ')');
      grad.addColorStop(1, 'rgba(' + col[0] + ',' + col[1] + ',' + col[2] + ',0)');
      ctx.fillStyle = grad;
      ctx.beginPath(); ctx.arc(p.x, p.y, rad, 0, Math.PI * 2); ctx.fill();
    });
    ctx.restore();
  }

  function buildMarkers() {
    let html = '';
    DATA.featured.forEach((f, idx) => {
      const primary = f.n === PRIMARY;
      const delay = primary ? 650 : (idx === 1 ? 350 : 400);
      html += '<button class="marker rv' + (primary ? ' primary' : '') + '" type="button" data-city="' + esc(f.n) + '" data-city-open ' +
        'data-intro-delay="' + delay + '" style="left:' + r2(f.x / 1440 * 100) + '%;top:' + r2(f.y / 900 * 100) + '%;--gc:' + colorFor(f) + '" ' +
        'aria-label="' + esc(f.n) + '，AQI ' + num1(f.aqi) + '，' + esc(f.g) + '" aria-expanded="false" aria-controls="detail">' +
        (primary ? '<span class="ping" aria-hidden="true"></span>' : '') +
        '<span class="mstem" aria-hidden="true"></span><span class="mcore" aria-hidden="true"></span>' +
        '<span class="mpill"><span class="mdot" aria-hidden="true"></span><span class="mname">' + esc(f.n) + '</span>' +
        '<span class="msep" aria-hidden="true">·</span><span class="mgrade">' + esc(f.g) + '</span>' +
        '<span class="mcheck" aria-hidden="true"><svg class="ic" viewBox="0 0 24 24"><use href="#i-check"/></svg></span></span></button>';
    });
    el.markers.innerHTML = html;
  }

  /* ───────────── Overview: sparklines & gauge ───────────── */
  function smoothPath(pts) {
    if (!pts.length) return '';
    if (pts.length === 1) return 'M' + r2(pts[0].x) + ' ' + r2(pts[0].y);
    let d = 'M' + r2(pts[0].x) + ' ' + r2(pts[0].y);
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
      const c1x = p1.x + (p2.x - p0.x) / 6, c1y = p1.y + (p2.y - p0.y) / 6;
      const c2x = p2.x - (p3.x - p1.x) / 6, c2y = p2.y - (p3.y - p1.y) / 6;
      d += ' C' + r2(c1x) + ' ' + r2(c1y) + ' ' + r2(c2x) + ' ' + r2(c2y) + ' ' + r2(p2.x) + ' ' + r2(p2.y);
    }
    return d;
  }
  function seriesPoints(values, w, yTop, yBot) {
    const min = Math.min.apply(null, values), max = Math.max.apply(null, values);
    const span = max - min || 1;
    return values.map((v, i) => ({ x: i / (values.length - 1) * w, y: yBot - (v - min) / span * (yBot - yTop) }));
  }
  function areaPath(line, w, h) {
    return line + ' L' + w + ' ' + h + ' L0 ' + h + ' Z';
  }

  function buildSparks() {
    const tl = DATA.timeline;
    const pA = seriesPoints(tl.aqi, 182, 8, 52);
    const dA = smoothPath(pA);
    el.aqiLine.setAttribute('d', dA);
    el.aqiArea.setAttribute('d', areaPath(dA, 182, 58));
    el.aqiClip.setAttribute('width', '182');
    const pP = seriesPoints(tl.pm25, 182, 6, 38);
    const dP = smoothPath(pP);
    el.pmLine.setAttribute('d', dP);
    el.pmArea.setAttribute('d', areaPath(dP, 182, 44));
    el.pmClip.setAttribute('width', '182');
    const dotIdx = [0, 7, 15, 22, 27, 29];
    el.pmDots.innerHTML = dotIdx.map((idx, k) => {
      const p = pP[idx];
      return '<circle cx="' + r2(p.x) + '" cy="' + r2(p.y) + '" r="' + (k === dotIdx.length - 1 ? 2.9 : 2.5) + '" fill="' + (k === dotIdx.length - 1 ? '#ffd089' : '#f6c47a') + '" stroke="rgba(31,26,18,.86)" stroke-width="1"/>';
    }).join('');
  }

  function buildGauge() {
    const cx = 91, cy = 82, r1 = 60, r2r = 76, n = 34;
    const lit = Math.min(n, Math.round(goodRate / 100 * n));
    let s = '';
    for (let i = 0; i < n; i++) {
      const t = i / (n - 1);
      const ang = (180 + t * 180) * Math.PI / 180;
      const x1 = cx + Math.cos(ang) * r1, y1 = cy + Math.sin(ang) * r1;
      const x2 = cx + Math.cos(ang) * r2r, y2 = cy + Math.sin(ang) * r2r;
      const isLit = i < lit;
      const col = isLit ? lerpHex('#e3b06b', '#abc3a8', t) : 'rgba(246,234,216,.15)';
      s += '<line class="tick' + (isLit ? ' lit' : '') + '" x1="' + r2(x1) + '" y1="' + r2(y1) + '" x2="' + r2(x2) + '" y2="' + r2(y2) + '" stroke="' + col + '" stroke-width="4.2" stroke-linecap="round"/>';
    }
    el.gaugeSvg.innerHTML = s;
    litTicks = $$('.tick.lit', el.gaugeSvg);
    el.goodSub.textContent = goodCount + ' / ' + N + ' 城';
    el.goodVal.textContent = introActive ? '0.0%' : num1(goodRate) + '%';
  }

  /* ───────────── Lollipops & composition ───────────── */
  function buildLollipops() {
    const top = sortedBad.slice(0, 11).slice().reverse(); // ascending by AQI, left → right
    const maxV = top.length ? top[top.length - 1].value : 150;
    let s = '<line x1="0" x2="182" y1="40" y2="40" stroke="rgba(246,234,216,.26)" stroke-width="1" stroke-dasharray="2 3"/>';
    top.forEach((a, i) => {
      const x = 68 + i * (108 / Math.max(1, top.length - 1));
      const y = 40 - Math.sqrt(Math.max(0, a.value - 100) / Math.max(1, maxV - 100)) * 32;
      s += '<g class="lolli" data-city="' + esc(a.name) + '" data-keep-detail role="button" tabindex="0" aria-label="' +
        esc(a.name) + '，AQI ' + num1(a.value) + '，' + esc(a.grade) + '"><title>' + esc(a.name) + ' · AQI ' + num1(a.value) + ' · ' + esc(a.grade) + '</title>' +
        '<line x1="' + r2(x) + '" y1="44" x2="' + r2(x) + '" y2="' + r2(y) + '"/><circle cx="' + r2(x) + '" cy="' + r2(y) + '" r="3.2"/></g>';
    });
    el.lolliSvg.innerHTML = s;
    el.lolliBox.removeAttribute('aria-hidden');
    el.lolliBox.setAttribute('role', 'group');
    el.lolliBox.setAttribute('aria-label', 'AQI 高于 100 的前 ' + top.length + ' 座城市，按 AQI 由低到高排列，点击查看');
  }

  function arcPath(cx, cy, r, a0, a1) {
    const rad = a => a * Math.PI / 180;
    const sx = cx + r * Math.cos(rad(a0)), sy = cy + r * Math.sin(rad(a0));
    const ex = cx + r * Math.cos(rad(a1)), ey = cy + r * Math.sin(rad(a1));
    return 'M' + r2(sx) + ' ' + r2(sy) + ' A' + r + ' ' + r + ' 0 ' + ((a1 - a0) > 180 ? 1 : 0) + ' 1 ' + r2(ex) + ' ' + r2(ey);
  }

  function buildDonut() {
    const radii = [78, 60, 42];
    groupsMeta = GROUPS;
    let s = '';
    arcs = [];
    groupsMeta.forEach((g, i) => {
      const r = radii[i] || 42;
      const d = arcPath(92, 92, r, 135, 405);
      const dash = g.count / BAD_COUNT * 100;
      s += '<path class="darc-track" d="' + d + '" pathLength="100"/>' +
        '<path class="darc-val" data-group="' + esc(g.key) + '" d="' + d + '" pathLength="100" stroke="' + g.color + '" style="stroke-dasharray:' + (introActive ? '0 100' : dash + ' 100') + '"/>';
      arcs.push({ key: g.key, color: g.color, dash: dash, el: null });
    });
    el.donut.innerHTML = s;
    arcs.forEach((a, i) => { a.el = el.donut.querySelectorAll('.darc-val')[i]; });
    el.compLegend.innerHTML = groupsMeta.map((g, i) => {
      const pct = fmtPct(g.count / BAD_COUNT * 100);
      return '<button class="lgi" type="button" data-group="' + esc(g.key) + '" data-keep-detail aria-pressed="false" aria-label="' +
        esc(g.key) + '，' + g.count + ' 座超标城市，占 ' + pct + '"><span class="lgi-top"><i class="lgdot" style="background:' + g.color + '"></i>' +
        esc(g.key) + ' · ' + g.count + ' 城</span><strong class="lgval">' + pct + '</strong></button>';
    }).join('');
    el.donutTotal.textContent = introActive ? '0' : String(BAD_COUNT);
  }

  /* ───────────── Monthly trend ───────────── */
  const TREND = {
    aqi: {
      lab: 'AQI 月均', sub: '2026 年全国 AQI 月均 · 12 月为月初至今', vals: DATA.monthly.aqi, max: 100,
      ticks: [0, 20, 40, 60, 80, 100], lim: 100, limLab: 'AQI 限值 100',
      yfmt: v => String(v), tip: v => num1(v) + ' AQI', aria: 'AQI'
    },
    pm25: {
      lab: 'PM2.5 月均', sub: '2026 年全国 PM2.5 月均 · 12 月为月初至今', vals: DATA.monthly.pm25, max: 80,
      ticks: [0, 20, 40, 60, 80], lim: 75, limLab: 'PM2.5 限值 75',
      yfmt: v => String(v), tip: v => num1(v) + ' μg/m³', aria: 'PM2.5'
    },
    good: {
      lab: '优良率', sub: '2026 年全国优良率 · 12 月为月初至今', vals: DATA.monthly.good, max: 100,
      ticks: [0, 25, 50, 75, 100], lim: 90, limLab: '优良率下限 90%',
      yfmt: v => v + '%', tip: v => num1(v) + '% 优良', aria: '优良率'
    }
  };

  function updateLimitLine() {
    const def = TREND[state.metric];
    const pct = clamp(def.lim / def.max * 100, 0, 100);
    el.limline.hidden = !state.limit;
    el.limitBtn.setAttribute('aria-pressed', state.limit ? 'true' : 'false');
    if (!state.limit) return;
    el.limline.style.bottom = pct + '%';
    el.limLab.textContent = def.limLab;
    if (pct > 88) {
      el.limLab.style.top = 'calc(var(--u) * 4)';
      el.limLab.style.bottom = 'auto';
    } else {
      el.limLab.style.top = 'auto';
      el.limLab.style.bottom = 'calc(var(--u) * 4)';
    }
  }

  function renderTrend() {
    const def = TREND[state.metric];
    const months = DATA.monthly.months;
    const sel = clamp(state.trendSel, 0, months.length - 1);
    state.trendSel = sel;
    el.trendSub.textContent = def.sub;
    el.metricLab.textContent = def.lab;
    $$('#metricMenu [data-metric]').forEach(b => b.setAttribute('aria-selected', b.dataset.metric === state.metric ? 'true' : 'false'));
    el.ycol.innerHTML = def.ticks.map(t => '<span class="ylab" style="bottom:' + (t / def.max * 100) + '%">' + esc(def.yfmt(t)) + '</span>').join('');
    el.grid.innerHTML = def.ticks.filter(t => t > 0).map(t => '<span class="gline" style="bottom:' + (t / def.max * 100) + '%"></span>').join('');
    el.bars.innerHTML = def.vals.map((v, i) => {
      const pct = clamp(v / def.max * 100, 0, 100);
      return '<button class="bar' + (i === sel ? ' on' : '') + '" type="button" data-m="' + i + '" style="--h:' + r2(pct) + '" aria-label="' +
        esc(months[i]) + '，' + esc(def.aria) + ' ' + esc(def.tip(v)) + '">' +
        '<span class="barfill"></span><span class="bardot"></span></button>';
    }).join('');
    el.xaxis.innerHTML = months.map(m => {
      const n = esc(m).replace(/月$/, '');
      return '<span class="xmon" aria-label="' + esc(m) + '"><span class="xnum" aria-hidden="true">' + n + '</span><span class="xmu" aria-hidden="true">月</span></span>';
    }).join('');
    updateLimitLine();
    updateTrendSelection(sel);
  }

  function positionTooltip() {
    const bar = el.bars.querySelector('.bar.on');
    if (!bar || !el.ttip) return;
    const plotR = el.plot.getBoundingClientRect();
    const fill = bar.querySelector('.barfill');
    const barR = (fill || bar).getBoundingClientRect();
    if (!plotR.width) return;
    const tw = el.ttip.offsetWidth;
    let left = barR.left + barR.width / 2 - plotR.left - tw * 0.28;
    left = clamp(left, 2, Math.max(2, plotR.width - tw - 2));
    const bottom = (plotR.bottom - barR.top) + 14 * cssUnit();
    el.ttip.style.transform = 'none';
    el.ttip.style.left = left + 'px';
    el.ttip.style.bottom = bottom + 'px';
  }

  function updateTrendSelection(idx) {
    if (idx != null) state.trendSel = clamp(+idx, 0, DATA.monthly.months.length - 1);
    const def = TREND[state.metric];
    $$('#bars .bar').forEach((b, i) => b.classList.toggle('on', i === state.trendSel));
    const v = def.vals[state.trendSel];
    el.ttip.textContent = DATA.monthly.months[state.trendSel] + ' · ' + def.tip(v);
    window.requestAnimationFrame(positionTooltip);
  }

  function setMetric(key) {
    if (!TREND[key] || state.metric === key) return;
    state.metric = key;
    state.trendSel = state.trendBase;
    renderTrend();
    ANNOUNCE('已切换月度指标：' + TREND[key].lab);
  }

  function closeMetricMenu() {
    el.metricMenu.hidden = true;
    el.metricBtn.setAttribute('aria-expanded', 'false');
  }
  function openMetricMenu(focusSel) {
    closeProfileMenu();
    hideInfo();
    el.metricMenu.hidden = false;
    el.metricBtn.setAttribute('aria-expanded', 'true');
    if (focusSel) {
      const cur = el.metricMenu.querySelector('[aria-selected="true"]') || el.metricMenu.querySelector('.menu-item');
      if (cur) cur.focus();
    }
  }

  /* ───────────── Feed ───────────── */
  const INITIAL_FEED = [
    { avatar: '石', name: '石河子 · 轻度污染', msg: 'AQI 141.4 居首，30 日峰值 177.6。', time: '12-11', city: '石河子', key: 'alert:石河子' },
    { avatar: '许', name: '许昌 · 轻度污染', msg: 'AQI 114.4，高于限值 14.4。', time: '12-11', city: '许昌', key: 'alert:许昌' },
    { avatar: '菏', name: '菏泽 · 轻度污染', msg: 'AQI 113.9，高于限值 13.9。', time: '12-11', city: '菏泽', key: 'alert:菏泽' }
  ];

  function feedItem(row) {
    const li = document.createElement('li');
    li.className = 'fitem';
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'frow';
    btn.setAttribute('data-city-open', row.city);
    btn.dataset.city = row.city;
    btn.title = row.msg;
    btn.innerHTML = '<span class="fava' + (row.isNew ? ' new' : '') + '" aria-hidden="true">' + esc(row.avatar) + '</span>' +
      '<span class="fbody"><span class="fline"><span class="fname">' + esc(row.name) + '</span><span class="ftime">' + esc(row.time) + '</span></span>' +
      '<span class="fmsg">' + esc(row.msg) + '</span></span>';
    li.appendChild(btn);
    return li;
  }

  function buildFeed() {
    state.feed = INITIAL_FEED.slice();
    el.feedList.innerHTML = '';
    state.feed.forEach(row => el.feedList.appendChild(feedItem(row)));
  }

  function addReviewFeed(c, animate) {
    const key = 'review:' + c.n;
    if (state.feed.some(r => r.key === key)) return;
    const row = {
      avatar: '值', name: '值班组', msg: c.n + '研判已推进至第 3 步，3 条管控建议待签发。', time: '刚刚',
      city: c.n, isNew: true, key: key
    };
    state.feed.unshift(row);
    while (state.feed.length > 3) state.feed.pop();
    const li = feedItem(row);
    if (!animate || !motionOK) {
      el.feedList.prepend(li);
      while (el.feedList.children.length > 3) el.feedList.lastElementChild.remove();
      return;
    }
    el.feedList.prepend(li);
    const btn = li.querySelector('.frow');
    const h = btn.getBoundingClientRect().height || 63 * cssUnit();
    li.style.height = '0px';
    li.style.overflow = 'hidden';
    const a1 = li.animate([{ height: '0px' }, { height: h + 'px' }], { duration: 450, easing: EASE, fill: 'both' });
    const a2 = btn.animate([{ opacity: 0, transform: 'translate3d(0,-8px,0)' }, { opacity: 1, transform: 'translate3d(0,0,0)' }], { duration: 380, delay: 80, easing: EASE, fill: 'both' });
    a1.finished.then(() => {
      li.style.height = '';
      li.style.overflow = '';
      a1.cancel();
      a2.cancel();
    }).catch(() => {});
    // Snapshot the rows to retire before animating: removing them happens async,
    // so a live while-loop here would spin forever creating animations.
    const extras = Array.from(el.feedList.children).slice(3);
    extras.forEach(last => {
      const la = last.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 300, easing: EASE, fill: 'both' });
      la.finished.then(() => { last.remove(); la.cancel(); }).catch(() => {});
    });
  }

  /* ───────────── Alerts dialog list ───────────── */
  function buildAlerts() {
    let html = '<div class="alist-head" aria-hidden="true"><span>#</span><span>城市</span><span>省份</span><span>AQI</span><span>级别</span></div>';
    sortedBad.forEach((a, i) => {
      const gc = GC[a.grade] || a.color || '#e59a63';
      html += '<button class="arow" type="button" data-alert-city="' + esc(a.name) + '" data-keep-detail style="--gc:' + gc + '">' +
        '<span class="rk">' + pad2(i + 1) + '</span><span class="aname">' + esc(a.name) + '</span>' +
        '<span class="aprov">' + esc(a.province) + '</span><span class="aval">' + num1(a.value) + '</span>' +
        '<span class="agrade">' + esc(a.grade) + '</span></button>';
    });
    el.alertsList.innerHTML = html;
    el.alertsList.addEventListener('click', e => {
      const row = e.target.closest('.arow');
      if (!row) return;
      const nm = row.dataset.alertCity;
      if (el.dlgAlerts.open) el.dlgAlerts.close();
      dismissTransient();
      selectCity(nm, { open: true });
      if (isMobile()) window.scrollTo({ top: 0, behavior: motionOK ? 'smooth' : 'auto' });
    });
  }

  /* ───────────── Overview dialog ───────────── */
  function buildOverviewDialog() {
    const grades = {};
    DATA.cities.forEach(c => { grades[c.g] = (grades[c.g] || 0) + 1; });
    const maxGrade = Math.max.apply(null, Object.values(grades));
    const gradeRows = GRADE_ORDER.map(g => {
      const cnt = grades[g] || 0;
      const gc = GC[g];
      return '<div class="odgraderow" style="--gc:' + gc + '"><span class="gn"><i style="background:' + gc + '"></i>' + esc(g) + '</span>' +
        '<span class="gbar" aria-hidden="true"><i style="width:' + (cnt / maxGrade * 100).toFixed(1) + '%"></i></span>' +
        '<span class="gv">' + cnt + ' 座</span></div>';
    }).join('');
    const topRows = sortedBad.slice(0, 6).map((a, i) =>
      '<div class="odtoprow"><span class="rk">' + pad2(i + 1) + '</span><span class="nm">' + esc(a.name) + '</span>' +
      '<span class="pv">' + esc(shortProv(a.province)) + ' · ' + esc(regionOfProv(a.province)) + '</span><span class="vd">' + num1(a.value) + '</span></div>'
    ).join('');
    const tl = DATA.timeline;
    const aMin = Math.min.apply(null, tl.aqi), aMax = Math.max.apply(null, tl.aqi);
    const aMaxI = tl.aqi.indexOf(aMax), bMax = Math.max.apply(null, tl.bad), bMaxI = tl.bad.indexOf(bMax);
    el.ovDlgBody.innerHTML =
      '<div class="odtop">' +
        '<div class="odstat"><small>AQI 均值 · 城市算术平均</small><strong>' + num1(DATA.national.mean) + '</strong><span>优良 ' + goodCount + ' 城 · 超标 ' + BAD_COUNT + ' 城</span></div>' +
        '<div class="odstat"><small>超标城市</small><strong>' + BAD_COUNT + ' <em>座</em></strong><span>全部为轻度污染 · AQI &gt; 100</span></div>' +
        '<div class="odstat"><small>PM2.5 均值</small><strong>' + num1(pmMean) + ' <em>μg/m³</em></strong><span>低于二级限值 75</span></div>' +
        '<div class="odstat"><small>优良率</small><strong>' + num1(goodRate) + '%</strong><span>' + goodCount + ' / ' + N + ' 城</span></div>' +
      '</div>' +
      '<div class="odgrid2">' +
        '<section class="odblock"><h3>等级构成 · ' + N + ' 城</h3><div class="odgrade">' + gradeRows + '</div></section>' +
        '<section class="odblock"><h3>AQI 前 6 位</h3><div class="odtoplist">' + topRows + '</div></section>' +
      '</div>' +
      '<div class="odnote">近 30 日：AQI 均值区间 <b>' + num1(aMin) + '–' + num1(aMax) + '</b>，阶段高点出现在 ' + shortDate(tl.dates[aMaxI]) +
      '；单日超标城市数最多 ' + bMax + ' 座（' + shortDate(tl.dates[bMaxI]) + '）。快照日为 ' + SNAP + '：AQI 均值 ' + num1(DATA.national.mean) +
      '，' + BAD_COUNT + ' 座城市超过限值 100，全部为轻度污染。全国均值为 ' + N + ' 城 AQI 日均值的算术平均，不是官方加权指数。</div>';
  }

  /* ───────────── Search ───────────── */
  function queryCities(q, limit) {
    const query = (q || '').trim().toLowerCase();
    if (!query) {
      const out = [];
      const push = n => { const c = cityByName.get(n); if (c && !out.some(x => x.n === c.n)) out.push(c); };
      DATA.featured.forEach(f => push(f.n));
      sortedBad.slice(0, 4).forEach(a => push(a.name));
      return { items: out.slice(0, limit || 8), total: out.length, emptyQuery: true };
    }
    const parts = query.split(/\s+/).filter(Boolean);
    const all = DATA.cities.filter(c => {
      const hay = [c.n, c.p, shortProv(c.p), regionOfProv(c.p), ALIASES[c.n] || ''].join(' ').toLowerCase();
      return parts.every(p => hay.indexOf(p) !== -1);
    });
    all.sort((a, b) => b.aqi - a.aqi);
    return { items: all.slice(0, limit || 8), total: all.length, emptyQuery: false };
  }

  function makeSearch(input, panel, prefix, mode, limit) {
    const ss = { items: [], active: 0, open: false };
    function render() {
      const res = queryCities(input.value, limit);
      ss.items = res.items;
      if (ss.active >= ss.items.length) ss.active = 0;
      if (ss.active < 0) ss.active = ss.items.length ? 0 : -1;
      let html = '';
      if (!res.items.length) {
        html = '<div class="sres-empty">没有找到与“' + esc(input.value.trim()) + '”匹配的城市。<br>试试城市名、省份或区域，例如 河南 / 新疆 / 华东。</div>';
      } else {
        html += '<div class="sres-label">' + (res.emptyQuery ? '重点关注' : '匹配 ' + res.total + ' 座' + (res.total > res.items.length ? ' · 显示前 ' + res.items.length + ' 座' : '')) +
          '<span>' + (res.emptyQuery ? '↑↓ 选择 · Enter 打开' : '按 AQI 由高到低') + '</span></div>';
        html += res.items.map((c, i) => {
          const gc = colorFor(c);
          return '<button type="button" class="sres-item' + (i === ss.active ? ' active' : '') + '" role="option" id="' + prefix + '-' + i + '" aria-selected="' + (i === ss.active ? 'true' : 'false') + '" ' +
            'data-city="' + esc(c.n) + '" data-keep-detail style="--gc:' + gc + '">' +
            '<span class="sdot" aria-hidden="true"></span><span class="sname">' + esc(c.n) + '</span>' +
            '<span class="sprov">' + esc(shortProv(c.p)) + ' · ' + esc(regionOfProv(c.p)) + '</span>' +
            '<span class="saqi">' + num1(c.aqi) + '</span><span class="sg">' + esc(c.g) + '</span></button>';
        }).join('');
      }
      panel.innerHTML = html;
      panel.hidden = false;
      ss.open = true;
      input.setAttribute('aria-expanded', 'true');
      if (ss.items.length) input.setAttribute('aria-activedescendant', prefix + '-' + ss.active);
      else input.removeAttribute('aria-activedescendant');
    }
    function hide() {
      panel.hidden = true;
      ss.open = false;
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
    }
    function setActive(i) {
      if (!ss.items.length) return;
      ss.active = (i + ss.items.length) % ss.items.length;
      $$('.sres-item', panel).forEach((b, k) => {
        b.classList.toggle('active', k === ss.active);
        b.setAttribute('aria-selected', k === ss.active ? 'true' : 'false');
      });
      input.setAttribute('aria-activedescendant', prefix + '-' + ss.active);
      const cur = panel.querySelector('.sres-item.active');
      if (cur && cur.scrollIntoView) cur.scrollIntoView({ block: 'nearest' });
    }
    function pick(name) {
      const c = cityByName.get(name);
      if (!c) return;
      hide();
      input.value = c.n;
      input.blur();
      if (mode === 'dialog') { if (el.dlgSearch.open) el.dlgSearch.close(); }
      dismissTransient();
      selectCity(c.n, { open: true });
      window.setTimeout(() => {
        if (state.open) el.detail.focus({ preventScroll: true });
        if (isMobile()) window.scrollTo({ top: 0, behavior: motionOK && !STILL ? 'smooth' : 'auto' });
      }, 0);
    }
    input.addEventListener('focus', () => { if (mode === 'dialog' || !isMobile()) render(); });
    input.addEventListener('click', () => { if (!ss.open) render(); });
    input.addEventListener('input', () => { ss.active = 0; render(); });
    input.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        if (!ss.open) { render(); return; }
        setActive(ss.active + 1);
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        if (!ss.open) { render(); return; }
        setActive(ss.active - 1);
      } else if (e.key === 'Enter') {
        e.preventDefault();
        if (!ss.open) render();
        if (ss.items.length) pick((ss.items[Math.max(0, ss.active)] || ss.items[0]).n);
      } else if (e.key === 'Escape') {
        if (ss.open) { e.preventDefault(); e.stopPropagation(); hide(); }
      } else if (e.key === 'Tab') {
        hide();
      }
    });
    panel.addEventListener('mousedown', e => e.preventDefault());
    panel.addEventListener('click', e => {
      const b = e.target.closest('.sres-item');
      if (!b) return;
      e.preventDefault();
      e.stopPropagation();
      pick(b.dataset.city);
    });
    return { render, hide, pick, isOpen: () => ss.open };
  }

  /* ───────────── Menus & transient overlays ───────────── */
  function closeProfileMenu() {
    el.profileMenu.hidden = true;
    el.profile.setAttribute('aria-expanded', 'false');
  }
  function toggleProfileMenu() {
    closeMetricMenu();
    hideInfo();
    const open = el.profileMenu.hidden;
    el.profileMenu.hidden = !open;
    el.profile.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) {
      const first = el.profileMenu.querySelector('.menu-item');
      if (first) first.focus();
    }
  }
  function dismissTransient() {
    hideInfo();
    closeProfileMenu();
    closeMetricMenu();
    if (desktopSearch) desktopSearch.hide();
  }

  /* ───────────── Info popover ───────────── */
  const INFO = {
    aqi: { t: 'AQI 均值 · 口径', b: '把 ' + N + ' 座城市的 AQI 日均值做算术平均，本期为 <b>' + num1(DATA.national.mean) + '</b>。它是观察全国盘面的体温计，不是官方加权指数，也不能反推某一座城市的空气质量。' },
    bad: { t: '超标城市 · 读数', b: 'AQI 大于 100 即计入超标。本期 <b>' + BAD_COUNT + '</b> 座，全部处于轻度污染（101–150）。柱高以 100 为基线，按 (AQI − 100) 的平方根映射，仅用于分辨 <b>前 11 座</b> 城市的相对高低。' },
    pm25: { t: 'PM2.5 均值 · 口径', b: '按城市 PM2.5 日均浓度做算术平均，本期 <b>' + num1(pmMean) + ' μg/m³</b>，低于二级限值 75。最小二乘并不参与：这里只是描述统计，不是暴露评估。' },
    good: { t: '优良率 · 刻度', b: 'AQI ≤ 100 记为优良：<b>' + goodCount + ' / ' + N + ' = ' + num1(goodRate) + '%</b>。半圆共 34 个刻度，按比例点亮 32 个（四舍五入），显示值保留一位小数。' },
    workorder: { t: '值班工单 · 边界', b: '工单随当前选中城市生成并按全国 AQI 排名编号。点击「开始研判」只推进处置流程（数据核验 → 污染溯源 → 管控建议），<b>不改写任何监测数值</b>；到 3 / 4 表示研判意见待签发。' },
    trend: { t: '月度趋势 · 口径', b: '月度为 2026 年全国城市月均；<b>12 月为 1–11 日月初至今</b>，不做完整月外推。柱高从 0 起算，切换指标会重新标定纵轴；悬停、点击或聚焦柱子可读取具体数值。限值参考线：AQI 100、PM2.5 75、优良率 90%。' }
  };
  function hideInfo() {
    if (!el.infoPop || el.infoPop.hidden) return;
    el.infoPop.hidden = true;
    el.infoPop.innerHTML = '';
    if (infoBtn) infoBtn.setAttribute('aria-expanded', 'false');
    infoBtn = null;
  }
  function showInfo(btn) {
    const key = btn.dataset.info;
    if (!INFO[key]) return;
    if (!el.infoPop.hidden && infoBtn === btn) { hideInfo(); return; }
    hideInfo();
    infoBtn = btn;
    el.infoPop.innerHTML = '<span class="ip-t">' + INFO[key].t + '</span>' + INFO[key].b;
    el.infoPop.hidden = false;
    btn.setAttribute('aria-expanded', 'true');
    const r = btn.getBoundingClientRect();
    const w = el.infoPop.offsetWidth, h = el.infoPop.offsetHeight;
    let left = clamp(r.left + r.width / 2 - w / 2, 8, Math.max(8, window.innerWidth - w - 8));
    let top = r.bottom + 8;
    if (top + h > window.innerHeight - 8) top = Math.max(8, r.top - h - 8);
    el.infoPop.style.left = left + 'px';
    el.infoPop.style.top = top + 'px';
  }

  /* ───────────── Dialogs ───────────── */
  function closeAllDialogs() {
    el.dialogs.forEach(d => { if (d.open) d.close(); });
  }
  function openDialog(id) {
    dismissTransient();
    closeAllDialogs();
    const d = document.getElementById(id);
    if (!d) return;
    if (id === 'dlgSearch') {
      el.q2.value = '';
      if (dialogSearch) dialogSearch.hide();
    }
    if (typeof d.showModal === 'function') d.showModal(); else d.setAttribute('open', '');
    if (id === 'dlgSearch') {
      window.requestAnimationFrame(() => {
        el.q2.focus();
        if (dialogSearch) dialogSearch.render();
      });
    }
  }

  /* ───────────── City detail & work order ───────────── */
  function positionDetail() {
    if (!el.detail) return;
    if (isMobile()) {
      el.detail.style.left = '';
      el.detail.style.top = '';
      return;
    }
    const c = cityByName.get(state.selected);
    if (!c) return;
    const p = cityXY(c);
    const wr = el.world.getBoundingClientRect();
    const u = cssUnit();
    const x = wr.left + p.x / 1440 * wr.width;
    const y = wr.top + p.y / 900 * wr.height;
    const w = 262 * u;
    const h = el.detail.offsetHeight || 346 * u;
    const G = 12;
    const W = window.innerWidth;
    const H = window.innerHeight;

    /* The reference opens the card up-and-right of its marker. Our feature
       cities sit at different spots on the map (one is under the top bar,
       one beside the layer chips), so try that first, then a small set of
       anchored neighbours, and pick the placement that covers the least
       interface: top bar, cards, chips, rail and the other pins. */
    const barriers = [];
    $$('.brandgroup,.usergroup,.search,.card,.chips,.rail,.zoomctl').forEach(e => {
      const r = e.getBoundingClientRect();
      if (!r.width || !r.height) return;
      /* keep a 10px breathing gap under the search pill so the card never
         reads as attached to the header */
      const pad = e.matches('.search') ? 10 : 0;
      barriers.push([{ left: r.left, right: r.right, top: r.top, bottom: r.bottom + pad }, 1]);
    });
    $$('.marker').forEach(m => {
      const own = m.getAttribute('data-city') === state.selected;
      $$('.mpill,.mcore,.ping', m).forEach(e => {
        const r = e.getBoundingClientRect();
        if (r.width && r.height) barriers.push([r, own ? 0.2 : 1]);
      });
    });
    const overlap = (l, t) => {
      let area = 0;
      for (const [r, wt] of barriers) {
        const ox = Math.max(0, Math.min(l + w, r.right) - Math.max(l, r.left));
        const oy = Math.max(0, Math.min(t + h, r.bottom) - Math.max(t, r.top));
        area += ox * oy * wt;
      }
      return area;
    };
    const candidates = [
      [x + 100 * u, y - 300 * u], [x + 100 * u, y + 76 * u],
      [x - 100 * u - w, y - 300 * u], [x - 100 * u - w, y + 76 * u],
      [x + 24 * u, y + 76 * u], [x - 24 * u - w, y + 76 * u],
      [x + 24 * u, y - 76 * u - h], [x - 24 * u - w, y - 76 * u - h],
      [x - w / 2, y + 70 * u], [x - w / 2, y - 70 * u - h],
      [x + 100 * u, y - h / 2], [x - 100 * u - w, y - h / 2]
    ];
    const leftXs = [x + 24 * u, x + 100 * u, x - w / 2, x - 100 * u - w, x - 24 * u - w];
    const topYs = [12, 76 * u, 230 * u, y - 300 * u, y - h - 70 * u, y + 70 * u, y - h / 2];
    leftXs.forEach(lx => topYs.forEach(ty => candidates.push([lx, ty])));

    let best = null;
    candidates.forEach(([lx, ty]) => {
      const left = clamp(lx, G, Math.max(G, W - w - G));
      const top = clamp(ty, G, Math.max(G, H - h - G));
      const score = overlap(left, top);
      if (!best || score < best.score - 0.5) best = { left, top, score };
    });
    /* A one-pixel rounded collision (e.g. a chip 1px below the card) is still
       a collision. Nudge the winner a few pixels in any direction to reach a
       clean gap without giving up the chosen side of the pin. */
    if (best && best.score > 0.5) {
      let fine = best;
      for (let dx = -10; dx <= 10; dx++) {
        for (let dy = -10; dy <= 10; dy++) {
          const left = clamp(best.left + dx, G, Math.max(G, W - w - G));
          const top = clamp(best.top + dy, G, Math.max(G, H - h - G));
          const score = overlap(left, top);
          if (score < fine.score - 0.5) fine = { left, top, score };
        }
      }
      best = fine;
    }
    el.detail.style.left = Math.round(best.left) + 'px';
    el.detail.style.top = Math.round(best.top) + 'px';
  }

  function updateDetailContent(c) {
    const rank = rankFor(c.n);
    const gc = colorFor(c);
    el.detail.style.setProperty('--gc', gc);
    el.dCity.textContent = c.n;
    el.dRank.textContent = '全国第 ' + rank + ' 位';
    el.dProv.textContent = c.p;
    el.dRankMini.textContent = 'AQI 排名 ' + rank + ' / ' + N;
    el.dVal.textContent = num1(c.aqi);
    const diff = c.aqi - 100;
    el.dNote.textContent = diff > 0 ? '高于限值 ' + num1(diff) : '低于限值 ' + num1(Math.abs(diff));
    el.dPm25.textContent = num1(c.pm25);
    el.dPm10.textContent = num1(c.pm10);
    el.dO3.textContent = num1(c.o3);
    el.dChipTxt.textContent = c.g;
    el.dCoords.textContent = num1(Math.abs(c.lat)) + '°N · ' + num1(Math.abs(c.lng)) + '°E';
    const det = DATA.details[c.n];
    if (det && det.spark && det.spark.length) {
      const mx = Math.max.apply(null, det.spark), mn = Math.min.apply(null, det.spark);
      const di = det.spark.indexOf(mx);
      el.dTrend.hidden = false;
    el.dTrend.innerHTML = '30 日 AQI 区间 <b>' + num1(mn) + ' – ' + num1(mx) + '</b> · <span class="nw">峰值 ' + shortDate(det.dates[di]) + '</span>';
    } else {
      el.dTrend.hidden = true;
      el.dTrend.textContent = '';
    }
    // close-up of the map plate, centred on the selected city (no external photo needed)
    el.detail.style.setProperty('--dx', (122 - (c.x != null ? c.x : cityXY(c).x) / 1440 * 4400).toFixed(1));
    el.detail.style.setProperty('--dy', (64 - (c.y != null ? c.y : cityXY(c).y) / 900 * 2750).toFixed(1));
  }

  function setGoInitial(c) {
    el.go.classList.remove('done', 'action', 'view', 'busy');
    el.go.removeAttribute('aria-disabled');
    el.go.removeAttribute('aria-haspopup');
    el.goA.setAttribute('aria-hidden', 'false');
    el.goB.setAttribute('aria-hidden', 'true');
    el.goBText.textContent = '研判中 · 3 / 4';
    if (el.goBIcon) el.goBIcon.setAttribute('href', '#i-check');
    el.go.setAttribute('aria-label', '开始研判：' + c.n);
  }
  function setGoDone(c, busy) {
    el.go.classList.remove('action', 'view');
    el.go.classList.add('done');
    el.go.classList.toggle('busy', !!busy);
    el.go.setAttribute('aria-disabled', 'true');
    el.go.removeAttribute('aria-haspopup');
    el.goA.setAttribute('aria-hidden', 'true');
    el.goB.setAttribute('aria-hidden', 'false');
    if (el.goBIcon) el.goBIcon.setAttribute('href', '#i-check');
    el.goBText.textContent = busy ? '研判中 · 3 / 4' : '研判完成 · 3 / 4';
    el.go.setAttribute('aria-label', busy ? c.n + '研判进行中，3 / 4' : c.n + '研判完成，3 / 4');
  }
  function setGoAwait(c) {
    el.go.classList.remove('view', 'busy');
    el.go.classList.add('done', 'action');
    el.go.removeAttribute('aria-disabled');
    el.go.setAttribute('aria-haspopup', 'dialog');
    el.goA.setAttribute('aria-hidden', 'true');
    el.goB.setAttribute('aria-hidden', 'false');
    if (el.goBIcon) el.goBIcon.setAttribute('href', '#i-doc');
    el.goBText.textContent = '研判完成 · 签发简报';
    el.go.setAttribute('aria-label', '打开研判简报并签发：' + c.n);
  }
  function setGoIssued(c) {
    el.go.classList.remove('action', 'busy');
    el.go.classList.add('done', 'view');
    el.go.removeAttribute('aria-disabled');
    el.go.setAttribute('aria-haspopup', 'dialog');
    el.goA.setAttribute('aria-hidden', 'true');
    el.goB.setAttribute('aria-hidden', 'false');
    if (el.goBIcon) el.goBIcon.setAttribute('href', '#i-doc');
    el.goBText.textContent = '已签发 · 查看简报';
    el.go.setAttribute('aria-label', '查看已签发研判简报：' + c.n);
  }

  function updateWorkOrder(c) {
    const rank = rankFor(c.n);
    el.woNo.textContent = 'WO-1211-' + String(rank).padStart(3, '0');
    el.woCity.textContent = c.n;
    el.woGrade.textContent = c.g;
    el.woRegion.textContent = regionOfProv(c.p) + '组';
    el.woProg.classList.remove('working');
    el.woLab.textContent = '研判进度';
    const issued = state.issued.has(c.n);
    const done = state.reviewed.has(c.n) || issued;
    const segs = $$('.seg', el.woSegs);
    segs.forEach((s, i) => {
      s.classList.toggle('fill', issued ? true : done ? i < 3 : i === 0);
      const inner = s.querySelector('i');
      if (inner) inner.style.transform = '';
    });
    const steps = $$('.wstep', el.woSteps);
    steps.forEach((s, i) => {
      s.classList.toggle('on', issued ? true : done ? i < 3 : i === 0);
      s.classList.remove('doing');
    });
    el.woStep.textContent = issued ? '4 / 4' : done ? '3 / 4' : '1 / 4';
    el.woProgress.textContent = (issued ? 100 : done ? 75 : 25) + '%';
    if (issued) setGoIssued(c);
    else if (done) setGoAwait(c);
    else setGoInitial(c);
  }

  function syncProvinceSelection() {
    const c = cityByName.get(state.selected);
    const full = c ? c.p : '';
    $$('.prov', el.provs).forEach(p => p.classList.toggle('sel', p.dataset.prov === full));
  }

  function syncSelection() {
    $$('.marker', el.markers).forEach(m => {
      const mine = m.dataset.city === state.selected;
      m.classList.toggle('sel', mine);
      m.classList.toggle('reviewed', state.reviewed.has(m.dataset.city));
      m.classList.toggle('issued', state.issued.has(m.dataset.city));
      m.setAttribute('aria-expanded', (mine && state.open) ? 'true' : 'false');
    });
    $$('.cdotg', el.citydots).forEach(g => {
      g.classList.toggle('sel', g.dataset.city === state.selected);
      g.classList.toggle('reviewed', state.reviewed.has(g.dataset.city));
      g.classList.toggle('issued', state.issued.has(g.dataset.city));
    });
    $$('.lolli', el.lolliSvg).forEach(l => l.classList.toggle('on', l.dataset.city === state.selected));
    const gk = groupByName(state.selected);
    $$('.lgi', el.compLegend).forEach(l => {
      const on = gk !== null && l.dataset.group === gk;
      l.classList.toggle('sel', on);
      l.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    arcs.forEach(a => a.el.classList.toggle('sel', gk !== null && a.key === gk));
    el.comp.classList.toggle('dim', state.open && gk !== null);
    syncProvinceSelection();
  }

  function openDetail(opts) {
    const c = cityByName.get(state.selected);
    if (!c) return;
    state.open = true;
    document.body.classList.add('detail-open');
    if (opts && opts.alert) el.detail.setAttribute('aria-label', c.n + ' 城市研判卡片，' + c.g + '，AQI ' + num1(c.aqi));
    updateDetailContent(c);
    positionDetail();
    el.detail.classList.add('open');
    el.detail.setAttribute('aria-hidden', 'false');
    syncSelection();
    if (opts && opts.focus) window.setTimeout(() => el.detail.focus({ preventScroll: true }), 30);
  }
  function closeDetail(restoreFocus) {
    if (!state.open) return;
    const hadFocus = el.detail.contains(document.activeElement);
    state.open = false;
    document.body.classList.remove('detail-open');
    el.detail.classList.remove('open');
    el.detail.setAttribute('aria-hidden', 'true');
    syncSelection();
    if (restoreFocus && hadFocus) {
      const m = el.markers.querySelector('.marker[data-city="' + (window.CSS && CSS.escape ? CSS.escape(state.selected) : state.selected) + '"]');
      if (m) m.focus({ preventScroll: true });
      else if (el.q) {
        // Keep keyboard users near the search, but do not pop the result list open
        // just because the city has no featured marker to receive focus.
        el.q.focus({ preventScroll: true });
        if (desktopSearch) desktopSearch.hide();
      }
    }
  }

  function selectCity(name, opts) {
    const c = cityByName.get(name);
    if (!c) return;
    opts = opts || {};
    if (state.selected !== name) {
      cancelReview();
      state.selected = name;
    }
    state.selected = name;
    updateDetailContent(c);
    updateWorkOrder(c);
    syncSelection();
    if (opts.open) openDetail({ focus: opts.focus });
    else if (state.open) closeDetail(false);
    positionDetail();
  }

  /* ───────────── Review chain ───────────── */
  function cancelReview() {
    reviewToken++;
    state.inProgress = null;
    reviewTimers.forEach(id => window.clearTimeout(id));
    reviewTimers = [];
    reviewAnims.forEach(a => { try { a.cancel(); } catch (e) {} });
    reviewAnims = [];
    $$('.seg i', el.woSegs).forEach(i => { i.style.transform = ''; });
    $$('.wstep', el.woSteps).forEach(s => s.classList.remove('doing'));
    if (el.woProg) el.woProg.classList.remove('working');
    if (el.woLab) el.woLab.textContent = '研判进度';
    el.tileBad.classList.remove('flash');
    updateOpsMeta();
  }

  function animateNumber(node, from, to, dur, delay, fmt, guard) {
    const start = performance.now() + delay;
    const step = now => {
      if (guard && !guard()) return;
      let t = (now - start) / dur;
      if (t < 0) { window.requestAnimationFrame(step); return; }
      t = Math.min(1, t);
      const e = 1 - Math.pow(1 - t, 3);
      node.textContent = fmt(from + (to - from) * e);
      if (t < 1) window.requestAnimationFrame(step);
    };
    window.requestAnimationFrame(step);
  }

  function animateSegment(seg, token) {
    const inner = seg.querySelector('i');
    if (!inner) return;
    seg.classList.add('fill');
    const a = inner.animate([{ transform: 'scaleX(0)' }, { transform: 'scaleX(1)' }], { duration: 260, easing: EASE, fill: 'both' });
    reviewAnims.push(a);
    a.finished.then(() => {
      if (token === reviewToken) { inner.style.transform = ''; try { a.cancel(); } catch (e) {} }
    }).catch(() => {});
  }

  function finishReviewNow(c, fromAnimation) {
    const wasNew = !state.reviewed.has(c.n);
    state.reviewed.add(c.n);
    state.inProgress = null;
    updateWorkOrder(c);
    updateOpsMeta();
    el.tileBad.classList.remove('flash');
    syncSelection();
    if (wasNew) addReviewFeed(c, !!fromAnimation);
    if (wasNew) persistReview(c);
    state.trendBase = 11;
    updateTrendSelection(11);
    ANNOUNCE('值班组：' + c.n + '研判已推进至第 3 步，3 条管控建议待签发。');
  }

  function startReview() {
    const c = cityByName.get(state.selected);
    if (!c || !state.open) return;
    if (state.reviewed.has(c.n) || state.inProgress) return;
    const token = ++reviewToken;
    state.inProgress = c.n;
    setGoDone(c, true);
    ANNOUNCE('开始研判：' + c.n + '。正在核验数据。');
    if (STILL) { finishReviewNow(c, false); return; }
    const alive = () => token === reviewToken && state.inProgress === c.n && state.selected === c.n;
    const later = (ms, fn) => {
      const id = window.setTimeout(() => { if (alive()) fn(); }, ms);
      reviewTimers.push(id);
    };
    later(300, () => {
      el.ovMeta.textContent = '已研判 ' + (state.reviewed.size + 1) + ' 城';
      el.ovMeta.classList.add('done');
      el.tileBad.classList.add('flash');
      const fid = window.setTimeout(() => { if (alive()) el.tileBad.classList.remove('flash'); }, 1400);
      reviewTimers.push(fid);
    });
    later(420, () => {
      const steps = $$('.wstep', el.woSteps);
      if (steps[1]) steps[1].classList.add('doing');
    });
    later(1250, () => {
      el.woProg.classList.add('working');
      el.woLab.textContent = '正在生成管控建议…';
    });
    later(1700, () => {
      el.woProg.classList.remove('working');
      el.woLab.textContent = '研判进度';
      animateNumber(el.woProgress, 25, 75, 520, 0, v => Math.round(v) + '%', alive);
      animateSegment($$('.seg', el.woSegs)[1], token);
    });
    later(1950, () => { animateSegment($$('.seg', el.woSegs)[2], token); });
    later(2200, () => {
      const steps = $$('.wstep', el.woSteps);
      [1, 2].forEach(i => { if (steps[i]) { steps[i].classList.remove('doing'); steps[i].classList.add('on'); } });
      el.woStep.textContent = '3 / 4';
      el.woProgress.textContent = '75%';
      el.goBText.textContent = '研判中 · 3 / 4';
    });
    later(2300, () => { finishReviewNow(c, true); });
  }

  /* ───────────── Layer chips & rail actions ───────────── */
  function setLayer(name, on) {
    if (name === 'wash') {
      state.wash = !!on;
      el.chipWash.classList.toggle('on', state.wash);
      el.chipWash.setAttribute('aria-pressed', state.wash ? 'true' : 'false');
      el.wash.classList.toggle('off', !state.wash);
    } else if (name === 'borders') {
      state.borders = !!on;
      el.chipBorders.classList.toggle('on', state.borders);
      el.chipBorders.setAttribute('aria-pressed', state.borders ? 'true' : 'false');
      el.provs.toggleAttribute('hidden', !state.borders);
    }
  }
  function setActiveRail(i) {
    $$('.rbtn', el.rail).forEach((b, k) => {
      const on = k === i;
      b.classList.toggle('on', on);
      if (on) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
    });
    el.rail.style.setProperty('--i', String(i));
  }
  function flashFeed() {
    if (!motionOK || STILL) return;
    el.feed.animate([{ boxShadow: '0 0 0 1px rgba(242,178,92,.7), 0 18px 40px rgba(12,6,1,.35)' }, { boxShadow: '0 0 0 1px rgba(242,178,92,0), 0 18px 40px rgba(12,6,1,.35)' }], { duration: 1300, easing: 'ease-out' });
  }
  function resetToOverview() {
    dismissTransient();
    closeAllDialogs();
    cancelReview();
    selectCity(PRIMARY, { open: false });
    if (mapView.panned || mapView.zoomed || mapView.x !== mapView.homeX || mapView.y !== mapView.homeY) resetMapView({ silent: true });
    if (isMobile()) window.scrollTo({ top: 0, behavior: motionOK && !STILL ? 'smooth' : 'auto' });
    ANNOUNCE('已回到全国总览。');
  }

  function onRailClick(idx) {
    setActiveRail(idx);
    const desktop = !isMobile();
    if (idx === 0) { resetToOverview(); return; }
    if (idx === 1) {
      dismissTransient(); closeAllDialogs(); closeDetail(false);
      setLayer('wash', true); setLayer('borders', true);
      if (isMobile()) window.scrollTo({ top: 0, behavior: motionOK ? 'smooth' : 'auto' });
      ANNOUNCE('已显示浓度场与省界。');
      return;
    }
    if (idx === 2) { dismissTransient(); closeDetail(false); openDialog('dlgAlerts'); return; }
    if (idx === 3) {
      dismissTransient(); closeDetail(false);
      if (desktop) { el.q.focus({ preventScroll: true }); if (desktopSearch) desktopSearch.render(); }
      else openDialog('dlgSearch');
      return;
    }
    if (idx === 4) {
      dismissTransient(); closeDetail(false);
      el.feed.scrollIntoView({ block: 'center', behavior: motionOK && !STILL && !desktop ? 'smooth' : 'auto' });
      flashFeed();
      ANNOUNCE('已定位到值班动态。');
      return;
    }
    if (idx === 5) { dismissTransient(); closeDetail(false); openDialog('dlgMethod'); return; }
  }

  /* ───────────── Ambient map motion ───────────── */
  function startPing(delay) {
    if (!motionOK || STILL) return;
    const ping = el.markers.querySelector('.marker.primary .ping');
    if (!ping) return;
    if (pingAnim) { try { pingAnim.cancel(); } catch (e) {} }
    pingAnim = ping.animate([{ transform: 'scale(.4)', opacity: .9 }, { transform: 'scale(1.6)', opacity: 0 }], {
      duration: 2400, delay: delay || 0, iterations: Infinity, easing: EASE, fill: 'both'
    });
  }
  function startAmbient() {
    if (!motionOK || STILL) return;
    ambientAnims.forEach(a => { try { a.cancel(); } catch (e) {} });
    ambientAnims = [];
    if (el.mistA) ambientAnims.push(el.mistA.animate([
      { transform: 'translate3d(-2.2%,0,0) scale(1.035)' }, { transform: 'translate3d(2.2%,0,0) scale(1.035)' }
    ], { duration: 38000, direction: 'alternate', iterations: Infinity, easing: 'ease-in-out' }));
    if (el.mistB) ambientAnims.push(el.mistB.animate([
      { transform: 'translate3d(3%,.8%,0) scale(1.035)' }, { transform: 'translate3d(-2.4%,-.6%,0) scale(1.035)' }
    ], { duration: 31000, direction: 'alternate', iterations: Infinity, easing: 'ease-in-out' }));
  }

  /* ───────────── Opening sequence (WAAPI, fill:backwards semantics) ───────────── */
  function finalizeIntro() {
    if (!introActive) return;
    introActive = false;
    state.introDone = true;
    introTimeouts.forEach(id => window.clearTimeout(id));
    introTimeouts = [];
    introAnims.forEach(a => { try { a.cancel(); } catch (e) {} });
    introAnims = [];
    document.documentElement.classList.remove('intro');
    el.app.inert = false;
    el.goodVal.textContent = num1(goodRate) + '%';
    el.donutTotal.textContent = String(BAD_COUNT);
    arcs.forEach(a => { a.el.style.strokeDasharray = a.dash + ' 100'; });
    el.woProgress.textContent = state.reviewed.has(state.selected) ? '75%' : '25%';
  }

  function runIntroAnims() {
    if (!introActive || introStarted) return;
    introStarted = true;
    const u = cssUnit();
    const add = (target, kf, opts) => {
      if (!target) return null;
      const a = target.animate(kf, Object.assign({ easing: EASE, fill: 'both' }, opts || {}));
      introAnims.push(a);
      return a;
    };
    const rise = (t, delay, dur) => {
      dur = dur || 450;
      if (!t) return;
      add(t, [{ opacity: 0, transform: 'translate3d(0,' + (14 * u) + 'px,0)', filter: 'blur(6px)' },
        { opacity: 1, transform: 'translate3d(0,0,0)', filter: 'blur(0px)' }], { duration: dur, delay: delay });
    };
    const slide = (t, delay, dur, dist, blur) => {
      if (!t) return;
      add(t, [{ opacity: 0, transform: 'translate3d(' + (dist * u) + 'px,0,0)', filter: 'blur(' + blur + 'px)' },
        { opacity: 1, transform: 'translate3d(0,0,0)', filter: 'blur(0px)' }], { duration: dur, delay: delay });
    };
    add(el.plate, [{ opacity: 0, transform: 'scale(1.03)' }, { opacity: 1, transform: 'scale(1)' }], { duration: 700, delay: 0 });
    rise(el.brandgroup, 120); rise(el.usergroup, 120); rise(el.ov, 120);
    slide(el.rail, 150, 450, 14, 6);
    rise(el.wo, 230); rise(el.comp, 250); rise(el.feed, 270); rise(el.trend, 290);
    $$('.marker', el.markers).forEach(m => {
      const d = Number(m.dataset.introDelay || 650);
      add(m, [{ opacity: 0, transform: 'translate3d(0,' + (8 * u) + 'px,0)' }, { opacity: 1, transform: 'translate3d(0,0,0)' }], { duration: 380, delay: d });
    });
    slide(el.chips, 650, 420, 10, 4);
    $$('.prov', el.provs).forEach((p, i) => add(p, [{ opacity: 0 }, { opacity: 1 }], { duration: 750, delay: 650 + i * 7 }));
    add(el.citydots, [{ opacity: 0 }, { opacity: 1 }], { duration: 500, delay: 700 });
    add(el.wash, [{ opacity: 0 }, { opacity: 1 }], { duration: 900, delay: 650 });
    add(el.mistA, [{ opacity: 0 }, { opacity: .17 }], { duration: 500, delay: 700 });
    add(el.mistB, [{ opacity: 0 }, { opacity: .11 }], { duration: 500, delay: 700 });
    add(el.aqiClip, [{ transform: 'scaleX(0)' }, { transform: 'scaleX(1)' }], { duration: 800, delay: 550 });
    add(el.pmClip, [{ transform: 'scaleX(0)' }, { transform: 'scaleX(1)' }], { duration: 800, delay: 620 });
    $$('.lolli', el.lolliSvg).forEach((l, i) => add(l, [{ opacity: 0, transform: 'scaleY(0)' }, { opacity: 1, transform: 'scaleY(1)' }], { duration: 600, delay: 550 + i * 40 }));
    litTicks.forEach((t, i) => add(t, [{ opacity: 0 }, { opacity: 1 }], { duration: 260, delay: 620 + i * 20 }));
    animateNumber(el.goodVal, 0, goodRate, 900, 620, v => num1(v) + '%', () => introActive);
    arcs.forEach(a => add(a.el, [{ strokeDasharray: '0 100' }, { strokeDasharray: a.dash + ' 100' }], { duration: 800, delay: 700 }));
    animateNumber(el.donutTotal, 0, BAD_COUNT, 800, 700, v => String(Math.round(v)), () => introActive);
    $$('#bars .barfill').forEach((f, i) => add(f, [{ transform: 'scaleY(0)' }, { transform: 'scaleY(1)' }], { duration: 600, delay: 700 + i * 30 }));
    const dot = $('#bars .bar.on .bardot');
    if (dot) add(dot, [{ opacity: 0 }, { opacity: 1 }], { duration: 250, delay: 1350 });
    add(el.ttip, [{ opacity: 0 }, { opacity: 1 }], { duration: 250, delay: 1350 });
    startPing(650);
    startAmbient();
    introTimeouts.push(window.setTimeout(() => { if (introActive) finalizeIntro(); }, 1750));
  }

  /* ───────────── Event wiring ───────────── */
  let docClickWired = false;
  function wireEvents() {
    // Markers & dots
    el.markers.addEventListener('click', e => {
      const m = e.target.closest('.marker');
      if (!m) return;
      e.stopPropagation();
      const n = m.dataset.city;
      dismissTransient();
      if (state.selected === n && state.open) closeDetail(true);
      else selectCity(n, { open: true });
    });
    el.citydots.addEventListener('click', e => {
      const g = e.target.closest('.cdotg');
      if (!g) return;
      e.stopPropagation();
      dismissTransient();
      selectCity(g.dataset.city, { open: true });
      if (isMobile()) window.scrollTo({ top: 0, behavior: motionOK && !STILL ? 'smooth' : 'auto' });
    });
    // Lollipops (pointer + keyboard)
    const lolliPick = e => {
      const l = e.target.closest && e.target.closest('.lolli');
      if (!l) return;
      e.stopPropagation();
      dismissTransient();
      selectCity(l.dataset.city, { open: true });
      if (isMobile()) window.scrollTo({ top: 0, behavior: motionOK && !STILL ? 'smooth' : 'auto' });
    };
    el.lolliSvg.addEventListener('click', lolliPick);
    el.lolliSvg.addEventListener('keydown', e => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      const l = e.target.closest('.lolli');
      if (!l) return;
      e.preventDefault();
      dismissTransient();
      selectCity(l.dataset.city, { open: true });
      if (isMobile()) window.scrollTo({ top: 0, behavior: motionOK && !STILL ? 'smooth' : 'auto' });
    });
    // Legend chooses the worst city in that group
    el.compLegend.addEventListener('click', e => {
      const b = e.target.closest('.lgi');
      if (!b) return;
      e.stopPropagation();
      dismissTransient();
      const g = groupsMeta.find(x => x.key === b.dataset.group);
      if (!g || !g.cities.length) return;
      const top = g.cities.map(n => cityByName.get(n)).filter(Boolean).sort((a, c) => c.aqi - a.aqi)[0];
      if (top) selectCity(top.n, { open: true });
      if (isMobile()) window.scrollTo({ top: 0, behavior: motionOK && !STILL ? 'smooth' : 'auto' });
    });
    // Feed rows
    el.feedList.addEventListener('click', e => {
      const b = e.target.closest('[data-city-open]');
      if (!b) return;
      e.stopPropagation();
      dismissTransient();
      selectCity(b.dataset.cityOpen, { open: true });
      if (isMobile()) window.scrollTo({ top: 0, behavior: motionOK && !STILL ? 'smooth' : 'auto' });
    });
    // Detail
    el.dClose.addEventListener('click', e => { e.stopPropagation(); closeDetail(true); });
    el.go.addEventListener('click', e => { e.stopPropagation(); onGoClick(); });
    el.detail.addEventListener('click', e => e.stopPropagation());
    // Layer chips
    el.chipWash.addEventListener('click', () => {
      setLayer('wash', !state.wash);
      ANNOUNCE(state.wash ? '已显示浓度场。' : '已隐藏浓度场。');
    });
    el.chipBorders.addEventListener('click', () => {
      setLayer('borders', !state.borders);
      ANNOUNCE(state.borders ? '已显示省界。' : '已隐藏省界。');
    });
    // Rail
    $$('.rbtn', el.rail).forEach((b, i) => {
      b.addEventListener('pointerenter', () => {
        el.rail.classList.add('hovering');
        el.rail.style.setProperty('--hi', String(i));
      });
      b.addEventListener('click', e => { e.stopPropagation(); onRailClick(i); });
    });
    el.rail.addEventListener('pointerleave', () => el.rail.classList.remove('hovering'));
    // Header controls
    el.expand.addEventListener('click', () => openDialog('dlgOverview'));
    el.bell.addEventListener('click', () => openDialog('dlgAlerts'));
    el.allAlerts.addEventListener('click', () => openDialog('dlgAlerts'));
    el.msearch.addEventListener('click', () => openDialog('dlgSearch'));
    el.profile.addEventListener('click', e => { e.stopPropagation(); toggleProfileMenu(); });
    el.profile.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (el.profileMenu.hidden) toggleProfileMenu();
        const items = $$('.menu-item', el.profileMenu);
        if (items.length) items[0].focus();
      }
    });
    el.profileMenu.addEventListener('keydown', e => {
      const items = $$('.menu-item', el.profileMenu);
      const i = items.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') { e.preventDefault(); items[(i + 1 + items.length) % items.length].focus(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); items[(i - 1 + items.length) % items.length].focus(); }
      else if (e.key === 'Escape') { e.preventDefault(); closeProfileMenu(); el.profile.focus(); }
      else if (e.key === 'Tab') { closeProfileMenu(); }
    });
    // Metric dropdown
    el.metricBtn.addEventListener('click', e => {
      e.stopPropagation();
      if (el.metricMenu.hidden) openMetricMenu(false); else closeMetricMenu();
    });
    el.metricBtn.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); openMetricMenu(true); }
      else if (e.key === 'Escape' && !el.metricMenu.hidden) { e.preventDefault(); closeMetricMenu(); }
    });
    el.metricMenu.addEventListener('click', e => {
      const b = e.target.closest('[data-metric]');
      if (!b) return;
      e.stopPropagation();
      setMetric(b.dataset.metric);
      closeMetricMenu();
      el.metricBtn.focus({ preventScroll: true });
    });
    el.metricMenu.addEventListener('keydown', e => {
      const items = $$('.menu-item', el.metricMenu);
      const i = items.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') { e.preventDefault(); items[(i + 1 + items.length) % items.length].focus(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); items[(i - 1 + items.length) % items.length].focus(); }
      else if (e.key === 'Escape') { e.preventDefault(); closeMetricMenu(); el.metricBtn.focus(); }
      else if (e.key === 'Tab') { closeMetricMenu(); }
    });
    el.limitBtn.addEventListener('click', () => {
      state.limit = !state.limit;
      updateLimitLine();
      ANNOUNCE(state.limit ? '已显示限值参考线：' + TREND[state.metric].limLab + '。' : '已隐藏限值参考线。');
    });
    // Bars: hover / focus / click move the highlight; leaving returns to the baseline month.
    let barHover = -1;
    el.bars.addEventListener('pointerover', e => {
      const b = e.target.closest('.bar');
      if (!b) return;
      barHover = +b.dataset.m;
      updateTrendSelection(barHover);
    });
    el.bars.addEventListener('pointerleave', () => { barHover = -1; updateTrendSelection(state.trendBase); });
    el.bars.addEventListener('focusin', e => {
      const b = e.target.closest('.bar');
      if (b) updateTrendSelection(+b.dataset.m);
    });
    el.bars.addEventListener('focusout', e => {
      if (!el.bars.contains(e.relatedTarget)) updateTrendSelection(state.trendBase);
    });
    el.bars.addEventListener('click', e => {
      const b = e.target.closest('.bar');
      if (b) { barHover = +b.dataset.m; updateTrendSelection(barHover); }
    });
    el.bars.addEventListener('keydown', e => {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight' && e.key !== 'Home' && e.key !== 'End') return;
      const b = e.target.closest('.bar');
      if (!b) return;
      const btns = $$('.bar', el.bars);
      const i = btns.indexOf(b);
      let next = i;
      if (e.key === 'ArrowLeft') next = Math.max(0, i - 1);
      else if (e.key === 'ArrowRight') next = Math.min(btns.length - 1, i + 1);
      else if (e.key === 'Home') next = 0;
      else if (e.key === 'End') next = btns.length - 1;
      e.preventDefault();
      if (btns[next] !== b) btns[next].focus();
    });
    // Generic info buttons
    document.addEventListener('click', e => {
      const b = e.target.closest('[data-info]');
      if (!b) return;
      showInfo(b);
    });
    // Data actions (profile menu, overview dialog footer)
    document.addEventListener('click', e => {
      const a = e.target.closest('[data-action]');
      if (!a) return;
      const act = a.dataset.action;
      closeProfileMenu();
      if (act === 'method') openDialog('dlgMethod');
      else if (act === 'alerts') openDialog('dlgAlerts');
      else if (act === 'ledger') openLedger();
      else if (act === 'cityfile') openCityFile(state.selected);
    });
    // Dialog close buttons & backdrop
    document.addEventListener('click', e => {
      const c = e.target.closest('[data-close]');
      if (!c) return;
      const d = document.getElementById(c.dataset.close);
      if (d && d.open) d.close();
    });
    el.dialogs.forEach(d => {
      d.addEventListener('click', e => { if (e.target === d) d.close(); });
    });
    // Desktop search
    desktopSearch = makeSearch(el.q, el.searchRes, 'sres', 'desktop', 8);
    dialogSearch = makeSearch(el.q2, el.searchRes2, 'sres2', 'dialog', 12);
    el.searchForm.addEventListener('submit', e => {
      e.preventDefault();
      const first = el.searchRes.querySelector('.sres-item');
      if (first) { desktopSearch.pick(first.dataset.city); return; }
      desktopSearch.render();
    });
    el.msForm.addEventListener('submit', e => {
      e.preventDefault();
      const first = el.searchRes2.querySelector('.sres-item');
      if (first) { dialogSearch.pick(first.dataset.city); return; }
      dialogSearch.render();
    });
    // Global outside-click cleanup
    document.addEventListener('click', e => {
      const t = e.target;
      // A control can re-render its own panel before the click reaches the
      // document (city-file metric / bar selection). A detached target is not
      // an outside click and must not dismiss the map card behind a dialog.
      if (!t || !t.isConnected) return;
      if (!el.profileMenu.hidden && !t.closest('#profile') && !t.closest('#profileMenu')) closeProfileMenu();
      if (!el.metricMenu.hidden && !t.closest('#metricDd')) closeMetricMenu();
      if (el.searchRes && !el.searchRes.hidden && !t.closest('#searchForm')) { if (desktopSearch) desktopSearch.hide(); }
      if (!el.infoPop.hidden && !t.closest('#infoPop') && !t.closest('[data-info]')) hideInfo();
      if (state.open && !t.closest('dialog') && !el.detail.contains(t) && !t.closest('.marker') && !t.closest('.cdotg') && !t.closest('.lolli') && !t.closest('.zoomctl') &&
        !t.closest('.lgi') && !t.closest('.sres-item') && !t.closest('.arow') && !t.closest('[data-city-open]') && !t.closest('[data-keep-detail]')) {
        closeDetail(false);
      }
    });
    // Keyboard: Escape, slash shortcut
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') {
        if (document.querySelector('dialog[open]')) return;
        if (!el.infoPop.hidden) { hideInfo(); return; }
        if (!el.profileMenu.hidden) { closeProfileMenu(); el.profile.focus(); return; }
        if (!el.metricMenu.hidden) { closeMetricMenu(); el.metricBtn.focus(); return; }
        if (el.searchRes && !el.searchRes.hidden) { if (desktopSearch) desktopSearch.hide(); return; }
        if (state.open) { closeDetail(true); return; }
      } else if (e.key === '/') {
        const t = e.target;
        const tag = (t && t.tagName ? t.tagName : '').toLowerCase();
        const editable = tag === 'input' || tag === 'textarea' || tag === 'select' || (t && t.isContentEditable);
        if (editable || document.querySelector('dialog[open]') || introActive) return;
        e.preventDefault();
        if (isMobile()) openDialog('dlgSearch');
        else { el.q.focus({ preventScroll: true }); if (desktopSearch) desktopSearch.render(); }
      }
    });
    // Resize / scroll
    window.addEventListener('resize', () => {
      window.cancelAnimationFrame(resizeRaf);
      resizeRaf = window.requestAnimationFrame(() => {
        hideInfo();
        handleMapResize();
        positionTooltip();
      });
    });
    window.addEventListener('scroll', () => { hideInfo(); }, { passive: true });
    if (el.dlgSearch) {
      el.dlgSearch.addEventListener('close', () => { if (dialogSearch) dialogSearch.hide(); });
    }
  }

  /* ═══════════════════════════════════════════════════════════════════
     Phase 2 · Duty workflow: briefs, ledger, city file
     The server owns the duty ledger; this block keeps the map view
     responsive while writes are in flight and hydrates from /api/ops.
     ═══════════════════════════════════════════════════════════════════ */
  const OPERATOR = '林沐';
  let opsPromise = null;
  let reviewSaves = Object.create(null);
  let briefReq = 0;
  let ledgerReq = 0;
  let cfSeq = 0;
  let globalToast = null;
  let toastTimer = 0;

  function isIssuedOrder(order) {
    return !!order && (order.status === 'issued' || Number(order.step) >= 4);
  }
  function orderFor(city) {
    return (state.ops.orders || []).find(o => o.city === city) || null;
  }
  function fmtWhen(v) {
    if (!v) return '';
    const s = String(v);
    const m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/.exec(s);
    if (m) return m[2] + '-' + m[3] + ' ' + m[4] + ':' + m[5];
    const d = new Date(s);
    if (!isNaN(d.getTime())) return pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
    return s;
  }
  function fmtModelTime(v) {
    if (!v) return '—';
    const s = String(v);
    const m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/.exec(s);
    if (m) return m[1] + '-' + m[2] + '-' + m[3] + ' ' + m[4] + ':' + m[5];
    return s;
  }
  function errText(err) {
    if (!err) return '未知错误';
    if (typeof err === 'string') return err;
    return err.message || '未知错误';
  }
  function showToast(msg, warn) {
    if (!globalToast) {
      globalToast = document.createElement('div');
      globalToast.className = 'toast';
      globalToast.setAttribute('role', 'status');
      document.body.appendChild(globalToast);
    }
    globalToast.textContent = msg;
    globalToast.classList.toggle('warn', !!warn);
    globalToast.classList.add('on');
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => globalToast.classList.remove('on'), 3400);
  }
  function apiCall(url, opts) {
    opts = opts || {};
    const init = { method: opts.method || 'GET' };
    if (opts.body != null) {
      init.headers = { 'Content-Type': 'application/json' };
      init.body = typeof opts.body === 'string' ? opts.body : JSON.stringify(opts.body);
    }
    let timer = 0;
    const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    if (ctrl) {
      init.signal = ctrl.signal;
      timer = window.setTimeout(() => { try { ctrl.abort(); } catch (e) {} }, 12000);
    }
    return fetch(url, init).then(async res => {
      let data = null;
      try { data = await res.json(); } catch (e) {}
      if (!res.ok) {
        let msg = data && data.detail;
        if (Array.isArray(msg)) msg = msg.map(x => (x && (x.msg || x.message)) || '参数不正确').join('；');
        if (!msg) msg = '服务返回 ' + res.status;
        const err = new Error(typeof msg === 'string' ? msg : '请求未成功');
        err.status = res.status;
        throw err;
      }
      return data;
    }).catch(err => {
      if (err && err.name === 'AbortError') throw new Error('请求超时，请稍后重试');
      if (err && /Failed to fetch|NetworkError|Load failed/i.test(err.message || '')) throw new Error('无法连接本机服务，请确认服务已启动');
      throw err;
    }).finally(() => { if (timer) window.clearTimeout(timer); });
  }

  /* ── ledger state & hydration ── */
  function updateOpsMeta() {
    if (!el.ovMeta) return;
    const total = Math.max((state.ops.orders || []).length, state.reviewed.size);
    const issued = state.issued.size;
    let text; let done = false;
    if (!total) text = '全国 ' + N + ' 城 · ' + SNAP_MD;
    else if (!issued) { text = '已研判 ' + total + ' 城'; done = true; }
    else if (issued >= total) { text = '已签发 ' + issued + ' 城'; done = true; }
    else { text = '已签发 ' + issued + ' 城 · 待签 ' + (total - issued) + ' 城'; done = true; }
    el.ovMeta.textContent = text;
    el.ovMeta.classList.toggle('done', done);
  }
  function updateLedgerBadges() {
    const n = (state.ops.orders || []).length;
    [el.ledgerCount, el.menuLedgerCount].forEach(x => { if (!x) return; x.textContent = String(n); x.hidden = n === 0; });
  }
  function refreshOpsUI() {
    updateOpsMeta();
    updateLedgerBadges();
    syncSelection();
    if (!state.inProgress) {
      const c = cityByName.get(state.selected);
      if (c) updateWorkOrder(c);
    }
    if (el.dlgLedger && el.dlgLedger.open) renderLedger();
  }
  function applyOpsState(s) {
    const orders = (s && Array.isArray(s.orders) ? s.orders : []).filter(o => o && o.city);
    state.ops = { orders: orders, events: s && Array.isArray(s.events) ? s.events : [] };
    state.opsLoaded = true;
    state.opsError = '';
    state.reviewed = new Set(orders.map(o => o.city));
    state.issued = new Set(orders.filter(o => isIssuedOrder(o)).map(o => o.city));
    refreshOpsUI();
  }
  function loadOps(force) {
    if (state.opsLoaded && !force) return Promise.resolve(state.ops);
    if (opsPromise) return opsPromise;
    opsPromise = apiCall('/api/ops/state').then(s => {
      applyOpsState(s);
      return state.ops;
    }).catch(err => {
      state.opsError = errText(err);
      showToast('无法读取值班台账：' + state.opsError, true);
      return null;
    }).finally(() => { opsPromise = null; });
    return opsPromise;
  }
  function upsertOrder(order) {
    if (!order || !order.city) return null;
    state.ops.orders = (state.ops.orders || []).filter(o => o.city !== order.city).concat([order]);
    state.reviewed.add(order.city);
    if (isIssuedOrder(order)) state.issued.add(order.city); else state.issued.delete(order.city);
    return order;
  }
  function adoptEvent(ev) {
    if (!ev) return;
    const events = [ev].concat(state.ops.events || []);
    state.ops.events = events.filter((e, i, a) => a.findIndex(x => x.id === e.id) === i).slice(0, 50);
  }
  function persistReview(c) {
    if (reviewSaves[c.n]) return reviewSaves[c.n];
    const rank = rankFor(c.n);
    const payload = {
      order_no: 'WO-1211-' + String(rank).padStart(3, '0'),
      rank: rank, aqi: c.aqi, grade: c.g, province: c.p, operator: OPERATOR, snapshot: SNAP
    };
    const p = apiCall('/api/ops/orders/' + encodeURIComponent(c.n) + '/review', { method: 'POST', body: payload }).then(out => {
      if (!out || !out.order) throw new Error('服务未返回工单');
      adoptEvent(out.event);
      upsertOrder(out.order);
      refreshOpsUI();
      return out.order;
    }).catch(err => {
      showToast(c.n + ' 的研判暂未写入台账：' + errText(err) + '。可稍后重试。', true);
      return null;
    }).finally(() => { delete reviewSaves[c.n]; });
    reviewSaves[c.n] = p;
    return p;
  }
  function onGoClick() {
    const c = cityByName.get(state.selected);
    if (!c) return;
    if (state.inProgress === c.n) return;
    if (state.reviewed.has(c.n)) { openBrief(c.n); return; }
    startReview();
  }

  /* ── brief (render / validate / issue) ── */
  function cityLoc(c) {
    return (c.p === c.n || c.p === c.n + '市') ? c.p : c.p + c.n;
  }
  function defaultSummary(c) {
    const rank = rankFor(c.n);
    const det = DATA.details[c.n] || {};
    let range = '';
    if (det.spark && det.spark.length) {
      const mn = Math.min.apply(null, det.spark), mx = Math.max.apply(null, det.spark);
      range = ' 30 日 AQI 区间 ' + num1(mn) + '–' + num1(mx) + '。';
    }
    const pm = c.pm25 > 75
      ? 'PM2.5 日均 ' + num1(c.pm25) + ' μg/m³，高于二级限值 ' + num1(c.pm25 - 75) + '。'
      : 'PM2.5 日均 ' + num1(c.pm25) + ' μg/m³，低于二级限值 75。';
    const tail = c.aqi > 100
      ? '建议属地加密重点区域巡查，优先压降颗粒物与扬尘排放，并做好公众健康提示。'
      : '整体空气质量平稳，建议维持常态化清扫与涉气源巡查。';
    return '截至 ' + SNAP + '，' + cityLoc(c) + ' AQI 日均 ' + num1(c.aqi) + '（' + c.g + '），全国第 ' + rank + ' 位；' + pm + range + tail;
  }
  function defaultMeasures(c) {
    if (c.aqi > 100) {
      return [
        '加密重点区域道路湿式清扫与雾炮抑尘，压降路面扬尘',
        '对施工工地、堆场与裸露地块开展扬尘专项巡查',
        '加强柴油货车与工程机械路检路查，减少移动源排放',
        (c.pm25 > 110 ? '对重点工业企业开展错峰生产与排放核查' : '对涉气工业企业开展排放核查，确保治理设施稳定运行'),
        '发布公众健康防护提示，建议敏感人群减少户外活动'
      ];
    }
    return [
      '维持重点路段常态化清扫，落实工地与堆场覆盖要求',
      '加强臭氧前体物与涉 VOCs 排放源的巡查，减少日间排放',
      '结合次日预测与早晚高峰，动态调整重点区域保洁频次',
      '严查露天焚烧与餐饮油烟直排，及时处置群众反馈',
      '按预测结果调度值班力量，做好数据异常与舆情响应'
    ];
  }
  function updateBriefMeta() {
    const ta = el.briefBody.querySelector('#briefSummary');
    const c = el.briefBody.querySelector('#briefCount');
    if (ta && c) {
      c.textContent = ta.value.length + ' / 1200';
      c.classList.toggle('warn', ta.value.trim().length < 20);
    }
    const boxes = $$('.bmeasure input', el.briefBody);
    const mc = el.briefBody.querySelector('#briefMCount');
    if (mc) mc.textContent = '已选 ' + boxes.filter(b => b.checked).length + ' / ' + boxes.length;
  }
  function renderBrief(city, order) {
    const c = cityByName.get(city);
    if (!c || !order) return;
    const issued = isIssuedOrder(order);
    state.brief = { city: c.n };
    el.briefTitle.textContent = c.n + ' · 研判简报';
    el.briefSub.textContent = '工单 ' + order.order_no + ' · 快照 ' + (order.snapshot || SNAP) + ' · ' + (issued ? '签发人 ' : '研判人 ') + (order.operator || OPERATOR);
    el.briefStatus.textContent = issued ? '已签发' : '待签发';
    el.briefStatus.classList.toggle('issued', issued);
    const det = DATA.details[c.n] || {};
    const sp = det.spark && det.spark.length ? det.spark : null;
    const mn = sp ? Math.min.apply(null, sp) : null;
    const mx = sp ? Math.max.apply(null, sp) : null;
    const di = sp ? sp.indexOf(mx) : -1;
    const peakDate = sp && det.dates && det.dates[di] ? shortDate(det.dates[di]) : '—';
    const summary = issued ? (order.summary || '') : defaultSummary(c);
    const measures = issued ? (order.measures || []) : defaultMeasures(c);
    let html = '<div class="bmeta">' +
      '<div><small>AQI 日均</small><strong>' + num1(c.aqi) + '<em>AQI</em></strong><span>' + esc(c.g) + '</span></div>' +
      '<div><small>PM2.5 日均</small><strong>' + num1(c.pm25) + '<em>μg/m³</em></strong><span>二级限值 75</span></div>' +
      '<div><small>全国排名</small><strong>#' + rankFor(c.n) + '<em>/ ' + N + '</em></strong><span>' + esc(shortProv(c.p)) + '</span></div>' +
      '<div><small>30 日 AQI 区间</small><strong>' + (sp ? num1(mn) + '<em>–</em>' + num1(mx) : '—') + '</strong><span>峰值 ' + esc(peakDate) + '</span></div>' +
      '</div>';
    if (issued) {
      html += '<div class="bsigned"><svg class="ic" aria-hidden="true"><use href="#i-check"/></svg><span><b>' + esc(order.operator || OPERATOR) + '</b> 已于 ' + esc(fmtWhen(order.issued_at)) + ' 签发并归档 · 快照 ' + esc(order.snapshot || SNAP) + '</span></div>';
      html += '<div class="bfield"><div class="bfield-h"><h3>研判结论</h3><span class="bhelp">已签发 · 内容不可修改</span></div><div class="bissuetext" id="briefSummaryRo">' + esc(summary) + '</div></div>';
      html += '<div class="bfield"><div class="bfield-h"><h3>管控建议</h3><span class="bhelp">已归档 ' + measures.length + ' 条</span></div><ul class="bchecklist">' +
        measures.map(m => '<li><svg class="ic" aria-hidden="true"><use href="#i-check"/></svg><span>' + esc(m) + '</span></li>').join('') + '</ul></div>';
    } else {
      html += '<div class="bfield"><div class="bfield-h"><label for="briefSummary">研判结论</label><span class="bhelp">写入台账前可修改 · <span class="bcount" id="briefCount"></span></span></div>' +
        '<textarea class="btextarea" id="briefSummary" maxlength="1200" spellcheck="false" placeholder="写清判断依据与处置建议（至少 20 字）">' + esc(summary) + '</textarea></div>';
      html += '<div class="bfield"><div class="bfield-h"><h3>管控建议</h3><span class="bhelp">勾选随简报签发 · <span class="bcount" id="briefMCount"></span></span></div><div class="bmeasures">' +
        measures.map((m, i) => '<label class="bmeasure"><input type="checkbox" data-bmi="' + i + '" value="' + esc(m) + '"' + (i < 3 ? ' checked' : '') + '><span>' + (i >= 3 ? '<em class="bopt">备选</em>' : '') + esc(m) + '</span></label>').join('') + '</div></div>';
      html += '<div class="bfail" id="briefFail" role="alert" hidden></div>';
    }
    el.briefBody.innerHTML = html;
    el.briefBody.scrollTop = 0;
    el.briefHint.textContent = issued
      ? ('已归档至本机台账 · ' + fmtWhen(order.issued_at) + ' · 可下载 Markdown 副本')
      : '提交即写入值班台账；签发后内容将不可修改，简报以当前快照为口径。';
    el.briefDownload.hidden = !issued;
    el.briefIssue.hidden = issued;
    el.briefCloseS.hidden = !issued;
    el.briefIssue.disabled = false;
    el.briefIssue.textContent = '签发并归档';
    el.briefIssue.removeAttribute('aria-disabled');
    updateBriefMeta();
  }
  async function openBrief(city) {
    const c = cityByName.get(city || state.selected);
    if (!c) return;
    if (state.inProgress === c.n) return;
    if (!state.reviewed.has(c.n) && !state.issued.has(c.n)) {
      showToast('请先完成该城市的研判，再打开简报。');
      return;
    }
    const req = ++briefReq;
    let order = orderFor(c.n);
    if (!order && !state.opsLoaded) {
      await loadOps();
      if (req !== briefReq) return;
      order = orderFor(c.n);
    }
    if (!order) {
      order = await persistReview(c);
      if (req !== briefReq) return;
    }
    if (!order) {
      showToast('暂未取得研判记录，请稍后重试。', true);
      return;
    }
    state.issueBusy = false;
    renderBrief(c.n, order);
    openDialog('dlgBrief');
    window.requestAnimationFrame(() => {
      if (req !== briefReq || !el.dlgBrief.open || !state.brief || state.brief.city !== c.n) return;
      const ta = el.briefBody.querySelector('#briefSummary');
      const target = ta || el.briefDownload;
      if (target && !target.hidden) target.focus({ preventScroll: true });
    });
  }
  function briefMarkdown(order) {
    const c = cityByName.get(order.city) || {};
    const lines = [
      '# 岚序 Lanxu · 研判简报', '',
      '- 城市：' + order.city + (c.p ? '（' + c.p + '）' : ''),
      '- 工单：' + order.order_no + ' · 全国第 ' + (order.rank || rankFor(order.city)) + ' 位 · AQI ' + num1(order.aqi) + '（' + order.grade + '）',
      '- 快照：' + (order.snapshot || SNAP),
      '- 签发人：' + (order.operator || OPERATOR),
      '- 签发时间：' + fmtWhen(order.issued_at), '',
      '## 研判结论', '', order.summary || '', '',
      '## 管控建议', ''
    ];
    (order.measures || []).forEach((m, i) => lines.push((i + 1) + '. ' + m));
    lines.push('', '---', '岚序 Lanxu · 全国空气质量值班台', '本简报依据全国城市空气质量日均值快照与值班研判生成，仅作值班留档，不替代官方预报与预警。', '');
    return lines.join('\n');
  }
  function downloadBrief() {
    const order = state.brief ? orderFor(state.brief.city) : null;
    if (!order || !isIssuedOrder(order)) return;
    const blob = new Blob([briefMarkdown(order)], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'lanxu-brief-' + (order.snapshot || SNAP) + '-' + order.city + '.md';
    a.style.display = 'none';
    // A programmatic anchor click still bubbles to the document. Keep the
    // download from being mistaken for an outside click that closes the map card.
    a.addEventListener('click', e => e.stopPropagation());
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => { try { URL.revokeObjectURL(url); } catch (e) {} }, 2000);
    ANNOUNCE(order.city + '研判简报已生成 Markdown 下载。');
  }
  async function issueBrief() {
    if (state.issueBusy || !state.brief) return;
    const city = state.brief.city;
    const order = orderFor(city);
    if (!order || isIssuedOrder(order)) return;
    const ta = el.briefBody.querySelector('#briefSummary');
    const boxes = $$('.bmeasure input', el.briefBody);
    const fail = el.briefBody.querySelector('#briefFail');
    const setFail = msg => { if (fail) { fail.textContent = msg; fail.hidden = !msg; } };
    const summary = ta ? ta.value.trim() : '';
    const measures = boxes.filter(b => b.checked).map(b => b.value.trim());
    setFail('');
    if (summary.length < 20) {
      setFail('研判结论至少需要 20 字，请补充判断依据或处置建议。');
      if (ta) ta.focus();
      return;
    }
    if (summary.length > 1200) {
      setFail('研判结论不能超过 1200 字。');
      if (ta) ta.focus();
      return;
    }
    if (!measures.length) {
      setFail('请至少勾选 1 条管控建议。');
      if (boxes[0]) boxes[0].focus();
      return;
    }
    if (measures.some(m => m.length < 2 || m.length > 100)) {
      setFail('管控建议需在 2–100 字之间，请调整勾选项。');
      return;
    }
    state.issueBusy = true;
    el.briefIssue.disabled = true;
    el.briefIssue.textContent = '签发中…';
    el.briefHint.textContent = '正在写入值班台账并归档简报…';
    try {
      const out = await apiCall('/api/ops/orders/' + encodeURIComponent(city) + '/issue', {
        method: 'POST', body: { summary: summary, measures: measures, operator: OPERATOR }
      });
      if (!out || !out.order) throw new Error('服务未返回工单');
      const wasIssued = state.issued.has(city);
      adoptEvent(out.event);
      upsertOrder(out.order);
      refreshOpsUI();
      state.issueBusy = false;
      renderBrief(city, out.order);
      if (!wasIssued) addIssuedFeed(cityByName.get(city), motionOK && !STILL);
      ANNOUNCE(city + '研判简报已签发，' + (out.order.measures || measures).length + ' 条管控建议已归档。');
      window.requestAnimationFrame(() => {
        if (!el.dlgBrief.open || !state.brief || state.brief.city !== city) return;
        el.briefDownload.focus({ preventScroll: true });
      });
    } catch (err) {
      state.issueBusy = false;
      if (state.brief && state.brief.city === city) {
        el.briefIssue.disabled = false;
        el.briefIssue.textContent = '签发并归档';
        el.briefHint.textContent = '提交即写入值班台账；签发后内容将不可修改，简报以当前快照为口径。';
        setFail('签发未完成：' + errText(err) + '。内容已保留，请检查后重试。');
        el.briefIssue.focus({ preventScroll: true });
      }
      showToast('签发未完成：' + errText(err), true);
    }
  }
  function addIssuedFeed(c, animate) {
    if (!c) return;
    const key = 'issued:' + c.n;
    if (state.feed.some(r => r.key === key)) return;
    const order = orderFor(c.n);
    const row = {
      avatar: '值', name: OPERATOR, msg: c.n + '研判简报已签发，' + ((order && order.measures) || []).length + ' 条管控建议已归档。',
      time: '刚刚', city: c.n, isNew: true, key: key
    };
    state.feed.unshift(row);
    while (state.feed.length > 3) state.feed.pop();
    const li = feedItem(row);
    if (!animate || !motionOK) {
      el.feedList.prepend(li);
      while (el.feedList.children.length > 3) el.feedList.lastElementChild.remove();
      return;
    }
    el.feedList.prepend(li);
    const btn = li.querySelector('.frow');
    const h = btn.getBoundingClientRect().height || 63 * cssUnit();
    li.style.height = '0px';
    li.style.overflow = 'hidden';
    const a1 = li.animate([{ height: '0px' }, { height: h + 'px' }], { duration: 450, easing: EASE, fill: 'both' });
    const a2 = btn.animate([{ opacity: 0, transform: 'translate3d(0,-8px,0)' }, { opacity: 1, transform: 'translate3d(0,0,0)' }], { duration: 380, delay: 80, easing: EASE, fill: 'both' });
    a1.finished.then(() => {
      li.style.height = '';
      li.style.overflow = '';
      a1.cancel();
      a2.cancel();
    }).catch(() => {});
    const extras = Array.from(el.feedList.children).slice(3);
    extras.forEach(last => {
      const la = last.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 300, easing: EASE, fill: 'both' });
      la.finished.then(() => { last.remove(); la.cancel(); }).catch(() => {});
    });
  }

  /* ── duty ledger ── */
  function ldStat(label, value, unit, sub) {
    return '<div class="ldstat"><small>' + esc(label) + '</small><strong>' + esc(String(value)) + ' <em>' + esc(unit) + '</em></strong><span>' + esc(sub) + '</span></div>';
  }
  function renderLedger() {
    if (!el.ledgerBody) return;
    if (!state.opsLoaded) {
      if (state.opsError) {
        el.ledgerSub.textContent = '台账暂时读不到';
        el.ledgerBody.innerHTML = '<div class="ldempty"><div class="ldempty-ic"><svg class="ic" aria-hidden="true"><use href="#i-book"/></svg></div><h3>台账暂时读不到</h3><p>' + esc(state.opsError) + '</p><button class="btn ghost" type="button" data-ledger-retry>重新读取</button></div>';
      } else {
        el.ledgerSub.textContent = '正在读取值班台账';
        el.ledgerBody.innerHTML = '<div class="ldempty"><div class="ldempty-ic"><svg class="ic" aria-hidden="true"><use href="#i-book"/></svg></div><h3>正在读取值班台账…</h3><p>从本机 SQLite 读取研判记录与签发状态。</p></div>';
      }
      return;
    }
    const orders = (state.ops.orders || []).slice().sort((a, b) => String(b.updated_at || '').localeCompare(String(a.updated_at || '')));
    const issued = orders.filter(isIssuedOrder).length;
    const pending = orders.length - issued;
    el.ledgerSub.textContent = orders.length ? ('共 ' + orders.length + ' 条研判记录 · 待签发 ' + pending + ' · 已签发 ' + issued) : '尚无研判记录';
    if (!orders.length) {
      el.ledgerBody.innerHTML = '<div class="ldempty"><div class="ldempty-ic"><svg class="ic" aria-hidden="true"><use href="#i-book"/></svg></div><h3>台账还是空的</h3><p>在城市卡片里完成三步研判并签发，工单、结论与管控建议就会留在这里。刷新页面或重启服务后仍可追溯。</p></div>';
      return;
    }
    let html = '<div class="ldstats">' +
      ldStat('研判记录', orders.length, '条', '全部已归档工单') +
      ldStat('待签发', pending, '条', '研判完成，等待签发') +
      ldStat('已签发', issued, '条', '已归档并生成简报') + '</div>';
    html += '<div class="ldhead" aria-hidden="true"><span>工单</span><span>城市</span><span>AQI</span><span>状态</span><span>时间</span><span></span></div>';
    orders.forEach(o => {
      const isIss = isIssuedOrder(o);
      html += '<button class="ldrow' + (isIss ? ' issued' : '') + '" type="button" data-brief-city="' + esc(o.city) + '" data-keep-detail>' +
        '<span class="ldno">' + esc(o.order_no) + '</span>' +
        '<span class="ldcity"><strong>' + esc(o.city) + '</strong><small>' + esc(shortProv(o.province || '')) + ' · ' + (isIss ? '已签发' : '待签发') + ' · <span class="ldmob">' + esc(fmtWhen(o.updated_at)) + '</span></small></span>' +
        '<span class="ldaqi">' + num1(o.aqi) + '</span>' +
        '<span class="ldpill">' + (isIss ? '已签发' : '待签发') + '</span>' +
        '<span class="ldtime">' + esc(fmtWhen(isIss && o.issued_at ? o.issued_at : o.updated_at)) + '</span>' +
        '<svg class="ic ldgo" aria-hidden="true"><use href="#i-arrow-ur"/></svg></button>';
    });
    el.ledgerBody.innerHTML = html;
    el.ledgerBody.scrollTop = 0;
  }
  function openLedger() {
    const req = ++ledgerReq;
    renderLedger();
    openDialog('dlgLedger');
    const focusFirst = () => {
      if (req !== ledgerReq || !el.dlgLedger.open) return;
      const t = el.ledgerBody.querySelector('.ldrow') || el.ledgerBody.querySelector('[data-ledger-retry]') || el.dlgLedger.querySelector('.dlghead [data-close]');
      if (t) t.focus({ preventScroll: true });
    };
    if (!state.opsLoaded) {
      loadOps().then(() => {
        if (req !== ledgerReq) return;
        renderLedger();
        focusFirst();
      });
    } else {
      window.requestAnimationFrame(focusFirst);
    }
  }

  /* ── city file (yearly series + hourly / forecast) ── */
  function cfYearPoints(cf, metric) {
    const d = cf && cf.data ? cf.data[metric === 'pm25' ? 'pm' : 'aqi'] : null;
    if (!d || !Array.isArray(d.points)) return [];
    return d.points.filter(p => p && p.v != null && isFinite(+p.v)).map(p => ({ t: String(p.t), v: +p.v }));
  }
  function cfHourPoints(cf) {
    const d = cf && cf.data ? cf.data.hour : null;
    if (!d || !Array.isArray(d.points)) return [];
    return d.points.map(p => ({ t: String(p.t), v: p.v == null ? null : +p.v }));
  }
  function cfPredPoints(cf) {
    const d = cf && cf.data ? cf.data.pred : null;
    if (!d || !Array.isArray(d.points)) return [];
    return d.points.map(p => ({ t: String(p.t), v: p.v == null ? null : +p.v }));
  }
  function cfHourShort(t) {
    const s = String(t || '');
    const m = /(\d{2})(?::\d{2})?$/.exec(s);
    return (m ? m[1] : s) + ':00';
  }
  function cfPeak(points) {
    let best = -1;
    points.forEach((p, i) => { if (p.v != null && (best < 0 || p.v > points[best].v)) best = i; });
    return best;
  }
  function cfMean(points) {
    let sum = 0, n = 0;
    points.forEach(p => { if (p.v != null) { sum += p.v; n++; } });
    return n ? sum / n : null;
  }
  function cfNiceMax(v) {
    if (!(v > 0)) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    const n = v / p;
    const steps = [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    let s = 10;
    for (let i = 0; i < steps.length; i++) { if (n <= steps[i] + 1e-9) { s = steps[i]; break; } }
    return s * p;
  }
  function cfYLabels(nice) {
    return [1, 2 / 3, 1 / 3, 0].map(f => {
      const v = nice * f;
      const full = Math.abs(v - Math.round(v)) < 0.05 ? String(Math.round(v)) : num1(v);
      return '<div class="cfylab" style="bottom:' + (f * 100).toFixed(2) + '%"><span class="cfyfull">' + full + '</span><span class="cfyshort">' + Math.round(v) + '</span></div>';
    }).join('');
  }
  function cfGrid() {
    return '<div class="cfgrid" aria-hidden="true"><span class="cfgline" style="bottom:100%"></span><span class="cfgline" style="bottom:66.6667%"></span><span class="cfgline" style="bottom:33.3333%"></span><span class="cfbase"></span></div>';
  }
  function cfStat(label, valueHtml, sub, cls) {
    return '<div class="cfstat"><small>' + esc(label) + '</small><strong>' + valueHtml + '</strong><span' + (cls ? ' class="' + cls + '"' : '') + '>' + esc(sub) + '</span></div>';
  }
  function cfHintText(cf) {
    if (!cf) return '';
    if (cf.loading) return '正在读取…';
    if (cf.tab === 'year') {
      const pts = cfYearPoints(cf, cf.metric);
      if (pts.length) return pts[0].t + '–' + pts[pts.length - 1].t + ' · 年均值';
      return '年度年均值';
    }
    const h = cf.data && cf.data.hour;
    const p = cf.data && cf.data.pred;
    const hd = h && h.date ? shortDate(h.date) : '';
    let pd = '';
    if (p && p.points && p.points[0]) pd = String(p.points[0].t).slice(5, 10);
    return [hd ? hd + ' 实况' : '实况', pd ? pd + ' 预测' : '次日预测'].join(' · ');
  }
  function syncCfTabs() {
    const cf = state.cityFile;
    const tab = cf ? cf.tab : 'year';
    [[el.cfTabYear, 'year'], [el.cfTabDay, 'day']].forEach(pair => {
      const b = pair[0];
      if (!b) return;
      const on = tab === pair[1];
      b.classList.toggle('on', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
      b.tabIndex = on ? 0 : -1;
    });
    if (el.cfBody) el.cfBody.setAttribute('aria-labelledby', tab === 'year' ? 'cfTabYear' : 'cfTabDay');
    if (el.cfHint) el.cfHint.textContent = cfHintText(cf);
  }
  function cfErrorState(title, msg) {
    return '<div class="cfstate" data-cf-state="error"><strong>' + esc(title) + '</strong><p>' + esc(msg || '接口暂时没有返回数据。') + '</p><button class="btn ghost" type="button" data-cfretry>重新读取</button></div>';
  }
  function cfStatsYear(cf) {
    const faq = cfYearPoints(cf, 'aqi');
    const fpm = cfYearPoints(cf, 'pm25');
    let html = '<div class="cfstats">';
    if (faq.length) {
      const a = faq[0], z = faq[faq.length - 1];
      const diff = z.v - a.v;
      const pct = a.v ? diff / a.v * 100 : 0;
      const move = Math.abs(pct) < 0.05 ? '与 ' + a.t + ' 持平' : ('较 ' + a.t + (diff <= 0 ? ' 下降 ' : ' 上升 ') + num1(Math.abs(pct)) + '%');
      html += cfStat('AQI 年均 · ' + z.t, num1(z.v) + '<em>AQI</em>', move, diff <= 0 ? 'down' : 'up');
      const mean = faq.reduce((s, p) => s + p.v, 0) / faq.length;
      const best = faq.reduce((b, p) => p.v < b.v ? p : b, faq[0]);
      html += cfStat(faq.length + ' 年 AQI 均值', num1(mean) + '<em>AQI</em>', faq[0].t + '–' + z.t + ' 算术平均');
      html += cfStat('最优年份', best.t, '年均 AQI ' + num1(best.v), 'down');
    } else {
      html += cfStat('AQI 年均', '—', '年度序列暂缺') + cfStat(faq.length ? '历史均值' : '12 年 AQI 均值', '—', '年度序列暂缺') + cfStat('最优年份', '—', '年度序列暂缺');
    }
    if (fpm.length) {
      const a = fpm[0], z = fpm[fpm.length - 1];
      const diff = z.v - a.v;
      const pct = a.v ? diff / a.v * 100 : 0;
      const move = Math.abs(pct) < 0.05 ? '与 ' + a.t + ' 持平' : ('较 ' + a.t + (diff <= 0 ? ' 下降 ' : ' 上升 ') + num1(Math.abs(pct)) + '%');
      html += cfStat('PM2.5 年均 · ' + z.t, num1(z.v) + '<em>μg/m³</em>', move, diff <= 0 ? 'down' : 'up');
    } else {
      html += cfStat('PM2.5 年均', '—', '年度序列暂缺');
    }
    return html + '</div>';
  }
  function cfStatsDay(hp, pp, cf) {
    const hv = cfMean(hp), pv = cfMean(pp);
    const hi = cfPeak(hp), pi = cfPeak(pp);
    const hd = cf.data && cf.data.hour && cf.data.hour.date ? shortDate(cf.data.hour.date) : '';
    let html = '<div class="cfstats">';
    html += cfStat('当日均值', hv == null ? '—' : num1(hv) + '<em>μg/m³</em>', hv == null ? '实况暂不可用' : (hd + ' · 24 小时实况'));
    html += cfStat('当日峰值', hi < 0 ? '—' : num1(hp[hi].v) + '<em>μg/m³</em>', hi < 0 ? '实况暂不可用' : ('出现于 ' + cfHourShort(hp[hi].t)));
    html += cfStat('次日预测均值', pv == null ? '—' : num1(pv) + '<em>μg/m³</em>', pv == null ? '预测暂不可用' : '24 个逐时预测');
    html += cfStat('预测峰值', pi < 0 ? '—' : num1(pp[pi].v) + '<em>μg/m³</em>', pi < 0 ? '预测暂不可用' : ('出现于 ' + cfHourShort(pp[pi].t)));
    return html + '</div>';
  }
  function cfModelNote(cf) {
    const p = cf.data && cf.data.pred;
    if (!p) return '';
    const m = p.metrics || {};
    const bits = [];
    bits.push(p.method ? String(p.method).toUpperCase() : '统计模型');
    if (p.window) bits.push('训练区间 ' + String(Array.isArray(p.window) ? p.window.join('–') : p.window).replace('..', '–'));
    if (m.rmse != null) bits.push('RMSE ' + Number(m.rmse).toFixed(2) + (m.persistence_rmse != null ? ' vs 持续性 ' + Number(m.persistence_rmse).toFixed(2) : '') + ' μg/m³');
    if (m.skill != null) bits.push('技能 ' + Number(m.skill).toFixed(3));
    if (m.r2 != null) bits.push('R² ' + Number(m.r2).toFixed(3));
    return bits.join(' · ');
  }
  function cfYearTipText(cf, p) {
    return p.t + ' · ' + (cf.metric === 'aqi' ? 'AQI ' + num1(p.v) : 'PM2.5 ' + num1(p.v) + ' μg/m³');
  }
  function placeCfTip(tip, plot, cx, bottom) {
    if (!tip || !plot) return;
    const pw = plot.clientWidth;
    const ph = plot.clientHeight;
    const tw = tip.offsetWidth || 80;
    const th = tip.offsetHeight || 24;
    // Keep the whole capsule inside the plot so it never wanders into the
    // neighbouring panel, the dialog edge or the chart's header statistics.
    tip.style.left = clamp(cx - tw / 2, 2, Math.max(2, pw - tw - 2)) + 'px';
    tip.style.bottom = clamp(bottom, 6, Math.max(6, ph - th - 4)) + 'px';
  }
  function updateYearTip() {
    const cf = state.cityFile;
    if (!cf || cf.tab !== 'year') return;
    const pts = cfYearPoints(cf, cf.metric);
    const chart = el.cfBody.querySelector('.cfchart');
    if (!chart) return;
    const tip = chart.querySelector('.cftip');
    const bars = $$('.cfbar', chart);
    let idx = cf.selYear;
    if (!Number.isInteger(idx) || idx < 0 || idx >= pts.length) { idx = pts.length - 1; cf.selYear = idx; }
    bars.forEach((b, i) => b.classList.toggle('on', i === idx));
    if (!tip) return;
    const p = pts[idx];
    if (!p) { tip.classList.remove('on'); return; }
    tip.textContent = cfYearTipText(cf, p);
    const bar = bars[idx];
    const fill = bar && bar.querySelector('.cfbarfill');
    const plot = chart.querySelector('.cfplot');
    if (!bar || !fill || !plot) return;
    const pr = plot.getBoundingClientRect();
    const br = bar.getBoundingClientRect();
    const fr = fill.getBoundingClientRect();
    placeCfTip(tip, plot, br.left - pr.left + br.width / 2, pr.bottom - fr.top);
    tip.classList.add('on');
  }
  function updateHourTip(kind) {
    const cf = state.cityFile;
    if (!cf || cf.tab !== 'day') return;
    const isPred = kind === 'pred';
    const pts = isPred ? cfPredPoints(cf) : cfHourPoints(cf);
    const idx = isPred ? cf.selPred : cf.selHour;
    const chart = el.cfBody.querySelector('.hfchart[data-kind="' + kind + '"]');
    if (!chart) return;
    const tip = chart.querySelector('.cftip');
    const bars = $$('.hfbar', chart);
    bars.forEach((b, i) => b.classList.toggle('on', i === idx));
    if (!tip) return;
    const p = pts[idx];
    if (!p || p.v == null) { tip.classList.remove('on'); return; }
    tip.textContent = cfHourShort(p.t) + ' · ' + (isPred ? '预测 ' : '') + num1(p.v) + ' μg/m³';
    const bar = bars[idx];
    const fill = bar && bar.querySelector('.hfbarfill');
    const plot = chart.querySelector('.hfplot');
    if (!bar || !fill || !plot) return;
    const pr = plot.getBoundingClientRect();
    const br = bar.getBoundingClientRect();
    const fr = fill.getBoundingClientRect();
    placeCfTip(tip, plot, br.left - pr.left + br.width / 2, pr.bottom - fr.top);
    tip.classList.add('on');
  }
  function selectCfBar(kind, idx) {
    const cf = state.cityFile;
    if (!cf) return;
    if (kind === 'year') {
      const pts = cfYearPoints(cf, cf.metric);
      if (!pts[idx]) return;
      cf.selYear = idx;
      $$('.cfbar', el.cfBody).forEach((b, i) => b.classList.toggle('on', i === idx));
      updateYearTip();
    } else {
      const pts = kind === 'pred' ? cfPredPoints(cf) : cfHourPoints(cf);
      if (!pts[idx] || pts[idx].v == null) return;
      if (kind === 'pred') cf.selPred = idx; else cf.selHour = idx;
      const chart = el.cfBody.querySelector('.hfchart[data-kind="' + kind + '"]');
      if (chart) $$('.hfbar', chart).forEach((b, i) => b.classList.toggle('on', i === idx));
      updateHourTip(kind);
    }
  }
  function resetCf(kind) {
    const cf = state.cityFile;
    if (!cf) return;
    if (kind === 'year') {
      const pts = cfYearPoints(cf, cf.metric);
      if (pts.length) selectCfBar('year', pts.length - 1);
    } else {
      const pts = kind === 'pred' ? cfPredPoints(cf) : cfHourPoints(cf);
      const p = cfPeak(pts);
      if (p >= 0) selectCfBar(kind, p);
    }
  }
  function bindCfCharts() {
    const yc = el.cfBody.querySelector('.cfchart');
    if (yc) yc.addEventListener('pointerleave', () => resetCf('year'));
    $$('.hfchart', el.cfBody).forEach(ch => ch.addEventListener('pointerleave', () => resetCf(ch.dataset.kind)));
  }
  function cfHourPanel(kind, points, nice, cf, raw) {
    const isPred = kind === 'pred';
    const title = isPred ? '次日逐时预测' : '24 小时实况';
    const errMsg = (cf.data.errs && (isPred ? cf.data.errs.pred : cf.data.errs.hour)) || '';
    let sub = 'PM2.5 · 逐时值';
    if (raw) {
      if (isPred) sub = cf.data.pred && cf.data.pred.points && cf.data.pred.points[0] ? String(cf.data.pred.points[0].t).slice(0, 10) + ' · PM2.5' : 'PM2.5 · 24 小时';
      else if (raw.date) sub = raw.date + ' · PM2.5 逐时值';
    }
    if (!points.length) {
      return '<div class="cfpanel' + (isPred ? ' forecast' : '') + '" data-cf-panel="' + kind + '"><div class="cfpanel-head"><div><h3>' + title + '</h3><p>' + esc(sub) + '</p></div></div><div class="cfmiss">' + (isPred ? '次日预测暂不可用' : '24 小时实况暂不可用') + (errMsg ? '：' + esc(errMsg) : '') + '</div></div>';
    }
    const pi = cfPeak(points);
    const peak = pi >= 0 ? points[pi].v : null;
    const pk = '<div class="cfpk"><small>' + (isPred ? '预测峰值' : '当日峰值') + '</small><strong>' + (peak == null ? '—' : num1(peak) + ' μg/m³') + '</strong></div>';
    const sel = isPred ? cf.selPred : cf.selHour;
    const bars = points.map((p, i) => {
      if (p.v == null) {
        return '<button type="button" class="hfbar" data-cf-kind="' + kind + '" data-cf-i="' + i + '" aria-label="' + esc(cfHourShort(p.t)) + ' 缺测" disabled><span class="hfbarfill" aria-hidden="true" style="--h:0"></span></button>';
      }
      const pct = clamp(p.v / nice * 100, 0, 100);
      return '<button type="button" class="hfbar' + (i === sel ? ' on' : '') + '" data-cf-kind="' + kind + '" data-cf-i="' + i + '" aria-label="' + esc((isPred ? '预测 ' : '') + cfHourShort(p.t) + ' ' + num1(p.v) + ' μg/m³') + '" style="--h:' + pct.toFixed(2) + '"><span class="hfbarfill" aria-hidden="true"></span></button>';
    }).join('');
    const n = points.length;
    const xs = Array.from(new Set(n === 24 ? [0, 6, 12, 18, 23] : [0, Math.floor((n - 1) / 4), Math.floor((n - 1) / 2), Math.floor((n - 1) * 3 / 4), n - 1]));
    const xlab = xs.map(i => '<span>' + cfHourShort(points[i].t) + '</span>').join('');
    let html = '<div class="cfpanel' + (isPred ? ' forecast' : '') + '" data-cf-panel="' + kind + '"><div class="cfpanel-head"><div><h3>' + title + '</h3><p>' + esc(sub) + '</p></div>' + pk + '</div>';
    html += '<div class="hfchart" data-kind="' + kind + '"><div class="cfycol" aria-hidden="true">' + cfYLabels(nice) + '</div>' +
      '<div class="hfplot">' + cfGrid() + '<div class="hfbars">' + bars + '</div><div class="cftip" data-cf-tip="' + kind + '" aria-hidden="true"></div></div>' +
      '<div class="hfxaxis" aria-hidden="true">' + xlab + '</div></div></div>';
    return html;
  }
  function renderDay(cf) {
    const hp = cfHourPoints(cf);
    const pp = cfPredPoints(cf);
    let allMax = 0;
    hp.concat(pp).forEach(p => { if (p.v != null && p.v > allMax) allMax = p.v; });
    const nice = cfNiceMax(allMax);
    if (!hp[cf.selHour] || hp[cf.selHour].v == null) cf.selHour = cfPeak(hp);
    if (!pp[cf.selPred] || pp[cf.selPred].v == null) cf.selPred = cfPeak(pp);
    let html = cfStatsDay(hp, pp, cf);
    html += '<div class="cfpanels">' + cfHourPanel('hour', hp, nice, cf, cf.data.hour) + cfHourPanel('pred', pp, nice, cf, cf.data.pred) + '</div>';
    if (cf.data && cf.data.pred) {
      html += '<p class="cfnote"><b>预测口径：</b>' + esc(cfModelNote(cf)) + '。逐时统计估计用于值班排序与提前准备，不替代官方预报与预警。</p>';
    }
    if (hp.length && cf.data && cf.data.pred && !pp.length) html += '<p class="cfnote">次日预测暂不可用，以上仅展示当日实况。</p>';
    el.cfBody.innerHTML = html;
    bindCfCharts();
    window.requestAnimationFrame(() => { updateHourTip('hour'); updateHourTip('pred'); });
  }
  function renderYear(cf) {
    let metric = cf.metric;
    let pts = cfYearPoints(cf, metric);
    if (!pts.length) {
      const other = metric === 'aqi' ? 'pm25' : 'aqi';
      if (cfYearPoints(cf, other).length) { metric = other; cf.metric = other; pts = cfYearPoints(cf, metric); }
    }
    if (!pts.length) {
      const em = [cf.data && cf.data.errs && cf.data.errs.aqi, cf.data && cf.data.errs && cf.data.errs.pm].filter(Boolean)[0] || '年度序列为空。';
      el.cfBody.innerHTML = cfErrorState('年度序列暂时不可用', em);
      return;
    }
    let sel = cf.selYear;
    if (!Number.isInteger(sel) || sel < 0 || sel >= pts.length) { sel = pts.length - 1; cf.selYear = sel; }
    const nice = cfNiceMax(Math.max.apply(null, pts.map(p => p.v)));
    const isAqi = metric === 'aqi';
    const ylab = isAqi ? 'AQI' : 'PM2.5';
    // Grid tracks follow the actual series length: most cities have 12 years,
    // some 13 (2014–2026), and a few only one or two. Never assume 12 columns.
    const cbn = pts.length;
    const xon = new Set();
    if (cbn <= 7) {
      pts.forEach((_, i) => xon.add(i));
    } else {
      for (let i = 0; i < cbn - 1; i += 2) xon.add(i);
      xon.add(cbn - 1);
    }
    const xshown = Math.max(1, xon.size);
    let html = cfStatsYear(cf);
    html += '<div class="cfchartwrap" data-cf-chart="year" style="--cbn:' + cbn + ';--shown:' + xshown + '"><div class="cfcharthead"><div><h3>' + ylab + ' 年度均值</h3><p>' + pts[0].t + '–' + pts[pts.length - 1].t + ' · ' + pts.length + ' 个年度 · 全国城市算术平均</p></div>' +
      '<div class="cfmetric" role="group" aria-label="切换年度指标"><button type="button" class="' + (isAqi ? 'on' : '') + '" data-cfmetric="aqi" aria-pressed="' + (isAqi ? 'true' : 'false') + '">AQI</button><button type="button" class="' + (!isAqi ? 'on' : '') + '" data-cfmetric="pm25" aria-pressed="' + (!isAqi ? 'true' : 'false') + '">PM2.5</button></div></div>';
    html += '<div class="cfchart"><div class="cfycol" aria-hidden="true">' + cfYLabels(nice) + '</div>' +
      '<div class="cfplot">' + cfGrid() + '<div class="cfbars">' + pts.map((p, i) => {
        const pct = clamp(p.v / nice * 100, 0, 100);
      return '<button type="button" class="cfbar' + (i === sel ? ' on' : '') + '" data-cf-i="' + i + '" style="--h:' + pct.toFixed(2) + '" aria-label="' + esc(p.t + ' ' + ylab + ' ' + num1(p.v)) + '"><span class="cfdot" aria-hidden="true"></span><span class="cfbarfill" aria-hidden="true"></span></button>';
      }).join('') + '</div><div class="cftip" aria-hidden="true"></div></div>' +
      '<div class="cfxaxis" aria-hidden="true">' + pts.map((p, i) => '<span' + (xon.has(i) ? ' class="cfx-on"' : '') + '>' + esc(p.t) + '</span>').join('') + '</div></div>';
    html += '<p class="cfnote">' + esc(pts[pts.length - 1].t) + ' 年为部分年度（12 月为月初至今），同比变化仅作趋势参考。悬停、点击或聚焦柱体查看数值。' + (!isAqi ? ' PM2.5 二级年均参考限值为 35 μg/m³。' : '') + '</p></div>';
    el.cfBody.innerHTML = html;
    el.cfFoot.textContent = '年度为 ' + (pts[0].t === pts[pts.length - 1].t ? pts[0].t : pts[0].t + '–' + pts[pts.length - 1].t) + ' 年均；实况与预测为 24 小时逐时值。口径见「数据与方法」。';
    bindCfCharts();
    window.requestAnimationFrame(updateYearTip);
  }
  function renderCityFile() {
    const cf = state.cityFile;
    if (!cf) return;
    syncCfTabs();
    if (cf.loading) {
      el.cfBody.innerHTML = '<div class="cfstate" data-cf-state="loading"><strong>正在调取城市档案…</strong><p>年度序列、24 小时实况与次日预测，一次读取。</p></div>';
      return;
    }
    const d = cf.data || {};
    if (cf.tab === 'year') {
      if (!cfYearPoints(cf, 'aqi').length && !cfYearPoints(cf, 'pm25').length) {
        const em = [d.errs && d.errs.aqi, d.errs && d.errs.pm].filter(Boolean)[0] || '年度序列为空。';
        el.cfBody.innerHTML = cfErrorState('年度序列暂时不可用', em);
        return;
      }
      renderYear(cf);
    } else {
      if (!cfHourPoints(cf).length && !cfPredPoints(cf).length) {
        const em = [d.errs && d.errs.hour, d.errs && d.errs.pred].filter(Boolean)[0] || '逐时数据为空。';
        el.cfBody.innerHTML = cfErrorState('24 小时与预测暂时不可用', em);
        return;
      }
      renderDay(cf);
    }
  }
  async function fetchCityFile(seq) {
    const cf = state.cityFile;
    if (!cf || cf.seq !== seq) return;
    const enc = encodeURIComponent(cf.city);
    const urls = [
      '/api/series?city=' + enc + '&freq=yearly&type=AQI',
      '/api/series?city=' + enc + '&freq=yearly&type=PM2.5',
      '/api/hourly?city=' + enc + '&type=PM2.5',
      '/api/predict?city=' + enc + '&type=PM2.5&hours=24'
    ];
    const res = await Promise.allSettled(urls.map(u => apiCall(u)));
    if (seq !== cfSeq || state.cityFile !== cf || !el.dlgCityFile.open) return;
    const get = i => res[i].status === 'fulfilled' ? res[i].value : null;
    const err = i => res[i].status === 'rejected' ? errText(res[i].reason) : '';
    cf.data = { aqi: get(0), pm: get(1), hour: get(2), pred: get(3), errs: { aqi: err(0), pm: err(1), hour: err(2), pred: err(3) } };
    cf.loading = false;
    cf.selYear = null;
    cf.selHour = null;
    cf.selPred = null;
    renderCityFile();
  }
  function retryCityFile() {
    const cf = state.cityFile;
    if (!cf) return;
    const seq = ++cfSeq;
    cf.seq = seq;
    cf.loading = true;
    cf.data = null;
    cf.selYear = null;
    cf.selHour = null;
    cf.selPred = null;
    renderCityFile();
    fetchCityFile(seq);
  }
  function setCfTab(tab) {
    const cf = state.cityFile;
    if (!cf || cf.tab === tab) return;
    cf.tab = tab;
    el.cfBody.scrollTop = 0;
    renderCityFile();
  }
  function openCityFile(city) {
    const c = cityByName.get(city || state.selected);
    if (!c) return;
    const seq = ++cfSeq;
    state.cityFile = { seq: seq, city: c.n, tab: 'year', metric: 'aqi', selYear: null, selHour: null, selPred: null, loading: true, data: null };
    el.cfTitle.textContent = c.n + ' · 城市档案';
    el.cfSub.textContent = c.p + ' · AQI ' + num1(c.aqi) + '（' + c.g + '） · 全国第 ' + rankFor(c.n) + ' 位';
    el.cfFoot.textContent = '年度为 2015–2026 年均；实况与预测为 24 小时逐时值。口径见「数据与方法」。';
    syncCfTabs();
    renderCityFile();
    openDialog('dlgCityFile');
    window.requestAnimationFrame(() => {
      if (seq !== cfSeq || !el.dlgCityFile.open) return;
      el.cfTabYear.focus({ preventScroll: true });
    });
    fetchCityFile(seq);
  }

  function wirePhase2() {
    if (el.dFile) {
      el.dFile.addEventListener('click', e => {
        e.stopPropagation();
        openCityFile(state.selected);
      });
    }
    if (el.ledgerBtn) {
      el.ledgerBtn.addEventListener('click', e => {
        e.stopPropagation();
        openLedger();
      });
    }
    if (el.go) {
      // go now has a stateful click handler in wireEvents; keep the button from
      // bubbling a second click into the document outside-click cleanup.
      el.go.addEventListener('click', e => e.stopPropagation());
    }
    if (el.briefDownload) el.briefDownload.addEventListener('click', downloadBrief);
    if (el.briefIssue) el.briefIssue.addEventListener('click', issueBrief);
    if (el.briefBody) {
      el.briefBody.addEventListener('input', e => {
        if (e.target && e.target.id === 'briefSummary') updateBriefMeta();
      });
      el.briefBody.addEventListener('change', e => {
        if (e.target && e.target.matches && e.target.matches('.bmeasure input')) updateBriefMeta();
      });
    }
    if (el.dlgBrief) {
      el.dlgBrief.addEventListener('close', () => {
        if (!el.dlgBrief.open) {
          state.brief = null;
          state.issueBusy = false;
          briefReq++;
        }
      });
    }
    if (el.ledgerBody) {
      el.ledgerBody.addEventListener('click', e => {
        if (e.target.closest('[data-ledger-retry]')) {
          state.opsError = '';
          state.opsLoaded = false;
          renderLedger();
          loadOps(true).then(() => {
            if (!el.dlgLedger.open) return;
            renderLedger();
            const t = el.ledgerBody.querySelector('.ldrow') || el.ledgerBody.querySelector('[data-ledger-retry]');
            if (t) t.focus({ preventScroll: true });
          });
          return;
        }
        const row = e.target.closest('.ldrow');
        if (!row) return;
        const city = row.dataset.briefCity;
        if (!city) return;
        el.dlgLedger.close();
        selectCity(city, { open: false });
        openBrief(city);
      });
    }
    if (el.dlgLedger) {
      el.dlgLedger.addEventListener('close', () => { if (!el.dlgLedger.open) ledgerReq++; });
    }
    if (el.cfTabYear) el.cfTabYear.addEventListener('click', () => setCfTab('year'));
    if (el.cfTabDay) el.cfTabDay.addEventListener('click', () => setCfTab('day'));
    const tabs = [el.cfTabYear, el.cfTabDay].filter(Boolean);
    tabs.forEach(tab => tab.addEventListener('keydown', e => {
      const i = tabs.indexOf(e.target.closest('.cftab'));
      if (i < 0) return;
      let next = -1;
      if (e.key === 'ArrowLeft') next = (i + tabs.length - 1) % tabs.length;
      else if (e.key === 'ArrowRight') next = (i + 1) % tabs.length;
      else if (e.key === 'Home') next = 0;
      else if (e.key === 'End') next = tabs.length - 1;
      if (next < 0) return;
      e.preventDefault();
      setCfTab(tabs[next].dataset.cftab);
      tabs[next].focus({ preventScroll: true });
    }));
    if (el.dlgCityFile) {
      el.dlgCityFile.addEventListener('close', () => {
        if (!el.dlgCityFile.open) { cfSeq++; state.cityFile = null; }
      });
    }
    if (el.cfBody) {
      const barFrom = target => {
        if (!target || !target.closest) return null;
        const b = target.closest('.cfbar,.hfbar');
        if (!b || b.disabled) return null;
        return b;
      };
      const pickBar = b => {
        if (!b) return;
        if (b.classList.contains('cfbar')) selectCfBar('year', +b.dataset.cfI);
        else selectCfBar(b.dataset.cfKind, +b.dataset.cfI);
      };
      el.cfBody.addEventListener('pointerover', e => pickBar(barFrom(e.target)));
      el.cfBody.addEventListener('focusin', e => pickBar(barFrom(e.target)));
      el.cfBody.addEventListener('click', e => {
        const retry = e.target.closest('[data-cfretry]');
        if (retry) { retryCityFile(); return; }
        const metricBtn = e.target.closest('[data-cfmetric]');
        if (metricBtn) {
          const cf = state.cityFile;
          if (!cf || cf.tab !== 'year') return;
          cf.metric = metricBtn.dataset.cfmetric;
          cf.selYear = null;
          renderCityFile();
          window.requestAnimationFrame(() => {
            const again = el.cfBody.querySelector('[data-cfmetric="' + cf.metric + '"]');
            if (again) again.focus({ preventScroll: true });
          });
          return;
        }
        pickBar(barFrom(e.target));
      });
      el.cfBody.addEventListener('focusout', e => {
        const b = e.target.closest && e.target.closest('[data-cf-i]');
        if (!b) return;
        const chart = b.closest('.cfchart,.hfchart');
        if (!chart) return;
        if (e.relatedTarget && chart.contains(e.relatedTarget)) return;
        if (chart.classList.contains('cfchart')) resetCf('year'); else resetCf(chart.dataset.kind);
      });
      el.cfBody.addEventListener('keydown', e => {
        const b = barFrom(e.target);
        if (!b) return;
        if (!/^(ArrowLeft|ArrowRight|Home|End)$/.test(e.key)) return;
        const isYear = b.classList.contains('cfbar');
        const chart = b.closest(isYear ? '.cfchart' : '.hfchart');
        if (!chart) return;
        const btns = $$(isYear ? '.cfbar' : '.hfbar', chart);
        const i = btns.indexOf(b);
        let next = i;
        if (e.key === 'ArrowLeft') next = i - 1;
        else if (e.key === 'ArrowRight') next = i + 1;
        else if (e.key === 'Home') next = 0;
        else if (e.key === 'End') next = btns.length - 1;
        next = clamp(next, 0, btns.length - 1);
        // Skip disabled (null) hourly slots while step-navigating.
        let guard = 0;
        while (next !== i && btns[next] && btns[next].disabled && guard++ < btns.length) {
          next = e.key === 'ArrowLeft' || e.key === 'Home' ? Math.max(0, next - 1) : Math.min(btns.length - 1, next + 1);
        }
        e.preventDefault();
        if (btns[next] && !btns[next].disabled) btns[next].focus({ preventScroll: true });
      });
    }
  }

  /* ───────────── Map view: bounded drag + restrained zoom, glide, gentle reset ─────────────
     The plate is drawn at MAP_ZOOM (118% of the cover box) and anchored on the
     primary city so the resting frame keeps the 1440×900 composition. From
     there the map can shrink slightly (85%–100%, still covering the frame)
     or step up to 200%. Wheel, pinch, buttons and +/− all scale about a focal
     point, so the place under the hand stays put. Pointer drags pan within the
     cover bounds at the current zoom; a short bounded glide and a spring-free
     CSS settle keep the map feeling attached to the hand. */
  const MAP_ZOOM = 1.18;       // the anchored home frame / 100%
  const MAP_MIN_ZOOM = 1.0;    // 85% — full cover, no exposed backdrop
  const MAP_MAX_ZOOM = 2.36;   // 200% of the home frame
  const MAP_HOME_FX = (() => { const c = cityByName.get(PRIMARY) || { x: 585.5, y: 167.4 }; const p = cityXY(c); return p.x / 1440; })();
  const MAP_HOME_FY = (() => { const c = cityByName.get(PRIMARY) || { x: 585.5, y: 167.4 }; const p = cityXY(c); return p.y / 900; })();
  const mapView = { x: 0, y: 0, z: MAP_ZOOM, homeX: 0, homeY: 0, boundX: 0, boundY: 0, panned: false, zoomed: false, touched: false, kbNotice: false };
  let mapDrag = null;
  let mapPinch = null;
  const mapTouches = new Map();
  let mapGlide = null;
  let mapGlideRaf = 0;
  let mapDetailPin = null;
  let mapSettleTimer = 0;
  let mapZoomSettleTimer = 0;
  let mapZoomAnim = null;
  let mapZoomRaf = 0;
  let mapClickShield = false;
  let mapClickShieldTimer = 0;

  function mapCover() {
    const mr = el.map.getBoundingClientRect();
    const W0 = Math.max(mr.width, mr.height * 1440 / 900);
    return { mr: mr, W0: W0, H0: W0 * 900 / 1440 };
  }

  function mapHome(z) {
    z = z == null ? mapView.z : z;
    const c = mapCover();
    if (isMobile()) {
      return {
        x: (MAP_HOME_FX - .56) * c.W0 - (MAP_HOME_FX - .5) * c.W0 * z,
        y: (MAP_HOME_FY - .5) * c.H0 * (1 - z)
      };
    }
    return {
      x: (MAP_HOME_FX - .5) * c.W0 * (1 - z),
      y: (MAP_HOME_FY - .5) * c.H0 * (1 - z)
    };
  }

  function mapBounds(z) {
    const c = mapCover();
    z = z == null ? mapView.z : z;
    return {
      x: Math.max(0, (c.W0 * z - c.mr.width) / 2),
      y: Math.max(0, (c.H0 * z - c.mr.height) / 2)
    };
  }

  function measureMapBounds() {
    const b = mapBounds(mapView.z);
    mapView.boundX = b.x; mapView.boundY = b.y;
  }

  function clampMap(x, y) {
    return { x: clamp(x, -mapView.boundX, mapView.boundX), y: clamp(y, -mapView.boundY, mapView.boundY) };
  }

  function applyMapVars() {
    el.world.style.setProperty('--mx', mapView.x.toFixed(2) + 'px');
    el.world.style.setProperty('--my', mapView.y.toFixed(2) + 'px');
    el.world.style.setProperty('--map-zoom', mapView.z.toFixed(4));
  }

  function mapZoomPct() { return Math.round(mapView.z / MAP_ZOOM * 100); }
  function announceMapZoom() {
    ANNOUNCE(mapView.zoomed ? ('地图缩放至 ' + mapZoomPct() + '%。') : '地图缩放已回到 100%。');
  }

  function syncMapChrome() {
    const dz = Math.abs(mapView.z - MAP_ZOOM) > 0.004;
    const away = dz || Math.abs(mapView.x - mapView.homeX) > 0.8 || Math.abs(mapView.y - mapView.homeY) > 0.8;
    mapView.zoomed = dz;
    mapView.panned = away;
    el.map.classList.toggle('panned', away);
    el.map.classList.toggle('zoomed', dz);
    el.map.classList.toggle('touched', mapView.touched);
    el.mapReset.hidden = !away;
    el.chips.classList.toggle('has-reset', away);
    if (el.zoomCtl) {
      el.zoomCtl.classList.toggle('has-reset', away);
      if (el.zoomPct) el.zoomPct.textContent = mapZoomPct() + '%';
      if (el.zoomIn) el.zoomIn.disabled = mapView.z >= MAP_MAX_ZOOM - 0.003;
      if (el.zoomOut) el.zoomOut.disabled = mapView.z <= MAP_MIN_ZOOM + 0.003;
    }
  }

  function commitMapView(z, x, y) {
    mapView.z = z; mapView.x = x; mapView.y = y;
    const h = mapHome(z); mapView.homeX = h.x; mapView.homeY = h.y;
    const b = mapBounds(z); mapView.boundX = b.x; mapView.boundY = b.y;
    applyMapVars(); syncMapChrome();
  }

  function initMapPan() {
    const h = mapHome(MAP_ZOOM);
    mapView.z = MAP_ZOOM;
    mapView.homeX = h.x; mapView.homeY = h.y;
    mapView.x = h.x; mapView.y = h.y;
    mapView.touched = false; mapView.kbNotice = false;
    measureMapBounds();
    applyMapVars();
    syncMapChrome();
  }

  function clearMapSettle() {
    el.map.classList.remove('settling');
    if (mapSettleTimer) { window.clearTimeout(mapSettleTimer); mapSettleTimer = 0; }
  }

  function finishMapSettle(reposition) {
    if (!el.map.classList.contains('settling')) return false;
    clearMapSettle();
    if (reposition !== false && state.open) positionDetail();
    return true;
  }

  function mapMarkerPoint(city) {
    const c = cityByName.get(city);
    if (!c) return null;
    const p = cityXY(c);
    const wr = el.world.getBoundingClientRect();
    return { x: wr.left + p.x / 1440 * wr.width, y: wr.top + p.y / 900 * wr.height };
  }

  function pinMapDetail() {
    if (!state.open || isMobile()) { mapDetailPin = null; return; }
    const mk = mapMarkerPoint(state.selected);
    if (!mk) { mapDetailPin = null; return; }
    const r = el.detail.getBoundingClientRect();
    const mr = el.map.getBoundingClientRect();
    mapDetailPin = {
      dx: r.left - mk.x, dy: r.top - mk.y,
      w: el.detail.offsetWidth, h: el.detail.offsetHeight,
      boxLeft: mr.left, boxTop: mr.top
    };
  }

  function movePinnedDetail() {
    if (!mapDetailPin || !state.open || isMobile()) return;
    const mk = mapMarkerPoint(state.selected);
    if (!mk) return;
    const pin = mapDetailPin;
    const G = 12, W = window.innerWidth, H = window.innerHeight;
    const left = clamp(mk.x + pin.dx, G, Math.max(G, W - pin.w - G));
    const top = clamp(mk.y + pin.dy, G, Math.max(G, H - pin.h - G));
    el.detail.style.left = Math.round(left - pin.boxLeft) + 'px';
    el.detail.style.top = Math.round(top - pin.boxTop) + 'px';
  }

  function finishMapInteraction() {
    mapDetailPin = null;
    if (!mapView.panned && Math.abs(mapView.x - mapView.homeX) < 2 && Math.abs(mapView.y - mapView.homeY) < 2) {
      mapView.x = mapView.homeX; mapView.y = mapView.homeY;
      applyMapVars(); syncMapChrome();
    }
    if (state.open) positionDetail();
  }

  function clearMapZoomSettle() {
    if (mapZoomSettleTimer) { window.clearTimeout(mapZoomSettleTimer); mapZoomSettleTimer = 0; }
  }

  function scheduleMapZoomSettle() {
    clearMapZoomSettle();
    mapZoomSettleTimer = window.setTimeout(() => {
      mapZoomSettleTimer = 0;
      if (mapPinch) return;
      finishMapInteraction();
      announceMapZoom();
    }, 150);
  }

  function stopMapZoomAnim(settle) {
    if (mapZoomRaf) window.cancelAnimationFrame(mapZoomRaf);
    mapZoomRaf = 0;
    mapZoomAnim = null;
    if (settle === false) mapDetailPin = null;
    else if (mapDetailPin) finishMapInteraction();
  }

  /* Keep the map point under `focalX/focalY` at the same screen position while
     the zoom changes between the current z and z2. Bounds win at the edges. */
  function zoomTargetAt(z2, focalX, focalY) {
    const c = mapCover();
    const z = clamp(z2, MAP_MIN_ZOOM, MAP_MAX_ZOOM);
    const w = c.W0 * mapView.z, h = c.H0 * mapView.z;
    const cx = c.mr.left + c.mr.width / 2, cy = c.mr.top + c.mr.height / 2;
    const left = cx - w / 2 + mapView.x, top = cy - h / 2 + mapView.y;
    const fx = clamp((focalX - left) / w, 0, 1);
    const fy = clamp((focalY - top) / h, 0, 1);
    const b = mapBounds(z);
    return {
      z: z,
      x: clamp(focalX - cx - (fx - .5) * c.W0 * z, -b.x, b.x),
      y: clamp(focalY - cy - (fy - .5) * c.H0 * z, -b.y, b.y)
    };
  }

  /* Wheel and pinch use this immediate path: it follows every gesture event. */
  function zoomAt(z2, focalX, focalY) {
    const t = zoomTargetAt(z2, focalX, focalY);
    if (Math.abs(t.z - mapView.z) < 0.0004) return false;
    stopMapGlide(false);
    finishMapSettle(false);
    stopMapZoomAnim(false);
    clearMapZoomSettle();
    mapView.touched = true;
    el.map.classList.add('touched');
    if (state.open && !isMobile() && !mapDetailPin) pinMapDetail();
    commitMapView(t.z, t.x, t.y);
    movePinnedDetail();
    if (!motionOK || STILL) { finishMapInteraction(); announceMapZoom(); }
    else scheduleMapZoomSettle();
    return true;
  }

  /* Buttons and +/− step by 20% of the home frame about the map centre. */
  function zoomStep(dir) {
    const nextZ = clamp(mapView.z * (dir > 0 ? 1.2 : 1 / 1.2), MAP_MIN_ZOOM, MAP_MAX_ZOOM);
    if (Math.abs(nextZ - mapView.z) < 0.0005) return false;
    const c0 = mapCover();
    const fx = c0.mr.left + c0.mr.width / 2, fy = c0.mr.top + c0.mr.height / 2;
    const t = zoomTargetAt(nextZ, fx, fy);
    stopMapGlide(false);
    finishMapSettle(false);
    stopMapZoomAnim(false);
    clearMapZoomSettle();
    mapView.touched = true;
    el.map.classList.add('touched');
    if (!motionOK || STILL) {
      commitMapView(t.z, t.x, t.y);
      finishMapInteraction();
      announceMapZoom();
      return true;
    }
    if (state.open && !isMobile()) pinMapDetail();
    const fromX = mapView.x, fromY = mapView.y, fromZ = mapView.z;
    const w0 = c0.W0 * fromZ, h0 = c0.H0 * fromZ;
    const ax = clamp((w0 / 2 - fromX) / w0, 0, 1);
    const ay = clamp((h0 / 2 - fromY) / h0, 0, 1);
    const t0 = performance.now(), dur = 220;
    const token = {};
    mapZoomAnim = token;
    const step = now => {
      if (mapZoomAnim !== token) return;
      const p = Math.min(1, (now - t0) / dur);
      const e = 1 - Math.pow(1 - p, 3);
      const z = fromZ + (t.z - fromZ) * e;
      const b = mapBounds(z);
      const x = clamp((fx - c0.mr.left - c0.mr.width / 2) - (ax - .5) * c0.W0 * z, -b.x, b.x);
      const y = clamp((fy - c0.mr.top - c0.mr.height / 2) - (ay - .5) * c0.H0 * z, -b.y, b.y);
      commitMapView(z, x, y);
      movePinnedDetail();
      if (p < 1) {
        mapZoomRaf = window.requestAnimationFrame(step);
      } else {
        mapZoomRaf = 0; mapZoomAnim = null;
        finishMapInteraction();
        announceMapZoom();
      }
    };
    mapZoomRaf = window.requestAnimationFrame(step);
    return true;
  }

  function clearMapShield() {
    mapClickShield = false;
    if (mapClickShieldTimer) { window.clearTimeout(mapClickShieldTimer); mapClickShieldTimer = 0; }
  }

  function shieldMapClick() {
    mapClickShield = true;
    if (mapClickShieldTimer) window.clearTimeout(mapClickShieldTimer);
    mapClickShieldTimer = window.setTimeout(clearMapShield, 110);
  }

  function mapPanBlocked(target) {
    return !!(target && target.closest && target.closest('.topbar,.chips,.rail,.detail,dialog,.toast,.skip,.zoomctl'));
  }

  function stopMapGlide(settle) {
    if (mapGlideRaf) window.cancelAnimationFrame(mapGlideRaf);
    mapGlideRaf = 0;
    mapGlide = null;
    if (settle === false) mapDetailPin = null;
    else if (mapDetailPin) finishMapInteraction();
  }

  function startMapGlide(vx, vy) {
    mapGlide = { vx: vx, vy: vy, last: performance.now() };
    if (state.open && !mapDetailPin) pinMapDetail();
    const step = now => {
      if (!mapGlide) return;
      const dt = Math.min(34, Math.max(1, now - mapGlide.last));
      mapGlide.last = now;
      const nx = mapView.x + mapGlide.vx * dt;
      const ny = mapView.y + mapGlide.vy * dt;
      const c = clampMap(nx, ny);
      if (Math.abs(c.x - nx) > 0.01) mapGlide.vx = 0;
      if (Math.abs(c.y - ny) > 0.01) mapGlide.vy = 0;
      mapView.x = c.x; mapView.y = c.y;
      applyMapVars(); syncMapChrome(); movePinnedDetail();
      const decay = Math.exp(-dt / 230);
      mapGlide.vx *= decay; mapGlide.vy *= decay;
      if (Math.abs(mapGlide.vx) > 0.012 || Math.abs(mapGlide.vy) > 0.012) {
        mapGlideRaf = window.requestAnimationFrame(step);
      } else {
        mapGlide = null; mapGlideRaf = 0;
        finishMapInteraction();
      }
    };
    mapGlideRaf = window.requestAnimationFrame(step);
  }

  function beginMapPinch() {
    if (mapPinch || mapTouches.size < 2) return;
    const pts = Array.from(mapTouches.values());
    const a = pts[0], b = pts[1];
    if (mapDrag) {
      const d = mapDrag;
      mapDrag = null;
      if (d.active) { try { el.map.releasePointerCapture(d.id); } catch (_) {} }
      el.map.classList.remove('dragging');
      document.documentElement.classList.remove('map-dragging');
    }
    stopMapGlide(false);
    finishMapSettle(false);
    stopMapZoomAnim(false);
    clearMapZoomSettle();
    const c = mapCover();
    const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    const d0 = Math.hypot(a.x - b.x, a.y - b.y) || 1;
    const w = c.W0 * mapView.z, h = c.H0 * mapView.z;
    const left = c.mr.left + c.mr.width / 2 - w / 2 + mapView.x;
    const top = c.mr.top + c.mr.height / 2 - h / 2 + mapView.y;
    if (state.open && !isMobile() && !mapDetailPin) pinMapDetail();
    mapPinch = {
      aId: a.id, bId: b.id, d0: d0, z0: mapView.z,
      fx: clamp((mid.x - left) / w, 0, 1), fy: clamp((mid.y - top) / h, 0, 1)
    };
    mapView.touched = true;
    el.map.classList.add('touched', 'pinching');
    try { el.map.setPointerCapture(a.id); } catch (_) {}
    try { el.map.setPointerCapture(b.id); } catch (_) {}
  }

  function updateMapPinch() {
    if (!mapPinch) return;
    const a = mapTouches.get(mapPinch.aId), b = mapTouches.get(mapPinch.bId);
    if (!a || !b) return;
    const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    const d = Math.hypot(a.x - b.x, a.y - b.y) || 1;
    const z = clamp(mapPinch.z0 * d / mapPinch.d0, MAP_MIN_ZOOM, MAP_MAX_ZOOM);
    const c = mapCover();
    const bd = mapBounds(z);
    const x = mid.x - c.mr.left - c.mr.width / 2 - (mapPinch.fx - .5) * c.W0 * z;
    const y = mid.y - c.mr.top - c.mr.height / 2 - (mapPinch.fy - .5) * c.H0 * z;
    commitMapView(z, clamp(x, -bd.x, bd.x), clamp(y, -bd.y, bd.y));
    movePinnedDetail();
  }

  function endMapPinch(cancelled) {
    if (!mapPinch) return;
    mapPinch = null;
    mapTouches.clear();
    el.map.classList.remove('pinching');
    if (!cancelled) shieldMapClick();
    finishMapInteraction();
  }

  function endMapDrag(e, cancelled) {
    if (!mapDrag || e.pointerId !== mapDrag.id) return;
    const d = mapDrag;
    mapDrag = null;
    if (!d.active) return;
    try { el.map.releasePointerCapture(e.pointerId); } catch (_) {}
    el.map.classList.remove('dragging');
    document.documentElement.classList.remove('map-dragging');
    if (cancelled) { finishMapInteraction(); return; }
    shieldMapClick();
    let vx = 0, vy = 0;
    const s = d.samples;
    if (s.length >= 2) {
      const a = s[0], b = s[s.length - 1];
      const dt = b.t - a.t;
      const idle = performance.now() - b.t;
      if (dt > 0 && dt < 180 && idle < 90) { vx = (b.x - a.x) / dt; vy = (b.y - a.y) / dt; }
    }
    vx = clamp(vx, -2.2, 2.2); vy = clamp(vy, -2.2, 2.2);
    if (motionOK && !STILL && (Math.abs(vx) > 0.15 || Math.abs(vy) > 0.15)) {
      startMapGlide(vx, vy);
    } else {
      finishMapInteraction();
    }
  }

  function onMapPointerDown(e) {
    if (e.defaultPrevented) return;
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    if (e.pointerType === 'touch') {
      if (mapPanBlocked(e.target) || document.querySelector('dialog[open]') || mapPinch) return;
      mapTouches.set(e.pointerId, { id: e.pointerId, x: e.clientX, y: e.clientY });
      if (mapTouches.size >= 2) { beginMapPinch(); return; }
    } else if (mapPanBlocked(e.target) || document.querySelector('dialog[open]')) {
      return;
    }
    if (mapDrag) return;
    stopMapGlide(false);
    finishMapSettle(false);
    stopMapZoomAnim(false);
    clearMapZoomSettle();
    mapView.touched = true;
    el.map.classList.add('touched');
    mapDrag = {
      id: e.pointerId, sx: e.clientX, sy: e.clientY, ox: mapView.x, oy: mapView.y,
      active: false, kind: e.pointerType || 'mouse',
      samples: [{ t: performance.now(), x: e.clientX, y: e.clientY }]
    };
  }

  function onMapPointerMove(e) {
    if (e.pointerType === 'touch' && mapTouches.has(e.pointerId)) {
      const t = mapTouches.get(e.pointerId);
      t.x = e.clientX; t.y = e.clientY;
      if (mapPinch) {
        if (e.cancelable) e.preventDefault();
        updateMapPinch();
        return;
      }
    }
    if (!mapDrag || e.pointerId !== mapDrag.id) return;
    const dx = e.clientX - mapDrag.sx, dy = e.clientY - mapDrag.sy;
    if (!mapDrag.active) {
      if (Math.hypot(dx, dy) < 5) return;
      if (mapDrag.kind === 'touch' && Math.abs(dx) <= Math.abs(dy) * 1.15) return;
      mapDrag.active = true;
      try { el.map.setPointerCapture(e.pointerId); } catch (_) {}
      el.map.classList.add('dragging');
      document.documentElement.classList.add('map-dragging');
      mapDrag.samples = [{ t: performance.now(), x: e.clientX, y: e.clientY }];
      pinMapDetail();
    }
    if (e.cancelable) e.preventDefault();
    const next = clampMap(mapDrag.ox + dx, mapDrag.oy + dy);
    mapView.x = next.x; mapView.y = next.y;
    mapView.touched = true;
    applyMapVars(); syncMapChrome(); movePinnedDetail();
    const now = performance.now();
    const s = mapDrag.samples;
    s.push({ t: now, x: e.clientX, y: e.clientY });
    if (s.length > 6) s.shift();
  }

  function onMapPointerUp(e) {
    if (e.pointerType === 'touch' && mapTouches.has(e.pointerId)) {
      mapTouches.delete(e.pointerId);
      if (mapPinch) { if (e.cancelable) e.preventDefault(); endMapPinch(false); return; }
    }
    endMapDrag(e, false);
  }
  function onMapPointerCancel(e) {
    if (e.pointerType === 'touch' && mapTouches.has(e.pointerId)) {
      mapTouches.delete(e.pointerId);
      if (mapPinch) { endMapPinch(true); return; }
    }
    endMapDrag(e, true);
  }

  function resetMapView(opts) {
    opts = opts || {};
    stopMapGlide(false);
    stopMapZoomAnim(false);
    clearMapZoomSettle();
    if (mapPinch) { mapPinch = null; mapTouches.clear(); el.map.classList.remove('pinching'); }
    mapView.touched = true;
    clearMapSettle();
    mapDetailPin = null;
    const fromX = mapView.x, fromY = mapView.y, fromZ = mapView.z;
    const h = mapHome(MAP_ZOOM);
    mapView.z = MAP_ZOOM;
    mapView.homeX = h.x; mapView.homeY = h.y;
    mapView.x = h.x; mapView.y = h.y;
    const b = mapBounds(MAP_ZOOM); mapView.boundX = b.x; mapView.boundY = b.y;
    const moved = Math.abs(fromX - h.x) > 0.5 || Math.abs(fromY - h.y) > 0.5 || Math.abs(fromZ - MAP_ZOOM) > 0.002;
    const animate = motionOK && !STILL && !opts.instant && moved;
    if (animate) {
      el.map.classList.add('settling');
      void el.world.offsetWidth;
      applyMapVars(); syncMapChrome();
      mapSettleTimer = window.setTimeout(() => {
        el.map.classList.remove('settling'); mapSettleTimer = 0;
        if (state.open) positionDetail();
      }, 480);
    } else {
      applyMapVars(); syncMapChrome();
      if (state.open) positionDetail();
    }
    if (!opts.silent) ANNOUNCE('地图视图已复位。');
  }

  function onMapDblClick(e) {
    if (mapPanBlocked(e.target) || (e.target.closest && e.target.closest('.marker,.cdotg'))) return;
    if (!mapView.panned) return;
    e.preventDefault();
    resetMapView();
  }

  function onMapKeyDown(e) {
    const fromMap = e.target === el.map;
    const fromCtl = !fromMap && e.target && e.target.closest && !!e.target.closest('.zoomctl');
    if (!fromMap && !fromCtl) return;
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const zoomInKey = e.key === '+' || e.key === '=' || e.key === 'Add';
    const zoomOutKey = e.key === '-' || e.key === '_' || e.key === 'Subtract';
    if (zoomInKey || zoomOutKey) {
      e.preventDefault();
      zoomStep(zoomInKey ? 1 : -1);
      return;
    }
    if (!fromMap) return;
    const step = e.shiftKey ? 96 : 48;
    let dx = 0, dy = 0;
    if (e.key === 'ArrowLeft') dx = -step;
    else if (e.key === 'ArrowRight') dx = step;
    else if (e.key === 'ArrowUp') dy = -step;
    else if (e.key === 'ArrowDown') dy = step;
    else if (e.key === 'Home' || e.key === '0') {
      if (!mapView.panned && !mapGlide && !mapZoomAnim) return;
      e.preventDefault();
      resetMapView();
      return;
    } else return;
    e.preventDefault();
    stopMapGlide(false);
    stopMapZoomAnim(false);
    finishMapSettle(false);
    clearMapZoomSettle();
    mapView.touched = true;
    const c = clampMap(mapView.x + dx, mapView.y + dy);
    mapView.x = c.x; mapView.y = c.y;
    applyMapVars(); syncMapChrome();
    if (state.open) positionDetail();
    if (!mapView.kbNotice) { mapView.kbNotice = true; ANNOUNCE('地图已平移。方向键可继续移动，+ / − 缩放，按 Home 复位。'); }
  }

  function handleMapResize() {
    stopMapGlide(false);
    stopMapZoomAnim(false);
    clearMapZoomSettle();
    finishMapSettle(false);
    if (mapPinch) { mapPinch = null; mapTouches.clear(); el.map.classList.remove('pinching'); }
    if (mapDrag) {
      mapDrag = null;
      el.map.classList.remove('dragging');
      document.documentElement.classList.remove('map-dragging');
    }
    mapDetailPin = null;
    const was = mapView.panned;
    const z = mapView.z;
    const h = mapHome(z);
    mapView.homeX = h.x; mapView.homeY = h.y;
    const b = mapBounds(z); mapView.boundX = b.x; mapView.boundY = b.y;
    if (!was) { mapView.x = h.x; mapView.y = h.y; }
    else { const c = clampMap(mapView.x, mapView.y); mapView.x = c.x; mapView.y = c.y; }
    applyMapVars(); syncMapChrome();
    if (state.open) positionDetail();
  }

  function zoomByWheel(e) {
    if (introActive || document.querySelector('dialog[open]')) return;
    const t = e.target;
    if (t && t.closest && t.closest('.topbar,.chips,.rail,.detail,.toast,.skip')) return;
    const pinchIntent = e.ctrlKey || e.metaKey;
    if (isMobile() && !pinchIntent) return;
    if (!e.deltaY) return;
    e.preventDefault();
    const raw = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaMode === 2 ? e.deltaY * 400 : e.deltaY;
    let factor = Math.exp(-raw * (pinchIntent ? .007 : .0018));
    factor = clamp(factor, 0.82, 1.22);
    zoomAt(mapView.z * factor, e.clientX, e.clientY);
  }

  function wireMapPan() {
    el.map.addEventListener('pointerdown', onMapPointerDown);
    window.addEventListener('pointermove', onMapPointerMove, { passive: false });
    window.addEventListener('pointerup', onMapPointerUp);
    window.addEventListener('pointercancel', onMapPointerCancel);
    el.map.addEventListener('wheel', zoomByWheel, { passive: false });
    el.map.addEventListener('dblclick', onMapDblClick);
    el.map.addEventListener('keydown', onMapKeyDown);
    el.mapReset.addEventListener('click', e => { e.stopPropagation(); resetMapView(); });
    el.zoomIn.addEventListener('click', e => { e.stopPropagation(); zoomStep(1); });
    el.zoomOut.addEventListener('click', e => { e.stopPropagation(); zoomStep(-1); });
    window.addEventListener('click', e => {
      if (!mapClickShield) return;
      clearMapShield();
      e.preventDefault(); e.stopImmediatePropagation();
    }, true);
    window.addEventListener('pointerdown', e => {
      if (mapGlide && (mapPanBlocked(e.target) || !el.map.contains(e.target))) stopMapGlide(true);
    }, true);
    window.addEventListener('blur', () => {
      if (mapDrag) endMapDrag({ pointerId: mapDrag.id }, true);
      if (mapPinch) endMapPinch(true);
    });
  }

  /* ───────────── Boot ───────────── */
  function boot() {
    initMapPan();
    // Read the snapshot into the static labels so every displayed number has one source.
    el.ovMeta.textContent = '全国 ' + N + ' 城 · ' + SNAP_MD;
    el.ovAqi.textContent = num1(DATA.national.mean);
    el.ovPm.textContent = num1(pmMean);
    el.badCount.textContent = String(BAD_COUNT);
    el.feedBadge.textContent = String(BAD_COUNT);
    el.bell.setAttribute('aria-label', '查看空气质量预警，共 ' + BAD_COUNT + ' 座城市超标');
    el.dlgAlertsSub.textContent = BAD_COUNT + ' 座城市 AQI 超过 100 · 全部为轻度污染 · 快照 ' + SNAP;
    el.limitlab.textContent = '限值 100';
    // Method dialog numbers from quality payload.
    if (DATA.quality) {
      const q = DATA.quality;
      el.mqRmse.innerHTML = Number(q.predict.lgbm).toFixed(2) + ' <em>μg/m³</em>';
      el.mqCons.textContent = Math.round(q.consistency.rate * 100) + '%';
      el.mqImp.innerHTML = Number(q.impute.interp).toFixed(2) + ' <em>μg/m³</em>';
      el.mqDid.innerHTML = String(q.did.effect).replace('-', '−').replace(' μg/m³', '') + ' <em>μg/m³</em>';
    }
    drawProvinces();
    buildCityDots();
    drawWash();
    buildMarkers();
    buildSparks();
    buildGauge();
    buildLollipops();
    buildDonut();
    buildFeed();
    buildAlerts();
    buildOverviewDialog();
    // Initial trend, then intro-specific pre-states.
    renderTrend();
    if (introActive) {
      el.app.inert = true;
      el.htmlClass = null;
      // arcs already start at 0; counts start at 0 in buildGauge/buildDonut
    }
    updateDetailContent(cityByName.get(state.selected));
    updateWorkOrder(cityByName.get(state.selected));
    syncSelection();
    positionDetail();
    wireEvents();
    wirePhase2();
    wireMapPan();
    loadOps();
    window.requestAnimationFrame(positionTooltip);

    if (!introActive) {
      state.introDone = true;
      startPing(0);
      startAmbient();
      return;
    }
    // Intro starts when fonts and the plate are ready; fail-safes always settle the page.
    let fontReady = Promise.resolve();
    try { if (document.fonts && document.fonts.ready) fontReady = document.fonts.ready.catch(() => {}); } catch (e) {}
    const plateReady = new Promise(resolve => {
      if (el.plate && el.plate.complete) { resolve(); return; }
      let done = false;
      const fin = () => { if (done) return; done = true; resolve(); };
      if (el.plate) {
        el.plate.addEventListener('load', fin, { once: true });
        el.plate.addEventListener('error', fin, { once: true });
      }
      window.setTimeout(fin, 2000);
    });
    const begin = () => { if (introActive && !introStarted) runIntroAnims(); };
    Promise.all([fontReady, plateReady]).then(begin).catch(begin);
    window.setTimeout(begin, 2500);
    window.setTimeout(() => { if (introActive) finalizeIntro(); }, 3000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
