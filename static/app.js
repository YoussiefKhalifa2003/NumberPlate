const $ = (id) => document.getElementById(id);

const state = {
  offset: 0,
  total: 0,
  limit: 12,
  seq: 0,
  panel: "panel-book",
  table: "ledger",
};

const avState = {
  offset: 0,
  total: 0,
  limit: 12,
  seq: 0,
  panel: "panel-available",
  table: "available-table",
};

const FIT_TABS = ["book", "available", "pattern", "marketplace"];
const BOOK_PATTERNS = ["repdigit", "palindrome", "round", "sequence", "paired", "alternating", "year", "run", "combination", "other"];
const API_MAX_LIMIT = 100;
const MIN_FIT_ROWS = 5;
const t = (key, vars) => I18n.t(key, vars);

let lastMeta = null;
let lastEstimate = null;

function fitBand(st) {
  const band = document.querySelector(`#${st.panel} .fit-body`);
  const table = $(st.table);
  if (!band || !table || !band.clientHeight) return null;
  const head = table.tHead ? table.tHead.getBoundingClientRect().height : 0;
  return { band, room: band.clientHeight - head - 1 };
}

// Integer division always leaves a strip of dead space under the last row, so
// the rows are stretched by the remainder to land flush on the footer rule.
function applyRowFit(st) {
  const panel = $(st.panel);
  const box = fitBand(st);
  if (!panel) return;
  if (!box || st.limit < MIN_FIT_ROWS || box.room <= 0) {
    panel.style.removeProperty("--row-h");
    return;
  }
  panel.style.setProperty("--row-h", `${(box.room / st.limit).toFixed(2)}px`);
}

// The ledger tabs are locked to the viewport, so the page size is whatever
// fits the table band rather than a fixed number.
function rowsThatFit(st) {
  if (window.innerWidth <= 700) return 20;
  const box = fitBand(st);
  // Panel not laid out yet, so there is nothing to measure against.
  if (!box) return st.limit;
  // Always size against the unstretched height from :root, never the
  // stretched value applyRowFit puts on the panel.
  const rowH =
    parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--row-h")) || 76;
  return Math.min(API_MAX_LIMIT, Math.max(4, Math.floor(box.room / rowH)));
}

// Keeps the row you were looking at on screen when the page size changes.
function syncLimit(st) {
  const next = rowsThatFit(st);
  if (next === st.limit) return false;
  st.offset = Math.floor(st.offset / next) * next;
  st.limit = next;
  return true;
}

function aed(n) {
  const v = Math.round(Number(n));
  const scaled = (value, unit) => {
    const num = (value >= 10 ? value.toFixed(1) : value.toFixed(2))
      .replace(/\.0$/, "")
      .replace(/\.00$/, "");
    if (I18n.isAr()) return t("money_scale", { n: num, unit: I18n.moneyUnit(unit) });
    return `AED ${num} ${unit}`;
  };
  // Threshold sits just under a billion so 999,999,999 rounds up to
  // "1 billion" instead of reading as "1000 million".
  if (v >= 999_950_000) return scaled(v / 1_000_000_000, "billion");
  if (v >= 1_000_000) {
    const millions = v / 1_000_000;
    if (millions >= 999.95) return scaled(v / 1_000_000_000, "billion");
    return scaled(millions, "million");
  }
  if (I18n.isAr()) return t("money_aed", { n: v.toLocaleString("en-AE") });
  return "AED " + v.toLocaleString("en-AE");
}

function aedSigned(n) {
  const v = Math.round(Number(n) || 0);
  const sign = v > 0 ? "+" : v < 0 ? "\u2212" : "";
  const abs = Math.abs(v);
  const scaled = (value, unit) => {
    const num = (value >= 10 ? value.toFixed(1) : value.toFixed(2))
      .replace(/\.0$/, "")
      .replace(/\.00$/, "");
    if (I18n.isAr()) return t("money_scale", { n: sign + num, unit: I18n.moneyUnit(unit) });
    return `AED ${sign}${num} ${unit}`;
  };
  let text;
  if (abs >= 999_950_000) text = scaled(abs / 1_000_000_000, "billion");
  else if (abs >= 1_000_000) {
    const millions = abs / 1_000_000;
    text = millions >= 999.95 ? scaled(abs / 1_000_000_000, "billion") : scaled(millions, "million");
  } else if (I18n.isAr()) text = t("money_aed", { n: sign + abs.toLocaleString("en-AE") });
  else text = "AED " + sign + abs.toLocaleString("en-AE");
  return "\u2066" + text + "\u2069";
}

function saleAvg(row) {
  if (!row) return 0;
  if (row.mean != null && row.mean !== "") return Number(row.mean) || 0;
  if (row.average != null && row.average !== "") return Number(row.average) || 0;
  return Number(row.median) || 0;
}

function trendPct(tr) {
  if (!tr || tr.pct == null || !Number.isFinite(Number(tr.pct))) return "";
  return String(Math.abs(Math.round(Number(tr.pct))));
}

function trendSpark(years) {
  if (!years || years.length < 3) return "";
  const vals = years.map((y) => saleAvg(y));
  const min = Math.min.apply(null, vals);
  const max = Math.max.apply(null, vals);
  const span = max - min || 1;
  const w = 88;
  const h = 36;
  const p = 4;
  const pts = years.map((y, i) => {
    const x = p + (i / (years.length - 1)) * (w - 2 * p);
    const yv = h - p - ((saleAvg(y) - min) / span) * (h - 2 * p);
    return `${x.toFixed(1)},${yv.toFixed(1)}`;
  });
  const last = pts[pts.length - 1].split(",");
  return `<svg class="forecast-spark" viewBox="0 0 ${w} ${h}" aria-hidden="true">
    <polyline fill="none" stroke="currentColor" stroke-width="1.6" points="${pts.join(" ")}" />
    <circle cx="${last[0]}" cy="${last[1]}" r="2.4" fill="currentColor" />
  </svg>`;
}

function trendPill(tr) {
  const d = (tr && tr.direction) || "unclear";
  const pct = trendPct(tr);
  if (d === "unclear") {
    return `<span class="trend-pill is-unclear">${t("dash")}</span>`;
  }
  const extra = pct ? ` ${pct}%` : "";
  return `<span class="trend-pill is-${d}"><i></i><strong>${t("forecast_" + d)}</strong>${extra}</span>`;
}

function trendCounts(tr) {
  const a = String(tr && tr.n_recent != null ? tr.n_recent : 0);
  const b = String(tr && tr.n_prior != null ? tr.n_prior : 0);
  if ((tr && tr.direction) === "unclear" && tr.reason !== "general") {
    return t("trend_counts_thin", { n_recent: a, n_prior: b });
  }
  return t("trend_counts", { n_recent: a, n_prior: b });
}

function trendPoolPhrase(tr, plateType, nDigits) {
  const pattern = I18n.pattern((tr && tr.pattern) || "none");
  const digits = I18n.digitsLabel(nDigits);
  const kind = I18n.kind(plateType);
  const scope = (tr && tr.scope) || "pattern";
  if (scope === "family") return t("forecast_pool_family", { pattern, digits, kind });
  if (scope === "signature") return t("forecast_pool_sig", { signature: (tr && tr.signature) || "", digits, kind });
  if (scope === "length") return t("forecast_pool_length", { digits, kind });
  return t("forecast_pool_pattern", { pattern, digits, kind });
}

function trendBasisLine(tr, plateType, nDigits) {
  if (!tr) return "";
  if (tr.reason === "general") return t("trend_basis_general");
  const vars = {
    signature: tr.signature || "",
    counts: trendCounts(tr),
  };
  const scope = tr.scope || "pattern";
  if (scope === "family") return t("trend_basis_family", vars);
  if (scope === "signature") return t("trend_basis_sig", vars);
  return vars.counts;
}

function trendSentence(tr, plateType, nDigits) {
  if (!tr) return "";
  if (tr.reason === "general") return t("forecast_note_general");
  const d = tr.direction || "unclear";
  const pool = trendPoolPhrase(tr, plateType, nDigits);
  const vars = {
    pool,
    pct: trendPct(tr),
    months: String(tr.months || 12),
    n_recent: String(tr.n_recent || 0),
    n_prior: String(tr.n_prior || 0),
    recent: tr.recent_median != null ? aed(tr.recent_median) : t("dash"),
    prior: tr.prior_median != null ? aed(tr.prior_median) : t("dash"),
  };
  if (d === "unclear") return t("forecast_note_unclear", vars);
  return t("forecast_note_" + d, vars);
}

function renderForecast(el, tr, plateType, nDigits) {
  if (!el) return;
  if (!tr) {
    el.hidden = true;
    el.innerHTML = "";
    return;
  }
  const d = tr.direction || "unclear";
  const pct = trendPct(tr);
  const kickerBits = [t("forecast_" + d)];
  if (pct && d !== "unclear") kickerBits.push(`${pct}%`);
  el.hidden = false;
  el.className = `forecast is-${d}`;
  el.innerHTML = `<span class="forecast-arrow" aria-hidden="true"></span>
    <div class="forecast-copy">
      <p class="forecast-kicker">${kickerBits.join(" · ")}</p>
      <p class="forecast-note">${trendSentence(tr, plateType, nDigits)}</p>
    </div>
    ${trendSpark(tr.years)}`;
}

function escAttr(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/</g, "&lt;");
}

function trendCell(row) {
  const tr = (row && row.trend) || {};
  const type = row && row.plate_type;
  const digits = row && row.n_digits;
  const basis = trendBasisLine(tr, type, digits);
  const title = trendSentence(tr, type, digits);
  return `<div class="sk-trend-box" title="${escAttr(title)}">${trendPill(tr)}<span class="sk-trend-basis">${escAttr(basis)}</span></div>`;
}

async function jget(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

function apiDetail(detail) {
  if (typeof detail === "string") return detail.trim();
  if (Array.isArray(detail)) {
    return detail.map((item) => (item && (item.msg || item.message)) || "").filter(Boolean).join(" ");
  }
  return "";
}

async function jpost(url, body) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(apiDetail(data.detail) || t("err_value"));
  return data;
}

function setSkin(type) {
  const plate = $("plate");
  plate.classList.remove("skin-private", "skin-classic", "skin-motorcycle");
  plate.classList.add(`skin-${type}`);
  $("category-wrap").hidden = type !== "private";
  const chip = $("plate-cat-chip");
  if (type === "classic") chip.textContent = "";
  else if (type === "motorcycle") chip.textContent = "1";
  else chip.textContent = $("category").value;
  syncDigitClass();
}

function toEastern(n) {
  return String(n).replace(/\d/g, (d) => "٠١٢٣٤٥٦٧٨٩"[d]);
}

function toSpacedEastern(n) {
  return toEastern(n).split("").join(" ");
}

function syncDigitClass() {
  const el = $("plate-number");
  if (!el) return;
  const n = el.value.replace(/\D/g, "");
  el.value = n;
  const ar = $("plate-digits-ar");
  if (ar) ar.textContent = n ? toSpacedEastern(n) : "";
}

function setEstimateNumber(raw) {
  const n = String(raw || "").replace(/\D/g, "").slice(0, 5);
  if ($("plate-number")) $("plate-number").value = n;
  syncDigitClass();
  return n;
}

function fillCategories(cats) {
  const html = cats
    .map((c) => `<option value="${c.category_id}">${I18n.categoryTitle(c.category_id, c.category_title)}</option>`)
    .join("");
  const sel = $("category");
  const keep = sel.value;
  sel.innerHTML = html;
  const preferred = cats.find((c) => String(c.category_id) === String(keep))
    || cats.find((c) => c.category_id === 17)
    || cats[0];
  if (preferred) sel.value = preferred.category_id;
  if ($("plate-type").value === "private") $("plate-cat-chip").textContent = $("category").value;
  const avCat = $("av-category");
  if (avCat) {
    const keepAv = avCat.value;
    const any = `<option value="">${t("any")}</option>`;
    avCat.innerHTML = any + html;
    avCat.value = [...avCat.options].some((o) => o.value === keepAv) ? keepAv : "";
  }
  const marketCat = $("market-category");
  if (marketCat) {
    const keepM = marketCat.value;
    marketCat.innerHTML = `<option value="">${t("any")}</option>` + html;
    marketCat.value = [...marketCat.options].some((o) => o.value === keepM) ? keepM : "";
  }
  syncMarketCatWrap();
}

function syncFit(tab) {
  const name = tab || document.querySelector(".tab.is-on")?.dataset.tab || "";
  document.body.classList.toggle("fit", FIT_TABS.includes(name));
}

function setAppTitle(btn) {
  const title = $("app-title");
  const key = btn && btn.querySelector("[data-i18n]") && btn.querySelector("[data-i18n]").getAttribute("data-i18n");
  if (!title || !key) return;
  title.setAttribute("data-i18n", key);
  title.textContent = t(key);
}

function setSideOpen(open) {
  const side = $("app-side");
  const scrim = $("side-scrim");
  const toggle = $("side-toggle");
  if (side) side.classList.toggle("is-open", open);
  if (scrim) scrim.hidden = !open;
  if (toggle) toggle.setAttribute("aria-expanded", open ? "true" : "false");
}

// The Dashboard group stays lit while either of its pages is open.
function syncNavGroups(btn) {
  document.querySelectorAll(".nav-group").forEach((group) => {
    group.classList.toggle("is-live", group.contains(btn));
  });
}

function bindNavGroups() {
  document.querySelectorAll(".nav-group .nav-parent").forEach((parent) => {
    parent.addEventListener("click", () => {
      const group = parent.closest(".nav-group");
      const open = !group.classList.contains("is-open");
      group.classList.toggle("is-open", open);
      parent.setAttribute("aria-expanded", open ? "true" : "false");
      // Opening the group with nothing of its own selected lands on its first page.
      if (open && !group.querySelector(".tab.is-on")) group.querySelector(".tab").click();
    });
  });
}

function bindTabs() {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      const name = btn.dataset.tab;
      document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("is-on", b === btn));
      syncNavGroups(btn);
      document.querySelectorAll(".panel").forEach((p) => {
        p.classList.toggle("is-on", p.id === "panel-" + name);
      });
      APP_TABS.forEach((t) => document.body.classList.toggle("tab-" + t, t === name));
      setAppTitle(btn);
      setSideOpen(false);
      syncFit(name);
      applyTheme();
      const prefilled = autoApplyPrefs(name);
      if (name === "book" && !prefilled) loadLedger();
      if (name === "available" && !prefilled) loadAvailable();
      if (name === "market" && !prefilled) loadMarket();
      if (name === "compare") seedCompare();
      if (name === "pattern" && typeof PatternPlan !== "undefined") PatternPlan.load();
      if (name === "books") loadBooks();
      if (name === "odesk") loadOdesk();
      if (name === "own" && typeof Mulkiya !== "undefined") Mulkiya.load();
      // The live feed runs while its page is open, and closes when another page opens.
      if (typeof Marketplace !== "undefined") {
        if (name === "marketplace") Marketplace.load();
        else Marketplace.stop();
      }
      if (typeof Assistant !== "undefined" && Assistant.onTab) Assistant.onTab(name);
    });
  });
}

function estimateDateBounds() {
  const y = new Date().getFullYear();
  return { min: `${y - 1}-01-01`, max: `${y + 2}-12-31` };
}

function cleanIsoDate(raw) {
  const s = String(raw || "").trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return "";
  const b = estimateDateBounds();
  if (s < b.min || s > b.max) return "";
  return s;
}

function setEstimateDate(raw) {
  const el = $("estimate-date");
  if (!el) return "";
  const iso = cleanIsoDate(raw);
  el.value = iso;
  return iso;
}

function currentEstimateDate() {
  const el = $("estimate-date");
  return el ? cleanIsoDate(el.value) : "";
}

let estimateSeq = 0;

function showEstimateError(msg) {
  const el = $("value-error");
  if (!el) return;
  el.hidden = !msg;
  el.textContent = msg || "";
}

function estimateBusy(on) {
  const btn = document.querySelector("#value-form button[type=submit]");
  if (!btn) return;
  btn.disabled = on;
  btn.classList.toggle("is-busy", on);
}

async function valuePlate(number, type, categoryId, targetDate) {
  setEstimateNumber(number);
  $("plate-type").value = type;
  setSkin(type);
  if (type === "private") {
    $("category").value = String(categoryId);
    $("plate-cat-chip").textContent = String(categoryId);
  }
  syncDigitClass();
  const date = targetDate === undefined ? currentEstimateDate() : setEstimateDate(targetDate);
  const body = {
    number: String(number),
    plate_type: type,
    category_id: Number(categoryId),
  };
  if (date) body.target_date = date;
  // Two quick estimates: only the newest one may paint the slip.
  const seq = ++estimateSeq;
  showEstimateError("");
  estimateBusy(true);
  let data;
  try {
    data = await jpost("/api/predict", body);
  } catch (err) {
    if (seq === estimateSeq) {
      estimateBusy(false);
      const raw = (err && err.message) || "";
      showEstimateError(raw && raw !== "Failed to fetch" ? I18n.tx(raw) : t("err_estimate_net"));
    }
    throw err;
  }
  if (seq !== estimateSeq) return;
  estimateBusy(false);
  renderResult(data);
  if (typeof Assistant !== "undefined" && Assistant.onState) Assistant.onState();
}

function monthYearLabel(iso) {
  const m = /^(\d{4})-(\d{2})/.exec(String(iso || ""));
  if (!m) return String(iso || "");
  return `${I18n.monthName(Number(m[2]))} ${m[1]}`;
}

function renderAsOf(el, asOf, plateType, nDigits) {
  if (!el) return;
  if (!asOf) {
    el.hidden = true;
    el.innerHTML = "";
    return;
  }
  const when = monthYearLabel(asOf.date);
  const pct = asOf.pct_year != null ? `${asOf.pct_year > 0 ? "+" : ""}${asOf.pct_year}%` : "";
  const basis =
    asOf.basis === "trend"
      ? t("asof_basis_trend", { pct, n: String(asOf.n_recent || 0) })
      : t("asof_basis_flat");
  const season = asOf.season || {};
  const monthName = I18n.monthName(asOf.month);
  const seasonLine =
    saleAvg(season) && !season.thin
      ? t("asof_season", {
          month: monthName,
          kind: I18n.kind(plateType),
          digits: I18n.digitsLabel(nDigits),
          med: aed(saleAvg(season)),
          n: String(season.n || 0),
        })
      : t("asof_season_thin", { month: monthName });
  el.hidden = false;
  el.className = `asof is-${asOf.basis}${asOf.thin ? " is-thin" : ""}`;
  el.innerHTML = `<p class="asof-kicker">${t("asof_title", { when })}</p>
    <p class="asof-money">${aed(asOf.mid)}</p>
    <p class="asof-range">${t("range_to", { low: aed(asOf.low), high: aed(asOf.high) })}</p>
    <p class="asof-note">${basis}</p>
    <p class="asof-note asof-season">${seasonLine}</p>`;
}

function renderSignals(data) {
  const el = $("signals-strip");
  if (!el) return;
  const s = data && data.signals;
  if (!s) {
    el.hidden = true;
    el.innerHTML = "";
    return;
  }
  const sold = s.sold || {};
  const stock = s.stock || {};
  const cal = s.calendar;
  const trendWord = sold.trend_direction ? t("forecast_" + sold.trend_direction) : t("dash");
  const soldMain = sold.n_comps
    ? t("sig_sold_main", { n: String(sold.n_comps), med: sold.mean != null ? aed(sold.mean) : sold.median != null ? aed(sold.median) : t("dash") })
    : t("sig_sold_none");
  const soldSub = sold.own_sales
    ? t("sig_sold_own", { n: String(sold.own_sales), trend: trendWord })
    : t("sig_sold_trend", { trend: trendWord });
  const stockMain = stock.in_inventory
    ? stock.transferable
      ? t("sig_stock_listed")
      : t("sig_stock_locked")
    : t("sig_stock_not_listed");
  const stockSub = t("sig_stock_similar", { n: Number(stock.similar_unsold || 0).toLocaleString() });
  const calMain = cal ? t("sig_cal_main", { when: monthYearLabel(cal.date), mid: aed(cal.mid) }) : t("sig_cal_none");
  const calSub = cal
    ? cal.season_mean != null && cal.season_n >= 20
      ? t("sig_cal_season", { med: aed(cal.season_mean), n: String(cal.season_n) })
      : cal.season_median != null && cal.season_n >= 20
        ? t("sig_cal_season", { med: aed(cal.season_median), n: String(cal.season_n) })
      : t("sig_cal_basis_" + (cal.basis || "flat"))
    : t("sig_cal_hint");
  const card = (key, main, sub) =>
    `<div class="signal ${key}"><p class="signal-label">${t("sig_" + key)}</p><p class="signal-main">${main}</p><p class="signal-sub">${sub}</p></div>`;
  el.hidden = false;
  el.innerHTML = card("sold", soldMain, soldSub) + card("stock", stockMain, stockSub) + card("calendar", calMain, calSub);
}

function renderBasedOn(meta) {
  const el = $("based-on");
  if (!el || !meta) return;
  const src = meta.sources || [];
  const book = src.find((x) => x.id === "sold_book") || { n: meta.n_sales, date_min: meta.date_min, date_max: meta.date_max };
  const inv = src.find((x) => x.id === "inventory") || { n: meta.n_unsold };
  const y1 = String(book.date_min || "").slice(0, 4);
  const y2 = String(book.date_max || "").slice(0, 4);
  el.textContent = t("based_on", {
    sold: Number(book.n || 0).toLocaleString(),
    years: y1 && y2 ? `${y1}-${y2}` : "",
    unsold: Number(inv.n || 0).toLocaleString(),
  });
}

function catChip(c) {
  const t = String(c.plate_type || "private").toLowerCase();
  if (t === "classic") return "";
  if (t === "motorcycle") return "1";
  return String(c.category_id ?? "");
}

const PATTERN_MASK = {
  paired: "XXYY",
  alternating: "XYXY",
  palindrome: "XYYX",
  round: "X000",
  repdigit: "XXX",
  combination: "XY",
};

function maskPlate(digits) {
  return plateFace({ plate_number: digits, plate_type: "private", mask: true }, "nano");
}

