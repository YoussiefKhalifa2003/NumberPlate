// Live: the agents at work, the market moving, and the newest Abu Dhabi plates as they arrive.

import { clear, countTo, fmt, h, icon, openDrawer, plate, priceEl, ratioChip, safeUrl, siteLabel, SITES, viewsWhere } from "../ui.js";

const LIVE_STATES = new Set(["quick", "sweep", "idle", "starting", "waiting"]);
const JUST_IN = 9; // three rows of three: the rest is one click away in the Sheet

function agentState(a) {
  const p = a.progress;
  const pct = p && p.total ? Math.round((p.done / p.total) * 100) : null;
  switch (a.state) {
    case "quick": return { text: "Checking new listings", dot: "dot dot--pulse" };
    case "sweep": return { text: pct != null ? `Full sweep · ${pct}%` : "Full sweep", dot: "dot dot--pulse" };
    case "idle": return { text: `Live · next ${fmt.until(a.next_quick)}`, dot: "dot" };
    case "waiting": return { text: "Site busy · waiting", dot: "dot dot--warn" };
    case "paused": return { text: "Paused", dot: "dot dot--off" };
    case "off": return { text: "Turned off", dot: "dot dot--off" };
    case "blocked": return { text: "Stopped · bot check", dot: "dot dot--bad" };
    case "needs_fix": return { text: "Needs a fix", dot: "dot dot--bad" };
    default: return { text: "Starting", dot: "dot dot--pulse" };
  }
}

function agentCard(a, count, onOpen, animate = true) {
  const st = agentState(a);
  const act = a.activity || [];
  const max = Math.max(1, ...act);
  const p = a.progress;
  const bar = h("div", { class: `agent__bar${p && !p.total ? " indeterminate" : ""}`, "aria-hidden": "true" }, h("i"));
  if (p && p.total) {
    const width = `${Math.min(100, (p.done / p.total) * 100)}%`;
    if (animate) requestAnimationFrame(() => { bar.firstChild.style.width = width; });
    else bar.firstChild.style.width = width;
  }
  return h("button", { class: "card agent", type: "button", dataset: { state: a.state, site: a.site }, onclick: () => onOpen(a.site), "aria-label": `${a.label}: ${st.text}` },
    h("div", { class: "agent__top" },
      h("span", { class: "agent__mono", "aria-hidden": "true" }, a.monogram),
      h("div", { class: "stack grow gap-6" },
        h("span", { class: "agent__name" }, a.label),
        h("span", { class: "agent__state" }, h("span", { class: st.dot }), st.text)),
      h("div", { class: "agent__count" }, h("b", null, fmt.n(count)), h("span", null, "for sale"))),
    h("div", { class: "agent__spark", "aria-hidden": "true", title: "Listings read, last 6 hours" }, act.map((v, i) => h("i", { style: { height: v ? `${Math.max(8, (v / max) * 100)}%` : "0", animationDelay: `${i * 18}ms` } }))),
    a.blocked || a.needs_fix ? h("div", { class: "agent__note" }, a.blocked ? "This site showed a bot check, so the agent stopped." : "A page changed shape. Nothing wrong was saved.") : null,
    bar);
}

function justInCard(r, deskOn, isNew = false) {
  const when = r.fresh_at || r.first_seen;
  const recent = when && Date.now() - new Date(when).getTime() < 3600_000;
  const right = deskOn && r.desk_mid
    ? h("span", { class: "desk-mini" }, `desk ${fmt.short(r.desk_mid)}`, ratioChip(r.price, r.desk_mid))
    : r.views ? h("span", { class: "desk-mini", title: `${fmt.n(r.views)} views` }, icon("eye", 14), fmt.views(r.views)) : null;
  const el = h("a", { class: `card jcard${isNew ? " enter" : ""}`, href: `#/plate/${encodeURIComponent(r.plate_key)}`, dataset: { key: r.plate_key } },
    h("div", { class: "jcard__top" }, h("span", { class: recent ? "chip chip--new" : "chip" }, fmt.ago(when)), h("span", null, siteLabel(r.site))),
    h("div", { class: "jcard__stage" }, plate(r, "md", { link: false })),
    h("div", { class: "jcard__bottom" }, priceEl(r), right));
  if (isNew) {
    el.classList.add("flash");
    setTimeout(() => el.classList.remove("flash"), 400);
  }
  return el;
}

