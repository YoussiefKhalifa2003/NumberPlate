// One plate: its price on every website, how long it has been listed, its history, and (if the toggle
// is on) where the asking price sits against the desk's estimate.

import { chartCard, stepLine, tableView } from "../charts.js";
import { append, fmt, FAMILIES, h, icon, plate, ratioChip, safeUrl, siteLabel, viewsWhere } from "../ui.js";

const TYPE = { private: "Private", classic: "Classic", motorcycle: "Motorcycle" };

function deskRange(ask, d) {
  if (!ask || !d || !d.mid) return null;
  const lo = Math.min(d.low ?? d.mid, ask);
  const hi = Math.max(d.high ?? d.mid, ask);
  const min = lo * 0.85;
  const max = hi * 1.08;
  const pos = (v) => `${((v - min) / (max - min)) * 100}%`;
  const ratio = ask / d.mid;
  const words = ratio >= 1.15 ? `Asking is ${fmt.ratio(ratio)} the desk estimate` : ratio <= 0.87 ? `Asking is below the desk estimate (${fmt.ratio(ratio)})` : "Asking is in line with the desk estimate";
  return h("section", { class: "card kv", style: { marginTop: "16px" } },
    h("div", { class: "row gap-10 wrap", style: { justifyContent: "space-between" } },
      h("span", { class: "kv__label" }, "Against the desk"), ratioChip(ask, d.mid)),
    h("div", { class: "kv__value", style: { fontSize: "20px" } }, words),
    h("div", { class: "range", role: "img", "aria-label": `Desk range ${fmt.aed(d.low)} to ${fmt.aed(d.high)}, estimate ${fmt.aed(d.mid)}, asking ${fmt.aed(ask)}` },
      h("div", { class: "range__track" },
        d.low != null && d.high != null ? h("div", { class: "range__band", style: { left: pos(d.low), width: `calc(${pos(d.high)} - ${pos(d.low)})` } }) : null,
        h("div", { class: "range__mid", style: { left: pos(d.mid) } }),
        h("div", { class: "range__ask", style: { left: pos(ask) } }),
        h("span", { class: "range__lab range__lab--ask", style: { left: pos(ask) } }, `Asking ${fmt.short(ask)}`),
        h("span", { class: "range__lab", style: { left: pos(d.mid) } }, `Desk ${fmt.short(d.mid)}`))),
    h("div", { class: "kv__sub" }, `Desk range ${fmt.aed(d.low)} – ${fmt.aed(d.high)}`));
}

function priceSeries(data) {
  // lowest asking price across the plate's listings, each time something changed
  const changes = [];
  for (const l of data.listings) {
    changes.push({ t: l.first_seen, id: l.id, price: l.first_price ?? l.price, site: l.site });
  }
  for (const e of data.events) {
    if (e.kind === "price") changes.push({ t: e.ts, id: e.listing_id, price: e.new_value, site: e.site });
    if (e.kind === "gone" || e.kind === "delisted") changes.push({ t: e.ts, id: e.listing_id, price: null, gone: true, site: e.site });
    if (e.kind === "back" || e.kind === "listed") changes.push({ t: e.ts, id: e.listing_id, price: e.new_value, site: e.site });
  }
  changes.sort((a, b) => new Date(a.t) - new Date(b.t));
  const current = new Map();
  const pts = [];
  for (const c of changes) {
    if (c.gone) current.delete(c.id);
    else if (c.price != null) current.set(c.id, c.price);
    const vals = [...current.values()].filter((v) => v != null);
    if (!vals.length) continue;
    const low = Math.min(...vals);
    if (!pts.length || pts[pts.length - 1].v !== low) pts.push({ t: c.t, v: low, label: siteLabel(c.site) });
  }
  return pts;
}

// Back goes to wherever the user came from (the Sheet keeps its filters and scroll), else to the Sheet.
function backLink(ctx) {
  const from = ctx.prevRoute;
  const inApp = from === "sheet" || from === "live";
  return h("a", {
    class: "back",
    href: from === "live" ? "#/live" : "#/sheet",
    onclick: (e) => { if (inApp && history.length > 1) { e.preventDefault(); history.back(); } },
  }, icon("chevronLeft", 18), from === "live" ? "Live" : "Sheet");
}

