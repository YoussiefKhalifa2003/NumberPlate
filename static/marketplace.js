/* Marketplace: Abu Dhabi plates listed for sale on public websites, live from the PlateWatch feed.

   The desk server reads PlateWatch and passes the rows on. Everyone sees "Marketplace"; the server adds which
   website a listing came from only for admins, and the "Sources" switch here only shows or hides what it sent.
   Asking prices are what sellers ask, not sale prices. */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const t = (k, v) => I18n.t(k, v);
  const CATEGORIES = [...Array.from({ length: 23 }, (_, i) => i + 1), 50];
  const FEED_MAX = 30;
  const SRC_KEY = "plate-mk-sources";

  const st = {
    view: "forsale",
    offset: 0,
    limit: 40,
    total: 0,
    seq: 0,
    es: null,
    admin: false,
    showSrc: false,
    fresh: 0,
    at: null,
    busy: false,
    down: false,
    bound: false,
    ticker: null,
    feed: [],
    summaryTimer: null,
    tableTimer: null,
    tick: 0,
  };

  const calm = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const num = (n) => Number(n || 0).toLocaleString("en-AE");
  const money = (v) => (typeof App !== "undefined" && App.aed ? App.aed(v) : `AED ${num(v)}`);

  function ago(iso) {
    const ts = Date.parse(iso || "");
    if (!ts) return "";
    const s = Math.max(0, (Date.now() - ts) / 1000);
    if (s < 60) return t("mk_ago_now");
    if (s < 3600) return t("mk_ago_min", { n: Math.floor(s / 60) });
    if (s < 86400) return t("mk_ago_h", { n: Math.floor(s / 3600) });
    return t("mk_ago_d", { n: Math.floor(s / 86400) });
  }

  // "50,000", "50k", "1.5m" -> a number of dirhams
  function readMoney(raw) {
    const s = String(raw || "").trim().toLowerCase().replace(/[, ]/g, "");
    const m = s.match(/^(\d+(?:\.\d+)?)([km])?$/);
    if (!m) return null;
    const v = parseFloat(m[1]) * (m[2] === "k" ? 1e3 : m[2] === "m" ? 1e6 : 1);
    return Number.isFinite(v) && v > 0 ? Math.round(v) : null;
  }

  async function jget(url) {
    const r = await fetch(url, { headers: { Accept: "application/json" } });
    if (!r.ok) throw new Error(String(r.status));
    return r.json();
  }

  function face(r, size) {
    if (typeof window.plateFace !== "function") return esc(r.number);
    const html = window.plateFace({ plate_number: r.number, plate_type: r.plate_type, category_id: r.category_id }, size);
    return html;
  }

  function catText(r) {
    return r.plate_type === "private" ? I18n.categoryTitle(r.category_id) : I18n.kind(r.plate_type);
  }

  /* ---------------------------------------------------------------- state of the feed */

  function setLive() {
    const live = $("mk-live");
    const text = $("mk-live-text");
    if (!live || !text) return;
    live.classList.toggle("is-down", st.down);
    live.classList.toggle("is-busy", !st.down && st.busy);
    if (st.down) text.textContent = t("mk_offline");
    else if (st.busy) text.textContent = t("mk_fetching");
    else text.textContent = st.at ? t("mk_updated", { when: ago(st.at) }) : t("mk_live");
  }

  function setDown(down) {
    st.down = down;
    const box = $("mk-down");
    const table = $("mk-table");
    if (box) box.hidden = !down;
    if (table) table.hidden = down;
    const panel = $("panel-marketplace");
    if (panel) panel.classList.toggle("is-down", down);
    if (down) ["forsale", "new", "changes", "gone"].forEach((k) => ($("mk-n-" + k).textContent = "—"));
    setLive();
  }

  /* ---------------------------------------------------------------- the price model
     The marketplace model retrains itself when listings change; the chip says when it last learnt, and from how many. */

  function sinceText(iso) {
    const min = Math.round((Date.now() - Date.parse(String(iso || ""))) / 60000);
    if (!Number.isFinite(min)) return "";
    if (min < 1) return t("ago_now");
    if (min < 60) return t("ago_min", { n: min });
    const h = Math.round(min / 60);
    return h < 48 ? t("ago_h", { n: h }) : t("ago_d", { n: Math.round(h / 24) });
  }

  function paintModel() {
    const chip = $("mk-model");
    const m = st.model;
    if (!chip) return;
    chip.hidden = !m;
    if (!m) return;
    $("mk-model-text").textContent = t("mk_model", { ago: sinceText(m.trained_at) });
    const within = m.accuracy && m.accuracy.overall ? Math.round(m.accuracy.overall.within_25 * 100) : null;
    chip.title = t("mk_model_tip", { n: num(m.n_train), pct: within == null ? "—" : String(within) });
  }

  async function loadModel() {
    try {
      const s = await jget("/api/market/model");
      st.model = s && s.model ? s.model : null;
    } catch (e) {
      st.model = null;
    }
    paintModel();
  }

  /* ---------------------------------------------------------------- numbers */

  async function loadSummary() {
    let s;
    try {
      s = await jget("/api/market/summary");
    } catch (e) {
      s = { up: false };
    }
    if (!s.up) {
      setDown(true);
      return;
    }
    if (st.down) setDown(false);
    setCount("mk-n-forsale", s.for_sale);
    setCount("mk-n-new", s.new_today);
    setCount("mk-n-changes", s.changes_today);
    setCount("mk-n-gone", s.gone_today);
    st.at = s.at || st.at;
    setLive();
  }

  /** A figure that changes counts to its new value and its tile glows once, so a move is seen, not hunted for. */
  function setCount(id, value) {
    const el = $(id);
    if (!el) return;
    const to = Number(value || 0);
    const from = Number(el.dataset.v);
    el.dataset.v = String(to);
    if (!Number.isFinite(from) || from === to || el.textContent === "—" || calm()) {
      el.textContent = num(to);
      return;
    }
    const tile = el.closest(".mk-stat");
    if (tile) {
      tile.classList.remove("is-bump", "is-rise", "is-fall");
      void tile.offsetWidth; // restart the glow when two moves come close together
      tile.classList.add("is-bump", to > from ? "is-rise" : "is-fall");
      clearTimeout(tile._bump);
      tile._bump = setTimeout(() => tile.classList.remove("is-bump", "is-rise", "is-fall"), 1800);
    }
    const t0 = performance.now();
    const step = (now) => {
      const k = Math.min(1, (now - t0) / 800);
      const e = 1 - Math.pow(1 - k, 3);
      el.textContent = num(Math.round(from + (to - from) * e));
      if (k < 1 && el.dataset.v === String(to)) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  function summarySoon() {
    clearTimeout(st.summaryTimer);
    st.summaryTimer = setTimeout(loadSummary, 1500);
  }

  async function loadStatus() {
    try {
      const s = await jget("/api/market/status");
      if (!s.up) return;
      st.admin = Array.isArray(s.sources);
      st.busy = !!s.fetching;
      const wrap = $("mk-src-wrap");
      if (wrap) wrap.hidden = !st.admin;
      paintSources();
      setLive();
    } catch (e) {
      /* the summary call reports the feed being down */
    }
  }

  /* ---------------------------------------------------------------- the table */

  function query() {
    const p = new URLSearchParams({ view: st.view, offset: String(st.offset), limit: String(st.limit) });
    const kind = $("mk-type").value;
    if (kind && kind !== "all") p.set("plate_type", kind);
    if (kind === "private" || kind === "all") {
      if ($("mk-category").value) p.set("category_id", $("mk-category").value);
    }
    if ($("mk-digits").value) p.set("digits", $("mk-digits").value);
    if ($("mk-pattern").value) p.set("pattern", $("mk-pattern").value);
    const q = $("mk-q").value.replace(/\D/g, "");
    if (q) p.set("q", q);
    const lo = readMoney($("mk-min").value);
    const hi = readMoney($("mk-max").value);
    if (lo) p.set("min_price", String(lo));
    if (hi) p.set("max_price", String(hi));
    if (st.view === "forsale") p.set("sort", $("mk-sort").value);
    return p;
  }

  // Only an admin's answers carry sources (the server takes them out for everyone else), so they are drawn as
  // they come; the Sources switch shows or hides them.
  function sourceChips(r) {
    if (!(r.sources || []).length) return "";
    return r.sources
      .map((s) => `<button type="button" class="mk-src" data-site="${esc(s.site)}" title="${esc(t("mk_open_listing"))}">${esc(s.label)}</button>`)
      .join("");
  }

  function askCell(r) {
    if (!r.price) return `<span class="mk-req">${t("mk_on_request")}</span>`;
    // Each piece stays whole and the cell wraps between them, so a range and a badge never run into the next column.
    let html = `<span class="mk-from">${money(r.price)}</span>`;
    if (r.price_max && r.price_max !== r.price) html += `<span class="mk-to">– ${money(r.price_max)}</span>`;
    if (r.price_changes > 0 && r.first_price && r.first_price !== r.price) {
      const down = r.price < r.first_price;
      const pct = Math.round((Math.abs(r.price - r.first_price) / r.first_price) * 100);
      if (pct > 0) html += `<span class="mk-move ${down ? "is-down" : "is-up"}" title="${esc(t("mk_was", { price: money(r.first_price) }))}"><i aria-hidden="true">${down ? "▼" : "▲"}</i> ${pct}%</span>`;
    }
    return `<div class="mk-ask-box">${html}</div>`;
  }

  function listedCell(r) {
    if (r.gone) return `<span class="mk-gone">${t("mk_ev_gone")}</span>`;
    const n = r.days_listed;
    const age = n == null ? "—" : n < 1 ? t("mk_today") : t("mk_days", { n });
    return (r.is_new ? `<span class="mk-badge">${t("mk_badge_new")}</span>` : "") + `<span class="mk-age">${age}</span>`;
  }

  // 167,800 views reads as 167.8K so the column stays narrow; the full count is on hover.
  const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
  function viewsCell(v) {
    if (v == null) return "—";
    return Number(v) >= 10000 ? `<span title="${num(v)}">${compact.format(Number(v))}</span>` : num(v);
  }

  function rowSig(r) {
    return [r.price, r.price_max, r.views, r.days_listed, r.is_new ? 1 : 0, r.gone ? 1 : 0, r.price_changes, (r.sources || []).map((x) => x.site).join(",")].join("|");
  }

  function rowHtml(r) {
    return `<tr data-n="${esc(r.number)}" data-t="${esc(r.plate_type)}" data-c="${r.category_id ?? ""}" data-key="${esc(r.plate_key)}" data-sig="${esc(rowSig(r))}">
      <td>${face(r)}</td>
      <td class="mk-cat">${esc(catText(r))}</td>
      <td class="mk-ask">${askCell(r)}</td>
      <td class="mk-listed">${listedCell(r)}</td>
      <td class="mk-col-views">${viewsCell(r.views)}</td>
      <td class="mk-col-src">${sourceChips(r)}</td>
    </tr>`;
  }

  function rowNode(r, cls) {
    const box = document.createElement("tbody");
    box.innerHTML = rowHtml(r);
    const tr = box.firstElementChild;
    if (cls) tr.classList.add(cls);
    return tr;
  }

  /** The page re-read after a market event, patched in place: a new plate slides in, a re-priced one glows, one
      that went fades out. Rows that did not change are left alone, so the reader's place holds. */
  function patchTable(rows) {
    const tb = document.querySelector("#mk-table tbody");
    if (!rows.length) {
      tb.innerHTML = `<tr class="empty"><td colspan="6">${t("mk_empty")}</td></tr>`;
      return;
    }
    tb.querySelectorAll("tr.empty").forEach((x) => x.remove());
    const old = new Map([...tb.querySelectorAll("tr[data-key]:not(.is-leave)")].map((tr) => [tr.dataset.key, tr]));
    const animate = !calm() && old.size > 0;
    const keep = new Set();
    let prev = null;
    rows.forEach((r) => {
      let tr = old.get(r.plate_key);
      if (tr && tr.dataset.sig !== rowSig(r)) {
        const next = rowNode(r, animate ? "is-flash" : "");
        tr.replaceWith(next);
        tr = next;
      } else if (!tr) {
        tr = rowNode(r, animate ? "is-enter" : "");
      }
      keep.add(r.plate_key);
      const want = prev ? prev.nextElementSibling : tb.firstElementChild;
      if (tr !== want) tb.insertBefore(tr, want);
      prev = tr;
    });
    old.forEach((tr, key) => {
      if (keep.has(key)) return;
      if (!animate) return tr.remove();
      tr.classList.add("is-leave");
      setTimeout(() => tr.remove(), 500);
    });
    setTimeout(() => tb.querySelectorAll("tr.is-enter, tr.is-flash").forEach((tr) => tr.classList.remove("is-enter", "is-flash")), 2200);
  }

  function tableSoon() {
    clearTimeout(st.tableTimer);
    st.tableTimer = setTimeout(() => loadTable({ live: true }), 1200);
  }

  async function loadTable(opts = {}) {
    const live = Boolean(opts.live);
    const seq = ++st.seq;
    let data;
    try {
      data = await jget("/api/market/listings?" + query().toString());
    } catch (e) {
      data = { up: false, rows: [], total: 0 };
    }
    if (seq !== st.seq) return;
    if (!data.up) {
      setDown(true);
      return;
    }
    if (st.down) setDown(false);
    st.total = data.total || 0;
    st.fresh = 0;
    paintFresh();
    const tb = document.querySelector("#mk-table tbody");
    if (live) patchTable(data.rows);
    else tb.innerHTML = data.rows.length ? data.rows.map(rowHtml).join("") : `<tr class="empty"><td colspan="6">${t("mk_empty")}</td></tr>`;
    const from = st.total ? st.offset + 1 : 0;
    const to = Math.min(st.offset + st.limit, st.total);
    // the range is kept left-to-right inside an Arabic sentence, so "1–40" never reads "40–1"
    $("mk-page").textContent = t("mk_page", { range: `⁦${num(from)}–${num(to)}⁩`, total: num(st.total) });
    $("mk-prev").disabled = st.offset <= 0;
    $("mk-next").disabled = st.offset + st.limit >= st.total;
  }

  function paintSources() {
    const on = st.admin && st.showSrc;
    const panel = $("panel-marketplace");
    if (panel) panel.classList.toggle("show-src", on);
    const box = $("mk-sources");
    if (box) box.checked = on;
  }

  async function openListing(key, site) {
    try {
      const p = await jget("/api/market/plate/" + encodeURIComponent(key).replace(/%3A/gi, ":"));
      const hit = (p.listings || []).find((l) => l.source && l.source.site === site && l.url && l.status === "active") ||
        (p.listings || []).find((l) => l.source && l.source.site === site && l.url);
      if (hit && /^https?:\/\//i.test(hit.url)) window.open(hit.url, "_blank", "noopener,noreferrer");
    } catch (e) {
      /* the listing is gone or the feed is down: nothing to open */
    }
  }

  /* ---------------------------------------------------------------- just in */

  function feedLabel(r) {
    if (r.kind === "new") return { cls: "is-new", text: t("mk_ev_new") };
    if (r.kind === "back") return { cls: "is-back", text: t("mk_ev_back") };
    if (r.kind === "gone") return { cls: "is-gone", text: t("mk_ev_gone") };
    if (r.kind === "price") {
      if (r.price == null) return { cls: "is-hidden", text: t("mk_ev_price_hidden") };
      const down = r.old_price != null && r.price < r.old_price;
      return { cls: down ? "is-cut" : "is-up", text: t(down ? "mk_ev_price_down" : "mk_ev_price_up") };
    }
    return { cls: "", text: "" };
  }

  function feedItem(r, fresh) {
    const lab = feedLabel(r);
    const when = r.ts || r.fresh_at || r.first_seen;
    const price = r.price ? money(r.price) : t("mk_on_request");
    const was = r.kind === "price" && r.old_price ? `<s>${money(r.old_price)}</s>` : "";
    const src = (r.sources || []).length ? `<em class="mk-item-src">${esc(r.sources.map((s) => s.label).join(", "))}</em>` : "";
    return `<li class="mk-item ${lab.cls}${fresh ? " is-enter" : ""}" data-n="${esc(r.number)}" data-t="${esc(r.plate_type)}" data-c="${r.category_id ?? ""}">
      <div class="mk-item-plate">${face(r, "nano")}</div>
      <div class="mk-item-body">
        <p class="mk-item-top"><span class="mk-chip">${esc(lab.text)}</span><time data-ts="${esc(when || "")}">${esc(ago(when))}</time></p>
        <p class="mk-item-price">${was}<b>${price}</b></p>
        ${src}
      </div>
    </li>`;
  }

  function paintFeed() {
    const box = $("mk-feed");
    if (!box) return;
    box.innerHTML = st.feed.length ? st.feed.map((r, i) => feedItem(r, r._fresh && i === 0)).join("") : `<li class="mk-feed-empty">${t("mk_feed_empty")}</li>`;
    st.feed.forEach((r) => delete r._fresh);
  }

  async function loadFeed() {
    try {
      const f = await jget("/api/market/feed?limit=" + FEED_MAX);
      if (!f.up) return;
      st.feed = f.rows || [];
      paintFeed();
    } catch (e) {
      /* the summary call reports the feed being down */
    }
  }

  function paintFresh() {
    const pill = $("mk-fresh");
    if (!pill) return;
    pill.hidden = !st.fresh;
    pill.textContent = st.fresh ? t("mk_fresh", { n: num(st.fresh) }) : "";
  }

  function onMarket(kind, data) {
    data.kind = kind;
    data.ts = data.ts || new Date().toISOString();
    data._fresh = true;
    st.feed = [data, ...st.feed.filter((r) => !(r.plate_key === data.plate_key && r.kind === kind))].slice(0, FEED_MAX);
    paintFeed();
    st.at = data.ts;
    summarySoon();
    tableSoon(); // the page re-reads itself and moves in place: nothing to press, nothing to refresh
  }

  /* ---------------------------------------------------------------- live */

  function connect() {
    if (st.es || typeof EventSource === "undefined") return;
    const es = new EventSource("/api/market/stream");
    st.es = es;
    es.addEventListener("up", () => {
      if (st.down) {
        loadSummary();
        loadTable();
        loadFeed();
      }
    });
    es.addEventListener("down", () => {
      st.busy = false;
      loadSummary();
    });
    ["new", "price", "back", "gone"].forEach((kind) =>
      es.addEventListener(kind, (ev) => {
        try {
          onMarket(kind, JSON.parse(ev.data));
        } catch (e) {
          /* a malformed event is skipped */
        }
      }),
    );
    es.addEventListener("activity", (ev) => {
      try {
        const a = JSON.parse(ev.data);
        st.busy = !!a.busy;
        setLive();
      } catch (e) {
        /* skipped */
      }
    });
  }

  function stop() {
    if (st.es) {
      st.es.close();
      st.es = null;
    }
    clearInterval(st.ticker);
    st.ticker = null;
  }

  /* ---------------------------------------------------------------- controls */

  function fillCategories() {
    const sel = $("mk-category");
    if (!sel) return;
    const keep = sel.value;
    sel.innerHTML = `<option value="">${t("any")}</option>` + CATEGORIES.map((c) => `<option value="${c}">${esc(I18n.categoryTitle(c))}</option>`).join("");
    sel.value = keep;
  }

  function syncCategory() {
    const kind = $("mk-type").value;
    const wrap = $("mk-category-wrap");
    if (wrap) wrap.hidden = kind === "classic" || kind === "motorcycle";
  }

  function setView(view) {
    st.view = view;
    st.offset = 0;
    document.querySelectorAll("#mk-stats .mk-stat").forEach((b) => {
      const on = b.dataset.view === view;
      b.classList.toggle("is-on", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
    const sort = $("mk-sort");
    if (sort) sort.closest("label").hidden = view !== "forsale";
    loadTable();
  }

  function bind() {
    if (st.bound) return;
    st.bound = true;
    try {
      st.showSrc = localStorage.getItem(SRC_KEY) === "1";
    } catch (e) {
      st.showSrc = false;
    }
    document.querySelectorAll("#mk-stats .mk-stat").forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));
    let typing = null;
    const reload = () => {
      st.offset = 0;
      loadTable();
    };
    ["mk-type", "mk-category", "mk-digits", "mk-pattern", "mk-sort"].forEach((id) =>
      $(id).addEventListener("change", () => {
        if (id === "mk-type") syncCategory();
        reload();
      }),
    );
    ["mk-q", "mk-min", "mk-max"].forEach((id) =>
      $(id).addEventListener("input", () => {
        clearTimeout(typing);
        typing = setTimeout(reload, 350);
      }),
    );
    $("mk-filters").addEventListener("submit", (e) => {
      e.preventDefault();
      reload();
    });
    $("mk-prev").addEventListener("click", () => {
      st.offset = Math.max(0, st.offset - st.limit);
      loadTable();
    });
    $("mk-next").addEventListener("click", () => {
      if (st.offset + st.limit < st.total) {
        st.offset += st.limit;
        loadTable();
      }
    });
    $("mk-fresh").addEventListener("click", () => {
      st.offset = 0;
      loadTable();
    });
    $("mk-sources").addEventListener("change", (e) => {
      st.showSrc = !!e.target.checked;
      try {
        localStorage.setItem(SRC_KEY, st.showSrc ? "1" : "0");
      } catch (err) {
        /* a private window keeps it for this visit only */
      }
      paintSources();
    });
    const estimate = (row) => {
      document.querySelector('[data-tab="value"]').click();
      if (typeof App !== "undefined" && App.valuePlate) App.valuePlate(row.dataset.n, row.dataset.t, row.dataset.c || null);
    };
    document.querySelector("#mk-table tbody").addEventListener("click", (e) => {
      const chip = e.target.closest(".mk-src");
      const tr = e.target.closest("tr[data-key]");
      if (chip && tr) {
        e.stopPropagation();
        openListing(tr.dataset.key, chip.dataset.site);
        return;
      }
      if (tr) estimate(tr);
    });
    $("mk-feed").addEventListener("click", (e) => {
      const li = e.target.closest(".mk-item");
      if (li) estimate(li);
    });
    if (typeof I18n !== "undefined" && I18n.onChange) {
      I18n.onChange(() => {
        fillCategories();
        if (document.querySelector("#panel-marketplace.is-on")) {
          loadTable();
          paintFeed();
          setLive();
        }
      });
    }
  }

  function load() {
    bind();
    fillCategories();
    syncCategory();
    loadStatus();
    loadSummary();
    loadModel();
    loadTable();
    loadFeed();
    connect();
    clearInterval(st.ticker);
    st.modelTick = 0;
    st.ticker = setInterval(() => {
      st.tick += 1;
      setLive();
      if (++st.modelTick % 4 === 0) loadModel();
      else paintModel();
      document.querySelectorAll("#mk-feed time[data-ts]").forEach((el) => (el.textContent = ago(el.dataset.ts)));
      loadSummary(); // the numbers keep up even when no event came through
      if (st.tick % 2 === 0) loadTable({ live: true });
    }, 30000);
  }

  // An admin who starts or stops viewing as another role sees the page that role gets, live stream included.
  window.addEventListener("plate-session-change", () => {
    if (document.querySelector("#panel-marketplace.is-on")) load();
  });

  window.Marketplace = { load, stop };
})();