function plateFace(c, variant) {
  const kind = String(c.plate_type || "private").toLowerCase();
  const mask = Boolean(c.mask);
  const n = String(c.plate_number ?? "");
  const cat = mask ? "X" : catChip(c);
  const size = variant === "hero" ? "hero" : variant === "nano" ? "nano" : "mini";
  const ar = mask ? "" : n ? toSpacedEastern(n) : "";
  return `<div class="plate skin-${kind} ${size}${mask ? " is-mask" : ""}" aria-hidden="true">
    <aside class="plate-rail">
      <span class="rail-ar">أ. ع. م</span>
      <span class="rail-ar">أبوظبي</span>
      <span class="rail-en rail-ad"><span>A. D.</span></span>
      <span class="rail-ar">كلاسيك</span>
      <span class="rail-en rail-classic-word">CLASSIC</span>
    </aside>
    <div class="plate-main">
      <div class="plate-top">
        <div class="plate-brand">
          <img class="ad-word" src="/static/brand/ad-text-logo.jpg" alt="">
          <img class="ad-badge" src="/static/brand/ad-red-logo.jpg" alt="">
        </div>
        <span class="plate-cat">${cat}</span>
      </div>
      <span class="plate-digits">${n}</span>
      <div class="plate-digits-ar">${ar}</div>
      <div class="plate-foot">
        <span class="plate-uae-en">U.A.E</span>
        <span class="plate-uae-ar">الامارات</span>
      </div>
    </div>
  </div>`;
}

window.plateFace = plateFace;

function proofLines(c, extra, extraLabel) {
  const catBits = [I18n.categoryTitle(c.category_id, c.category_title), c.color_in_file].filter(Boolean);
  const cat = [...new Set(catBits)].join(", ");
  const auc = c.auction_number ? `#${c.auction_number}` : "";
  const src = [
    I18n.locLabel(c.source || t("source_xlsx")),
    c.sheet ? t("sheet_of", { sheet: I18n.locLabel(c.sheet) }) : "",
  ]
    .filter(Boolean)
    .join(", ");
  const rows = [
    [t("field_category"), cat],
    [t("field_date"), c.sale_date || ""],
    [t("field_auction"), auc],
    [t("field_via"), I18n.locLabel(c.auction_type || "")],
    [t("field_emirate"), I18n.locLabel(c.plate_source || t("abu_dhabi"))],
  ];
  if (extra) rows.push([I18n.tx(extraLabel) || extraLabel, extra]);
  rows.push([t("field_source"), src]);
  return rows
    .filter(([, v]) => v)
    .map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`)
    .join("");
}

function saleCard(c, extra, extraLabel) {
  const payload = encodeURIComponent(JSON.stringify({ c, extra: extra || "", extraLabel: extraLabel || "" }));
  return `<button type="button" class="sale-card" data-payload="${payload}">
      ${plateFace(c)}
      <p class="sold-kicker">${t("sold_kicker")}</p>
      <p class="sold-for">${aed(c.sale_value)}</p>
      <p class="open-hint">${t("open_hint")}</p>
  </button>`;
}

function closeSaleModal() {
  const modal = $("sale-modal");
  if (!modal) return;
  modal.hidden = true;
  document.body.classList.remove("modal-open");
}

function openSaleModal(c, extra, extraLabel) {
  const modal = $("sale-modal");
  const body = $("sale-modal-body");
  body.innerHTML = `
    <p class="slip-head" id="sale-modal-title">${t("auction_proof")}</p>
    <div class="sale-modal-plate">${plateFace(c, "hero")}</div>
    <p class="sold-kicker">${t("sold_kicker")}</p>
    <p class="sold-for">${aed(c.sale_value)}</p>
    <div class="sale-proof">
      <dl>${proofLines(c, extra, extraLabel)}</dl>
      <button type="button" class="stamp estimate-this">${t("estimate_this")}</button>
    </div>`;
  modal.hidden = false;
  document.body.classList.add("modal-open");
  body.querySelector(".estimate-this").addEventListener("click", () => {
    closeSaleModal();
    valuePlate(c.plate_number, c.plate_type, c.category_id);
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
}

function bindSaleCards(container) {
  container.querySelectorAll(".sale-card").forEach((card) => {
    card.addEventListener("click", () => {
      const { c, extra, extraLabel } = JSON.parse(decodeURIComponent(card.dataset.payload));
      openSaleModal(c, extra, extraLabel);
    });
  });
}

function bindSaleModal() {
  const modal = $("sale-modal");
  if (!modal) return;
  modal.querySelectorAll("[data-close-modal]").forEach((el) => {
    el.addEventListener("click", closeSaleModal);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !modal.hidden) closeSaleModal();
  });
}

function headlineFor(data) {
  if (data.market === "general") {
    return data.status === "ordinary" ? t("head_ordinary") : t("head_not_premium");
  }
  if (data.status === "sold_but_listed") return t("head_sold_listed");
  if (data.status === "already_sold") {
    const h = data.sold_history && data.sold_history[0];
    let age = null;
    if (h && h.sale_date) age = Math.round((Date.now() - Date.parse(h.sale_date)) / 86400000);
    return age != null && age <= 180 ? t("head_sold_recent") : t("head_sold_old");
  }
  if (data.status === "not_transferable") return t("head_not_transferable");
  if (data.status === "available") return t("head_available");
  if (data.status === "not_listed") return t("head_not_listed");
  if (data.status === "ordinary") return t("head_ordinary");
  return I18n.tx(data.headline);
}

function renderResult(data) {
  lastEstimate = data;
  $("result").hidden = false;
  document.querySelector(".slip").classList.remove("is-idle");
  $("why-band").hidden = false;
  const banner = $("status-banner");
  banner.hidden = false;
  banner.className = "status " + (data.status || "");
  let extra = "";
  if (data.sold_history && data.sold_history.length) {
    extra =
      `<p class="sold-hist">` +
      data.sold_history
        .map((h) => {
          const auc = h.auction_number ? t("hist_auction", { n: h.auction_number }) : t("hist_auction_bare");
          return t("hist_line", {
            price: aed(h.sale_value),
            date: h.sale_date,
            auc,
            via: I18n.locLabel(h.auction_type || ""),
            sheet: I18n.locLabel(h.sheet || ""),
            source: I18n.locLabel(h.source || ""),
          });
        })
        .join("<br>") +
      "</p>";
  }
  if (data.status === "available" && data.similar_unsold) {
    extra += `<p class="sold-hist">${t("similar_unsold", { n: data.similar_unsold.toLocaleString() })}</p>`;
  }
  banner.innerHTML = `<p>${headlineFor(data)}</p>${extra}`;
  const recent = $("value-recent");
  if (recent) recent.hidden = true;
  $("slip-id").textContent = `${data.plate} · ${I18n.categoryTitle(data.category_id, data.category_title)} · ${I18n.kind(data.plate_type)}`;
  // Your price arrives with the three sources (renderThreePrices). Until then the hero holds our model's figure, dimmed.
  const slip = document.querySelector(".slip");
  slip.classList.add("is-loading");
  $("slip-mid").textContent = aed(data.mid);
  $("slip-range").textContent = t("range_to", { low: aed(data.low), high: aed(data.high) });
  renderAsOf($("slip-asof"), data.as_of, data.plate_type, data.n_digits);
  renderForecast($("slip-forecast"), data.trend, data.plate_type, data.n_digits);
  renderSignals(data);
  const conf = ["high", "medium", "low"].includes(data.confidence) ? data.confidence : "low";
  const confEl = $("slip-conf");
  confEl.textContent = t(`conf_chip_${conf}`);
  confEl.className = `mn-conf is-${conf}`;
  const notes = $("model-notes");
  notes.hidden = false;
  notes.open = Boolean(data.as_of);
  const caveats = [t(`conf_${conf}`), ...(data.caveats || []).map((c) => I18n.tx(c))].filter(Boolean);
  $("slip-caveat").textContent = caveats.join(" ");
  $("slip-note").textContent = t("estimate_plain") + " " + (I18n.tx(data.blend_note) || "");
  $("why-list").innerHTML = (data.reasons || []).map((r) => `<li>${I18n.tx(r)}</li>`).join("");

  const exact = $("proof-exact");
  const exactBox = $("proof-exact-cards");
  if (data.sold_history && data.sold_history.length) {
    exact.hidden = false;
    exactBox.innerHTML = data.sold_history
      .map((c) => saleCard(c, c.sheet || "", t("workbook_sheet")))
      .join("");
    bindSaleCards(exactBox);
  } else {
    exact.hidden = true;
    exactBox.innerHTML = "";
  }

  const compsWrap = $("comps-wrap");
  const compsBox = $("comps-cards");
  compsWrap.hidden = !data.comps || data.comps.length === 0;
  compsBox.innerHTML = (data.comps || [])
    .map((c) => saleCard(c, I18n.tx(c.match_why || t("match_similar")), t("why_this_sale")))
    .join("");
  bindSaleCards(compsBox);
  renderThreePrices(data);
}

/* ------------------------------------------------------------------ your price: three sources
   Our model (the estimate above), the marketplace (PlateWatch: the plate's own ask, else the marketplace model) and
   social media (pending). /api/price/sources joins them: each counts by how sure it is. It loads after the
   estimate, so a slow or missing marketplace never holds the estimate up. */

let tpSeq = 0;
let lastSources = null;
let sourcesPending = null; // the running /api/price/sources request, for Plate AI to wait on

function renderThreePrices(data) {
  const box = $("three-prices");
  if (!box || !data || data.mid == null) return;
  box.hidden = false;
  lastSources = null;
  paintModelCard(modelPartFrom(data));
  const card = $("tp-market");
  card.classList.add("is-loading");
  card.classList.remove("is-empty");
  $("tp-market-v").textContent = "…";
  $("tp-market-range").textContent = "";
  $("tp-market-sub").textContent = t("tp_market_loading");
  $("tp-market-foot").textContent = "";
  const seq = ++tpSeq;
  const q = new URLSearchParams({ number: String(data.plate || ""), plate_type: data.plate_type || "private" });
  if (data.plate_type === "private" && data.category_id) q.set("category_id", String(data.category_id));
  sourcesPending = jget("/api/price/sources?" + q.toString())
    .then((src) => {
      if (seq === tpSeq) paintSources(src, data);
    })
    .catch(() => {
      if (seq === tpSeq) paintSources(null, data);
    });
}

/** Your price as Plate AI's card reads it: the joined figures and each source's figure and share. */
function yourForCard() {
  if (!lastSources) return null;
  const part = (p) => ({ key: p.key, state: p.state, mid: p.mid, weight: p.weight });
  return {
    mid: lastSources.price.mid,
    low: lastSources.price.low,
    high: lastSources.price.high,
    used: lastSources.used,
    total: lastSources.total,
    sources: [part(lastSources.model), part(lastSources.market), { key: "social", state: "pending", weight: 0 }],
  };
}

function modelPartFrom(data) {
  return {
    key: "model",
    state: "ok",
    mid: data.mid,
    low: data.low,
    high: data.high,
    confidence: data.confidence,
    premium: data.market === "premium",
    n_comps: data.n_comps || 0,
    own_sale: Boolean(data.sold_history && data.sold_history.length),
    weight: 1,
  };
}

function agoText(iso) {
  const ms = Date.now() - Date.parse(String(iso || ""));
  if (!Number.isFinite(ms)) return "";
  const min = Math.max(0, Math.round(ms / 60000));
  if (min < 1) return t("ago_now");
  if (min < 60) return t("ago_min", { n: min });
  const h = Math.round(min / 60);
  return h < 48 ? t("ago_h", { n: h }) : t("ago_d", { n: Math.round(h / 24) });
}

function paintSources(src, data) {
  const slip = document.querySelector(".slip");
  slip.classList.remove("is-loading");
  const parts = (src && src.sources) || [];
  const model = parts.find((p) => p.key === "model") || modelPartFrom(data);
  const market = parts.find((p) => p.key === "market") || { key: "market", state: "down", weight: 0 };
  const price = (src && src.price) || { mid: data.mid, low: data.low, high: data.high };
  lastSources = src ? { price, used: src.used, total: src.total, agree: src.agree, model, market } : null;
  $("slip-mid").textContent = aed(price.mid);
  $("slip-range").textContent = t("range_to", { low: aed(price.low), high: aed(price.high) });
  paintAgree(src);
  paintSourceList([model, market]);
  paintModelCard(model);
  paintMarketCard(market);
  paintYourBar(price, [model, market]);
  if (typeof Assistant !== "undefined" && Assistant.onState) Assistant.onState();
}

function paintAgree(src) {
  const el = $("yp-agree");
  if (!el) return;
  if (src && src.agree) {
    const r = Number(src.agree.ratio) || 1;
    el.className = "yp-agree " + (src.agree.close ? "is-close" : "is-apart");
    el.textContent = src.agree.close
      ? t("yp_agree")
      : t("yp_apart", { x: r < 10 ? r.toFixed(1).replace(/\.0$/, "") : String(Math.round(r)) });
    el.hidden = false;
  } else if (!src || src.used === 1) {
    el.className = "yp-agree is-one";
    el.textContent = t("yp_model_only");
    el.hidden = false;
  } else {
    el.hidden = true;
  }
}

/** The hero's source lines: each source's own figure, in the colour of its tick on the bar above. Social media is
    listed as pending, never hidden. */
function paintSourceList(parts) {
  const el = $("yp-src");
  if (!el) return;
  const row = (key, label, part) => {
    const on = Boolean(part && part.state === "ok" && part.weight > 0);
    const v = key === "social" ? t("tp_pending") : on ? sourceFigure(part) : t("dash");
    return `<li class="is-${key}${on ? "" : " is-off"}"><i aria-hidden="true"></i><span class="yp-src-k">${label}</span><span class="yp-src-v">${v}</span></li>`;
  };
  el.innerHTML = row("model", t("tp_model"), parts[0]) + row("market", t("tp_market"), parts[1]) + row("social", t("tp_social"), null);
}

/** A source's figure as its card shows it: the plate's own asks when it is listed, else the source's centre. */
function sourceFigure(p) {
  const own = p.basis === "listed" && p.listed;
  if (own) return own.low === own.high ? aed(own.low) : `${aed(own.low)} – ${aed(own.high)}`;
  return aed(p.mid);
}

function paintModelCard(m) {
  $("tp-model-v").textContent = aed(m.mid);
  $("tp-model-range").textContent = t("range_to", { low: aed(m.low), high: aed(m.high) });
  $("tp-model-tag").textContent = m.premium ? t("tp_tag_auction") : t("tp_tag_rule");
  $("tp-model-sub").textContent = m.own_sale
    ? t("tp_model_own")
    : !m.premium
      ? t("tp_model_general")
      : m.n_comps
        ? t("tp_model_comps", { n: Number(m.n_comps).toLocaleString("en-AE") })
        : t("tp_model_book");
  const conf = ["high", "medium", "low"].includes(m.confidence) ? m.confidence : "low";
  const foot = $("tp-model-foot");
  foot.textContent = t(`conf_chip_${conf}`);
  foot.className = `tp-foot is-${conf}`;
}

function paintMarketCard(m) {
  const card = $("tp-market");
  card.classList.remove("is-loading");
  const own = m.listed;
  let v = t("dash");
  let range = "";
  let sub = "";
  if (m.state === "ok" && m.basis === "listed" && own) {
    v = sourceFigure(m);
    range = own.listings > 1 ? t("tp_listed_now_n", { n: own.listings }) : t("tp_listed_now");
    sub = m.similar ? t("tp_like_ask", { price: aed(m.similar.mid) }) : "";
  } else if (m.state === "ok") {
    v = aed(m.mid);
    range = t("range_to", { low: aed(m.low), high: aed(m.high) });
    const bits = [t("tp_like_n", { n: Number(m.n_like || 0).toLocaleString("en-AE") })];
    if (m.ask_far && own && own.low) bits.push(t("tp_ask_far", { price: aed(own.low) }));
    else if (own && own.on_request) bits.push(t("tp_listed_hidden"));
    else if (m.was_listed && m.was_listed.last_ask) bits.push(t("tp_was_listed", { price: aed(m.was_listed.last_ask) }));
    sub = bits.join(" · ");
  } else if (m.state === "down") {
    sub = t("tp_market_down");
  } else if (own && own.on_request) {
    v = t("tp_on_request");
    sub = t("tp_listed_hidden");
  } else if (m.was_listed && m.was_listed.last_ask) {
    sub = t("tp_was_listed", { price: aed(m.was_listed.last_ask) });
  } else {
    sub = t("tp_too_few");
  }
  card.classList.toggle("is-empty", m.state !== "ok");
  $("tp-market-v").textContent = v;
  $("tp-market-range").textContent = range;
  $("tp-market-sub").textContent = sub;
  $("tp-market-foot").textContent =
    m.trained_at && m.learned_from
      ? t("tp_learnt", { ago: agoText(m.trained_at), n: Number(m.learned_from).toLocaleString("en-AE") })
      : "";
}

/** One scale for every price shown: logarithmic once the highest is over three times the lowest, so a band of
    thousands and a band of a hundred thousand can sit on the same line and both be read. */
function priceScale(values) {
  const vals = values.filter((v) => Number(v) > 0).map(Number);
  const lo = Math.min(...vals);
  let hi = Math.max(...vals);
  if (!(hi > lo)) hi = lo * 1.1 + 1;
  const log = hi / lo > 3;
  const f = log ? Math.log : (v) => v;
  const a = f(lo);
  const b = f(hi);
  return { lo, hi, log, at: (v) => Math.max(0, Math.min(100, ((f(Math.max(Number(v), 1)) - a) / (b - a)) * 100)) };
}

function bandsOf(price, parts) {
  const ok = parts.filter((p) => p && p.state === "ok" && p.low && p.high);
  return { ok, scale: priceScale([price.low, price.high, ...ok.flatMap((p) => [p.low, p.high])]) };
}

/** The hero's small picture: your range as a dark band, and where each source's own figure sits on it. */
function paintYourBar(price, parts) {
  const el = $("yp-bar");
  if (!el) return;
  const { ok, scale } = bandsOf(price, parts);
  const left = scale.at(price.low);
  const width = Math.max(1.2, scale.at(price.high) - left);
  const tick = (p) =>
    `<i class="yp-tick is-${p.key}" style="inset-inline-start:${scale.at(p.mid)}%" title="${t(p.key === "model" ? "tp_model" : "tp_market")}: ${aed(p.mid)}"></i>`;
  el.innerHTML =
    `<span class="yp-track"><i class="yp-band" style="inset-inline-start:${left}%;width:${width}%"></i>` +
    ok.map(tick).join("") +
    `<i class="yp-mid" style="inset-inline-start:${scale.at(price.mid)}%" title="${t("yp_head")}: ${aed(price.mid)}"></i></span>`;
}

function catCell(c) {
  const title = I18n.categoryTitle(c.category_id, c.category_title);
  const raw = c.color_in_file || "";
  if (!raw || raw === c.category_title || raw === title) return title;
  const localized = I18n.locLabel(raw);
  if (!localized || localized === title) return title;
  if (I18n.isAr() && /[A-Za-z]/.test(localized)) return title;
  return `${title}<span class="raw-color">${localized}</span>`;
}

function renderBookHeader(meta) {
  const n = (meta.n_sales || 0).toLocaleString("en-AE");
  $("book-cite").textContent = t("book_cite", { n, min: meta.date_min, max: meta.date_max });
}

async function loadLedger(opts = {}) {
  const seq = ++state.seq;
  if (!opts.keepPage) syncLimit(state);
  applyRowFit(state);
  const params = new URLSearchParams({
    plate_type: $("book-type").value,
    sort: $("book-sort").value,
    offset: String(state.offset),
    limit: String(state.limit),
  });
  if ($("book-digits").value) params.set("digits", $("book-digits").value);
  if ($("book-q").value.trim()) params.set("q", $("book-q").value.trim());
  if ($("book-auction").value.trim()) params.set("auction", $("book-auction").value.trim());
  if ($("book-year").value.trim()) params.set("year", $("book-year").value.trim());
  if ($("book-category").value.trim()) params.set("category_id", $("book-category").value.trim());
  if ($("book-channel").value) params.set("channel", $("book-channel").value);
  if ($("book-pattern").value) params.set("pattern", $("book-pattern").value);
  const data = await jget("/api/sold?" + params.toString());
  // A newer load started while this one was in flight; its filters win.
  if (seq !== state.seq) return;
  state.total = data.total;
  const tb = document.querySelector("#ledger tbody");
  if (!data.rows.length) {
    tb.innerHTML = `<tr class="empty"><td colspan="8">${t("empty_sales")}</td></tr>`;
  } else {
    // Bar under each price: how that sale compares with the dearest one on this page.
    const pageMax = Math.max(1, ...data.rows.map((r) => Number(r.sale_value) || 0));
    tb.innerHTML = data.rows
      .map((r) => {
        const kind = r.plate_type || $("book-type").value;
        const pct = Math.max(6, Math.round(((Number(r.sale_value) || 0) / pageMax) * 100));
        return `<tr data-n="${r.plate_number}" data-t="${kind}" data-c="${r.category_id}">
        <td>${plateFace({ ...r, plate_type: kind })}</td>
        <td class="col-kind">${I18n.kind(kind)}</td>
        <td>${catCell(r)}</td>
        <td class="paid">${aed(r.sale_value)}<i class="cell-meter" aria-hidden="true"><b style="width:${pct}%"></b></i></td>
        <td>${r.sale_date}</td>
        <td>${r.auction_number ? "#" + r.auction_number : ""}</td>
        <td>${I18n.locLabel(r.auction_type || "")}</td>
        <td>${I18n.locLabel(r.plate_source || t("abu_dhabi"))}</td>
      </tr>`;
      })
      .join("");
    tb.querySelectorAll("tr").forEach((tr) => {
      tr.addEventListener("click", () => {
        document.querySelector('[data-tab="value"]').click();
        valuePlate(tr.dataset.n, tr.dataset.t, tr.dataset.c);
      });
    });
  }
  const from = state.total === 0 ? 0 : state.offset + 1;
  const to = Math.min(state.offset + state.limit, state.total);
  const kind = I18n.kindLo($("book-type").value);
  const cat = $("book-category").value.trim();
  const via = $("book-channel").value;
  const pat = $("book-pattern").value;
  const extra = [
    cat ? t("extra_cat", { n: cat }) : "",
    via ? I18n.channel(via) : "",
    pat ? I18n.pattern(pat) : "",
  ]
    .filter(Boolean)
    .map((bit) => ` · ${bit}`)
    .join("");
  $("page-info").textContent = t("page_of", {
    from,
    to,
    total: state.total.toLocaleString("en-AE"),
  });
  $("sales-count").textContent = state.total
    ? t($("book-type").value === "all" ? "sales_in_file_all" : "sales_in_file", { n: state.total.toLocaleString("en-AE"), kind, extra })
    : t("sales_none", { kind });
  $("prev-page").disabled = state.offset === 0;
  $("next-page").disabled = state.offset + state.limit >= state.total;
  $("ledger").classList.toggle("hide-kind", $("book-type").value !== "all");
  applyRowFit(state);
  if (typeof Assistant !== "undefined" && Assistant.onState) Assistant.onState();
}

function resetAv() {
  avState.offset = 0;
  loadAvailable();
}

async function loadAvailable(opts = {}) {
  const seq = ++avState.seq;
  if (!opts.keepPage) syncLimit(avState);
  applyRowFit(avState);
  const params = new URLSearchParams({
    plate_type: $("av-type").value,
    offset: String(avState.offset),
    limit: String(avState.limit),
  });
  if ($("av-digits").value) params.set("digits", $("av-digits").value);
  if ($("av-category") && $("av-category").value) params.set("category_id", $("av-category").value);
  if ($("av-pattern") && $("av-pattern").value) params.set("pattern", $("av-pattern").value);
  if ($("av-q").value.trim()) params.set("q", $("av-q").value.trim());
  const data = await jget("/api/available?" + params.toString());
  // A newer load started while this one was in flight; its filters win.
  if (seq !== avState.seq) return;
  avState.total = data.total;
  const kind = $("av-type").value;
  const showCat = kind === "private" || kind === "all";
  $("available-table").classList.toggle("hide-cat", !showCat);
  const catWrap = $("av-cat-wrap");
  if (catWrap) catWrap.hidden = !showCat;
  $("available-table").classList.toggle("hide-kind", kind !== "all");
  const tb = document.querySelector("#available-table tbody");
  if (!data.rows.length) {
    tb.innerHTML = `<tr class="empty"><td colspan="6">${t("empty_unsold")}</td></tr>`;
  } else {
    tb.innerHTML = data.rows
      .map((r) => {
        const rowKind = r.plate_type || kind;
        return `<tr data-n="${r.plate_number}" data-t="${rowKind}" data-c="${r.category_id}">
        <td>${plateFace({ ...r, plate_type: rowKind })}</td>
        <td class="col-kind">${I18n.kind(rowKind)}</td>
        <td class="col-cat">${I18n.categoryTitle(r.category_id, r.category_title)}</td>
        <td>${r.n_digits}</td>
        <td>${r.distinction_grade || ""}</td>
        <td class="paid">${r.estimated_price ? aed(r.estimated_price) : t("dash")}</td>
      </tr>`;
      })
      .join("");
    tb.querySelectorAll("tr").forEach((tr) => {
      tr.addEventListener("click", () => {
        document.querySelector('[data-tab="value"]').click();
        valuePlate(tr.dataset.n, tr.dataset.t, tr.dataset.c);
      });
    });
  }
  const from = avState.total === 0 ? 0 : avState.offset + 1;
  const to = Math.min(avState.offset + avState.limit, avState.total);
  const avKind = I18n.kindLo($("av-type").value);
  $("av-page-info").textContent = t("page_of", {
    from,
    to,
    total: avState.total.toLocaleString("en-AE"),
  });
  $("av-count").textContent = avState.total
    ? t($("av-type").value === "all" ? "unsold_in_file_all" : "unsold_in_file", { n: avState.total.toLocaleString("en-AE"), kind: avKind })
    : t("unsold_none", { kind: avKind });
  $("av-prev").disabled = avState.offset === 0;
  $("av-next").disabled = avState.offset + avState.limit >= avState.total;
  applyRowFit(avState);
  if (typeof Assistant !== "undefined" && Assistant.onState) Assistant.onState();
}

function resetPage() {
  state.offset = 0;
  loadLedger();
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const ALL_YEARS = "all";

const marketUi = {
  ov: null,
  tl: null,
  // "all" spans every year as one timeline; a number narrows to that year.
  year: ALL_YEARS,
  month: null,
  eventKey: null,
  events: {},
  series: null,
  hidden: new Set(),
  focus: null,
  loading: false,
  loadSeq: 0,
  channelPick: null,
  patternPick: null,
  kpiOpen: null,
};

function prettyDate(iso) {
  if (!iso) return "";
  const [y, m, d] = String(iso).split("-");
  const month = I18n.monthName(Number(m)) || m;
  return `${Number(d)} ${month} ${y}`;
}

function marketKind() {
  return $("market-type").value;
}

function marketDigits() {
  return $("market-digits").value;
}

function marketCategory() {
  const el = $("market-category");
  const wrap = $("market-cat-wrap");
  if (!el || (wrap && wrap.hidden)) return "";
  return el.value || "";
}

function syncMarketCatWrap() {
  const wrap = $("market-cat-wrap");
  if (!wrap) return;
  const kind = marketKind();
  const show = kind === "private" || kind === "all";
  wrap.hidden = !show;
  if (!show && $("market-category")) $("market-category").value = "";
}

function marketSliceQuery(extra) {
  const extraIn = extra || {};
  const omitYear = extraIn.year === false;
  const rest = { ...extraIn };
  delete rest.year;
  const q = new URLSearchParams({ plate_type: marketKind(), ...rest });
  if (marketDigits()) q.set("digits", marketDigits());
  if (marketCategory()) q.set("category_id", marketCategory());
  if (marketUi.channelPick) q.set("channel", marketUi.channelPick);
  if (marketUi.patternPick) q.set("pattern", marketUi.patternPick);
  if (marketUi.priceMin) q.set("price_min", String(marketUi.priceMin));
  if (marketUi.priceMax) q.set("price_max", String(marketUi.priceMax));
  if (!omitYear) {
    if (extraIn.year != null && extraIn.year !== false) q.set("year", String(extraIn.year));
    else if (marketUi.year && marketUi.year !== ALL_YEARS) q.set("year", String(marketUi.year));
  }
  return q;
}

function applyMarketSlice() {
  syncMarketPickSelects();
  marketUi.hidden = new Set();
  marketUi.eventKey = null;
  marketUi.events = {};
  loadMarket({ force: true, timeline: true });
}

function openBook(opts) {
  const kinds = ["all", "private", "classic", "motorcycle"];
  const kind = kinds.includes(opts.plate_type) ? opts.plate_type : "all";
  $("book-type").value = kind;
  $("book-digits").value = opts.digits != null && opts.digits !== "" ? String(opts.digits) : "";
  $("book-q").value = opts.q || "";
  $("book-auction").value = opts.auction != null && opts.auction !== "" ? String(opts.auction) : "";
  $("book-year").value = opts.year != null && opts.year !== "" ? String(opts.year) : "";
  $("book-channel").value = opts.channel || "";
  $("book-pattern").value = opts.pattern || "";
  $("book-category").value = opts.category_id != null && opts.category_id !== "" ? String(opts.category_id) : "";
  $("book-sort").value = opts.sort || "date";
  state.offset = 0;
  document.querySelector('[data-tab="book"]').click();
}

function kpiCell(label, value, sub, mark, attrs, opt) {
  const clickable = Boolean(attrs);
  const click = clickable ? " is-click" : "";
  const go = opt && opt.go ? String(opt.go) : "";
  const goEsc = go.replace(/&/g, "&amp;").replace(/"/g, "&quot;");
  const a11y = clickable ? ` role="button" tabindex="0"${goEsc ? ` aria-label="${goEsc}"` : ""}` : "";
  const more = clickable ? `<span class="kpi-more" aria-hidden="true"></span>` : "";
  const ico =
    mark && typeof Marks !== "undefined"
      ? `<span class="mark mark-sm mark-${mark}" aria-hidden="true">${Marks.svg(mark)}</span>`
      : "";
  if (!opt || !opt.tone) {
    return `<div class="kpi${click}" ${attrs || ""}${a11y}>
      <div class="kpi-head">${ico}<p class="kpi-label">${label}</p></div>
      <p class="kpi-value">${value}</p>
      ${sub ? `<p class="kpi-sub">${sub}</p>` : ""}
      ${more}
    </div>`;
  }
  const titleSrc = go || opt.title || "";
  const title = titleSrc ? ` title="${String(titleSrc).replace(/&/g, "&amp;").replace(/"/g, "&quot;")}"` : "";
  const glyph = mark && typeof Marks !== "undefined" ? Marks.svg(mark, "kpi-ico") : "";
  const foot = opt.footHtml
    ? `<p class="kpi-foot">${opt.footHtml}</p>`
    : opt.foot
      ? `<p class="kpi-foot"><span>${opt.foot}</span>${trendGlyph(opt.dir)}</p>`
      : "";
  return `<div class="kpi has-tone${click}${opt.spark ? " has-spark" : ""}" data-tone="${opt.tone}"${title} ${attrs || ""}${a11y}>
    ${glyph}
    <p class="kpi-value">${value}</p>
    <p class="kpi-label">${label}</p>
    ${sub ? `<div class="kpi-sub">${sub}</div>` : ""}
    ${opt.spark ? `<div class="kpi-spark" aria-hidden="true">${opt.spark}</div>` : ""}
    ${foot}
    ${more}
  </div>`;
}

