// PlateWatch front end: store, router, live stream, top bar.

import { api } from "./api.js";
import { closeLayer, copyText, fmt, h, icon, openPopover, plate, plateText, siteLabel, toast } from "./ui.js";
import * as keptOut from "./views/keptout.js";
import * as live from "./views/live.js?v=6";
import * as platePage from "./views/plate.js?v=4";
import * as settingsView from "./views/settings.js";
import * as sheet from "./views/sheet.js?v=4";

// ---------- store ----------

export const store = {
  summary: null,
  agents: [],
  desk: { show: false, state: "unknown" },
  excel: null,
  streamOk: true,
  _subs: new Map(),
  on(ev, fn) {
    if (!this._subs.has(ev)) this._subs.set(ev, new Set());
    this._subs.get(ev).add(fn);
    return () => this._subs.get(ev)?.delete(fn);
  },
  emit(ev, data) {
    for (const fn of this._subs.get(ev) || []) {
      try { fn(data); } catch (err) { console.error(ev, err); }
    }
  },
};

export const ctx = {
  store,
  api,
  deskOn: () => !!store.desk.show,
  refreshSummary,
  openSettings: (section) => settingsView.open(ctx, section),
  openKeptOut: () => keptOut.open(ctx),
  prevRoute: null, // the screen the user came from ("live", "sheet", "plate"), for Back
  rerender: () => route({ again: true }),
};

async function refreshSummary() {
  try {
    store.summary = await api.summary();
    store.excel = store.summary.excel;
    if (store.summary.desk) {
      store.desk = { ...store.desk, show: store.summary.desk.show, state: store.summary.desk.state };
      paintDesk();
    }
    paintKept();
    store.emit("summary", store.summary);
  } catch { /* the server may be restarting */ }
}

async function refreshAgents() {
  try {
    store.agents = await api.agents();
    store.emit("agents", store.agents);
  } catch { /* ignore */ }
}

// ---------- theme ----------

function currentTheme() { return document.documentElement.dataset.theme === "day" ? "day" : "night"; }

function applyTheme(theme, save = true) {
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem("pw-theme", theme); } catch { /* private mode */ }
  const btn = document.getElementById("theme-btn");
  btn.replaceChildren(icon(theme === "day" ? "moon" : "sun"));
  btn.setAttribute("aria-label", theme === "day" ? "Switch to night" : "Switch to day");
  btn.title = theme === "day" ? "Night theme" : "Day theme";
  if (save) api.saveSettings({ theme }).catch(() => {});
  store.emit("theme", theme);
}

// ---------- router ----------

const routes = { live: live.render, sheet: sheet.render, plate: platePage.render };
const titles = { live: "PlateWatch · Live", sheet: "PlateWatch · Sheet", plate: "PlateWatch · Plate" };
let cleanup = null;
let routeToken = 0;
let current = null;

