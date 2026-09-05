const Strategy = (() => {
  const MIN_TARGET = 50000;
  const MAX_TARGET = 500000000;
  const MIN_LOTS = 8;
  const MAX_LOTS = 80;
  const MAX_SEED = 2147483646;
  const t = (k, v) => I18n.t(k, v);

  let bound = false;
  let lastPayload = null;
  let hintTimer = 0;
  let inflight = false;
  let facesReady = false;
  let step = 0;
  const STEP_COUNT = 3;

  function showStep(n) {
    step = Math.max(0, Math.min(STEP_COUNT - 1, Number(n) || 0));
    document.querySelectorAll(".sk-step").forEach((el) => {
      const i = Number(el.getAttribute("data-step"));
      const on = i === step;
      el.hidden = !on;
      el.classList.toggle("is-on", on);
    });
    document.querySelectorAll("#strategy-progress .sk-dot").forEach((btn) => {
      const i = Number(btn.getAttribute("data-step"));
      btn.classList.toggle("is-on", i === step);
      btn.classList.toggle("is-done", i < step);
      btn.disabled = i > step;
      if (i === step) btn.setAttribute("aria-current", "step");
      else btn.removeAttribute("aria-current");
    });
    const back = $("strategy-back");
    const next = $("strategy-next");
    const go = $("strategy-go");
    if (back) back.hidden = step === 0;
    if (next) next.hidden = step === STEP_COUNT - 1;
    if (go) go.hidden = step !== STEP_COUNT - 1;
    if (step >= 1) scheduleHint();
  }

  function yearBounds() {
    const y = new Date().getFullYear();
    return { min: y - 1, max: y + 2 };
  }

  function pad2(n) {
    return String(n).padStart(2, "0");
  }

  function money(n) {
    const v = Math.round(Number(n) || 0);
    const num = v.toLocaleString("en-AE");
    return t("money_aed", { n: num });
  }

  function parseTarget(raw) {
    const cleaned = String(raw || "").replace(/,/g, "").replace(/\s/g, "").trim();
    if (!cleaned || !/^\d+$/.test(cleaned)) return NaN;
    return Number(cleaned);
  }

  function formatTarget(n) {
    if (!Number.isInteger(n)) return "";
    return n.toLocaleString("en-AE");
  }

  function caretDigitOffset(value, pos) {
    return String(value || "")
      .slice(0, pos)
      .replace(/[^\d]/g, "").length;
  }

  function caretFromDigits(value, digitsBefore) {
    if (digitsBefore <= 0) return 0;
    let seen = 0;
    const s = String(value || "");
    for (let i = 0; i < s.length; i += 1) {
      if (/\d/.test(s[i])) {
        seen += 1;
        if (seen >= digitsBefore) return i + 1;
      }
    }
    return s.length;
  }

  function selectedMonth() {
    const box = $("strategy-months");
    return Number((box && box.dataset.month) || new Date().getMonth() + 1);
  }

  function selectedYear() {
    const el = $("strategy-year");
    return Number((el && el.dataset.year) || new Date().getFullYear());
  }

  function syncDate() {
    const el = $("strategy-date");
    if (!el) return;
    el.value = `${selectedYear()}-${pad2(selectedMonth())}-01`;
  }

  function setKind(kind) {
    const next = kind || "all";
    $("strategy-type").value = next;
    document.querySelectorAll("#strategy-kinds .sk-pick").forEach((btn) => {
      const on = btn.dataset.kind === next;
      btn.classList.toggle("is-on", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }

  function setMonth(month) {
    const m = Number(month);
    const box = $("strategy-months");
    if (!box || !Number.isInteger(m) || m < 1 || m > 12) return;
    box.dataset.month = String(m);
    box.querySelectorAll(".sk-month").forEach((btn) => {
      const on = Number(btn.dataset.month) === m;
      btn.classList.toggle("is-on", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
    syncDate();
  }

  function setYear(year) {
    const bounds = yearBounds();
    let y = Number(year);
    if (!Number.isInteger(y)) y = new Date().getFullYear();
    y = Math.min(bounds.max, Math.max(bounds.min, y));
    const el = $("strategy-year");
    el.dataset.year = String(y);
    el.textContent = String(y);
    $("strategy-year-prev").disabled = y <= bounds.min;
    $("strategy-year-next").disabled = y >= bounds.max;
    syncDate();
  }

  function setLots(n) {
    let v = Number(n);
    if (!Number.isInteger(v)) v = 40;
    v = Math.min(MAX_LOTS, Math.max(MIN_LOTS, v));
    $("strategy-lots").value = String(v);
    $("strategy-lots-n").textContent = String(v);
    $("strategy-lots-down").disabled = v <= MIN_LOTS;
    $("strategy-lots-up").disabled = v >= MAX_LOTS;
  }

  function markPreset(n) {
    document.querySelectorAll("#strategy-presets .sk-chip").forEach((btn) => {
      btn.classList.toggle("is-on", Number(btn.dataset.aed) === n);
    });
  }

  function setTarget(n, keepCaret) {
    const el = $("strategy-target");
    if (!el || !Number.isInteger(n)) return;
    const before = keepCaret ? caretDigitOffset(el.value, el.selectionStart || 0) : null;
    el.value = formatTarget(n);
    markPreset(n);
    if (keepCaret && before != null && el === document.activeElement) {
      const pos = caretFromDigits(el.value, before);
      el.setSelectionRange(pos, pos);
    }
  }

  function fillMonths() {
    const box = $("strategy-months");
    if (!box) return;
    const keep = Number(box.dataset.month) || new Date().getMonth() + 1;
    box.innerHTML = "";
    for (let m = 1; m <= 12; m += 1) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "sk-month";
      btn.dataset.month = String(m);
      btn.textContent = I18n.monthName(m);
      box.appendChild(btn);
    }
    setMonth(keep);
  }

  function paintKindFaces() {
    if (facesReady || typeof plateFace !== "function") return;
    const faces = {
      private: plateFace({ plate_number: "888", plate_type: "private", category_id: 17 }, "nano"),
      classic: plateFace({ plate_number: "88", plate_type: "classic", category_id: 0 }, "nano"),
      motorcycle: plateFace({ plate_number: "7", plate_type: "motorcycle", category_id: 1 }, "nano"),
    };
    document.querySelectorAll(".sk-kind-face").forEach((el) => {
      const k = el.getAttribute("data-face");
      if (k === "all") {
        el.innerHTML = `<span class="sk-fan">${faces.private}${faces.classic}${faces.motorcycle}</span>`;
        return;
      }
      el.innerHTML = faces[k] || "";
    });
    facesReady = true;
  }

  function bindTarget() {
    const el = $("strategy-target");
    if (!el) return;
    el.addEventListener("input", () => {
      const digits = String(el.value || "").replace(/[^\d]/g, "");
      if (!digits) {
        el.value = "";
        markPreset(null);
        return;
      }
      const n = Number(digits);
      if (!Number.isInteger(n)) return;
      setTarget(n, true);
    });
    el.addEventListener("blur", () => {
      const n = parseTarget(el.value);
      if (Number.isInteger(n)) setTarget(n, false);
    });
  }

  function setErr(msg) {
    const el = $("strategy-err");
    if (el) el.textContent = msg || "";
  }

  function readForm() {
    const plateType = $("strategy-type").value || "all";
    syncDate();
    const auctionDate = ($("strategy-date") && $("strategy-date").value) || "";
    const target = parseTarget($("strategy-target").value);
    const lots = Number($("strategy-lots").value);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(auctionDate)) {
      throw new Error(t("strategy_bad_input"));
    }
    if (!Number.isInteger(target) || target < MIN_TARGET || target > MAX_TARGET) {
      throw new Error(t("strategy_bad_input"));
    }
    if (!Number.isInteger(lots) || lots < MIN_LOTS || lots > MAX_LOTS) {
      throw new Error(t("strategy_bad_input"));
    }
    return { plate_type: plateType, auction_date: auctionDate, target_aed: target, n_lots: lots };
  }

  async function fetchHint() {
    const type = ($("strategy-type") && $("strategy-type").value) || "all";
    syncDate();
    const auctionDate = ($("strategy-date") && $("strategy-date").value) || "";
    if (!/^\d{4}-\d{2}-\d{2}$/.test(auctionDate)) return;
    try {
      const data = await jget(
        `/api/strategy/hint?auction_date=${encodeURIComponent(auctionDate)}&plate_type=${encodeURIComponent(type)}`
      );
      const name = I18n.monthName(data.month);
      const n = (data.n_sales || 0).toLocaleString("en-AE");
      const moneyVal = money(data.median || 0);
      $("strategy-hint").textContent = data.thin
        ? t("strategy_hint_thin", { month: name, n })
        : t("strategy_hint", { month: name, n, money: moneyVal });
    } catch (err) {
      $("strategy-hint").textContent = "";
    }
  }

  function scheduleHint() {
    window.clearTimeout(hintTimer);
    hintTimer = window.setTimeout(fetchHint, 300);
  }

  function kindCell(r) {
    const kind = I18n.kind(r.plate_type);
    if (r.plate_type === "private") return `${kind} · ${I18n.categoryTitle(r.category_id)}`;
    return kind;
  }

  function renderMix(mix) {
    const box = $("strategy-mix");
    const byDigit = {};
    const byKind = {};
    (mix || []).forEach((m) => {
      byDigit[m.n_digits] = (byDigit[m.n_digits] || 0) + m.n;
      byKind[m.plate_type] = (byKind[m.plate_type] || 0) + m.n;
    });
    const chips = Object.keys(byDigit)
      .sort((a, b) => Number(a) - Number(b))
      .map((d) => `<span class="strategy-chip">${byDigit[d]}× ${I18n.digitsLabel(d)}</span>`);
    const kinds = Object.keys(byKind);
    if (kinds.length > 1) {
      kinds.forEach((k) => chips.push(`<span class="strategy-chip">${byKind[k]}× ${I18n.kind(k)}</span>`));
    }
    box.innerHTML = chips.join("");
  }

  function recapText(data) {
    const src = data || lastPayload;
    if (!src) return "";
    const date = String(src.auction_date || "");
    const parts = date.split("-");
    const year = parts[0] || "";
    const month = I18n.monthName(Number(parts[1]));
    return t("strategy_recap", {
      kind: I18n.kind(src.plate_type),
      month,
      year,
      target: money(src.target_aed),
      n: String(src.n_lots || (src.rows || []).length),
    });
  }

  function setBuilt(on, data) {
    const panel = $("panel-strategy");
    if (!panel) return;
    panel.classList.toggle("is-built", on);
    const recap = $("strategy-recap");
    const pack = $("strategy-pack");
    const list = $("strategy-list");
    const foot = $("strategy-foot");
    if (recap) recap.hidden = !on;
    if (pack) pack.hidden = !on;
    if (list) list.hidden = !on;
    if (foot) foot.hidden = !on;
    if (on && recap) $("strategy-recap-text").textContent = recapText(data);
    if (typeof syncFit === "function") syncFit();
  }

  function render(data) {
    lastPayload = data;
    setBuilt(true, data);
    $("strategy-tally").textContent = t("strategy_tally", {
      n: (data.rows || []).length.toLocaleString("en-AE"),
      mid: money(data.mid_total),
      target: money(data.target_aed),
    });
    const short = $("strategy-short");
    if (data.shortfall) {
      short.hidden = false;
      short.textContent = t("strategy_short", { mid: money(data.mid_total), target: money(data.target_aed) });
    } else {
      short.hidden = true;
      short.textContent = "";
    }
    renderMix(data.mix);
    $("strategy-pack").hidden = !(data.shortfall || (data.mix || []).length);
    const tb = document.querySelector("#strategy-table tbody");
    tb.innerHTML = (data.rows || [])
      .map(
        (r) => `<tr data-n="${r.plate_number}" data-t="${r.plate_type}" data-c="${r.category_id}">
        <td>${plateFace({ plate_number: r.plate_number, plate_type: r.plate_type, category_id: r.category_id })}</td>
        <td>${kindCell(r)}</td>
        <td class="sk-fig">${money(r.mid)}</td>
        <td class="sk-trend">${trendCell(r)}</td>
        <td class="strategy-why">${r.why || ""}</td>
      </tr>`
      )
      .join("");
    tb.querySelectorAll("tr").forEach((tr) => {
      tr.addEventListener("click", () => {
        document.querySelector('[data-tab="value"]').click();
        valuePlate(tr.dataset.n, tr.dataset.t, tr.dataset.c);
      });
    });
    $("strategy-again").disabled = false;
    $("strategy-export").disabled = false;
  }

  function setBusy(on) {
    inflight = on;
    $("strategy-go").disabled = on;
    $("strategy-next").disabled = on;
    $("strategy-back").disabled = on;
    $("strategy-again").disabled = on || !lastPayload;
    $("strategy-go").textContent = on ? t("strategy_go_wait") : t("strategy_go");
    const change = $("strategy-change");
    if (change) change.disabled = on;
  }

  async function build(seed) {
    setErr("");
    let fields;
    try {
      fields = readForm();
    } catch (err) {
      setErr(err.message || t("strategy_bad_input"));
      return;
    }
    const body = { ...fields, lang: I18n.get() };
    if (seed != null) body.seed = seed;
    setBusy(true);
    try {
      const data = await jpost("/api/strategy", body);
      render(data);
    } catch (err) {
      setErr(`${t("strategy_bad_input")} ${err.message || ""}`.trim());
    } finally {
      setBusy(false);
    }
  }

  function exportList() {
    if (!lastPayload) return;
    const q = new URLSearchParams({
      plate_type: lastPayload.plate_type,
      auction_date: lastPayload.auction_date,
      target_aed: String(lastPayload.target_aed),
      n_lots: String(lastPayload.n_lots),
      seed: String(lastPayload.seed),
      lang: I18n.get(),
    });
    const a = document.createElement("a");
    a.href = "/api/strategy/export?" + q.toString();
    a.click();
  }

  function bind() {
    if (bound) return;
    bound = true;
    paintKindFaces();
    const now = new Date();
    setYear(now.getFullYear());
    fillMonths();
    setMonth(now.getMonth() + 1);
    setLots(Number($("strategy-lots").value) || 40);
    setTarget(parseTarget($("strategy-target").value) || 5000000, false);
    bindTarget();

    $("strategy-form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      if (step !== STEP_COUNT - 1) {
        showStep(step + 1);
        return;
      }
      if (!inflight) build(null);
    });
    $("strategy-next").addEventListener("click", () => showStep(step + 1));
    $("strategy-back").addEventListener("click", () => showStep(step - 1));
    $("strategy-progress").addEventListener("click", (ev) => {
      const btn = ev.target.closest(".sk-dot");
      if (!btn || btn.disabled) return;
      showStep(btn.getAttribute("data-step"));
    });
    $("strategy-kinds").addEventListener("click", (ev) => {
      const btn = ev.target.closest(".sk-pick");
      if (!btn) return;
      setKind(btn.dataset.kind);
      scheduleHint();
    });
    $("strategy-months").addEventListener("click", (ev) => {
      const btn = ev.target.closest(".sk-month");
      if (!btn) return;
      setMonth(btn.dataset.month);
      scheduleHint();
    });
    $("strategy-year-prev").addEventListener("click", () => {
      setYear(selectedYear() - 1);
      scheduleHint();
    });
    $("strategy-year-next").addEventListener("click", () => {
      setYear(selectedYear() + 1);
      scheduleHint();
    });
    $("strategy-presets").addEventListener("click", (ev) => {
      const btn = ev.target.closest(".sk-chip");
      if (!btn) return;
      setTarget(Number(btn.dataset.aed), false);
    });
    $("strategy-lots-down").addEventListener("click", () => setLots(Number($("strategy-lots").value) - 1));
    $("strategy-lots-up").addEventListener("click", () => setLots(Number($("strategy-lots").value) + 1));
    $("strategy-again").addEventListener("click", () => {
      if (!lastPayload || inflight) return;
      const next = lastPayload.seed >= MAX_SEED ? 0 : lastPayload.seed + 1;
      build(next);
    });
    $("strategy-export").addEventListener("click", exportList);
    $("strategy-change").addEventListener("click", () => {
      if (inflight) return;
      setBuilt(false);
      $("strategy-tally").textContent = "";
      showStep(STEP_COUNT - 1);
    });
    $("strategy-again").disabled = true;
    $("strategy-export").disabled = true;
    showStep(0);
  }

  function load() {
    bind();
    paintKindFaces();
    showStep(step);
  }

  function refresh() {
    if (!bound) return;
    fillMonths();
    setKind($("strategy-type").value);
    setLots(Number($("strategy-lots").value) || 40);
    const n = parseTarget($("strategy-target").value);
    if (Number.isInteger(n)) setTarget(n, false);
    fetchHint();
    if (lastPayload && !inflight) build(lastPayload.seed);
  }

  return { load, refresh };
})();