function bindKpiStrip(strip, goFn) {
  if (!strip || strip.dataset.kpiBound) return;
  strip.dataset.kpiBound = "1";
  const go = (card) => {
    if (!card || !strip.contains(card) || typeof goFn !== "function") return;
    goFn(card.dataset.kpi);
  };
  strip.addEventListener("click", (e) => {
    const card = e.target.closest("[data-kpi]");
    if (!card) return;
    go(card);
  });
  strip.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    const card = e.target.closest("[data-kpi]");
    if (!card) return;
    e.preventDefault();
    go(card);
  });
}

function revealChart(id) {
  const el = $(id);
  if (el) el.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

// Matches the footer band: rising, falling, or a flat rule when there is no change to show.
function trendGlyph(dir) {
  const d = dir === "up" ? "M1 12L7 5l4 4 7-8" : dir === "down" ? "M1 1l6 7 4-4 7 8" : "M1 7h17";
  const tip = dir === "up" ? '<path d="M18 1h-5M18 1v5"/>' : dir === "down" ? '<path d="M18 12h-5M18 12V7"/>' : "";
  return `<svg class="kpi-trend" viewBox="0 0 19 13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/>${tip}</svg>`;
}

function yoyBits(ov, key) {
  const y = ov && ov.yoy;
  const pct = y && y[key];
  if (pct == null || !Number.isFinite(Number(pct))) return null;
  const n = Math.round(Number(pct));
  const sign = n > 0 ? "+" : "";
  const month = I18n.monthName(y.through_month);
  return {
    foot: `<bdi>${sign}${n}%</bdi>`,
    dir: n > 0 ? "up" : n < 0 ? "down" : "flat",
    note: t("yoy_vs", { vs: y.vs_year, month }),
    title: t("dash_yoy", { year: y.year, vs: y.vs_year, month }),
  };
}

function marketSliceLabel() {
  const bits = [I18n.kind(marketKind())];
  if (marketUi.year && marketUi.year !== ALL_YEARS) bits.push(String(marketUi.year));
  if (marketDigits()) bits.push(I18n.digitsLabel(marketDigits()));
  if (marketUi.channelPick) bits.push(I18n.channel(marketUi.channelPick));
  if (marketUi.patternPick) bits.push(I18n.pattern(marketUi.patternPick));
  if (marketCategory()) bits.push(I18n.categoryTitle(marketCategory()));
  return bits.filter(Boolean).join(" · ");
}

function marketSliced() {
  return marketKind() !== "all" || Boolean(marketDigits()) || Boolean(marketCategory()) || Boolean(marketUi.channelPick) || Boolean(marketUi.patternPick) || Boolean(marketUi.priceMin) || Boolean(marketUi.priceMax);
}

function clearMarketSlice() {
  $("market-type").value = "all";
  $("market-digits").value = "";
  if ($("market-pattern")) $("market-pattern").value = "";
  if ($("market-channel")) $("market-channel").value = "";
  if ($("market-category")) $("market-category").value = "";
  if ($("market-price-min")) $("market-price-min").value = "";
  if ($("market-price-max")) $("market-price-max").value = "";
  marketUi.priceMin = null;
  marketUi.priceMax = null;
  clearMarketPicks();
  marketUi.year = ALL_YEARS;
  marketUi.month = null;
  marketUi.eventKey = null;
  marketUi.events = {};
  marketUi.hidden = new Set();
  syncMarketCatWrap();
  syncGroupOptions();
  loadMarket({ force: true, timeline: true });
}

function marketBookOpts() {
  const kind = marketKind();
  return {
    plate_type: kind === "all" ? "" : kind,
    digits: marketDigits() || null,
    year: marketUi.year && marketUi.year !== ALL_YEARS ? marketUi.year : null,
    channel: marketUi.channelPick || "",
    pattern: marketUi.patternPick || "",
    category_id: marketCategory() || "",
  };
}

function marketKpiGo(key) {
  const rec = (marketUi.ov || {}).record;
  if (key === "sales") {
    openBook({ ...marketBookOpts(), sort: "date" });
    return;
  }
  if (key === "money") {
    openBook({ ...marketBookOpts(), sort: "price" });
    return;
  }
  if (key === "mean" || key === "typical") {
    openBook({ ...marketBookOpts(), sort: "price" });
    return;
  }
  if (key === "record" && rec) {
    document.querySelector('[data-tab="value"]').click();
    valuePlate(rec.plate_number, rec.plate_type, rec.category_id);
    return;
  }
  if (key === "unsold") {
    searchUnsold({ plate_type: $("market-type").value, digits: $("market-digits").value || null });
  }
}

/** Every month on record as small bars, the latest one solid: the shape of the book at a glance. */
function kpiMonths(key) {
  const years = (marketUi.tl && marketUi.tl.years) || [];
  const vals = [];
  years.forEach((y) => (y.months || []).forEach((m) => vals.push(Number(m[key]) || 0)));
  while (vals.length && !vals[vals.length - 1]) vals.pop(); // no empty tail after the last auction
  if (vals.length < 4) return "";
  const max = Math.max(...vals) || 1;
  const w = 4;
  const bars = vals
    .map((v, i) => {
      const h = v ? Math.max(1.5, (v / max) * 34) : 0;
      return h ? `<rect class="${i === vals.length - 1 ? "is-last" : ""}" x="${i * w}" y="${(36 - h).toFixed(2)}" width="${w - 1.2}" height="${h.toFixed(2)}" rx="0.8"/>` : "";
    })
    .join("");
  return `<svg viewBox="0 0 ${vals.length * w} 36" preserveAspectRatio="none">${bars}</svg>`;
}

/** The unsold stock as one bar split by length, in the month chart's digits colours, the biggest part named. */
function kpiStock(byDigits) {
  const esc = (v) => String(v).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const parts = Object.entries(byDigits || {})
    .map(([d, n]) => ({ d: Number(d), n: Number(n) || 0 }))
    .filter((p) => p.n > 0)
    .sort((a, b) => a.d - b.d);
  const total = parts.reduce((s, p) => s + p.n, 0);
  if (!total || parts.length < 2) return "";
  const big = parts.reduce((m, p) => (p.n > m.n ? p : m), parts[0]);
  const seg = parts
    .map((p) => `<i class="d${Math.min(Math.max(p.d, 1), 5)}" style="flex-grow:${p.n}" title="${esc(I18n.digitsLabel(p.d))}: ${p.n.toLocaleString("en-AE")}"></i>`)
    .join("");
  return `<span class="kpi-stack">${seg}</span><span class="kpi-stack-note"><b>${Math.round((big.n / total) * 100)}%</b> ${esc(I18n.digitsLabel(big.d))}</span>`;
}

/** "+12%  vs 2025, through Jul": the change against the same months last year, arrow coloured, words in ink. */
function kpiYoy(ov, key, fallback) {
  const y = yoyBits(ov, key);
  if (!y || y.dir === "flat") return { foot: fallback };
  return {
    footHtml: `<span class="kpi-yoy is-${y.dir}">${trendGlyph(y.dir)}${y.foot}</span><span class="kpi-yoy-note">${y.note}</span>`,
    title: y.title,
  };
}

function renderKpis(ov) {
  const clearBtn = $("market-clear");
  if (clearBtn) clearBtn.hidden = !marketSliced();
  const rec = ov.record;
  const slice = marketSliceLabel();
  const recPlate = rec
    ? `<span class="kpi-plate">${plateFace({ plate_number: rec.plate_number, plate_type: rec.plate_type, category_id: rec.category_id }, "nano")}</span>`
    : "";
  $("market-kpis").innerHTML = [
    kpiCell(
      t("kpi_n_sales"),
      (ov.n_sales || 0).toLocaleString("en-AE"),
      "",
      "sales",
      'data-kpi="sales"',
      { tone: "sales", ...kpiYoy(ov, "n_pct", slice), spark: kpiMonths("n_sales"), go: t("kpi_go_sales") }
    ),
    kpiCell(
      t("kpi_aed_sales"),
      aed(ov.total),
      "",
      "money",
      'data-kpi="money"',
      { tone: "money", ...kpiYoy(ov, "total_pct", t("kpi_in_view")), spark: kpiMonths("total"), go: t("kpi_go_total") }
    ),
    kpiCell(
      t("kpi_record"),
      rec ? aed(rec.sale_value) : t("dash"),
      rec ? `<span class="kpi-rec">${recPlate}<span>${I18n.categoryTitle(rec.category_id, rec.category_title)}</span></span>` : "",
      "estimate",
      rec ? `data-kpi="record"` : "",
      { tone: "record", foot: rec ? prettyDate(rec.sale_date) : t("dash"), go: rec ? t("kpi_go_record") : "" }
    ),
    kpiCell(t("kpi_unsold"), (ov.n_unsold || 0).toLocaleString("en-AE"), "", "unsold", 'data-kpi="unsold"', { tone: "unsold", foot: t("kpi_unsold_foot"), spark: kpiStock(ov.unsold_by_digits), go: t("kpi_go_unsold") }),
  ].join("");
  renderTopSales(ov);
  loadCombos();
}

const comboUi = { rows: null, group: "", seq: 0 };

async function loadCombos() {
  if (!comboUi.rows) {
    const seq = ++comboUi.seq;
    try {
      const data = await jget("/api/market/combinations");
      if (seq !== comboUi.seq) return;
      comboUi.rows = data.rows || [];
    } catch (e) {
      comboUi.rows = [];
    }
  }
  renderCombos();
}

function comboGroupLabel(g) {
  const key = {
    looks_like: "combos_group_looks_like",
    Visual: "combos_group_looks_like",
    UAE: "combos_group_uae",
    Religious: "combos_group_religious",
    Love: "combos_group_love",
    Chinese: "combos_group_chinese",
    Japanese: "combos_group_japanese",
    Korean: "combos_group_korean",
    Thai: "combos_group_thai",
    Abjad: "combos_group_abjad",
  }[g];
  return key ? t(key) : g;
}

function renderCombos() {
  const list = $("combos-list");
  const chips = $("combos-chips");
  const stat = $("combos-stat");
  if (!list || !comboUi.rows) return;
  const digits = marketDigits();
  const pool = comboUi.rows.filter((row) => !digits || String(row.plate).length === Number(digits));
  const groups = [];
  pool.forEach((row) => {
    if (row.group && !groups.includes(row.group)) groups.push(row.group);
  });
  if (comboUi.group && comboUi.group !== "__sold" && !groups.includes(comboUi.group)) comboUi.group = "";
  const soldN = pool.filter((row) => row.sale).length;
  const chip = (id, label, n) =>
    `<button type="button" class="combos-chip${comboUi.group === id ? " is-on" : ""}" data-combo-group="${escAttr(id)}" role="tab" aria-selected="${comboUi.group === id}">${label}<i>${n}</i></button>`;
  if (chips) {
    chips.innerHTML = [
      chip("", t("combos_all"), pool.length),
      chip("__sold", t("combos_sold"), soldN),
      ...groups.map((g) => chip(g, comboGroupLabel(g), pool.filter((row) => row.group === g).length)),
    ].join("");
  }
  if (stat) stat.textContent = t("combos_sold_of", { sold: soldN.toLocaleString("en-AE"), n: pool.length.toLocaleString("en-AE") });
  const rows = pool
    .filter((row) => !comboUi.group || (comboUi.group === "__sold" ? row.sale : row.group === comboUi.group))
    .sort((a, b) => (Number(b.sale && b.sale.sale_value) || 0) - (Number(a.sale && a.sale.sale_value) || 0));
  if (!rows.length) {
    list.innerHTML = `<p class="table-hint">${t("books_words_empty")}</p>`;
    return;
  }
  const max = Math.max(1, ...rows.map((row) => Number(row.sale && row.sale.sale_value) || 0));
  list.innerHTML = rows
    .map((row) => {
      const value = Number(row.sale && row.sale.sale_value) || 0;
      const pct = value ? Math.max(6, Math.round((value / max) * 100)) : 0;
      const price = value
        ? `<strong>${aed(value)}</strong><i class="combo-meter" aria-hidden="true"><b style="width:${pct}%"></b></i>`
        : `<em>${t("books_words_missing")}</em>`;
      return `<div class="combo-item${value ? " is-sold" : ""}">
        <span class="combo-tag" dir="ltr">${row.plate}</span>
        <span class="combo-copy"><b>${row.word}</b><small>${comboGroupLabel(row.group || "")}</small></span>
        <span class="combo-price">${price}</span>
      </div>`;
    })
    .join("");
}

function renderTopSales(ov) {
  const box = $("top-sales-list");
  if (!box) return;
  const rows = ov.top || [];
  if (!rows.length) {
    box.innerHTML = `<p class="table-hint">${t("empty_sales")}</p>`;
    return;
  }
  const max = Math.max(1, ...rows.map((r) => Number(r.sale_value) || 0));
  box.innerHTML = rows
    .map((r, i) => {
      const pct = Math.max(8, Math.round(((Number(r.sale_value) || 0) / max) * 100));
      // One series, one colour: the bar length carries the size, so every meter is the same emerald.
      return `<button type="button" class="top-row" data-n="${r.plate_number}" data-t="${r.plate_type}" data-c="${r.category_id}">
        <span>${plateFace(r, "nano")}</span>
        <span>${prettyDate(r.sale_date)}</span>
        <strong>${aed(r.sale_value)}<i class="top-meter" aria-hidden="true"><b style="width:${pct}%"></b></i></strong>
      </button>`;
    })
    .join("");
}

function renderDigitCliff(ov) {
  const picked = marketDigits();
  const rows = (ov.by_digits || []).map((d, i) => {
    const id = String(d.n_digits);
    return {
      label: I18n.digitsLabel(d.n_digits),
      value: saleAvg(d),
      n: d.n,
      low: d.low,
      high: d.high,
      digits: d.n_digits,
      weak: d.n < 25,
      color: Charts.seriesColor("digits", d.n_digits),
      on: picked === id,
      off: Boolean(picked) && picked !== id,
    };
  });
  Charts.digitPlates($("chart-digits"), rows.map((row) => ({ ...row, mean: row.value, median: row.value })), {
    on: picked,
    money: aed,
    digitsLabel: (n) => I18n.digitsLabel(n),
    sales: t("sales_word"),
    range: (row) => `${t("digit_high", { price: aed(row.high) })}<br>${t("digit_low", { price: aed(row.low) })}`,
    face: (row) => maskPlate("X".repeat(Math.max(1, Number(row.digits) || 1))),
    onClick: (digits) => {
      const next = String(digits);
      $("market-digits").value = marketDigits() === next ? "" : next;
      $("market-digits").dispatchEvent(new Event("change"));
    },
  });
}

function clearMarketPicks() {
  marketUi.channelPick = null;
  marketUi.patternPick = null;
  syncMarketPickSelects();
}

// Chart clicks, the dropdowns, and Plate AI all set the same two picks. Show them in the dropdowns.
function syncMarketPickSelects() {
  const pat = $("market-pattern");
  const ch = $("market-channel");
  if (pat) pat.value = marketUi.patternPick || "";
  if (ch) ch.value = marketUi.channelPick || "";
}

function metricValue() {
  return $("usage-metric") && $("usage-metric").value === "n" ? "n" : "aed";
}

function setMetric(metric) {
  if ($("usage-metric")) $("usage-metric").value = metric === "n" ? "n" : "value";
}

function renderChannel(ov) {
  const ch = ov.channel || {};
  const live = ch.live || { n: 0, mean: 0 };
  const elec = ch.electronic || { n: 0, mean: 0 };
  const picked = marketUi.channelPick || "";
  // With a pick active, keep the rows even at zero so the pick can be clicked off.
  if (!live.n && !elec.n && !picked) {
    Charts.empty($("chart-channel"));
    return;
  }
  Charts.channelFields($("chart-channel"), live, elec, {
    on: picked,
    live: t("channel_live"),
    electronic: t("channel_electronic"),
    sales: t("sales_word"),
    money: aed,
    hint: t("chart_hold"),
    onClick: onChannelClick,
  });
}

function onChannelClick(id) {
  marketUi.channelPick = marketUi.channelPick === id ? null : id;
  applyMarketSlice();
}

function renderPatterns(ov) {
  const picked = marketUi.patternPick || "";
  const rows = (ov.patterns || []).map((p) => ({
    id: p.id,
    label: I18n.pattern(p.id) || I18n.locLabel(p.label),
    lift: p.lift,
    n: p.n,
  }));
  if (picked && !rows.some((r) => r.id === picked)) {
    rows.push({ id: picked, label: I18n.pattern(picked), lift: 0, n: 0 });
  }
  Charts.patternPlates($("chart-patterns"), rows, {
    on: picked,
    money: aedSigned,
    sales: t("sales_word"),
    hint: t("pattern_lead"),
    face: (row) => maskPlate(PATTERN_MASK[row.id] || "X"),
    onClick: onPatternClick,
  });
}

function onPatternClick(id) {
  marketUi.patternPick = marketUi.patternPick === id ? null : id;
  applyMarketSlice();
}

function setMarketKind(kind) {
  $("market-type").value = kind;
  $("market-type").dispatchEvent(new Event("change"));
}

function renderKinds(ov) {
  const rows = (ov.kinds || []).map((k, i) => ({
    id: k.id,
    label: I18n.kind(k.id) || I18n.locLabel(k.label),
    n: k.n,
    total: k.total,
    mean: saleAvg(k),
    median: saleAvg(k),
    color: Charts.seriesColor("kind", k.id),
  }));
  Charts.pie($("chart-kinds"), rows, {
    slice: "total",
    active: marketKind() === "all" ? "all" : marketKind(),
    onClick: (row) => setMarketKind(marketKind() === row.id ? "all" : row.id),
    onCenter: () => setMarketKind("all"),
  });
}

function syncGroupOptions() {
  const cat = $("usage-group") && $("usage-group").querySelector('option[value="category"]');
  if (!cat) return;
  const kind = marketKind();
  cat.disabled = kind === "classic" || kind === "motorcycle";
  if (cat.disabled && $("usage-group").value === "category") $("usage-group").value = "digits";
}

function locSeries(data) {
  if (!data) return data;
  return {
    ...data,
    keys: (data.keys || []).map((k) => ({ ...k, label: I18n.locLabel(k.label) })),
    points: (data.points || []).map((p) => ({ ...p, label: I18n.locMonthLabel(p.label) })),
  };
}

function fillChartFilters() {
  const yearSel = $("usage-year");
  const monthSel = $("usage-month");
  if (!yearSel || !monthSel) return;
  const years = (marketUi.tl && marketUi.tl.years) || [];
  yearSel.innerHTML =
    `<option value="${ALL_YEARS}">${t("all_years")}</option>` +
    years.map((y) => `<option value="${y.year}">${y.year}</option>`).join("");
  yearSel.value = String(marketUi.year);
  const y = years.find((row) => row.year === marketUi.year);
  const months = (y && y.months ? y.months : []).filter((m) => m.has_sales);
  monthSel.innerHTML = `<option value="">${t("all_months")}</option>${months
    .map((m) => `<option value="${m.month}">${I18n.monthName(m.month)}</option>`)
    .join("")}`;
  monthSel.value = marketUi.month ? String(marketUi.month) : "";
  // Months only make sense once a single year is picked.
  monthSel.disabled = marketUi.year === ALL_YEARS;
}

// The same colour the chart gives this series: by what it is (digits, kind, channel), else its slot.
function colorForKey(id) {
  const keys = ((marketUi.series && marketUi.series.keys) || []).filter((k) => String(k.id) !== "other");
  return Charts.seriesColor(marketUi.seriesGroup, id, keys.findIndex((k) => k.id === id));
}

function renderLegend(data) {
  const box = $("usage-legend");
  if (!box) return;
  box.innerHTML = (data.keys || [])
    .map((k) => {
      const off = marketUi.hidden.has(k.id) ? " is-off" : "";
      return `<button type="button" class="legend-item${off}" data-id="${k.id}">
        <span class="swatch" style="background:${colorForKey(k.id)}"></span>
        ${I18n.locLabel(k.label)}
      </button>`;
    })
    .join("");
  box.querySelectorAll(".legend-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.id;
      if (marketUi.hidden.has(id)) marketUi.hidden.delete(id);
      else marketUi.hidden.add(id);
      renderUsageChart();
      renderLegend(marketUi.series || { keys: [] });
    });
    btn.addEventListener("mouseenter", () => {
      marketUi.focus = btn.dataset.id;
      renderUsageChart();
    });
    btn.addEventListener("mouseleave", () => {
      marketUi.focus = null;
      renderUsageChart();
    });
  });
}

