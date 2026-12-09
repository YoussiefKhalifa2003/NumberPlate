/** Plate AI: the desk assistant, in a compact window that floats over the page.
 *
 * Ask something and it either SHOWS it (opens the page, sets the filters, highlights what changed)
 * or DRAWS it (a chart in the answer, with "Show on page"), depending on the question. The server
 * decides which; this file renders the answer and runs page actions on App / PatternPlan.
 */
const Assistant = (() => {
  const CONVO_KEY = "plate-ai-convo2";
  const HIST_KEY = "plate-ai-history2";
  const TOOL_NAMES = new Set();
  const SERIES = { a: "#12a184", b: "#d26f2a" }; // validated pair: light and dark surfaces, CVD-safe
  let open = false;
  let online = true;
  let sending = false;
  let expanded = false;
  let history = [];
  let lastResults = [];
  let lastQuery = null;
  let pendingAskKey = "";
  let announcedTab = "";
  let convo = [];
  let restored = false;
  let modelName = "";

  const t = (k, v) => I18n.t(k, v);
  const $ = (id) => document.getElementById(id);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const reduced = () => !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const isMac = /Mac|iPhone|iPad/.test(navigator.platform || "");
  const SVGNS = "http://www.w3.org/2000/svg";
  // Same mark as the window's header avatar.
  const SPARK_SVG =
    '<svg viewBox="0 0 24 24" focusable="false"><path d="M12 3.2l1.9 5.1 5.1 1.9-5.1 1.9L12 17.2l-1.9-5.1L5 10.2l5.1-1.9z" fill="currentColor"/><path d="M18.6 15.4l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7z" fill="currentColor"/></svg>';

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function svgEl(tag, attrs) {
    const n = document.createElementNS(SVGNS, tag);
    Object.entries(attrs || {}).forEach(([k, v]) => n.setAttribute(k, String(v)));
    return n;
  }

  const ICONS = {
    up: '<path d="M7 9.5V17H4.5a1 1 0 0 1-1-1v-5.5a1 1 0 0 1 1-1zM7 9.5l3-6c1.3 0 2 .9 2 2V8h3.6a1.5 1.5 0 0 1 1.5 1.8l-1.1 5.6A2 2 0 0 1 13 17H7" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>',
    down: '<path d="M7 10.5V3H4.5a1 1 0 0 0-1 1v5.5a1 1 0 0 0 1 1zM7 10.5l3 6c1.3 0 2-.9 2-2V12h3.6a1.5 1.5 0 0 0 1.5-1.8l-1.1-5.6A2 2 0 0 0 13 3H7" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>',
    copy: '<rect x="7" y="7" width="9.5" height="9.5" rx="2" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M13 7V5a1.5 1.5 0 0 0-1.5-1.5h-6A1.5 1.5 0 0 0 4 5v6a1.5 1.5 0 0 0 1.5 1.5H7" fill="none" stroke="currentColor" stroke-width="1.5"/>',
    check: '<path d="M5 10.5l3.2 3.2L15 7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
    arrow: '<path d="M4 10h11M11 6l4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
    book: '<path d="M4 4.5A1.5 1.5 0 0 1 5.5 3H16v12H5.5A1.5 1.5 0 0 0 4 16.5zM4 16.5A1.5 1.5 0 0 0 5.5 18H16v-3" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>',
    table: '<rect x="3" y="4" width="14" height="12" rx="1.5" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M3 8h14M3 12h14M8 4v12" stroke="currentColor" stroke-width="1.3"/>',
    chart: '<path d="M4 16V9M10 16V5M16 16v-4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
    enter: '<path d="M16 4v6a2 2 0 0 1-2 2H5M8 8.5L4.5 12 8 15.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
  };

  function icon(name, cls) {
    const span = el("span", "pai-ico" + (cls ? " " + cls : ""));
    span.setAttribute("aria-hidden", "true");
    span.innerHTML = `<svg viewBox="0 0 20 20" focusable="false">${ICONS[name] || ""}</svg>`;
    return span;
  }

  /* ------------------------------------------------------------------ numbers and names */

  function loc() {
    return I18n.get() === "ar" ? "ar-AE" : "en-AE";
  }

  function num(n) {
    return Number(n || 0).toLocaleString(loc());
  }

  function money(n) {
    return t("money_aed", { n: Number(n || 0).toLocaleString(loc()) });
  }

  function moneyShort(n) {
    const v = Number(n || 0);
    if (Math.abs(v) >= 1e9) return t("ai_money_b", { n: (v / 1e9).toLocaleString(loc(), { maximumFractionDigits: 2 }) });
    if (Math.abs(v) >= 1e6) return t("ai_money_m", { n: (v / 1e6).toLocaleString(loc(), { maximumFractionDigits: v >= 1e7 ? 1 : 2 }) });
    if (Math.abs(v) >= 1e4) return t("ai_money_k", { n: Math.round(v / 1e3).toLocaleString(loc()) });
    return money(v);
  }

  function compact(v) {
    try {
      return new Intl.NumberFormat(loc(), { notation: "compact", maximumFractionDigits: 1 }).format(Number(v || 0));
    } catch (e) {
      return num(v);
    }
  }

  function metricText(metric, v) {
    if (v == null) return "—";
    if (metric === "n") return I18n.saleCount(v);
    return moneyShort(v);
  }

  function tabName(tab) {
    const map = { pattern: "strategy", value: "estimate", book: "sales", available: "unsold" };
    return t("tab_" + (map[tab] || tab));
  }

  function dateText(iso) {
    const s = String(iso || "");
    if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
    const y = Number(s.slice(0, 4));
    const m = Number(s.slice(5, 7));
    const d = Number(s.slice(8, 10));
    return I18n.get() === "ar" ? `${d} ${I18n.monthName(m)} ${y}` : `${d} ${I18n.monthName(m).slice(0, 3)} ${y}`;
  }

  function monthShort(m) {
    const name = I18n.monthName(Number(m));
    return I18n.get() === "ar" ? name : name.slice(0, 3);
  }

  function fileLabel(label) {
    const s = String(label || "");
    if (I18n.get() !== "ar") return s;
    return I18n.tx(s)
      .replace(/Auction (\d+) \((\d+)\)/g, (_, n, y) => t("side_auction", { n, year: y }))
      .replace(/\bElectronic\b/g, I18n.channel("electronic"))
      .replace(/\bLive\b/g, I18n.channel("live"))
      .replace(/All sales/g, t("all_years"));
  }

  function rowName(by, row) {
    const key = String(row.key);
    if (key === "other_tail") return t("ai_other");
    if (by === "pattern") {
      if (key === "other") return t("ai_pat_none");
      if (key === "786") return "786";
      const p = I18n.pattern(key);
      return p && p !== key ? p : key;
    }
    if (by === "kind") return I18n.kind(key);
    if (by === "channel") return I18n.channel(key);
    if (by === "digits") return t("digit_" + key);
    if (by === "category") return key === "na" ? t("ai_cat_na") : t("category_n", { n: key });
    if (by === "month") return I18n.monthName(Number(key));
    return key;
  }

  /* ------------------------------------------------------------------ action labels */

  function sideLabel(s) {
    if (!s) return "";
    const bits = [];
    if (s.auction != null) bits.push(t("ai_side_auction", { n: s.auction, year: s.year }));
    else if (s.year != null) bits.push(String(s.year));
    if (s.channel) bits.push(I18n.channel(s.channel));
    return bits.join(" ");
  }

  function compareLabel(a) {
    return a ? `${sideLabel(a.a)} ${t("ai_vs")} ${sideLabel(a.b)}`.trim() : "";
  }

  function doneLabel(a) {
    const keys = {
      navigate: "ai_did_navigate",
      set_language: "ai_did_set_language",
      set_theme: "ai_did_set_theme",
      "strategy.set_kind": "ai_did_set_kind",
      "strategy.set_kind_mix": "ai_did_set_kind_mix",
      "strategy.set_lots": "ai_did_set_lots",
      "strategy.set_patterns": "ai_did_set_patterns",
      "strategy.set_target": "ai_did_set_target",
      "strategy.set_date": "ai_did_set_date",
      "strategy.go_step": "ai_did_go_step",
      "strategy.build_list": "ai_did_build",
      "strategy.export_list": "ai_did_export",
      "unsold.search": "ai_did_unsold",
      "sold.search": "ai_did_sold",
      "market.filter": "ai_did_market",
      "estimate.value": "ai_did_estimate",
      "compare.show": "ai_did_compare",
      "prefs.save": "ai_did_prefs_save",
      "prefs.apply": "ai_did_prefs_apply",
      "prefs.clear": "ai_did_prefs_clear",
    };
    const name = a && a.name;
    if (!keys[name]) return "";
    let value = "";
    if (name === "navigate") value = tabName(a.tab);
    else if (name === "set_theme") value = t(a.theme === "night" ? "ai_theme_dark" : "ai_theme_light");
    else if (name === "compare.show") value = compareLabel(a);
    else if (name === "estimate.value" && a.date) value = dateText(a.date);
    else if (name === "strategy.set_kind") value = I18n.kind(String(a.kind || ""));
    else if (name === "strategy.set_kind_mix") {
      value = ["private", "classic", "motorcycle"]
        .filter((k) => Number.isInteger(a[k]))
        .map((k) => `${I18n.kind(k)} ${a[k]}`)
        .join(" · ");
    } else if (name === "strategy.set_lots") value = String(a.n || "");
    else if (name === "strategy.set_patterns") {
      const pats = (a.patterns || []).filter(Boolean);
      value = pats.map((p) => (p === "any" ? t("pat_any") : I18n.pattern(p))).join(I18n.isAr() ? "، " : ", ");
    }
    else if (name === "strategy.set_target") value = money(a.amount_aed);
    else if (name === "strategy.set_date") value = dateText(a.date);
    else if (name === "strategy.go_step") value = String(a.n || "");
    return t(keys[name], { value });
  }

  function sliceText(a) {
    const bits = [];
    if (a.q && /^\d{1,5}$/.test(String(a.q))) bits.push(t("ai_plate_q", { q: a.q }));
    if (a.plate_type && a.plate_type !== "all") bits.push(I18n.kind(a.plate_type));
    if (a.digits) bits.push(t("digit_" + a.digits));
    if (a.pattern) bits.push(I18n.pattern(a.pattern));
    if (a.channel) bits.push(I18n.channel(a.channel));
    if (a.category_id) bits.push(t("category_n", { n: a.category_id }));
    if (a.min_price && a.max_price) bits.push(t("ai_slice_between", { a: moneyShort(a.min_price), b: moneyShort(a.max_price) }));
    else if (a.min_price) bits.push(t("ai_slice_over", { v: moneyShort(a.min_price) }));
    else if (a.max_price) bits.push(t("ai_slice_under", { v: moneyShort(a.max_price) }));
    if (a.month) {
      const m = I18n.monthName(Number(a.month));
      bits.push(a.year && a.year !== "all" ? `${m} ${a.year}` : t("ai_month_every_year", { month: m }));
    } else if (a.year && a.year !== "all") bits.push(String(a.year));
    return bits.join(" · ");
  }

  function previewLabel(a) {
    const name = a && a.name;
    if (name === "data.trend") return [t("ai_prev_draw_trend", { unit: t(a.by === "year" ? "ai_u_year" : "ai_u_month") }), sliceText(a)].filter(Boolean).join(" · ");
    if (name === "data.breakdown") return [t("ai_prev_draw_breakdown", { dim: t("ai_dim_" + (a.by || "pattern")) }), sliceText(a)].filter(Boolean).join(" · ");
    if (name === "data.top_sales") return [t("ai_prev_draw_top", { n: a.n || 10 }), sliceText(a)].filter(Boolean).join(" · ");
    if (name === "data.compare_summary") return t("ai_prev_draw_compare", { value: compareLabel(a) });
    if (name === "data.market_pulse") return t("ai_prev_pulse");
    if (name === "data.market_summary") return [t("ai_prev_draw_summary"), sliceText(a)].filter(Boolean).join(" · ");
    if (name === "data.count_unsold" || name === "data.count_sold") return [t("ai_prev_count"), sliceText(a)].filter(Boolean).join(" · ");
    if (name === "data.auction_catalog") return t("ai_card_catalog");
    if (name === "navigate") return t("ai_prev_open", { page: tabName(a.tab) });
    if (name === "estimate.value") {
      return [t("ai_prev_estimate"), a.number, a.plate_type ? I18n.kind(a.plate_type) : "", a.category_id != null ? t("category_n", { n: a.category_id }) : ""].filter(Boolean).join(" · ");
    }
    if (name === "market.filter") return [t("ai_prev_open", { page: t("tab_market") }), sliceText(a)].filter(Boolean).join(" · ");
    if (name === "sold.search") return [t("ai_prev_open", { page: t("tab_sales") }), sliceText(a), a.sort === "price" ? t("ai_prev_by_price") : ""].filter(Boolean).join(" · ");
    if (name === "unsold.search") return [t("ai_prev_open", { page: t("tab_unsold") }), sliceText(a)].filter(Boolean).join(" · ");
    if (name === "compare.show") return [t("ai_prev_open", { page: t("tab_compare") }), compareLabel(a)].filter(Boolean).join(" · ");
    const d = doneLabel(a);
    return d || "";
  }

  /* ------------------------------------------------------------------ running page actions */

  function failCopy(a, err) {
    if (err) return String(err);
    if (a && a.name === "strategy.set_lots") return t("ai_err_lots");
    if (a && a.name === "strategy.set_kind_mix") return t("ai_err_split");
    if (a && (a.name === "unsold.search" || a.name === "sold.search")) return t("ai_err_search");
    return t("ai_err_generic");
  }

  async function runOne(a) {
    if (!a || !a.name) return { ok: false, error: t("ai_unsupported") };
    if (TOOL_NAMES.size && !TOOL_NAMES.has(a.name)) return { ok: false, error: t("ai_unsupported") };
    const strat = () => (typeof PatternPlan !== "undefined" && PatternPlan.api ? PatternPlan.api : null);
    if (String(a.name).startsWith("strategy.")) {
      const st = typeof App !== "undefined" ? App.getUiState() : {};
      if (st.tab !== "pattern") {
        App.showTab("pattern");
        await sleep(60);
      }
    }
    const no = { ok: false, error: t("ai_unsupported") };
    switch (a.name) {
      case "navigate":
        return App.showTab(a.tab);
      case "set_language":
        return App.setLanguage(a.lang);
      case "set_theme":
        return App.setTheme(a.theme);
      case "strategy.set_kind":
        return strat() ? strat().setKind(a.kind) : no;
      case "strategy.set_kind_mix":
        return strat() ? strat().setKindMix({ private: a.private, classic: a.classic, motorcycle: a.motorcycle }) : no;
      case "strategy.set_lots":
        return strat() ? strat().setLots(a.n) : no;
      case "strategy.set_patterns":
        return strat() ? strat().setPrefer(a.patterns) : no;
      case "strategy.set_target":
        return strat() ? strat().setTarget(a.amount_aed) : no;
      case "strategy.set_date":
        return strat() ? strat().setDate(a.date) : no;
      case "strategy.go_step":
        return strat() ? strat().gotoStep(a.n, a.section) : no;
      case "strategy.build_list":
        return strat() ? await strat().build() : no;
      case "strategy.export_list":
        return strat() ? strat().exportList() : no;
      case "unsold.search":
        return App.searchUnsold({ plate_type: a.plate_type, digits: a.digits, q: a.q, pattern: a.pattern, category_id: a.category_id });
      case "sold.search":
        return App.searchSold({
          plate_type: a.plate_type,
          digits: a.digits,
          q: a.q,
          auction: a.auction,
          year: a.year,
          channel: a.channel,
          pattern: a.pattern,
          sort: a.sort,
          category_id: a.category_id,
        });
      case "market.filter":
        return App.filterMarket({
          plate_type: a.plate_type,
          digits: a.digits,
          year: a.year,
          month: a.month,
          channel: a.channel,
          pattern: a.pattern,
          group_by: a.group_by,
          metric: a.metric,
          category_id: a.category_id,
          reset: a.reset,
        });
      case "estimate.value":
        return App.estimate(a.number, a.plate_type, a.category_id, a.date);
      case "compare.show":
        return App.compare({ a: a.a, b: a.b, plate_type: a.plate_type, digits: a.digits, pattern: a.pattern });
      case "prefs.save":
        return App.prefsSave({ kind: a.kind, digits: a.digits, patterns: a.patterns, category_id: a.category_id, budget_aed: a.budget_aed, target_date: a.target_date });
      case "prefs.apply":
        return App.prefsApply(a.tab);
      case "prefs.clear":
        return App.prefsClear();
      default:
        return no;
    }
  }

  async function execute(actions, onStep) {
    const results = [];
    for (const a of actions || []) {
      try {
        const out = await runOne(a);
        if (out && out.ok === false) {
          results.push({ name: a.name, ok: false, error: failCopy(a, out.error) });
          if (a.name === "strategy.set_lots") continue;
          break;
        }
        results.push({ name: a.name, ok: true, result: out && out.result, label: doneLabel(a) });
        if (onStep) onStep(results);
        await sleep(reduced() ? 0 : 60);
      } catch (err) {
        results.push({ name: a.name, ok: false, error: failCopy(a, err && err.message) });
        break;
      }
    }
    const api = typeof PatternPlan !== "undefined" ? PatternPlan.api : null;
    const opened = results.some((r) => r.ok && String(r.name).startsWith("strategy."));
    if (api && opened && !results.some((r) => r.ok && r.name === "strategy.go_step")) {
      try {
        api.gotoStep(api.firstIncompleteStep());
      } catch (e) {
        /* keep the current step */
      }
    }
    return results;
  }

  const GLOW = {
    "market.filter": "#market-filters",
    "sold.search": "#book-filters",
    "unsold.search": "#panel-available .sales-filters",
    "estimate.value": "#result",
    "compare.show": "#compare-filters",
  };

  function glow(results) {
    if (reduced()) return;
    (results || []).forEach((r) => {
      const sel = r && r.ok ? GLOW[r.name] : null;
      const node = sel ? document.querySelector(sel) : null;
      if (!node || !node.offsetParent) return;
      node.classList.remove("pai-glow");
      void node.offsetWidth;
      node.classList.add("pai-glow");
      setTimeout(() => node.classList.remove("pai-glow"), 1600);
    });
  }

  function resultCopy(r) {
    if (!r || !r.ok || !r.result) return "";
    if (r.name === "unsold.search" || r.name === "sold.search") {
      if (r.result.total == null) return "";
      const n = Number(r.result.total);
      if (n === 0) return t("ai_search_zero");
      return n === 1 ? t("ai_search_one") : t("ai_search_n", { n: n.toLocaleString(loc()) });
    }
    if (r.name === "estimate.value" && r.result.mid != null) {
      if (r.result.as_of_mid != null) {
        return t("ai_estimate_asof", { plate: r.result.plate, mid: money(r.result.mid), when: dateText(r.result.target_date), asof: money(r.result.as_of_mid) });
      }
      const your = r.result.your;
      if (your && Number(your.used) >= 2 && your.mid != null) {
        return t("ai_estimate_your", { plate: r.result.plate, mid: money(your.mid) });
      }
      return t("ai_estimate_now", { plate: r.result.plate, mid: money(r.result.mid) });
    }
    if (r.name === "strategy.build_list" && r.result.n_rows != null) {
      const b = r.result;
      const n = Number(b.n_rows) || 0;
      const mid = Number(b.mid_total) || 0;
      const target = Number(b.target_aed) || 0;
      const bits = [t("ai_build_done", { n: n.toLocaleString(loc()), mid: money(mid), target: money(target) })];
      if (b.shortfall) bits.push(t("ai_build_under", { gap: money(target - mid) }));
      else if (b.overshoot) bits.push(t("ai_build_over", { gap: money(mid - target) }));
      if ((b.prefer || []).length && b.prefer_hits != null && n) {
        const hits = Number(b.prefer_hits);
        if (hits >= n) bits.push(t("ai_build_pat_all"));
        else if (hits > 0) bits.push(t("ai_build_pat_some", { hits: hits.toLocaleString(loc()), n: n.toLocaleString(loc()) }));
        else bits.push(t("ai_build_pat_none"));
      }
      return bits.join(" ");
    }
    if (r.name === "compare.show" && r.result.a && r.result.b) {
      const c = r.result;
      return t("ai_compare_now", {
        a: fileLabel(c.a.label),
        na: I18n.saleCount(c.a.n_sales),
        ma: money(c.a.mean),
        b: fileLabel(c.b.label),
        nb: I18n.saleCount(c.b.n_sales),
        mb: money(c.b.mean),
      });
    }
    return "";
  }

  /* ------------------------------------------------------------------ persistence */

  function save() {
    try {
      sessionStorage.setItem(CONVO_KEY, JSON.stringify(convo.slice(-50)));
      sessionStorage.setItem(HIST_KEY, JSON.stringify({ history: history.slice(-24), lastQuery }));
    } catch (e) {
      /* private mode: still works, just not across a reload */
    }
  }

  function load() {
    try {
      convo = JSON.parse(sessionStorage.getItem(CONVO_KEY) || "[]") || [];
      const h = JSON.parse(sessionStorage.getItem(HIST_KEY) || "{}") || {};
      history = h.history || [];
      lastQuery = h.lastQuery || null;
    } catch (e) {
      convo = [];
      history = [];
    }
  }

  /* ------------------------------------------------------------------ the log */

  function logEl() {
    return $("ai-log");
  }

  function pin() {
    const log = logEl();
    if (!log) return;
    requestAnimationFrame(() => {
      log.scrollTop = log.scrollHeight;
    });
  }

  function addUser(text, readAs) {
    const row = el("div", "pai-row is-user");
    row.appendChild(el("div", "pai-bubble", text));
    if (readAs) setReadAs(row, readAs);
    logEl().appendChild(row);
    pin();
    return row;
  }

  function setReadAs(row, readAs) {
    if (!row || !readAs || row.querySelector(".pai-readas")) return;
    const p = el("p", "pai-readas");
    p.appendChild(el("span", "", t("ai_read_as") + " "));
    p.appendChild(el("q", "", readAs));
    row.appendChild(p);
  }

  function addDivider(text) {
    const row = el("div", "pai-divider");
    row.appendChild(el("span", "", text));
    logEl().appendChild(row);
    pin();
  }

  /** One assistant answer. Records itself so a reload can redraw it. */
  /** Who is speaking: the header's avatar, small, and the name. Every reply starts with it. */
  function aiByline() {
    const by = el("div", "pai-by");
    const av = el("span", "pai-avatar is-small");
    av.setAttribute("aria-hidden", "true");
    av.innerHTML = SPARK_SVG;
    by.appendChild(av);
    by.appendChild(el("span", "pai-by-name", "Plate AI"));
    return by;
  }

  function addAi(live) {
    const row = el("div", "pai-row is-ai");
    row.appendChild(aiByline());
    const stack = el("div", "pai-stack");
    row.appendChild(stack);
    logEl().appendChild(row);
    const rec = { k: "ai", parts: [] };
    let thinkEl = null;
    let stepsEl = null;
    pin();
    const api = {
      think(text) {
        if (!thinkEl) {
          thinkEl = el("div", "pai-think");
          const dots = el("span", "pai-dots");
          dots.setAttribute("aria-hidden", "true");
          for (let i = 0; i < 3; i += 1) dots.appendChild(el("i"));
          thinkEl.appendChild(dots);
          thinkEl.appendChild(el("span", "pai-think-text"));
          thinkEl.setAttribute("role", "status");
          stack.appendChild(thinkEl);
        }
        thinkEl.querySelector(".pai-think-text").textContent = text;
        pin();
      },
      stopThinking() {
        if (thinkEl) thinkEl.remove();
        thinkEl = null;
      },
      steps(labels) {
        const list = (labels || []).filter(Boolean);
        if (!list.length) return;
        if (!stepsEl) {
          stepsEl = el("p", "pai-steps");
          stack.insertBefore(stepsEl, thinkEl || null);
        }
        stepsEl.textContent = "";
        stepsEl.appendChild(icon("check"));
        stepsEl.appendChild(el("span", "", list.join(" · ")));
        rec.steps = list;
        pin();
      },
      text(text, cls) {
        if (!text) return;
        stack.appendChild(el("p", "pai-text" + (cls ? " " + cls : ""), text));
        rec.parts.push({ t: "text", text, cls: cls || "" });
        pin();
      },
      card(data, show) {
        const node = renderCard(data, show, live);
        if (!node) return;
        stack.appendChild(node);
        rec.parts.push({ t: "card", data, show: show || null });
        pin();
      },
      node(n) {
        stack.appendChild(n);
        pin();
      },
      chips(list) {
        const items = (list || []).filter((c) => c && c.label).slice(0, 3);
        if (!items.length) return;
        stack.appendChild(renderChips(items));
        rec.parts.push({ t: "chips", items });
        pin();
      },
      meta(info) {
        stack.appendChild(renderMeta(info));
        rec.parts.push({ t: "meta", info });
      },
      done() {
        api.stopThinking();
        convo.push(rec);
        save();
      },
    };
    return api;
  }

  function renderChips(list) {
    const box = el("div", "pai-chips");
    list.forEach((c) => {
      const b = el("button", "pai-chip" + (c.topic ? " is-topic" : ""));
      b.type = "button";
      if (c.topic) b.appendChild(icon("book"));
      b.appendChild(el("span", "", c.label));
      b.addEventListener("click", () => (c.topic ? sendTopic(c.topic, c.label) : sendText(c.send || c.label)));
      box.appendChild(b);
    });
    return box;
  }

  function renderMeta(info) {
    const row = el("div", "pai-meta");
    const mk = (name, label, fn) => {
      const b = el("button", "pai-meta-btn");
      b.type = "button";
      b.title = label;
      b.setAttribute("aria-label", label);
      b.appendChild(icon(name));
      b.addEventListener("click", () => fn(b));
      row.appendChild(b);
    };
    const vote = (v) => (b) => {
      if (row.dataset.voted) return;
      row.dataset.voted = String(v);
      b.classList.add("is-on");
      fetch("/api/assistant/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          vote: v,
          text: String(info.user || "").slice(0, 600),
          reply: String(info.reply || "").slice(0, 2000),
          source: info.source || null,
          tab: info.tab || null,
          lang: I18n.get(),
          actions: (info.actions || []).slice(0, 12),
        }),
      }).catch(() => {});
      b.title = t("ai_thanks_fb");
    };
    mk("up", t("ai_helpful"), vote(1));
    mk("down", t("ai_not_helpful"), vote(-1));
    if (info.reply) {
      mk("copy", t("ai_copy"), (b) => {
        try {
          navigator.clipboard.writeText(String(info.reply));
          b.classList.add("is-on");
        } catch (e) {
          /* clipboard blocked */
        }
      });
    }
    return row;
  }

  /* ------------------------------------------------------------------ cards and charts */

  function cardShell(kind, title, subtitle) {
    const card = el("section", "pai-card is-" + kind);
    const head = el("header", "pai-card-head");
    const titles = el("div", "pai-card-titles");
    titles.appendChild(el("h4", "pai-card-title", title));
    if (subtitle) titles.appendChild(el("p", "pai-card-sub", subtitle));
    head.appendChild(titles);
    card.appendChild(head);
    return card;
  }

  /** Table view: the same numbers without the chart. Every chart has one. */
  function withTable(card, rows, cols) {
    const head = card.querySelector(".pai-card-head");
    const btn = el("button", "pai-card-tool");
    btn.type = "button";
    btn.title = t("ai_table");
    btn.setAttribute("aria-label", t("ai_table"));
    btn.appendChild(icon("table"));
    head.appendChild(btn);
    const table = el("table", "pai-table");
    table.hidden = true;
    const thead = el("thead");
    const tr = el("tr");
    cols.forEach((c) => tr.appendChild(el("th", "", c)));
    thead.appendChild(tr);
    table.appendChild(thead);
    const tbody = el("tbody");
    rows.forEach((r) => {
      const row = el("tr");
      r.forEach((v) => row.appendChild(el("td", "", v)));
      tbody.appendChild(row);
    });
    table.appendChild(tbody);
    card.appendChild(table);
    btn.addEventListener("click", () => {
      table.hidden = !table.hidden;
      btn.classList.toggle("is-on", !table.hidden);
      btn.innerHTML = "";
      btn.appendChild(icon(table.hidden ? "table" : "chart"));
      const label = t(table.hidden ? "ai_table" : "ai_chart");
      btn.title = label;
      btn.setAttribute("aria-label", label);
    });
  }

  function showButton(card, show) {
    if (!show || !show.length) return;
    const b = el("button", "pai-show");
    b.type = "button";
    b.appendChild(el("span", "", t("ai_show_on_page")));
    b.appendChild(icon("arrow"));
    b.addEventListener("click", async () => {
      b.disabled = true;
      const results = await execute(show);
      lastQuery = null;
      save();
      glow(results);
      b.disabled = false;
      const failed = results.find((r) => !r.ok);
      if (failed) b.title = failed.error || "";
    });
    card.appendChild(b);
  }

  function tooltipFor(host) {
    let tip = host.querySelector(".pai-tooltip");
    if (!tip) {
      tip = el("div", "pai-tooltip");
      tip.setAttribute("role", "status");
      host.appendChild(tip);
    }
    return tip;
  }

  function placeTip(host, tip, x, y, strong, soft) {
    tip.textContent = "";
    tip.appendChild(el("strong", "", strong));
    if (soft) tip.appendChild(el("span", "", soft));
    tip.hidden = false;
    const hw = host.clientWidth;
    const tw = tip.offsetWidth;
    const left = Math.max(4, Math.min(hw - tw - 4, x - tw / 2));
    tip.style.left = `${left}px`;
    tip.style.top = `${Math.max(0, y - tip.offsetHeight - 8)}px`;
  }

  /** Draw at the width the chart will show at (1:1), so text stays the same size in the narrow and wide window.
   *  log padding 14 + card border 1 + card padding 12, on each side. */
  function chartW() {
    const log = logEl();
    const inner = log && log.clientWidth ? log.clientWidth - 2 * (14 + 1 + 12) : 330;
    return Math.round(Math.max(280, Math.min(640, inner)));
  }

  function niceMax(v) {
    if (!v || v <= 0) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    const n = v / p;
    const step = n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10;
    return step * p;
  }

  /** Line chart: one or two series over the same X. 2px lines, 10% wash for a single series. */
  function lineChart(series, labels, opts) {
    const o = opts || {};
    const wrap = el("div", "pai-chart");
    const W = chartW();
    const H = 150;
    const pad = { l: 40, r: o.endLabels ? 38 : 14, t: 14, b: 24 };
    const all = series.flatMap((s) => s.values.filter((v) => v != null));
    const max = niceMax(Math.max(1, ...all));
    const n = labels.length;
    const x = (i) => pad.l + (n <= 1 ? 0 : (i * (W - pad.l - pad.r)) / (n - 1));
    const y = (v) => pad.t + (1 - v / max) * (H - pad.t - pad.b);
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "pai-svg", role: "img", "aria-label": o.aria || "" });
    svg.style.maxWidth = `${W}px`;
    [0, 0.5, 1].forEach((f) => {
      const yy = y(max * f);
      svg.appendChild(svgEl("line", { x1: pad.l, x2: W - pad.r, y1: yy, y2: yy, class: "pai-grid" }));
      const lab = svgEl("text", { x: pad.l - 6, y: yy + 3, class: "pai-axis", "text-anchor": "end" });
      lab.textContent = compact(max * f);
      svg.appendChild(lab);
    });
    const marks = Math.min(4, n);
    const xs = new Set();
    for (let k = 0; k < marks; k += 1) xs.add(Math.round((k * (n - 1)) / Math.max(1, marks - 1)));
    xs.forEach((i) => {
      const lab = svgEl("text", { x: x(i), y: H - 6, class: "pai-axis", "text-anchor": i === 0 ? "start" : i === n - 1 ? "end" : "middle" });
      lab.textContent = labels[i];
      svg.appendChild(lab);
    });
    const ends = [];
    series.forEach((s) => {
      let d = "";
      let started = false;
      s.values.forEach((v, i) => {
        if (v == null) {
          started = false;
          return;
        }
        d += `${started ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
        started = true;
      });
      if (series.length === 1 && d) {
        const first = s.values.findIndex((v) => v != null);
        let last = s.values.length - 1;
        while (last > 0 && s.values[last] == null) last -= 1;
        const area = `${d}L${x(last).toFixed(1)},${y(0)}L${x(first).toFixed(1)},${y(0)}Z`;
        svg.appendChild(svgEl("path", { d: area, fill: s.color, "fill-opacity": 0.1, class: "pai-area" }));
      }
      const path = svgEl("path", { d, fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round", class: "pai-line" });
      if (o.animate && !reduced()) path.classList.add("is-draw");
      svg.appendChild(path);
      let last = s.values.length - 1;
      while (last > 0 && s.values[last] == null) last -= 1;
      if (s.values[last] != null) {
        svg.appendChild(svgEl("circle", { cx: x(last), cy: y(s.values[last]), r: 4, fill: s.color, class: "pai-dot" }));
        ends.push({ x: x(last), y: y(s.values[last]), name: s.name });
      }
    });
    if (o.endLabels && ends.length > 1) {
      // Name each line at its end. When the ends meet, step the names apart so they never overlap.
      ends.sort((p, q) => p.y - q.y);
      for (let k = 1; k < ends.length; k += 1) {
        if (Math.abs(ends[k].x - ends[k - 1].x) < 44 && ends[k].y - ends[k - 1].y < 12) ends[k].y = ends[k - 1].y + 12;
      }
      const spill = ends[ends.length - 1].y - (H - pad.b);
      if (spill > 0) ends.forEach((e) => (e.y -= spill));
      ends.forEach((e) => {
        const lab = svgEl("text", { x: e.x + 7, y: e.y + 3.5, class: "pai-direct" });
        lab.textContent = e.name;
        svg.appendChild(lab);
      });
    }
    if (o.best != null && series.length === 1) {
      const v = series[0].values[o.best];
      if (v != null) {
        const lab = svgEl("text", { x: x(o.best), y: Math.max(10, y(v) - 8), class: "pai-direct", "text-anchor": o.best === 0 ? "start" : o.best === n - 1 ? "end" : "middle" });
        lab.textContent = o.fmt ? o.fmt(v) : compact(v);
        svg.appendChild(lab);
      }
    }
    const cross = svgEl("line", { x1: 0, x2: 0, y1: pad.t, y2: H - pad.b, class: "pai-cross" });
    cross.style.display = "none";
    svg.appendChild(cross);
    const hit = svgEl("rect", { x: pad.l, y: 0, width: W - pad.l - pad.r, height: H, fill: "transparent", class: "pai-hit" });
    svg.appendChild(hit);
    wrap.appendChild(svg);
    const tip = tooltipFor(wrap);
    tip.hidden = true;
    const onMove = (ev) => {
      const r = svg.getBoundingClientRect();
      const px = ((ev.clientX - r.left) / r.width) * W;
      const i = Math.max(0, Math.min(n - 1, Math.round(((px - pad.l) / (W - pad.l - pad.r)) * (n - 1))));
      cross.setAttribute("x1", x(i));
      cross.setAttribute("x2", x(i));
      cross.style.display = "";
      const vals = series.map((s) => `${s.name ? s.name + ": " : ""}${o.fmt ? o.fmt(s.values[i]) : compact(s.values[i])}`);
      placeTip(wrap, tip, (x(i) / W) * r.width, (pad.t / H) * r.height + 4, vals.join("  ·  "), o.tipLabel ? o.tipLabel(i) : labels[i]);
    };
    hit.addEventListener("pointermove", onMove);
    hit.addEventListener("pointerleave", () => {
      cross.style.display = "none";
      tip.hidden = true;
    });
    if (series.length > 1) {
      const legend = el("div", "pai-legend");
      series.forEach((s) => {
        const item = el("span", "pai-legend-item");
        const key = el("i", "pai-key");
        key.style.background = s.color;
        item.appendChild(key);
        item.appendChild(el("span", "", s.name));
        legend.appendChild(item);
      });
      wrap.insertBefore(legend, svg);
    }
    return wrap;
  }

  /** Columns over time, one per month or year. Square at the baseline, 4px round at the top.
   *  A few columns carry their value on the cap; a long run names only the best one. */
  function columns(points, opts) {
    const o = opts || {};
    const wrap = el("div", "pai-chart");
    const W = chartW();
    const H = 150;
    const n = points.length;
    const many = n > 8;
    const pad = { l: many ? 40 : 10, r: 10, t: 18, b: 24 };
    const max = niceMax(Math.max(1, ...points.map((p) => p.value || 0)));
    const base = H - pad.b;
    const y = (v) => base - ((v || 0) / max) * (base - pad.t);
    const slot = (W - pad.l - pad.r) / Math.max(1, n);
    const bw = Math.max(2, Math.min(24, slot * 0.62, slot - 2));
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "pai-svg", role: "img", "aria-label": o.aria || "" });
    svg.style.maxWidth = `${W}px`;
    if (many) {
      [0, 0.5, 1].forEach((f) => {
        const yy = y(max * f);
        svg.appendChild(svgEl("line", { x1: pad.l, x2: W - pad.r, y1: yy, y2: yy, class: "pai-grid" }));
        const lab = svgEl("text", { x: pad.l - 6, y: yy + 3, class: "pai-axis", "text-anchor": "end" });
        lab.textContent = o.fmt ? o.fmt(max * f) : compact(max * f);
        svg.appendChild(lab);
      });
    } else {
      svg.appendChild(svgEl("line", { x1: pad.l, x2: W - pad.r, y1: base, y2: base, class: "pai-grid" }));
    }
    let best = -1;
    points.forEach((p, i) => {
      if ((p.value || 0) > 0 && (best < 0 || p.value > points[best].value)) best = i;
    });
    const every = many ? Math.ceil(n / 5) : 1;
    const tip = tooltipFor(wrap);
    tip.hidden = true;
    points.forEach((p, i) => {
      const cx = pad.l + slot * i + slot / 2;
      const top = y(p.value);
      const h = base - top;
      let bar = null;
      if (h > 0.5) {
        const r = Math.min(4, h, bw / 2);
        const d = `M${cx - bw / 2},${base}V${top + r}Q${cx - bw / 2},${top} ${cx - bw / 2 + r},${top}H${cx + bw / 2 - r}Q${cx + bw / 2},${top} ${cx + bw / 2},${top + r}V${base}Z`;
        bar = svgEl("path", { d, fill: SERIES.a, class: "pai-col" + (p.partial ? " is-partial" : "") });
        if (o.animate && !reduced()) {
          bar.classList.add("is-grow");
          bar.style.animationDelay = `${Math.min(i, 30) * 18}ms`;
        }
        svg.appendChild(bar);
        if (!many || i === best) {
          const edge = cx < pad.l + 22 ? "start" : cx > W - pad.r - 22 ? "end" : "middle";
          const vx = edge === "start" ? cx - bw / 2 : edge === "end" ? cx + bw / 2 : cx;
          const val = svgEl("text", { x: vx, y: top - 5, class: "pai-direct", "text-anchor": edge });
          val.textContent = o.fmt ? o.fmt(p.value) : compact(p.value);
          svg.appendChild(val);
        }
      }
      if (i % every === 0) {
        const lab = svgEl("text", { x: cx, y: H - 7, class: "pai-axis", "text-anchor": "middle" });
        lab.textContent = p.label + (p.partial ? "*" : "");
        svg.appendChild(lab);
      }
      const hit = svgEl("rect", { x: cx - slot / 2, y: pad.t, width: slot, height: base - pad.t, fill: "transparent", class: "pai-hit" });
      hit.addEventListener("pointermove", () => {
        const rr = svg.getBoundingClientRect();
        const soft = o.tipLabel ? o.tipLabel(i) : p.label;
        placeTip(wrap, tip, (cx / W) * rr.width, (Math.min(top, base - 4) / H) * rr.height, o.fmtFull ? o.fmtFull(p.value) : String(p.value), soft + (p.partial ? ` (${t("ai_so_far")})` : ""));
        if (bar) bar.classList.add("is-hover");
      });
      hit.addEventListener("pointerleave", () => {
        tip.hidden = true;
        if (bar) bar.classList.remove("is-hover");
      });
      svg.appendChild(hit);
    });
    wrap.appendChild(svg);
    if (points.some((p) => p.partial)) wrap.appendChild(el("p", "pai-foot", `* ${t(o.partialNote || "ai_so_far_note")}`));
    return wrap;
  }

  /** Ranked horizontal bars, one hue, largest first; value at the tip. */
  function hbars(rows, opts) {
    const o = opts || {};
    const list = el("ul", "pai-hbars" + (rows.some((r) => r.extra) ? " has-extra" : ""));
    const max = Math.max(1, ...rows.map((r) => r.value || 0));
    rows.forEach((r, i) => {
      const li = el("li", "pai-hbar" + (r.focus === true ? " is-focus" : r.focus === false ? " is-muted" : ""));
      li.tabIndex = 0;
      li.appendChild(el("span", "pai-hbar-label", r.label));
      const track = el("span", "pai-hbar-track");
      const fill = el("i", "pai-hbar-fill");
      const w = Math.max(1.5, ((r.value || 0) / max) * 100);
      fill.style.width = o.animate && !reduced() ? "0%" : `${w}%`;
      if (o.animate && !reduced()) {
        fill.style.transitionDelay = `${i * 35}ms`;
        requestAnimationFrame(() => requestAnimationFrame(() => (fill.style.width = `${w}%`)));
      }
      track.appendChild(fill);
      li.appendChild(track);
      li.appendChild(el("span", "pai-hbar-val", r.valueText));
      if (r.extra) li.appendChild(el("span", "pai-hbar-extra " + (r.extraCls || ""), r.extra));
      if (r.title) li.title = r.title;
      list.appendChild(li);
    });
    return list;
  }

  function trendCard(res, show, live) {
    const metric = res.metric || "aed";
    const title = t("ai_ch_trend", { metric: t("ai_m_" + metric), unit: t(res.by === "year" ? "ai_u_year" : "ai_u_month") });
    const card = cardShell("trend", title, sliceText(res.slice || {}) || t("ai_all_plates"));
    const fmt = (v) => (metric === "n" ? num(v) : compact(v));
    const full = (v) => metricText(metric, v);
    let chart;
    let tableRows;
    if (res.by === "year") {
      const raw = res.points || [];
      const pts = raw.map((p, i, arr) => ({ label: p.x, value: p.value, partial: i === arr.length - 1 && res.partial_last }));
      chart = columns(pts, { fmt, fmtFull: full, aria: title, animate: live, tipLabel: (i) => `${raw[i].x} · ${I18n.saleCount(raw[i].n)}` });
      tableRows = pts.map((p) => [p.label + (p.partial ? "*" : ""), full(p.value)]);
    } else {
      const raw = res.points || [];
      const yearsSpan = new Set(raw.map((p) => p.year)).size > 1;
      const pts = raw.map((p, i, arr) => ({
        label: yearsSpan ? `${monthShort(p.month)} ${String(p.year).slice(2)}` : monthShort(p.month),
        value: p.value,
        partial: i === arr.length - 1 && res.partial_last,
      }));
      chart = columns(pts, {
        fmt,
        fmtFull: full,
        aria: title,
        animate: live,
        partialNote: "ai_so_far_month",
        tipLabel: (i) => `${I18n.monthName(raw[i].month)} ${raw[i].year} · ${I18n.saleCount(raw[i].n)}`,
      });
      tableRows = raw.map((p) => [`${I18n.monthName(p.month)} ${p.year}`, full(p.value)]);
    }
    card.appendChild(chart);
    const stats = el("p", "pai-card-note", t("ai_ch_trend_note", { n: num(res.n), total: moneyShort(res.total) }));
    card.appendChild(stats);
    withTable(card, tableRows, [t(res.by === "year" ? "ai_u_year_cap" : "ai_u_month_cap"), t("ai_m_" + metric)]);
    showButton(card, show);
    return card;
  }

  function breakdownCard(res, show, live) {
    const metric = res.metric || "aed";
    const by = res.by || "pattern";
    const title = t("ai_ch_breakdown", { metric: t("ai_m_" + metric), dim: t("ai_dim_" + by) });
    const card = cardShell("breakdown", title, sliceText(res.slice || {}) || t("ai_all_plates"));
    const focus = new Set((res.focus || []).map(String));
    const rows = (res.rows || []).map((r) => ({
      focus: focus.size ? focus.has(String(r.key)) : null,
      label: rowName(by, r),
      value: r.value || 0,
      valueText: metric === "n" ? num(r.value) : moneyShort(r.value),
      extra: metric === "avg" ? "" : `${Math.round(r.share)}%`,
      title: `${rowName(by, r)} · ${I18n.saleCount(r.n)} · ${moneyShort(r.total)}`,
    }));
    card.appendChild(hbars(rows, { animate: live }));
    withTable(
      card,
      (res.rows || []).map((r) => [rowName(by, r), metricText(metric, r.value), I18n.saleCount(r.n)]),
      [t("ai_dim_" + by + "_cap"), t("ai_m_" + metric), t("ai_tile_sales")],
    );
    showButton(card, show);
    return card;
  }

  function topCard(res, show, live) {
    const card = cardShell("top", t(res.order === "asc" ? "ai_ch_low" : "ai_ch_top", { n: (res.rows || []).length }), sliceText(res.slice || {}) || t("ai_all_plates"));
    const rows = (res.rows || []).map((r) => ({
      label: `${r.plate} · ${r.plate_type === "private" ? t("category_n", { n: r.category_id }) : I18n.kind(r.plate_type)}`,
      value: r.value,
      valueText: moneyShort(r.value),
      title: `${dateText(r.date)}${r.auction ? " · " + t("ai_card_auction", { n: r.auction }) : ""}`,
    }));
    card.appendChild(hbars(rows, { animate: live }));
    withTable(card, (res.rows || []).map((r) => [r.plate, money(r.value), dateText(r.date)]), [t("ai_plate"), t("ai_price"), t("ai_date")]);
    showButton(card, show);
    return card;
  }

  /** One plate's auction sales, newest first: when, which category, and the price as a bar. */
  function historyCard(d, show, live) {
    const rows = (d.rows || []).slice().sort((a, b) => String(b.sale_date).localeCompare(String(a.sale_date)));
    const where = (r) => (r.plate_type === "private" ? t("category_n", { n: r.category_id }) : I18n.kind(r.plate_type));
    const card = cardShell("history", t("ai_card_history", { plate: d.plate }), t("ai_card_history_sub", { n: num(d.n) }));
    card.appendChild(
      hbars(
        rows.map((r) => ({ label: `${dateText(r.sale_date)} · ${where(r)}`, value: r.sale_value, valueText: moneyShort(r.sale_value), title: money(r.sale_value) })),
        { animate: live },
      ),
    );
    withTable(card, rows.map((r) => [dateText(r.sale_date), where(r), money(r.sale_value)]), [t("ai_date"), t("ai_card_where_col"), t("ai_price")]);
    showButton(card, show);
    return card;
  }

  /** A lot-list target against the last auction nights: each night's money as a bar, the nights that reached it in full ink. */
  function nightsCard(d, show, live) {
    const rows = d.rows || [];
    const target = Number(d.target) || 0;
    const card = cardShell("nights", t("ai_card_nights", { n: rows.length }), d.kind && d.kind !== "all" ? I18n.kind(d.kind) : t("ai_all_plates"));
    card.appendChild(
      hbars(
        rows.map((r) => ({
          label: `${t("ai_card_auction", { n: r.auction_number })} · ${dateText(r.date)}`,
          value: r.total,
          valueText: moneyShort(r.total),
          focus: Number(r.total) >= target,
          title: `${num(r.n)} · ${money(r.total)}`,
        })),
        { animate: live },
      ),
    );
    const say = el("p", "pai-range-verdict is-target");
    say.appendChild(el("span", "pai-range-key", ""));
    say.appendChild(el("span", "", t("ai_card_target_line", { v: moneyShort(target), k: d.reached != null ? d.reached : rows.filter((r) => Number(r.total) >= target).length, n: rows.length })));
    card.appendChild(say);
    withTable(card, rows.map((r) => [t("ai_card_auction", { n: r.auction_number }), dateText(r.date), num(r.n), money(r.total)]), [t("ai_card_auction_col"), t("ai_date"), t("ai_card_lots_col"), t("ai_tile_total")]);
    showButton(card, show);
    return card;
  }

  function deltaChip(a, b) {
    if (!a || !b) return null;
    const pct = ((Number(b) - Number(a)) / Number(a)) * 100;
    if (!isFinite(pct)) return null;
    const up = pct >= 0;
    const chip = el("span", "pai-delta " + (up ? "is-up" : "is-down"));
    chip.appendChild(el("span", "", up ? "▲" : "▼"));
    chip.appendChild(el("span", "", `${Math.abs(Math.round(pct))}%`));
    chip.title = t("ai_delta_hint");
    return chip;
  }

  function compareCard(res, show, live) {
    const a = res.a || {};
    const b = res.b || {};
    const nameA = fileLabel(a.label) || "A";
    const nameB = fileLabel(b.label) || "B";
    const months = res.months;
    const years = !!(months && months.a && months.b && months.a_year && months.b_year);
    // Year against year always reads oldest to newest, whichever order the question used.
    const flip = years && Number(months.a_year) > Number(months.b_year);
    const card = cardShell("compare", t("ai_ch_compare", { a: nameA, b: nameB }), sliceText(res) || "");
    const tiles = el("div", "pai-tiles");
    [
      ["ai_tile_sales", a.n_sales, b.n_sales, (v) => num(v)],
      ["ai_tile_total_aed", a.total, b.total, (v) => compact(v)],
      ["ai_tile_avg_aed", a.mean, b.mean, (v) => compact(v)],
    ].forEach(([key, va, vb, f]) => {
      const tile = el("div", "pai-tile");
      tile.appendChild(el("p", "pai-tile-label", t(key)));
      const vals = el("p", "pai-tile-vals");
      const sa = el("span", "pai-tile-a");
      sa.appendChild(el("i", "pai-key is-a"));
      sa.appendChild(el("span", "", f(va)));
      sa.title = `${nameA}: ${f(va)}`;
      const sb = el("span", "pai-tile-b");
      sb.appendChild(el("i", "pai-key is-b"));
      sb.appendChild(el("span", "", f(vb)));
      sb.title = `${nameB}: ${f(vb)}`;
      vals.appendChild(sa);
      vals.appendChild(sb);
      tile.appendChild(vals);
      const chip = flip ? deltaChip(vb, va) : deltaChip(va, vb);
      if (chip) tile.appendChild(chip);
      tiles.appendChild(tile);
    });
    card.appendChild(tiles);
    if (years) {
      const labels = Array.from({ length: 12 }, (_, i) => monthShort(i + 1));
      const running = (arr) => {
        let sum = 0;
        return arr.map((v) => (v == null ? null : (sum += Number(v) || 0)));
      };
      card.appendChild(el("p", "pai-chart-title", t("ai_running_total")));
      card.appendChild(
        lineChart(
          [
            { name: String(months.a_year), color: SERIES.a, values: running(months.a) },
            { name: String(months.b_year), color: SERIES.b, values: running(months.b) },
          ],
          labels,
          { animate: live, endLabels: true, aria: t("ai_running_total"), tipLabel: (i) => t("ai_through", { month: I18n.monthName(i + 1) }) },
        ),
      );
      const cell = (v) => (v == null ? "—" : moneyShort(v));
      const rows = labels.map((m, i) => [I18n.monthName(i + 1), cell(months.a[i]), cell(months.b[i])]);
      rows.push([t("ai_tile_total"), moneyShort(a.total), moneyShort(b.total)]);
      withTable(card, rows, [t("ai_u_month_cap"), String(months.a_year), String(months.b_year)]);
    }
    card.appendChild(el("p", "pai-card-note", t("ai_delta_note", flip ? { a: nameB, b: nameA } : { a: nameA, b: nameB })));
    showButton(card, show);
    return card;
  }

  function pulseCard(res, show, live) {
    const card = cardShell("pulse", t("ai_card_pulse"), t("ai_card_12m"));
    const rows = (res.patterns || [])
      .filter((r) => r.pattern !== "other" && r.n >= 3)
      .slice(0, 6)
      .map((r) => ({
        label: I18n.pattern(r.pattern),
        value: r.mean,
        valueText: moneyShort(r.mean),
        extra: r.change_pct == null ? "—" : `${r.change_pct >= 0 ? "▲" : "▼"} ${Math.abs(Math.round(r.change_pct))}%`,
        extraCls: r.change_pct == null ? "is-flat" : r.change_pct >= 0 ? "is-up" : "is-down",
        title: I18n.saleCount(r.n),
      }));
    card.appendChild(hbars(rows, { animate: live }));
    card.appendChild(el("p", "pai-card-note", t("ai_card_pulse_foot", { n: num(res.n_now), from: dateText(res.window_start), to: dateText(res.window_end) })));
    showButton(card, show);
    return card;
  }

  function figureCard(kind, title, value, sub, show) {
    const card = cardShell(kind, title, "");
    card.appendChild(el("p", "pai-figure", value));
    if (sub) card.appendChild(el("p", "pai-card-note", sub));
    showButton(card, show);
    return card;
  }

  function plateFace(number, kind, cat) {
    const face = el("div", "pai-plate is-" + (kind || "private"));
    face.appendChild(el("span", "pai-plate-cat", kind === "private" && cat != null ? String(cat) : ""));
    face.appendChild(el("span", "pai-plate-num", String(number || "")));
    return face;
  }

  function estimateCard(raw, show) {
    // Your price when our model and the marketplace both made it: its figures lead, each source is listed under it.
    const your = raw.your && Number(raw.your.used) >= 2 && !raw.target_date ? raw.your : null; // a dated answer stays our model's
    const d = your && your.mid != null ? { ...raw, mid: your.mid, low: your.low, high: your.high } : raw;
    const card = cardShell("estimate", your ? t("yp_head") : t("ai_card_estimate"), "");
    const top = el("div", "pai-est");
    top.appendChild(plateFace(d.plate, d.plate_type, d.category_id));
    const fig = el("div", "pai-est-fig");
    fig.appendChild(el("p", "pai-figure", moneyShort(d.mid)));
    fig.appendChild(el("p", "pai-card-sub", your ? t("yp_from", { used: your.used, total: your.total }) : t("ai_card_mid")));
    top.appendChild(fig);
    card.appendChild(top);
    if (your && Array.isArray(your.sources)) card.appendChild(sourceRows(your.sources));
    if (d.low != null && d.high != null && Number(d.high) > Number(d.low)) {
      const range = el("div", "pai-range");
      const track = el("div", "pai-range-track");
      const mark = el("span", "pai-range-mid");
      const pos = Math.max(3, Math.min(97, ((Number(d.mid) - Number(d.low)) / (Number(d.high) - Number(d.low))) * 100));
      mark.style.insetInlineStart = `${pos}%`;
      track.appendChild(mark);
      if (d.ask != null && d.verdict) {
        // the price asked about, on the same track: past an end it sits at that end, and the line says so
        const at = Math.max(1, Math.min(99, ((Number(d.ask) - Number(d.low)) / (Number(d.high) - Number(d.low))) * 100));
        const pin = el("span", "pai-range-ask is-" + d.verdict);
        pin.style.insetInlineStart = `${at}%`;
        pin.title = t("ai_card_ask", { v: money(d.ask) });
        track.appendChild(pin);
      }
      range.appendChild(track);
      const ends = el("div", "pai-range-ends");
      ends.appendChild(el("span", "", moneyShort(d.low)));
      ends.appendChild(el("span", "", moneyShort(d.high)));
      range.appendChild(ends);
      card.appendChild(range);
      if (d.ask != null && d.verdict) {
        const say = el("p", "pai-range-verdict is-" + d.verdict);
        say.appendChild(el("span", "pai-range-key", ""));
        say.appendChild(el("span", "", t("ai_card_verdict_" + d.verdict, { v: moneyShort(d.ask) })));
        card.appendChild(say);
      }
    }
    if (d.as_of_mid != null && d.target_date) card.appendChild(el("p", "pai-card-note", t("ai_card_asof", { when: dateText(d.target_date), mid: moneyShort(d.as_of_mid) })));
    showButton(card, show);
    return card;
  }

  /** Our model, the marketplace and social media: each one's figure. */
  function sourceRows(sources) {
    const list = el("ul", "pai-src");
    const label = { model: "tp_model", market: "tp_market", social: "tp_social" };
    ["model", "market", "social"].forEach((key) => {
      const s = sources.find((x) => x && x.key === key) || { key, state: key === "social" ? "pending" : "thin" };
      const on = s.state === "ok" && Number(s.weight) > 0;
      const row = el("li", `is-${key}${on ? "" : " is-off"}`);
      row.appendChild(el("i", "", ""));
      row.appendChild(el("span", "pai-src-k", t(label[key])));
      row.appendChild(el("span", "pai-src-v", on && s.mid != null ? moneyShort(s.mid) : key === "social" ? t("tp_pending") : t("dash")));
      list.appendChild(row);
    });
    return list;
  }

  function guideCard(d) {
    const card = cardShell("guide", d.title, t("ai_src_kb"));
    card.appendChild(el("p", "pai-card-body", d.body));
    const chips = [];
    if (d.tab && d.tab !== (App.getUiState().tab || "")) chips.push({ label: t("ai_open_page", { page: tabName(d.tab) }), send: t("ai_open_cmd", { page: tabName(d.tab) }) });
    (d.follow || []).forEach((f) => chips.push({ label: f.title, topic: f.id }));
    if (chips.length) card.appendChild(renderChips(chips.slice(0, 4)));
    return card;
  }

  function catalogCard(d, show) {
    if (d.top && d.top.length >= 2) {
      // "top 3 auctions by money": a ranked list, largest first
      const card = cardShell("catalog", t("ai_card_top_auctions", { n: d.top.length }), "");
      card.appendChild(
        hbars(
          d.top.map((r) => ({
            label: `${t("ai_card_auction", { n: r.auction_number })} · ${dateText(r.date)}`,
            value: r.total || 0,
            valueText: moneyShort(r.total),
            title: `${num(r.n)} · ${moneyShort(r.total)}`,
          })),
          {},
        ),
      );
      withTable(card, d.top.map((r) => [t("ai_card_auction", { n: r.auction_number }), dateText(r.date), num(r.n), money(r.total)]), [t("ai_card_auction_col"), t("ai_date"), t("ai_card_lots_col"), t("ai_tile_total")]);
      showButton(card, show);
      return card;
    }
    const card = cardShell("catalog", d.count != null ? t("ai_card_n_auctions", { n: num(d.count) }) : t("ai_card_catalog"), "");
    const rows = [
      [t("ai_card_latest"), d.latest],
      [t("ai_card_by_lots"), d.lots],
      [t("ai_card_by_money"), d.money],
    ].filter(([, r]) => r);
    const list = el("dl", "pai-pairs");
    rows.forEach(([k, r]) => {
      list.appendChild(el("dt", "", k));
      // A tie on lots is said as a tie, not as one winner.
      const text = r === d.lots && d.tied > 1
        ? t("ai_card_lots_tie", { n: num(r.n), count: d.tied })
        : `${t("ai_card_auction", { n: r.auction_number })} · ${dateText(r.date)} · ${num(r.n)} · ${moneyShort(r.total)}`;
      list.appendChild(el("dd", "", text));
    });
    card.appendChild(list);
    showButton(card, show);
    return card;
  }

  /* ------------------------------------------------------------------ pages and ownership books */

  // Chips for each page: things that page's data can answer, so a tap is never a dead end. Tapped ones rotate out.
  const PAGE_TIPS = { market: 5, odesk: 5, books: 5, book: 4, available: 4, marketplace: 3, compare: 3, pattern: 3, value: 3, own: 3 };

  function pageTips(tab, n) {
    const key = PAGE_TIPS[tab] ? tab : "market";
    const want = n || 3;
    const asked = new Set(
      history.filter((m) => m && m.role === "user").map((m) => String(m.content || "").trim().toLowerCase())
    );
    const all = Array.from({ length: PAGE_TIPS[key] }, (_, i) => t(`ai_pt_${key}_${i + 1}`));
    const fresh = all.filter((s) => !asked.has(s.trim().toLowerCase()));
    return (fresh.length >= Math.min(want, all.length) ? fresh : all).slice(0, want);
  }

  function statText(s) {
    const v = s.v;
    if (s.f === "money") return moneyShort(v);
    if (s.f === "date") return dateText(v);
    if (s.f === "pct") return `${Number(v) > 0 ? "+" : Number(v) < 0 ? "−" : ""}${Math.abs(Number(v)).toFixed(0)}%`;
    return num(v);
  }

  /** A page in one card: its name, what it covers, its headline figures, and what to ask it next. */
  function pageCard(d) {
    let sub = t("ai_pf_scope_" + d.tab);
    if (d.date_from && d.date_to) sub += ` · ${dateText(d.date_from)} – ${dateText(d.date_to)}`;
    const card = cardShell("page", tabName(d.tab), sub);
    if ((d.stats || []).length) {
      const grid = el("div", "pai-pstats");
      d.stats.forEach((s) => {
        const tile = el("div", "pai-pstat");
        tile.appendChild(el("p", "pai-pstat-v", statText(s)));
        tile.appendChild(el("p", "pai-pstat-k", t("ai_pf_" + s.k, { year: s.year })));
        grid.appendChild(tile);
      });
      card.appendChild(grid);
    }
    if ((d.steps || []).length) {
      const flow = el("ol", "pai-flow");
      d.steps.forEach((k) => flow.appendChild(el("li", "", t("ai_pf_step_" + k))));
      card.appendChild(flow);
    }
    // The page on screen already has its chips in the row under the chat: the card only carries another page's.
    if (d.tab !== currentTab()) {
      const chips = [];
      if (d.asked) chips.push({ label: t("ai_open_page", { page: tabName(d.tab) }), send: t("ai_open_cmd", { page: tabName(d.tab) }) });
      pageTips(d.tab, chips.length ? 2 : 3).forEach((s) => chips.push({ label: s, send: s }));
      card.appendChild(renderChips(chips));
    }
    return card;
  }

  function booksRowName(by, key) {
    const k = String(key);
    if (k === "other_tail") return t("ai_other");
    if (by === "category") return k === "0" ? t("cat_red") : t("category_n", { n: k });
    if (by === "digits") return I18n.digitsLabel(k);
    if (by === "pattern") return I18n.pattern(k);
    if (by === "kind") return I18n.kind(k);
    return k;
  }

  /** The ownership books: a figure, ranked bars, or columns over time. Counts only: the books have no prices. */
  function booksCard(res, show, live) {
    const src = res.source || "stock";
    const by = res.by || "total";
    const what = t("ai_bk_" + src);
    let sub = src === "stock" ? t("ai_bk_no_dates") : t("ai_bk_range", { from: dateText(res.date_from), to: dateText(res.date_to) });
    if (by === "total") {
      const title = res.repeat ? t("ai_bk_repeat") : res.year ? t("ai_bk_in_year", { what, year: res.year }) : what;
      if (res.repeat) sub = t("ai_bk_repeat_sub", { n: num(res.plates_moved) });
      else if (res.year && res.partial) sub = t("ai_bk_so_far", { to: dateText(res.date_to) });
      return figureCard("books", title, num(res.repeat ? res.repeat_n : res.total), sub, show);
    }
    const title = t("ai_bk_title_" + by, { what });
    if (res.year && by !== "month") sub = String(res.year) + (res.partial ? ` · ${t("ai_bk_so_far", { to: dateText(res.date_to) })}` : "");
    const card = cardShell("books", title, sub);
    let tableRows;
    if (by === "year" || by === "month") {
      const raw = res.points || [];
      const span = new Set(raw.map((p) => p.year)).size > 1;
      const pts = raw.map((p, i, arr) => ({
        label: by === "year" ? p.x : span ? `${monthShort(p.month)} ${String(p.year).slice(2)}` : monthShort(p.month),
        value: p.n,
        partial: by === "year" ? !!p.partial : i === arr.length - 1 && !!res.partial_last,
      }));
      card.appendChild(
        columns(pts, {
          fmt: (v) => num(v),
          fmtFull: (v) => num(v),
          aria: title,
          animate: live,
          partialNote: by === "year" ? "ai_bk_part_year" : "ai_so_far_month",
          tipLabel: (i) => (by === "year" ? raw[i].x : `${I18n.monthName(raw[i].month)} ${raw[i].year}`),
        })
      );
      tableRows = raw.map((p) => [by === "year" ? p.x : `${I18n.monthName(p.month)} ${p.year}`, num(p.n)]);
      withTable(card, tableRows, [t(by === "year" ? "ai_u_year_cap" : "ai_u_month_cap"), what]);
    } else {
      const rows = (res.rows || []).map((r) => ({
        label: booksRowName(by, r.key),
        value: r.n,
        valueText: num(r.n),
        extra: `${Math.round(r.share)}%`,
        title: `${booksRowName(by, r.key)} · ${num(r.n)}`,
      }));
      card.appendChild(hbars(rows, { animate: live }));
      withTable(card, (res.rows || []).map((r) => [booksRowName(by, r.key), num(r.n), `${r.share}%`]), [t("ai_dim_" + by + "_cap"), what, "%"]);
    }
    showButton(card, show);
    return card;
  }

  function renderCard(d, show, live) {
    if (!d || !d.type) return null;
    if (d.type === "page") return pageCard(d);
    if (d.type === "books") return booksCard(d, show, live);
    if (d.type === "trend") return trendCard(d, show, live);
    if (d.type === "breakdown") return breakdownCard(d, show, live);
    if (d.type === "top") return topCard(d, show, live);
    if (d.type === "history") return historyCard(d, show, live);
    if (d.type === "nights") return nightsCard(d, show, live);
    if (d.type === "compare") return compareCard(d, show, live);
    if (d.type === "pulse") return pulseCard(d, show, live);
    if (d.type === "estimate") return estimateCard(d, show);
    if (d.type === "guide" || d.type === "help") return guideCard(d);
    if (d.type === "catalog") return catalogCard(d, show);
    if (d.type === "count") return figureCard("count", d.title, num(d.n), d.sub, show);
    if (d.type === "summary") {
      return figureCard("summary", fileLabel(d.label) || t("ai_card_summary"), moneyShort(d.total), t("ai_summary_sub", { n: num(d.n_sales), avg: moneyShort(d.mean) }), show);
    }
    return null;
  }

  function cardsFrom(plan, results) {
    const out = [];
    (plan.tool_results || []).forEach((tr) => {
      if (!tr || !tr.ok || !tr.result) return;
      const r = tr.result;
      if (tr.name === "data.trend") out.push({ ...r, type: "trend" });
      else if (tr.name === "data.breakdown") out.push({ ...r, type: "breakdown" });
      else if (tr.name === "data.top_sales") out.push({ ...r, type: "top" });
      else if (tr.name === "data.compare_summary" && r.a && r.b) out.push({ ...r, ...(tr.args || {}), a: r.a, b: r.b, type: "compare" });
      else if (tr.name === "data.market_pulse" && r.n_now) out.push({ ...r, type: "pulse" });
      else if (tr.name === "data.books") out.push({ ...r, type: "books" });
      else if (tr.name === "data.estimate" && r.mid != null) {
        out.push({ type: "estimate", plate: r.number, plate_type: r.plate_type, category_id: r.category_id, low: r.low, mid: r.mid, high: r.high, as_of_mid: r.as_of ? r.as_of.mid : null, target_date: r.as_of ? r.as_of.date : null, your: r.your || null });
      } else if ((tr.name === "data.count_unsold" || tr.name === "data.count_sold") && r.total != null) {
        const plateQ = /^\d{1,5}$/.test(String((tr.args || {}).q || "")) ? String(tr.args.q) : "";
        if (plateQ && tr.name === "data.count_sold" && (r.sample || []).length) out.push({ type: "history", plate: plateQ, n: r.total, rows: r.sample });
        else out.push({ type: "count", n: r.total, title: t(tr.name === "data.count_unsold" ? "ai_card_unsold" : "ai_card_sold"), sub: sliceText(tr.args || {}) });
      } else if (tr.name === "data.market_summary" && r.n_sales) out.push({ type: "summary", label: r.label, n_sales: r.n_sales, total: r.total, mean: r.mean });
      else if (tr.name === "data.auction_catalog" && r.biggest_by_lots) {
        const asked = Number((tr.args || {}).limit) || 0;
        const askWhat = (tr.args || {}).ask || "";
        out.push({ type: "catalog", lots: r.biggest_by_lots, money: r.biggest_by_total, tied: r.lots_tied || 1, top: asked >= 2 ? r.top_by_total || [] : [], latest: askWhat === "latest" ? r.latest : null, count: askWhat === "count" ? r.n_auctions : null });
      }
    });
    (results || []).forEach((r) => {
      if (r && r.ok && r.name === "estimate.value" && r.result && r.result.mid != null) {
        out.push({ ...r.result, type: "estimate" });
      }
    });
    (plan.cards || []).forEach((c) => {
      if (c && c.type === "page") out.push(c); // a page's headline figures: on a page question, and when a turn opens a page
      else if (c && c.type === "estimate" && c.mid != null) out.push(c); // a price held against an estimate
      else if (c && c.type === "nights" && (c.rows || []).length) out.push(c); // a target held against the last auctions
    });
    return out;
  }

  /* ------------------------------------------------------------------ confirm (wizard) */

  function confirmCard() {
    const s = typeof App !== "undefined" ? App.getUiState().strategy || {} : {};
    const card = cardShell("confirm", t("ai_confirm_title"), "");
    const list = el("dl", "pai-pairs");
    const mix = s.kind_mix;
    [
      s.kind ? ["ai_confirm_kind", I18n.kind(s.kind)] : null,
      s.n_lots != null ? ["ai_confirm_lots", String(s.n_lots)] : null,
      s.kind === "all" && mix ? ["ai_confirm_split", `${I18n.kind("private")} ${mix.private || 0} · ${I18n.kind("classic")} ${mix.classic || 0} · ${I18n.kind("motorcycle")} ${mix.motorcycle || 0}`] : null,
      (s.prefer || []).length ? ["ai_confirm_patterns", s.prefer.map((p) => I18n.pattern(p)).join(", ")] : null,
      s.auction_date ? ["ai_confirm_date", dateText(s.auction_date)] : null,
      s.target_aed != null ? ["ai_confirm_target", money(s.target_aed)] : null,
    ]
      .filter(Boolean)
      .forEach(([k, v]) => {
        list.appendChild(el("dt", "", t(k + "_label")));
        list.appendChild(el("dd", "", v));
      });
    card.appendChild(list);
    const row = el("div", "pai-actions");
    const yes = el("button", "pai-btn is-primary", t("ai_confirm_yes"));
    const no = el("button", "pai-btn", t("ai_confirm_no"));
    yes.type = "button";
    no.type = "button";
    yes.addEventListener("click", () => {
      yes.disabled = no.disabled = true;
      sendText(t("ai_confirm_yes"));
    });
    no.addEventListener("click", () => {
      yes.disabled = no.disabled = true;
      sendText(t("ai_change_cmd"));
    });
    row.appendChild(yes);
    row.appendChild(no);
    card.appendChild(row);
    return card;
  }

  /* ------------------------------------------------------------------ transport */

  function stageText(ev) {
    if (!ev) return t("ai_stage_read");
    if (ev.stage === "fix") return t("ai_stage_fix");
    if (ev.stage === "data") {
      const key = "ai_data_" + String(ev.detail || "").replace(/^data\./, "");
      const what = t(key);
      return t("ai_stage_data", { what: what === key ? t("ai_data_market_summary") : what });
    }
    if (ev.stage === "model") return t("ai_stage_model");
    return t("ai_stage_read");
  }

  async function streamTurn(body, onStage) {
    const ac = typeof AbortController !== "undefined" ? new AbortController() : null;
    const timer = setTimeout(() => ac && ac.abort(), 55000);
    try {
      const r = await fetch("/api/assistant/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: ac ? ac.signal : undefined,
      });
      if (!r.ok) throw new Error("bad_status");
      let plan = null;
      let failure = null;
      const handle = (line) => {
        if (!line || !line.trim()) return;
        let ev;
        try {
          ev = JSON.parse(line);
        } catch (e) {
          return;
        }
        if (ev.type === "stage") onStage(ev);
        else if (ev.type === "plan") plan = ev.plan;
        else if (ev.type === "error") failure = ev.detail || "error";
      };
      if (r.body && r.body.getReader && typeof TextDecoder !== "undefined") {
        const reader = r.body.getReader();
        const dec = new TextDecoder();
        let buf = "";
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          let i;
          while ((i = buf.indexOf("\n")) >= 0) {
            handle(buf.slice(0, i));
            buf = buf.slice(i + 1);
          }
        }
        handle(buf);
      } else {
        (await r.text()).split("\n").forEach(handle);
      }
      if (failure) throw new Error(failure);
      if (!plan) throw new Error("no_plan");
      return plan;
    } finally {
      clearTimeout(timer);
    }
  }

  /* ------------------------------------------------------------------ one turn */

  const CHART_TOOLS = new Set(["data.trend", "data.breakdown", "data.top_sales", "data.compare_summary", "data.market_summary", "data.market_pulse", "data.books"]);
  // Answers the next short message can build on ("and 2024?", "only classics"): the charts, and counts.
  const FOLLOW_TOOLS = new Set([...CHART_TOOLS, "data.count_sold", "data.count_unsold"]);

  function setBusy(on) {
    sending = on;
    const send = $("ai-send");
    if (send) send.disabled = on;
    const win = $("ai-panel");
    if (win) win.classList.toggle("is-busy", on);
  }

  function hideWelcome() {
    const w = document.querySelector("#ai-log .pai-welcome");
    if (w) w.remove();
  }

  async function runTurn(raw, opts) {
    const text = String(raw || "").trim();
    if (!text || sending) return;
    setBusy(true);
    hideWelcome();
    clearPreview();
    const userRow = addUser(text, "");
    convo.push({ k: "user", text });
    history.push({ role: "user", content: text });
    if (history.length > 24) history = history.slice(-24);
    const ai = addAi(true);
    ai.think(t("ai_stage_read"));
    const ui = typeof App !== "undefined" ? App.getUiState() : {};
    const lqNow = liveQuery();
    if (lqNow) ui.last_query = { name: lqNow.name, args: lqNow.args || {} };
    const body = { messages: history, ui_state: ui, lang: I18n.get(), last_results: lastResults };
    if (opts && opts.topic) body.topic = opts.topic;
    let plan;
    try {
      plan = await streamTurn(body, (ev) => ai.think(stageText(ev)));
    } catch (err) {
      ai.stopThinking();
      ai.text(err && err.name === "AbortError" ? t("ai_err_slow") : t("ai_err_generic"), "is-error");
      ai.done();
      finish();
      return;
    }
    setOffline(false);
    if (plan.read_as) {
      setReadAs(userRow, plan.read_as);
      const last = convo[convo.length - 1];
      if (last && last.k === "user") last.readAs = plan.read_as;
    }
    const acts = plan.actions || [];
    let results = [];
    if (acts.length) {
      ai.think(t("ai_stage_act"));
      results = await execute(acts, (rs) => ai.steps(rs.filter((r) => r.ok && r.label && r.name !== "navigate").map((r) => r.label)));
      const shown = results.filter((r) => r.ok && r.label).map((r) => r.label);
      ai.steps(shown.length > 1 ? shown.filter((l, i) => i > 0 || !results[0] || results[0].name !== "navigate") : shown);
    }
    lastResults = results;
    ai.stopThinking();
    const failed = results.find((x) => !x.ok && x.name !== "strategy.set_lots");
    const help = (plan.cards || []).find((c) => c && c.type === "help");
    const cards = cardsFrom(plan, results);
    const line = String(plan.reply || plan.ask || "").trim();
    const resultLine = results.map(resultCopy).filter(Boolean).join(" ");
    let spoken = "";
    if (help) {
      ai.card({ ...help, type: "guide", body: plan.reply || help.body }); // type last: the server's card says "help"
      spoken = plan.reply || help.body;
    } else if (resultLine && line.length < 48 && !plan.ask && !(plan.tool_results || []).length) {
      ai.text(resultLine);
      spoken = resultLine;
    } else if (line) {
      ai.text(line);
      spoken = line;
    } else if (resultLine) {
      ai.text(resultLine);
      spoken = resultLine;
    }
    if (failed) ai.text(failed.error || t("ai_err_generic"), "is-error");
    const show = plan.show || [];
    cards.forEach((c, i) => ai.card(c, i === 0 ? show : null));
    if (plan.confirm && !failed) {
      pendingAskKey = "confirm_build";
      ai.node(confirmCard());
    } else {
      pendingAskKey = String(plan.ask_key || "");
    }
    if (!help && plan.suggest) ai.chips(plan.suggest);
    if (!spoken && !failed && !cards.length && !plan.confirm) ai.text(t("ai_ack_done"));
    ai.meta({ source: plan.source, user: text, reply: spoken, tab: ui.tab, actions: acts.map((a) => a.name) });
    if (line) history.push({ role: "assistant", content: line });
    const chart = (plan.tool_results || []).find((tr) => tr.ok && FOLLOW_TOOLS.has(tr.name));
    const checked = (plan.cards || []).find((c) => c && c.type === "estimate");
    const priced = checked || ((results.find((r) => r && r.ok && r.name === "estimate.value" && r.result && r.result.mid != null) || {}).result);
    if (chart) lastQuery = { name: chart.name, args: chart.args || {}, years: (chart.result && chart.result.years) || [], tab: currentTab() };
    else if (priced && priced.plate) {
      lastQuery = { name: "estimate", args: { plate: String(priced.plate), plate_type: priced.plate_type, category_id: priced.category_id, checked: !!checked }, tab: currentTab() };
    }
    else if (acts.length || (plan.tool_results || []).length || (plan.cards || []).length) lastQuery = null; // any other answer: the old follow-ups are stale
    ai.done();
    glow(results);
    announcedTab = currentTab();
    finish();
  }

  function finish() {
    setBusy(false);
    renderSuggestions();
    focusInput();
  }

  function sendText(text) {
    if (!open) setOpen(true);
    return runTurn(text);
  }

  function sendTopic(id, label) {
    return runTurn(label, { topic: id });
  }

  /* ------------------------------------------------------------------ live preview */

  let previewTimer = null;
  let previewAbort = null;
  let previewSeq = 0;

  function clearPreview() {
    const box = $("ai-preview");
    if (box) {
      box.textContent = "";
      box.hidden = true;
    }
    if (previewAbort) {
      try {
        previewAbort.abort();
      } catch (e) {
        /* ignore */
      }
    }
  }

  function paintPreview(data) {
    const box = $("ai-preview");
    if (!box) return;
    box.textContent = "";
    if (!data) {
      box.hidden = true;
      return;
    }
    let text = "";
    if (data.topic) text = t("ai_prev_topic", { title: data.topic.title });
    else {
      const acts = (data.actions || []).filter((a) => a.name !== "navigate" || (data.actions || []).length === 1);
      text = acts.slice(0, 2).map(previewLabel).filter(Boolean).join(" → ");
    }
    if (!text && !data.read_as) {
      box.hidden = true;
      return;
    }
    box.appendChild(icon(data.drawn ? "chart" : "enter"));
    if (data.read_as) box.appendChild(el("span", "pai-prev-fix", t("ai_prev_readas", { text: data.read_as })));
    if (text) box.appendChild(el("span", "", text));
    box.hidden = false;
  }

  function schedulePreview(input) {
    clearTimeout(previewTimer);
    const text = String(input.value || "").trim();
    if (text.length < 3) {
      paintPreview(null);
      return;
    }
    previewTimer = setTimeout(async () => {
      if (previewAbort) {
        try {
          previewAbort.abort();
        } catch (e) {
          /* ignore */
        }
      }
      previewAbort = typeof AbortController !== "undefined" ? new AbortController() : null;
      const seq = ++previewSeq;
      try {
        const ui = typeof App !== "undefined" ? App.getUiState() : {};
        if (liveQuery()) ui.last_query = { name: liveQuery().name, args: liveQuery().args || {} };
        const r = await fetch("/api/assistant/preview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text, ui_state: ui, lang: I18n.get() }),
          signal: previewAbort ? previewAbort.signal : undefined,
        });
        if (!r.ok || seq !== previewSeq || String(input.value || "").trim() !== text) return;
        paintPreview(await r.json());
      } catch (e) {
        /* typing on */
      }
    }, 160);
  }

  /* ------------------------------------------------------------------ suggestions */

  const TABS = { market: 1, odesk: 1, books: 1, book: 1, available: 1, marketplace: 1, pattern: 1, value: 1, compare: 1, own: 1 };
  const ASK_CHIPS = {
    kind: ["kind_private", "kind_classic", "kind_motorcycle", "kind_all"],
    n_lots: ["ai_chip_lots_20", "ai_chip_lots_40", "ai_chip_lots_80"],
    change_lots: ["ai_chip_lots_20", "ai_chip_lots_40", "ai_chip_keep"],
    prefer: ["pat_palindrome", "pat_repdigit", "ai_chip_pat_skip"],
    auction_date: ["ai_chip_date_next", "ai_chip_date_3m", "ai_chip_keep_date"],
    change_date: ["ai_chip_date_next", "ai_chip_date_3m", "ai_chip_keep_date"],
    target_aed: ["ai_chip_target_1m", "ai_chip_target_10m", "ai_chip_target_60m"],
    change_price: ["ai_chip_target_1m", "ai_chip_target_10m", "ai_chip_keep"],
    kind_mix: ["ai_chip_mix_10", "ai_chip_mix_20", "ai_chip_mix_30"],
    mix_private: ["ai_chip_mix_10", "ai_chip_mix_20", "ai_chip_mix_30"],
    mix_classic: ["ai_chip_mix_10", "ai_chip_mix_20", "ai_chip_mix_30"],
    mix_motorcycle: ["ai_chip_mix_10", "ai_chip_mix_20", "ai_chip_mix_30"],
    change_what: ["ai_change_pick_kind", "ai_change_pick_lots", "ai_change_pick_target"],
    confirm_build: ["ai_tip_strategy_3", "ai_change_cmd"],
    ambiguous_market: ["ai_chip_pick_market", "ai_chip_pick_strategy"],
    ambiguous_book: ["ai_chip_pick_book", "ai_chip_pick_strategy"],
    ambiguous_available: ["ai_chip_pick_unsold", "ai_chip_pick_strategy"],
    compare_need_two: ["ai_tip_compare_1", "ai_tip_compare_2", "ai_tip_compare_3"],
    lot_range: ["ai_chip_lots_20", "ai_chip_lots_40", "ai_chip_lots_80"],
  };

  function currentTab() {
    const tab = typeof App !== "undefined" ? App.getUiState().tab : "";
    return TABS[tab] ? tab : "market";
  }

  /** Next steps after a chart: another year that has sales, another slice, another measure. Never what is already shown. */
  function followTips(lq) {
    const args = lq.args || {};
    if (lq.name === "data.books") {
      const src = args.source || "stock";
      const by = args.by || "total";
      const dims = (src === "transfers" ? ["category", "digits", "kind"] : ["category", "digits", "pattern"]).filter((d) => d !== by);
      const time = by === "month" || by === "year";
      const out = [];
      if (time) {
        out.push(t(by === "month" ? "ai_fu_by_year" : "ai_fu_by_month"));
        out.push(t("ai_fu_by_category"));
        out.push(t(src === "grants" ? "ai_fu_src_transfers" : "ai_fu_src_grants"));
      } else {
        dims.slice(0, 2).forEach((d) => out.push(t("ai_fu_by_" + d)));
        if (by !== "kind") out.push(t(src === "stock" ? "ai_fu_src_grants" : src === "grants" ? "ai_fu_src_stock" : "ai_fu_src_grants"));
        if (src !== "stock" && out.length < 3) out.push(t("ai_fu_by_month"));
      }
      return out.slice(0, 3);
    }
    if (lq.name === "estimate") {
      // after a price: is a price fair, and the plate's own record
      const p = args.plate;
      return [args.checked ? null : t("ai_fu_fair"), p ? t("ai_fu_sold_before", { plate: p }) : null, p ? t("ai_fu_unsold_now", { plate: p }) : null].filter(Boolean);
    }
    const plateQ = /^\d{1,5}$/.test(String(args.q || "")) ? String(args.q) : "";
    if (plateQ && (lq.name === "data.count_sold" || lq.name === "data.count_unsold")) {
      // one plate's record: price it, and the other book
      return [t("ai_fu_estimate_plate", { plate: plateQ }), t(lq.name === "data.count_sold" ? "ai_fu_unsold_now" : "ai_fu_sold_before", { plate: plateQ })];
    }
    if (lq.name === "data.count_unsold") {
      // the unsold list has no dates: another kind, a length, a pattern
      return [args.plate_type === "classic" ? t("ai_fu_all_plates") : t("ai_fu_classic"), args.digits ? null : t("ai_fu_4digit"), args.pattern ? null : t("ai_fu_palindromes")].filter(Boolean);
    }
    const years = (lq.years || []).map(Number);
    const year = Number(args.year) || 0;
    let other = 0;
    if (year) other = years.includes(year - 1) ? year - 1 : years.includes(year + 1) ? year + 1 : 0;
    else if (years.length) other = years[years.length - 1];
    const yearTip = other ? t("ai_fu_year", { year: other }) : null;
    if (lq.name === "data.count_sold") {
      // a count of sales: another year, the same plates over time, and the biggest of them. One month a year
      // splits by year (every December), never by month.
      return [yearTip, t(year && !args.month ? "ai_fu_split_month" : "ai_fu_split_year"), t("ai_fu_top5")].filter(Boolean);
    }
    const sliced = (args.plate_type && args.plate_type !== "all") || args.pattern || args.digits || args.category_id || args.channel;
    const sliceTip = sliced ? t("ai_fu_all_plates") : t(lq.name === "data.compare_summary" ? "ai_fu_palindromes" : "ai_fu_classic");
    const metric = args.metric || "aed";
    const metricTip = metric === "n" ? t("ai_fu_money") : t("ai_fu_count");
    let out;
    if (lq.name === "data.trend") out = [t(args.by === "year" ? "ai_fu_by_month" : "ai_fu_by_year"), yearTip, sliceTip];
    else if (lq.name === "data.compare_summary") out = [sliced ? t("ai_fu_all_plates") : t("ai_fu_classic"), args.digits ? null : t("ai_fu_4digit"), sliced ? null : t("ai_fu_palindromes")];
    else if (lq.name === "data.breakdown") out = metric === "avg" ? [t("ai_fu_total"), yearTip, t("ai_fu_count")] : [metricTip, yearTip, t("ai_fu_avg")];
    else if (lq.name === "data.market_pulse") out = [sliced ? t("ai_fu_all_plates") : t("ai_fu_classic"), args.digits ? null : t("ai_fu_4digit")];
    else if (lq.name === "data.market_summary") out = [yearTip, sliceTip];
    else out = [yearTip, sliceTip];
    return out.filter(Boolean);
  }

  /** The chart the next follow-up refers to, only while its page is still the one on screen. */
  function liveQuery() {
    if (!lastQuery) return null;
    if (lastQuery.tab && lastQuery.tab !== currentTab()) return null;
    return lastQuery;
  }

  function stateTips() {
    if (pendingAskKey && ASK_CHIPS[pendingAskKey]) return ASK_CHIPS[pendingAskKey].map((k) => t(k));
    const lq = liveQuery();
    if (lq) return followTips(lq);
    return pageTips(currentTab(), 3);
  }

  function renderSuggestions() {
    const row = $("ai-tips-row");
    const box = $("ai-tips");
    if (!row || !box) return;
    row.textContent = "";
    if (sending) {
      box.hidden = true;
      return;
    }
    stateTips().forEach((text) => {
      const b = el("button", "pai-tip", text);
      b.type = "button";
      b.addEventListener("click", () => sendText(text));
      row.appendChild(b);
    });
    box.hidden = !row.childElementCount;
  }

  /* ------------------------------------------------------------------ welcome and restore */

  function firstName() {
    try {
      const u = typeof Session !== "undefined" && Session.get ? Session.get() : null;
      return u && u.name ? String(u.name).trim().split(/\s+/)[0] : "";
    } catch (e) {
      return "";
    }
  }

  function renderWelcome() {
    const log = logEl();
    if (!log) return;
    log.textContent = "";
    const box = el("div", "pai-welcome");
    const name = firstName();
    box.appendChild(el("p", "pai-welcome-title", name ? t("ai_welcome_name", { name }) : t("ai_welcome")));
    box.appendChild(el("p", "pai-welcome-sub", t("ai_welcome_sub")));
    const list = el("div", "pai-starters");
    pageTips(currentTab(), 4).forEach((text) => {
      const b = el("button", "pai-starter");
      b.type = "button";
      b.appendChild(el("span", "", text));
      b.appendChild(icon("arrow"));
      b.addEventListener("click", () => sendText(text));
      list.appendChild(b);
    });
    box.appendChild(list);
    log.appendChild(box);
  }

  function restore() {
    const log = logEl();
    if (!log) return;
    log.textContent = "";
    if (!convo.length) {
      renderWelcome();
      return;
    }
    convo.forEach((rec) => {
      if (rec.k === "user") addUser(rec.text, rec.readAs);
      else if (rec.k === "div") addDivider(rec.text);
      else if (rec.k === "ai") {
        const ai = addAi(false);
        if (rec.steps) ai.steps(rec.steps);
        (rec.parts || []).forEach((p) => {
          if (p.t === "text") ai.text(p.text, p.cls);
          else if (p.t === "card") ai.card(p.data, p.show);
          else if (p.t === "chips") ai.chips(p.items);
          else if (p.t === "meta") ai.meta(p.info);
        });
      }
    });
    pin();
  }

  function newChat() {
    convo = [];
    history = [];
    lastResults = [];
    lastQuery = null;
    pendingAskKey = "";
    save();
    renderWelcome();
    renderSuggestions();
    focusInput();
  }

  /* ------------------------------------------------------------------ window chrome */

  function setOffline(on) {
    online = !on;
    paintPresence();
  }

  async function ping() {
    try {
      const r = await fetch("/api/assistant/health");
      const h = r.ok ? await r.json() : null;
      modelName = h && h.mode === "ollama" && !h.degraded ? String(h.model || "") : "";
      setOffline(!h);
      const tools = await fetch("/api/assistant/tools");
      if (tools.ok) {
        const data = await tools.json();
        TOOL_NAMES.clear();
        (data.tools || []).forEach((x) => TOOL_NAMES.add(x.name));
      }
    } catch (e) {
      setOffline(true);
    }
  }

  function paintPresence() {
    const chip = $("ai-presence");
    if (!chip) return;
    chip.classList.toggle("is-on", online);
    chip.textContent = online ? t("ai_online") : t("ai_offline_chip");
  }

  function paintTitles() {
    [
      ["ai-new", "ai_new_chat"],
      ["ai-close", "ai_close"],
      ["ai-expand", expanded ? "ai_shrink" : "ai_expand"],
    ].forEach(([id, key]) => {
      const b = $(id);
      if (b) {
        b.title = t(key);
        b.setAttribute("aria-label", t(key));
      }
    });
    const launch = $("ai-launch");
    if (launch) launch.title = `${t("ai_name")} · ${isMac ? "⌘K" : "Ctrl K"}`;
  }

  function focusInput() {
    const input = $("ai-input");
    if (input && open && !("ontouchstart" in window)) input.focus();
  }

  function autosize(input) {
    input.style.height = "auto";
    input.style.height = Math.min(120, input.scrollHeight) + "px";
  }

  function setExpanded(next) {
    expanded = !!next;
    const win = $("ai-panel");
    if (win) win.classList.toggle("is-wide", expanded);
    const btn = $("ai-expand");
    if (btn) btn.setAttribute("aria-pressed", expanded ? "true" : "false");
    paintTitles();
    pin();
  }

  function setOpen(next) {
    open = !!next;
    const win = $("ai-panel");
    const btn = $("ai-launch");
    if (win) {
      win.hidden = !open;
      win.classList.toggle("is-open", open);
    }
    if (btn) {
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      btn.classList.toggle("is-on", open);
    }
    if (!open) {
      if (btn) btn.focus();
      return;
    }
    I18n.applyDom();
    ping();
    if (!restored) {
      restored = true;
      restore();
    }
    announcedTab = announcedTab || currentTab();
    renderSuggestions();
    pin();
    focusInput();
  }

  function onTab(tab) {
    const name = TABS[tab] ? tab : currentTab();
    if (lastQuery && lastQuery.tab && lastQuery.tab !== name) {
      lastQuery = null;
      save();
    }
    if (!open || sending) {
      announcedTab = name;
      renderSuggestions();
      return;
    }
    renderSuggestions();
    if (name === announcedTab || !convo.length) {
      announcedTab = name;
      return;
    }
    announcedTab = name;
    const text = t("ai_now_on", { page: tabName(name) });
    addDivider(text);
    convo.push({ k: "div", text });
    save();
  }

  function onState() {
    if (!sending) renderSuggestions();
  }

  function onLang() {
    paintPresence();
    paintTitles();
    renderSuggestions();
    if (open && !convo.length) renderWelcome();
  }

  function bind() {
    load();
    const launch = $("ai-launch");
    const form = $("ai-form");
    const input = $("ai-input");
    if (launch) launch.addEventListener("click", () => setOpen(!open));
    const close = $("ai-close");
    if (close) close.addEventListener("click", () => setOpen(false));
    const expand = $("ai-expand");
    if (expand) expand.addEventListener("click", () => setExpanded(!expanded));
    const fresh = $("ai-new");
    if (fresh) fresh.addEventListener("click", newChat);
    if (form && input) {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        const val = input.value;
        input.value = "";
        autosize(input);
        form.classList.remove("has-text");
        runTurn(val);
      });
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
          e.preventDefault();
          if (form.requestSubmit) form.requestSubmit();
          else form.dispatchEvent(new Event("submit", { cancelable: true }));
        } else if (e.key === "ArrowUp" && !input.value) {
          const last = [...convo].reverse().find((c) => c.k === "user");
          if (last) {
            e.preventDefault();
            input.value = last.text;
            autosize(input);
            schedulePreview(input);
          }
        }
      });
      input.addEventListener("input", () => {
        autosize(input);
        form.classList.toggle("has-text", !!input.value.trim());
        schedulePreview(input);
      });
    }
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && String(e.key).toLowerCase() === "k") {
        e.preventDefault();
        if (!open) setOpen(true);
        else focusInput();
        return;
      }
      if (e.key === "Escape" && open) setOpen(false);
    });
    if (typeof I18n.onChange === "function") I18n.onChange(onLang);
    paintPresence();
    paintTitles();
  }

  return {
    init: bind,
    open: () => setOpen(true),
    close: () => setOpen(false),
    ask: (text) => sendText(text),
    onTab,
    onState,
  };
})();

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => Assistant.init());
else Assistant.init();