export async function render(root, route, ctx) {
  const key = route.arg;
  let data;
  try {
    data = await ctx.api.plate(key);
  } catch {
    root.append(backLink(ctx),
      h("section", { class: "card empty" }, h("h2", null, "Plate not found"), h("p", null, "It may have been kept out by the Abu Dhabi checks, or not read yet.")));
    return null;
  }
  const active = data.listings.filter((l) => l.status === "active");
  const earlier = data.listings.filter((l) => l.status !== "active");
  const priced = active.filter((l) => l.price != null);
  const ask = priced.length ? Math.min(...priced.map((l) => l.price)) : null;
  const best = priced.find((l) => l.price === ask) || active[0] || data.listings[0];
  const current = active.length ? active : data.listings;
  const views = current.reduce((s, l) => s + (l.views || 0), 0); // same count the Sheet shows
  const viewed = current.filter((l) => l.views != null);
  const activeSites = [...new Set(active.map((l) => l.site))];
  const listedDays = Math.max(...data.listings.map((l) => l.days_listed ?? 0));
  const listedKnown = data.listings.some((l) => l.listed_at);
  const changes = data.listings.reduce((s, l) => s + (l.price_changes || 0), 0);
  const firstSeen = data.listings.map((l) => l.first_seen).sort()[0];
  const gone = active.length === 0;
  const url = safeUrl(best?.url);

  // facts in plain words: no "Other" chip, and the pattern says what it is
  const chips = [
    data.plate_type === "private" ? `Category ${data.category}` : TYPE[data.plate_type],
    `${data.digits} ${data.digits === 1 ? "digit" : "digits"}`,
    FAMILIES[data.family] && data.family !== "other" ? FAMILIES[data.family] : null,
    data.pattern ? `Pattern ${data.pattern}` : null,
  ].filter(Boolean);

  const hero = h("section", { class: "card phero" },
    h("div", { class: "phero__stage" }, plate(data, data.plate_type === "motorcycle" ? "lg" : "xl", { link: false })),
    h("div", { class: "phero__info" },
      h("div", { class: "row gap-8 wrap" }, chips.map((c, i) => h("span", { class: i === 0 ? "chip chip--brand" : "chip" }, c)),
        gone ? h("span", { class: "chip chip--bad" }, "Gone") : h("span", { class: "chip chip--new" }, "For sale")),
      h("div", { class: "stack gap-6" },
        h("span", { class: "eyebrow" }, gone ? "Last asking" : active.length > 1 ? "Lowest asking" : "Asking"),
        h("span", { class: "phero__price" }, ask ? fmt.aed(ask) : gone && data.listings[0].price ? fmt.aed(data.listings[0].price) : "Price on request"),
        h("span", { class: "muted", style: { fontWeight: 650 } }, gone ? "No longer listed" : `on ${activeSites.map(siteLabel).join(", ")}`)),
      url ? h("a", { class: "btn btn--primary", style: { alignSelf: "flex-start" }, href: url, target: "_blank", rel: "noopener noreferrer" }, "Open listing", icon("external", 15)) : null));

  // only facts the websites actually gave: no "—" cards
  const kv = (label, value, sub) => h("div", { class: "card kv" }, h("span", { class: "kv__label" }, label), h("span", { class: "kv__value" }, value), sub ? h("span", { class: "kv__sub" }, sub) : null);
  const facts = h("div", { class: "kv-grid" },
    listedKnown ? kv("On the market", fmt.days(listedDays), `listed ${fmt.date(data.listings.map((l) => l.listed_at).filter(Boolean).sort()[0])}`) : null,
    kv("Price changes", fmt.n(changes), changes ? "since PlateWatch first saw it" : "none so far"),
    views ? kv("Views", fmt.views(views), `${viewed.length > 1 ? "across its listings on" : "on"} ${viewsWhere(viewed.map((l) => l.site))}`) : null,
    kv("First seen", fmt.date(firstSeen), fmt.ago(firstSeen)));

  const deskOn = ctx.deskOn();
  const deskBox = deskOn ? (data.desk && data.desk.mid ? deskRange(ask, data.desk) : h("div", { class: "note", style: { marginTop: "16px" } }, data.desk?.error ? `The desk could not estimate this plate: ${data.desk.error}` : "The desk estimate for this plate is on its way.")) : null;

  // charts only when there is history to draw; a flat line says nothing the price above doesn't
  const pts = priceSeries(data);
  const priceCard = pts.length >= 2 ? chartCard({
    title: "Asking price over time",
    sub: "Lowest asking price across websites",
    draw: (el) => stepLine(el, pts, { toNow: !gone, format: fmt.aed, endLabel: fmt.short, aria: "Asking price over time" }),
    table: () => tableView([{ label: "When", key: "t", fmt: (v) => fmt.datetime(v) }, { label: "Lowest asking", key: "v", r: true, fmt: fmt.n }], pts),
  }) : null;
  // views belong to one listing (a re-post starts again from zero), so chart the most-viewed current listing
  const watched = [...viewed].sort((a, b) => b.views - a.views)[0];
  const viewPts = watched ? data.views.filter((v) => v.listing_id === watched.id).map((v) => ({ t: v.ts, v: v.views })) : [];
  const viewsCard = viewPts.length >= 2 ? chartCard({
    title: "Views over time",
    sub: viewed.length > 1 ? `Its most-viewed listing, on ${siteLabel(watched.site)}` : `On ${siteLabel(watched.site)}`,
    draw: (el) => stepLine(el, viewPts, { format: (v) => `${fmt.views(v)} views`, endLabel: fmt.views, aria: "Views over time" }),
    table: () => tableView([{ label: "When", key: "t", fmt: (v) => fmt.datetime(v) }, { label: "Views", key: "v", r: true, fmt: fmt.n }], viewPts),
  }) : null;

  const listingRow = (l) => h("tr", { class: l.status === "active" ? null : "is-earlier" },
    h("td", null, h("b", null, l.site_label)),
    h("td", { class: "r money" }, l.price ? fmt.n(l.price) : h("span", { class: "soft" }, "Price on request")),
    h("td", { class: "soft" }, l.listed_at ? fmt.date(l.listed_at) : fmt.date(l.first_seen)),
    h("td", { class: "soft" }, fmt.ago(l.last_seen)),
    h("td", null, l.status === "active" ? h("span", { class: "chip chip--new" }, "For sale") : h("span", { class: "chip" }, "Removed")),
    h("td", { class: "r soft num" }, l.views != null ? fmt.views(l.views) : "—"),
    h("td", null, safeUrl(l.url) ? h("a", { class: "btn btn--ghost btn--sm", href: safeUrl(l.url), target: "_blank", rel: "noopener noreferrer" }, "Open", icon("external", 14)) : null));
  // current listings first; earlier ones (re-posts the seller replaced) stay one click away
  const shownFirst = active.length ? active : data.listings;
  const tucked = active.length ? earlier : [];
  const tbody = h("tbody", null, shownFirst.map(listingRow));
  const more = tucked.length ? h("div", { class: "sheet-foot" }, h("button", { class: "linkish", type: "button", onclick: (e) => {
    tbody.append(...tucked.map(listingRow));
    e.currentTarget.parentElement.remove();
  } }, `Show ${tucked.length} earlier ${tucked.length === 1 ? "listing" : "listings"}`)) : null;
  const listTitle = gone ? "Its last listings"
    : activeSites.length > 1 ? `On ${activeSites.length} websites`
    : active.length > 1 ? `${active.length} listings on ${siteLabel(activeSites[0])}` : "The listing";
  const listings = h("section", { class: "card table-card", style: { marginTop: "16px" } },
    h("div", { class: "card-title" }, h("h2", { class: "chart-title" }, listTitle)),
    h("div", { class: "table-scroll" }, h("table", { class: "sheet" },
      h("thead", null, h("tr", null, ["Website", "Asking (AED)", "Listed", "Last seen", "Status", "Views", ""].map((t, i) => h("th", { scope: "col", class: i === 1 || i === 5 ? "r" : null }, t)))),
      tbody)),
    more);

  // the plate's story, not each listing's: first listed, each new website, price changes, gone / back
  const tl = [];
  const firstOnSite = new Map();
  for (const l of [...data.listings].sort((a, b) => new Date(a.listed_at || a.first_seen) - new Date(b.listed_at || b.first_seen))) {
    if (!firstOnSite.has(l.site)) firstOnSite.set(l.site, l);
  }
  [...firstOnSite.values()].forEach((l, i) => tl.push({
    t: l.listed_at || l.first_seen, kind: "new",
    what: i === 0 ? `${l.listed_at ? "Listed" : "First seen"} on ${siteLabel(l.site)}` : `Also on ${siteLabel(l.site)}`,
    val: l.first_price ? fmt.aed(l.first_price) : "",
  }));
  for (const e of data.events) {
    if (e.kind === "price") {
      tl.push({ t: e.ts, kind: "price", what: `${e.new_value != null && e.old_value != null && e.new_value < e.old_value ? "Price cut" : "Price change"} · ${siteLabel(e.site)}`, val: `${fmt.aed(e.old_value)} → ${fmt.aed(e.new_value)}` });
    } else if (e.kind === "gone") {
      tl.push({ t: e.ts, kind: "gone", what: "Gone from every website", val: e.old_value ? `was ${fmt.aed(e.old_value)}` : "" });
    } else if (e.kind === "back") {
      tl.push({ t: e.ts, kind: "back", what: `Back on sale · ${siteLabel(e.site)}`, val: e.new_value ? fmt.aed(e.new_value) : "" });
    }
  }
  tl.sort((a, b) => new Date(a.t) - new Date(b.t));
  // worth showing once something happened: a price change, a second website, gone or back
  const eventful = tl.length > 1;
  tl.push({ t: new Date().toISOString(), kind: "now", what: gone ? "Not listed now" : "Still for sale", val: ask ? fmt.aed(ask) : "" });
  const timeline = eventful ? h("section", { class: "card chart-card", style: { marginTop: "16px" } },
    h("h2", { class: "chart-title" }, "History"),
    h("ol", { class: "timeline" }, tl.slice(-8).map((x) => h("li", { dataset: { kind: x.kind } },
      h("span", { class: "timeline__when" }, x.kind === "now" ? "Today" : fmt.date(x.t)),
      h("span", { class: "timeline__what" }, x.what),
      x.val ? h("span", { class: "timeline__val" }, x.val) : null)))) : null;

  append(root, [
    backLink(ctx),
    hero,
    deskBox,
    facts,
    priceCard || viewsCard ? h("div", { class: "chart-grid" }, priceCard, viewsCard) : null,
    listings,
    timeline]);

  const off = ctx.store.on("deskchange", () => ctx.rerender());
  return () => { off(); priceCard?.dispose(); viewsCard?.dispose(); };
}