function renderUsageChart() {
  const s = marketUi.series;
  const mount = $("chart-usage");
  if (!s || !mount) return;
  Charts.stackedCols(mount, locSeries(s), {
    metric: $("usage-metric").value,
    group: marketUi.seriesGroup,
    hidden: marketUi.hidden,
    focus: marketUi.focus,
    onPointClick: (pt) => {
      if (s.grain !== "month" || !pt || !pt.month) return;
      // Works from either span: a bar always carries its own year.
      marketUi.year = pt.year;
      marketUi.month = pt.month;
      marketUi.eventKey = null;
      renderTimeline();
      loadSeries();
    },
  });
}

function chartDrilled() {
  return marketUi.year !== ALL_YEARS || Boolean(marketUi.month) || marketUi.hidden.size > 0;
}

function resetChartView() {
  marketUi.year = ALL_YEARS;
  marketUi.month = null;
  marketUi.eventKey = null;
  marketUi.events = {};
  marketUi.hidden = new Set();
  marketUi.focus = null;
  const nights = $("auction-nights");
  if (nights) nights.hidden = true;
  loadMarket({ force: true, timeline: false });
}

function renderUsage() {
  const s = marketUi.series;
  const y = marketUi.year;
  const m = marketUi.month;
  const reset = $("usage-reset");
  if (reset) reset.hidden = !chartDrilled();
  const group = t("group_" + $("usage-group").value);
  const countMode = $("usage-metric").value === "n";
  fillChartFilters();
  renderYearStats();
  if (m) {
    $("usage-title").textContent = t("usage_title_month", { month: I18n.monthName(m), year: y });
    $("usage-sub").textContent = countMode ? t("usage_day_n", { group }) : t("usage_day_aed", { group });
  } else if (y === ALL_YEARS) {
    $("usage-title").textContent = t("usage_all_months");
    $("usage-sub").textContent = countMode ? t("usage_all_n", { group }) : t("usage_all_aed", { group });
  } else {
    $("usage-title").textContent = String(y);
    $("usage-sub").textContent = countMode ? t("usage_year_n", { year: y, group }) : t("usage_year_aed", { year: y, group });
  }
  const nights = $("auction-nights");
  const lead = $("timeline-lead");
  if (nights) nights.hidden = !m;
  if (lead) {
    lead.textContent = m ? t("timeline_lead", { month: I18n.monthName(m), year: y }) : "";
  }
  if (s && marketUi.hidden.size) {
    const shown = (s.keys || []).filter((k) => !marketUi.hidden.has(k.id)).map((k) => I18n.locLabel(k.label));
    if (shown.length === 1) {
      $("usage-sub").textContent += t("usage_showing", { name: shown[0] });
    }
  }
  renderUsageChart();
  renderLegend(s || { keys: [] });
  const other = $("usage-other");
  if (other) {
    const grouped = $("usage-group") && $("usage-group").value === "category";
    const folded = grouped && s && (s.keys || []).some((k) => k.id === "other");
    other.hidden = !folded;
    other.textContent = folded ? t("usage_other") : "";
  }
}

async function loadSeries() {
  if (!marketUi.year) return;
  const q = marketSliceQuery({
    year: String(marketUi.year),
    group_by: $("usage-group").value,
  });
  if (marketUi.year === ALL_YEARS) marketUi.month = null;
  if (marketUi.month) q.set("month", String(marketUi.month));
  const seq = marketUi.loadSeq;
  const group = $("usage-group").value;
  const series = await jget("/api/market/series?" + q.toString());
  // A newer kind / digits / channel / pattern load started meanwhile: drop this one.
  if (seq !== marketUi.loadSeq) return;
  // Eight named series at most; the smallest of the rest join "Other" (never a ninth colour).
  marketUi.series = Charts.foldSeries(series);
  marketUi.seriesGroup = group;
  renderUsage();
}

function selectYear(year) {
  marketUi.year = year === ALL_YEARS ? ALL_YEARS : Number(year);
  marketUi.month = null;
  marketUi.eventKey = null;
  marketUi.hidden = new Set();
  loadMarket({ force: true, timeline: false });
}


function yearBlock() {
  return (marketUi.tl && marketUi.tl.years ? marketUi.tl.years : []).find((y) => y.year === marketUi.year);
}

function monthBlock() {
  const y = yearBlock();
  if (!y) return null;
  return (y.months || []).find((m) => m.month === marketUi.month);
}

function allYearsStats() {
  const years = (marketUi.tl && marketUi.tl.years) || [];
  if (!years.length) return null;
  return {
    n_auctions: years.reduce((s, y) => s + (y.n_auctions || 0), 0),
    n_sales: years.reduce((s, y) => s + (y.n_sales || 0), 0),
    total: years.reduce((s, y) => s + (y.total || 0), 0),
  };
}

function renderYearStats() {
  const box = $("usage-stats");
  if (!box) return;
  const src = marketUi.year === ALL_YEARS ? allYearsStats() : monthBlock() || yearBlock();
  if (!src) {
    box.textContent = "";
    return;
  }
  const bits = [
    I18n.auctionCount(src.n_auctions),
    t("n_sales", { n: src.n_sales.toLocaleString("en-AE") }),
    t("aed_total", { money: aed(src.total) }),
  ];
  // A mean across every year is a blend of different markets, so skip it there.
  if (src.mean || src.median) bits.push(t("typical_money", { money: aed(saleAvg(src)) }));
  box.textContent = bits.join(" · ");
}

