// Live: the agents at work, the market moving, and the newest Abu Dhabi plates as they arrive.

import { clear, countTo, fmt, h, icon, openDrawer, plate, priceEl, ratioChip, safeUrl, siteLabel, SITES, viewsWhere } from "../ui.js";

const LIVE_STATES = new Set(["quick", "sweep", "idle", "starting", "waiting"]);
const JUST_IN = 6; // two rows of three, level with Most watched: the rest is one click away in the Sheet
const TICKER_SPEED = 35; // pixels per second: a slow drift that is easy to read

// How far a sweep has got: from the site's own page count, else against the last full sweep (capped below 100).
function sweepShare(p) {
  if (!p) return null;
  if (p.total) return Math.min(1, p.done / p.total);
  if (p.expected) return Math.min(0.99, p.done / p.expected);
  return null;
}

function agentState(a) {
  if ((a.looking && a.state === "sweep") || a.state === "quick") return { text: "Checking new listings", dot: "dot dot--pulse" };
  switch (a.state) {
    // the checks for new listings keep their rhythm while a full sweep runs, so a sweeping agent is as live as an idle one
    case "sweep":
    case "idle": {
      const next = fmt.until(a.next_quick);
      return { text: next === "now" ? "Checking in a moment" : `Next check ${next}`, dot: a.state === "sweep" ? "dot dot--pulse" : "dot" };
    }
    case "waiting": return { text: a.retry_at && fmt.until(a.retry_at) !== "now" ? `Site busy · again ${fmt.until(a.retry_at)}` : "Site busy · trying again", dot: "dot dot--warn" };
    case "offline": return { text: "No connection · retrying", dot: "dot dot--warn" };
    case "paused": return { text: "Paused", dot: "dot dot--off" };
    case "off": return { text: "Turned off", dot: "dot dot--off" };
    // the listings it read before are still there and still shown: say from when they are
    case "away":
    case "blocked": return { text: a.data_at ? `Saved · ${fmt.datetime(a.data_at)}` : "Not allowed here", dot: "dot dot--warn" };
    case "needs_fix": return { text: "Needs a fix", dot: "dot dot--bad" };
    default: return { text: "Starting", dot: "dot dot--pulse" };
  }
}

// "Full sweep 35%" beside the count while every page is being read
function sweepTag(a) {
  if (a.office && a.state === "idle") return h("em", { class: "agent__via", title: "The office PC reads this site live and passes every check on to this computer." }, "via office");
  if (!a.progress || a.mode !== "sweep") return null;
  const share = sweepShare(a.progress);
  return h("em", { class: "agent__sweep", title: "Reading every page of the site. New listings are still checked on time." },
    share != null ? `Sweep ${Math.round(share * 100)}%` : "Full sweep");
}

function agentCard(a, count, onOpen, animate = true) {
  const st = agentState(a);
  const act = a.activity || [];
  // a full sweep reads ~200 times more pages than a quick look: on a log scale both stay readable
  const max = Math.log1p(Math.max(1, ...act));
  const p = a.progress;
  const share = sweepShare(p);
  const bar = h("div", { class: `agent__bar${p && share == null ? " indeterminate" : ""}`, "aria-hidden": "true" }, h("i"));
  if (share != null) {
    const width = `${share * 100}%`;
    if (animate) requestAnimationFrame(() => { bar.firstChild.style.width = width; });
    else bar.firstChild.style.width = width;
  }
  return h("button", { class: "card agent", type: "button", dataset: { state: a.state, site: a.site }, onclick: () => onOpen(a.site), "aria-label": `${a.label}: ${st.text}` },
    h("div", { class: "agent__top" },
      h("span", { class: "agent__mono", "aria-hidden": "true" }, a.monogram),
      h("div", { class: "stack grow gap-6" },
        h("span", { class: "agent__name" }, a.label),
        h("span", { class: "agent__state" }, h("span", { class: st.dot }), st.text)),
      h("div", { class: "agent__count" }, h("b", null, fmt.n(count)), h("span", null, count === 1 ? "listing" : "listings"), sweepTag(a))),
    h("div", { class: "agent__spark", "aria-hidden": "true", title: "Listings read every 15 minutes, over the last 6 hours. A tall bar is a full sweep finishing." }, act.map((v, i) => h("i", { style: { height: v ? `${Math.max(10, (Math.log1p(v) / max) * 100)}%` : "0", animationDelay: `${i * 18}ms` } }))),
    // a timeline, not a timestamp: 6 hours ago on the left, now on the right
    h("div", { class: "agent__cap", "aria-hidden": "true" }, h("span", null, "6 h ago"), h("span", null, "Listings read"), h("span", null, "now")),
    a.state === "away" && a.office?.why === "key" ? h("div", { class: "agent__note" }, "Click to add your GitHub key.") : null,
    a.blocked || a.needs_fix ? h("div", { class: "agent__note" }, a.blocked ? "Asks for a human on this computer, so it is not read live." : "A page changed shape. Nothing wrong was saved.") : null,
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
    value = x.new_value ? fmt.aed(x.new_value) : "Price on request";
  } else if (x.kind === "price" && x.new_value == null) {
    chip = h("span", { class: "chip" }, "Price removed");
    value = x.old_value ? `was ${fmt.aed(x.old_value)}` : "";
  } else if (x.kind === "price" && x.old_value == null) {
    chip = h("span", { class: "chip chip--new" }, "Price added");
    value = fmt.aed(x.new_value);
  } else if (x.kind === "price") {
    const down = x.new_value != null && x.old_value != null && x.new_value < x.old_value;
    chip = h("span", { class: down ? "chip chip--brand" : "chip" }, icon(down ? "trendDown" : "trendUp", 13), down ? "Price cut" : "Price up");
    value = fmt.aed(x.new_value);
  } else if (x.kind === "gone") {
    chip = h("span", { class: "chip chip--bad" }, "Gone");
    value = x.old_value ? `was ${fmt.aed(x.old_value)}` : "";
  } else if (x.kind === "back") {
    chip = h("span", { class: "chip chip--brand" }, "Back");
    value = x.new_value ? fmt.aed(x.new_value) : "";
  } else {
    value = x.price ? fmt.aed(x.price) : "Price on request";
  }
  return h("a", { class: "ticker__item", href: `#/plate/${encodeURIComponent(x.plate_key)}` },
    plate(x, "xs", { link: false }), chip,
    h("span", { class: "ticker__price" }, value),
    h("span", { class: "ticker__site" }, siteLabel(x.site)));
}

