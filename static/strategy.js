const MIN_TARGET = 50000;
const MAX_TARGET = 500000000;
const MIN_LOTS = 8;
const MAX_LOTS = 200;
const MAX_SEED = 2147483646;
const CSV_PATTERNS = ["palindrome", "repdigit", "round", "sequence", "paired", "alternating", "year", "run", "combination"];
const CSV_PAT_I18N = {
  palindrome: "csv_pat_palindrome",
  repdigit: "csv_pat_repdigit",
  round: "csv_pat_round",
  sequence: "csv_pat_sequence",
  paired: "csv_pat_paired",
  alternating: "csv_pat_alternating",
  year: "csv_pat_year",
  run: "csv_pat_run",
  combination: "csv_pat_combination",
};
const KINDS = ["all", "private", "classic", "motorcycle"];
const KIND_RANK = { private: 0, classic: 1, motorcycle: 2 };
const CRC32_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    table[n] = c >>> 0;
  }
  return table;
})();

function createPlanner(cfg) {
  const t = (k, v) => I18n.t(k, v);
  const mode = cfg.mode;
  const el = (key) => $(cfg[key]);

  let bound = false;
  let lastPayload = null;
  const droppedPlates = new Set();
  const uidOf = (r) => `${r.plate_type}:${Number(r.plate_number)}:${Number(r.category_id)}`;
  let hintTimer = 0;
  let inflight = false;
  let facesReady = false;
  let maxStep = 1;
  let viewStep = 1;
  let innerOpen = false;
  let built = false;
  let builtFields = null; // JSON of the inputs the current list was built from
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
      dayEl.textContent = "-";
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
    return true;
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
      if (viewStep === 3) {
        if (!targetReady()) return t("strategy_need_target");
        if (!dateReady()) return t("strategy_need_month");
      }
      return "";
    }
    if (viewStep === 1) {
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
      for (let s = 1; s < next; s += 1) {
        if (!stepReady(s)) return;
      }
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
    scheduleCtx();
    paintTally();
    syncRail();
    if (typeof Assistant !== "undefined" && Assistant.onState) Assistant.onState();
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
      if (next === "all" && split.dataset.open === "1") split.hidden = false;
      else split.hidden = true;
    }
    const mixBtn = el("mixToggle");
    if (mixBtn) {
      mixBtn.hidden = next !== "all";
      mixBtn.textContent = split && split.dataset.open === "1" ? t("strategy_mix_off") : t("strategy_mix");
    }
    applySplitToLots();
    syncWizard();
  }

  function setLots(n, fromSplit, commit) {
    const node = el("lots");
    if (!node) return;
    let v = Number(n);
    if (!Number.isInteger(v)) v = MIN_LOTS;
    if (!fromSplit) v = Math.min(MAX_LOTS, Math.max(MIN_LOTS, v));
    else v = Math.max(0, v);
    node.value = String(v);
    const range = el("lotsRange");
    if (range) range.value = String(Math.min(MAX_LOTS, Math.max(MIN_LOTS, v)));
    if (commit !== false) lotsCommitted = true;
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
    // A split is set (by hand or by Plate AI): show it, so the locked total has its reason on screen.
    const split = el("split");
    if (split && split.hidden) {
      split.dataset.open = "1";
      split.hidden = false;
      const mixBtn = el("mixToggle");
      if (mixBtn) mixBtn.textContent = t("strategy_mix_off");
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
        scheduleCtx();
      });
    }
    node.addEventListener("input", () => {
      if (node.disabled) return;
      node.value = String(node.value || "").replace(/[^\d]/g, "");
      const n = Number(node.value);
      if (range && Number.isInteger(n) && n >= MIN_LOTS && n <= MAX_LOTS) {
        range.value = String(n);
      }
      scheduleCtx();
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
    const useAny = want.has("any");
    box.querySelectorAll("[data-pat]").forEach((btn) => {
      const on = useAny ? btn.dataset.pat === "any" : want.has(btn.dataset.pat);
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
      const moneyVal = money(data.mean || data.median || 0);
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

  /* ---------------------------------------------------------------- what each step shows
     One idea per step, from the same stock and sold book the builder uses (/api/strategy/context):
       1. each kind card: plates in stock. Beside the list size: plates sold at recent auctions, your size dashed.
       2. each pattern card: plates in stock. One box: do your picks cover the list?
       3. money raised at recent auctions, your target dashed, and one sentence.
     The rail keeps "Your list". */
  let ctxData = null;
  let ctxKey = "";
  let ctxTimer = 0;
  let ctxSeq = 0;

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  }

  function num(n) {
    return (Number(n) || 0).toLocaleString("en-AE");
  }

  function dayText(iso) {
    const m = String(iso || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return "";
    return `${Number(m[3])} ${I18n.monthName(Number(m[2]))} ${m[1]}`;
  }

  function ctxKind() {
    const v = el("type") && el("type").value;
    return KINDS.includes(v) ? v : "all";
  }

  function scheduleCtx() {
    window.clearTimeout(ctxTimer);
    ctxTimer = window.setTimeout(fetchCtx, 90);
  }

  // While the picked patterns are re-counted, the box that uses them dims instead of showing old counts as new.
  function markStale(on) {
    const node = el("ctxCover");
    if (node) node.classList.toggle("is-stale", !!on);
  }

  async function fetchCtx() {
    const key = readPrefer().join(",");
    if (key === ctxKey && ctxData) {
      paintCtx();
      return;
    }
    if (ctxData) {
      paintCtx();
      markStale(true);
    }
    const seq = ++ctxSeq;
    try {
      const data = await jget(`/api/strategy/context?prefer=${encodeURIComponent(key)}`);
      if (seq !== ctxSeq) return;
      ctxData = data;
      ctxKey = key;
    } catch (err) {
      if (seq !== ctxSeq) return;
      ctxData = null;
      ctxKey = "";
    }
    markStale(false);
    paintCtx();
  }

  /** The context for the kind on screen, from the all-kinds answer. */
  function ctxFor() {
    if (!ctxData || !ctxData.by_kind) return null;
    const kind = ctxKind();
    const one = ctxData.by_kind[kind];
    if (!one) return null;
    return { plate_type: kind, kinds: ctxData.kinds, patterns: one.patterns, picked: one.picked, auctions: one.auctions };
  }

  function setSum(key, text) {
    const node = el(key);
    if (!node) return;
    node.textContent = text || "-";
    node.classList.toggle("is-empty", !text);
  }

  function paintSummary() {
    if (!el("sum")) return;
    const kind = el("type").value;
    setSum("sumKind", KINDS.includes(kind) ? I18n.kind(kind) : "");
    const mix = currentKindMix();
    const mixRow = el("sumMixRow");
    if (mixRow) mixRow.hidden = !mix;
    setSum(
      "sumMix",
      mix
        ? ["private", "classic", "motorcycle"]
            .filter((k) => Number.isInteger(mix[k]))
            .map((k) => `${I18n.kind(k)} ${mix[k]}`)
            .join(" · ")
        : ""
    );
    const lots = Number(el("lots") && el("lots").value);
    setSum("sumLots", Number.isInteger(lots) && lots > 0 ? num(lots) : "");
    const pats = readPrefer();
    const box = el("prefer");
    const any = box && box.querySelector('[data-pat="any"].is-on');
    const comma = I18n.isAr() ? "، " : ", ";
    setSum("sumPats", pats.length ? pats.map((p) => t(CSV_PAT_I18N[p] || p)).join(comma) : any ? t("pat_any") : "");
    const target = parseTarget(el("target").value);
    setSum("sumTarget", Number.isInteger(target) ? money(target) : "");
    const dt = selectedDate();
    setSum("sumDate", dt ? `${dt.d} ${I18n.monthName(dt.m)} ${dt.y}` : "");
  }

  function paintKindStats(c) {
    const box = el("kinds");
    if (!box) return;
    box.querySelectorAll(".sk-pick").forEach((btn) => {
      const slot = btn.querySelector(".sk-kind-stats");
      if (!slot) return;
      const s = c && c.kinds ? c.kinds[btn.dataset.kind] : null;
      slot.innerHTML = s ? `<b>${esc(num(s.stock))}</b> <span>${esc(t("strategy_in_stock"))}</span>` : "";
    });
  }

  function paintPatternStats(c) {
    const box = el("prefer");
    if (!box) return;
    box.querySelectorAll(".sk-pat[data-pat]").forEach((btn) => {
      const slot = btn.querySelector(".sk-pat-stats");
      if (!slot) return;
      const s = c && c.patterns ? c.patterns[btn.dataset.pat] : null;
      slot.textContent = s ? (s.stock ? t("strategy_pat_stock", { n: num(s.stock) }) : t("strategy_pat_stock_none")) : "";
      btn.classList.toggle("is-empty", Boolean(s) && !s.stock);
    });
  }

  /** AED 3.3M / AED 950K: short enough to sit on a bar. The full figure is in the bar's tooltip. */
  function shortMoney(n) {
    const v = Math.round(Number(n) || 0);
    if (v >= 1e6) {
      const m = v / 1e6;
      let s = m >= 100 ? String(Math.round(m)) : m >= 10 ? m.toFixed(1) : m.toFixed(2);
      if (s.includes(".")) s = s.replace(/\.?0+$/, "");
      return t("money_m", { n: s });
    }
    if (v >= 1e3) return t("money_k", { n: String(Math.round(v / 1e3)) });
    return money(v);
  }

  /** Oldest to newest, the nights where this kind sold at least one plate. */
  function recentNights(c) {
    return ((c && c.auctions) || []).filter((r) => Number(r.n) > 0).slice().reverse();
  }

  function barTip(r) {
    return t("strategy_bar_tip", { n: r.auction_number || "-", date: dayText(r.date), lots: num(r.n), total: money(r.total) });
  }

  function keyLine(text) {
    return `<i class="sk-key-line" aria-hidden="true"></i>${esc(text)}`;
  }

  /** Recent auctions as bars, oldest to newest, with the user's own number as a dashed line on the same scale.
      A two-row grid: the plot row stretches with the panel, the labels sit under it, and the line spans the plot row. */
  function auctionBars(plot, nights, valueOf, labelOf, mine) {
    const vals = nights.map((r) => Number(valueOf(r)) || 0);
    const top = Math.max(1, ...vals, mine || 0) * 1.12;
    const cells = nights
      .map((r, i) => {
        const tip = esc(barTip(r));
        const col = `grid-column:${i + 1}`;
        return `<div class="sk-ncol-plot" style="${col}" title="${tip}"><span class="sk-ncol-bar" style="height:${Math.max(1, (vals[i] / top) * 100).toFixed(1)}%"><b>${esc(labelOf(r))}</b></span></div>
          <div class="sk-ncol-lab" style="${col}" title="${tip}"><span class="sk-ncol-x">${esc(t("strategy_nchart_no", { n: r.auction_number || "-" }))}</span><span class="sk-ncol-n">${esc(dayText(r.date))}</span></div>`;
      })
      .join("");
    const line = mine
      ? `<div class="sk-nline-wrap" style="grid-column:1 / span ${nights.length}" aria-hidden="true"><div class="sk-nline-box"><div class="sk-nline" style="bottom:${((mine / top) * 100).toFixed(1)}%"></div></div></div>`
      : "";
    plot.innerHTML = `<div class="sk-nplot-area" style="--n:${nights.length}">${line}${cells}</div>`;
    plot.setAttribute("role", "img");
    plot.setAttribute("aria-label", nights.map(barTip).join("; "));
  }

  function paintLotsChart(c) {
    const box = el("lotsChart");
    const plot = el("lotsPlot");
    if (!box || !plot) return;
    const nights = recentNights(c);
    box.hidden = !nights.length;
    if (!nights.length) return;
    const lots = Number(el("lots") && el("lots").value) || 0;
    const title = el("lotsChartTitle");
    if (title) {
      title.textContent = c.plate_type === "all" ? t("strategy_lots_chart_all") : t("strategy_lots_chart", { kind: I18n.kind(c.plate_type) });
    }
    const key = el("lotsChartKey");
    if (key) key.innerHTML = lots ? keyLine(t("strategy_key_list", { n: num(lots) })) : "";
    auctionBars(plot, nights, (r) => r.n, (r) => num(r.n), lots || null);
  }

  function paintMoneyChart(c) {
    const box = el("nchart");
    const plot = el("nplot");
    if (!box || !plot) return;
    const nights = recentNights(c);
    box.hidden = !nights.length;
    if (!nights.length) return;
    const target = parseTarget(el("target").value);
    const has = Number.isInteger(target) && target > 0;
    const title = el("nchartTitle");
    if (title) {
      title.textContent = c.plate_type === "all" ? t("strategy_money_chart_all") : t("strategy_money_chart", { kind: I18n.kind(c.plate_type) });
    }
    const key = el("nchartSrc");
    if (key) key.innerHTML = has ? keyLine(t("strategy_key_target", { target: shortMoney(target) })) : "";
    auctionBars(plot, nights, (r) => r.total, (r) => shortMoney(r.total), has ? target : null);
    const say = el("nchartSay");
    if (!say) return;
    if (!has) {
      say.textContent = t("strategy_money_need");
      return;
    }
    const n = nights.length;
    const k = nights.filter((r) => Number(r.total) >= target).length;
    say.textContent = k === 0 ? t("strategy_money_none", { n }) : k === n ? t("strategy_money_all", { n }) : t("strategy_money_some", { k, n });
  }

  /** Step 2: do the picked patterns cover the list? One number and one line. */
  function paintCover(c) {
    const box = el("ctxCover");
    if (!box) return;
    if (!c) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    const fig = el("ctxCoverFig");
    const label = el("ctxCoverLabel");
    const say = el("ctxCoverSay");
    const lots = Number(el("lots") && el("lots").value) || 0;
    const picked = c.picked;
    box.classList.remove("is-short");
    if (!picked) {
      if (fig) fig.hidden = true;
      if (label) label.textContent = t("strategy_cover_none_fig");
      if (say) say.textContent = t("strategy_cover_none");
      return;
    }
    if (fig) fig.hidden = false;
    const mix = currentKindMix();
    let have = Number(picked.stock) || 0;
    let short = Math.max(0, lots - have);
    let worst = null;
    if (mix && picked.stock_by_kind) {
      // A fixed split: each kind's seats can only take that kind's matches.
      have = 0;
      short = 0;
      ["private", "classic", "motorcycle"].forEach((k) => {
        const seats = Number(mix[k]) || 0;
        if (!seats) return;
        const s = Number(picked.stock_by_kind[k]) || 0;
        have += s;
        const gap = Math.max(0, seats - s);
        short += gap;
        if (gap && (!worst || gap > worst.gap)) worst = { kind: k, have: s, gap };
      });
    }
    if (fig) fig.textContent = num(have);
    if (label) label.textContent = t("strategy_cover_label");
    let line;
    if (!short) line = t("strategy_cover_ok", { lots: num(lots) });
    else if (short >= lots) line = t("strategy_cover_zero");
    else if (worst) line = t("strategy_cover_short_kind", { n: num(lots - short), lots: num(lots), have: num(worst.have), kind: I18n.kindLo(worst.kind) });
    else line = t("strategy_cover_short", { n: num(lots - short), lots: num(lots) });
    if (say) say.textContent = line;
    box.classList.toggle("is-short", short > 0);
  }

  function paintCtx() {
    paintSummary();
    const c = ctxFor();
    paintKindStats(ctxData);
    paintPatternStats(c);
    paintLotsChart(c);
    paintCover(c);
    paintMoneyChart(c);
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
    if (r.plate_type !== "private") return "-";
    const id = r.category_id;
    return id == null || id === "" ? "-" : String(id);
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

  // After a removal the list on screen is shorter than the server's: total, flags, and mix follow it.
  function retotal(data) {
    const rows = data.rows || [];
    data.mid_total = rows.reduce((sum, r) => sum + (Number(r.mid) || 0), 0);
    const target = Number(data.target_aed) || 0;
    data.shortfall = data.mid_total < target;
    data.overshoot = data.mid_total > target * 1.12;
    const mix = {};
    rows.forEach((r) => {
      const key = `${r.plate_type}:${r.n_digits}`;
      mix[key] = mix[key] || { plate_type: r.plate_type, n_digits: Number(r.n_digits), n: 0, mid: 0 };
      mix[key].n += 1;
      mix[key].mid += Number(r.mid) || 0;
    });
    data.mix = Object.values(mix);
  }

  function render(data) {
    if (data && Array.isArray(data.rows)) {
      const before = data.rows.length;
      data.rows = data.rows.filter((r) => !droppedPlates.has(uidOf(r)));
      if (data.rows.length !== before) retotal(data);
    }
    lastPayload = data;
    built = true;
    maxStep = 4;
    if (pager) viewStep = 4;
    paintTally();
    const short = el("short");
    if (short) {
      if (data.shortfall) {
        short.hidden = false;
        short.textContent = t("strategy_short", { gap: money(Number(data.target_aed) - Number(data.mid_total)) });
      } else if (data.overshoot) {
        short.hidden = false;
        short.textContent = t("strategy_over", { gap: money(Number(data.mid_total) - Number(data.target_aed)) });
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
        <td class="st-act"><button type="button" class="paper-btn" data-sk-drop="${uidOf(r)}">${t("strategy_remove")}</button></td>
      </tr>`
        )
        .join("");
      tb.querySelectorAll("tr").forEach((tr) => {
        tr.addEventListener("click", () => {
          document.querySelector('[data-tab="value"]').click();
          valuePlate(tr.dataset.n, tr.dataset.t, tr.dataset.c);
        });
      });
      tb.querySelectorAll("[data-sk-drop]").forEach((btn) => {
        btn.addEventListener("click", (ev) => {
          ev.stopPropagation();
          droppedPlates.add(String(btn.getAttribute("data-sk-drop")));
          if (lastPayload) render(lastPayload);
        });
      });
    }
    const again = el("again");
    const exp = el("export");
    if (again) again.disabled = false;
    if (exp) exp.disabled = false;
    syncWizard();
    if (typeof Assistant !== "undefined" && Assistant.onState) Assistant.onState();
  }

  /** The list's figures in the header; once the form no longer matches the built list it says "Last built". */
  function paintTally() {
    const tally = el("tally");
    if (!tally) return;
    if (!lastPayload) {
      tally.textContent = "";
      tally.classList.remove("is-stale");
      return;
    }
    const line = t("strategy_tally", {
      n: (lastPayload.rows || []).length.toLocaleString("en-AE"),
      mid: money(lastPayload.mid_total),
      target: money(lastPayload.target_aed),
    });
    const stale = isStale();
    tally.textContent = stale ? t("strategy_tally_stale", { line }) : line;
    tally.classList.toggle("is-stale", stale);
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
    if (droppedPlates.size) body.exclude = [...droppedPlates];
    setBusy(true);
    try {
      const dataP = streamPlan(body, noteBuild);
      const reelP = runBuildReel();
      const data = await dataP;
      await reelP;
      render(data);
      builtFields = JSON.stringify(fields);
      paintTally(); // painted once in render, before the inputs were recorded
      return data;
    } catch (err) {
      const msg = String((err && err.message) || "").trim();
      if (!msg || /^not found$/i.test(msg) || msg === t("err_value") || /\[object Object\]/i.test(msg)) {
        setErr(t("strategy_build_unreachable"));
      } else {
        setErr(msg);
      }
      return null;
    } finally {
      setBusy(false);
    }
  }

  function exportFilename(payload) {
    const day = String((payload && payload.auction_date) || `m${(payload && payload.month) || 1}`);
    const ptype = String((payload && payload.plate_type) || "all");
    return `auction-strategy-${day}-${ptype}.xlsx`;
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
      if (out.size > 1) {
        const order = ["combination", "repdigit", "round", "palindrome", "sequence", "paired", "alternating", "year", "run"];
        const primary = order.find((p) => out.has(p));
        return primary ? new Set([primary]) : out;
      }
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
      if (a === b && c === d && a !== c) hits.add("paired");
      if (a === c && b === d && a !== b) hits.add("alternating");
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
    const order = ["combination", "repdigit", "round", "palindrome", "sequence", "paired", "alternating", "year", "run"];
    const primary = order.find((p) => hits.has(p));
    return primary ? new Set([primary]) : hits;
  }

  function xmlText(value) {
    return String(value ?? "")
      .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function colLetter(n) {
    let s = "";
    let x = n + 1;
    while (x) {
      x -= 1;
      s = String.fromCharCode(65 + (x % 26)) + s;
      x = Math.floor(x / 26);
    }
    return s;
  }

  function crc32(buf) {
    let c = 0xffffffff;
    for (let i = 0; i < buf.length; i += 1) {
      c = CRC32_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
    }
    return (c ^ 0xffffffff) >>> 0;
  }

  function u16(n) {
    const b = new Uint8Array(2);
    new DataView(b.buffer).setUint16(0, n, true);
    return b;
  }

  function u32(n) {
    const b = new Uint8Array(4);
    new DataView(b.buffer).setUint32(0, n, true);
    return b;
  }

  function concatBytes(parts) {
    const n = parts.reduce((sum, p) => sum + p.length, 0);
    const out = new Uint8Array(n);
    let o = 0;
    parts.forEach((p) => {
      out.set(p, o);
      o += p.length;
    });
    return out;
  }

  function zipStore(files) {
    const enc = new TextEncoder();
    const locals = [];
    const centrals = [];
    let offset = 0;
    files.forEach((f) => {
      const name = enc.encode(f.name);
      const data = typeof f.data === "string" ? enc.encode(f.data) : f.data;
      const crc = crc32(data);
      const local = concatBytes([
        u32(0x04034b50),
        u16(20),
        u16(0),
        u16(0),
        u16(0),
        u16(0),
        u32(crc),
        u32(data.length),
        u32(data.length),
        u16(name.length),
        u16(0),
        name,
        data,
      ]);
      const central = concatBytes([
        u32(0x02014b50),
        u16(20),
        u16(20),
        u16(0),
        u16(0),
        u16(0),
        u16(0),
        u32(crc),
        u32(data.length),
        u32(data.length),
        u16(name.length),
        u16(0),
        u16(0),
        u16(0),
        u16(0),
        u32(0),
        u32(offset),
        name,
      ]);
      locals.push(local);
      centrals.push(central);
      offset += local.length;
    });
    const center = concatBytes(centrals);
    const end = concatBytes([
      u32(0x06054b50),
      u16(0),
      u16(0),
      u16(files.length),
      u16(files.length),
      u32(center.length),
      u32(offset),
      u16(0),
    ]);
    return concatBytes([...locals, center, end]);
  }

  function xCell(ref, value, style, kind) {
    const s = style != null ? ` s="${style}"` : "";
    if (value == null || value === "") return `<c r="${ref}"${s}/>`;
    if (kind === "n") return `<c r="${ref}"${s}><v>${value}</v></c>`;
    return `<c r="${ref}"${s} t="inlineStr"><is><t xml:space="preserve">${xmlText(value)}</t></is></c>`;
  }

  function xRow(r, cells, height) {
    const ht = height ? ` ht="${height}" customHeight="1"` : "";
    return `<row r="${r}"${ht}>${cells.join("")}</row>`;
  }

  function listHeaders() {
    return [
      t("csv_lot"),
      t("col_plate") || "Plate",
      t("col_kind"),
      t("col_category"),
      t("csv_digits"),
      t("col_mid"),
      t("csv_share"),
      t("csv_premium"),
      ...CSV_PATTERNS.map((p) => t(CSV_PAT_I18N[p])),
      t("col_trend"),
      t("csv_change"),
      t("col_why"),
    ];
  }

  function exportRows(payload) {
    const yes = t("csv_yes");
    const no = t("csv_no");
    const yn = (ok) => (ok ? yes : no);
    const rows = catalogOrder(payload.rows);
    const midTotal = Number(payload.mid_total) || rows.reduce((sum, r) => sum + (Number(r.mid) || 0), 0);
    const trendWord = (d) => {
      if (d === "up") return t("forecast_up");
      if (d === "down") return t("forecast_down");
      if (d === "steady") return t("forecast_steady");
      return I18n.get() === "ar" ? "غير واضح" : "Not enough";
    };
    return rows.map((r, i) => {
      const ptype = String(r.plate_type || "");
      let cat = "";
      if (ptype === "private" && r.category_id != null && r.category_id !== "") {
        cat = String(r.category_id);
      }
      const hits = patternHits(r);
      const mid = Number(r.mid) || 0;
      const share = midTotal ? Math.round((1000 * mid) / midTotal) / 10 : "";
      const tr = r.trend || {};
      const pct = tr.pct == null || tr.pct === "" ? "" : Number(tr.pct);
      return {
        lot: i + 1,
        plate: r.plate_number,
        kind: I18n.kind(ptype),
        cat,
        digits: Number(r.n_digits) || "",
        mid,
        share,
        premium: yn(Boolean(r.premium)),
        premiumYes: Boolean(r.premium),
        flags: CSV_PATTERNS.map((p) => hits.has(p)),
        flagWords: CSV_PATTERNS.map((p) => yn(hits.has(p))),
        trend: trendWord(tr.direction || "unclear"),
        pct: Number.isFinite(pct) ? pct : "",
        why: r.why || "",
      };
    });
  }

  function briefPairs(payload, nLots) {
    const prefer = (payload.prefer_patterns || []).filter((p) => CSV_PATTERNS.includes(p));
    const requested = prefer.length ? prefer.map((p) => t(CSV_PAT_I18N[p])).join(", ") : t("pat_any");
    let vs = t("csv_on");
    if (payload.shortfall) vs = t("csv_below");
    else if (payload.overshoot) vs = t("csv_above");
    const midTotal = Number(payload.mid_total) || 0;
    return [
      [t("csv_report"), ""],
      [t("strategy_date"), payload.auction_date || ""],
      [t("strategy_kind"), I18n.kind(payload.plate_type || "all")],
      [t("csv_lots_n"), nLots],
      [t("csv_target_aed"), Number(payload.target_aed) || 0],
      [t("csv_list_est"), midTotal],
      [t("csv_vs"), vs],
      [t("csv_requested"), requested],
    ];
  }

  function lotsSheetXml(headers, rows) {
    const lastCol = colLetter(headers.length - 1);
    const lastRow = rows.length + 1;
    const widths = [6, 10, 13, 10, 8, 16, 9, 10, ...CSV_PATTERNS.map(() => 13), 12, 10, 52];
    const cols = widths
      .slice(0, headers.length)
      .map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`)
      .join("");
    const head = headers.map((h, i) => xCell(`${colLetter(i)}1`, h, 1));
    const body = rows.map((r, idx) => {
      const n = idx + 2;
      const cells = [
        xCell(`A${n}`, r.lot, 0, "n"),
        xCell(`B${n}`, r.plate, 0),
        xCell(`C${n}`, r.kind, 0),
        xCell(`D${n}`, r.cat, 0),
        xCell(`E${n}`, r.digits, 0, "n"),
        xCell(`F${n}`, r.mid, 2, "n"),
        xCell(`G${n}`, r.share === "" ? "" : r.share, 3, r.share === "" ? "" : "n"),
        xCell(`H${n}`, r.premium, r.premiumYes ? 4 : 5),
        ...r.flagWords.map((word, p) => xCell(`${colLetter(8 + p)}${n}`, word, r.flags[p] ? 4 : 5)),
        xCell(`${colLetter(8 + CSV_PATTERNS.length)}${n}`, r.trend, 0),
        xCell(`${colLetter(9 + CSV_PATTERNS.length)}${n}`, r.pct === "" ? "" : r.pct, 3, r.pct === "" ? "" : "n"),
        xCell(`${colLetter(10 + CSV_PATTERNS.length)}${n}`, r.why, 6),
      ];
      return xRow(n, cells, 18);
    });
    return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheetViews><sheetView tabSelected="1" workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>
  <sheetFormatPr defaultRowHeight="16"/>
  <cols>${cols}</cols>
  <sheetData>${xRow(1, head, 22)}${body.join("")}</sheetData>
  <autoFilter ref="A1:${lastCol}${lastRow}"/>
</worksheet>`;
  }

  function briefSheetXml(pairs) {
    const rows = pairs.map((pair, i) => {
      const n = i + 1;
      const money = n === 5 || n === 6;
      return xRow(n, [
        xCell(`A${n}`, pair[0], 7),
        money && pair[1] !== "" ? xCell(`B${n}`, pair[1], 2, "n") : n === 4 ? xCell(`B${n}`, pair[1], 0, "n") : xCell(`B${n}`, pair[1], 8),
      ]);
    });
    return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetFormatPr defaultRowHeight="18"/>
  <cols><col min="1" max="1" width="28" customWidth="1"/><col min="2" max="2" width="28" customWidth="1"/></cols>
  <sheetData>${rows.join("")}</sheetData>
</worksheet>`;
  }

  function payloadXlsx(payload) {
    const headers = listHeaders();
    const rows = exportRows(payload);
    const brief = briefPairs(payload, rows.length);
    const lotsName = t("csv_sheet_lots") || "Lots";
    const briefName = t("csv_sheet_brief") || "Brief";
    const files = [
      {
        name: "[Content_Types].xml",
        data: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>`,
      },
      {
        name: "_rels/.rels",
        data: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>`,
      },
      {
        name: "xl/_rels/workbook.xml.rels",
        data: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>`,
      },
      {
        name: "xl/workbook.xml",
        data: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="${xmlText(lotsName)}" sheetId="1" r:id="rId1"/>
    <sheet name="${xmlText(briefName)}" sheetId="2" r:id="rId2"/>
  </sheets>
</workbook>`,
      },
      {
        name: "xl/styles.xml",
        data: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="2">
    <numFmt numFmtId="164" formatCode="#,##0"/>
    <numFmt numFmtId="165" formatCode="0.0"/>
  </numFmts>
  <fonts count="5">
    <font><sz val="11"/><color theme="1"/><name val="Calibri"/><family val="2"/></font>
    <font><b/><sz val="11"/><color rgb="FF1C140C"/><name val="Calibri"/><family val="2"/></font>
    <font><b/><sz val="11"/><color rgb="FF1B6B3A"/><name val="Calibri"/><family val="2"/></font>
    <font><sz val="11"/><color rgb="FF9A8F84"/><name val="Calibri"/><family val="2"/></font>
    <font><b/><sz val="11"/><color rgb="FF9F1D16"/><name val="Calibri"/><family val="2"/></font>
  </fonts>
  <fills count="5">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF6EDD8"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFE7F3EA"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFBEAE8"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border><left/><right/><top/><bottom style="thin"><color rgb="FFD4C4A8"/></bottom><diagonal/></border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="9">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
    <xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
    <xf numFmtId="0" fontId="2" fillId="3" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="0" fontId="4" fillId="4" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="center"/></xf>
    <xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
  </cellXfs>
</styleSheet>`,
      },
      { name: "xl/worksheets/sheet1.xml", data: lotsSheetXml(headers, rows) },
      { name: "xl/worksheets/sheet2.xml", data: briefSheetXml(brief) },
    ];
    return zipStore(files);
  }

  function setExportNote(msg) {
    const node = $("pattern-export-note");
    if (!node) return;
    node.textContent = msg || "";
    node.hidden = !msg;
  }

  function triggerBlobDownload(data, name, mime) {
    const blob = new Blob([data], { type: mime });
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
    try {
      const bytes = payloadXlsx(lastPayload);
      triggerBlobDownload(
        bytes,
        exportFilename(lastPayload),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
      );
    } catch (err) {
      setExportNote(String((err && err.message) || "").trim() || t("strategy_export_fail"));
    }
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
    setLots(Number(el("lots").value) || MIN_LOTS, false, false);
    bindTarget();
    bindLots();
    ["private", "classic", "motorcycle"].forEach((k) => {
      const node = $(cfg.nPrefix + k);
      if (!node) return;
      node.addEventListener("input", () => {
        node.value = String(node.value || "").replace(/[^\d]/g, "");
        applySplitToLots();
        scheduleCtx();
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
        lotsCommitted = false;
        scheduleHint();
      });
    }
    const mixBtn = el("mixToggle");
    if (mixBtn) {
      mixBtn.addEventListener("click", () => {
        const split = el("split");
        if (!split || el("type").value !== "all") return;
        const open = split.dataset.open !== "1";
        split.dataset.open = open ? "1" : "";
        if (!open) {
          ["private", "classic", "motorcycle"].forEach((k) => {
            const node = $(cfg.nPrefix + k);
            if (node) node.value = "";
          });
        }
        setKind("all");
        applySplitToLots();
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

  function refresh(opts) {
    const o = opts || {};
    if (!bound) return;
    paintDateFace();
    setKind(el("type").value);
    setLots(Number(el("lots").value) || MIN_LOTS, false, false);
    if (lastPayload) {
      setKindMix(lastPayload.kind_mix);
      setPrefer(lastPayload.prefer_patterns);
    }
    const n = parseTarget(el("target").value);
    if (Number.isInteger(n)) setTarget(n, false);
    if (!o.theme) fetchHint();
    if (lastPayload && !inflight) {
      if (o.theme) render(lastPayload);
      else build(lastPayload.seed);
    }
    const go = el("go");
    if (go && !inflight && !pager) go.textContent = t("strategy_go");
    if (pager && !inflight) paintPager();
  }

  const ALLOWED_PATS = ["palindrome", "repdigit", "round", "sequence", "paired", "alternating", "year", "run", "combination", "any"];
  let lotsCommitted = false;

  function lotsLocked() {
    const node = el("lots");
    return !!(node && node.disabled);
  }

  function currentKindMix() {
    if (el("type").value !== "all") return null;
    const keys = ["private", "classic", "motorcycle"];
    const mix = {};
    let any = false;
    keys.forEach((k) => {
      const node = $(cfg.nPrefix + k);
      const v = String((node && node.value) || "").replace(/[^\d]/g, "");
      if (v === "") mix[k] = null;
      else {
        any = true;
        mix[k] = Number(v);
      }
    });
    return any ? mix : null;
  }

  function missingFields() {
    const missing = [];
    if (!kindReady()) missing.push("kind");
    if (el("type").value === "all") {
      const mix = currentKindMix();
      if (mix) {
        if (!Number.isInteger(mix.private)) missing.push("mix_private");
        else if (!Number.isInteger(mix.classic)) missing.push("mix_classic");
        else if (!Number.isInteger(mix.motorcycle)) missing.push("mix_motorcycle");
        else if (!lotsReady()) missing.push("kind_mix");
      } else if (!lotsReady()) {
        missing.push("n_lots");
      }
    } else if (!lotsReady()) {
      missing.push("n_lots");
    }
    if (!dateReady()) missing.push("auction_date");
    if (!targetReady()) missing.push("target_aed");
    return missing;
  }

  function firstIncompleteStep() {
    if (!kindReady()) return 1;
    if (el("type").value === "all") {
      const mix = currentKindMix();
      if (mix) {
        const keys = ["private", "classic", "motorcycle"];
        const ok =
          keys.every((k) => Number.isInteger(mix[k]) && mix[k] >= 0) &&
          keys.reduce((s, k) => s + mix[k], 0) >= MIN_LOTS &&
          keys.reduce((s, k) => s + mix[k], 0) <= MAX_LOTS;
        if (!ok) return 1;
      } else if (!lotsReady()) {
        return 1;
      }
    } else if (!lotsReady()) {
      return 1;
    }
    const preferOn = el("prefer")
      ? [...el("prefer").querySelectorAll("[data-pat].is-on")].map((btn) => btn.dataset.pat).filter(Boolean)
      : [];
    if (!preferOn.length && !dateReady() && !targetReady()) return 2;
    if (!dateReady() || !targetReady()) return 3;
    if (!built) return 3;
    return 4;
  }

  // True when the list on screen was built from different inputs than the form holds now.
  function isStale() {
    if (!built || !builtFields) return false;
    try {
      return JSON.stringify(readForm()) !== builtFields;
    } catch (err) {
      return true; // form no longer valid as built, so the list cannot match it
    }
  }

  function getState() {
    const dt = selectedDate();
    const target = parseTarget(el("target").value);
    const lots = Number(el("lots") && el("lots").value);
    const b = dateBounds();
    const box = el("prefer");
    const prefer = box
      ? [...box.querySelectorAll("[data-pat].is-on")].map((btn) => btn.dataset.pat).filter(Boolean)
      : [];
    let preview = null;
    if (lastPayload) {
      preview = {
        n_rows: (lastPayload.rows || []).length,
        mid_total: lastPayload.mid_total,
        shortfall: !!lastPayload.shortfall,
        overshoot: !!lastPayload.overshoot,
        target_aed: lastPayload.target_aed,
        seed: lastPayload.seed,
      };
    }
    return {
      kind: el("type").value || null,
      kind_mix: currentKindMix(),
      n_lots: Number.isInteger(lots) ? lots : null,
      lots_locked: lotsLocked(),
      lots_committed: lotsCommitted,
      prefer,
      target_aed: Number.isInteger(target) ? target : null,
      auction_date: dt ? dt.iso : null,
      step: viewStep,
      max_step: maxStep,
      built,
      stale: isStale(),
      inflight,
      preview,
      limits: {
        min_lots: MIN_LOTS,
        max_lots: MAX_LOTS,
        min_target: MIN_TARGET,
        max_target: MAX_TARGET,
        date_min: b.min,
        date_max: b.max,
      },
      missing: missingFields(),
    };
  }

  function apiOk(result) {
    return { ok: true, result: result == null ? getState() : result };
  }

  function apiFail(error) {
    return { ok: false, error: String(error || t("strategy_bad_input")) };
  }

  function apiSetKind(kind) {
    const next = String(kind || "");
    if (!KINDS.includes(next)) return apiFail(t("strategy_need_kind"));
    ["private", "classic", "motorcycle"].forEach((k) => {
      const node = $(cfg.nPrefix + k);
      if (node && next !== "all") node.value = "";
    });
    setKind(next);
    lotsCommitted = false;
    if (pager) gotoStep(1);
    return apiOk();
  }

  function apiSetKindMix(mix) {
    if (el("type").value !== "all") return apiFail(t("ai_split_only_all"));
    const keys = ["private", "classic", "motorcycle"];
    let wrote = false;
    keys.forEach((k) => {
      if (mix == null || mix[k] == null || mix[k] === "") return;
      const n = Number(mix[k]);
      if (!Number.isInteger(n) || n < 0) return;
      const node = $(cfg.nPrefix + k);
      if (node) node.value = String(n);
      wrote = true;
    });
    if (!wrote) return apiFail(t("strategy_split_sum", { n: String(el("lots").value || "") }));
    applySplitToLots();
    const complete = currentKindMix();
    const allIn =
      complete &&
      keys.every((k) => Number.isInteger(complete[k]) && complete[k] >= 0);
    if (allIn) {
      const sum = keys.reduce((s, k) => s + complete[k], 0);
      if (sum < MIN_LOTS || sum > MAX_LOTS) return apiFail(t("strategy_bad_input"));
    }
    syncWizard();
    if (pager) gotoStep(allIn ? 2 : 1);
    return apiOk();
  }

  function apiSetLots(n) {
    const v = Number(n);
    if (lotsLocked()) {
      const sum = splitSum();
      if (Number.isInteger(v) && v === sum) return apiOk();
      return apiFail(t("ai_lots_locked"));
    }
    if (!Number.isInteger(v) || v < MIN_LOTS || v > MAX_LOTS) return apiFail(t("ai_lot_range", { n: String(n) }));
    setLots(v);
    syncWizard();
    if (pager) gotoStep(2);
    return apiOk();
  }

  function apiSetPrefer(list) {
    const arr = Array.isArray(list) ? list.map(String) : [];
    const bad = arr.filter((p) => !ALLOWED_PATS.includes(p));
    if (bad.length) return apiFail(t("pattern_need"));
    if (arr.includes("any") && arr.length > 1) return apiFail(t("pattern_need"));
    setPrefer(arr);
    syncWizard();
    if (pager) gotoStep(3);
    return apiOk();
  }

  function apiSetTarget(n) {
    const v = Number(n);
    const msg = targetIssue(Number.isInteger(v) ? v : NaN);
    if (msg) return apiFail(msg);
    setTarget(v, false);
    syncWizard();
    if (pager) gotoStep(3);
    return apiOk();
  }

  function apiSetDate(iso) {
    const v = String(iso || "").slice(0, 10);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(v)) return apiFail(t("strategy_need_month"));
    const b = dateBounds();
    if (v < b.min || v > b.max) return apiFail(t("strategy_need_month"));
    setDate(v);
    scheduleHint();
    syncWizard();
    if (pager) gotoStep(3);
    return apiOk();
  }

  function beginRevise(section) {
    const sec = String(section || "");
    if (sec === "kind" || sec === "n_lots" || sec === "kind_mix" || sec === "mix_private" || sec === "mix_classic" || sec === "mix_motorcycle") {
      lotsCommitted = false;
    }
    if (sec === "kind" || sec === "kind_mix" || sec === "mix_private" || sec === "mix_classic" || sec === "mix_motorcycle") {
      ["private", "classic", "motorcycle"].forEach((k) => {
        const node = $(cfg.nPrefix + k);
        if (node) node.value = "";
      });
      applySplitToLots();
    }
  }

  function apiGoStep(n, section) {
    const next = Number(n);
    if (!Number.isInteger(next) || next < 1 || next > 4) return apiFail(t("strategy_bad_input"));
    beginRevise(section);
    if (viewStep !== next) gotoStep(next);
    if (viewStep !== next) return apiFail(nextIssue() || t("strategy_bad_input"));
    return apiOk();
  }

  function apiAdvance() {
    const issue = nextIssue();
    if (issue) return apiFail(issue);
    advance();
    return apiOk();
  }

  async function apiBuild() {
    const data = await build(null);
    if (!data) return apiFail((el("err") && el("err").textContent) || t("strategy_bad_input"));
    return apiOk({
      n_rows: (data.rows || []).length,
      mid_total: data.mid_total,
      target_aed: data.target_aed,
      shortfall: !!data.shortfall,
      overshoot: !!data.overshoot,
      prefer: data.prefer_patterns || [],
      prefer_hits: data.prefer_hits == null ? null : Number(data.prefer_hits),
    });
  }

  function apiExport() {
    if (!lastPayload || !(lastPayload.rows || []).length) return apiFail(t("strategy_export_empty"));
    exportList();
    const note = $("pattern-export-note");
    if (note && !note.hidden && note.textContent) return apiFail(note.textContent);
    return apiOk({ filename: exportFilename(lastPayload) });
  }

  const api = {
    getState,
    setKind: apiSetKind,
    setKindMix: apiSetKindMix,
    setLots: apiSetLots,
    setPrefer: apiSetPrefer,
    setTarget: apiSetTarget,
    setDate: apiSetDate,
    gotoStep: apiGoStep,
    advance: apiAdvance,
    build: apiBuild,
    exportList: apiExport,
    firstIncompleteStep,
  };

  return { load, refresh, api };
}

const PatternPlan = createPlanner({
  mode: "pattern",
  pager: true,
  page: "pattern-page",
  form: "pattern-form",
  type: "pattern-type",
  kinds: "pattern-kinds",
  split: "pattern-split",
  mixToggle: "pattern-mix-toggle",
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
  sum: "pattern-sum",
  sumKind: "pattern-sum-kind",
  sumMix: "pattern-sum-mix",
  sumMixRow: "pattern-sum-mix-row",
  sumLots: "pattern-sum-lots",
  sumPats: "pattern-sum-pats",
  sumTarget: "pattern-sum-target",
  sumDate: "pattern-sum-date",
  lotsChart: "pattern-lots-chart",
  lotsChartTitle: "pattern-lots-chart-title",
  lotsChartKey: "pattern-lots-chart-key",
  lotsPlot: "pattern-lots-plot",
  ctxCover: "pattern-ctx-cover",
  ctxCoverFig: "pattern-ctx-cover-fig",
  ctxCoverLabel: "pattern-ctx-cover-label",
  ctxCoverSay: "pattern-ctx-cover-say",
  nchart: "pattern-nchart",
  nchartTitle: "pattern-nchart-title",
  nchartSrc: "pattern-nchart-src",
  nchartSay: "pattern-nchart-say",
  nplot: "pattern-nplot",
});
