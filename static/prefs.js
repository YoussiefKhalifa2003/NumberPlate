/* Saved buyer preferences. localStorage only: this is a single-user local app.
   Shape: { kind, digits, patterns[], category_id, budget_aed, target_date, auto, saved_at }
   Patterns use the strategy vocabulary (palindrome, repdigit, round, sequence, paired, year, run). */
const Prefs = (() => {
  const KEY = "plate-prefs";
  const APPLIED_KEY = "plate-prefs-applied";
  const KINDS = ["all", "private", "classic", "motorcycle"];
  const PATTERNS = ["palindrome", "repdigit", "round", "sequence", "paired", "alternating", "year", "run"];
  const MARKET_PATTERNS = ["repdigit", "palindrome", "round", "paired", "alternating"];
  const FIELDS = ["kind", "digits", "patterns", "category_id", "budget_aed", "target_date"];

  function read() {
    try {
      const raw = localStorage.getItem(KEY);
      if (!raw) return {};
      const obj = JSON.parse(raw);
      return obj && typeof obj === "object" ? obj : {};
    } catch (e) {
      return {};
    }
  }

  function write(obj) {
    try {
      if (!obj || isEmptyObj(obj)) localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, JSON.stringify(obj));
    } catch (e) {
      /* storage blocked: preferences live for this page only */
    }
  }

  function isEmptyObj(obj) {
    return !FIELDS.some((k) => obj[k] != null && obj[k] !== "" && !(Array.isArray(obj[k]) && !obj[k].length));
  }

  function clean(partial) {
    const p = partial || {};
    const out = {};
    if (KINDS.includes(p.kind)) out.kind = p.kind;
    const d = Number(p.digits);
    if (Number.isInteger(d) && d >= 1 && d <= 5) out.digits = d;
    if (Array.isArray(p.patterns)) {
      const pats = p.patterns.filter((x) => PATTERNS.includes(x));
      if (pats.length) out.patterns = [...new Set(pats)];
    }
    const c = Number(p.category_id);
    if (Number.isInteger(c) && c >= 1 && c <= 50) out.category_id = c;
    const b = Number(String(p.budget_aed == null ? "" : p.budget_aed).replace(/[^\d]/g, ""));
    if (Number.isFinite(b) && b >= 1000) out.budget_aed = Math.round(b);
    const t = String(p.target_date || "");
    if (/^\d{4}-\d{2}-\d{2}$/.test(t)) out.target_date = t;
    if (typeof p.auto === "boolean") out.auto = p.auto;
    return out;
  }

  function get() {
    const p = read();
    if (p.auto === undefined) p.auto = true;
    return p;
  }

  // Public view for the assistant: only the six fields, no flags.
  function summary() {
    const p = get();
    const out = {};
    FIELDS.forEach((k) => {
      if (p[k] != null && p[k] !== "" && !(Array.isArray(p[k]) && !p[k].length)) out[k] = p[k];
    });
    return out;
  }

  function set(partial, merge) {
    const cur = merge === false ? { auto: get().auto } : get();
    const next = { ...cur, ...clean(partial) };
    // Explicit nulls clear a field.
    Object.keys(partial || {}).forEach((k) => {
      if (FIELDS.includes(k) && (partial[k] === null || partial[k] === "")) delete next[k];
    });
    next.saved_at = new Date().toISOString();
    write(next);
    resetApplied();
    return get();
  }

  function clear() {
    const auto = get().auto;
    write(auto === false ? { auto: false } : {});
    resetApplied();
    return get();
  }

  function isEmpty() {
    return isEmptyObj(get());
  }

  function setAuto(on) {
    const p = get();
    p.auto = Boolean(on);
    write(isEmptyObj(p) && p.auto ? {} : p);
  }

  function autoOn() {
    return get().auto !== false;
  }

  function toMarketPattern(patterns) {
    const list = Array.isArray(patterns) ? patterns : get().patterns || [];
    return list.find((p) => MARKET_PATTERNS.includes(p)) || "";
  }

  function appliedSet() {
    try {
      return new Set(JSON.parse(sessionStorage.getItem(APPLIED_KEY) || "[]"));
    } catch (e) {
      return new Set();
    }
  }

  function markApplied(tab) {
    try {
      const s = appliedSet();
      s.add(tab);
      sessionStorage.setItem(APPLIED_KEY, JSON.stringify([...s]));
    } catch (e) {
      /* ignore */
    }
  }

  function wasApplied(tab) {
    return appliedSet().has(tab);
  }

  function resetApplied() {
    try {
      sessionStorage.removeItem(APPLIED_KEY);
    } catch (e) {
      /* ignore */
    }
  }

  return {
    KINDS,
    PATTERNS,
    MARKET_PATTERNS,
    get,
    summary,
    set,
    clear,
    isEmpty,
    setAuto,
    autoOn,
    toMarketPattern,
    markApplied,
    wasApplied,
    resetApplied,
  };
})();