// One ticker item: a market move (new / price / gone / back), or a fresh listing when it is quiet.
function tickerItem(x) {
  let chip = null;
  let value;
  if (x.kind === "new") {
    chip = h("span", { class: "chip chip--new" }, "New");
    value = x.new_value ? fmt.aed(x.new_value) : "On request";
  } else if (x.kind === "price") {
    const down = x.new_value != null && x.old_value != null && x.new_value < x.old_value;
    chip = h("span", { class: down ? "chip chip--brand" : "chip" }, icon(down ? "trendDown" : "trendUp", 13), down ? "Price cut" : "Price up");
    value = fmt.aed(x.new_value);
  } else if (x.kind === "gone") {
    chip = h("span", { class: "chip chip--bad" }, "Gone");
    value = x.old_value ? `was ${fmt.short(x.old_value)}` : "";
  } else if (x.kind === "back") {
    chip = h("span", { class: "chip chip--brand" }, "Back");
    value = x.new_value ? fmt.aed(x.new_value) : "";
  } else {
    value = x.price ? fmt.aed(x.price) : "On request";
  }
  return h("a", { class: "ticker__item", href: `#/plate/${encodeURIComponent(x.plate_key)}` },
    plate(x, "xs", { link: false }), chip,
    h("span", { class: "ticker__price" }, value),
    h("span", { class: "ticker__site" }, (SITES[x.site] || {}).short || x.site));
}

export function agentDrawer(ctx, site) {
  const a = ctx.store.agents.find((x) => x.site === site);
  if (!a) return;
  const st = agentState(a);
  const act = async (action) => {
    await ctx.api.agentAction(site, action).catch(() => null);
    setTimeout(() => ctx.refreshSummary(), 800);
    agentDrawer(ctx, site);
  };
  const rows = [
    ["Status", st.text],
    ["Last quick look", a.state === "quick" ? "Running now" : a.last_quick ? fmt.ago(a.last_quick) : "Not yet"],
    ["Last full sweep", a.last_sweep ? fmt.ago(a.last_sweep) : "Not yet"],
    ["Next quick look", a.state === "quick" ? "Running now" : a.enabled ? fmt.until(a.next_quick) : "Off"],
    ["Next full sweep", a.state === "sweep" ? "Running now" : a.enabled ? fmt.until(a.next_sweep) : "Off"],
    ["Requests since start", `${fmt.n(a.requests)} · ${a.megabytes} MB`],
  ];
  const paused = a.state === "paused";
  const home = safeUrl(a.home);
  const body = h("div", { class: "stack gap-16" },
    h("div", { class: "row gap-12" }, h("span", { class: "agent__mono" }, a.monogram),
      h("div", { class: "stack" }, h("b", null, a.label), home ? h("a", { class: "muted", href: home, target: "_blank", rel: "noopener noreferrer" }, "Open the site") : null)),
    a.blocked ? h("div", { class: "note note--bad" }, a.blocked) : null,
    a.needs_fix ? h("div", { class: "note note--warn" }, `Needs a fix: ${a.needs_fix}`) : null,
    a.last_error && !a.blocked && !a.needs_fix ? h("div", { class: "note" }, `Last hiccup: ${a.last_error}`) : null,
    h("div", { class: "group" }, rows.map(([k, v]) => h("div", { class: "row gap-12", style: { justifyContent: "space-between" } }, h("span", { class: "muted" }, k), h("b", null, v)))),
    h("div", { class: "row gap-8 wrap" },
      h("button", { class: "btn btn--primary", type: "button", onclick: () => act("quick") }, icon("refresh", 16), "Check now"),
      h("button", { class: "btn", type: "button", onclick: () => act("sweep") }, icon("sweep", 16), "Full sweep"),
      h("button", { class: "btn", type: "button", onclick: () => act(paused ? "resume" : "pause") }, icon(paused ? "play" : "pause", 16), paused ? "Resume" : "Pause"),
      a.blocked || a.needs_fix ? h("button", { class: "btn", type: "button", onclick: () => act("retry") }, "Try again") : null));
  openDrawer(a.label, body);
}