function renderTimeline() {
  const root = $("timeline");
  const years = (marketUi.tl && marketUi.tl.years) || [];
  if (!years.length) {
    root.innerHTML = "";
    const nights = $("auction-nights");
    if (nights) nights.hidden = true;
    renderYearStats();
    return;
  }
  fillChartFilters();
  renderYearStats();

  const m = monthBlock();
  let eventsHtml = "";
  if (m && m.auctions && m.auctions.length) {
    eventsHtml = `<div class="event-list">${m.auctions
      .map((a) => {
        const key = `${marketUi.year}-${a.auction_number}`;
        const open = marketUi.eventKey === key;
        const num = a.auction_number ? `#${a.auction_number}` : t("no_number");
        const via = t("live_elec_split", { live: a.live || 0, elec: a.electronic || 0 });
        return `<div class="event-row${open ? " is-on" : ""}" data-auction="${a.auction_number}">
          <button type="button" class="event-main">
            <span>${num}</span>
            <span>${prettyDate(a.date)}</span>
            <span>${t("n_sales", { n: a.n.toLocaleString("en-AE") })}</span>
            <span>${t("typical_money", { money: aed(saleAvg(a)) })}</span>
            <span>${via}</span>
          </button>
          ${open ? `<div class="event-drawer" data-drawer="${key}"></div>` : ""}
        </div>`;
      })
      .join("")}</div>`;
  } else if (marketUi.month) {
    eventsHtml = `<p class="chart-empty">${t("empty_month")}</p>`;
  }

  root.innerHTML = eventsHtml;
  root.querySelectorAll(".event-row").forEach((row) => {
    const btn = row.querySelector(".event-main");
    btn.addEventListener("click", () => {
      const auction = Number(row.dataset.auction);
      const key = `${marketUi.year}-${auction}`;
      marketUi.eventKey = marketUi.eventKey === key ? null : key;
      renderTimeline();
      if (marketUi.eventKey) fillEventDrawer(marketUi.year, auction);
    });
  });
}

async function fillEventDrawer(year, auction) {
  const key = `${year}-${auction}`;
  const drawer = document.querySelector(`[data-drawer="${key}"]`);
  if (!drawer) return;
  drawer.innerHTML = `<p class="event-hint">${t("loading_high")}</p>`;
  try {
    if (!marketUi.events[key]) {
      const params = marketSliceQuery({
        year: String(year),
        auction: String(auction),
      });
      marketUi.events[key] = await jget("/api/market/auction?" + params.toString());
    }
    const ev = marketUi.events[key];
    const cards = (ev.top || [])
      .map((c) => saleCard(c, prettyDate(c.sale_date), t("field_date")))
      .join("");
    drawer.innerHTML = `<div class="event-drawer-head">
        <p class="event-hint">${t("highest_night")}</p>
        <button type="button" class="open-book">${t("open_past")}</button>
      </div>
      <div class="sale-grid">${cards}</div>`;
    bindSaleCards(drawer);
    drawer.querySelector(".open-book").addEventListener("click", () => {
      const kind = marketKind();
      openBook({
        plate_type: kind,
        year,
        auction,
      });
    });
  } catch (err) {
    drawer.innerHTML = `<p class="event-hint">${err.message || t("err_auction")}</p>`;
  }
}

function renderOverview(ov) {
  syncMarketPickSelects();
  renderKpis(ov);
  renderDigitCliff(ov);
  renderChannel(ov);
  renderKinds(ov);
  renderPatterns(ov);
}

async function loadMarket(opts = {}) {
  const force = Boolean(opts.force);
  const refreshTl = opts.timeline !== false && (force || !marketUi.tl);
  if (!force && marketUi.ov && marketUi.tl) {
    renderOverview(marketUi.ov);
    renderTimeline();
    return;
  }
  const seq = ++marketUi.loadSeq;
  marketUi.loading = true;
  try {
    const q = marketSliceQuery();
    const jobs = [jget("/api/market/overview?" + q.toString())];
    if (refreshTl) {
      jobs.push(jget("/api/market/timeline?" + marketSliceQuery({ year: false }).toString()));
    } else {
      jobs.push(Promise.resolve(marketUi.tl));
    }
    const [ov, tl] = await Promise.all(jobs);
    if (seq !== marketUi.loadSeq) return;
    marketUi.ov = ov;
    if (tl) {
      marketUi.tl = tl;
      const years = tl.years || [];
      if (marketUi.year !== ALL_YEARS && !years.some((y) => y.year === marketUi.year)) {
        marketUi.year = ALL_YEARS;
        marketUi.month = null;
        marketUi.eventKey = null;
      }
    }
    renderOverview(ov);
    renderTimeline();
    syncGroupOptions();
    await loadSeries();
    if (typeof Assistant !== "undefined" && Assistant.onState) Assistant.onState();
  } catch (err) {
    if (seq !== marketUi.loadSeq) return;
    $("market-kpis").innerHTML = `<p class="honest">${err.message || t("err_market")}</p>`;
  } finally {
    if (seq === marketUi.loadSeq) marketUi.loading = false;
  }
}

function shortSaleDate(iso) {
  const parts = String(iso || "").split("-");
  if (parts.length < 3) return String(iso || "");
  const y = parts[0];
  const m = Number(parts[1]);
  const d = Number(parts[2]);
  return I18n.get() === "ar"
    ? `${d} ${I18n.monthName(m)} ${y}`
    : `${I18n.monthName(m)} ${d}, ${y}`;
}

async function loadRecentSales() {
  const box = $("value-recent");
  const wrap = $("value-recent-cards");
  if (!box || !wrap) return;
  if (lastEstimate) {
    box.hidden = true;
    return;
  }
  try {
    // Two rows of four: the latest eight sales fill the page under the plate instead of empty paper.
    const data = await jget("/api/sold?sort=date&limit=8&mix=false");
    const rows = data.rows || [];
    if (!rows.length) {
      box.hidden = true;
      return;
    }
    wrap.innerHTML = rows
      .map(
        (r) => `<button type="button" class="recent-card" data-recent-n="${r.plate_number}" data-recent-kind="${r.plate_type}" data-recent-cat="${r.category_id}">
          ${plateFace({ plate_number: r.plate_number, category_id: r.category_id, plate_type: r.plate_type }, "nano")}
          <span class="recent-price">${aed(r.sale_value)}</span>
          <span class="recent-date">${shortSaleDate(r.sale_date)}</span>
        </button>`
      )
      .join("");
    box.hidden = false;
  } catch (e) {
    box.hidden = true;
  }
}

function renderFooter(meta) {
  $("meta-range").textContent = t("range_to", { low: meta.date_min, high: meta.date_max });
  $("meta-count").textContent = t("footer_count", {
    unsold: (meta.n_unsold || 0).toLocaleString("en-AE"),
    sold: meta.n_sales.toLocaleString("en-AE"),
  });
  renderBasedOn(meta);
}

function bindLang() {
  document.querySelectorAll("[data-set-lang]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.getAttribute("data-set-lang") === I18n.get()) return;
      I18n.set(btn.getAttribute("data-set-lang"));
      refreshLang();
    });
  });
}

const THEME_KEY = "plate-market-theme";

function marketNightOn() {
  try {
    return localStorage.getItem(THEME_KEY) === "night";
  } catch (e) {
    return false;
  }
}

function applyTheme() {
  const night = marketNightOn();
  const panel = $("panel-market");
  if (panel) panel.classList.toggle("is-night", night);
  document.documentElement.classList.toggle("market-night", night);
  document.body.classList.toggle("market-night", night);
  document.querySelectorAll(".theme-seg").forEach((btn) => {
    btn.classList.toggle("is-on", btn.getAttribute("data-theme") === (night ? "night" : "paper"));
  });
}

function bindTheme() {
  document.querySelectorAll(".theme-seg").forEach((btn) => {
    btn.addEventListener("click", () => {
      try {
        localStorage.setItem(THEME_KEY, btn.getAttribute("data-theme") === "night" ? "night" : "paper");
      } catch (e) {
        /* ignore */
      }
      applyTheme();
      if ($("panel-market") && $("panel-market").classList.contains("is-on") && marketUi.ov) {
        renderOverview(marketUi.ov);
        renderUsage();
        renderTimeline();
      }
      if (typeof PatternPlan !== "undefined" && PatternPlan.refresh) PatternPlan.refresh({ theme: true });
      if (odeskUi.data) renderOdesk(odeskUi.data);
      redrawBooks();
    });
  });
  applyTheme();
}

function refreshLang() {
  setAppTitle(document.querySelector(".tab.is-on"));
  if (lastMeta) {
    fillCategories(lastMeta.categories);
    renderBookHeader(lastMeta);
    renderFooter(lastMeta);
  }
  if (lastEstimate) renderResult(lastEstimate);
  if ($("panel-available") && $("panel-available").classList.contains("is-on")) loadAvailable();
  if ($("panel-book") && $("panel-book").classList.contains("is-on")) loadLedger();
  if (marketUi.ov) {
    renderOverview(marketUi.ov);
    if ($("panel-market") && $("panel-market").classList.contains("is-on")) {
      renderUsage();
      renderTimeline();
      if (marketUi.eventKey) {
        const parts = String(marketUi.eventKey).split("-");
        fillEventDrawer(Number(parts[0]), Number(parts[1]));
      }
    }
  }
  if (typeof PatternPlan !== "undefined" && PatternPlan.refresh) PatternPlan.refresh();
  if (typeof Mulkiya !== "undefined" && Mulkiya.refresh) Mulkiya.refresh();
  if (!lastEstimate) loadRecentSales();
  if ($("panel-compare") && $("panel-compare").classList.contains("is-on")) {
    fillComparePick("a");
    fillComparePick("b");
    if (compareUi.data) renderCompare(compareUi.data);
  }
  if (prefsPanelOpen()) fillPrefsPanel();
  else renderPrefsSaved();
  refreshBooksLang();
  if (odeskUi.data) renderOdesk(odeskUi.data);
  applyTheme();
}

/* Ownership books: the three ADTR extracts, read only. No amounts in those files. */
const booksUi = { seeded: false, offset: 0, limit: 10, total: 0, open: null, activity: null, facets: null, rows: null, lineYear: null, lineMonth: null, lineSeq: 0, storySeq: 0, seq: 0, story: null, checks: { digits: [], categories: [], patterns: [] }, storyMonth: "", yearA: "", yearB: "", kpiOpen: null, mixYear: "" };
const odeskUi = { data: null, kpiOpen: null, mixYear: "", mixFile: "stock" };

function booksRole() {
  try {
    return localStorage.getItem("plate-own-role") || "company";
  } catch (e) {
    return "company";
  }
}

async function booksGet(path) {
  const r = await fetch(path, { headers: { "x-mulkiya-role": booksRole() } });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

function storyParams() {
  const params = new URLSearchParams();
  if (booksUi.checks.digits.length) params.set("digits", booksUi.checks.digits.join(","));
  if (booksUi.checks.categories.length) params.set("categories", booksUi.checks.categories.join(","));
  if (booksUi.checks.patterns.length) params.set("patterns", booksUi.checks.patterns.join(","));
  const kind = $("books-kind") && $("books-kind").value;
  if (kind && kind !== "all") params.set("plate_type", kind);
  return params;
}

function renderStory(data) {
  booksUi.story = data;
  const busy = data.busiest_month || {};
  const lead = $("books-story-lead");
  const updated = $("books-updated");
  if (updated && data.as_of) updated.textContent = `${t("odesk_updated")} ${prettyDate(data.as_of)}`;
  const kpis = $("books-kpis");
  if (kpis) {
    const vs = data.vs_prior || {};
    const digits = data.digits || { counts: {}, top: "" };
    const pats = data.patterns || { counts: {}, top: "" };
    const num = (n) => Number(n || 0).toLocaleString("en-AE");
    kpis.innerHTML = [
      kpiCell(t("books_finished"), num(vs.finished_total), "", "sales", 'data-kpi="finished"', {
        tone: "sales",
        foot: t("kpi_in_view"),
        go: t("kpi_go_finished"),
      }),
      kpiCell(t("books_most_month"), busy.month ? `${I18n.monthName(busy.month)} ${busy.year}` : t("dash"), "", "price", 'data-kpi="month"', {
        tone: "typical",
        foot: busy.n != null ? num(busy.n) : t("dash"),
        go: t("kpi_go_month"),
      }),
      kpiCell(
        t("books_most_digits"),
        digits.top ? I18n.digitsLabel(digits.top) : t("dash"),
        [3, 4, 5].map((n) => `${n}: ${num(digits.counts[n] || digits.counts[String(n)] || 0)}`).join(" · "),
        "money",
        'data-kpi="digits"',
        { tone: "money", foot: digits.top ? num(digits.counts[digits.top] || digits.counts[String(digits.top)] || 0) : t("dash"), go: t("kpi_go_digits") }
      ),
      kpiCell(t("books_most_pattern"), pats.top ? I18n.pattern(pats.top) : t("dash"), "", "estimate", 'data-kpi="pattern"', {
        tone: "record",
        foot: pats.top ? num(pats.counts[pats.top] || 0) : t("dash"),
        go: t("kpi_go_pattern"),
      }),
    ].join("");
  }
  if (lead) lead.textContent = t("books_story_caption");
  const slope = $("books-slope");
  if (slope && Charts.slopeMonths) {
    Charts.slopeMonths(slope, data.growth || [], {
      years: data.plot_years || data.complete_years || [],
      plain: true,
      monthName: (month) => I18n.monthName(month),
    });
  }
  if (data.overlap && typeof Charts !== "undefined" && Charts.barList) {
    const ov = data.overlap;
    Charts.barList($("books-overlap-list"), [
      { id: "stock", label: t("books_in_stock"), value: ov.on_stock || 0 },
      { id: "grant", label: t("books_in_grants"), value: ov.granted || 0 },
      { id: "auction", label: t("books_in_auction"), value: ov.auction || 0 },
      { id: "only", label: t("books_in_none"), value: ov.none_of_three || 0 },
    ], { format: "count", labelWidth: "140px" });
  }
  if (data.move_bars && Charts.moveTail) {
    const choice = movesChoice();
    const on = choice.moves || (choice.min >= 5 ? 5 : null);
    Charts.moveTail($("books-moves-list"), data.move_bars, {
      on,
      ofTotal: (pct) => t("pct_of_total", { pct }),
      hint: t("chart_filter_moves"),
      headOf: (row) => (row.moves >= 5 ? t("chart_moves_plus", { n: 5 }) : row.moves === 1 ? t("chart_moves_one") : t("chart_moves_n", { n: row.moves })),
      onClick: (moves) => {
        const sel = $("books-min");
        const value = moves >= 5 ? "min:5" : "eq:" + moves;
        if (![...sel.options].some((opt) => opt.value === value)) {
          const opt = document.createElement("option");
          opt.value = value;
          opt.textContent = moves >= 5 ? "5+" : t("books_moves_exact", { n: moves });
          sel.appendChild(opt);
        }
        sel.value = value;
        booksUi.offset = 0;
        loadMovers();
        loadStory();
      },
    });
  }
  drawBooksMix(data);
}

async function loadStory() {
  const seq = ++booksUi.storySeq;
  let data;
  try {
    data = await booksGet("/api/mulkiya/moves/story" + (storyParams().toString() ? "?" + storyParams().toString() : ""));
  } catch (e) {
    const lead = $("books-story-lead");
    if (lead) lead.textContent = e.message || t("err_story");
    return;
  }
  if (seq !== booksUi.storySeq) return;
  renderStory(data);
}

function mixCount(row, year) {
  if (year == null || year === "") return Number(row.n) || 0;
  return Number((row.by_year || {})[String(year)] || 0);
}

function mixKindLabel(id) {
  if (id === "other") return t("mix_kind_other");
  return I18n.kind(id) || String(id);
}

function mixPatAxis(id) {
  const key = {
    none: "mix_pat_axis_other",
    other: "mix_pat_axis_other",
    run: "mix_pat_axis_run",
    palindrome: "mix_pat_axis_pal",
    paired: "mix_pat_axis_pair",
    alternating: "mix_pat_axis_alt",
    round: "mix_pat_axis_round",
    year: "mix_pat_axis_year",
    repdigit: "mix_pat_axis_same",
    sequence: "mix_pat_axis_seq",
    combination: "mix_pat_axis_combo",
  }[id];
  return key ? t(key) : I18n.pattern(id);
}

function mixIsOther(id) {
  const s = String(id || "");
  return s === "other" || s === "none";
}

function mixIsCombo(id) {
  return String(id || "") === "combination";
}

function mixRows(list, year, labelFn, headFn, opts) {
  return (list || [])
    .map((row) => {
      const n = mixCount(row, year);
      const label = labelFn(row);
      return { id: row.id, n, label, head: headFn ? headFn(row) : label };
    })
    .filter((row) => row.n > 0)
    .filter((row) => !(opts && opts.skipOther && mixIsOther(row.id)))
    .filter((row) => !(opts && opts.skipCombo && mixIsCombo(row.id)));
}

function mixOtherCount(list, year) {
  return (list || []).reduce((sum, row) => (mixIsOther(row.id) ? sum + mixCount(row, year) : sum), 0);
}

function mixComboCount(list, year) {
  return (list || []).reduce((sum, row) => (mixIsCombo(row.id) ? sum + mixCount(row, year) : sum), 0);
}

function mixTop(list, year, labelFn, headFn, opts) {
  return mixRows(list, year, labelFn, headFn, opts).reduce((best, row) => (best && best.n >= row.n ? best : row), null);
}

function mixVisible(rows, minShare) {
  const list = rows || [];
  const max = Math.max(0, ...list.map((row) => Number(row.n) || 0));
  if (!max) return list;
  const floor = max * (minShare == null ? 0.03 : minShare);
  return list.filter((row) => Number(row.n) >= floor);
}

function mixCatLabel(row) {
  return Number(row.id) === 0 ? t("cat_red") : String(row.id);
}

function mixCatHead(row) {
  return I18n.categoryTitle(row.id);
}

function mixKpiItems(src, year, withType) {
  const items = [
    {
      key: "cat",
      label: t("mix_kpi_cat"),
      mark: "compare",
      tone: "nights",
      go: t("mix_kpi_go_cat"),
      top: mixTop(src.categories, year, mixCatLabel, mixCatHead),
    },
    {
      key: "pat",
      label: t("mix_kpi_pat"),
      mark: "estimate",
      tone: "record",
      go: t("mix_kpi_go_pat"),
      top: mixTop(src.patterns, year, (row) => I18n.pattern(row.id), null, { skipOther: true, skipCombo: true }),
    },
    {
      key: "digits",
      label: t("mix_kpi_digits"),
      mark: "money",
      tone: "money",
      go: t("mix_kpi_go_digits"),
      top: mixTop(src.digits, year, (row) => I18n.digitsLabel(row.id)),
    },
  ];
  if (withType) {
    items.splice(1, 0, {
      key: "type",
      label: t("mix_kpi_type"),
      mark: "unsold",
      tone: "unsold",
      go: t("mix_kpi_go_type"),
      top: mixTop(src.types, year, (row) => mixKindLabel(row.id)),
    });
  }
  return items;
}

function paintMixKpis(box, items) {
  if (!box) return;
  const num = (n) => Number(n || 0).toLocaleString("en-AE");
  box.innerHTML = items
    .map((item) => {
      const top = item.top;
      return kpiCell(item.label, top ? top.head || top.label : t("dash"), "", item.mark, `data-kpi="${item.key}"`, {
        tone: item.tone,
        foot: top ? num(top.n) : t("mix_empty"),
        go: item.go,
      });
    })
    .join("");
}

function mixKpiGo(prefix) {
  return (key) => {
    const el = $(`${prefix}-${key}`);
    const card = el && (el.closest(".dash-card") || el);
    if (!card) return;
    const root = card.closest(".mix-block");
    if (root) root.querySelectorAll(".dash-card.is-mix-on").forEach((node) => node.classList.remove("is-mix-on"));
    card.classList.add("is-mix-on");
    card.scrollIntoView({ block: "nearest", behavior: "smooth" });
  };
}

function paintMixYears(box, years, selected, disabled, onPick) {
  if (!box) return;
  box.classList.toggle("is-off", Boolean(disabled));
  const bits = [{ id: "", label: t("mix_all") }].concat((years || []).map((year) => ({ id: String(year), label: String(year) })));
  box.innerHTML = bits
    .map((bit) => `<button type="button" class="mix-year${String(selected || "") === bit.id ? " is-on" : ""}" data-mix-year="${bit.id}">${bit.label}</button>`)
    .join("");
  box.querySelectorAll("[data-mix-year]").forEach((btn) => {
    btn.onclick = () => onPick(btn.dataset.mixYear);
  });
}

function paintMixOtherNote(el, src, year, unit) {
  if (!el) return;
  const n = mixOtherCount(src.patterns, year);
  const c = mixComboCount(src.patterns, year);
  const bits = [];
  const unitLabel = unit || t("books_plates");
  if (n) bits.push(t("mix_pat_other_note", { n: Number(n).toLocaleString("en-AE"), unit: unitLabel }));
  if (c) bits.push(t("mix_pat_combo_note", { n: Number(c).toLocaleString("en-AE"), unit: unitLabel, page: t("tab_market") }));
  if (!bits.length) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  el.hidden = false;
  el.textContent = bits.join(" ");
}

function drawMixCharts(prefix, src, year, unit, extra) {
  if (typeof Charts === "undefined" || !Charts.comboCols) return;
  const opts = {
    unit,
    barName: unit,
    ofTotal: (pct) => t("pct_of_total", { pct }),
    emptyText: t("mix_empty"),
  };
  const catOpts = extra && extra.onCatHover
    ? { ...opts, onHover: extra.onCatHover, onLeave: extra.onCatLeave, onClick: extra.onCatClick }
    : opts;
  Charts.comboCols(
    $(prefix + "-cat"),
    mixRows(src.categories, year, mixCatLabel, mixCatHead),
    catOpts
  );
  const typeBox = $(prefix + "-type");
  if (typeBox) Charts.comboCols(typeBox, mixRows(src.types, year, (row) => mixKindLabel(row.id)), opts);
  const namedPats = mixRows(src.patterns, year, (row) => mixPatAxis(row.id), (row) => I18n.pattern(row.id), { skipOther: true, skipCombo: true });
  const leftoverN = mixOtherCount(src.patterns, year) + mixComboCount(src.patterns, year);
  const namedN = namedPats.reduce((sum, row) => sum + (Number(row.n) || 0), 0);
  const patOpts = extra && extra.onPatHover
    ? { ...opts, emptyText: t("mix_pat_named_empty"), totalN: namedN + leftoverN, onHover: extra.onPatHover, onLeave: extra.onPatLeave, onClick: extra.onPatClick }
    : { ...opts, emptyText: t("mix_pat_named_empty"), totalN: namedN + leftoverN };
  Charts.comboCols($(prefix + "-pat"), namedPats, patOpts);
  paintMixOtherNote($(prefix + "-pat-note"), src, year, extra && extra.otherUnit ? extra.otherUnit : unit);
  Charts.comboCols($(prefix + "-digits"), mixVisible(mixRows(src.digits, year, (row) => String(row.id), (row) => I18n.digitsLabel(row.id))), opts);
}

function drawOdeskMix(data) {
  const mix = (data && data.mix) || {};
  const file = odeskUi.mixFile === "grants" ? "grants" : "stock";
  const dated = file === "grants";
  if (!dated) odeskUi.mixYear = "";
  const year = dated ? odeskUi.mixYear : "";
  const lead = $("odesk-mix-lead");
  if (lead) {
    lead.textContent = dated ? (year ? t("mix_lead_grants_year", { year }) : t("mix_lead_grants")) : t("mix_lead_stock");
  }
  paintMixYears($("odesk-mix-years"), mix.years || [], year, !dated, (next) => {
    odeskUi.mixYear = next;
    drawOdeskMix(data);
  });
  document.querySelectorAll("#odesk-mix-file [data-mix-file]").forEach((btn) => {
    btn.classList.toggle("is-on", btn.dataset.mixFile === file);
    btn.onclick = () => {
      odeskUi.mixFile = btn.dataset.mixFile;
      drawOdeskMix(data);
    };
  });
  const src = mix[file] || {};
  paintMixKpis($("odesk-mix-kpis"), mixKpiItems(src, year, false));
  drawMixCharts("odesk-mix", src, year, dated ? t("odesk_grants") : t("odesk_stock"), {
    otherUnit: dated ? t("mix_pat_other_unit_grants") : t("mix_pat_other_unit_stock"),
  });
}

function drawBooksMix(data) {
  const mix = (data && data.mix) || {};
  const years = mix.years || [];
  if (booksUi.mixYear && !years.map(String).includes(String(booksUi.mixYear))) booksUi.mixYear = "";
  const year = booksUi.mixYear;
  const lead = $("books-mix-lead");
  if (lead) lead.textContent = year ? t("mix_lead_moves_year", { year }) : t("mix_lead_moves");
  paintMixYears($("books-mix-years"), years, year, false, (next) => {
    booksUi.mixYear = next;
    drawBooksMix(data);
  });
  paintMixKpis($("books-mix-kpis"), mixKpiItems(mix, year, true));
  drawMixCharts("books-mix", mix, year, t("books_transfers"), { otherUnit: t("mix_pat_other_unit_moves") });
}

function setBooksFilter(kind, value) {
  const id = kind === "digits" ? "books-digits" : kind === "patterns" ? "books-pattern" : "books-category";
  const box = $(id);
  if (box) {
    box.querySelectorAll("input[type=checkbox]").forEach((el) => {
      el.checked = value != null && value !== "" && String(el.value) === String(value);
    });
    checkSummary(box);
  }
  booksUi.checks[kind] = value != null && value !== "" ? [String(value)] : [];
  booksUi.offset = 0;
  loadStory();
  loadMovers();
}

function booksKpiGo(key) {
  const data = booksUi.story || {};
  const digits = data.digits || {};
  const pats = data.patterns || {};
  if (key === "finished") {
    revealChart("books-story");
    return;
  }
  if (key === "month") {
    revealChart("books-story");
    return;
  }
  if (key === "digits" && digits.top) {
    setBooksFilter("digits", digits.top);
    revealChart("books-table-card");
    return;
  }
  if (key === "pattern" && pats.top) {
    setBooksFilter("patterns", pats.top);
    revealChart("books-table-card");
  }
}

function paintOdeskHeadKpis(data) {
  if (!$("odesk-kpis") || !data) return;
  const num = (n) => Number(n || 0).toLocaleString("en-AE");
  $("odesk-kpis").innerHTML = [
    kpiCell(t("odesk_stock_kpi"), num(data.stock_n), "", "unsold", 'data-kpi="stock"', { tone: "unsold", foot: t("odesk_stock_sub"), go: t("kpi_go_stock") }),
    kpiCell(t("odesk_grants_kpi"), num(data.grant_n), "", "sales", 'data-kpi="grants"', { tone: "sales", foot: data.grant_min ? `${prettyDate(data.grant_min)} – ${prettyDate(data.grant_max)}` : t("odesk_grants"), go: t("kpi_go_grants") }),
    kpiCell(t("odesk_both"), num(data.on_both), "", "compare", 'data-kpi="both"', { tone: "nights", foot: t("odesk_both_sub"), go: t("kpi_go_both") }),
  ].join("");
}

function odeskKpiGo(key) {
  if (key === "stock") revealChart("odesk-mix");
  if (key === "grants") revealChart("odesk-months");
  if (key === "both") revealChart("odesk-mix");
}

let odeskMonthFacts = "";

/** Three plain figures under the pinned month: the average month, the quietest, and the latest (marked partial). */
function odeskFacts(months, lastDay) {
  if (!months || !months.length) return "";
  const num = (n) => Number(n || 0).toLocaleString("en-AE");
  const label = (row) => `${I18n.monthName(row.month)} ${row.year}`;
  const latest = months.reduce((a, b) => (b.year * 12 + b.month > a.year * 12 + a.month ? b : a));
  const m = String(lastDay || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
  let partial = false;
  if (m && Number(m[1]) === latest.year && Number(m[2]) === latest.month) {
    const end = new Date(latest.year, latest.month, 0).getDate();
    partial = Number(m[3]) < end;
  }
  // A month still running is not "quiet": leave it out of the low and the average.
  const whole = months.filter((row) => !(partial && row === latest));
  const pool = whole.length ? whole : months;
  const low = pool.reduce((a, b) => (b.n < a.n ? b : a));
  const avg = Math.round(pool.reduce((s, row) => s + Number(row.n || 0), 0) / pool.length);
  const latestLabel = partial ? t("odesk_fact_partial", { month: label(latest), date: prettyDate(lastDay) }) : label(latest);
  // Spans, not <b>/<strong>: the box's own title and figure are its only bold elements.
  const row = (k, v, sub) => `<div><dt>${k}</dt><dd><span class="odesk-fact-n">${v}</span>${sub ? ` <span class="odesk-fact-sub">${sub}</span>` : ""}</dd></div>`;
  return `<dl class="odesk-facts">
    ${row(t("odesk_fact_avg"), num(avg), "")}
    ${row(t("odesk_fact_low"), num(low.n), label(low))}
    ${row(t("odesk_fact_latest"), num(latest.n), latestLabel)}
  </dl>`;
}

function paintOdeskMonthNote(row, peak) {
  const box = $("odesk-month-note");
  if (!box) return;
  if (!row) {
    box.innerHTML = `<p>${t("odesk_month_empty")}</p>`;
    return;
  }
  const isPeak = Boolean(peak && row.year === peak.year && row.month === peak.month);
  const n = Number(row.n || 0).toLocaleString("en-AE");
  box.innerHTML = `<div class="odesk-pin"><span class="insight-kicker">${t(isPeak ? "odesk_top_month" : "odesk_this_month")}</span><b>${I18n.monthName(row.month)} ${row.year}</b><strong>${n}</strong><p>${t(isPeak ? "odesk_peak_note" : "odesk_month_note")}</p></div>${odeskMonthFacts}`;
}

function renderOdesk(data) {
  const updated = $("odesk-updated");
  if (updated && data.grant_max) updated.textContent = `${t("odesk_updated")} ${prettyDate(data.grant_max)}`;
  const months = data.months || [];
  const peak = months.reduce((best, row) => (row.n > (best ? best.n : -1) ? row : best), null);
  let pinned = peak;
  const drawMonths = (focus) => {
    if (typeof Charts === "undefined" || !Charts.grantArea) return;
    Charts.grantArea($("odesk-months"), months.map((row) => ({
      id: `${row.year}-${row.month}`,
      n: row.n,
      label: I18n.monthName(row.month),
      sub: String(row.year),
      head: `${I18n.monthName(row.month)} ${row.year}`,
      year: row.year,
      month: row.month,
    })), {
      unit: t("odesk_grants"),
      hint: t("chart_pin"),
      hot: (row) => focus && row.year === focus.year && row.month === focus.month,
      onHover: (row) => {
        const match = months.find((item) => item.year === row.year && item.month === row.month);
        paintOdeskMonthNote(match || focus, peak);
      },
      onLeave: () => paintOdeskMonthNote(pinned, peak),
      onClick: (row) => {
        const match = months.find((item) => item.year === row.year && item.month === row.month);
        pinned = pinned && match && pinned.year === match.year && pinned.month === match.month ? peak : match;
        drawMonths(pinned);
        paintOdeskMonthNote(pinned, peak);
      },
    });
  };
  paintOdeskHeadKpis(data);
  odeskMonthFacts = odeskFacts(months, data.grant_max);
  paintOdeskMonthNote(peak, peak);
  drawMonths(peak);
  drawOdeskMix(data);
}


async function loadOdesk() {
  try {
    if (!odeskUi.data) odeskUi.data = await booksGet("/api/mulkiya/ownership");
    renderOdesk(odeskUi.data);
  } catch (e) {
    const box = $("odesk-kpis");
    if (box) box.innerHTML = `<p class="table-hint">${e.message || t("books_off")}</p>`;
  }
}

async function loadBooks() {
  if (booksUi.seeded) return;
  booksUi.seeded = true;
  try {
    const [activity, facets] = await Promise.all([
      booksGet("/api/mulkiya/activity"),
      booksGet("/api/mulkiya/movers/facets"),
    ]);
    booksUi.activity = activity;
    booksUi.facets = facets;
    renderBooksHead(activity, facets);
    fillBooksFilters(facets);
    loadMovers();
    loadMoveLine();
    loadStory();
    try {
      const prices = await jget("/api/market/pattern-prices");
      const cite = $("books-cite");
      if (cite && cite.parentElement) {
        let note = document.getElementById("books-prices");
        if (!note) {
          note = document.createElement("p");
          note.id = "books-prices";
          note.className = "file-cite books-price-note";
          cite.insertAdjacentElement("afterend", note);
        }
        const bits = ((prices && prices.rows) || []).slice(0, 3).map((r) => `${I18n.pattern(r.pattern)} · ${I18n.categoryTitle(r.category_id, "")}: ${aed(saleAvg(r))}`);
        note.textContent = bits.length ? t("books_auction_prices") + " " + bits.join("  ·  ") : "";
      }
    } catch (e) {
      /* Auction comparables are extra. The extracts still load. */
    }
  } catch (e) {
    booksUi.seeded = false;
    const box = $("books-kpis");
    if (box) box.innerHTML = `<p class="table-hint">${t("books_off")}</p>`;
  }
}

function booksSpan(from, to) {
  if (!from || !to) return "";
  const a = prettyDate(from);
  const b = prettyDate(to);
  // Isolate each date so Arabic keeps day, month, year in that order, start then end.
  if (I18n.isAr()) return `<span class="book-when" dir="ltr">${a} إلى ${b}</span>`;
  return `${a} – ${b}`;
}

function renderBooksHead(a, facets) {
  const ov = a.overlap || {};
  $("books-cite").textContent = t("books_cite", {
    keys: Number(ov.transfer_keys || 0).toLocaleString("en-AE"),
    plates: Number(ov.transfer_plates || 0).toLocaleString("en-AE"),
  });
  renderMoveSpread(facets);
}

function movePointLabel(point, grain) {
  if (grain === "month") return I18n.monthName(point.month);
  if (grain === "day") return String(point.day);
  return String(point.year);
}

async function loadMoveLine() {
  const mount = $("books-line");
  if (!mount) return;
  const seq = ++booksUi.lineSeq;
  const params = new URLSearchParams();
  if (booksUi.lineYear) params.set("year", String(booksUi.lineYear));
  if (booksUi.lineMonth) params.set("month", String(booksUi.lineMonth));
  let data;
  try {
    data = await booksGet("/api/mulkiya/moves/line" + (params.toString() ? "?" + params.toString() : ""));
  } catch (e) {
    return;
  }
  if (seq !== booksUi.lineSeq) return;
  const points = (data.points || []).map((p) => ({
    ...p,
    label: movePointLabel(p, data.grain),
    partialLabel: p.partial ? t("books_line_partial", { year: p.year }) : "",
  }));
  const peak = data.peak;
  const title = $("books-line-title");
  const lead = $("books-line-lead");
  const reset = $("books-line-reset");
  const stats = $("books-line-stats");
  const total = points.reduce((s, p) => s + (Number(p.n) || 0), 0);
  const chips = [];
  if (data.grain === "day") {
    if (title) title.textContent = t("books_line_days", { month: I18n.monthName(booksUi.lineMonth), year: booksUi.lineYear });
    if (lead) lead.textContent = "";
  } else if (data.grain === "month") {
    if (title) title.textContent = String(booksUi.lineYear);
    if (lead) lead.textContent = t("books_line_months", { year: booksUi.lineYear });
    chips.push({ label: t("books_line_total"), value: total.toLocaleString("en-AE") });
    const withSales = points.filter((p) => p.n > 0).length || 1;
    chips.push({ label: t("books_line_avg_month"), value: Math.round(total / withSales).toLocaleString("en-AE") });
  } else {
    if (title) title.textContent = t("books_line");
    if (lead && peak) {
      const note = t("books_line_years", { year: peak.year, n: Number(peak.n).toLocaleString("en-AE") });
      const partialRow = (data.points || []).find((p) => p.partial);
      lead.textContent = note + (partialRow ? " " + t("books_line_partial", { year: partialRow.year }) : "");
    }
  }
  if (stats) {
    stats.innerHTML = chips
      .map((c) => `<span class="line-chip${c.tone ? " is-peak" : ""}"><em>${c.label}</em><b>${c.value}</b></span>`)
      .join("");
  }
  if (reset) reset.hidden = !booksUi.lineYear;
  Charts.moveLine(mount, points, {
    peakLabel: t("books_most"),
    showValues: data.grain !== "day",
    onClick: data.grain === "day" ? null : (row) => {
      if (data.grain === "year") {
        booksUi.lineYear = row.year;
        booksUi.lineMonth = null;
      } else {
        booksUi.lineMonth = row.month;
      }
      loadMoveLine();
    },
  });
}

function movesChoice() {
  const raw = ($("books-min") && $("books-min").value) || "min:2";
  if (raw.startsWith("eq:")) return { moves: Number(raw.slice(3)), min: 2 };
  const n = Number(raw.startsWith("min:") ? raw.slice(4) : raw);
  return { moves: null, min: Number.isFinite(n) && n >= 2 ? n : 2 };
}

// "How often they moved" is drawn from the story (renderStory), which follows every filter.
// The movers list used to redraw the same box from a different source, and the last response won.
function renderMoveSpread(facets, byMoves) {
  if (byMoves) booksUi.spread = byMoves;
}

function checkedValues(id) {
  return [...document.querySelectorAll(`#${id} input:checked`)].map((el) => el.value);
}

