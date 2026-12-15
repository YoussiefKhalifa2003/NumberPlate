// Sheet: every Abu Dhabi plate, one row per plate across all the websites.
// Four views (for sale / new / price changes / gone), a few filters, and an export of exactly what is shown.

import { fmt, FAMILIES, h, icon, plate, ratioChip, selectEl, SITES, viewsWhere } from "../ui.js";

const DEFAULTS = { type: "", category: "", site: "", digits: "", family: "", q: "", min_price: "", max_price: "", new: "", moved: "", days: "", status: "active", sort: "newest" };
const PAGE = 60;
const TYPES = { private: "Private", classic: "Classic", motorcycle: "Motorcycle" };
const VIEWS = {
  sale: { label: "For sale", patch: { status: "active", new: "", moved: "" }, sort: "newest", when: "Listed" },
  new: { label: "New", patch: { status: "active", new: "1", moved: "" }, sort: "newest", when: "Listed" },
  moved: { label: "Price changes", patch: { status: "all", new: "", moved: "1" }, sort: "changed", when: "Changed" },
  gone: { label: "Gone", patch: { status: "gone", new: "", moved: "" }, sort: "gone", when: "Gone" },
};
const NATURAL_SORTS = new Set(["newest", "changed", "gone"]);
const PANEL_KEYS = ["type", "site", "digits", "family", "min_price", "max_price"];

// Where the user was, so coming back from a plate lands on the same row.
let memory = null;

function viewOf(f) { return f.status === "gone" ? "gone" : f.moved ? "moved" : f.new ? "new" : "sale"; }

function cleanParams(f) {
  const out = {};
  for (const [k, v] of Object.entries(f)) if (v !== "" && v != null && v !== DEFAULTS[k]) out[k] = v;
  return out;
}

const queryOf = (f) => new URLSearchParams(cleanParams(f)).toString();

