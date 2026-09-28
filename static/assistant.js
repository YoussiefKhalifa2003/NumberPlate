/** Floating copilot. Talks to /api/assistant/chat, runs typed actions on App / PatternPlan. */
const Assistant = (() => {
  const LANG_KEY = "plate-assistant-lang";
  const TOOL_NAMES = new Set();
  let open = false;
  let gated = false;
  let online = false;
  let sending = false;
  let history = [];
  let lastResults = [];
  let confirmPending = false;
  let announcedTab = "";
  let pendingAskKey = "";

  const t = (k, v) => I18n.t(k, v);

  function $(id) {
    return document.getElementById(id);
  }

  function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
  }

  function storeLang(lang) {
    try {
      localStorage.setItem(LANG_KEY, lang);
    } catch (e) {
      /* ignore */
    }
  }

  function logEl() {
    return $("ai-log");
  }

  function pinLog() {
    const log = logEl();
    if (!log) return;
    const go = () => {
      log.scrollTop = log.scrollHeight;
    };
    go();
    requestAnimationFrame(() => {
      go();
      requestAnimationFrame(go);
    });
  }

  function plateMark() {
    const el = document.createElement("span");
    el.className = "ai-avatar ai-face";
    el.setAttribute("aria-hidden", "true");
    el.innerHTML =
      '<svg viewBox="0 0 32 32" focusable="false">' +
      '<rect width="32" height="32" class="av-tile" />' +
      '<text x="16" y="20" class="av-mark">P</text>' +
      '<rect x="9" y="24" width="14" height="1.75" class="av-bar" />' +
      "</svg>";
    return el;
  }

  function addMsg(role, text, extra) {
    const log = logEl();
    if (!log) return null;
    if (!text && !extra) return null;
    const wrap = document.createElement("div");
    wrap.className = `ai-msg is-${role}`;
    let host = wrap;
    if (role === "assistant") {
      wrap.appendChild(plateMark());
      host = document.createElement("div");
      host.className = "ai-msg-body";
      wrap.appendChild(host);
    }
    if (text) {
      const body = document.createElement("div");
      body.className = "ai-bubble";
      const p = document.createElement("p");
      p.textContent = text;
      body.appendChild(p);
      host.appendChild(body);
    }
    if (extra) host.appendChild(extra);
    log.appendChild(wrap);
    pinLog();
    return wrap;
  }

  function addStatus(label, state) {
    const log = logEl();
    if (!log) return null;
    const row = document.createElement("div");
    row.className = `ai-status is-${state || "run"}`;
    row.setAttribute("aria-live", "polite");
    row.textContent = label;
    log.appendChild(row);
    pinLog();
    return row;
  }

  function startThinking() {
    const log = logEl();
    if (!log) return { setLine() {}, stop() {} };
    const wrap = document.createElement("div");
    wrap.className = "ai-msg is-assistant is-thinking";
    wrap.setAttribute("aria-live", "polite");
    wrap.setAttribute("aria-label", t("ai_thinking"));
    wrap.appendChild(plateMark());
    const host = document.createElement("div");
    host.className = "ai-msg-body";
    const card = document.createElement("div");
    card.className = "ai-think";
    const kicker = document.createElement("p");
    kicker.className = "ai-think-kicker";
    kicker.textContent = t("ai_thinking");
    const line = document.createElement("p");
    line.className = "ai-think-line";
    line.hidden = true;
    const dots = document.createElement("span");
    dots.className = "ai-think-dots";
    dots.setAttribute("aria-hidden", "true");
    for (let i = 0; i < 3; i += 1) dots.appendChild(document.createElement("i"));
    card.appendChild(kicker);
    card.appendChild(line);
    card.appendChild(dots);
    host.appendChild(card);
    wrap.appendChild(host);
    log.appendChild(wrap);
    pinLog();
    return {
      setLine(text) {
        const next = String(text || "").trim();
        if (!next) return;
        line.hidden = false;
        line.textContent = next;
        pinLog();
      },
      stop() {
        if (wrap.parentNode) wrap.parentNode.removeChild(wrap);
      },
    };
  }

  function setStatusRow(row, label, state) {
    if (!row) return;
    row.className = `ai-status is-${state}`;
    row.textContent = label;
  }

  function actionLabel(a) {
    const name = a && a.name;
    const val =
      a.kind ||
      a.tab ||
      a.n ||
      a.amount_aed ||
      a.date ||
      a.number ||
      a.q ||
      (a.patterns && a.patterns.join(", ")) ||
      "";
    const mixBits = ["private", "classic", "motorcycle"]
      .filter((k) => a && Number.isInteger(a[k]))
      .map((k) => `${I18n.kind(k)} ${a[k]}`)
      .join(" · ");
    const pretty =
      name === "strategy.set_kind_mix" && mixBits
        ? mixBits
        : name === "strategy.set_kind" || name === "navigate"
          ? name === "strategy.set_kind"
            ? I18n.kind(String(val))
            : tabName(val)
          : val === ""
            ? ""
            : typeof val === "number"
              ? val.toLocaleString("en-AE")
              : String(val);
    const keys = {
      navigate: "ai_act_navigate",
      set_language: "ai_act_set_language",
      "strategy.set_kind": "ai_act_set_kind",
      "strategy.set_kind_mix": "ai_act_set_kind_mix",
      "strategy.set_lots": "ai_act_set_lots",
      "strategy.set_patterns": "ai_act_set_patterns",
      "strategy.set_target": "ai_act_set_target",
      "strategy.set_date": "ai_act_set_date",
      "strategy.go_step": "ai_act_go_step",
      "strategy.build_list": "ai_act_build",
      "strategy.export_list": "ai_act_export",
      "unsold.search": "ai_act_unsold",
      "sold.search": "ai_act_sold",
      "market.filter": "ai_act_market",
      "estimate.value": "ai_act_estimate",
      "compare.show": "ai_act_compare",
      "prefs.save": "ai_act_prefs_save",
      "prefs.apply": "ai_act_prefs_apply",
      "prefs.clear": "ai_act_prefs_clear",
      "data.meta": "ai_act_meta",
    };
    const shown = name === "compare.show" ? compareLabel(a) : pretty;
    return t(keys[name] || "ai_executing", { value: shown });
  }

  function sideLabel(s) {
    if (!s) return "";
    const bits = [];
    if (s.auction != null) bits.push(t("ai_side_auction", { n: s.auction, year: s.year }));
    else if (s.year != null) bits.push(String(s.year));
    if (s.channel) bits.push(I18n.channel(s.channel));
    return bits.join(" ");
  }

  function compareLabel(a) {
    if (!a) return "";
    return `${sideLabel(a.a)} ${t("ai_vs")} ${sideLabel(a.b)}`.trim();
  }

  // One compact chip per finished action; the whole turn shares a single status line.
  function doneLabel(a) {
    const keys = {
      navigate: "ai_did_navigate",
      set_language: "ai_did_set_language",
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
      "data.meta": "ai_did_meta",
    };
    const name = a && a.name;
    if (!keys[name]) return "";
    let value = "";
    if (name === "navigate") value = tabName(a.tab);
    else if (name === "compare.show") value = compareLabel(a);
    else if (name === "estimate.value" && a.date) value = formatConfirmDate(a.date);
    else if (name === "strategy.set_kind") value = I18n.kind(String(a.kind || ""));
    else if (name === "strategy.set_kind_mix") {
      value = ["private", "classic", "motorcycle"]
        .filter((k) => Number.isInteger(a[k]))
        .map((k) => `${I18n.kind(k)} ${a[k]}`)
        .join(" · ");
    } else if (name === "strategy.set_lots") value = String(a.n || "");
    else if (name === "strategy.set_target") value = money(a.amount_aed);
    else if (name === "strategy.set_date") value = formatConfirmDate(a.date);
    else if (name === "strategy.go_step") value = String(a.n || "");
    return t(keys[name], { value });
  }

  // A filter action with no reply from the planner still owes the user the count.
  // One sentence per reporting action, in the order they ran, so a multi-step turn reads as one reply.
  function resultCopy(r) {
    if (!r || !r.ok || !r.result) return "";
    if (r.name === "unsold.search" || r.name === "sold.search") {
      if (r.result.total == null) return "";
      const n = Number(r.result.total);
      return n === 0 ? t("ai_search_zero") : t("ai_search_n", { n: n.toLocaleString(loc()) });
    }
    if (r.name === "market.filter") return t("ai_market_now", { view: marketView(r.result) });
    if (r.name === "compare.show" && r.result.a && r.result.b) {
      const c = r.result;
      return t("ai_compare_now", {
        a: fileLabel(c.a.label),
        na: I18n.saleCount(c.a.n_sales),
        ma: money(c.a.mean != null ? c.a.mean : c.a.median),
        b: fileLabel(c.b.label),
        nb: I18n.saleCount(c.b.n_sales),
        mb: money(c.b.mean != null ? c.b.mean : c.b.median),
      });
    }
    if (r.name === "estimate.value" && r.result.mid != null) {
      if (r.result.as_of_mid != null) {
        return t("ai_estimate_asof", {
          plate: r.result.plate,
          mid: money(r.result.mid),
          when: formatConfirmDate(r.result.target_date),
          asof: money(r.result.as_of_mid),
        });
      }
      return t("ai_estimate_now", { plate: r.result.plate, mid: money(r.result.mid) });
    }
    return "";
  }

  function searchCopy(results) {
    const list = results || [];
    const seen = new Set();
    const parts = [];
    // Keep the last result per action name, in run order.
    [...list].reverse().forEach((r) => {
      if (!r || seen.has(r.name)) return;
      seen.add(r.name);
      const line = resultCopy(r);
      if (line) parts.unshift(line);
    });
    return parts.join(" ");
  }

  function marketView(v) {
    const parts = [
      v.year === "all" || v.year == null ? t("all_years") : String(v.year),
      v.month ? I18n.monthName(Number(v.month)) : "",
      I18n.kind(v.plate_type || "all"),
      v.digits ? t("digit_" + v.digits) : "",
      v.channel ? I18n.channel(v.channel) : "",
      v.pattern ? I18n.pattern(v.pattern) : "",
      t("ai_market_by", { value: t("group_" + (v.group_by || "digits")) }),
      v.metric === "n" ? t("ai_market_count") : t("ai_market_money"),
    ];
    return parts.filter(Boolean).join(" · ");
  }

  function loc() {
    return I18n.get() === "ar" ? "ar-AE" : "en-AE";
  }

  function money(n) {
    return t("money_aed", { n: Number(n || 0).toLocaleString(loc()) });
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

  function tabName(tab) {
    const map = { pattern: "strategy", value: "estimate", book: "sales", available: "unsold" };
    return t("tab_" + (map[tab] || tab));
  }

  function failCopy(a, err) {
    if (err) return String(err);
    if (a && a.name === "strategy.set_lots") return t("ai_err_lots");
    if (a && a.name === "strategy.set_kind_mix") return t("ai_err_split");
    if (a && (a.name === "unsold.search" || a.name === "sold.search")) return t("ai_err_search");
    return t("ai_err_generic");
  }

  function formatConfirmDate(iso) {
    const s = String(iso || "");
    if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
    const y = Number(s.slice(0, 4));
    const m = Number(s.slice(5, 7));
    const d = Number(s.slice(8, 10));
    if (!m || !d) return s;
    const month = I18n.monthName(m);
    return I18n.get() === "ar" ? `${d} ${month} ${y}` : `${month} ${d}, ${y}`;
  }

  async function runOne(a) {
    if (!a || !a.name) return { ok: false, error: t("ai_unsupported") };
    if (TOOL_NAMES.size && !TOOL_NAMES.has(a.name) && !String(a.name).startsWith("data.")) {
      return { ok: false, error: t("ai_unsupported") };
    }
    const strat = () => (typeof PatternPlan !== "undefined" && PatternPlan.api ? PatternPlan.api : null);
    if (String(a.name).startsWith("strategy.")) {
      const st = typeof App !== "undefined" ? App.getUiState() : {};
      if (st.tab !== "pattern") {
        App.showTab("pattern");
        await sleep(60);
      }
    }
    switch (a.name) {
      case "navigate":
        return App.showTab(a.tab);
      case "set_language":
        return App.setLanguage(a.lang);
      case "strategy.set_kind":
        return strat() ? strat().setKind(a.kind) : { ok: false, error: t("ai_unsupported") };
      case "strategy.set_kind_mix":
        return strat() ? strat().setKindMix({ private: a.private, classic: a.classic, motorcycle: a.motorcycle }) : { ok: false, error: t("ai_unsupported") };
      case "strategy.set_lots":
        return strat() ? strat().setLots(a.n) : { ok: false, error: t("ai_unsupported") };
      case "strategy.set_patterns":
        return strat() ? strat().setPrefer(a.patterns) : { ok: false, error: t("ai_unsupported") };
      case "strategy.set_target":
        return strat() ? strat().setTarget(a.amount_aed) : { ok: false, error: t("ai_unsupported") };
      case "strategy.set_date":
        return strat() ? strat().setDate(a.date) : { ok: false, error: t("ai_unsupported") };
      case "strategy.go_step":
        return strat() ? strat().gotoStep(a.n, a.section) : { ok: false, error: t("ai_unsupported") };
      case "strategy.build_list":
        return strat() ? await strat().build() : { ok: false, error: t("ai_unsupported") };
      case "strategy.export_list":
        return strat() ? strat().exportList() : { ok: false, error: t("ai_unsupported") };
      case "unsold.search":
        return App.searchUnsold({ plate_type: a.plate_type, digits: a.digits, q: a.q });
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
          reset: a.reset,
        });
      case "estimate.value":
        return App.estimate(a.number, a.plate_type, a.category_id, a.date);
      case "compare.show":
        return App.compare({ a: a.a, b: a.b, plate_type: a.plate_type, digits: a.digits, pattern: a.pattern });
      case "prefs.save":
        return App.prefsSave({
          kind: a.kind,
          digits: a.digits,
          patterns: a.patterns,
          category_id: a.category_id,
          budget_aed: a.budget_aed,
          target_date: a.target_date,
        });
      case "prefs.apply":
        return App.prefsApply(a.tab);
      case "prefs.clear":
        return App.prefsClear();
      default:
        return { ok: false, error: t("ai_unsupported") };
    }
  }

  function guessTab(text) {
    const fold = String(text || "")
      .replace(/[أإآ]/g, "ا")
      .replace(/ة/g, "ه")
      .toLowerCase();
    const token = fold.replace(/[!?.،,]+$/g, "").trim();
    if (/(بيع|sell).{0,24}(مزاد|auction)/.test(fold) || /ابي ابيع|ارغب في بيع|اود بيع|want to sell/.test(fold)) {
      if (!/السوق|market|ماركت|تحليل|analysis/.test(fold)) return "pattern";
    }
    if (/^(المزاد|مزاد|auction|the auction)$/.test(token)) return "pattern";
    if (/خطوات|استعداد المزاد|auction strategy|\bstrategy\b/.test(fold)) return "pattern";
    if (/ownership|mulkiya|mulkia|owning|الملكيه|ملكيه|تملك/.test(fold)) return "own";
    if (/غير المباع|unsold/.test(fold)) return "available";
    if (/مبيعات سابق|past sales/.test(fold)) return "book";
    if (/تقدير|estimate|valuat/.test(fold)) return "value";
    if (/مقارن|compare/.test(fold)) return "compare";
    if (/السوق|\bmarket\b|ماركت|تحليل|\banalysis\b/.test(fold)) return "market";
    return "";
  }

  function goNamedTab(text) {
    const dest = guessTab(text);
    if (dest && typeof App !== "undefined" && App.showTab) App.showTab(dest);
    return dest;
  }

  async function execute(actions, userText) {
    const results = [];
    const list = actions || [];
    const done = [];
    const row = list.length ? addStatus(actionLabel(list[0]), "run") : null;
    for (let i = 0; i < list.length; i += 1) {
      const a = list[i];
      setStatusRow(row, actionLabel(a), "run");
      try {
        const out = await runOne(a);
        if (out && out.ok === false) {
          const msg = failCopy(a, out.error);
          const skipLots = a.name === "strategy.set_lots";
          results.push({ name: a.name, ok: false, error: msg });
          if (skipLots) continue;
          setStatusRow(row, msg, "fail");
          break;
        }
        done.push(doneLabel(a));
        results.push({ name: a.name, ok: true, result: out && out.result });
        await sleep(90);
      } catch (err) {
        const msg = failCopy(a, err && err.message);
        setStatusRow(row, msg, "fail");
        results.push({ name: a.name, ok: false, error: msg });
        break;
      }
    }
    if (row && done.length) {
      const blocked = results.some((r) => !r.ok && r.name !== "strategy.set_lots");
      if (!blocked) setStatusRow(row, done.filter(Boolean).join(" · ") + " ✓", "done");
    }
    lastResults = results;
    const api = typeof PatternPlan !== "undefined" ? PatternPlan.api : null;
    const wanted = goNamedTab(userText);
    const leftWizard =
      (wanted && wanted !== "pattern") ||
      results.some((r, i) => r.ok && r.name === "navigate" && list[i] && list[i].tab && list[i].tab !== "pattern");
    const openedWizard =
      !leftWizard &&
      (results.some((r) => r.ok && String(r.name).startsWith("strategy.")) ||
        results.some((r, i) => r.ok && r.name === "navigate" && list[i] && list[i].tab === "pattern"));
    if (api && openedWizard) {
      try {
        if (!results.some((r) => r.ok && r.name === "strategy.go_step")) {
          api.gotoStep(api.firstIncompleteStep());
        }
      } catch (e) {
        /* keep current step */
      }
    }
    return results;
  }

  function confirmCard() {
    const strat = typeof App !== "undefined" ? (App.getUiState().strategy || {}) : {};
    const box = document.createElement("div");
    box.className = "ai-confirm";
    const h = document.createElement("p");
    h.className = "ai-confirm-title";
    h.textContent = t("ai_confirm_title");
    box.appendChild(h);
    const grid = document.createElement("dl");
    grid.className = "ai-confirm-grid";
    const pats = (strat.prefer || []).map((p) => I18n.pattern(p)).join(", ");
    const mix = strat.kind_mix;
    let split = "";
    if (strat.kind === "all" && mix) {
      split = `${I18n.kind("private")} ${mix.private || 0} · ${I18n.kind("classic")} ${mix.classic || 0} · ${I18n.kind("motorcycle")} ${mix.motorcycle || 0}`;
    }
    const dateLabel = formatConfirmDate(strat.auction_date);
    const rows = [
      strat.kind ? ["ai_confirm_kind", I18n.kind(strat.kind)] : null,
      strat.n_lots != null ? ["ai_confirm_lots", String(strat.n_lots)] : null,
      split ? ["ai_confirm_split", split] : null,
      pats ? ["ai_confirm_patterns", pats] : null,
      dateLabel ? ["ai_confirm_date", dateLabel] : null,
      strat.target_aed != null
        ? ["ai_confirm_target", money(strat.target_aed)]
        : null,
    ].filter(Boolean);
    rows.forEach(([key, value]) => {
      const dt = document.createElement("dt");
      dt.textContent = t(key + "_label");
      const dd = document.createElement("dd");
      dd.textContent = value;
      grid.appendChild(dt);
      grid.appendChild(dd);
    });
    box.appendChild(grid);
    const actions = document.createElement("div");
    actions.className = "ai-confirm-actions";
    const yes = document.createElement("button");
    yes.type = "button";
    yes.className = "stamp";
    yes.textContent = t("ai_confirm_yes");
    yes.addEventListener("click", () => {
      confirmPending = false;
      yes.disabled = true;
      no.disabled = true;
      sendText(t("ai_confirm_yes"));
    });
    const no = document.createElement("button");
    no.type = "button";
    no.className = "paper-btn";
    no.textContent = t("ai_confirm_no");
    no.addEventListener("click", () => {
      confirmPending = false;
      yes.disabled = true;
      no.disabled = true;
      sendText(t("ai_change_cmd"));
    });
    actions.appendChild(yes);
    actions.appendChild(no);
    box.appendChild(actions);
    return box;
  }

  function showToolFacts(toolResults, reply) {
    const said = String(reply || "");
    (toolResults || []).forEach((tr) => {
      if (!tr || !tr.ok || !tr.result) return;
      const n = tr.result.total;
      if (n == null) return;
      const num = Number(n).toLocaleString("en-AE");
      if (said.includes(num) || said.includes(String(n))) return;
      const key = tr.name === "data.count_unsold" ? "ai_count_unsold" : "ai_count_sold";
      addMsg("assistant", t(key, { n: num }));
    });
  }

  function setOffline(on) {
    online = !on;
    const banner = $("ai-offline");
    const form = $("ai-form");
    if (banner) banner.hidden = !on;
    if (form) form.hidden = on || !gated;
    paintPresence();
    renderTips();
  }

  async function ping() {
    try {
      const r = await fetch("/api/assistant/health");
      if (!r.ok) {
        setOffline(true);
        return false;
      }
      setOffline(false);
      const tools = await fetch("/api/assistant/tools");
      if (tools.ok) {
        const data = await tools.json();
        TOOL_NAMES.clear();
        (data.tools || []).forEach((x) => TOOL_NAMES.add(x.name));
      }
      return true;
    } catch (e) {
      setOffline(true);
      return false;
    }
  }

  async function sendText(text) {
    const raw = String(text || "").trim();
    if (!raw || sending) return;
    sending = true;
    pendingAskKey = "";
    $("ai-send") && ($("ai-send").disabled = true);
    addMsg("user", raw);
    history.push({ role: "user", content: raw });
    if (history.length > 24) history = history.slice(-24);
    const think = startThinking();
    let spoke = false;
    const say = (msg) => {
      if (!msg) return null;
      const wrap = addMsg("assistant", msg);
      if (wrap) spoke = true;
      return wrap;
    };
    const ac = typeof AbortController !== "undefined" ? new AbortController() : null;
    const watchdog = setTimeout(() => {
      try {
        if (ac) ac.abort();
      } catch (e) {
        /* ignore */
      }
    }, 55000);
    try {
      const ui = typeof App !== "undefined" ? App.getUiState() : {};
      const r = await fetch("/api/assistant/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          messages: history,
          ui_state: ui,
          lang: I18n.get(),
          last_results: lastResults,
        }),
        signal: ac ? ac.signal : undefined,
      });
      clearTimeout(watchdog);
      if (r.status === 503) {
        think.stop();
        say(t("ai_offline"));
        setOffline(true);
        return;
      }
      if (!r.ok) {
        think.stop();
        await r.text();
        say(t("ai_err_generic"));
        return;
      }
      const plan = await r.json();
      if ((plan.actions || []).length) think.setLine(actionLabel(plan.actions[0]));
      const results = await execute(plan.actions || [], raw);
      think.stop();
      showToolFacts(plan.tool_results, plan.reply || plan.ask);
      const failed = results.find((x) => !x.ok);
      const lastAsst = [...history].reverse().find((m) => m.role === "assistant");
      const line = String(plan.reply || plan.ask || "").trim();
      const repeat = lastAsst && line && line === String(lastAsst.content || "").trim();
      let wrap = null;
      if (line && !repeat) {
        wrap = plan.reply ? say(plan.reply) : say(plan.ask);
      } else if (!line && !failed) say(searchCopy(results));
      if (failed) say(failed.error || t("ai_err_generic"));
      if (plan.confirm && !failed) {
        confirmPending = true;
        pendingAskKey = "confirm_build";
        addMsg("assistant", "", confirmCard());
      } else {
        pendingAskKey = String(plan.ask_key || "");
      }
      if (line && !repeat) history.push({ role: "assistant", content: line });
    } catch (err) {
      think.stop();
      say(err && err.name === "AbortError" ? t("ai_err_slow") : t("ai_err_generic"));
    } finally {
      clearTimeout(watchdog);
      think.stop();
      if (!spoke) {
        const dest = goNamedTab(raw);
        const nowKey = {
          market: "ai_now_market",
          pattern: "ai_now_pattern",
          value: "ai_now_value",
          book: "ai_now_book",
          available: "ai_now_available",
          compare: "ai_now_compare",
          own: "ai_now_own",
        }[dest];
        say(nowKey ? t(nowKey) : t("ai_ack_done"));
      }
      sending = false;
      $("ai-send") && ($("ai-send").disabled = false);
      renderTips();
      $("ai-input") && $("ai-input").focus();
    }
  }

  const TABS = {
    market: true,
    odesk: true,
    books: true,
    book: true,
    available: true,
    pattern: true,
    value: true,
    compare: true,
    own: true,
  };

  const ASK_CHIPS = {
    kind: ["kind_private", "kind_classic", "kind_motorcycle", "kind_all"],
    n_lots: ["ai_chip_lots_20", "ai_chip_lots_40", "ai_chip_lots_80", "ai_chip_keep"],
    change_lots: ["ai_chip_lots_20", "ai_chip_lots_40", "ai_chip_lots_80", "ai_chip_keep"],
    prefer: ["pat_palindrome", "pat_repdigit", "pat_round", "ai_chip_pat_skip"],
    auction_date: ["ai_chip_date_next", "ai_chip_date_3m", "ai_chip_keep_date"],
    change_date: ["ai_chip_date_next", "ai_chip_date_3m", "ai_chip_keep_date"],
    target_aed: ["ai_chip_target_1m", "ai_chip_target_10m", "ai_chip_target_60m", "ai_chip_keep"],
    change_price: ["ai_chip_target_1m", "ai_chip_target_10m", "ai_chip_target_60m", "ai_chip_keep"],
    kind_mix: ["ai_chip_mix_10", "ai_chip_mix_20", "ai_chip_mix_30"],
    mix_private: ["ai_chip_mix_10", "ai_chip_mix_20", "ai_chip_mix_30"],
    mix_classic: ["ai_chip_mix_10", "ai_chip_mix_20", "ai_chip_mix_30"],
    mix_motorcycle: ["ai_chip_mix_10", "ai_chip_mix_20", "ai_chip_mix_30"],
    change_what: [
      "ai_change_pick_kind",
      "ai_change_pick_lots",
      "ai_change_pick_pattern",
      "ai_change_pick_date",
      "ai_change_pick_target",
    ],
    confirm_build: ["ai_tip_strategy_3", "ai_change_cmd"],
    ambiguous_market: ["ai_chip_pick_market", "ai_chip_pick_strategy"],
    ambiguous_book: ["ai_chip_pick_book", "ai_chip_pick_strategy"],
    ambiguous_available: ["ai_chip_pick_unsold", "ai_chip_pick_strategy"],
    compare_need_two: ["ai_tip_compare_1", "ai_tip_compare_2", "ai_tip_compare_3"],
    prefs_what: ["ai_chip_pref_priv4", "ai_chip_pref_class3", "ai_chip_pref_pal"],
    lot_range: ["ai_chip_lots_20", "ai_chip_lots_40", "ai_chip_lots_80"],
    exact_only: ["ai_tip_unsold_2"],
  };

  function currentTab() {
    const tab = typeof App !== "undefined" ? App.getUiState().tab : "";
    return TABS[tab] ? tab : "market";
  }

  function strategyTips(s) {
    const st = s || {};
    if (st.stale && st.built) return ["ai_chip_rebuild", "ai_change_cmd", "ai_chip_export"];
    if (st.built) return ["ai_change_cmd", "ai_chip_change_target", "ai_chip_export"];
    const step = Number(st.step) || 1;
    if (step <= 1) {
      if (!st.kind) return ["kind_private", "kind_classic", "kind_motorcycle", "kind_all"];
      if (!st.lots_committed) return ["ai_chip_lots_20", "ai_chip_lots_40", "ai_chip_lots_80"];
      return ["kind_private", "ai_chip_lots_30", "ai_tip_strategy_3"];
    }
    if (step === 2) return ["pat_palindrome", "pat_repdigit", "pat_round", "ai_chip_pat_skip"];
    if (step === 3) return ["ai_chip_target_60m", "ai_chip_date_oct", "ai_tip_strategy_3"];
    return ["ai_tip_strategy_1", "ai_tip_strategy_2", "ai_tip_strategy_3"];
  }

  function marketTips(m) {
    const v = m || {};
    const filtered = (v.plate_type && v.plate_type !== "all") || v.digits || (v.year && v.year !== "all") || v.channel || v.pattern || v.month;
    if (filtered) return ["ai_tip_market_compare_year", "ai_tip_save_pref", "ai_chip_reset"];
    return ["ai_tip_market_1", "ai_tip_market_2", "ai_tip_market_3"];
  }

  function estimateTips(e) {
    const v = e || {};
    if (v.last) {
      const keys = [];
      if (!v.last.target_date) keys.push("ai_tip_estimate_asof");
      keys.push("ai_tip_estimate_compare_channel");
      keys.push("ai_tip_save_pref");
      return keys.slice(0, 3);
    }
    return ["ai_tip_estimate_1", "ai_tip_estimate_2", "ai_tip_estimate_3"];
  }

  function listTips(f, tab) {
    const v = f || {};
    const filtered = Boolean(v.q || v.auction || v.year || v.channel || v.pattern || v.digits);
    if (tab === "available") {
      if (filtered) return ["ai_chip_how_many", "ai_tip_save_pref", "ai_tip_unsold_2"];
      return ["ai_tip_unsold_1", "ai_tip_unsold_2", "ai_tip_unsold_3"];
    }
    if (filtered) return ["ai_chip_sort_price", "ai_chip_how_many", "ai_tip_save_pref"];
    return ["ai_tip_sold_1", "ai_tip_sold_2", "ai_tip_sold_3"];
  }

  function compareTips(c) {
    const v = c || {};
    const has = (s) => s && Object.keys(s).length > 0;
    if (has(v.a) && has(v.b)) return ["ai_tip_compare_swap", "ai_chip_only_classic", "ai_chip_only_4"];
    return ["ai_tip_compare_1", "ai_tip_compare_2", "ai_tip_compare_3"];
  }

  function stateTips(tab, st) {
    const s = st || {};
    let keys;
    if (pendingAskKey && ASK_CHIPS[pendingAskKey]) keys = [...ASK_CHIPS[pendingAskKey]];
    else if (tab === "pattern") keys = strategyTips(s.strategy);
    else if (tab === "market") keys = marketTips(s.market);
    else if (tab === "value") keys = estimateTips(s.estimate);
    else if (tab === "book") keys = listTips(s.book, "book");
    else if (tab === "available") keys = listTips(s.unsold, "available");
    else if (tab === "compare") keys = compareTips(s.compare);
    else if (tab === "own") keys = ["ai_tip_own_1", "ai_tip_own_2", "ai_tip_own_3"];
    else if (tab === "books") keys = ["ai_tip_books_1", "ai_tip_books_2", "ai_tip_books_3"];
    else if (tab === "odesk") keys = ["ai_tip_odesk_1", "ai_tip_odesk_2", "ai_tip_odesk_3"];
    else keys = ["ai_tip_market_1", "ai_tip_market_2", "ai_tip_market_3"];
    if (
      s.prefs &&
      Object.keys(s.prefs).length &&
      tab !== "compare" &&
      !pendingAskKey &&
      !keys.includes("ai_tip_use_prefs")
    ) {
      keys = keys.slice(0, -1).concat("ai_tip_use_prefs");
    }
    return keys;
  }

  function tabCopy(kind) {
    const tab = currentTab();
    const key = (kind === "now" ? "ai_now_" : "ai_here_") + tab;
    const line = t(key);
    return line && line !== key ? line : t("ai_greeting");
  }

  function hereCopy() {
    return tabCopy("here");
  }

  function nowCopy() {
    return tabCopy("now");
  }

  function renderTips() {
    const box = $("ai-tips");
    const row = $("ai-tips-row");
    if (!box || !row) return;
    if (!gated || !online || sending) {
      box.hidden = true;
      return;
    }
    const tab = currentTab();
    const st = typeof App !== "undefined" ? App.getUiState() : {};
    const keys = stateTips(tab, st);
    row.innerHTML = "";
    keys.forEach((k) => {
      const text = t(k);
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "ai-tip";
      chip.textContent = text;
      chip.addEventListener("click", () => sendText(text));
      row.appendChild(chip);
    });
    box.hidden = !keys.length;
  }

  function onState() {
    renderTips();
  }

  function sayHere(text) {
    if (!text) return;
    if (addMsg("assistant", text)) history.push({ role: "assistant", content: text });
  }

  // User (or the copilot) landed on another screen: say so, and refresh the chips.
  function onTab(tab) {
    const name = TABS[tab] ? tab : currentTab();
    renderTips();
    if (!open || !gated) return;
    if (sending) {
      announcedTab = name;
      return;
    }
    if (name === announcedTab) return;
    announcedTab = name;
    sayHere(nowCopy());
  }

  function paintPresence() {
    const chip = $("ai-presence");
    if (!chip) return;
    chip.classList.toggle("is-on", online);
    chip.classList.toggle("is-off", !online);
    chip.textContent = online ? t("ai_online") : t("ai_offline_chip");
  }

  function onLang(lang) {
    renderTips();
    paintPresence();
    const expand = $("ai-expand");
    if (expand) expand.setAttribute("aria-label", t(expanded ? "ai_shrink" : "ai_expand"));
    if (!open || !gated || sending) return;
    if (history.some((m) => m.role === "user")) sayHere(t("ai_lang_switched"));
  }

  function paintGate() {
    const gate = $("ai-gate");
    const form = $("ai-form");
    if (!gate) return;
    gate.hidden = gated;
    if (form) form.hidden = !gated || !online;
    renderTips();
  }

  function greet() {
    const log = logEl();
    if (log) log.innerHTML = "";
    history = [];
    lastResults = [];
    announcedTab = currentTab();
    gated = true;
    addMsg("assistant", t("ai_hello"));
    addMsg("assistant", hereCopy());
  }

  function pickLang(lang) {
    gated = true;
    storeLang(lang);
    App.setLanguage(lang);
    I18n.applyDom();
    paintGate();
    greet();
    ping();
  }

  let expanded = false;

  function relayout() {
    requestAnimationFrame(() => {
      window.dispatchEvent(new Event("resize"));
    });
  }

  function setExpanded(next) {
    expanded = !!next;
    const panel = $("ai-panel");
    const btn = $("ai-expand");
    if (panel) panel.classList.toggle("is-wide", expanded);
    if (btn) {
      btn.setAttribute("aria-pressed", expanded ? "true" : "false");
      btn.setAttribute("aria-label", t(expanded ? "ai_shrink" : "ai_expand"));
    }
    relayout();
    pinLog();
  }

  function setOpen(next) {
    open = !!next;
    const panel = $("ai-panel");
    const btn = $("ai-launch");
    if (!open) setExpanded(false);
    if (panel) {
      panel.hidden = !open;
      panel.classList.toggle("is-open", open);
    }
    if (btn) {
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      btn.classList.toggle("is-on", open);
    }
    document.body.classList.toggle("ai-open", open);
    relayout();
    if (open) {
      I18n.applyDom();
      ping();
      if (!logEl() || !logEl().childElementCount) greet();
      else onTab(currentTab());
      renderTips();
      pinLog();
      const input = $("ai-input");
      if (input && gated && online) input.focus();
    }
  }

  function bind() {
    const launch = $("ai-launch");
    const close = $("ai-close");
    const expand = $("ai-expand");
    const form = $("ai-form");
    try {
      sessionStorage.removeItem("plate-assistant-pos");
    } catch (e) {
      /* ignore */
    }
    if (launch) launch.addEventListener("click", () => setOpen(!open));
    if (close) close.addEventListener("click", () => setOpen(false));
    if (expand) expand.addEventListener("click", () => setExpanded(!expanded));
    document.querySelectorAll("[data-ai-lang]").forEach((btn) => {
      btn.addEventListener("click", () => pickLang(btn.getAttribute("data-ai-lang")));
    });
    if (form) {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        const input = $("ai-input");
        const val = input ? input.value : "";
        if (input) input.value = "";
        sendText(val);
      });
    }
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && open) setOpen(false);
    });
    // Language follows the page. The buttons still switch the page, then the chatbot.
    gated = true;
    paintGate();
    if (typeof I18n.onChange === "function") I18n.onChange(onLang);
  }

  return {
    init: bind,
    open: () => setOpen(true),
    close: () => setOpen(false),
    onTab,
    onState,
  };
})();

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => Assistant.init());
else Assistant.init();
