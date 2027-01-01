/* API 访问层：一个看板，一组同构的读取函数 */
(function () {
  "use strict";

  async function getJSON(path, params) {
    const url = new URL(path, location.origin);
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, v);
    });
    const res = await fetch(url);
    let body = null;
    try { body = await res.json(); } catch (_) { /* 空响应 */ }
    if (!res.ok) {
      const msg = body && (body.detail || body.message) ? body.detail || body.message : res.status + " " + res.statusText;
      const err = new Error(msg);
      err.status = res.status;
      throw err;
    }
    return body;
  }

  async function postJSON(path, payload) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    let body = null;
    try { body = await res.json(); } catch (_) { /* 空响应 */ }
    if (!res.ok) {
      const msg = body && body.detail ? body.detail : res.status + " " + res.statusText;
      const err = new Error(msg);
      err.status = res.status;
      throw err;
    }
    return body;
  }

  window.AQ = {
    meta: () => getJSON("/api/meta"),
    national: (p) => getJSON("/api/national", p),
    regions: (p) => getJSON("/api/regions", p),
    series: (p) => getJSON("/api/series", p),
    ranking: (p) => getJSON("/api/ranking", p),
    coverage: (p) => getJSON("/api/coverage", p),
    hourly: (p) => getJSON("/api/hourly", p),
    profile: (p) => getJSON("/api/profile", p),
    predict: (p) => getJSON("/api/predict", p),
    did: (p) => postJSON("/api/analysis/did", p),
    yoyDid: (p) => postJSON("/api/analysis/yoy-did", p),
  };
})();
