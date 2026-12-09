// Hand-drawn SVG line charts for a plate's price and views over time.
// Thin line, hairline grid, one axis, a crosshair tooltip, and a table view.

import { clear, fmt, h } from "./ui.js";

const NS = "http://www.w3.org/2000/svg";

function s(tag, attrs = {}, ...kids) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) el.setAttribute(k, v);
  for (const kid of kids.flat()) if (kid != null) el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  return el;
}

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function axisLabel(v) {
  if (v >= 1e6) return `${(v / 1e6).toFixed(v % 1e6 ? 1 : 0)}M`;
  if (v >= 1e4) return `${Math.round(v / 1e3)}K`;
  if (v >= 1e3) return `${(v / 1e3).toFixed(v % 1e3 ? 1 : 0)}K`;
  return String(Math.round(v));
}

// Tick labels with just enough decimals that neighbouring ticks never read the same
// (167.7K → 167.8K over a few hours needs "167.75K", not four "168K"s).
function tickFormatter(lo, hi, ticks = 3) {
  const big = Math.max(Math.abs(lo), Math.abs(hi));
  const unit = big >= 1e6 ? 1e6 : big >= 1e3 ? 1e3 : 1;
  const suffix = unit === 1e6 ? "M" : unit === 1e3 ? "K" : "";
  const step = (hi - lo) / ticks / unit;
  const dec = step > 0 ? Math.min(3, Math.max(0, Math.ceil(-Math.log10(step)))) : 0;
  return (v) => `${(v / unit).toFixed(dec)}${suffix}`;
}

// ---------- tooltip ----------

function showTip(evt, title, rows) {
  const t = document.querySelector(".tip");
  if (!t) return;
  clear(t);
  t.append(h("div", { class: "tip__title" }, title));
  for (const r of rows) {
    t.append(h("div", { class: "tip__row" }, r.color ? h("i", { style: { background: r.color } }) : null, h("b", null, r.value), r.label ? h("span", null, r.label) : null));
  }
  let x;
  let y;
  if (evt && evt.clientX != null && evt.type !== "focus") {
    x = evt.clientX + 16;
    y = evt.clientY + 16;
  } else {
    const r = evt.currentTarget.getBoundingClientRect();
    x = r.left + r.width / 2;
    y = r.bottom + 8;
  }
  t.classList.add("on");
  t.style.left = `${Math.min(window.innerWidth - t.offsetWidth - 10, x)}px`;
  t.style.top = `${Math.min(window.innerHeight - t.offsetHeight - 10, y)}px`;
}

function hideTip() { document.querySelector(".tip")?.classList.remove("on"); }

// ---------- mounting (redraws when the card changes width) ----------

function mount(container, draw) {
  let lastW = 0;
  const ro = new ResizeObserver((entries) => {
    const w = Math.round(entries[0].contentRect.width);
    if (!w || Math.abs(w - lastW) < 8) return;
    lastW = w;
    clear(container);
    container.append(draw(w));
  });
  ro.observe(container);
  return () => ro.disconnect();
}

// ---------- step line over time (one series) ----------