function redrawBooks() {
  if (!$("panel-books") || !$("panel-books").classList.contains("is-on")) return;
  if (booksUi.story) renderStory(booksUi.story);
  loadMoveLine();
}

function refreshBooksLang() {
  if (!booksUi.activity || !booksUi.facets) return;
  renderBooksHead(booksUi.activity, booksUi.facets);
  fillBooksFilters(booksUi.facets);
  if (booksUi.story) renderStory(booksUi.story);
  loadMoveLine();
  if (booksUi.rows) {
    booksUi.open = null;
    renderMovers(booksUi.rows);
    const from = booksUi.total === 0 ? 0 : booksUi.offset + 1;
    const to = Math.min(booksUi.offset + booksUi.limit, booksUi.total);
    $("books-page").textContent = t("page_of", { from, to, total: booksUi.total.toLocaleString("en-AE") });
    $("books-count").textContent = t("books_count", { n: booksUi.total.toLocaleString("en-AE") });
  }
}

function fillMoves(byMoves) {
  const sel = $("books-min");
  if (!sel) return;
  const keep = sel.value || "min:2";
  const groups = byMoves || (booksUi.facets && booksUi.facets.by_moves) || [];
  sel.innerHTML =
    `<option value="min:2">${t("books_moves_any")}</option>` +
    groups.map((r) => `<option value="eq:${r.moves}">${t("books_moves_exact", { n: r.moves })}</option>`).join("");
  sel.value = [...sel.options].some((opt) => opt.value === keep) ? keep : "min:2";
}

function checkBox(name, value, label) {
  const on = (booksUi.checks[name] || []).includes(String(value));
  return `<label class="check-opt"><input type="checkbox" value="${value}" ${on ? "checked" : ""} /> ${label}</label>`;
}

function checkSummary(box) {
  if (!box) return;
  const labels = [...box.querySelectorAll("input:checked")].map((el) => el.parentElement.textContent.trim());
  const summary = box.querySelector("summary");
  if (summary) summary.textContent = labels.length ? labels.join(", ") : t("any");
}

function fillBooksFilters(facets) {
  fillMoves(facets.by_moves);
  const digits = $("books-digits");
  const cats = $("books-category");
  const pats = $("books-pattern");
  if (!digits || !cats || !pats) return;
  const legend = (id) => digits.id === id ? digits.querySelector("legend").outerHTML : id === "books-category" ? cats.querySelector("legend").outerHTML : pats.querySelector("legend").outerHTML;
  const menu = (id, boxes) => `${legend(id)}<details class="check-drop"><summary>${t("any")}</summary><div class="check-pop">${boxes}</div></details>`;
  digits.innerHTML = menu("books-digits", [3, 4, 5].map((n) => checkBox("digits", n, I18n.digitsLabel(n))).join(""));
  cats.innerHTML = menu("books-category", (facets.categories || []).slice().sort((a, b) => a.category_id - b.category_id).map((c) => checkBox("categories", c.category_id, I18n.categoryTitle(c.category_id, ""))).join(""));
  const names = ["palindrome", "repdigit", "round", "sequence", "paired", "alternating", "year", "run", "other"];
  pats.innerHTML = menu("books-pattern", names.map((name) => checkBox("patterns", name, I18n.pattern(name))).join(""));
  [digits, cats, pats].forEach(checkSummary);
}

function booksFiltered() {
  return (
    $("books-kind").value !== "all" ||
    booksUi.checks.digits.length ||
    booksUi.checks.categories.length ||
    booksUi.checks.patterns.length ||
    movesChoice().moves != null ||
    movesChoice().min !== 2 ||
    Boolean($("books-q").value.trim()) ||
    $("books-sort").value !== "moves"
  );
}

async function loadMovers() {
  const seq = ++booksUi.seq;
  const choice = movesChoice();
  const params = new URLSearchParams({
    min_moves: String(choice.min),
    plate_type: $("books-kind").value,
    sort: $("books-sort").value,
    offset: String(booksUi.offset),
    limit: String(booksUi.limit),
  });
  if (choice.moves) params.set("moves", String(choice.moves));
  if (booksUi.checks.digits.length) params.set("digits", booksUi.checks.digits.join(","));
  if (booksUi.checks.categories.length) params.set("categories", booksUi.checks.categories.join(","));
  if (booksUi.checks.patterns.length) params.set("patterns", booksUi.checks.patterns.join(","));
  const raw = $("books-q").value.trim();
  const q = raw.replace(/\D/g, "");
  if (raw && !q) {
    booksUi.total = 0;
    booksUi.rows = [];
    booksUi.open = null;
    renderMovers([]);
    $("books-count").textContent = t("books_count", { n: "0" });
    $("books-count").classList.toggle("is-filtered", true);
    $("books-page").textContent = t("page_of", { from: 0, to: 0, total: "0" });
    $("books-prev").disabled = true;
    $("books-next").disabled = true;
    const clear = $("books-clear");
    if (clear) clear.hidden = false;
    return;
  }
  if (q) params.set("q", q);
  let data;
  try {
    data = await booksGet("/api/mulkiya/movers?" + params.toString());
  } catch (e) {
    $("books-count").textContent = t("books_filter_fail");
    return;
  }
  if (seq !== booksUi.seq) return;
  booksUi.total = data.total;
  booksUi.open = null;
  booksUi.rows = data.rows;
  booksUi.spread = data.by_moves || null;
  renderMovers(data.rows);
  const clear = $("books-clear");
  if (clear) clear.hidden = !booksFiltered();
  const from = data.total === 0 ? 0 : booksUi.offset + 1;
  const to = Math.min(booksUi.offset + booksUi.limit, data.total);
  $("books-page").textContent = t("page_of", { from, to, total: data.total.toLocaleString("en-AE") });
  $("books-count").textContent = t("books_count", { n: data.total.toLocaleString("en-AE") });
  $("books-count").classList.toggle("is-filtered", booksFiltered());
  $("books-prev").disabled = booksUi.offset === 0;
  $("books-next").disabled = booksUi.offset + booksUi.limit >= data.total;
  if (booksUi.facets) renderMoveSpread(booksUi.facets, booksUi.spread);
}

function alsoCell(r) {
  const bits = [];
  if (r.on_stock) bits.push(`<span class="book-chip is-stock">${t("books_chip_stock")}</span>`);
  if (r.grant_count) bits.push(`<span class="book-chip is-grant">${t("books_chip_grant")}</span>`);
  if (r.auction) bits.push(`<span class="book-chip is-auction">${t("books_chip_auction")}</span>`);
  return bits.length ? bits.join("") : `<span class="book-chip is-none">${t("books_chip_none")}</span>`;
}

function moverDetail(r) {
  const dates = (r.dates || []).map((d) => `<li>${prettyDate(d)}</li>`).join("");
  const facts = [];
  facts.push(r.on_stock ? t("books_fact_stock_yes") : t("books_fact_stock_no"));
  facts.push(r.grant_count ? t("books_fact_grant_yes", { n: r.grant_count }) : t("books_fact_grant_no"));
  facts.push(
    r.auction
      ? t("books_fact_auction_yes", { money: aed(r.auction.sale_value), date: prettyDate(r.auction.date) })
      : t("books_fact_auction_no")
  );
  const pattern = r.latest_pattern ? `<p class="book-pattern">${t("books_fact_pattern", { code: r.latest_pattern })}</p>` : "";
  return `<tr class="book-detail"><td colspan="7">
    <div class="book-detail-grid">
      <div>
        <h4>${t("books_all_moves", { n: r.moves })}</h4>
        <ol class="book-dates">${dates}</ol>
      </div>
      <div>
        <h4>${t("books_same_plate")}</h4>
        <ul class="book-facts">${facts.map((f) => `<li>${f}</li>`).join("")}</ul>
        ${pattern}
      </div>
    </div>
  </td></tr>`;
}

function renderMovers(rows) {
  const tb = document.querySelector("#books-table tbody");
  if (!rows.length) {
    tb.innerHTML = `<tr class="empty"><td colspan="7">${t("books_empty")}</td></tr>`;
    return;
  }
  const max = Math.max(...rows.map((r) => r.moves));
  tb.innerHTML = rows
    .map((r, i) => {
      const width = Math.max(10, Math.round((r.moves / max) * 100));
      return `<tr class="book-row" data-i="${i}">
        <td><strong class="book-plate">${r.plate}</strong></td>
        <td>${I18n.categoryTitle(r.category_id, "")}</td>
        <td>${I18n.kind(r.plate_type)}</td>
        <td class="book-moves">
          <strong>${r.moves}</strong>
          <i class="cell-meter" aria-hidden="true"><b style="width:${width}%"></b></i>
        </td>
        <td>${prettyDate(r.first)}</td>
        <td>${prettyDate(r.last)}</td>
        <td class="book-also">${alsoCell(r)}</td>
      </tr>`;
    })
    .join("");
  tb.querySelectorAll(".book-row").forEach((tr) => {
    tr.addEventListener("click", () => {
      const i = Number(tr.dataset.i);
      const open = booksUi.open === i;
      tb.querySelectorAll(".book-detail").forEach((el) => el.remove());
      tb.querySelectorAll(".book-row").forEach((el) => el.classList.remove("is-open"));
      booksUi.open = open ? null : i;
      if (open) return;
      tr.classList.add("is-open");
      tr.insertAdjacentHTML("afterend", moverDetail(rows[i]));
    });
  });
}

function bindBooks() {
  if (!$("books-table")) return;
  if ($("books-line-reset")) {
    $("books-line-reset").addEventListener("click", () => {
      booksUi.lineYear = null;
      booksUi.lineMonth = null;
      loadMoveLine();
    });
  }
  $("books-filters").addEventListener("change", (e) => {
    if (!e.target.matches || !e.target.matches("input[type=checkbox]")) return;
    const box = e.target.closest("fieldset");
    if (!box) return;
    const key = box.id === "books-digits" ? "digits" : box.id === "books-category" ? "categories" : "patterns";
    booksUi.checks[key] = checkedValues(box.id);
    checkSummary(box);
    booksUi.offset = 0;
    loadStory();
    loadMovers();
  });
  $("books-filters").addEventListener("submit", (e) => {
    e.preventDefault();
    booksUi.offset = 0;
    loadMovers();
  });
  ["books-kind", "books-min", "books-sort"].forEach((id) => {
    $(id).addEventListener("change", () => {
      booksUi.offset = 0;
      loadMovers();
      if (id === "books-kind") loadStory();
    });
  });
  let qTimer = null;
  $("books-q").addEventListener("input", () => {
    clearTimeout(qTimer);
    qTimer = setTimeout(() => {
      booksUi.offset = 0;
      loadMovers();
    }, 220);
  });
  $("books-prev").addEventListener("click", () => {
    booksUi.offset = Math.max(0, booksUi.offset - booksUi.limit);
    loadMovers();
  });
  $("books-next").addEventListener("click", () => {
    if (booksUi.offset + booksUi.limit >= booksUi.total) return;
    booksUi.offset += booksUi.limit;
    loadMovers();
  });
  if ($("books-reset")) {
    $("books-reset").addEventListener("click", () => $("books-clear").click());
  }
  $("books-clear").addEventListener("click", () => {
    $("books-kind").value = "all";
    booksUi.checks = { digits: [], categories: [], patterns: [] };
    booksUi.storyMonth = "";
    booksUi.yearA = "";
    booksUi.yearB = "";
    if ($("books-story-month")) $("books-story-month").value = "";
    fillBooksFilters(booksUi.facets || {});
    loadStory();
    $("books-min").value = "min:2";
    $("books-q").value = "";
    $("books-sort").value = "moves";
    booksUi.offset = 0;
    loadMovers();
  });
}

const APP_TABS = ["market", "odesk", "books", "book", "available", "marketplace", "pattern", "value", "compare", "own"];

function showTab(tab) {
  const name = String(tab || "");
  if (!APP_TABS.includes(name)) return { ok: false, error: "unknown tab" };
  const btn = document.querySelector(`.tab[data-tab="${name}"]`);
  if (!btn) return { ok: false, error: "unknown tab" };
  btn.click();
  return { ok: true, result: { tab: name } };
}

function getUiState() {
  const tab = document.querySelector(".tab.is-on")?.dataset.tab || "market";
  const est = lastEstimate
    ? {
        plate: lastEstimate.plate,
        plate_type: lastEstimate.plate_type,
        category_id: lastEstimate.category_id,
        mid: lastEstimate.mid,
        low: lastEstimate.low,
        high: lastEstimate.high,
        status: lastEstimate.status,
        target_date: lastEstimate.as_of ? lastEstimate.as_of.date : null,
        as_of_mid: lastEstimate.as_of ? lastEstimate.as_of.mid : null,
        // Your price, once the three sources are in (our model's own figures stay in mid / low / high)
        your: yourForCard(),
      }
    : null;
  return {
    tab,
    lang: I18n.get(),
    theme: marketNightOn() ? "night" : "paper",
    unsold: {
      plate_type: $("av-type") ? $("av-type").value : "all",
      digits: $("av-digits") && $("av-digits").value ? Number($("av-digits").value) : null,
      q: $("av-q") ? $("av-q").value.trim() : "",
      pattern: $("av-pattern") ? $("av-pattern").value : "",
      category_id: $("av-category") && $("av-category").value ? Number($("av-category").value) : null,
      total: avState.total,
    },
    book: {
      plate_type: $("book-type") ? $("book-type").value : "all",
      digits: $("book-digits") && $("book-digits").value ? Number($("book-digits").value) : null,
      q: $("book-q") ? $("book-q").value.trim() : "",
      auction: $("book-auction") ? $("book-auction").value.trim() : "",
      year: $("book-year") ? $("book-year").value.trim() : "",
      channel: $("book-channel") ? $("book-channel").value : "",
      pattern: $("book-pattern") ? $("book-pattern").value : "",
      category_id: $("book-category") && $("book-category").value ? Number($("book-category").value) : null,
      sort: $("book-sort") ? $("book-sort").value : "date",
      total: state.total,
    },
    market: {
      plate_type: $("market-type") ? $("market-type").value : "all",
      digits: $("market-digits") && $("market-digits").value ? Number($("market-digits").value) : null,
      channel: marketUi.channelPick,
      pattern: marketUi.patternPick,
      year: marketUi.year === ALL_YEARS ? "all" : marketUi.year,
      month: marketUi.month,
      group_by: $("usage-group") ? $("usage-group").value : "digits",
      metric: metricValue(),
      years: ((marketUi.tl && marketUi.tl.years) || []).map((y) => y.year),
    },
    estimate: {
      plate: $("plate-number") ? $("plate-number").value.trim() : "",
      plate_type: $("plate-type") ? $("plate-type").value : "private",
      category_id: $("category") && $("category").value ? Number($("category").value) : null,
      target_date: currentEstimateDate() || null,
      last: est,
    },
    strategy: typeof PatternPlan !== "undefined" && PatternPlan.api ? PatternPlan.api.getState() : null,
    own: typeof Mulkiya !== "undefined" && Mulkiya.api ? Mulkiya.api.getState() : null,
    compare: compareStateForUi(),
    prefs: typeof Prefs !== "undefined" ? Prefs.summary() : null,
    visible_summary: visibleSummary(tab, est),
  };
}

// One plain line about what the user is looking at, so the assistant never asks for it.
function visibleSummary(tab, est) {
  try {
    if (tab === "market") {
      const bits = [
        marketUi.year === ALL_YEARS ? "all years" : String(marketUi.year),
        marketUi.month ? I18n.monthName(Number(marketUi.month)) : "",
        $("market-type") ? $("market-type").value : "all",
        $("market-digits") && $("market-digits").value ? `${$("market-digits").value} digits` : "",
        marketUi.channelPick || "",
        marketUi.patternPick || "",
      ].filter(Boolean);
      return `Analysis: ${bits.join(", ")}`;
    }
    if (tab === "available") {
      const d = $("av-digits") && $("av-digits").value ? `${$("av-digits").value} digits` : "";
      return `Unsold: ${[$("av-type") ? $("av-type").value : "", d, $("av-q") ? $("av-q").value.trim() : ""].filter(Boolean).join(", ")}; ${avState.total ?? 0} plates listed`;
    }
    if (tab === "book") {
      const d = $("book-digits") && $("book-digits").value ? `${$("book-digits").value} digits` : "";
      const bits = [$("book-type") ? $("book-type").value : "", d, $("book-year") ? $("book-year").value.trim() : "", $("book-channel") ? $("book-channel").value : "", $("book-pattern") ? $("book-pattern").value : ""].filter(Boolean);
      return `Past sales: ${bits.join(", ")}; ${state.total ?? 0} sales listed`;
    }
    if (tab === "value") {
      if (!est) return "Estimate: form is empty, no result yet";
      const asof = est.as_of_mid != null ? `, as of ${est.target_date} about ${est.as_of_mid}` : "";
      return `Estimate: ${est.plate_type} ${est.plate}${est.category_id ? ` category ${est.category_id}` : ""} is about AED ${est.mid} today${asof}`;
    }
    if (tab === "compare") {
      const c = compareStateForUi() || {};
      const side = (s) => (s ? [s.auction != null ? `auction ${s.auction}` : "", s.year != null ? String(s.year) : "", s.channel || ""].filter(Boolean).join(" ") : "");
      return `Compare: A = ${side(c.a) || "empty"}, B = ${side(c.b) || "empty"}${c.plate_type && c.plate_type !== "all" ? `, ${c.plate_type}` : ""}${c.digits ? `, ${c.digits} digits` : ""}`;
    }
    if (tab === "pattern") {
      const s = typeof PatternPlan !== "undefined" && PatternPlan.api ? PatternPlan.api.getState() : null;
      if (!s) return "Auction strategy: not started";
      return `Auction strategy: kind ${s.kind || "?"}, lots ${s.n_lots ?? "?"}, date ${s.auction_date || "?"}, target ${s.target_aed ?? "?"}${s.built ? ", list built" : ""}`;
    }
    if (tab === "own") {
      const s = typeof Mulkiya !== "undefined" && Mulkiya.api ? Mulkiya.api.getState() : null;
      if (!s) return "Ownership: mulkiya workflow";
      return `Ownership: role ${s.role || "?"}, view ${s.view || "home"}${s.status ? `, ${s.status}` : ""}`;
    }
  } catch (e) {
    return "";
  }
  return "";
}