// The office PC's checks are not coming through: say why, and what to do about it
function officeNote(a, ctx, site) {
  const from = a.data_at ? ` The listings shown are from ${fmt.datetime(a.data_at)}.` : "";
  if (a.office.why !== "key") return h("div", { class: "note note--warn" }, `The office PC has not sent anything for a while. Is it on and online?${from}`);
  const says = h("small", null, "On GitHub pick: Only select repositories → NumberPlate, then Generate token. Read-only; it stays on this computer.");
  const input = h("input", { type: "password", autocomplete: "off", spellcheck: "false", placeholder: "github_pat_…", "aria-label": "GitHub key" });
  const save = async (e) => {
    e.preventDefault();
    if (!input.value.trim()) return;
    says.textContent = "Checking…";
    const r = await ctx.api.relayKey(input.value.trim()).catch(() => null);
    if (r?.ok) {
      says.textContent = "Connected.";
      setTimeout(async () => { await ctx.refreshSummary(); agentDrawer(ctx, site); }, 2500);
    } else says.textContent = r?.why === "offline" ? "No connection to GitHub. Try again." : r?.why === "nothing" ? "The key works, but the office PC has not sent anything yet." : "GitHub does not accept this key for the project.";
  };
  return h("form", { class: "field", onsubmit: save },
    h("div", { class: "note note--warn" }, `The project on GitHub is private, so this computer needs a key to it.${from}`),
    h("span", { class: "label" }, "GitHub key"), input, says,
    h("div", { class: "row gap-8" }, h("button", { class: "btn btn--primary", type: "submit" }, "Connect"),
      h("a", { class: "btn", target: "_blank", rel: "noopener noreferrer", href: "https://github.com/settings/personal-access-tokens/new?name=PlateWatch+Mac&description=Read+the+live+xplate+file&expires_in=30&contents=read" }, "Get a key")));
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
    ["Status", a.state === "idle" ? "Live" : a.state === "sweep" && !a.looking ? "Live · full sweep running" : st.text],
    ["Last check for new listings", a.looking || a.state === "quick" ? "Running now" : a.last_quick || a.data_at ? fmt.ago(a.last_quick || a.data_at) : "Not yet"],
    ["Next check", a.looking || a.state === "quick" ? "Running now" : a.blocked || a.state === "away" ? "—" : a.enabled ? fmt.until(a.next_quick) : "Off"],
    ["Last full sweep", a.mode === "sweep" ? "Running now" : a.last_sweep ? fmt.ago(a.last_sweep) : "Not yet"],
    ["Next full sweep", a.mode === "sweep" ? "Running now" : a.blocked || a.state === "away" ? "—" : a.enabled ? fmt.until(a.next_sweep) : "Off"],
    ...(a.office ? [] : [["Pages read since start", `${fmt.n(a.requests)} · ${a.megabytes} MB`]]),
  ];
  // the two rhythms in one sentence, so the panel explains itself
  const via = Boolean(a.office);
  const how = via
    ? `This site asks a Mac for a human check, so the office PC reads it instead: every ${a.quick_minutes} min, passed on to this computer within seconds.`
    : a.blocked ? "Not read live on this computer." : a.enabled
    ? `Checks the newest listings every ${a.quick_minutes} min. Every ${a.sweep_hours} h it also reads every page, to catch price changes and plates taken down.`
    : "Turned off in Settings.";
  const paused = a.state === "paused";
  const home = safeUrl(a.home);
  const body = h("div", { class: "stack gap-16" },
    h("div", { class: "row gap-12" }, h("span", { class: "agent__mono" }, a.monogram),
      h("div", { class: "stack" }, h("b", null, a.label), home ? h("a", { class: "muted", href: home, target: "_blank", rel: "noopener noreferrer" }, "Open the site") : null)),
    h("p", { class: "hint", style: { margin: 0, fontSize: "13px" } }, how),
    via && a.state === "away" ? officeNote(a, ctx, site) : null,
    a.blocked ? h("div", { class: "note note--warn" }, `This site asked for a human check on this computer, so the agent stopped. It does not get around such checks.${a.data_at ? ` The listings shown are from ${fmt.datetime(a.data_at)}.` : ""}`) : null,
    a.needs_fix ? h("div", { class: "note note--warn" }, `Needs a fix: ${a.needs_fix}`) : null,
    a.last_error && !a.blocked && !a.needs_fix && !via ? h("div", { class: "note" }, `Last hiccup: ${a.last_error}`) : null,
    h("div", { class: "group" }, rows.map(([k, v]) => h("div", { class: "row gap-12", style: { justifyContent: "space-between" } }, h("span", { class: "muted" }, k), h("b", null, v)))),
    via ? h("div", { class: "row gap-8 wrap" }, h("button", { class: "btn btn--primary", type: "button", onclick: () => act("quick") }, icon("refresh", 16), "Check now"))
      : a.blocked ? h("div", { class: "row gap-8 wrap" }, h("button", { class: "btn", type: "button", onclick: () => act("retry") }, "Try again")) : h("div", { class: "row gap-8 wrap" },
      h("button", { class: "btn btn--primary", type: "button", onclick: () => act("quick") }, icon("refresh", 16), "Check now"),
      h("button", { class: "btn", type: "button", onclick: () => act("sweep") }, icon("sweep", 16), "Full sweep"),
      h("button", { class: "btn", type: "button", onclick: () => act(paused ? "resume" : "pause") }, icon(paused ? "play" : "pause", 16), paused ? "Resume" : "Pause"),
      a.needs_fix ? h("button", { class: "btn", type: "button", onclick: () => act("retry") }, "Try again") : null));
  openDrawer(a.label, body);
}

