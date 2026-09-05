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

  const t = (k, v) => I18n.t(k, v);

  function $(id) {
    return document.getElementById(id);
  }

  function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
  }

  function storedLang() {
    try {
      return localStorage.getItem(LANG_KEY) || "";
    } catch (e) {
      return "";
    }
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

  function addMsg(role, text, extra) {
    const log = logEl();
    if (!log) return null;
    const wrap = document.createElement("div");
    wrap.className = `ai-msg is-${role}`;
    if (text) {
      const p = document.createElement("p");
      p.textContent = text;
      wrap.appendChild(p);
    }
    if (extra) wrap.appendChild(extra);
    log.appendChild(wrap);
    log.scrollTop = log.scrollHeight;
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
    log.scrollTop = log.scrollHeight;
    return row;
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
    const pretty =
      name === "strategy.set_kind" || name === "navigate"
        ? name === "strategy.set_kind"
          ? I18n.kind(String(val))
          : t("tab_" + (val === "pattern" ? "strategy" : val === "value" ? "estimate" : val === "book" ? "sales" : val === "available" ? "unsold" : val))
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
      "estimate.value": "ai_act_estimate",
      "data.meta": "ai_act_meta",
    };
    return t(keys[name] || "ai_executing", { value: pretty });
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
        return strat() ? strat().gotoStep(a.n) : { ok: false, error: t("ai_unsupported") };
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
      case "estimate.value":
        return App.estimate(a.number, a.plate_type, a.category_id);
      default:
        return { ok: false, error: t("ai_unsupported") };
    }
  }

  async function execute(actions) {
    const results = [];
    for (let i = 0; i < (actions || []).length; i += 1) {
      const a = actions[i];
      const row = addStatus(actionLabel(a), "run");
      try {
        const out = await runOne(a);
        if (out && out.ok === false) {
          setStatusRow(row, t("ai_failed", { msg: out.error || t("ai_unsupported") }), "fail");
          results.push({ name: a.name, ok: false, error: out.error });
          break;
        }
        setStatusRow(row, `${actionLabel(a)} ${t("ai_done")}`, "done");
        results.push({ name: a.name, ok: true, result: out && out.result });
        await sleep(90);
      } catch (err) {
        const msg = (err && err.message) || t("ai_unsupported");
        setStatusRow(row, t("ai_failed", { msg }), "fail");
        results.push({ name: a.name, ok: false, error: msg });
        break;
      }
    }
    lastResults = results;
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
    const ul = document.createElement("ul");
    const pats = (strat.prefer || []).map((p) => I18n.pattern(p)).join(", ");
    const rows = [
      strat.kind ? t("ai_confirm_kind", { value: I18n.kind(strat.kind) }) : "",
      strat.n_lots != null ? t("ai_confirm_lots", { value: String(strat.n_lots) }) : "",
      strat.auction_date ? t("ai_confirm_date", { value: strat.auction_date }) : "",
      strat.target_aed != null ? t("ai_confirm_target", { value: Number(strat.target_aed).toLocaleString("en-AE") }) : "",
      pats ? t("ai_confirm_patterns", { value: pats }) : "",
    ].filter(Boolean);
    rows.forEach((line) => {
      const li = document.createElement("li");
      li.textContent = line;
      ul.appendChild(li);
    });
    box.appendChild(ul);
    const actions = document.createElement("div");
    actions.className = "ai-confirm-actions";
    const yes = document.createElement("button");
    yes.type = "button";
    yes.className = "stamp";
    yes.textContent = t("ai_confirm_yes");
    yes.addEventListener("click", () => {
      confirmPending = false;
      sendText("Yes");
    });
    const no = document.createElement("button");
    no.type = "button";
    no.className = "paper-btn";
    no.textContent = t("ai_confirm_no");
    no.addEventListener("click", () => {
      confirmPending = false;
      $("ai-input") && $("ai-input").focus();
    });
    actions.appendChild(yes);
    actions.appendChild(no);
    box.appendChild(actions);
    return box;
  }

  function showToolFacts(toolResults) {
    (toolResults || []).forEach((tr) => {
      if (!tr || !tr.ok || !tr.result) return;
      const n = tr.result.total;
      if (n == null) return;
      const key = tr.name === "data.count_unsold" ? "ai_count_unsold" : "ai_count_sold";
      addMsg("assistant", t(key, { n: Number(n).toLocaleString("en-AE") }));
    });
  }

  function setOffline(on) {
    online = !on;
    const banner = $("ai-offline");
    const form = $("ai-form");
    if (banner) banner.hidden = !on;
    if (form) form.hidden = on;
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
    $("ai-send") && ($("ai-send").disabled = true);
    addMsg("user", raw);
    history.push({ role: "user", content: raw });
    if (history.length > 24) history = history.slice(-24);
    const think = addStatus(t("ai_thinking"), "run");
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
      });
      if (r.status === 503) {
        setStatusRow(think, t("ai_offline"), "fail");
        setOffline(true);
        return;
      }
      if (!r.ok) {
        const detail = await r.text();
        setStatusRow(think, t("ai_failed", { msg: detail.slice(0, 180) }), "fail");
        return;
      }
      const plan = await r.json();
      setStatusRow(think, t("ai_done"), "done");
      showToolFacts(plan.tool_results);
      const results = await execute(plan.actions || []);
      const failed = results.find((x) => !x.ok);
      if (plan.reply) addMsg("assistant", plan.reply);
      else if (plan.ask) addMsg("assistant", plan.ask);
      if (failed) addMsg("assistant", t("ai_failed", { msg: failed.error || "" }));
      if (plan.confirm && !failed) {
        confirmPending = true;
        addMsg("assistant", "", confirmCard());
      }
      if (plan.reply) history.push({ role: "assistant", content: plan.reply });
    } catch (err) {
      setStatusRow(think, t("ai_failed", { msg: (err && err.message) || "" }), "fail");
    } finally {
      sending = false;
      $("ai-send") && ($("ai-send").disabled = false);
      $("ai-input") && $("ai-input").focus();
    }
  }

  function paintGate() {
    const gate = $("ai-gate");
    const form = $("ai-form");
    if (!gate) return;
    gate.hidden = gated;
    if (form) form.hidden = !gated || !online;
  }

  function greet() {
    const log = logEl();
    if (log) log.innerHTML = "";
    addMsg("assistant", t("ai_greeting"));
    if (!gated) addMsg("assistant", t("ai_lang_prompt"));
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

  function setOpen(next) {
    open = !!next;
    const panel = $("ai-panel");
    const btn = $("ai-launch");
    if (panel) {
      panel.hidden = !open;
      panel.classList.toggle("is-open", open);
    }
    if (btn) {
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      btn.classList.toggle("is-on", open);
    }
    document.body.classList.toggle("ai-open", open);
    if (open) {
      I18n.applyDom();
      ping();
      if (!logEl() || !logEl().childElementCount) greet();
      const input = $("ai-input");
      if (input && gated && online) input.focus();
    }
  }

  function bind() {
    const launch = $("ai-launch");
    const close = $("ai-close");
    const form = $("ai-form");
    if (launch) launch.addEventListener("click", () => setOpen(!open));
    if (close) close.addEventListener("click", () => setOpen(false));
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
    const stored = storedLang();
    if (stored === "en" || stored === "ar") {
      gated = true;
      paintGate();
    } else {
      gated = false;
      paintGate();
    }
  }

  return { init: bind, open: () => setOpen(true), close: () => setOpen(false) };
})();

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => Assistant.init());
else Assistant.init();