async function searchUnsold(opts) {
  const o = opts || {};
  const kinds = ["all", "private", "classic", "motorcycle"];
  // Filters first: showTab() kicks off its own load, so it must see the new values.
  if (o.plate_type && kinds.includes(o.plate_type)) $("av-type").value = o.plate_type;
  $("av-digits").value = o.digits != null && o.digits !== "" ? String(o.digits) : "";
  $("av-q").value = o.q != null && o.q !== "" ? String(o.q).replace(/\D/g, "").slice(0, 5) : "";
  const patterns = ["", ...BOOK_PATTERNS];
  if ($("av-pattern")) $("av-pattern").value = patterns.includes(o.pattern || "") ? o.pattern || "" : "";
  if ($("av-category")) $("av-category").value = o.category_id != null && o.category_id !== "" ? String(o.category_id) : "";
  avState.offset = 0;
  showTab("available");
  await loadAvailable();
  return { ok: true, result: { total: avState.total } };
}

async function searchSold(opts) {
  const o = opts || {};
  const kinds = ["all", "private", "classic", "motorcycle"];
  const channels = ["", "live", "electronic"];
  const patterns = ["", ...BOOK_PATTERNS];
  const sorts = ["date", "price"];
  if (o.plate_type && kinds.includes(o.plate_type)) $("book-type").value = o.plate_type;
  $("book-digits").value = o.digits != null && o.digits !== "" ? String(o.digits) : "";
  $("book-q").value = o.q != null && o.q !== "" ? String(o.q).replace(/\D/g, "").slice(0, 5) : "";
  $("book-auction").value = o.auction != null && o.auction !== "" ? String(o.auction).replace(/\D/g, "").slice(0, 4) : "";
  $("book-year").value = o.year != null && o.year !== "" ? String(o.year).replace(/\D/g, "").slice(0, 4) : "";
  $("book-channel").value = channels.includes(o.channel || "") ? o.channel || "" : "";
  $("book-pattern").value = patterns.includes(o.pattern || "") ? o.pattern || "" : "";
  $("book-sort").value = sorts.includes(o.sort || "") ? o.sort || "date" : "date";
  if (o.category_id != null && o.category_id !== "") $("book-category").value = String(o.category_id);
  else $("book-category").value = "";
  state.offset = 0;
  // Filters first: showTab() kicks off its own load, so it must see the new values.
  showTab("book");
  await loadLedger();
  return { ok: true, result: { total: state.total } };
}

async function filterMarket(opts) {
  const o = opts || {};
  const kinds = ["private", "classic", "motorcycle", "all"];
  const groups = ["digits", "category", "channel", "pattern", "kind"];
  showTab("market");
  await loadMarket();
  if (o.reset) {
    if ($("market-type")) $("market-type").value = kinds.includes(o.plate_type) ? o.plate_type : "all";
    if ($("market-digits")) $("market-digits").value = "";
    if ($("market-category")) $("market-category").value = "";
    syncMarketCatWrap();
    marketUi.year = ALL_YEARS;
    marketUi.month = null;
    marketUi.eventKey = null;
    marketUi.events = {};
    marketUi.hidden = new Set();
    clearMarketPicks();
    syncGroupOptions();
    if (o.group_by && groups.includes(o.group_by) && $("usage-group")) $("usage-group").value = o.group_by;
    else if ($("usage-group")) $("usage-group").value = "digits";
    setMetric(o.metric === "n" ? "n" : "aed");
    await loadMarket({ force: true, timeline: true });
    await loadSeries();
    return {
      ok: true,
      result: {
        plate_type: marketKind(),
        digits: null,
        channel: null,
        pattern: null,
        year: "all",
        month: null,
        group_by: $("usage-group") ? $("usage-group").value : "digits",
        metric: metricValue(),
      },
    };
  }
  if (o.plate_type && kinds.includes(o.plate_type) && $("market-type").value !== o.plate_type) {
    $("market-type").value = o.plate_type;
    marketUi.year = ALL_YEARS;
    marketUi.month = null;
    marketUi.eventKey = null;
    marketUi.events = {};
    syncMarketCatWrap();
    syncGroupOptions();
    await loadMarket({ force: true, timeline: true });
  }
  if (o.category_id != null && $("market-category")) {
    $("market-category").value = String(o.category_id);
    syncMarketCatWrap();
    await loadMarket({ force: true, timeline: true });
  }
  if (o.digits != null) {
    const d = String(o.digits);
    $("market-digits").value = ["1", "2", "3", "4", "5"].includes(d) ? d : "";
    await loadMarket({ force: true, timeline: true });
  }
  const channels = ["live", "electronic"];
  const patterns = BOOK_PATTERNS;
  let sliceChanged = false;
  if (channels.includes(o.channel) && marketUi.channelPick !== o.channel) {
    marketUi.channelPick = o.channel;
    sliceChanged = true;
  }
  if (patterns.includes(o.pattern) && marketUi.patternPick !== o.pattern) {
    marketUi.patternPick = o.pattern;
    sliceChanged = true;
  }
  if (sliceChanged) {
    marketUi.hidden = new Set();
    marketUi.eventKey = null;
    marketUi.events = {};
    await loadMarket({ force: true, timeline: true });
  }
  if (o.group_by && groups.includes(o.group_by)) {
    syncGroupOptions();
    const opt = $("usage-group").querySelector(`option[value="${o.group_by}"]`);
    if (!opt || opt.disabled) return { ok: false, error: t("ai_err_market_group") };
    $("usage-group").value = o.group_by;
    marketUi.hidden = new Set();
  }
  if (o.metric === "aed" || o.metric === "n") setMetric(o.metric);
  if (o.year != null && o.year !== "") {
    const years = (marketUi.tl && marketUi.tl.years) || [];
    const want = Number(o.year);
    if (!years.some((y) => y.year === want)) return { ok: false, error: t("ai_err_market_year") };
    marketUi.year = want;
    marketUi.month = null;
    marketUi.eventKey = null;
    marketUi.hidden = new Set();
    await loadMarket({ force: true, timeline: false });
  }
  if (o.month != null && o.month !== "") {
    if (marketUi.year === ALL_YEARS) return { ok: false, error: t("ai_err_market_month") };
    marketUi.month = Number(o.month);
    marketUi.eventKey = null;
    renderTimeline();
  }
  await loadSeries();
  return {
    ok: true,
    result: {
      plate_type: marketKind(),
      digits: marketDigits() || null,
      category_id: marketCategory() || null,
      channel: marketUi.channelPick,
      pattern: marketUi.patternPick,
      year: marketUi.year === ALL_YEARS ? "all" : marketUi.year,
      month: marketUi.month,
      group_by: $("usage-group").value,
      metric: metricValue(),
    },
  };
}

async function estimateFromApp(number, plateType, categoryId, targetDate) {
  const kinds = ["private", "classic", "motorcycle"];
  const type = kinds.includes(plateType) ? plateType : $("plate-type") ? $("plate-type").value : "private";
  showTab("value");
  $("plate-type").value = type;
  setSkin(type);
  if (type === "private" && categoryId != null && categoryId !== "") {
    const sel = $("category");
    // The list is built from unsold stock; a category priced from the sold book may not be in it.
    if (![...sel.options].some((o) => o.value === String(categoryId))) {
      const opt = document.createElement("option");
      opt.value = String(categoryId);
      opt.textContent = I18n.categoryTitle(Number(categoryId), "");
      sel.appendChild(opt);
    }
    sel.value = String(categoryId);
    $("plate-cat-chip").textContent = String(categoryId);
  }
  if (targetDate != null && targetDate !== "") {
    if (!setEstimateDate(targetDate)) return { ok: false, error: t("err_date_range") };
  }
  const typed = String(number == null ? "" : number).replace(/\D/g, "").slice(0, 5);
  const n = typed
    ? setEstimateNumber(typed)
    : String(($("plate-number") && $("plate-number").value) || "").replace(/\D/g, "").slice(0, 5);
  if (!n) {
    const focus = $("plate-number");
    if (focus) focus.focus();
    return {
      ok: true,
      result: {
        opened: true,
        plate_type: type,
        category_id: type === "private" && $("category") ? Number($("category").value) : null,
        target_date: currentEstimateDate() || null,
      },
    };
  }
  const cat =
    type === "classic" ? 0 : type === "motorcycle" ? 1 : categoryId != null ? Number(categoryId) : Number($("category").value);
  try {
    await valuePlate(n, type, cat);
  } catch (err) {
    return { ok: false, error: (err && err.message) || t("err_value") };
  }
  // The three sources load right after the estimate; give them a moment so the chat card can show your price.
  if (sourcesPending) await Promise.race([sourcesPending, new Promise((r) => setTimeout(r, 4000))]);
  const d = lastEstimate;
  return {
    ok: true,
    result: d
      ? {
          plate: d.plate,
          plate_type: d.plate_type,
          category_id: d.category_id,
          mid: d.mid,
          low: d.low,
          high: d.high,
          status: d.status,
          target_date: d.as_of ? d.as_of.date : null,
          as_of_mid: d.as_of ? d.as_of.mid : null,
          your: yourForCard(),
        }
      : {},
  };
}

/** Plate AI: the same as clicking Light or Dark in the top bar. */
function setTheme(theme) {
  const next = theme === "night" ? "night" : "paper";
  const btn = document.querySelector(`.theme-seg[data-theme="${next}"]`);
  if (btn) btn.click();
  else {
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch (e) {
      /* ignore */
    }
    applyTheme();
  }
  return { ok: true, result: { theme: next } };
}

function setLanguage(lang) {
  const next = lang === "ar" ? "ar" : "en";
  if (I18n.get() !== next) {
    I18n.set(next);
    refreshLang();
  }
  return { ok: true, result: { lang: I18n.get() } };
}

/* ------------------------------------------------------------------ */
/* Compare tab                                                         */
/* ------------------------------------------------------------------ */

const compareUi = {
  a: { mode: "year", year: null, auction: null, channel: null },
  b: { mode: "year", year: null, auction: null, channel: null },
  data: null,
  catalog: null,
  catalogKind: null,
  years: null,
  loadSeq: 0,
  seeded: false,
};

function sideOut(s) {
  const out = {};
  if (s.mode === "year" && s.year != null) out.year = Number(s.year);
  if (s.mode === "auction" && s.auction) {
    const [y, n] = String(s.auction).split("-").map(Number);
    if (y && n != null) {
      out.year = y;
      out.auction = n;
    }
  }
  if (s.mode === "channel" && s.channel) out.channel = s.channel;
  return out;
}

function sideFromAction(raw) {
  const s = { mode: "year", year: null, auction: null, channel: null };
  if (!raw) return s;
  if (raw.auction != null && raw.year != null) {
    s.mode = "auction";
    s.auction = `${Number(raw.year)}-${Number(raw.auction)}`;
  } else if (raw.channel) {
    s.mode = "channel";
    s.channel = raw.channel;
  } else if (raw.year != null) {
    s.mode = "year";
    s.year = Number(raw.year);
  }
  return s;
}

function compareStateForUi() {
  if (!$("compare-type")) return null;
  return {
    plate_type: $("compare-type").value || "all",
    digits: $("compare-digits").value ? Number($("compare-digits").value) : null,
    pattern: $("compare-pattern").value || null,
    a: sideOut(compareUi.a),
    b: sideOut(compareUi.b),
    loaded: Boolean(compareUi.data),
  };
}

async function ensureCompareLists() {
  const kind = $("compare-type").value || "all";
  if (!compareUi.years) {
    try {
      const tl = await jget("/api/market/timeline?plate_type=all");
      compareUi.years = ((tl && tl.years) || []).map((y) => y.year).sort((a, b) => b - a);
    } catch (e) {
      compareUi.years = [];
    }
  }
  if (!compareUi.catalog || compareUi.catalogKind !== kind) {
    try {
      const cat = await jget(`/api/market/auctions?plate_type=${encodeURIComponent(kind)}`);
      compareUi.catalog = (cat && cat.auctions) || [];
      compareUi.catalogKind = kind;
    } catch (e) {
      compareUi.catalog = [];
      compareUi.catalogKind = kind;
    }
  }
}

function auctionOptionLabel(row) {
  const d = formatIsoShort(row.date);
  return t("auction_option", { n: row.auction_number, date: d, lots: Number(row.n || 0).toLocaleString() });
}

function formatIsoShort(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ""));
  if (!m) return String(iso || "");
  const mon = I18n.monthName(Number(m[2])).slice(0, 3);
  return I18n.isAr() ? `${Number(m[3])} ${I18n.monthName(Number(m[2]))} ${m[1]}` : `${Number(m[3])} ${mon} ${m[1]}`;
}

function fillComparePick(side) {
  const s = compareUi[side];
  const sel = document.querySelector(`.compare-pick[data-side="${side}"]`);
  const modeSel = document.querySelector(`.compare-mode[data-side="${side}"]`);
  if (!sel || !modeSel) return;
  modeSel.value = s.mode;
  let html = "";
  if (s.mode === "year") {
    const years = compareUi.years || [];
    if (s.year == null && years.length) s.year = side === "a" ? years[0] : years[1] != null ? years[1] : years[0];
    html = years.map((y) => `<option value="${y}">${y}</option>`).join("");
    sel.innerHTML = html;
    if (s.year != null) sel.value = String(s.year);
  } else if (s.mode === "auction") {
    const cat = compareUi.catalog || [];
    if (!s.auction && cat.length) {
      const pick = side === "a" ? cat[1] || cat[0] : cat[0];
      s.auction = `${pick.year}-${pick.auction_number}`;
    }
    html = cat.map((r) => `<option value="${r.year}-${r.auction_number}">${auctionOptionLabel(r)}</option>`).join("");
    sel.innerHTML = html;
    if (s.auction) sel.value = s.auction;
    if (sel.value !== s.auction && cat.length) s.auction = sel.value;
  } else {
    if (!s.channel) s.channel = side === "a" ? "live" : "electronic";
    html = ["live", "electronic"].map((c) => `<option value="${c}">${I18n.channel(c)}</option>`).join("");
    sel.innerHTML = html;
    sel.value = s.channel;
  }
}

function readComparePick(side) {
  const s = compareUi[side];
  const sel = document.querySelector(`.compare-pick[data-side="${side}"]`);
  if (!sel) return;
  if (s.mode === "year") s.year = sel.value ? Number(sel.value) : null;
  else if (s.mode === "auction") s.auction = sel.value || null;
  else s.channel = sel.value || null;
}

function compareSideTitle(summary) {
  if (!summary) return "";
  const side = summary.side || {};
  const bits = [];
  if (side.auction != null) bits.push(t("side_auction", { n: side.auction, year: side.year }));
  else if (side.year != null) bits.push(String(side.year));
  if (side.channel) bits.push(I18n.channel(side.channel));
  return bits.join(" · ") || t("all_years");
}

function renderCompareSide(side, s) {
  const title = $(`compare-title-${side}`);
  const box = $(`compare-kpis-${side}`);
  if (!title || !box) return;
  title.textContent = compareSideTitle(s);
  if (!s || !s.n_sales) {
    box.innerHTML = kpiCell(t("kpi_sales"), "0", t("compare_empty_side"), "sales");
    return;
  }
  const span = s.date_first && s.date_last ? `${formatIsoShort(s.date_first)} - ${formatIsoShort(s.date_last)}` : "";
  box.innerHTML =
    kpiCell(t("kpi_sales"), Number(s.n_sales).toLocaleString(), I18n.auctionCount(s.n_auctions), "sales") +
    kpiCell(t("kpi_total"), aed(s.total), span, "money") +
    kpiCell(t("kpi_mean"), aed(s.mean), s.top && s.top[0] ? t("compare_top", { plate: s.top[0].plate_number, v: aed(s.top[0].sale_value) }) : "", "estimate");
}

// Side A against side B as two short bars on one scale (A emerald, B sand, like the side strips).
function deltaPair(a, b, isMoney) {
  const va = Number(a);
  const vb = Number(b);
  if (!Number.isFinite(va) || !Number.isFinite(vb)) return "";
  const top = Math.max(Math.abs(va), Math.abs(vb), 1);
  const fmt = (v) => (isMoney ? Charts.moneyShort(v) : Math.round(v).toLocaleString("en-AE"));
  const row = (side, v) =>
    `<span class="is-${side}"><em>${t("side_" + side).split(" ").pop()}</em><i><b style="width:${Math.max(2, Math.round((Math.abs(v) / top) * 100))}%"></b></i><bdi>${fmt(v)}</bdi></span>`;
  return `<div class="delta-pair" aria-hidden="true">${row("a", va)}${row("b", vb)}</div>`;
}

function deltaCell(label, d, isMoney, a, b) {
  if (!d) return "";
  const abs = Number(d.abs || 0);
  const sign = abs > 0 ? "+" : abs < 0 ? "\u2212" : "";
  const shown = isMoney ? aed(Math.abs(abs)) : Math.abs(abs).toLocaleString("en-AE");
  const cls = abs > 0 ? "is-up" : abs < 0 ? "is-down" : "";
  const pct = d.pct == null || !Number.isFinite(Number(d.pct)) ? null : Number(d.pct);
  const pctText =
    pct == null
      ? ""
      : `<p class="delta-pct"><span aria-hidden="true">${pct > 0 ? "\u25B2" : pct < 0 ? "\u25BC" : "\u2022"}</span> ${t("compare_pct", {
          pct: `\u2066${pct > 0 ? "+" : pct < 0 ? "\u2212" : ""}${Math.abs(pct).toLocaleString("en-AE", { maximumFractionDigits: 1 })}%\u2069`,
        })}</p>`;
  return `<div class="kpi delta ${cls}">
    <p class="kpi-label">${label}</p>
    <p class="kpi-value"><bdi>${sign}${shown}</bdi></p>
    ${pctText}
    ${a != null && b != null ? deltaPair(a, b, isMoney) : ""}
  </div>`;
}

function renderCompareCharts() {}

function renderCompare(data) {
  compareUi.data = data;
  const note = $("compare-note");
  if (!data) {
    renderCompareSide("a", null);
    renderCompareSide("b", null);
    $("compare-deltas").innerHTML = "";
    renderCompareCharts(null);
    return;
  }
  renderCompareSide("a", data.a);
  renderCompareSide("b", data.b);
  const d = data.deltas || {};
  const sa = data.a || {};
  const sb = data.b || {};
  $("compare-deltas").innerHTML =
    deltaCell(t("kpi_sales"), d.n_sales, false, sa.n_sales, sb.n_sales) +
    deltaCell(t("kpi_total"), d.total, true, sa.total, sb.total) +
    deltaCell(t("kpi_mean"), d.mean, true, sa.mean, sb.mean);
  const shared = [];
  if (data.plate_type && data.plate_type !== "all") shared.push(I18n.kind(data.plate_type));
  if (data.digits) shared.push(I18n.digitsLabel(data.digits));
  if (data.pattern) shared.push(I18n.pattern(data.pattern));
  note.textContent = t("compare_note", {
    a: compareSideTitle(data.a),
    b: compareSideTitle(data.b),
    shared: shared.length ? shared.join(" · ") : I18n.kind("all"),
  });
  renderCompareCharts(data);
}

async function seedCompare() {
  if (!$("compare-type")) return;
  await ensureCompareLists();
  if (!compareUi.seeded) {
    compareUi.seeded = true;
    applyComparePreset("years");
    return;
  }
  await loadCompare();
}

async function loadCompare() {
  if (!$("compare-type")) return;
  const seq = ++compareUi.loadSeq;
  await ensureCompareLists();
  if (seq !== compareUi.loadSeq) return;
  fillComparePick("a");
  fillComparePick("b");
  const a = sideOut(compareUi.a);
  const b = sideOut(compareUi.b);
  if (!Object.keys(a).length || !Object.keys(b).length) {
    renderCompare(null);
    $("compare-note").textContent = t("compare_pick_two");
    return;
  }
  const body = {
    plate_type: $("compare-type").value || "all",
    digits: $("compare-digits").value ? Number($("compare-digits").value) : null,
    pattern: $("compare-pattern").value || null,
    a,
    b,
  };
  try {
    const data = await jpost("/api/market/compare", body);
    if (seq !== compareUi.loadSeq) return;
    renderCompare(data);
    if (typeof Assistant !== "undefined" && Assistant.onState) Assistant.onState();
  } catch (err) {
    if (seq !== compareUi.loadSeq) return;
    renderCompare(null);
    $("compare-note").textContent = err.message || t("err_market");
    if (typeof Assistant !== "undefined" && Assistant.onState) Assistant.onState();
  }
}

function applyComparePreset(name) {
  const years = compareUi.years || [];
  const cat = compareUi.catalog || [];
  if (name === "years") {
    const y = new Date().getFullYear();
    const cur = years.includes(y) ? y : years[0];
    const prev = years.includes(cur - 1) ? cur - 1 : years[1] != null ? years[1] : cur;
    compareUi.a = { mode: "year", year: prev, auction: null, channel: null };
    compareUi.b = { mode: "year", year: cur, auction: null, channel: null };
  } else if (name === "channels") {
    compareUi.a = { mode: "channel", year: null, auction: null, channel: "live" };
    compareUi.b = { mode: "channel", year: null, auction: null, channel: "electronic" };
  } else if (name === "auctions" && cat.length >= 2) {
    compareUi.a = { mode: "auction", year: null, auction: `${cat[1].year}-${cat[1].auction_number}`, channel: null };
    compareUi.b = { mode: "auction", year: null, auction: `${cat[0].year}-${cat[0].auction_number}`, channel: null };
  } else if (name === "swap") {
    const tmp = compareUi.a;
    compareUi.a = compareUi.b;
    compareUi.b = tmp;
  }
  loadCompare();
}

function bindCompare() {
  if (!$("compare-type")) return;
  ["compare-type", "compare-digits", "compare-pattern"].forEach((id) =>
    $(id).addEventListener("change", () => {
      if (id === "compare-type") {
        compareUi.catalog = null;
        if (compareUi.a.mode === "auction") compareUi.a.auction = null;
        if (compareUi.b.mode === "auction") compareUi.b.auction = null;
      }
      loadCompare();
    })
  );
  $("compare-filters").addEventListener("submit", (e) => e.preventDefault());
  document.querySelectorAll(".compare-mode").forEach((sel) =>
    sel.addEventListener("change", () => {
      const side = sel.dataset.side;
      compareUi[side].mode = sel.value;
      loadCompare();
    })
  );
  document.querySelectorAll(".compare-pick").forEach((sel) =>
    sel.addEventListener("change", () => {
      readComparePick(sel.dataset.side);
      loadCompare();
    })
  );
  document.querySelectorAll("[data-preset]").forEach((btn) => btn.addEventListener("click", () => applyComparePreset(btn.dataset.preset)));
  if ($("compare-swap")) $("compare-swap").addEventListener("click", () => applyComparePreset("swap"));
  document.querySelectorAll(".compare-open").forEach((btn) =>
    btn.addEventListener("click", () => {
      const side = sideOut(compareUi[btn.dataset.side]);
      openBook({
        plate_type: $("compare-type").value,
        digits: $("compare-digits").value,
        pattern: $("compare-pattern").value,
        year: side.year,
        auction: side.auction,
        channel: side.channel,
      });
    })
  );
}