export function parseHash() {
  const raw = location.hash.replace(/^#\/?/, "") || "live";
  const [path, query = ""] = raw.split("?");
  const [name, ...rest] = path.split("/");
  return { name: routes[name] ? name : "live", arg: rest.length ? decodeURIComponent(rest.join("/")) : null, query: new URLSearchParams(query) };
}

async function route({ again = false } = {}) {
  const token = ++routeToken;
  const r = parseHash();
  if (!again) ctx.prevRoute = current;
  current = r.name;
  if (cleanup) { try { cleanup(); } catch { /* ignore */ } cleanup = null; }
  closeLayer();
  document.querySelectorAll(".nav a").forEach((a) => {
    const on = a.dataset.route === r.name || (r.name === "plate" && a.dataset.route === "sheet");
    if (on) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  const main = document.getElementById("main");
  const view = h("div", { class: "view" });
  main.replaceChildren(view);
  if (!again) window.scrollTo({ top: 0 });
  document.title = titles[r.name];
  const result = await routes[r.name](view, r, ctx);
  if (token !== routeToken) { if (typeof result === "function") result(); return; }
  cleanup = typeof result === "function" ? result : null;
}

// ---------- live stream ----------

let streamTimer = null;

function connect() {
  const es = new EventSource("/api/stream");
  const kinds = ["agent", "new", "price", "gone", "back", "run", "kept_out", "excel", "desk", "desk_estimates"];
  for (const k of kinds) {
    es.addEventListener(k, (e) => {
      let data;
      try { data = JSON.parse(e.data); } catch { return; }
      store.emit(k, data);
    });
  }
  es.onopen = () => { store.streamOk = true; store.emit("stream", true); };
  es.onerror = () => {
    store.streamOk = false;
    store.emit("stream", false);
    if (es.readyState === EventSource.CLOSED) {
      clearTimeout(streamTimer);
      streamTimer = setTimeout(connect, 4000);
    }
  };
}

let summaryTimer = null;
function soon(fn, ms = 1200) {
  clearTimeout(summaryTimer);
  summaryTimer = setTimeout(fn, ms);
}

function wireStream() {
  store.on("agent", (a) => {
    const i = store.agents.findIndex((x) => x.site === a.site);
    if (i >= 0) store.agents[i] = { ...store.agents[i], ...a };
    else store.agents.push(a);
  });
  store.on("run", () => soon(() => { refreshSummary(); refreshAgents(); }));
  store.on("new", (item) => {
    if (document.hidden) return;
    toast([plate(item, "xs", { link: false }), h("span", { class: "toast__text" },
      h("b", null, item.price ? fmt.aed(item.price) : "New listing"),
      h("span", null, `New on ${siteLabel(item.site)} · ${plateText(item)}`))],
    { href: `#/plate/${encodeURIComponent(item.plate_key)}` });
  });
  store.on("price", (item) => {
    if (document.hidden || item.old_price == null || item.price == null) return;
    const down = item.price < item.old_price;
    toast([plate(item, "xs", { link: false }), h("span", { class: "toast__text" },
      h("b", null, `${down ? "Price cut" : "Price up"} · ${fmt.aed(item.price)}`),
      h("span", null, `was ${fmt.aed(item.old_price)} on ${siteLabel(item.site)}`))],
    { href: `#/plate/${encodeURIComponent(item.plate_key)}` });
  });
  store.on("kept_out", () => {
    if (store.summary) { store.summary.kept_out_total += 1; paintKept(); }
  });
  store.on("excel", (st) => { store.excel = st; });
  store.on("desk", (st) => { store.desk = { ...store.desk, ...st }; paintDesk(); });
}

// ---------- top bar ----------

function paintKept() {
  const n = store.summary?.kept_out_total || 0;
  const btn = document.getElementById("ad-only");
  btn.title = n ? `Only Abu Dhabi plates are saved · ${fmt.n(n)} listings kept out this week` : "Only Abu Dhabi plates are saved";
}

function paintDesk() {
  const btn = document.getElementById("desk-toggle");
  const label = document.getElementById("desk-state");
  if (!btn) return;
  const { show, state } = store.desk;
  btn.setAttribute("aria-checked", show ? "true" : "false");
  btn.dataset.state = show ? state : "off";
  label.textContent = !show ? "Off" : state === "ready" ? "On" : state === "signed_out" ? "Sign in" : state === "offline" ? "Offline" : "…";
  btn.title = !show ? "Show the plates desk's estimate next to asking prices"
    : state === "ready" ? "Desk estimates are shown"
    : state === "signed_out" ? "Sign in to the desk in Settings"
    : state === "offline" ? "The desk is not running" : "Checking the desk";
}

async function toggleDesk() {
  const next = !store.desk.show;
  try {
    const st = await api.deskShow(next);
    store.desk = { ...store.desk, ...st };
    paintDesk();
    if (next) {
      const fresh = await api.desk();
      store.desk = { ...store.desk, ...fresh };
      paintDesk();
      if (fresh.state !== "ready") ctx.openSettings("desk");
    }
    store.emit("deskchange", store.desk);
  } catch (err) {
    toast(h("span", { class: "toast__text" }, h("b", null, "Could not change the desk toggle"), h("span", null, err.message)), { force: true });
  }
}

function excelPopover(anchor) {
  const st = store.excel || {};
  const csv = `${location.origin}/live/plates.csv`;
  const status = st.state === "locked" ? "Open in Excel now · it updates after you close it"
    : st.state === "error" ? st.message
    : st.last_saved ? `Saved ${fmt.ago(st.last_saved)} · updates after every change`
    : st.message || "First save in a moment";
  const openBtn = h("button", { class: "btn btn--primary btn--block", type: "button" }, icon("external", 16), h("span", null, "Open in Excel"));
  openBtn.addEventListener("click", async () => {
    openBtn.disabled = true;
    openBtn.lastChild.textContent = "Opening…";
    try {
      const r = await api.excelOpen();
      store.excel = r;
      closeLayer();
      const copy = r.state === "locked";
      toast(h("span", { class: "toast__text" }, h("b", null, "Opening in Excel"),
        h("span", null, copy ? "The workbook was already open, so a fresh copy opens next to it." : "Saved just now with the latest plates.")), { force: true, ms: 4500 });
    } catch (err) {
      closeLayer();
      toast(h("span", { class: "toast__text" }, h("b", null, "Could not open Excel"), h("span", null, err.message)), { force: true });
    }
  });
  const copyBtn = h("button", { class: "btn btn--sm icon-btn--sm", type: "button", "aria-label": "Copy the live link", title: "Copy" }, icon("copy", 15));
  copyBtn.addEventListener("click", async () => {
    await copyText(csv);
    copyBtn.replaceChildren(icon("check", 15));
    setTimeout(() => copyBtn.replaceChildren(icon("copy", 15)), 1600);
  });
  openPopover(anchor, [
    h("div", { class: "pop-head" },
      h("span", { class: "pop-icon", "aria-hidden": "true" }, icon("table", 20)),
      h("div", { class: "stack" }, h("h3", null, "Excel workbook"), h("span", { class: `pop-status${st.state === "locked" ? " is-warn" : st.state === "error" ? " is-bad" : ""}` }, status))),
    openBtn,
    h("div", { class: "row gap-8" },
      h("a", { class: "btn btn--sm grow", href: "/export/PlateWatch.xlsx", download: "PlateWatch.xlsx" }, icon("download", 15), "Download"),
      h("button", { class: "btn btn--sm grow", type: "button", onclick: () => { api.openFolder().catch(() => {}); closeLayer(); } }, icon("folder", 15), "Show in folder")),
    h("div", { class: "pop-sep" }),
    h("div", { class: "field" },
      h("span", { class: "label" }, "Live link"),
      h("div", { class: "codeline" }, h("input", { type: "text", readonly: true, value: csv, "aria-label": "Live link for Excel" }), copyBtn),
      h("small", null, "In Excel: Data → From Web → paste it. The table then refreshes itself.")),
  ]);
}

function wireTopbar() {
  document.getElementById("desk-toggle").addEventListener("click", toggleDesk);
  document.getElementById("theme-btn").addEventListener("click", () => applyTheme(currentTheme() === "day" ? "night" : "day"));
  document.getElementById("settings-btn").addEventListener("click", () => ctx.openSettings());
  document.getElementById("excel-btn").addEventListener("click", (e) => excelPopover(e.currentTarget));
  document.getElementById("ad-only").addEventListener("click", () => ctx.openKeptOut());
  // sticky table headers sit right under the top bar (or at the very top when the bar scrolls away on a phone)
  const bar = document.querySelector(".topbar");
  const setH = () => document.documentElement.style.setProperty("--topbar-h", getComputedStyle(bar).position === "sticky" ? `${bar.offsetHeight}px` : "0px");
  setH();
  new ResizeObserver(setH).observe(bar);
  window.addEventListener("resize", setH);
}

// ---------- boot ----------

async function boot() {
  applyTheme(currentTheme(), false);
  wireTopbar();
  wireStream();
  connect();
  try {
    const cfg = await api.settings();
    let saved = null;
    try { saved = localStorage.getItem("pw-theme"); } catch { /* ignore */ }
    if (!saved && cfg.theme) applyTheme(cfg.theme, false);
    store.desk = { ...store.desk, show: cfg.desk.show };
  } catch { /* ignore */ }
  await Promise.all([refreshSummary(), refreshAgents()]);
  paintDesk();
  window.addEventListener("hashchange", () => route());
  await route();
  setInterval(() => {
    if (document.hidden) return;
    refreshSummary();
    refreshAgents();
  }, 15000);
}

boot();
