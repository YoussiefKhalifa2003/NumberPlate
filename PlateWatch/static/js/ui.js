// Small UI kit: DOM builder, icons, plate graphic, formatting, toasts, overlays.
// Everything that comes from a website is inserted as text (never as HTML).

export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k === "icon") el.append(icon(v));
    else el.setAttribute(k, v === true ? "" : v);
  }
  append(el, kids);
  return el;
}

export function append(el, kids) {
  for (const kid of [kids].flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

export function clear(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
  return el;
}

// ---------- icons (trusted constants) ----------

const PATHS = {
  shield: '<path d="M12 3l7 3v5c0 4.5-3 8.5-7 10-4-1.5-7-5.5-7-10V6z"/><path d="M9 12l2 2 4-4"/>',
  sliders: '<path d="M4 7h16"/><path d="M4 17h16"/><circle cx="15" cy="7" r="2.6" fill="currentColor" stroke="none"/><circle cx="9" cy="17" r="2.6" fill="currentColor" stroke="none"/>',
  download: '<path d="M12 4v11"/><path d="M7 10l5 5 5-5"/><path d="M5 20h14"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  arrowRight: '<path d="M5 12h14"/><path d="M13 6l6 6-6 6"/>',
  chevronLeft: '<path d="M15 18l-6-6 6-6"/>',
  chevronDown: '<path d="M6 9l6 6 6-6"/>',
  external: '<path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  pause: '<path d="M9 5v14M15 5v14"/>',
  play: '<path d="M7 5l12 7-12 7z"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
  sweep: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trendDown: '<path d="M3 7l6 6 4-4 8 8"/><path d="M21 11v6h-6"/>',
  trendUp: '<path d="M3 17l6-6 4 4 8-8"/><path d="M21 13V7h-6"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  check: '<path d="M5 12l5 5 9-10"/>',
  table: '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M3 10h18M9 10v10"/>',
};

export function icon(name, size = 18) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = PATHS[name] || "";
  return svg;
}

// ---------- formatting ----------

const nf = new Intl.NumberFormat("en-US");

export const fmt = {
  n(v) { return v == null ? "—" : nf.format(v); },
  aed(v) { return v == null ? "—" : `AED ${nf.format(v)}`; },
  short(v) {
    if (v == null) return "—";
    if (v >= 1e6) return `${(v / 1e6).toFixed(v >= 1e7 ? 0 : 1).replace(/\.0$/, "")}M`;
    if (v >= 1e4) return `${Math.round(v / 1e3)}k`;
    if (v >= 1e3) return `${(v / 1e3).toFixed(1).replace(/\.0$/, "")}k`;
    return String(v);
  },
  views(v) {
    if (v == null) return "—";
    if (v >= 1e6) return `${(v / 1e6).toFixed(1).replace(/\.0$/, "")}M`;
    if (v >= 1e3) return `${(v / 1e3).toFixed(1).replace(/\.0$/, "")}K`;
    return String(v);
  },
  ago(iso) {
    if (!iso) return "—";
    const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
    if (s < 45) return "just now";
    if (s < 3600) return `${Math.round(s / 60)} min ago`;
    if (s < 86400) return `${Math.round(s / 3600)} h ago`;
    const d = Math.round(s / 86400);
    if (d === 1) return "yesterday";
    if (d < 60) return `${d} days ago`;
    return `${Math.round(d / 30)} months ago`;
  },
  until(iso) {
    if (!iso) return "—";
    const s = (new Date(iso).getTime() - Date.now()) / 1000;
    if (s <= 30) return "now";
    if (s < 3600) return `in ${Math.round(s / 60)} min`;
    return `in ${(s / 3600).toFixed(1).replace(/\.0$/, "")} h`;
  },
  days(n) {
    if (n == null) return "—";
    if (n === 0) return "today";
    if (n === 1) return "1 day";
    return `${nf.format(n)} days`;
  },
  date(iso) {
    if (!iso) return "—";
    return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  },
  datetime(iso) {
    if (!iso) return "—";
    return new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  },
  ratio(r) {
    if (r == null || !isFinite(r)) return "—";
    return r >= 10 ? `${Math.round(r)}×` : `${r.toFixed(1)}×`;
  },
};

export const SITES = {
  licenseplate: { label: "licenseplate.ae", short: "LP" },
  xplate: { label: "xplate.com", short: "XP" },
  buyanycar: { label: "buyanycar.com", short: "BA" },
  autotraders: { label: "autotraders.ae", short: "AT" },
  luxuryplates: { label: "luxuryplates.ae", short: "LX" },
};

// websites whose listings show a view count
export const VIEW_SITES = ["xplate", "luxuryplates"];

export function viewsWhere(sites) {
  const on = VIEW_SITES.filter((s) => sites.includes(s)).map(siteLabel);
  return on.length ? on.join(" and ") : VIEW_SITES.map(siteLabel).join(" and ");
}

export const FAMILIES = {
  repdigit: "Same digit", round: "Round", year: "Year", palindrome: "Mirror", paired: "Pairs",
  alternating: "Alternating", sequence: "Sequence", run: "Triple run", other: "Other",
};

export function siteLabel(site) { return (SITES[site] || {}).label || site; }

export function safeUrl(url) {
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
  } catch { return null; }
}

// ---------- plates ----------

export function plateName(p) {
  if (p.plate_type === "classic") return `Abu Dhabi classic plate ${p.number}`;
  if (p.plate_type === "motorcycle") return `Abu Dhabi motorcycle plate ${p.number}`;
  return `Abu Dhabi plate, category ${p.category}, number ${p.number}`;
}

export function plateText(p) {
  if (p.plate_type === "classic") return `Classic · ${p.number}`;
  if (p.plate_type === "motorcycle") return `Motorcycle · ${p.number}`;
  return `${p.category} · ${p.number}`;
}