export function stepLine(container, points, opts = {}) {
  const format = opts.format || fmt.aed;
  return mount(container, (W) => {
    const H = opts.height || 200;
    const left = 52;
    const right = 76;
    const top = 16;
    const bottom = 26;
    const plotW = Math.max(60, W - left - right);
    const plotH = H - top - bottom;
    const pts = points.filter((p) => p.v != null).map((p) => ({ ...p, t: new Date(p.t) }));
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img", "aria-label": opts.aria || "Line chart" });
    if (!pts.length) return svg;
    const tEnd = opts.toNow ? new Date() : pts[pts.length - 1].t;
    const t0 = pts[0].t.getTime();
    const t1 = Math.max(tEnd.getTime(), t0 + 3600_000);
    const vs = pts.map((p) => p.v);
    let lo = Math.min(...vs);
    let hi = Math.max(...vs);
    if (lo === hi) { lo *= 0.8; hi = hi * 1.2 || 1; }
    const pad = (hi - lo) * 0.15;
    lo = Math.max(0, lo - pad);
    hi += pad;
    const X = (t) => left + ((t - t0) / (t1 - t0)) * plotW;
    const Y = (v) => top + plotH - ((v - lo) / (hi - lo)) * plotH;
    const grid = s("g", { class: "grid" });
    const tick = tickFormatter(lo, hi);
    for (let i = 0; i <= 3; i++) {
      const v = lo + ((hi - lo) * i) / 3;
      grid.append(s("line", { x1: left, x2: left + plotW, y1: Y(v), y2: Y(v) }));
      svg.append(s("text", { x: left - 8, y: Y(v) + 4, "text-anchor": "end" }, tick(v)));
    }
    svg.append(grid);
    const spanDays = (t1 - t0) / 86400000;
    const dateFmt = spanDays > 300 ? { month: "short", year: "2-digit" } : spanDays > 2 ? { day: "numeric", month: "short" } : { hour: "2-digit", minute: "2-digit" };
    for (let i = 0; i <= 3; i++) {
      const t = t0 + ((t1 - t0) * i) / 3;
      svg.append(s("text", { x: X(t), y: H - 6, "text-anchor": i === 0 ? "start" : i === 3 ? "end" : "middle" }, new Date(t).toLocaleString("en-GB", dateFmt)));
    }
    let d = `M${X(pts[0].t.getTime())},${Y(pts[0].v)}`;
    for (let i = 1; i < pts.length; i++) d += `H${X(pts[i].t.getTime())}V${Y(pts[i].v)}`;
    d += `H${X(t1)}`;
    const base = top + plotH;
    svg.append(s("path", { class: "area-1", d: `${d}V${base}H${X(t0)}Z` }));
    svg.append(s("path", { class: "line-1", d }));
    svg.append(s("g", { class: "axis" }, s("line", { x1: left, x2: left + plotW, y1: base, y2: base })));
    for (const p of pts) svg.append(s("circle", { class: "dot-1", cx: X(p.t.getTime()), cy: Y(p.v), r: 4.5 }));
    const last = pts[pts.length - 1];
    svg.append(s("text", { class: "value", x: X(t1) + 8, y: Y(last.v) + 4 }, opts.endLabel ? opts.endLabel(last.v) : axisLabel(last.v)));
    const cross = s("line", { class: "crosshair", x1: 0, x2: 0, y1: top, y2: base, opacity: 0 });
    svg.append(cross);
    const hit = s("rect", { class: "hit", x: left, y: top, width: plotW, height: plotH, tabindex: "0" });
    const near = (clientX) => {
      const r = svg.getBoundingClientRect();
      const t = t0 + ((((clientX - r.left) / r.width) * W - left) / plotW) * (t1 - t0);
      let best = pts[0];
      for (const p of pts) if (p.t.getTime() <= t) best = p;
      return best;
    };
    const showAt = (e, p) => {
      cross.setAttribute("x1", X(p.t.getTime()));
      cross.setAttribute("x2", X(p.t.getTime()));
      cross.setAttribute("opacity", 1);
      showTip(e, p.t.toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric" }), [{ value: format(p.v), label: p.label || "", color: cssVar("--series-1") }]);
    };
    const off = () => { cross.setAttribute("opacity", 0); hideTip(); };
    hit.addEventListener("pointermove", (e) => showAt(e, near(e.clientX)));
    hit.addEventListener("pointerleave", off);
    hit.addEventListener("focus", (e) => showAt(e, last));
    hit.addEventListener("blur", off);
    svg.append(hit);
    return svg;
  });
}

// ---------- table view + card ----------

export function tableView(cols, rows) {
  return h("table", { class: "table-view" },
    h("thead", null, h("tr", null, cols.map((c) => h("th", { class: c.r ? "r" : null, scope: "col" }, c.label)))),
    h("tbody", null, rows.map((r) => h("tr", null, cols.map((c) => h("td", { class: c.r ? "r" : null }, c.fmt ? c.fmt(r[c.key], r) : r[c.key] ?? "—"))))));
}

export function chartCard({ title, sub, draw, table }) {
  const body = h("div", { class: "chart" });
  let disposer = null;
  let showingTable = false;
  const toggle = h("button", { class: "linkish", type: "button" }, "Table");
  const card = h("section", { class: "card chart-card" },
    h("div", { class: "chart-card__head" },
      h("div", null, h("h3", { class: "chart-title" }, title), sub ? h("p", { class: "chart-sub" }, sub) : null),
      toggle),
    body);
  const render = () => {
    clear(body);
    if (disposer) { disposer(); disposer = null; }
    if (showingTable) body.append(table());
    else disposer = draw(body);
  };
  toggle.addEventListener("click", () => {
    showingTable = !showingTable;
    toggle.textContent = showingTable ? "Chart" : "Table";
    render();
  });
  requestAnimationFrame(render);
  card.dispose = () => disposer && disposer();
  return card;
}