async function compareFromApp(opts) {
  const o = opts || {};
  const kinds = ["private", "classic", "motorcycle", "all"];
  const patterns = ["", ...BOOK_PATTERNS];
  if (!$("compare-type")) return { ok: false, error: t("err_market") };
  if (o.plate_type && kinds.includes(o.plate_type)) $("compare-type").value = o.plate_type;
  if (o.digits !== undefined) $("compare-digits").value = o.digits != null && o.digits !== "" ? String(o.digits) : "";
  if (o.pattern !== undefined) $("compare-pattern").value = o.pattern && patterns.includes(o.pattern) ? o.pattern : "";
  if (o.a) compareUi.a = sideFromAction(o.a);
  if (o.b) compareUi.b = sideFromAction(o.b);
  compareUi.catalog = null;
  // The first visit to Compare seeds "last year vs this year" after an await. Plate AI already
  // chose both sides, so mark it seeded or that default overwrites them and cancels this load.
  compareUi.seeded = true;
  compareUi.data = null;
  showTab("compare");
  await loadCompare();
  if (!compareUi.data) await loadCompare(); // a load that started on tab open finished last: run ours again
  const d = compareUi.data;
  if (!d) return { ok: false, error: $("compare-note").textContent || t("err_market") };
  return {
    ok: true,
    result: {
      a: { label: compareSideTitle(d.a), n_sales: d.a.n_sales, mean: d.a.mean, total: d.a.total },
      b: { label: compareSideTitle(d.b), n_sales: d.b.n_sales, mean: d.b.mean, total: d.b.total },
      deltas: d.deltas,
    },
  };
}

/* ------------------------------------------------------------------ */
/* Preferences                                                         */
/* ------------------------------------------------------------------ */

function prefsPanelOpen() {
  return $("prefs-panel") && !$("prefs-panel").hidden;
}

function togglePrefsPanel(force) {
  const panel = $("prefs-panel");
  const btn = $("prefs-btn");
  if (!panel || !btn) return;
  const open = force === undefined ? panel.hidden : Boolean(force);
  panel.hidden = !open;
  btn.setAttribute("aria-expanded", open ? "true" : "false");
  btn.classList.toggle("is-on", open);
  if (open) fillPrefsPanel();
}

function fillPrefsCategories() {
  const sel = $("prefs-category");
  if (!sel || !lastMeta) return;
  const keep = sel.value;
  sel.innerHTML =
    `<option value="">${t("any")}</option>` +
    lastMeta.categories.map((c) => `<option value="${c.category_id}">${I18n.categoryTitle(c.category_id, c.category_title)}</option>`).join("");
  sel.value = keep;
}

function fillPrefsPanel() {
  if (typeof Prefs === "undefined" || !$("prefs-panel")) return;
  const p = Prefs.get();
  fillPrefsCategories();
  $("prefs-kind").value = p.kind || "";
  $("prefs-digits").value = p.digits ? String(p.digits) : "";
  $("prefs-category").value = p.category_id ? String(p.category_id) : "";
  $("prefs-category-wrap").hidden = Boolean(p.kind) && p.kind !== "private";
  $("prefs-budget").value = p.budget_aed ? Number(p.budget_aed).toLocaleString("en-AE") : "";
  const b = estimateDateBounds();
  $("prefs-date").min = b.min;
  $("prefs-date").max = b.max;
  $("prefs-date").value = p.target_date || "";
  $("prefs-auto").checked = Prefs.autoOn();
  const chips = $("prefs-pattern-chips");
  chips.innerHTML = Prefs.PATTERNS.map(
    (id) =>
      `<button type="button" class="prefs-chip${(p.patterns || []).includes(id) ? " is-on" : ""}" data-pat="${id}">${I18n.pattern(id)}</button>`
  ).join("");
  chips.querySelectorAll(".prefs-chip").forEach((chip) => chip.addEventListener("click", () => chip.classList.toggle("is-on")));
  renderPrefsSaved();
}

function renderPrefsSaved() {
  const el = $("prefs-saved");
  if (!el || typeof Prefs === "undefined") return;
  const p = Prefs.get();
  if (Prefs.isEmpty()) {
    el.textContent = t("prefs_none");
    $("prefs-btn").classList.remove("has-prefs");
    return;
  }
  $("prefs-btn").classList.add("has-prefs");
  const bits = [];
  if (p.kind) bits.push(I18n.kind(p.kind));
  if (p.digits) bits.push(I18n.digitsLabel(p.digits));
  if (p.patterns && p.patterns.length) bits.push(p.patterns.map((x) => I18n.pattern(x)).join(", "));
  if (p.category_id) bits.push(t("category_n", { n: p.category_id }));
  if (p.budget_aed) bits.push(aed(p.budget_aed));
  if (p.target_date) bits.push(monthYearLabel(p.target_date));
  el.textContent = t("prefs_summary", { list: bits.join(" · ") });
}

function readPrefsPanel() {
  const pats = [...$("prefs-pattern-chips").querySelectorAll(".prefs-chip.is-on")].map((c) => c.dataset.pat);
  return {
    kind: $("prefs-kind").value || null,
    digits: $("prefs-digits").value ? Number($("prefs-digits").value) : null,
    patterns: pats,
    category_id: $("prefs-category").value ? Number($("prefs-category").value) : null,
    budget_aed: $("prefs-budget").value ? Number($("prefs-budget").value.replace(/[^\d]/g, "")) : null,
    target_date: $("prefs-date").value || null,
  };
}

function currentTabName() {
  return document.querySelector(".tab.is-on")?.dataset.tab || "market";
}

// Apply saved preferences onto one tab, through the same setters the UI and the assistant use.
async function applyPrefs(tab) {
  if (typeof Prefs === "undefined" || Prefs.isEmpty()) return { ok: false, error: t("prefs_none") };
  const p = Prefs.get();
  const name = APP_TABS.includes(tab) ? tab : currentTabName();
  const searchKind = p.kind || "all";
  const estimateKind = p.kind && p.kind !== "all" ? p.kind : null;
  if (name === "market") {
    await filterMarket({ plate_type: p.kind || undefined, digits: p.digits ?? undefined, pattern: Prefs.toMarketPattern(p.patterns) || undefined });
  } else if (name === "available") {
    await searchUnsold({ plate_type: searchKind, digits: p.digits ?? null });
  } else if (name === "book") {
    await searchSold({
      plate_type: searchKind,
      digits: p.digits ?? null,
      pattern: Prefs.toMarketPattern(p.patterns) || null,
      category_id: searchKind === "private" ? p.category_id ?? null : null,
    });
  } else if (name === "value") {
    showTab("value");
    if (estimateKind) {
      $("plate-type").value = estimateKind;
      setSkin(estimateKind);
    }
    if (p.category_id && $("plate-type").value === "private") {
      $("category").value = String(p.category_id);
      $("plate-cat-chip").textContent = String(p.category_id);
    }
    if (p.target_date) setEstimateDate(p.target_date);
  } else if (name === "compare") {
    if ($("compare-type") && p.kind) $("compare-type").value = p.kind;
    if ($("compare-digits")) $("compare-digits").value = p.digits ? String(p.digits) : "";
    if ($("compare-pattern")) $("compare-pattern").value = Prefs.toMarketPattern(p.patterns) || "";
    compareUi.catalog = null;
    showTab("compare");
    await loadCompare();
  } else if (name === "pattern") {
    showTab("pattern");
    const api = typeof PatternPlan !== "undefined" ? PatternPlan.api : null;
    if (api) {
      const st = api.getState() || {};
      if (p.kind && !st.kind) api.setKind(p.kind);
      if (p.patterns && p.patterns.length && !(st.prefer || []).length) api.setPrefer(p.patterns);
      if (p.budget_aed && !st.target_aed && p.budget_aed >= 50000) api.setTarget(p.budget_aed);
      if (p.target_date && !st.auction_date) api.setDate(p.target_date);
      try {
        api.gotoStep(api.firstIncompleteStep());
      } catch (e) {
        /* keep step */
      }
    }
  }
  Prefs.markApplied(name);
  return { ok: true, result: { tab: name, prefs: Prefs.summary() } };
}

// Once per tab per session, when the toggle is on. Returns true when it took over the tab's load.
function autoApplyPrefs(tab) {
  if (typeof Prefs === "undefined" || !Prefs.autoOn() || Prefs.isEmpty()) return false;
  if (!["market", "available", "book", "value", "compare"].includes(tab)) return false;
  if (Prefs.wasApplied(tab)) return false;
  Prefs.markApplied(tab);
  if (tab === "value") {
    const p = Prefs.get();
    const kind = p.kind && p.kind !== "all" ? p.kind : null;
    if (kind && !$("plate-number").value) {
      $("plate-type").value = kind;
      setSkin(kind);
    }
    if (p.category_id && $("plate-type").value === "private") {
      $("category").value = String(p.category_id);
      $("plate-cat-chip").textContent = String(p.category_id);
    }
    if (p.target_date && !$("estimate-date").value) setEstimateDate(p.target_date);
    return false;
  }
  if (tab === "compare") {
    const p = Prefs.get();
    if (p.kind) $("compare-type").value = p.kind;
    if (p.digits) $("compare-digits").value = String(p.digits);
    const mp = Prefs.toMarketPattern(p.patterns);
    if (mp) $("compare-pattern").value = mp;
    return false;
  }
  // Data tabs: the apply call runs the load itself.
  setTimeout(() => applyPrefs(tab), 0);
  return true;
}

function prefsSaveFromApp(partial) {
  if (typeof Prefs === "undefined") return { ok: false, error: t("err_boot", { msg: "prefs" }) };
  const before = Prefs.summary();
  const after = Prefs.set(partial || {}, true);
  if (JSON.stringify(Prefs.summary()) === JSON.stringify(before) && Prefs.isEmpty()) {
    return { ok: false, error: t("prefs_nothing") };
  }
  if (prefsPanelOpen()) fillPrefsPanel();
  renderPrefsSaved();
  return { ok: true, result: { prefs: Prefs.summary(), saved_at: after.saved_at } };
}

function prefsClearFromApp() {
  if (typeof Prefs === "undefined") return { ok: false, error: t("err_boot", { msg: "prefs" }) };
  Prefs.clear();
  if (prefsPanelOpen()) fillPrefsPanel();
  renderPrefsSaved();
  return { ok: true, result: { prefs: {} } };
}

function bindPrefs() {
  if (!$("prefs-btn") || typeof Prefs === "undefined") return;
  $("prefs-btn").addEventListener("click", () => togglePrefsPanel());
  document.addEventListener("click", (e) => {
    if (!prefsPanelOpen()) return;
    const wrap = document.querySelector(".prefs-wrap");
    if (wrap && !wrap.contains(e.target)) togglePrefsPanel(false);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && prefsPanelOpen()) togglePrefsPanel(false);
  });
  $("prefs-kind").addEventListener("change", () => {
    const k = $("prefs-kind").value;
    $("prefs-category-wrap").hidden = Boolean(k) && k !== "private";
  });
  $("prefs-budget").addEventListener("input", (e) => {
    const digits = e.target.value.replace(/[^\d]/g, "");
    e.target.value = digits ? Number(digits).toLocaleString("en-AE") : "";
  });
  $("prefs-auto").addEventListener("change", () => Prefs.setAuto($("prefs-auto").checked));
  $("prefs-save").addEventListener("click", () => {
    Prefs.set(readPrefsPanel(), false);
    Prefs.setAuto($("prefs-auto").checked);
    fillPrefsPanel();
    flashPrefs(t("prefs_saved_flash"));
  });
  $("prefs-apply").addEventListener("click", async () => {
    Prefs.set(readPrefsPanel(), false);
    Prefs.setAuto($("prefs-auto").checked);
    fillPrefsPanel();
    const out = await applyPrefs(currentTabName());
    flashPrefs(out.ok ? t("prefs_applied_flash", { tab: t("tab_" + ({ pattern: "strategy", value: "estimate", book: "sales", available: "unsold" }[out.result.tab] || out.result.tab)) }) : out.error);
    togglePrefsPanel(false);
  });
  $("prefs-clear").addEventListener("click", () => {
    Prefs.clear();
    fillPrefsPanel();
    flashPrefs(t("prefs_cleared_flash"));
  });
  renderPrefsSaved();
}

function flashPrefs(msg) {
  const el = $("prefs-saved");
  if (!el) return;
  el.textContent = msg;
  el.classList.add("is-flash");
  setTimeout(() => el.classList.remove("is-flash"), 1400);
}

const App = {
  showTab,
  getUiState,
  aed,
  valuePlate,
  searchUnsold,
  searchSold,
  filterMarket,
  estimate: estimateFromApp,
  setLanguage,
  setTheme,
  compare: compareFromApp,
  prefsSave: prefsSaveFromApp,
  prefsApply: applyPrefs,
  prefsClear: prefsClearFromApp,
};

async function boot() {
  I18n.init();
  if (typeof Marks !== "undefined") Marks.paint();
  document.body.classList.add("tab-market");
  bindLang();
  bindTabs();
  bindNavGroups();
  bindBooks();
  bindTheme();
  bindSaleModal();
  bindCompare();
  bindPrefs();
  if (typeof Session !== "undefined" && Session.bindChrome) Session.bindChrome();
  loadRecentSales();
  const recentWrap = $("value-recent-cards");
  if (recentWrap) {
    recentWrap.addEventListener("click", (e) => {
      const card = e.target.closest("[data-recent-n]");
      if (!card) return;
      const n = card.getAttribute("data-recent-n");
      const kind = card.getAttribute("data-recent-kind") || "private";
      const cat = card.getAttribute("data-recent-cat");
      if ($("plate-type")) $("plate-type").value = kind;
      setSkin(kind);
      if (kind === "private" && $("category") && cat) {
        $("category").value = cat;
        $("plate-cat-chip").textContent = cat;
      }
      if ($("plate-number")) $("plate-number").value = n;
      syncDigitClass();
      valuePlate(n, kind, cat);
    });
  }
  const meta = await jget("/api/meta");
  lastMeta = meta;
  fillCategories(meta.categories);
  renderBookHeader(meta);
  renderFooter(meta);
  if (!autoApplyPrefs("market")) loadMarket();

  $("plate-type").addEventListener("change", () => setSkin($("plate-type").value));
  $("category").addEventListener("change", () => {
    if ($("plate-type").value === "private") {
      $("plate-cat-chip").textContent = $("category").value;
    }
  });
  $("plate-number").addEventListener("input", (e) => {
    e.target.value = e.target.value.replace(/\D/g, "").slice(0, 5);
    syncDigitClass();
  });
  if ($("estimate-date")) {
    const b = estimateDateBounds();
    $("estimate-date").min = b.min;
    $("estimate-date").max = b.max;
    $("estimate-date").addEventListener("change", () => {
      // A result is on screen: re-price for the new date without another click.
      if (!lastEstimate) return;
      const n = $("plate-number").value.trim();
      if (!n) return;
      const type = $("plate-type").value;
      const cat = type === "classic" ? 0 : type === "motorcycle" ? 1 : $("category").value;
      valuePlate(n, type, cat).catch(() => {});
    });
  }
  $("value-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const n = $("plate-number").value.trim();
    if (!n) return;
    const type = $("plate-type").value;
    const cat = type === "classic" ? 0 : type === "motorcycle" ? 1 : $("category").value;
    valuePlate(n, type, cat).catch(() => {});
  });
  $("book-filters").addEventListener("submit", (e) => {
    e.preventDefault();
    resetPage();
  });
  ["book-type", "book-digits", "book-channel", "book-pattern", "book-sort"].forEach((id) =>
    $(id).addEventListener("change", () => {
      if (id === "book-type") $("book-category").value = "";
      resetPage();
    })
  );
  $("market-type").addEventListener("change", () => {
    marketUi.year = ALL_YEARS;
    marketUi.month = null;
    marketUi.eventKey = null;
    marketUi.events = {};
    marketUi.hidden = new Set();
    syncMarketCatWrap();
    syncGroupOptions();
    loadMarket({ force: true, timeline: true });
  });
  $("market-digits").addEventListener("change", () => {
    marketUi.hidden = new Set();
    marketUi.eventKey = null;
    marketUi.events = {};
    loadMarket({ force: true, timeline: true });
  });
  if ($("market-category")) {
    $("market-category").addEventListener("change", () => {
      marketUi.hidden = new Set();
      marketUi.eventKey = null;
      marketUi.events = {};
      loadMarket({ force: true, timeline: true });
    });
  }
  ["market-pattern", "market-channel"].forEach((id) => {
    if (!$(id)) return;
    $(id).addEventListener("change", () => {
      marketUi.patternPick = $("market-pattern") ? $("market-pattern").value : "";
      marketUi.channelPick = $("market-channel") ? $("market-channel").value : "";
      loadMarket({ force: true, timeline: true });
    });
  });
  ["market-price-min", "market-price-max"].forEach((id) => {
    if (!$(id)) return;
    $(id).addEventListener("change", () => {
      marketUi.priceMin = $("market-price-min") && $("market-price-min").value ? Number($("market-price-min").value) : null;
      marketUi.priceMax = $("market-price-max") && $("market-price-max").value ? Number($("market-price-max").value) : null;
      loadMarket({ force: true, timeline: true });
    });
  });
  $("market-filters").addEventListener("submit", (e) => e.preventDefault());
  if ($("market-clear")) $("market-clear").addEventListener("click", clearMarketSlice);
  $("usage-group").addEventListener("change", () => {
    marketUi.hidden = new Set();
    loadSeries();
  });
  $("usage-metric").addEventListener("change", () => renderUsage());
  $("usage-year").addEventListener("change", () => selectYear($("usage-year").value));
  if ($("usage-reset")) $("usage-reset").addEventListener("click", resetChartView);
  $("usage-month").addEventListener("change", () => {
    const v = $("usage-month").value;
    marketUi.month = v ? Number(v) : null;
    marketUi.eventKey = null;
    renderTimeline();
    loadSeries();
  });
  $("book-q").addEventListener("input", (e) => {
    e.target.value = e.target.value.replace(/\D/g, "").slice(0, 5);
    clearTimeout($("book-q")._npTimer);
    $("book-q")._npTimer = setTimeout(resetPage, 220);
  });
  $("book-auction").addEventListener("input", (e) => {
    e.target.value = e.target.value.replace(/\D/g, "").slice(0, 4);
    clearTimeout($("book-auction")._npTimer);
    $("book-auction")._npTimer = setTimeout(resetPage, 220);
  });
  $("book-year").addEventListener("input", (e) => {
    e.target.value = e.target.value.replace(/\D/g, "").slice(0, 4);
    clearTimeout($("book-year")._npTimer);
    $("book-year")._npTimer = setTimeout(resetPage, 220);
  });
  ["av-type", "av-digits", "av-category", "av-pattern"].forEach((id) => {
    if ($(id)) $(id).addEventListener("change", resetAv);
  });
  $("av-q").addEventListener("input", (e) => {
    e.target.value = e.target.value.replace(/\D/g, "").slice(0, 5);
    clearTimeout($("av-q")._npTimer);
    $("av-q")._npTimer = setTimeout(resetAv, 220);
  });
  $("prev-page").addEventListener("click", () => {
    state.offset = Math.max(0, state.offset - state.limit);
    loadLedger({ keepPage: true });
  });
  $("next-page").addEventListener("click", () => {
    if (state.offset + state.limit < state.total) {
      state.offset += state.limit;
      loadLedger({ keepPage: true });
    }
  });
  $("av-prev").addEventListener("click", () => {
    avState.offset = Math.max(0, avState.offset - avState.limit);
    loadAvailable({ keepPage: true });
  });
  $("av-next").addEventListener("click", () => {
    if (avState.offset + avState.limit < avState.total) {
      avState.offset += avState.limit;
      loadAvailable({ keepPage: true });
    }
  });

  bindKpiStrip($("market-kpis"), marketKpiGo);
  bindKpiStrip($("odesk-kpis"), odeskKpiGo);
  bindKpiStrip($("books-kpis"), booksKpiGo);
  bindKpiStrip($("odesk-mix-kpis"), mixKpiGo("odesk-mix"));
  bindKpiStrip($("books-mix-kpis"), mixKpiGo("books-mix"));
  const tops = $("top-sales-list");
  if (tops) {
    tops.addEventListener("click", (e) => {
      const row = e.target.closest(".top-row");
      if (!row) return;
      document.querySelector('[data-tab="value"]').click();
      valuePlate(row.dataset.n, row.dataset.t, row.dataset.c);
    });
  }
  const comboChips = $("combos-chips");
  if (comboChips) {
    comboChips.addEventListener("click", (e) => {
      const chip = e.target.closest("[data-combo-group]");
      if (!chip) return;
      comboUi.group = chip.dataset.comboGroup || "";
      renderCombos();
    });
  }
  const sideToggle = $("side-toggle");
  if (sideToggle) sideToggle.addEventListener("click", () => setSideOpen(!$("app-side").classList.contains("is-open")));
  const scrim = $("side-scrim");
  if (scrim) scrim.addEventListener("click", () => setSideOpen(false));

  let fitTimer = null;
  window.addEventListener("resize", () => {
    clearTimeout(fitTimer);
    fitTimer = setTimeout(() => {
      if ($("panel-market") && $("panel-market").classList.contains("is-on")) {
        if (marketUi.ov) {
          renderOverview(marketUi.ov);
          renderTimeline();
        }
        if (marketUi.series) renderUsage();
      }
      if ($("panel-books") && $("panel-books").classList.contains("is-on")) redrawBooks();
      if ($("panel-odesk") && $("panel-odesk").classList.contains("is-on") && odeskUi.data) renderOdesk(odeskUi.data);
      if ($("panel-book").classList.contains("is-on")) {
        if (syncLimit(state)) loadLedger();
        else applyRowFit(state);
      }
      if ($("panel-available").classList.contains("is-on")) {
        if (syncLimit(avState)) loadAvailable();
        else applyRowFit(avState);
      }
    }, 150);
  });
}

boot().catch((err) => {
  document.body.insertAdjacentHTML(
    "afterbegin",
    `<p style="background:#9f1d16;color:#fff;padding:8px 12px;font-family:monospace">${t("err_boot", { msg: err.message })}</p>`
  );
});