export async function render(root, route, ctx) {
  const { store, api } = ctx;
  const f = { ...DEFAULTS };
  for (const [k, v] of route.query) if (k in f) f[k] = v;
  if (!f.moved && !["active", "gone"].includes(f.status)) f.status = "active";
  const restore = ctx.prevRoute === "plate" && memory && memory.qs === queryOf(f) ? memory : null;
  memory = null;

  const subs = [];
  let total = 0;
  let loading = false;
  let token = 0;
  let pending = 0;
  let panelOpen = restore ? restore.panel : PANEL_KEYS.some((k) => f[k]);
  let sortKey = "";

  // ---------- header ----------
  const count = h("p", { class: "page-count" }, " ");
  const search = h("input", { type: "search", placeholder: "Search a number", "aria-label": "Search a plate number", value: f.q, inputmode: "numeric", autocomplete: "off", maxlength: "8" });
  const searchBox = h("label", { class: `search${f.q ? " has-value" : ""}` }, icon("search", 17), search, h("kbd", { class: "kbd", "aria-hidden": "true" }, "/"));
  const exportBtn = h("a", { class: "btn btn--primary", download: "", title: "Download the plates shown here as an Excel file" }, icon("download", 16), h("span", null, "Export"));
  const head = h("div", { class: "page-head" },
    h("div", { class: "stack gap-6" }, h("h1", { class: "page-title" }, "Sheet"), count),
    h("div", { class: "row gap-8 wrap page-head__tools" }, searchBox, exportBtn));

  // ---------- toolbar ----------
  const viewSeg = h("div", { class: "seg", role: "group", "aria-label": "Show" },
    Object.entries(VIEWS).map(([v, info]) => h("button", { type: "button", dataset: { v }, onclick: () => setView(v) }, info.label)));
  const periodSeg = h("div", { class: "seg seg--quiet", role: "group", "aria-label": "Period" });
  const catSel = selectEl([["", "All categories"], ...Array.from({ length: 23 }, (_, i) => [String(i + 1), `Category ${i + 1}`]), ["50", "Category 50"]], f.category, { "aria-label": "Category" });
  const badge = h("span", { class: "btn__badge", hidden: true });
  const filtersBtn = h("button", { class: "btn", type: "button", "aria-expanded": "false", "aria-controls": "sheet-filters", onclick: () => togglePanel() }, icon("sliders", 16), h("span", null, "Filters"), badge);
  const sortHolder = h("span", { class: "sort-holder" });
  const toolbar = h("div", { class: "toolbar" },
    h("div", { class: "row gap-8 wrap" }, viewSeg, periodSeg),
    h("div", { class: "row gap-8 wrap toolbar__end" }, catSel, filtersBtn, sortHolder));

  // ---------- filter panel ----------
  const typeSeg = h("div", { class: "seg", role: "group", "aria-label": "Plate type" });
  const siteSel = selectEl([["", "Any website"], ...Object.entries(SITES).map(([k, s]) => [k, s.label])], f.site, { "aria-label": "Website" });
  const digitSeg = h("div", { class: "seg", role: "group", "aria-label": "Number of digits" },
    [["", "Any"], ["1", "1"], ["2", "2"], ["3", "3"], ["4", "4"], ["5", "5"]].map(([v, label]) =>
      h("button", { type: "button", dataset: { v }, "aria-label": v ? `${v} ${v === "1" ? "digit" : "digits"}` : "Any number of digits", onclick: () => set({ digits: v }) }, label)));
  const famSel = selectEl([["", "Any pattern"], ...Object.entries(FAMILIES)], f.family, { "aria-label": "Pattern" });
  const minIn = h("input", { type: "number", min: "0", step: "1000", placeholder: "Min", "aria-label": "Minimum price in AED", value: f.min_price, inputmode: "numeric" });
  const maxIn = h("input", { type: "number", min: "0", step: "1000", placeholder: "Max", "aria-label": "Maximum price in AED", value: f.max_price, inputmode: "numeric" });
  const field = (label, ctrl) => h("div", { class: "ffield" }, h("span", { class: "ffield__label" }, label), ctrl);
  const panel = h("section", { class: "card filter-panel", id: "sheet-filters", "aria-label": "Filters" },
    field("Type", typeSeg),
    field("Digits", digitSeg),
    field("Website", siteSel),
    field("Pattern", famSel),
    field("Price (AED)", h("div", { class: "price-range" }, minIn, h("span", { class: "muted", "aria-hidden": "true" }, "–"), maxIn)));
  const chips = h("div", { class: "active-chips", hidden: true });

  // ---------- table ----------
  const thead = h("thead");
  const tbody = h("tbody");
  const foot = h("div", { class: "sheet-foot", hidden: true });
  const tableCard = h("section", { class: "card table-card table-card--clip" }, h("table", { class: "sheet sheet--sticky" }, thead, tbody), foot);
  const newPill = h("button", { class: "new-pill", type: "button", hidden: true, onclick: () => {
    pending = 0;
    newPill.hidden = true;
    window.scrollTo({ top: 0, behavior: "smooth" });
    load(true);
  } });

  root.append(head, toolbar, panel, chips, tableCard, newPill);

  // ---------- painting ----------
  function sortOpts() {
    const v = viewOf(f);
    return [
      ...(v === "moved" ? [["changed", "Recently changed"]] : []),
      ...(v === "gone" ? [["gone", "Recently gone"]] : []),
      ["newest", v === "sale" || v === "new" ? "Newest first" : "Newest listed"],
      ["price_desc", "Price: high to low"],
      ["price_asc", "Price: low to high"],
      ["views", "Most viewed"],
      ["longest", "Longest listed"],
      ["category", "Category"],
      ...(ctx.deskOn() ? [["gap", "Asking ÷ desk"]] : []),
    ];
  }

  function paintSort() {
    const opts = sortOpts();
    if (!opts.some(([v]) => v === f.sort)) f.sort = VIEWS[viewOf(f)].sort;
    const key = opts.map(([v]) => v).join();
    if (key === sortKey) { sortHolder.querySelector("select").value = f.sort; return; }
    sortKey = key;
    const wrap = selectEl(opts, f.sort, { "aria-label": "Sort" });
    wrap.querySelector("select").addEventListener("change", (e) => set({ sort: e.target.value }));
    sortHolder.replaceChildren(wrap);
  }

  function paintPeriod() {
    const v = viewOf(f);
    periodSeg.hidden = v === "sale";
    if (v === "sale") return;
    const opts = [["1", "Today"], ["7", "7 days"], ["30", "30 days"], ...(v === "new" ? [] : [["", "All time"]])];
    const cur = v === "new" && !f.days ? "1" : f.days;
    periodSeg.replaceChildren(...opts.map(([d, label]) => h("button", {
      type: "button", "aria-pressed": String(cur === d),
      onclick: () => set({ days: v === "new" && d === "1" ? "" : d }),
    }, label)));
  }

  let typeKey = "";
  function paintTypes() {
    // only the plate types that are actually for sale (no empty "Motorcycle" button)
    const by = store.summary?.by_type || {};
    const opts = [["", "Any"], ...Object.entries(TYPES).filter(([k]) => (by[k] || 0) > 0 || f.type === k)];
    const key = `${opts.map(([v]) => v).join()}|${f.type}`;
    if (key === typeKey) return;
    typeKey = key;
    typeSeg.replaceChildren(...opts.map(([v, label]) => h("button", { type: "button", "aria-pressed": String(f.type === v), onclick: () => set({ type: v }) }, label)));
  }

  function priceText() {
    const k = (v) => fmt.short(Number(v));
    if (f.min_price && f.max_price) return `AED ${k(f.min_price)} – ${k(f.max_price)}`;
    return f.min_price ? `From AED ${k(f.min_price)}` : `Up to AED ${k(f.max_price)}`;
  }

  function paintChips() {
    const items = [];
    if (f.type) items.push([TYPES[f.type] || f.type, { type: "" }]);
    if (f.digits) items.push([`${f.digits} ${f.digits === "1" ? "digit" : "digits"}`, { digits: "" }]);
    if (f.site) items.push([(SITES[f.site] || {}).label || f.site, { site: "" }]);
    if (f.family) items.push([FAMILIES[f.family] || f.family, { family: "" }]);
    if (f.min_price || f.max_price) items.push([priceText(), { min_price: "", max_price: "" }]);
    chips.hidden = !items.length;
    chips.replaceChildren(...[
      ...items.map(([label, patch]) => h("button", { class: "fchip", type: "button", "aria-label": `Remove filter: ${label}`, onclick: () => set(patch) }, label, icon("x", 14))),
      items.length > 1 ? h("button", { class: "linkish", type: "button", onclick: () => set(Object.fromEntries(PANEL_KEYS.map((k) => [k, ""]))) }, "Clear all") : null,
    ].filter(Boolean));
    badge.hidden = !items.length;
    badge.textContent = String(items.length);
  }

  function paintControls() {
    const v = viewOf(f);
    viewSeg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === v)));
    digitSeg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === f.digits)));
    catSel.querySelector("select").value = f.category;
    siteSel.querySelector("select").value = f.site;
    famSel.querySelector("select").value = f.family;
    if (document.activeElement !== minIn) minIn.value = f.min_price;
    if (document.activeElement !== maxIn) maxIn.value = f.max_price;
    if (document.activeElement !== search) search.value = f.q;
    searchBox.classList.toggle("has-value", !!f.q);
    paintPeriod();
    paintTypes();
    paintSort();
    paintChips();
  }

  function togglePanel(open = !panelOpen) {
    panelOpen = open;
    panel.hidden = !open;
    filtersBtn.setAttribute("aria-expanded", String(open));
    filtersBtn.classList.toggle("is-on", open);
  }

  function countText(n) {
    const v = viewOf(f);
    const d = v === "new" ? f.days || "1" : f.days;
    const when = d === "1" ? " today" : d ? ` in the last ${d} days` : "";
    const word = n === 1 ? "plate" : "plates";
    if (v === "new") return `${fmt.n(n)} new ${word}${when}`;
    if (v === "moved") return `${fmt.n(n)} ${word} with a price change${when}`;
    if (v === "gone") return `${fmt.n(n)} ${word} gone${when}`;
    return `${fmt.n(n)} ${word} for sale`;
  }

  function paintHead() {
    const desk = ctx.deskOn();
    thead.replaceChildren(h("tr", null,
      h("th", { scope: "col" }, "Plate"),
      h("th", { scope: "col", class: "r" }, "Asking (AED)"),
      desk ? h("th", { scope: "col", class: "r col-desk" }, "Desk (AED)") : null,
      desk ? h("th", { scope: "col", class: "r" }, "vs desk") : null,
      h("th", { scope: "col", class: "col-sites" }, "Websites"),
      h("th", { scope: "col", class: "r col-when" }, VIEWS[viewOf(f)].when)));
  }

  function whenCell(p) {
    const v = viewOf(f);
    if (v === "gone") return h("span", { class: "soft", title: fmt.datetime(p.gone_at) }, fmt.ago(p.gone_at));
    if (v === "moved") {
      return h("span", { class: "soft", title: p.last_change ? fmt.datetime(p.last_change) : null },
        p.gone ? h("span", { class: "chip chip--bad chip--xs" }, "Gone") : null, p.last_change ? fmt.ago(p.last_change) : "—");
    }
    if (p.is_new) return h("span", { class: "fresh", title: fmt.datetime(p.fresh_at) }, h("span", { class: "dot dot--sand" }), fmt.ago(p.fresh_at));
    if (p.listed_known) return h("span", { class: "soft", title: `Listed ${fmt.date(p.listed_at)}` }, fmt.days(p.days_listed));
    return h("span", { class: "soft", title: "This website doesn't show when it was listed" }, "—");
  }

  function row(p, desk) {
    const href = `#/plate/${encodeURIComponent(p.plate_key)}`;
    const delta = p.price && p.first_price && p.price !== p.first_price ? (p.price - p.first_price) / p.first_price : null;
    // a jump past 3× is usually a seller's typo (35,750 → 32,990,000): "923×" reads better than "92180%"
    const deltaText = delta == null ? "" : delta >= 2 ? fmt.ratio(p.price / p.first_price) : `${Math.abs(Math.round(delta * 100))}%`;
    const deltaEl = delta == null ? null : h("span", { class: `delta ${delta < 0 ? "delta--down" : "delta--up"}`, title: `First seen at ${fmt.aed(p.first_price)}` },
      icon(delta < 0 ? "trendDown" : "trendUp", 13), deltaText);
    const spread = p.price_max && p.price_max !== p.price ? `${fmt.aed(p.price)} – ${fmt.aed(p.price_max)} across websites` : null;
    return h("tr", { dataset: { key: p.plate_key }, onclick: (e) => { if (!e.target.closest("a, button")) location.hash = href; } },
      h("td", null, plate(p, "sm")),
      h("td", { class: "r money", title: spread }, deltaEl, p.price ? fmt.n(p.price) : h("span", { class: "soft" }, "Price on request")),
      desk ? h("td", { class: "r soft num col-desk" }, p.desk_mid ? fmt.n(p.desk_mid) : "…") : null,
      desk ? h("td", { class: "r" }, ratioChip(p.price, p.desk_mid) || h("span", { class: "soft" }, "—")) : null,
      h("td", { class: "col-sites" },
        h("span", { class: "sites" },
          p.sites.map((s) => h("span", { class: "site-tag" }, (SITES[s] || {}).label || s)),
          p.views ? h("span", { class: "views", title: `${fmt.n(p.views)} views on ${viewsWhere(p.sites)}` }, icon("eye", 14), fmt.views(p.views)) : null)),
      h("td", { class: "r col-when" }, whenCell(p)));
  }

  function skeleton(n = 9) {
    const desk = ctx.deskOn();
    const bar = (w, hgt = 14, right = false) => h("span", { class: "skel", style: { width: `${w}px`, height: `${hgt}px`, marginLeft: right ? "auto" : null } });
    return Array.from({ length: n }, (_, i) => h("tr", { class: "skel-row", "aria-hidden": "true" },
      h("td", null, bar(104 + (i % 3) * 14, 40)),
      h("td", { class: "r" }, bar(70 + (i % 4) * 8, 15, true)),
      desk ? h("td", { class: "col-desk" }, bar(60, 14, true)) : null,
      desk ? h("td", null, bar(40, 20, true)) : null,
      h("td", { class: "col-sites" }, bar(30 + (i % 2) * 34, 22)),
      h("td", { class: "col-when" }, bar(56, 14, true))));
  }

  function messageRow(title, sub, action) {
    const cols = ctx.deskOn() ? 6 : 4;
    return h("tr", { class: "msg-row" }, h("td", { colspan: cols },
      h("div", { class: "empty" }, h("h2", null, title), sub ? h("p", null, sub) : null, action || null)));
  }

  function emptyRow() {
    const any = (store.summary?.listings || 0) > 0;
    const v = viewOf(f);
    const narrowed = f.q || f.category || PANEL_KEYS.some((k) => f[k]);
    if (!any) return messageRow("Nothing read yet", "The agents are reading the websites. Plates appear here as they go.");
    if (narrowed) {
      return messageRow("No plates match", "Try a different number or fewer filters.",
        h("button", { class: "btn btn--sm", type: "button", onclick: () => set({ q: "", category: "", ...Object.fromEntries(PANEL_KEYS.map((k) => [k, ""])) }) }, "Clear filters"));
    }
    if (v === "moved") return messageRow("No price changes yet", "Plates show up here as soon as a seller changes a price.");
    if (v === "gone") return messageRow("Nothing has gone yet", "Plates that disappear from every website show up here.");
    if (v === "new") return messageRow("No new plates yet", "New listings show up here as the agents find them.");
    return messageRow("No plates for sale", "The agents are still reading the websites.");
  }

  function paintFoot() {
    const shown = tbody.querySelectorAll("tr[data-key]").length;
    foot.hidden = !total;
    foot.replaceChildren(...[
      h("span", null, `Showing ${fmt.n(shown)} of ${fmt.n(total)}`),
      shown < total
        ? h("button", { class: "btn btn--sm", type: "button", onclick: () => load(false) }, "Load more")
        : total > PAGE ? h("span", null, "That's all") : null,
    ].filter(Boolean));
  }

  async function load(reset = true, want = PAGE) {
    if (loading && !reset) return;
    loading = true;
    const my = ++token;
    if (reset) {
      if (!tbody.querySelector("tr[data-key]")) { paintHead(); tbody.replaceChildren(...skeleton()); }
      else tableCard.classList.add("is-loading");
    }
    const offset = reset ? 0 : tbody.querySelectorAll("tr[data-key]").length;
    try {
      const data = await api.plates({ ...cleanParams(f), limit: want, offset });
      if (my !== token) return;
      total = data.total;
      count.textContent = countText(total);
      if (reset) { paintHead(); tbody.replaceChildren(); }
      if (reset && !data.rows.length) tbody.append(emptyRow());
      for (const p of data.rows) tbody.append(row(p, data.desk));
      paintFoot();
    } catch (err) {
      if (my !== token) return;
      if (reset) {
        paintHead();
        tbody.replaceChildren(messageRow("Could not load the plates", err.message,
          h("button", { class: "btn btn--sm", type: "button", onclick: () => load(true) }, "Try again")));
      }
    } finally {
      if (my === token) { loading = false; tableCard.classList.remove("is-loading"); }
    }
  }

  function sync() {
    const qs = queryOf(f);
    history.replaceState(null, "", `#/sheet${qs ? `?${qs}` : ""}`);
    exportBtn.href = `/export/view.xlsx${qs ? `?${qs}` : ""}`;
  }

  function set(patch) {
    Object.assign(f, patch);
    paintControls();
    sync();
    pending = 0;
    newPill.hidden = true;
    load(true);
  }

  function setView(v) {
    const info = VIEWS[v];
    const patch = { ...info.patch, days: "" };
    if (NATURAL_SORTS.has(f.sort)) patch.sort = info.sort;
    set(patch);
  }

  // ---------- wiring ----------
  const onSelect = (wrap, key) => wrap.querySelector("select").addEventListener("change", (e) => set({ [key]: e.target.value }));
  onSelect(catSel, "category");
  onSelect(siteSel, "site");
  onSelect(famSel, "family");
  let typing = null;
  search.addEventListener("input", () => {
    searchBox.classList.toggle("has-value", !!search.value);
    clearTimeout(typing);
    typing = setTimeout(() => set({ q: search.value.replace(/\D/g, "") }), 260);
  });
  const priceChange = () => {
    const clean = (el) => (el.value && Number(el.value) > 0 ? String(Math.round(Number(el.value))) : "");
    set({ min_price: clean(minIn), max_price: clean(maxIn) });
  };
  minIn.addEventListener("change", priceChange);
  maxIn.addEventListener("change", priceChange);

  const onKey = (e) => {
    if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey) return;
    const tag = document.activeElement?.tagName || "";
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(tag) || document.querySelector(".modal, .drawer")) return;
    e.preventDefault();
    search.focus();
    search.select();
  };
  document.addEventListener("keydown", onKey);

  const io = new IntersectionObserver((entries) => {
    if (entries.some((e) => e.isIntersecting) && tbody.querySelectorAll("tr[data-key]").length < total && !loading) load(false);
  }, { rootMargin: "500px" });
  io.observe(foot);

  // a new plate that fits what is on screen: offer it, don't jump the table
  function fits(item) {
    const v = viewOf(f);
    if (v !== "sale" && v !== "new") return false;
    if (f.family) return false; // the live event doesn't carry the pattern
    if (f.type && item.plate_type !== f.type) return false;
    if (f.category && String(item.category) !== f.category) return false;
    if (f.site && item.site !== f.site) return false;
    if (f.digits && String(item.number).length !== Number(f.digits)) return false;
    if (f.q && !String(item.number).includes(f.q)) return false;
    if (f.min_price && !(item.price >= Number(f.min_price))) return false;
    if (f.max_price && !(item.price != null && item.price <= Number(f.max_price))) return false;
    return true;
  }
  subs.push(store.on("new", (item) => {
    if (!fits(item)) return;
    pending += 1;
    newPill.replaceChildren(icon("plus", 16), `${pending} new ${pending === 1 ? "plate" : "plates"}`);
    newPill.hidden = false;
  }));
  subs.push(store.on("deskchange", () => { paintSort(); sync(); load(true); }));
  let estTimer = null;
  subs.push(store.on("desk_estimates", () => {
    if (!ctx.deskOn()) return;
    clearTimeout(estTimer);
    estTimer = setTimeout(() => { if (tbody.querySelectorAll("tr[data-key]").length <= PAGE) load(true); }, 4000);
  }));
  subs.push(store.on("run", () => { if (!total) load(true); }));
  subs.push(store.on("summary", paintTypes));

  // ---------- first paint ----------
  togglePanel(panelOpen);
  paintControls();
  sync();
  if (restore) {
    await load(true, Math.min(480, Math.max(PAGE, restore.count)));
    requestAnimationFrame(() => window.scrollTo(0, restore.y));
  } else {
    await load(true);
  }

  return () => {
    memory = { qs: queryOf(f), count: tbody.querySelectorAll("tr[data-key]").length, y: window.scrollY, panel: panelOpen };
    subs.forEach((off) => off());
    io.disconnect();
    clearTimeout(typing);
    clearTimeout(estTimer);
    document.removeEventListener("keydown", onKey);
  };
}