export async function render(root, route, ctx) {
  const { store, api } = ctx;
  const subs = [];

  const badgeText = h("span", null, "Starting agents");
  const badge = h("span", { class: "live-badge" }, h("span", { class: "dot dot--pulse" }), badgeText);
  const updated = h("span", null, "");
  const tile = (label, href, tip, hero = false) => {
    const value = h("span", { class: "stat__value" }, "0");
    const el = h("a", { class: `stat${hero ? " stat--hero" : ""}`, href, title: tip }, value, h("span", { class: "stat__label" }, label, icon("arrowRight", 14)));
    return { el, value };
  };
  // each tile opens the Sheet view that lists exactly the plates it counts; "today" is the last 24 hours
  const tFor = tile("plates for sale", "#/sheet", "Different plates for sale right now. A plate listed on two websites counts once.", true);
  const tNew = tile("new today", "#/sheet?new=1", "Plates listed for the first time in the last 24 hours");
  const tGone = tile("gone today", "#/sheet?status=gone&sort=gone&days=1", "Plates taken off every website in the last 24 hours");
  const tMoves = tile("price changes today", "#/sheet?moved=1&status=all&sort=changed&days=1", "Plates whose asking price changed in the last 24 hours");
  const listingsText = h("span", null, "Five websites");
  const hero = h("section", { class: "hero" },
    h("div", { class: "stack gap-16" }, badge,
      h("h1", { class: "hero__title" }, "Abu Dhabi plates,", h("br"), "live."),
      h("div", { class: "hero__sub" }, icon("shield", 16), listingsText, h("span", { "aria-hidden": "true" }, "·"), updated)),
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
    // why the site cards add up to more than "plates for sale": many plates are on two websites
    listingsText.textContent = s.listings ? `${fmt.n(s.listings)} listings on five websites` : "Five websites";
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
    // where the strip has scrolled to, so a refresh carries on from there instead of jumping back
    let offset = 0;
    try { offset = -new DOMMatrixReadOnly(getComputedStyle(tickerTrack).transform).m41 || 0; } catch { /* "none" */ }
    clear(tickerTrack);
    if (items.length < 6) { ticker.hidden = true; return; }
    ticker.hidden = false;
    tickerTrack.append(...items.map(tickerItem));
    const dup = items.map(tickerItem);
    dup.forEach((n) => { n.setAttribute("aria-hidden", "true"); n.setAttribute("tabindex", "-1"); });
    tickerTrack.append(...dup);
    // one loop is half the track (the second copy makes it seamless): time it for a steady, slow speed
    requestAnimationFrame(() => {
      const loop = tickerTrack.scrollWidth / 2;
      if (loop <= 0) return;
      tickerTrack.style.setProperty("--ticker-dur", `${(loop / TICKER_SPEED).toFixed(1)}s`);
      tickerTrack.style.animationDelay = `${-((offset % loop) / TICKER_SPEED).toFixed(2)}s`;
    });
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
        t.gained_today ? h("span", { class: "gain" }, icon("trendUp", 12), `+${fmt.views(t.gained_today)} today`) : h("span", null, t.price ? fmt.aed(t.price) : "Price on request")))));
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
