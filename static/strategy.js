const MIN_TARGET = 50000;
const MAX_TARGET = 500000000;
const MIN_LOTS = 8;
const MAX_LOTS = 80;
const MAX_SEED = 2147483646;
const CSV_PATTERNS = ["palindrome", "repdigit", "round", "sequence", "paired", "year", "run"];
const KINDS = ["all", "private", "classic", "motorcycle"];
const KIND_RANK = { private: 0, classic: 1, motorcycle: 2 };

function createPlanner(cfg) {
  const t = (k, v) => I18n.t(k, v);
  const mode = cfg.mode;
  const el = (key) => $(cfg[key]);

  let bound = false;
  let lastPayload = null;
  let hintTimer = 0;
  let inflight = false;
  let facesReady = false;
  let maxStep = 1;
  let viewStep = 1;
  let innerOpen = false;
  let built = false;
  const pager = Boolean(cfg.pager);

  function yearBounds() {
    const y = new Date().getFullYear();
    return { min: y - 1, max: y + 2 };
  }

  function pad2(n) {
    return String(n).padStart(2, "0");
  }

  function money(n) {
    const v = Math.round(Number(n) || 0);
    return t("money_aed", { n: v.toLocaleString("en-AE") });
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

  function selectedDate() {
    const node = el("date");
    const v = String((node && node.value) || "").slice(0, 10);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(v)) return null;
    const y = Number(v.slice(0, 4));
    const m = Number(v.slice(5, 7));
    const d = Number(v.slice(8, 10));
    if (!Number.isInteger(y) || !Number.isInteger(m) || !Number.isInteger(d)) return null;
    if (m < 1 || m > 12 || d < 1 || d > 31) return null;
    return { iso: v, y, m, d };
  }

  function dateBounds() {
    const y = yearBounds();
    return { min: `${y.min}-01-01`, max: `${y.max}-12-31` };
  }

  function paintDateFace() {
    const dt = selectedDate();
    const dayEl = el("dateDay");
    const monthEl = el("dateMonth");
    const yearEl = el("dateYear");
    if (!dayEl || !monthEl || !yearEl) return;
    if (!dt) {
      dayEl.textContent = "—";
      monthEl.textContent = t("strategy_pick_date");
      yearEl.textContent = "";
      return;
    }
    dayEl.textContent = String(dt.d);
    monthEl.textContent = I18n.monthName(dt.m);
    yearEl.textContent = String(dt.y);
  }

  function setDate(iso) {
    const node = el("date");
    if (!node) return;
    const b = dateBounds();
    node.min = b.min;
    node.max = b.max;
    const v = String(iso || "").slice(0, 10);
    if (/^\d{4}-\d{2}-\d{2}$/.test(v)) {
      node.value = v < b.min ? b.min : v > b.max ? b.max : v;
    }
    paintDateFace();
    setErr("");
  }

  function reduceMotion() {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function reveal(node, scroll) {
    if (!node) return false;
    const wasHidden = node.hidden;
    if (wasHidden) {
      node.hidden = false;
      node.classList.add("is-in");
      if (!reduceMotion()) {
        node.classList.remove("sk-just-in");
        void node.offsetWidth;
        node.classList.add("sk-just-in");
        node.addEventListener("animationend", () => node.classList.remove("sk-just-in"), { once: true });
      }
    } else {
      node.classList.add("is-in");
    }
    if (scroll && wasHidden) {
      window.requestAnimationFrame(() => {
        node.scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "center" });
      });
    }
    return wasHidden;
  }

  function kindReady() {
    return KINDS.includes(el("type").value);
  }

  function dateReady() {
    return !!selectedDate();
  }

  function targetReady() {
    return Number.isInteger(parseTarget(el("target").value));
  }

  function patternReady() {
    const box = el("prefer");
    if (!box) return true;
    return [...box.querySelectorAll("[data-pat].is-on")].length > 0;
  }

  function stepCard(n) {
    const page = el("page");
    if (!page) return null;
    if (n === 4) return el("preview");
    return page.querySelector(`.sk-setup [data-step="${n}"]`);
  }

  function lotsReady() {
    const sum = splitSum();
    if (sum != null) return sum >= MIN_LOTS && sum <= MAX_LOTS;
    const n = Number(el("lots") && el("lots").value);
    return Number.isInteger(n) && n >= MIN_LOTS && n <= MAX_LOTS;
  }

  function stepReady(n) {
    if (pager && mode === "pattern") {
      if (n <= 1) return kindReady() && lotsReady();
      if (n === 2) return stepReady(1) && patternReady();
      if (n === 3) return stepReady(2) && dateReady() && targetReady();
      return built;
    }
    if (pager && mode === "mix") {
      if (n <= 1) return kindReady();
      if (n === 2) return stepReady(1) && dateReady() && targetReady();
      if (n === 3) return stepReady(2) && lotsReady();
      return built;
    }
    if (n <= 1) return mode === "pattern" ? patternReady() : kindReady();
    if (n === 2) return stepReady(1) && dateReady() && targetReady();
    if (n === 3) {
      if (mode === "pattern") return stepReady(2) && kindReady() && lotsReady();
      return stepReady(2) && lotsReady();
    }
    return built;
  }

  function nextIssue() {
    if (pager && mode === "mix") {
      if (viewStep === 1 && !kindReady()) return t("strategy_need_kind");
      if (viewStep === 2) {
        if (!dateReady()) return t("strategy_need_month");
        if (!targetReady()) return t("strategy_need_target");
      }
      if (viewStep === 3 && !lotsReady()) return t("strategy_bad_input");
      return "";
    }
    if (pager && mode === "pattern") {
      if (viewStep === 1) {
        if (!kindReady()) return t("strategy_need_kind");
        if (!lotsReady()) return t("strategy_bad_input");
      }
      if (viewStep === 2 && !patternReady()) return t("pattern_need");
      if (viewStep === 3) {
        if (!targetReady()) return t("strategy_need_target");
        if (!dateReady()) return t("strategy_need_month");
      }
      return "";
    }
    if (viewStep === 1) {
      if (mode === "pattern" && !patternReady()) return t("pattern_need");
      if (mode === "mix" && !kindReady()) return t("strategy_need_kind");
    }
    if (viewStep === 2) {
      if (!targetReady()) return t("strategy_need_target");
      if (!dateReady()) return t("strategy_need_month");
    }
    if (viewStep === 3) {
      if (mode === "pattern" && !kindReady()) return t("strategy_need_kind");
      if (!lotsReady()) return t("strategy_bad_input");
    }
    return "";
  }

  function gotoStep(n) {
    const next = Number(n);
    if (!Number.isInteger(next) || next < 1 || next > 4) return;
    if (next === viewStep) return;
    if (next > viewStep) {
      if (next === 4 && !built) return;
      if (next > maxStep && next !== viewStep + 1) return;
      if (next === viewStep + 1 && !stepReady(viewStep)) return;
      maxStep = Math.max(maxStep, next === 4 ? 3 : next);
    }
    viewStep = next;
    paintPager();
  }

  function advance() {
    if (!pager || inflight) return;
    const issue = nextIssue();
    if (issue) {
      setErr(issue);
      return;
    }
    setErr("");
    if (viewStep === 3) {
      build(null);
      return;
    }
    gotoStep(viewStep + 1);
  }

  function paintPager() {
    const page = el("page");
    if (!page || !pager) return;
    const form = el("form");
    if (form) form.hidden = viewStep === 4;
    [1, 2, 3].forEach((n) => {
      const card = stepCard(n);
      if (!card) return;
      const on = viewStep === n;
      card.hidden = !on;
      card.classList.toggle("is-in", on);
    });
    const preview = el("preview");
    if (preview) {
      preview.hidden = viewStep !== 4;
      preview.classList.toggle("is-in", viewStep === 4);
    }
    const whenCol = el("whenCol");
    const targetCol = el("targetCol");
    if (whenCol) {
      whenCol.hidden = false;
      whenCol.classList.add("is-in");
    }
    if (targetCol) {
      targetCol.hidden = false;
      targetCol.classList.add("is-in");
    }
    const back = el("back");
    const next = el("next");
    if (back) back.disabled = viewStep <= 1 || inflight;
    if (next) {
      next.hidden = viewStep === 4;
      if (viewStep === 3) {
        next.textContent = inflight ? t("strategy_go_wait") : t("strategy_go");
        next.disabled = inflight || !stepReady(3);
      } else {
        next.textContent = t("strategy_next");
        next.disabled = inflight || !stepReady(viewStep);
      }
    }
    const go = el("go");
    if (go) {
      go.hidden = true;
      go.disabled = true;
    }
    page.classList.toggle("is-built", built && viewStep === 4);
    if (viewStep === 3) scheduleHint();
    syncRail();
  }

  function syncRail() {
    const rail = el("rail");
    if (!rail) return;
    const current = pager ? viewStep : built ? 4 : maxStep;
    rail.querySelectorAll("[data-goto]").forEach((btn) => {
      const n = Number(btn.dataset.goto);
      const ready = pager
        ? n <= maxStep || (n === 4 && built)
        : n <= maxStep || (n === 4 && built);
      btn.disabled = !ready;
      btn.classList.toggle("is-ready", ready);
      btn.classList.toggle("is-on", n === current);
      if (n === current) btn.setAttribute("aria-current", "step");
      else btn.removeAttribute("aria-current");
    });
  }

  function markComplete() {
    const page = el("page");
    if (!page) return;
    page.querySelectorAll(".sk-setup [data-step]").forEach((card) => {
      const n = Number(card.dataset.step);
      card.classList.toggle("is-complete", n < maxStep || (n === maxStep && (n < 3 || built)));
    });
  }

  function syncWizard() {
    if (pager) {
      paintPager();
      return;
    }
    const page = el("page");
    if (!page) return;

    let next = 1;
    if (mode === "mix") {
      if (kindReady()) next = 2;
      if (kindReady() && dateReady() && targetReady()) next = 3;
    } else {
      if (patternReady()) next = 2;
      if (patternReady() && dateReady() && targetReady()) next = 3;
    }
    if (built) next = Math.max(next, 4);

    const prev = maxStep;
    if (next > maxStep) maxStep = next;

    const opened2 = reveal(stepCard(2), maxStep >= 2 && prev < 2);
    const opened3 = reveal(stepCard(3), maxStep >= 3 && prev < 3);

    const inner = mode === "mix" ? dateReady() : targetReady();
    if (inner) innerOpen = true;
    const innerCol = mode === "mix" ? el("targetCol") : el("whenCol");
    if (innerOpen) reveal(innerCol, false);

    const go = el("go");
    if (go && !inflight) go.disabled = maxStep < 3;
    if (go && opened3) {
      go.disabled = false;
      go.classList.add("is-fresh");
      window.setTimeout(() => go.classList.remove("is-fresh"), 1800);
    }

    page.classList.toggle("is-built", built);
    if (built) reveal(el("preview"), prev < 4);

    syncRail();
    markComplete();
    void opened2;
  }

  function setKind(kind) {
    const next = String(kind || "");
    const valid = KINDS.includes(next);
    el("type").value = valid ? next : "";
    const box = el("kinds");
    if (box) {
      box.querySelectorAll(".sk-pick").forEach((btn) => {
        const on = valid && btn.dataset.kind === next;
        btn.classList.toggle("is-on", on);
        btn.setAttribute("aria-pressed", on ? "true" : "false");
      });
    }
    if (valid) setErr("");
    const split = el("split");
    if (split) {
      if (next === "all") reveal(split, false);
      else split.hidden = true;
    }
    applySplitToLots();
    syncWizard();
  }

  function setLots(n, fromSplit) {
    const node = el("lots");
    if (!node) return;
    let v = Number(n);
    if (!Number.isInteger(v)) v = MIN_LOTS;
    if (!fromSplit) v = Math.min(MAX_LOTS, Math.max(MIN_LOTS, v));
    else v = Math.max(0, v);
    node.value = String(v);
    const range = el("lotsRange");
    if (range) range.value = String(Math.min(MAX_LOTS, Math.max(MIN_LOTS, v)));
  }

  function setLotsLocked(on) {
    const node = el("lots");
    const range = el("lotsRange");
    if (node) node.disabled = !!on;
    if (range) range.disabled = !!on;
    const block = node && node.closest(".sk-lots-block");
    if (block) block.classList.toggle("is-locked", !!on);
  }

  function splitSum() {
    if (el("type").value !== "all") return null;
    const keys = ["private", "classic", "motorcycle"];
    let any = false;
    let sum = 0;
    keys.forEach((k) => {
      const node = $(cfg.nPrefix + k);
      const v = String((node && node.value) || "").replace(/[^\d]/g, "");
      if (v === "") return;
      any = true;
      const n = Number(v);
      if (Number.isInteger(n) && n >= 0) sum += n;
    });
    return any ? sum : null;
  }

  function applySplitToLots() {
    const sum = splitSum();
    if (sum == null) {
      setLotsLocked(false);
      return;
    }
    setLots(sum, true);
    setLotsLocked(true);
  }

  function bindLots() {
    const node = el("lots");
    const range = el("lotsRange");
    if (!node) return;
    if (range) {
      range.min = String(MIN_LOTS);
      range.max = String(MAX_LOTS);
      range.addEventListener("input", () => {
        if (range.disabled) return;
        setLots(Number(range.value));
      });
    }
    node.addEventListener("input", () => {
      if (node.disabled) return;
      node.value = String(node.value || "").replace(/[^\d]/g, "");
      const n = Number(node.value);
      if (range && Number.isInteger(n) && n >= MIN_LOTS && n <= MAX_LOTS) {
        range.value = String(n);
      }
    });
    node.addEventListener("blur", () => {
      if (node.disabled) return;
      const n = Number(node.value);
      setLots(Number.isInteger(n) ? n : MIN_LOTS);
    });
  }

  function markPreset(n) {
    const box = el("presets");
    if (!box) return;
    box.querySelectorAll(".sk-chip").forEach((btn) => {
      btn.classList.toggle("is-on", Number(btn.dataset.aed) === n);
    });
  }

  function setTarget(n, keepCaret) {
    const node = el("target");
    if (!node || !Number.isInteger(n)) return;
    const before = keepCaret ? caretDigitOffset(node.value, node.selectionStart || 0) : null;
    node.value = formatTarget(n);
    markPreset(n);
    setErr("");
    if (keepCaret && before != null && node === document.activeElement) {
      const pos = caretFromDigits(node.value, before);
      node.setSelectionRange(pos, pos);
    }
    syncWizard();
  }

  function paintKindFaces() {
    if (facesReady || typeof plateFace !== "function") return;
    const root = el("kinds");
    if (!root) return;
    const faces = {
      private: plateFace({ plate_number: "888", plate_type: "private", category_id: 17 }, "nano"),
      classic: plateFace({ plate_number: "88", plate_type: "classic", category_id: 0 }, "nano"),
      motorcycle: plateFace({ plate_number: "7", plate_type: "motorcycle", category_id: 1 }, "nano"),
    };
    root.querySelectorAll(".sk-kind-face").forEach((node) => {
      const k = node.getAttribute("data-face");
      if (k === "all") {
        node.innerHTML = `<span class="sk-fan">${faces.private}${faces.classic}${faces.motorcycle}</span>`;
        return;
      }
      node.innerHTML = faces[k] || "";
    });
    facesReady = true;
  }

  function bindTarget() {
    const node = el("target");
    if (!node) return;
    node.addEventListener("input", () => {
      const digits = String(node.value || "").replace(/[^\d]/g, "");
      if (!digits) {
        node.value = "";
        markPreset(null);
        syncWizard();
        return;
      }
      const n = Number(digits);
      if (!Number.isInteger(n)) return;
      setTarget(n, true);
    });
    node.addEventListener("blur", () => {
      const n = parseTarget(node.value);
      if (Number.isInteger(n)) setTarget(n, false);
    });
  }

  function setErr(msg) {
    const node = el("err");
    if (node) node.textContent = msg || "";
  }

  function formError(key, vars) {
    return new Error(t(key, vars));
  }

  function targetIssue(target) {
    if (!Number.isInteger(target)) return t("strategy_need_target");
    if (target < MIN_TARGET) return t("strategy_target_low", { min: money(MIN_TARGET) });
    if (target > MAX_TARGET) return t("strategy_target_high", { max: money(MAX_TARGET) });
    return "";
  }

  function readForm() {
    if (mode === "pattern" && !patternReady()) throw formError("pattern_need");
    const plateType = el("type").value;
    if (!KINDS.includes(plateType)) throw formError("strategy_need_kind");
    const dt = selectedDate();
    if (!dt) throw formError("strategy_need_month");
    const auctionDate = dt.iso;
    const target = parseTarget(el("target").value);
    const lots = Number(el("lots").value);
    const targetMsg = targetIssue(target);
    if (targetMsg) throw new Error(targetMsg);
    if (!Number.isInteger(lots) || lots < MIN_LOTS || lots > MAX_LOTS) {
      throw formError("strategy_bad_input");
    }
    const out = { plate_type: plateType, auction_date: auctionDate, target_aed: target, n_lots: lots };
    const mix = readKindMix(lots, plateType);
    if (mix) out.kind_mix = mix;
    const prefer = readPrefer();
    if (prefer.length) out.prefer_patterns = prefer;
    return out;
  }

  function readKindMix(lots, plateType) {
    if (plateType !== "all") return null;
    const keys = ["private", "classic", "motorcycle"];
    const raw = keys.map((k) => {
      const node = $(cfg.nPrefix + k);
      const v = String((node && node.value) || "").replace(/[^\d]/g, "");
      return v === "" ? null : Number(v);
    });
    if (raw.every((v) => v == null)) return null;
    const mix = {};
    let sum = 0;
    keys.forEach((k, i) => {
      const n = raw[i] == null ? 0 : raw[i];
      if (!Number.isInteger(n) || n < 0) throw formError("strategy_split_sum", { n: String(lots) });
      mix[k] = n;
      sum += n;
    });
    if (sum !== lots) throw formError("strategy_split_sum", { n: String(lots) });
    return mix;
  }

  function readPrefer() {
    const box = el("prefer");
    if (!box) return [];
    return [...box.querySelectorAll("[data-pat].is-on")]
      .map((btn) => btn.dataset.pat)
      .filter((p) => p && p !== "any" && p !== "786");
  }

  function setPrefer(list) {
    const box = el("prefer");
    if (!box) return;
    const want = new Set(list || []);
    const useAny = want.size === 0 && mode === "pattern" && patternReady();
    box.querySelectorAll("[data-pat]").forEach((btn) => {
      const on = btn.dataset.pat === "any" ? useAny : want.has(btn.dataset.pat);
      btn.classList.toggle("is-on", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }

  function togglePrefer(btn) {
    const box = el("prefer");
    if (!box || !btn) return;
    const pat = btn.dataset.pat;
    const on = !btn.classList.contains("is-on");
    if (pat === "any") {
      box.querySelectorAll("[data-pat]").forEach((node) => {
        const hit = on && node.dataset.pat === "any";
        node.classList.toggle("is-on", hit);
        node.setAttribute("aria-pressed", hit ? "true" : "false");
      });
    } else {
      const any = box.querySelector('[data-pat="any"]');
      if (any) {
        any.classList.remove("is-on");
        any.setAttribute("aria-pressed", "false");
      }
      btn.classList.toggle("is-on", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    }
    syncWizard();
  }

  function setKindMix(mix) {
    ["private", "classic", "motorcycle"].forEach((k) => {
      const node = $(cfg.nPrefix + k);
      if (!node) return;
      node.value = mix && Number.isInteger(Number(mix[k])) && mix[k] !== "" ? String(mix[k]) : "";
    });
    applySplitToLots();
  }

  async function fetchHint() {
    const type = (el("type") && el("type").value) || "";
    const dt = selectedDate();
    const hint = el("hint");
    if (!KINDS.includes(type) || !dt) {
      if (hint) hint.textContent = "";
      return;
    }
    try {
      const data = await jget(
        `/api/strategy/hint?auction_date=${encodeURIComponent(dt.iso)}&plate_type=${encodeURIComponent(type)}`
      );
      const name = I18n.monthName(data.month);
      const n = (data.n_sales || 0).toLocaleString("en-AE");
      const moneyVal = money(data.median || 0);
      if (hint) {
        hint.textContent = data.thin
          ? t("strategy_hint_thin", { month: name, n })
          : t("strategy_hint", { month: name, n, money: moneyVal });
      }
    } catch (err) {
      if (hint) hint.textContent = "";
    }
  }

  function scheduleHint() {
    window.clearTimeout(hintTimer);
    hintTimer = window.setTimeout(fetchHint, 300);
  }

  function catalogOrder(rows) {
    return [...(rows || [])].sort((a, b) => {
      const ka = KIND_RANK[a.plate_type] ?? 3;
      const kb = KIND_RANK[b.plate_type] ?? 3;
      if (ka !== kb) return ka - kb;
      const ca = Number(a.category_id) || 0;
      const cb = Number(b.category_id) || 0;
      if (ca !== cb) return ca - cb;
      return Number(a.plate_number) - Number(b.plate_number);
    });
  }

  function kindCell(r) {
    return I18n.kind(r.plate_type);
  }

  function categoryCell(r) {
    if (r.plate_type !== "private") return "—";
    const id = r.category_id;
    return id == null || id === "" ? "—" : String(id);
  }

  function renderMix(mix) {
    const box = el("mix");
    if (!box) return;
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

  function render(data) {
    lastPayload = data;
    built = true;
    maxStep = 4;
    if (pager) viewStep = 4;
    const tally = el("tally");
    if (tally) {
      tally.textContent = t("strategy_tally", {
        n: (data.rows || []).length.toLocaleString("en-AE"),
        mid: money(data.mid_total),
        target: money(data.target_aed),
      });
    }
    const short = el("short");
    if (short) {
      if (data.shortfall) {
        short.hidden = false;
        short.textContent = t("strategy_short", { mid: money(data.mid_total), target: money(data.target_aed) });
      } else if (data.overshoot) {
        short.hidden = false;
        short.textContent = t("strategy_over", { mid: money(data.mid_total), target: money(data.target_aed) });
      } else {
        short.hidden = true;
        short.textContent = "";
      }
    }
    renderMix(data.mix);
    const pack = el("pack");
    if (pack) pack.hidden = !(data.shortfall || data.overshoot || (data.mix || []).length);
    const tb = document.querySelector(`#${cfg.table} tbody`);
    if (tb) {
      tb.innerHTML = catalogOrder(data.rows)
        .map(
          (r) => `<tr data-n="${r.plate_number}" data-t="${r.plate_type}" data-c="${r.category_id}">
        <td class="st-kind">${kindCell(r)}</td>
        <td class="st-cat">${categoryCell(r)}</td>
        <td class="st-plate">${r.plate_number}</td>
        <td class="sk-fig">${money(r.mid)}</td>
        <td class="sk-trend">${trendCell(r)}</td>
        <td class="strategy-why" title="${String(r.why || "").replace(/"/g, "&quot;")}">${r.why || ""}</td>
      </tr>`
        )
        .join("");
      tb.querySelectorAll("tr").forEach((tr) => {
        tr.addEventListener("click", () => {
          document.querySelector('[data-tab="value"]').click();
          valuePlate(tr.dataset.n, tr.dataset.t, tr.dataset.c);
        });
      });
    }
    const again = el("again");
    const exp = el("export");
    if (again) again.disabled = false;
    if (exp) exp.disabled = false;
    syncWizard();
  }

  function setBusy(on) {
    inflight = on;
    const go = el("go");
    if (go && !pager) {
      go.disabled = on;
      go.textContent = on ? t("strategy_go_wait") : t("strategy_go");
    }
    const next = el("next");
    if (next && pager) {
      if (viewStep === 3) next.textContent = on ? t("strategy_go_wait") : t("strategy_go");
      next.disabled = on || (viewStep < 4 && !stepReady(viewStep));
    }
    const back = el("back");
    if (back && pager) back.disabled = on || viewStep <= 1;
    const again = el("again");
    const exp = el("export");
    if (again) again.disabled = on || !lastPayload;
    if (exp) exp.disabled = on || !lastPayload;
    const desk = el("buildDesk");
    if (desk) {
      desk.closest(".sk-card")?.classList.toggle("is-building", on);
      if (on) resetBuildDesk();
      else desk.hidden = true;
    }
    const target = el("target");
    if (target) target.disabled = on;
    const dateEl = el("date");
    if (dateEl) dateEl.disabled = on;
    const presets = el("presets");
    if (presets) presets.querySelectorAll("button").forEach((b) => { b.disabled = on; });
  }

  const BUILD_STAGES = ["stock", "score", "shortlist", "mix", "price", "pack", "trend"];
  const STAGE_HOLD_MS = 420;
  let buildLatest = Object.create(null);
  let reelStage = "";

  function sleep(ms) {
    return new Promise((resolve) => window.setTimeout(resolve, ms));
  }

  function nextFrame() {
    return new Promise((resolve) => window.requestAnimationFrame(() => resolve()));
  }

  function stageCopy(ev) {
    const stage = ev && ev.stage;
    const n = ev && ev.n != null ? Number(ev.n).toLocaleString("en-AE") : "";
    const done = ev && ev.done != null ? Number(ev.done).toLocaleString("en-AE") : "";
    const of = ev && ev.of != null ? Number(ev.of).toLocaleString("en-AE") : "";
    const plate = ev && ev.plate != null ? String(ev.plate) : "";
    if (stage === "stock") return n ? t("strategy_build_stock_n", { n }) : t("strategy_build_stock");
    if (stage === "score") return t("strategy_build_score");
    if (stage === "shortlist") return n ? t("strategy_build_short", { n }) : t("strategy_build_hold");
    if (stage === "mix") return t("strategy_build_mix");
    if (stage === "price") {
      if (plate && of) return t("strategy_build_price_plate", { plate, done, of });
      return of ? t("strategy_build_price_n", { done, of }) : t("strategy_build_price");
    }
    if (stage === "pack") return n ? t("strategy_build_pack_n", { n }) : t("strategy_build_pack");
    if (stage === "trend") {
      if (plate && of) return t("strategy_build_trend_plate", { plate, done, of });
      return of ? t("strategy_build_trend_n", { done, of }) : t("strategy_build_trend");
    }
    return t("strategy_go_wait");
  }

  function figureCopy(ev) {
    if (!ev) return "";
    if (ev.plate != null && ev.plate !== "") return String(ev.plate);
    if (ev.n != null) return Number(ev.n).toLocaleString("en-AE");
    if (ev.done != null && ev.of != null) {
      return `${Number(ev.done).toLocaleString("en-AE")} / ${Number(ev.of).toLocaleString("en-AE")}`;
    }
    return "";
  }

  function paintFigure(ev) {
    const fig = el("buildFigure");
    const kindEl = el("buildKind");
    if (!ev) {
      if (fig) {
        fig.hidden = true;
        fig.textContent = "";
      }
      if (kindEl) {
        kindEl.hidden = true;
        kindEl.textContent = "";
      }
      return;
    }
    const text = figureCopy(ev);
    if (fig && text) {
      fig.hidden = false;
      fig.textContent = text;
    }
    if (kindEl) {
      const kind = ev.kind ? I18n.kindLo(ev.kind) : "";
      if (kind) {
        kindEl.hidden = false;
        kindEl.textContent = kind;
      } else if (text) {
        kindEl.hidden = true;
        kindEl.textContent = "";
      }
    }
  }

  function pushLog(ev) {
    const log = el("buildLog");
    if (!log || !ev || !ev.stage) return;
    const text = stageCopy(ev);
    const last = log.firstElementChild;
    if (last && last.textContent === text) return;
    const li = document.createElement("li");
    li.textContent = text;
    log.prepend(li);
    while (log.children.length > 8) log.lastElementChild.remove();
  }

  function resetBuildDesk() {
    const desk = el("buildDesk");
    const now = el("buildNow");
    const steps = el("buildSteps");
    const log = el("buildLog");
    const mark = el("buildMark");
    const pips = el("buildPips");
    if (!desk || !steps) return;
    buildLatest = Object.create(null);
    reelStage = BUILD_STAGES[0];
    desk.hidden = false;
    const total = pad2(BUILD_STAGES.length);
    steps.innerHTML = BUILD_STAGES.map(
      (id, i) =>
        `<li data-stage="${id}"><span>${pad2(i + 1)}</span><strong>${stageCopy({ stage: id })}</strong><em class="sk-build-nowtag">${t("strategy_build_nowtag")}</em></li>`
    ).join("");
    if (pips) {
      pips.innerHTML = BUILD_STAGES.map((id) => `<li data-stage="${id}"></li>`).join("");
    }
    if (mark) mark.textContent = t("strategy_build_step", { n: pad2(1), of: total });
    const firstStep = steps.querySelector('[data-stage="stock"]');
    if (firstStep) firstStep.classList.add("is-on");
    const firstPip = pips && pips.querySelector('[data-stage="stock"]');
    if (firstPip) firstPip.classList.add("is-on");
    if (now) now.textContent = t("strategy_go_wait");
    if (log) log.innerHTML = "";
    paintFigure(null);
  }

  function paintBuild(ev) {
    const now = el("buildNow");
    const steps = el("buildSteps");
    const mark = el("buildMark");
    const pips = el("buildPips");
    if (!steps || !ev || !ev.stage) return;
    const idx = BUILD_STAGES.indexOf(ev.stage);
    steps.querySelectorAll("li").forEach((li) => {
      const i = BUILD_STAGES.indexOf(li.dataset.stage);
      li.classList.toggle("is-done", idx >= 0 && i < idx);
      li.classList.toggle("is-on", li.dataset.stage === ev.stage);
      if (li.dataset.stage === ev.stage) {
        const label = li.querySelector("strong");
        if (label) label.textContent = stageCopy(ev);
      }
    });
    if (pips) {
      pips.querySelectorAll("li").forEach((li) => {
        const i = BUILD_STAGES.indexOf(li.dataset.stage);
        li.classList.toggle("is-done", idx >= 0 && i < idx);
        li.classList.toggle("is-on", li.dataset.stage === ev.stage);
      });
    }
    if (mark && idx >= 0) {
      mark.textContent = t("strategy_build_step", {
        n: pad2(idx + 1),
        of: pad2(BUILD_STAGES.length),
      });
    }
    if (now) now.textContent = stageCopy(ev);
    paintFigure(ev);
    pushLog(ev);
  }

  function noteBuild(ev) {
    if (!ev || !ev.stage || BUILD_STAGES.indexOf(ev.stage) < 0) return;
    buildLatest[ev.stage] = ev;
    if (ev.stage === reelStage) paintBuild(ev);
  }

  async function runBuildReel() {
    const hold = reduceMotion() ? 90 : STAGE_HOLD_MS;
    for (const id of BUILD_STAGES) {
      reelStage = id;
      paintBuild(buildLatest[id] || { stage: id });
      await nextFrame();
      await sleep(hold);
    }
  }

  async function streamPlan(body, onStage) {
    const take = (ev) => {
      if (onStage) onStage(ev);
    };
    let r;
    try {
      r = await fetch("/api/strategy/progress", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
    } catch (err) {
      return jpost("/api/strategy", body);
    }
    const ctype = r.headers.get("content-type") || "";
    if (r.status === 404 || r.status === 405 || r.status === 501) {
      return jpost("/api/strategy", body);
    }
    if (!r.ok) {
      const data = await r.json().catch(() => ({}));
      throw new Error(apiDetail(data.detail) || t("strategy_bad_input"));
    }
    if (!r.body || !ctype.includes("ndjson")) {
      return jpost("/api/strategy", body);
    }
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    let plan = null;
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buf += dec.decode(chunk.value, { stream: true });
      const parts = buf.split("\n");
      buf = parts.pop() || "";
      for (const line of parts) {
        if (!line.trim()) continue;
        const ev = JSON.parse(line);
        if (ev.stage === "error") throw new Error(ev.detail || t("strategy_bad_input"));
        if (ev.stage === "done") plan = ev.plan;
        else take(ev);
      }
    }
    if (buf.trim()) {
      const ev = JSON.parse(buf);
      if (ev.stage === "error") throw new Error(ev.detail || t("strategy_bad_input"));
      if (ev.stage === "done") plan = ev.plan;
      else take(ev);
    }
    if (!plan) throw new Error(t("strategy_bad_input"));
    return plan;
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
      const dataP = streamPlan(body, noteBuild);
      const reelP = runBuildReel();
      const data = await dataP;
      await reelP;
      render(data);
    } catch (err) {
      const msg = String((err && err.message) || "").trim();
      if (!msg || /^not found$/i.test(msg) || msg === t("err_value") || /\[object Object\]/i.test(msg)) {
        setErr(t("strategy_build_unreachable"));
      } else {
        setErr(msg);
      }
    } finally {
      setBusy(false);
    }
  }

  function csvCell(value) {
    const text = value == null ? "" : String(value);
    if (/[",\n\r]/.test(text)) return `"${text.replace(/"/g, '""')}"`;
    return text;
  }

  function csvLine(cells) {
    return cells.map(csvCell).join(",");
  }

  function exportFilename(payload) {
    const day = String((payload && payload.auction_date) || `m${(payload && payload.month) || 1}`);
    const ptype = String((payload && payload.plate_type) || "all");
    return `auction-strategy-${day}-${ptype}.csv`;
  }

  function plateKey(r) {
    const raw = String(r && r.plate_number != null ? r.plate_number : "");
    const n = Number(r && r.n_digits) || 0;
    if (n > raw.length && /^\d+$/.test(raw)) return raw.padStart(n, "0");
    return raw;
  }

  function patternHits(r) {
    if (r && r.patterns && typeof r.patterns === "object") {
      const out = new Set();
      CSV_PATTERNS.forEach((p) => {
        if (r.patterns[p]) out.add(p);
      });
      return out;
    }
    const s = plateKey(r);
    const hits = new Set();
    if (s && new Set(s).size === 1) hits.add("repdigit");
    if (s.length >= 3 && s === [...s].reverse().join("")) hits.add("palindrome");
    const stripped = s.replace(/0+$/, "");
    if (s.length - stripped.length >= 3) hits.add("round");
    if (s.length >= 3 && /^\d+$/.test(s)) {
      const digits = [...s].map(Number);
      const diffs = digits.slice(1).map((d, i) => d - digits[i]);
      if (diffs.length && (diffs.every((d) => d === 1) || diffs.every((d) => d === -1))) hits.add("sequence");
    }
    if (s.length === 4) {
      const [a, b, c, d] = s;
      if ((a === b && c === d && a !== c) || (a === c && b === d && a !== b) || (a === d && b === c && a !== b)) {
        hits.add("paired");
      }
      const year = Number(s);
      if (Number.isInteger(year) && year >= 1950 && year <= 2030) hits.add("year");
    }
    let best = 1;
    let run = 1;
    for (let i = 1; i < s.length; i += 1) {
      if (s[i] === s[i - 1]) {
        run += 1;
        if (run > best) best = run;
      } else {
        run = 1;
      }
    }
    if (s && best >= 3) hits.add("run");
    return hits;
  }

  function payloadCsv(payload) {
    const ar = I18n.get() === "ar";
    const yes = t("csv_yes");
    const no = t("csv_no");
    const yn = (ok) => (ok ? yes : no);
    const rows = catalogOrder(payload.rows);
    const midTotal = Number(payload.mid_total) || rows.reduce((sum, r) => sum + (Number(r.mid) || 0), 0);
    const target = Number(payload.target_aed) || 0;
    let vs = t("csv_on");
    if (payload.shortfall) vs = t("csv_below");
    else if (payload.overshoot) vs = t("csv_above");
    const prefer = (payload.prefer_patterns || []).filter((p) => CSV_PATTERNS.includes(p));
    const requested = prefer.length ? prefer.map((p) => I18n.pattern(p)).join("; ") : t("pat_any");
    const kindHead = I18n.kind(payload.plate_type || "all");
    const trendWord = (d) => {
      if (d === "up") return t("forecast_up");
      if (d === "down") return t("forecast_down");
      if (d === "steady") return t("forecast_steady");
      return ar ? "غير واضح" : "Not enough";
    };
    const lines = [
      csvLine([t("csv_report"), ""]),
      csvLine([t("strategy_date"), payload.auction_date || ""]),
      csvLine([t("strategy_kind"), kindHead]),
      csvLine([t("csv_lots_n"), rows.length]),
      csvLine([t("csv_target_aed"), target]),
      csvLine([t("csv_list_est"), midTotal]),
      csvLine([t("csv_vs"), vs]),
      csvLine([t("csv_requested"), requested]),
      "",
      csvLine([
        t("csv_lot"),
        t("col_plate") || "Plate",
        t("col_kind"),
        t("col_category"),
        t("csv_digits"),
        t("col_mid"),
        t("csv_share"),
        t("csv_premium"),
        ...CSV_PATTERNS.map((p) => I18n.pattern(p)),
        t("csv_matched"),
        t("csv_pat_n"),
        t("col_trend"),
        t("csv_change"),
        t("csv_basis"),
        t("col_why"),
      ]),
    ];
    rows.forEach((r, i) => {
      const ptype = String(r.plate_type || "");
      let cat = "";
      if (ptype === "private" && r.category_id != null && r.category_id !== "") {
        cat = I18n.categoryTitle(r.category_id, "");
      }
      const hits = patternHits(r);
      const matched = CSV_PATTERNS.filter((p) => hits.has(p)).map((p) => I18n.pattern(p));
      const mid = Number(r.mid) || 0;
      const share = midTotal ? (Math.round((1000 * mid) / midTotal) / 10).toFixed(1) : "";
      const tr = r.trend || {};
      const pct = tr.pct == null || tr.pct === "" ? "" : String(tr.pct);
      lines.push(
        csvLine([
          i + 1,
          r.plate_number,
          I18n.kind(ptype),
          cat,
          r.n_digits,
          mid,
          share,
          yn(Boolean(r.premium)),
          ...CSV_PATTERNS.map((p) => yn(hits.has(p))),
          matched.length ? matched.join("; ") : t("csv_none"),
          matched.length,
          trendWord(tr.direction || "unclear"),
          pct,
          trendBasisLine(tr, ptype, r.n_digits),
          r.why || "",
        ])
      );
    });
    return `\ufeff${lines.join("\r\n")}\r\n`;
  }

  function setExportNote(msg) {
    const node = $("pattern-export-note");
    if (!node) return;
    node.textContent = msg || "";
    node.hidden = !msg;
  }

  function triggerBlobDownload(csv, name) {
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.setAttribute("download", name);
    a.rel = "noopener";
    a.style.display = "none";
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 4000);
  }

  function exportList() {
    setExportNote("");
    if (!lastPayload || !(lastPayload.rows || []).length) {
      setExportNote(t("strategy_export_empty"));
      return;
    }
    let csv;
    try {
      csv = payloadCsv(lastPayload);
    } catch (err) {
      setExportNote(String((err && err.message) || "").trim() || t("strategy_export_fail"));
      return;
    }
    triggerBlobDownload(csv, exportFilename(lastPayload));
  }

  function bindDatePicker() {
    const dateEl = el("date");
    if (!dateEl) return;
    const b = dateBounds();
    dateEl.min = b.min;
    dateEl.max = b.max;
    if (typeof dateEl.showPicker !== "function") dateEl.classList.add("is-native");
    paintDateFace();
    dateEl.addEventListener("change", () => {
      setDate(dateEl.value);
      scheduleHint();
      syncWizard();
    });
    dateEl.addEventListener("input", () => {
      paintDateFace();
      scheduleHint();
      syncWizard();
    });
    const when = dateEl.closest(".sk-when");
    if (when) {
      when.addEventListener("click", (ev) => {
        if (dateEl.classList.contains("is-native")) return;
        ev.preventDefault();
        if (typeof dateEl.showPicker === "function") {
          try {
            dateEl.showPicker();
          } catch (_) {
            dateEl.focus();
          }
        } else {
          dateEl.focus();
        }
      });
    }
  }

  function bind() {
    if (bound) return;
    if (!el("form")) return;
    bound = true;
    paintKindFaces();
    bindDatePicker();
    setLots(Number(el("lots").value) || MIN_LOTS);
    bindTarget();
    bindLots();
    ["private", "classic", "motorcycle"].forEach((k) => {
      const node = $(cfg.nPrefix + k);
      if (!node) return;
      node.addEventListener("input", () => {
        node.value = String(node.value || "").replace(/[^\d]/g, "");
        applySplitToLots();
      });
    });

    el("form").addEventListener("keydown", (ev) => {
      if (ev.key !== "Enter") return;
      if (pager) {
        if (viewStep < 3) {
          ev.preventDefault();
          advance();
        }
        return;
      }
      if (maxStep < 3) ev.preventDefault();
    });
    el("form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      if (inflight) return;
      if (pager) {
        if (viewStep === 3) build(null);
        return;
      }
      if (maxStep < 3) return;
      build(null);
    });
    const kinds = el("kinds");
    if (kinds) {
      kinds.addEventListener("click", (ev) => {
        const btn = ev.target.closest(".sk-pick");
        if (!btn) return;
        setKind(btn.dataset.kind);
        scheduleHint();
      });
    }
    const prefer = el("prefer");
    if (prefer) {
      prefer.addEventListener("click", (ev) => {
        const btn = ev.target.closest("[data-pat]");
        if (!btn) return;
        togglePrefer(btn);
      });
    }
    const presets = el("presets");
    if (presets) {
      presets.addEventListener("click", (ev) => {
        const btn = ev.target.closest(".sk-chip");
        if (!btn) return;
        setTarget(Number(btn.dataset.aed), false);
      });
    }
    const again = el("again");
    if (again) {
      again.addEventListener("click", () => {
        if (!lastPayload || inflight) return;
        const next = lastPayload.seed >= MAX_SEED ? 0 : lastPayload.seed + 1;
        build(next);
      });
      again.disabled = true;
    }
    const exp = el("export");
    if (exp) {
      exp.addEventListener("click", exportList);
      exp.disabled = true;
    }
    const rail = el("rail");
    if (rail) {
      rail.addEventListener("click", (ev) => {
        const btn = ev.target.closest("[data-goto]");
        if (!btn || btn.disabled) return;
        const n = Number(btn.dataset.goto);
        if (pager) {
          gotoStep(n);
          return;
        }
        const card = stepCard(n);
        if (card && !card.hidden) {
          card.scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "center" });
        }
      });
    }
    const back = el("back");
    if (back) back.addEventListener("click", () => gotoStep(viewStep - 1));
    const nextBtn = el("next");
    if (nextBtn) nextBtn.addEventListener("click", advance);
    syncWizard();
  }

  function load() {
    bind();
    paintKindFaces();
    syncWizard();
  }

  function refresh() {
    if (!bound) return;
    paintDateFace();
    setKind(el("type").value);
    setLots(Number(el("lots").value) || MIN_LOTS);
    if (lastPayload) {
      setKindMix(lastPayload.kind_mix);
      setPrefer(lastPayload.prefer_patterns);
    }
    const n = parseTarget(el("target").value);
    if (Number.isInteger(n)) setTarget(n, false);
    fetchHint();
    if (lastPayload && !inflight) build(lastPayload.seed);
    const go = el("go");
    if (go && !inflight && !pager) go.textContent = t("strategy_go");
    if (pager && !inflight) paintPager();
  }

  return { load, refresh };
}

const PatternPlan = createPlanner({
  mode: "pattern",
  pager: true,
  page: "pattern-page",
  form: "pattern-form",
  type: "pattern-type",
  kinds: "pattern-kinds",
  split: "pattern-split",
  nPrefix: "pattern-n-",
  date: "pattern-date",
  dateDay: "pattern-date-day",
  dateMonth: "pattern-date-month",
  dateYear: "pattern-date-year",
  whenCol: "pattern-when-col",
  targetCol: "pattern-target-col",
  target: "pattern-target",
  presets: "pattern-presets",
  prefer: "pattern-prefer",
  lots: "pattern-lots",
  lotsRange: "pattern-lots-range",
  go: "pattern-go",
  hint: "pattern-hint",
  err: "pattern-err",
  preview: "pattern-preview",
  pack: "pattern-pack",
  short: "pattern-short",
  mix: "pattern-mix",
  table: "pattern-table",
  foot: "pattern-foot",
  again: "pattern-again",
  export: "pattern-export",
  csv: "pattern-csv",
  tally: "pattern-tally",
  rail: "pattern-rail",
  back: "pattern-back",
  next: "pattern-next",
  buildDesk: "pattern-build",
  buildNow: "pattern-build-now",
  buildSteps: "pattern-build-steps",
  buildFigure: "pattern-build-figure",
  buildKind: "pattern-build-kind",
  buildLog: "pattern-build-log",
  buildMark: "pattern-build-mark",
  buildPips: "pattern-build-pips",
});