export async function render(root, route, ctx) {
  const { store, api } = ctx;
  const subs = [];

  const badgeText = h("span", null, "Starting agents");
  const badge = h("span", { class: "live-badge" }, h("span", { class: "dot dot--pulse" }), badgeText);
  const updated = h("span", null, "");
  const tile = (label, href, hero = false) => {
    const value = h("span", { class: "stat__value" }, "0");
    const el = h("a", { class: `stat${hero ? " stat--hero" : ""}`, href }, value, h("span", { class: "stat__label" }, label, icon("arrowRight", 14)));
    return { el, value };
  };
  const tFor = tile("plates for sale", "#/sheet", true);
  const tNew = tile("new today", "#/sheet?new=1");
  // each tile opens the Sheet view that lists exactly the plates it counts
  const tGone = tile("gone today", "#/sheet?status=gone&sort=gone&days=1");
  const tMoves = tile("price changes today", "#/sheet?moved=1&status=all&sort=changed&days=1");
  const hero = h("section", { class: "hero" },
    h("div", { class: "stack gap-16" }, badge,
      h("h1", { class: "hero__title" }, "Abu Dhabi plates,", h("br"), "live."),
      h("div", { class: "hero__sub" }, icon("shield", 16), h("span", null, "Five websites, Abu Dhabi only"), h("span", { "aria-hidden": "true" }, "·"), updated)),
    h("div", { class: "stats" }, tFor.el, tNew.el, tGone.el, tMoves.el));

  const tickerTrack = h("div", { class: "ticker__track" });
  const ticker = h("div", { class: "ticker", "aria-label": "Market moves" }, tickerTrack);
  const agentsGrid = h("div", { class: "agents" });
  const cards = h("div", { class: "cards" });
  const watched = h("div", { class: "stack" });
  const emptyBox = h("div");

  const lists = h("div", { class: "layout-2", style: { marginTop: "30px" } },
    h("section", { class: "main-col section" },
      h("div", { class: "section__head" }, h("h2", { class: "eyebrow" }, "Just in"),
        h("a", { class: "btn btn--ghost btn--sm", href: "#/sheet" }, "Open sheet", icon("arrowRight", 16))),
      cards),
    h("aside", { class: "side-col" },
      h("section", { class: "card list" },
        h("div", { class: "list__head" }, h("h2", { class: "eyebrow" }, "Most watched"), h("span", { class: "chip" }, icon("eye", 14), "views")),
        watched)));
  root.append(
    hero,
    ticker,
    h("section", { class: "section", style: { marginTop: "30px" } }, h("div", { class: "section__head" }, h("h2", { class: "eyebrow" }, "Agents")), agentsGrid),
    emptyBox,
    lists);

  let shown = new Set();

  function paintSummary() {
    const s = store.summary;
    if (!s) return;
    countTo(tFor.value, s.plates);
    countTo(tNew.value, s.new_today);
    countTo(tGone.value, s.gone_today);
    countTo(tMoves.value, s.price_changes_today);
    updated.textContent = `updated ${fmt.ago(s.at)}`;
  }

  function paintAgents() {
    const s = store.summary || { by_site: {} };
    const first = !agentsGrid.classList.contains("settled");
    const focusedSite = document.activeElement?.closest?.(".agent")?.dataset.site;
    clear(agentsGrid);
    let live = 0;
    for (const a of store.agents) {
      if (LIVE_STATES.has(a.state) && a.enabled) live += 1;
      agentsGrid.append(agentCard(a, (s.by_site[a.site] || {}).active || 0, (site) => agentDrawer(ctx, site), first));
    }
    if (focusedSite) agentsGrid.querySelector(`[data-site="${focusedSite}"]`)?.focus();
    if (first && store.agents.length) setTimeout(() => agentsGrid.classList.add("settled"), 900);
    badgeText.textContent = store.streamOk ? `${live} of ${store.agents.length || Object.keys(SITES).length} agents live` : "Reconnecting…";
    badge.dataset.state = live === 0 ? "quiet" : "on";
  }

  function paintEmpty() {
    clear(emptyBox);
    const s = store.summary;
    lists.hidden = !(s && s.listings > 0); // no empty "Just in" shell before the first plate arrives
    if (s && s.listings > 0) return;
    const sample = [{ plate_type: "private", category: "8", number: "11944" }, { plate_type: "private", category: "17", number: "77017" }, { plate_type: "classic", category: "classic", number: "2030" }];
    emptyBox.append(h("section", { class: "card empty", style: { marginTop: "30px" } },
      h("div", { class: "empty__plates" }, sample.map((p) => h("span", { class: "float" }, plate(p, "md", { link: false })))),
      h("h2", null, "The agents are reading the five websites"),
      h("p", null, "Plates appear here as soon as they are read.")));
  }

  async function loadTicker() {
    const [moves, fresh] = await Promise.all([api.feed(30).catch(() => []), api.justIn(24).catch(() => [])]);
    const seen = new Set(moves.map((m) => m.plate_key));
    const items = [...moves, ...fresh.filter((f) => !seen.has(f.plate_key))].slice(0, 28);
    clear(tickerTrack);
    if (items.length < 6) { ticker.hidden = true; return; }
    ticker.hidden = false;
    tickerTrack.append(...items.map(tickerItem));
    const dup = items.map(tickerItem);
    dup.forEach((n) => { n.setAttribute("aria-hidden", "true"); n.setAttribute("tabindex", "-1"); });
    tickerTrack.append(...dup);
  }

  async function loadLists(animate = false) {
    const [rows, top] = await Promise.all([api.justIn(JUST_IN).catch(() => []), api.mostWatched(6).catch(() => [])]);
    const deskOn = ctx.deskOn();
    clear(cards);
    const next = new Set();
    rows.forEach((r) => {
      next.add(r.plate_key);
      cards.append(justInCard(r, deskOn, animate && !shown.has(r.plate_key)));
    });
    shown = next;
    clear(watched);
    const maxV = Math.max(1, ...top.map((t) => t.views || 0));
    if (!top.length) watched.append(h("p", { class: "muted", style: { margin: "6px 0" } }, `View counts arrive with ${viewsWhere([])} listings.`));
    top.forEach((t, i) => watched.append(h("a", { class: "lrow", href: `#/plate/${encodeURIComponent(t.plate_key)}` },
      h("span", { class: "lrow__rank" }, i + 1), plate(t, "sm", { link: false }),
      h("span", { class: "lrow__end" },
        h("b", null, fmt.views(t.views)),
        h("span", { class: "meter", "aria-hidden": "true" }, h("i", { style: { width: `${(t.views / maxV) * 100}%` } })),
        t.gained_today ? h("span", { class: "gain" }, icon("trendUp", 12), `+${fmt.views(t.gained_today)} today`) : h("span", null, t.price ? fmt.aed(t.price) : "On request")))));
  }

  paintSummary();
  paintAgents();
  paintEmpty();
  await Promise.all([loadLists(false), loadTicker()]);

  let listTimer = null;
  let tickTimer = null;
  const reloadSoon = () => { clearTimeout(listTimer); listTimer = setTimeout(() => loadLists(true), 900); };
  const tickerSoon = () => { clearTimeout(tickTimer); tickTimer = setTimeout(loadTicker, 2500); };
  subs.push(store.on("summary", () => { paintSummary(); paintEmpty(); paintAgents(); }));
  subs.push(store.on("agents", paintAgents));
  subs.push(store.on("agent", paintAgents));
  subs.push(store.on("stream", paintAgents));
  subs.push(store.on("new", (item) => {
    if (!shown.has(item.plate_key)) {
      shown.add(item.plate_key);
      cards.prepend(justInCard({ ...item, first_seen: item.fresh_at }, ctx.deskOn(), true));
      while (cards.children.length > JUST_IN) cards.lastChild.remove();
    }
    const s = store.summary;
    if (s) { s.new_today += 1; s.plates += 1; paintSummary(); }
    tickerSoon();
  }));
  subs.push(store.on("price", () => { const s = store.summary; if (s) { s.price_changes_today += 1; paintSummary(); } tickerSoon(); }));
  subs.push(store.on("gone", () => { const s = store.summary; if (s) { s.gone_today += 1; paintSummary(); } tickerSoon(); }));
  subs.push(store.on("back", tickerSoon));
  subs.push(store.on("run", reloadSoon));
  subs.push(store.on("deskchange", () => loadLists(false)));
  subs.push(store.on("desk_estimates", reloadSoon));
  const clock = setInterval(() => { if (store.summary) updated.textContent = `updated ${fmt.ago(store.summary.at)}`; }, 10000);

  return () => { subs.forEach((off) => off()); clearInterval(clock); clearTimeout(listTimer); clearTimeout(tickTimer); };
}