export function plate(p, size = "md", { link = true } = {}) {
  const type = p.plate_type;
  const cls = `plate plate--${size}${type === "classic" ? " plate--classic" : ""}${type === "motorcycle" ? " plate--moto" : ""}`;
  const code = type === "private" ? p.category : type === "classic" ? "CL" : "MC";
  const attrs = { class: cls, "aria-label": plateName(p) };
  if (link && p.plate_key) attrs.href = `#/plate/${encodeURIComponent(p.plate_key)}`;
  return h(link && p.plate_key ? "a" : "span", attrs,
    h("span", { class: "plate__code" }, h("small", null, "AD"), code),
    h("span", { class: "plate__num" }, p.number));
}

export function priceEl(p, cls = "price") {
  if (p.price == null) return h("span", { class: `${cls} price--hidden` }, "Price on request");
  return h("span", { class: cls }, fmt.aed(p.price));
}

export function ratioChip(price, mid, hot = 3) {
  if (!price || !mid) return null;
  const r = price / mid;
  return h("span", { class: `ratio${r >= hot ? " ratio--hot" : ""}`, title: "Asking price ÷ desk estimate" }, fmt.ratio(r));
}

// ---------- numbers that count up ----------

export function countTo(el, value, { duration = 700 } = {}) {
  const target = Number(value) || 0;
  const start = Number(el.dataset.value || 0);
  el.dataset.value = String(target);
  if (start === target) { el.textContent = fmt.n(target); return; }
  if (target > start && start > 0) {
    el.classList.remove("bump");
    void el.offsetWidth;
    el.classList.add("bump");
  }
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce) { el.textContent = fmt.n(target); return; }
  const t0 = performance.now();
  const step = (t) => {
    const k = Math.min(1, (t - t0) / duration);
    const e = 1 - Math.pow(1 - k, 3);
    el.textContent = fmt.n(Math.round(start + (target - start) * e));
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// ---------- toasts ----------

let lastToast = 0;
export function toast(content, { href = null, ms = 6000, force = false } = {}) {
  const now = Date.now();
  if (!force && now - lastToast < 1200) return;
  lastToast = now;
  const host = document.querySelector(".toasts");
  const el = h(href ? "a" : "div", { class: "toast", href }, content);
  host.prepend(el);
  while (host.children.length > 3) host.lastChild.remove();
  setTimeout(() => { el.classList.add("out"); setTimeout(() => el.remove(), 380); }, ms);
}

// ---------- overlays ----------

let openLayer = null;

export function closeLayer() {
  if (!openLayer) return;
  const { nodes, onClose, returnFocus } = openLayer;
  openLayer = null;
  nodes.forEach((n) => n.remove());
  document.removeEventListener("keydown", escClose);
  if (onClose) onClose();
  if (returnFocus && returnFocus.focus) returnFocus.focus();
}

function escClose(e) { if (e.key === "Escape") closeLayer(); }

export function openDrawer(title, body, { onClose } = {}) {
  closeLayer();
  const scrim = h("div", { class: "scrim", onclick: closeLayer });
  const panel = h("aside", { class: "drawer", role: "dialog", "aria-modal": "true", "aria-label": title },
    h("div", { class: "drawer__head" }, h("h2", null, title),
      h("button", { class: "btn btn--ghost icon-btn", type: "button", "aria-label": "Close", onclick: closeLayer }, icon("x"))),
    h("div", { class: "drawer__body" }, body));
  openLayer = { nodes: [scrim, panel], onClose, returnFocus: document.activeElement };
  document.body.append(scrim, panel);
  document.addEventListener("keydown", escClose);
  (panel.querySelector("input, select, button:not([aria-label='Close'])") || panel).focus?.();
  return panel;
}

export function openModal(title, body, { onClose } = {}) {
  closeLayer();
  const scrim = h("div", { class: "scrim", onclick: closeLayer });
  const panel = h("div", { class: "modal", role: "dialog", "aria-modal": "true", "aria-label": title },
    h("div", { class: "drawer__head" }, h("h2", null, title),
      h("button", { class: "btn btn--ghost icon-btn", type: "button", "aria-label": "Close", onclick: closeLayer }, icon("x"))),
    h("div", { class: "modal__body" }, body));
  openLayer = { nodes: [scrim, panel], onClose, returnFocus: document.activeElement };
  document.body.append(scrim, panel);
  document.addEventListener("keydown", escClose);
  panel.querySelector("button")?.focus();
  return panel;
}

export function openPopover(anchor, body) {
  closeLayer();
  const r = anchor.getBoundingClientRect();
  const panel = h("div", { class: "popover", role: "dialog" }, body);
  const width = 330;
  panel.style.top = `${r.bottom + 10}px`;
  panel.style.left = `${Math.max(12, Math.min(window.innerWidth - width - 12, r.right - width))}px`;
  const away = (e) => { if (!panel.contains(e.target) && !anchor.contains(e.target)) closeLayer(); };
  openLayer = { nodes: [panel], returnFocus: anchor, onClose: () => document.removeEventListener("pointerdown", away, true) };
  document.body.append(panel);
  document.addEventListener("keydown", escClose);
  setTimeout(() => document.addEventListener("pointerdown", away, true), 0);
  return panel;
}

export function selectEl(options, value, attrs = {}) {
  const sel = h("select", attrs, options.map(([v, label]) => h("option", { value: v, selected: String(v) === String(value) ? true : null }, label)));
  return h("span", { class: "select" }, sel, icon("chevronDown", 16));
}

export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = h("textarea", { style: { position: "fixed", opacity: "0" } }, text);
    document.body.append(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  }
}
