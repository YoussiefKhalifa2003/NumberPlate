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

const FIT_TABS = ["book", "available", "pattern"];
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

function trendPct(tr) {
  if (!tr || tr.pct == null || !Number.isFinite(Number(tr.pct))) return "";
  return String(Math.abs(Math.round(Number(tr.pct))));
}

function trendSpark(years) {
  if (!years || years.length < 3) return "";
  const vals = years.map((y) => Number(y.median) || 0);
  const min = Math.min.apply(null, vals);
  const max = Math.max.apply(null, vals);
  const span = max - min || 1;
  const w = 88;
  const h = 36;
  const p = 4;
  const pts = years.map((y, i) => {
    const x = p + (i / (years.length - 1)) * (w - 2 * p);
    const yv = h - p - ((Number(y.median) - min) / span) * (h - 2 * p);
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
  const data = await jpost("/api/predict", body);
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
    season.median != null && !season.thin
      ? t("asof_season", {
          month: monthName,
          kind: I18n.kind(plateType),
          digits: I18n.digitsLabel(nDigits),
          med: aed(season.median),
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
    ? t("sig_sold_main", { n: String(sold.n_comps), med: sold.median != null ? aed(sold.median) : t("dash") })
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
    ? cal.season_median != null && cal.season_n >= 20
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

function plateFace(c, variant) {
  const kind = String(c.plate_type || "private").toLowerCase();
  const n = String(c.plate_number ?? "");
  const cat = catChip(c);
  const size = variant === "hero" ? "hero" : variant === "nano" ? "nano" : "mini";
  return `<div class="plate skin-${kind} ${size}" aria-hidden="true">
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
      <div class="plate-digits-ar">${n ? toSpacedEastern(n) : ""}</div>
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
  $("slip-mid").textContent = aed(data.mid);
  renderAsOf($("slip-asof"), data.as_of, data.plate_type, data.n_digits);
  renderForecast($("slip-forecast"), data.trend, data.plate_type, data.n_digits);
  renderSignals(data);
  $("slip-range").textContent = t("range_to", { low: aed(data.low), high: aed(data.high) });
  $("slip-conf").textContent = t(`conf_${data.confidence}`) || t("conf_low");
  const caveats = (data.caveats || []).map((c) => I18n.tx(c)).filter(Boolean);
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
  const n = (meta.n_sales || 0).toLocaleString();
  $("book-cite").textContent = t("book_cite", { n, min: meta.date_min, max: meta.date_max });
}

async function loadLedger() {
  const seq = ++state.seq;
  syncLimit(state);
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
    total: state.total.toLocaleString(),
  });
  $("sales-count").textContent = state.total
    ? t("sales_in_file", { n: state.total.toLocaleString(), kind, extra })
    : t("sales_none", { kind });
  $("prev-page").disabled = state.offset === 0;
  $("next-page").disabled = state.offset + state.limit >= state.total;
  $("ledger").classList.toggle("hide-kind", $("book-type").value !== "all");
  if (typeof Assistant !== "undefined" && Assistant.onState) Assistant.onState();
}

function resetAv() {
  avState.offset = 0;
  loadAvailable();
}

async function loadAvailable() {
  const seq = ++avState.seq;
  syncLimit(avState);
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
    total: avState.total.toLocaleString(),
  });
  $("av-count").textContent = avState.total
    ? t("unsold_in_file", { n: avState.total.toLocaleString(), kind: avKind })
    : t("unsold_none", { kind: avKind });
  $("av-prev").disabled = avState.offset === 0;
  $("av-next").disabled = avState.offset + avState.limit >= avState.total;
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

function marketSliceQuery(extra) {
  const extraIn = extra || {};
  const omitYear = extraIn.year === false;
  const rest = { ...extraIn };
  delete rest.year;
  const q = new URLSearchParams({ plate_type: marketKind(), ...rest });
  if (marketDigits()) q.set("digits", marketDigits());
  if (marketUi.channelPick) q.set("channel", marketUi.channelPick);
  if (marketUi.patternPick) q.set("pattern", marketUi.patternPick);
  if (marketUi.priceMin) q.set("price_min", String(marketUi.priceMin));
  if (marketUi.priceMax) q.set("price_max", String(marketUi.priceMax));
  if (marketUi.dateFrom) q.set("date_from", marketUi.dateFrom);
  if (marketUi.dateTo) q.set("date_to", marketUi.dateTo);
  if (!omitYear) {
    if (extraIn.year != null && extraIn.year !== false) q.set("year", String(extraIn.year));
    else if (marketUi.year && marketUi.year !== ALL_YEARS) q.set("year", String(marketUi.year));
  }
  return q;
}

function applyMarketSlice() {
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
  $("book-q").value = "";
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
  const ico =
    mark && typeof Marks !== "undefined"
      ? `<span class="mark mark-sm mark-${mark}" aria-hidden="true">${Marks.svg(mark)}</span>`
      : "";
  if (!opt || !opt.tone) {
    return `<div class="kpi${attrs ? " is-click" : ""}" ${attrs || ""}>
      <div class="kpi-head">${ico}<p class="kpi-label">${label}</p></div>
      <p class="kpi-value">${value}</p>
      ${sub ? `<p class="kpi-sub">${sub}</p>` : ""}
    </div>`;
  }
  const title = opt.title ? ` title="${String(opt.title).replace(/&/g, "&amp;").replace(/"/g, "&quot;")}"` : "";
  const glyph = mark && typeof Marks !== "undefined" ? Marks.svg(mark, "kpi-ico") : "";
  const foot = opt.foot
    ? `<p class="kpi-foot"><span>${opt.foot}</span>${trendGlyph(opt.dir)}</p>`
    : "";
  return `<div class="kpi has-tone${attrs ? " is-click" : ""}" data-tone="${opt.tone}"${title} ${attrs || ""}>
    ${glyph}
    <p class="kpi-value">${value}</p>
    <p class="kpi-label">${label}</p>
    ${sub ? `<p class="kpi-sub">${sub}</p>` : ""}
    ${foot}
  </div>`;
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
  return bits.filter(Boolean).join(" · ");
}

function marketSliced() {
  return marketKind() !== "all" || Boolean(marketDigits()) || Boolean(marketUi.channelPick) || Boolean(marketUi.patternPick) || Boolean(marketUi.priceMin) || Boolean(marketUi.priceMax) || Boolean(marketUi.dateFrom) || Boolean(marketUi.dateTo);
}

function clearMarketSlice() {
  $("market-type").value = "all";
  $("market-digits").value = "";
  if ($("market-pattern")) $("market-pattern").value = "";
  if ($("market-channel")) $("market-channel").value = "";
  if ($("market-price-min")) $("market-price-min").value = "";
  if ($("market-price-max")) $("market-price-max").value = "";
  if ($("market-date-from")) $("market-date-from").value = "";
  if ($("market-date-to")) $("market-date-to").value = "";
  marketUi.priceMin = null;
  marketUi.priceMax = null;
  marketUi.dateFrom = "";
  marketUi.dateTo = "";
  clearMarketPicks();
  marketUi.year = ALL_YEARS;
  marketUi.month = null;
  marketUi.eventKey = null;
  marketUi.events = {};
  marketUi.hidden = new Set();
  syncGroupOptions();
  loadMarket({ force: true, timeline: true });
}

function renderKpis(ov) {
  const clearBtn = $("market-clear");
  if (clearBtn) clearBtn.hidden = !marketSliced();
  const rec = ov.record;
  const salesY = yoyBits(ov, "n_pct");
  const totalY = yoyBits(ov, "total_pct");
  const medY = yoyBits(ov, "median_pct");
  const slice = marketSliceLabel();
  const range = ov.p10 && ov.p90 ? t("range_to", { low: aed(ov.p10), high: aed(ov.p90) }) : "";
  $("market-kpis").innerHTML = [
    kpiCell(
      t("kpi_sales"),
      (ov.n_sales || 0).toLocaleString("en-AE"),
      salesY ? (marketSliced() ? slice : salesY.note) : slice,
      "sales",
      "",
      { tone: "sales", foot: salesY ? salesY.foot : slice, dir: salesY && salesY.dir, title: salesY ? salesY.title : "" }
    ),
    kpiCell(
      t("kpi_total"),
      aed(ov.total),
      totalY ? totalY.note : "",
      "money",
      "",
      { tone: "money", foot: totalY ? totalY.foot : t("kpi_in_view"), dir: totalY && totalY.dir, title: totalY ? totalY.title : "" }
    ),
    kpiCell(
      t("kpi_typical"),
      aed(ov.median),
      range || t("kpi_typical_sub"),
      "price",
      "",
      { tone: "typical", foot: medY ? medY.foot : t("kpi_typical_sub"), dir: medY && medY.dir, title: medY ? medY.title : "" }
    ),
    kpiCell(
      t("kpi_record"),
      rec ? aed(rec.sale_value) : t("dash"),
      rec ? `${t("plate")} ${rec.plate_number}` : "",
      "estimate",
      rec ? `data-kpi="record" data-n="${rec.plate_number}" data-t="${rec.plate_type}" data-c="${rec.category_id}"` : "",
      { tone: "record", foot: rec ? prettyDate(rec.sale_date) : t("dash") }
    ),
    kpiCell(t("kpi_unsold"), (ov.n_unsold || 0).toLocaleString("en-AE"), t("kpi_unsold_sub"), "unsold", 'data-kpi="unsold"', { tone: "unsold", foot: t("kpi_unsold_foot") }),
  ].join("");
  renderTopSales(ov);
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
      const color = Charts.PALETTE[i % Charts.PALETTE.length];
      return `<button type="button" class="top-row" data-n="${r.plate_number}" data-t="${r.plate_type}" data-c="${r.category_id}">
        <span>${plateFace(r, "nano")}</span>
        <span>${prettyDate(r.sale_date)}</span>
        <strong>${aed(r.sale_value)}<i class="top-meter" aria-hidden="true"><b style="width:${pct}%;background:${color}"></b></i></strong>
      </button>`;
    })
    .join("");
}

function renderHoldout(ov) {
  const t2026 = ov.holdout && ov.holdout.test_2026;
  const el = $("market-holdout");
  if (t2026 && t2026.medae) {
    el.textContent = t("holdout", { err: aed(t2026.medae) });
  } else {
    el.textContent = "";
  }
}

function renderDigitCliff(ov) {
  const picked = marketDigits();
  const rows = (ov.by_digits || []).map((d, i) => {
    const id = String(d.n_digits);
    return {
      label: I18n.digitsLabel(d.n_digits),
      value: d.median,
      n: d.n,
      digits: d.n_digits,
      weak: d.n < 25,
      color: Charts.PALETTE[i % Charts.PALETTE.length],
      on: picked === id,
      off: Boolean(picked) && picked !== id,
    };
  });
  Charts.digitPlates($("chart-digits"), rows.map((row) => ({ ...row, median: row.value })), {
    on: picked,
    money: aed,
    face: (row) => plateFace({ plate_number: "1".repeat(Math.max(1, row.digits)), category_id: 1, plate_type: "private" }, "nano"),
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
}

function renderChannel(ov) {
  const ch = ov.channel || {};
  const live = ch.live || { n: 0, median: 0 };
  const elec = ch.electronic || { n: 0, median: 0 };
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
    onClick: onChannelClick,
  });
}

function onChannelClick(id) {
  marketUi.channelPick = marketUi.channelPick === id ? null : id;
  applyMarketSlice();
}

function renderPatterns(ov) {
  const picked = marketUi.patternPick || "";
  const rows = (ov.patterns || []).map((p, i) => ({
    id: p.id,
    label: I18n.pattern(p.id) || I18n.locLabel(p.label),
    sub: (p.examples || []).length ? t("eg", { list: p.examples.join(", ") }) : "",
    value: p.lift,
    n: p.n,
    color: Charts.PALETTE[(i + 2) % Charts.PALETTE.length],
    on: picked === p.id,
    off: Boolean(picked) && picked !== p.id,
  }));
  // The picked pattern may have no rows in this slice; keep it so it can be clicked off.
  if (picked && !rows.some((r) => r.id === picked)) {
    rows.push({ id: picked, label: I18n.pattern(picked), sub: "", value: 0, n: 0, on: true, off: false });
  }
  Charts.patternPlates($("chart-patterns"), (ov.patterns || []).map((p) => ({
    id: p.id,
    label: I18n.pattern(p.id) || I18n.locLabel(p.label),
    lift: p.lift,
    example: (p.examples || [])[0] || "1001",
  })), {
    on: picked,
    money: aed,
    face: (row) => plateFace({ plate_number: row.example, category_id: 1, plate_type: "private" }, "nano"),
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
    median: k.median,
    color: Charts.PALETTE[i % Charts.PALETTE.length],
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

function colorForKey(id) {
  const keys = (marketUi.series && marketUi.series.keys) || [];
  const idx = keys.findIndex((k) => k.id === id);
  return Charts.PALETTE[(idx < 0 ? 0 : idx) % Charts.PALETTE.length];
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
  const series = await jget("/api/market/series?" + q.toString());
  // A newer kind / digits / channel / pattern load started meanwhile: drop this one.
  if (seq !== marketUi.loadSeq) return;
  marketUi.series = series;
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
  // A median across every year is a blend of different markets, so skip it there.
  if (src.median) bits.push(t("typical_money", { money: aed(src.median) }));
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
            <span>${t("typical_money", { money: aed(a.median) })}</span>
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
  renderKpis(ov);
  renderHoldout(ov);
  renderDigitCliff(ov);
  renderChannel(ov);
  renderKinds(ov);
  renderPatterns(ov);
}

async function loadMarket(opts = {}) {
  const force = Boolean(opts.force);
  const refreshTl = opts.timeline !== false && (force || !marketUi.tl);
  if (!force && marketUi.ov && marketUi.tl) return;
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
    try {
      ov.ownership = await jget("/api/mulkiya/counts");
    } catch (e) {
      ov.ownership = null;
    }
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
    $("market-kpis").innerHTML = "";
    $("market-holdout").textContent = err.message || t("err_market");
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
    const data = await jget("/api/sold?sort=date&limit=4&mix=false");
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
  $("meta-range").textContent = `${meta.date_min} to ${meta.date_max}`;
  $("meta-count").textContent = t("footer_count", {
    unsold: (meta.n_unsold || 0).toLocaleString(),
    sold: meta.n_sales.toLocaleString(),
  });
  const t2026 = meta.holdout?.test_2026;
  if (t2026 && t2026.medae) {
    $("holdout-note").textContent = t("holdout", { err: aed(t2026.medae) });
  }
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
      if (typeof PatternPlan !== "undefined" && PatternPlan.refresh) PatternPlan.refresh();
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
  if ($("panel-market") && $("panel-market").classList.contains("is-on") && marketUi.ov) {
    renderOverview(marketUi.ov);
    renderUsage();
    renderTimeline();
    if (marketUi.eventKey) {
      const parts = String(marketUi.eventKey).split("-");
      fillEventDrawer(Number(parts[0]), Number(parts[1]));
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
  applyTheme();
}

/* Ownership books: the three ADTR extracts, read only. No amounts in those files. */
const booksUi = { seeded: false, offset: 0, limit: 25, total: 0, open: null, activity: null, facets: null, rows: null, lineYear: null, lineMonth: null, lineSeq: 0, storySeq: 0, seq: 0, story: null, checks: { digits: [], categories: [], patterns: [] }, storyMonth: "", yearA: "", yearB: "" };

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
  if (booksUi.storyMonth) params.set("months", booksUi.storyMonth);
  if (booksUi.yearA) params.set("year_a", booksUi.yearA);
  if (booksUi.yearB) params.set("year_b", booksUi.yearB);
  if (booksUi.checks.digits.length) params.set("digits", booksUi.checks.digits.join(","));
  if (booksUi.checks.categories.length) params.set("categories", booksUi.checks.categories.join(","));
  if (booksUi.checks.patterns.length) params.set("patterns", booksUi.checks.patterns.join(","));
  return params;
}

function renderStory(data) {
  booksUi.story = data;
  const head = data.headline || {};
  const busy = data.busiest_month || {};
  const year = data.busiest_year || {};
  const sign = (n) => (n > 0 ? `+${n}` : String(n ?? ""));
  const lead = $("books-story-lead");
  if (lead && head.month) {
    lead.textContent = t("books_growth_sentence", {
      month: I18n.monthName(head.month),
      a: Number(head.a || 0).toLocaleString("en-AE"),
      b: Number(head.b || 0).toLocaleString("en-AE"),
      ya: data.year_a,
      yb: data.year_b,
      pct: sign(head.pct),
      high: head.high_year,
      low: head.low_year,
    });
  }
  const busyLead = $("books-busy-lead");
  if (busyLead && busy.month) {
    busyLead.textContent = t("books_busy_sentence", {
      month: I18n.monthName(busy.month),
      year: busy.year,
      n: Number(busy.n || 0).toLocaleString("en-AE"),
    });
  }
  const insights = $("books-insights");
  if (insights) {
    const digits = data.digits || { counts: {}, top: "" };
    const pats = data.patterns || { counts: {}, top: "" };
    insights.innerHTML = [
      kpiCell(t("books_most_year"), year.year ? String(year.year) : t("dash"), year.n != null ? Number(year.n).toLocaleString("en-AE") : "", "market", "", { tone: "sales" }),
      kpiCell(t("books_most_month"), busy.month ? `${I18n.monthName(busy.month)} ${busy.year}` : t("dash"), busy.n != null ? Number(busy.n).toLocaleString("en-AE") : "", "compare", "", { tone: "typical" }),
      kpiCell(t("books_most_digits"), digits.top ? I18n.digitsLabel(digits.top) : t("dash"), [3, 4, 5].map((n) => `${n}: ${Number(digits.counts[n] || digits.counts[String(n)] || 0).toLocaleString("en-AE")}`).join(" · "), "own", "", { tone: "money" }),
      kpiCell(t("books_most_pattern"), pats.top ? I18n.pattern(pats.top) : t("dash"), pats.top ? Number(pats.counts[pats.top] || 0).toLocaleString("en-AE") : "", "approved", "", { tone: "unsold" }),
    ].join("");
  }
  const monthSel = $("books-story-month");
  const yearA = $("books-year-a");
  const yearB = $("books-year-b");
  if (monthSel && !monthSel.dataset.ready) {
    monthSel.innerHTML = `<option value="">${t("all_months")}</option>` + Array.from({ length: 12 }, (_, i) => `<option value="${i + 1}">${I18n.monthName(i + 1)}</option>`).join("");
    monthSel.dataset.ready = "1";
  }
  if (yearA && yearB) {
    const years = data.complete_years || [];
    const opts = years.map((y) => `<option value="${y}">${y}</option>`).join("");
    if (yearA.dataset.years !== years.join(",")) {
      yearA.innerHTML = opts;
      yearB.innerHTML = opts;
      yearA.dataset.years = years.join(",");
    }
    if (data.year_a) yearA.value = String(data.year_a);
    if (data.year_b) yearB.value = String(data.year_b);
  }
  const slope = $("books-slope");
  if (slope && Charts.slopeMonths) {
    Charts.slopeMonths(slope, data.growth || [], {
      years: data.complete_years || [],
      hot: head.month,
      monthName: (month) => I18n.monthName(month),
      onHover: (month) => {
        const row = (data.growth || []).find((item) => item.month === month);
        if (!row || !lead) return;
        lead.textContent = t("books_growth_sentence", {
          month: I18n.monthName(row.month),
          a: Number(row.a || 0).toLocaleString("en-AE"),
          b: Number(row.b || 0).toLocaleString("en-AE"),
          ya: data.year_a,
          yb: data.year_b,
          pct: sign(row.pct),
          high: row.high_year,
          low: row.low_year,
        });
      },
    });
  }
  const forecast = data.forecast || {};
  const fLead = $("books-forecast-lead");
  if (fLead) {
    const monthPick = booksUi.storyMonth ? Number(booksUi.storyMonth) : 0;
    const monthN = monthPick ? (forecast.months || [])[monthPick - 1] : forecast.next_year;
    fLead.textContent = t("books_forecast_sentence", {
      year: Number(forecast.next_year || 0).toLocaleString("en-AE"),
      month: monthPick ? I18n.monthName(monthPick) : t("all_months"),
      n: Number(monthN || 0).toLocaleString("en-AE"),
    });
  }
  const split = $("books-forecast-split");
  if (split) {
    const chip = (label, n) => `<span class="forecast-chip"><em>${label}</em><b>${Number(n || 0).toLocaleString("en-AE")}</b></span>`;
    const digits = Object.entries(forecast.by_digits || {}).map(([n, row]) => chip(I18n.digitsLabel(n), row.next_year)).join("");
    const pats = Object.entries(forecast.by_pattern || {}).map(([name, row]) => chip(I18n.pattern(name), row.next_year)).join("");
    split.innerHTML = `<div class="forecast-chips">${digits}</div><div class="forecast-chips">${pats}</div>`;
  }
  if (data.overlap && Charts.overlapDiscs) {
    Charts.overlapDiscs($("books-overlap-list"), data.overlap, {
      stock: t("books_in_stock"),
      grant: t("books_in_grants"),
      auction: t("books_in_auction"),
      only: t("books_in_none"),
      onClick: () => {},
    });
  }
  if (data.by_moves && Charts.moveTail) {
    Charts.moveTail($("books-moves-list"), data.by_moves, {
      on: movesChoice().moves,
      onClick: (moves) => {
        const sel = $("books-min");
        const value = "eq:" + moves;
        if (![...sel.options].some((opt) => opt.value === value)) {
          const opt = document.createElement("option");
          opt.value = value;
          opt.textContent = t("books_moves_exact", { n: moves });
          sel.appendChild(opt);
        }
        sel.value = value;
        document.querySelectorAll(".tail-col").forEach((el) => el.classList.toggle("is-on", Number(el.dataset.moves) === moves));
        booksUi.offset = 0;
        loadMovers();
      },
    });
  }
  const shelf = $("books-words");
  const wordsLead = $("books-words-lead");
  if (shelf) {
    const words = data.words || [];
    if (wordsLead) wordsLead.textContent = words.length ? t("books_words_lead") : t("books_words_empty");
    const groups = [];
    words.forEach((item) => {
      let group = groups.find((entry) => entry.name === item.group);
      if (!group) {
        group = { name: item.group || "", items: [] };
        groups.push(group);
      }
      group.items.push(item);
    });
    shelf.innerHTML = groups.map((group) => `<section class="word-group"><h3>${group.name}</h3><div class="word-grid">${group.items.map((item) => {
      const sale = item.sale;
      const note = sale ? `${aed(sale.sale_value)} · ${prettyDate(sale.date)}` : t("books_words_missing");
      const moved = item.in_transfers ? "" : `<em>${t("books_words_unmoved")}</em>`;
      const face = typeof plateFace === "function" ? plateFace({ plate_number: item.plate, category_id: item.category_id || 1, plate_type: "private" }, "nano") : item.plate;
      return `<article class="word-card">${face}<b>${item.word}</b><em>${note}</em>${moved}</article>`;
    }).join("")}</div></section>`).join("");
  }
}

async function loadStory() {
  const seq = ++booksUi.storySeq;
  let data;
  try {
    data = await booksGet("/api/mulkiya/moves/story" + (storyParams().toString() ? "?" + storyParams().toString() : ""));
  } catch (e) {
    const lead = $("books-story-lead");
    if (lead) lead.textContent = e.message || "story failed";
    return;
  }
  if (seq !== booksUi.storySeq) return;
  renderStory(data);
}

function pairPlot(rows, label) {
  const max = Math.max(1, ...rows.flatMap((row) => [row.stock || 0, row.grants || 0]));
  const bar = (n, kind) => {
    const h = Math.max(3, Math.round((n / max) * 88));
    return `<i class="pair-${kind}" title="${n.toLocaleString("en-AE")}" style="height:${h}px"></i>`;
  };
  return `<div class="month-legend"><span class="year-key"><i class="pair-stock"></i>${t("odesk_stock")}</span><span class="year-key"><i class="pair-grants"></i>${t("odesk_grants")}</span></div><div class="month-bars-row">${rows.map((row) => `<div class="month-bars"><span class="month-bars-plot">${bar(row.stock, "stock")}${bar(row.grants, "grants")}</span><em>${label(row)}</em><small>${Number(row.stock).toLocaleString("en-AE")}</small><small>${Number(row.grants).toLocaleString("en-AE")}</small></div>`).join("")}</div>`;
}

function renderOdesk(data) {
  const num = (n) => Number(n || 0).toLocaleString("en-AE");
  $("odesk-kpis").innerHTML = [
    kpiCell(t("odesk_stock"), num(data.stock_n), t("odesk_lede"), "own", "", { tone: "unsold" }),
    kpiCell(t("odesk_grants"), num(data.grant_n), data.grant_min ? `${prettyDate(data.grant_min)} – ${prettyDate(data.grant_max)}` : "", "approved", "", { tone: "typical" }),
    kpiCell(t("odesk_both"), num(data.on_both), t("odesk_cats_lead"), "compare", "", { tone: "sales" }),
    kpiCell(t("odesk_span"), data.months ? String(data.months.length) : "0", t("odesk_months_lead"), "market", "", { tone: "money" }),
  ].join("");
  const months = $("odesk-months");
  if (months) {
    const max = Math.max(1, ...(data.months || []).map((row) => row.n));
    months.innerHTML = `<div class="month-bars-row">${(data.months || []).map((row) => {
      const h = Math.max(3, Math.round((row.n / max) * 88));
      return `<div class="month-bars"><span class="month-bars-plot"><i class="pair-grants" style="height:${h}px"></i></span><em>${I18n.monthName(row.month)}</em><b>${row.n.toLocaleString("en-AE")}</b></div>`;
    }).join("")}</div>`;
    const lead = $("odesk-months-lead");
    if (lead && data.grant_min) lead.textContent = `${t("odesk_months_lead")} ${prettyDate(data.grant_min)} – ${prettyDate(data.grant_max)}.`;
  }
  const digits = $("odesk-digits");
  if (digits) digits.innerHTML = pairPlot(data.digits || [], (row) => I18n.digitsLabel(row.n));
  const cats = $("odesk-cats");
  if (cats) cats.innerHTML = pairPlot(data.categories || [], (row) => String(row.category_id));
}

async function loadOdesk() {
  if (loadOdesk.done) return;
  try {
    renderOdesk(await booksGet("/api/mulkiya/ownership"));
    loadOdesk.done = true;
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
        const bits = ((prices && prices.rows) || []).slice(0, 3).map((r) => `${I18n.pattern(r.pattern)} · ${t("category_n", { n: r.category_id })}: ${aed(r.median)}`);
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
  const num = (n) => Number(n || 0).toLocaleString("en-AE");
  $("books-kpis").innerHTML = [
    kpiCell(t("books_stock"), num(a.stock_n), t("books_stock_sub"), "own", "", { tone: "unsold", foot: t("books_no_dates") }),
    kpiCell(t("books_grants"), num(a.grant_n), booksSpan(a.grant_min, a.grant_max), "approved", "", { tone: "typical", foot: t("books_no_price") }),
    kpiCell(t("books_transfers"), num(a.transfer_n), booksSpan(a.transfer_min, a.transfer_max), "compare", "", { tone: "sales", foot: t("books_no_price") }),
    kpiCell(t("books_repeat"), num(a.repeat_keys), t("books_repeat_sub"), "market", "", { tone: "money", foot: t("books_listed") }),
  ].join("");

  const ov = a.overlap || {};
  const keys = Number(ov.transfer_keys || 0);
  const pct = (n) => (keys ? Math.round((Number(n || 0) / keys) * 100) : 0);
  Charts.barList(
    $("books-overlap-list"),
    [
      { label: t("books_in_stock"), value: ov.on_stock, note: `${pct(ov.on_stock)}%`, color: Charts.PALETTE[0] },
      { label: t("books_in_grants"), value: ov.granted, note: `${pct(ov.granted)}%`, color: Charts.PALETTE[1] },
      { label: t("books_in_auction"), value: ov.auction, note: `${pct(ov.auction)}%`, color: Charts.PALETTE[2] },
      { label: t("books_in_none"), value: ov.none_of_three, note: `${pct(ov.none_of_three)}%`, color: Charts.PALETTE[3] },
    ],
    { format: "count", labelWidth: "150px" }
  );
  $("books-cite").textContent = t("books_cite", {
    keys: keys.toLocaleString("en-AE"),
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
    chips.push({ label: t("books_line_total"), value: total.toLocaleString("en-AE") });
    if (peak) chips.push({ label: t("books_line_peak"), value: `${peak.year} · ${Number(peak.n).toLocaleString("en-AE")}`, tone: true });
    const fullYears = points.filter((p) => !p.partial && p.n);
    if (fullYears.length >= 2) {
      const prev = fullYears[fullYears.length - 2];
      const last = fullYears[fullYears.length - 1];
      const pct = prev.n ? Math.round(((last.n - prev.n) / prev.n) * 100) : 0;
      chips.push({ label: t("books_yoy"), value: `${prev.year}→${last.year} ${pct > 0 ? "+" : ""}${pct}%` });
    }
    if (fullYears.length) {
      const proj = Math.round(fullYears.reduce((s, p) => s + Number(p.n), 0) / fullYears.length);
      chips.push({ label: t("books_proj"), value: proj.toLocaleString("en-AE") });
    }
    chips.push({ label: t("books_line_avg"), value: Math.round(total / Math.max(points.length, 1)).toLocaleString("en-AE") });
    if (data.busiest_month) {
      chips.push({
        label: t("books_busy_month"),
        value: `${I18n.monthName(data.busiest_month.month)} ${data.busiest_month.year} · ${Number(data.busiest_month.n).toLocaleString("en-AE")}`,
      });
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

function renderMoveSpread(facets, byMoves) {
  const source = byMoves || (facets && facets.by_moves) || [];
  const choice = movesChoice();
  const rows = source.map((r, i) => ({
    label: t("books_n_moves", { n: r.moves }),
    value: r.n,
    moves: r.moves,
    color: Charts.PALETTE[i % Charts.PALETTE.length],
    on: choice.moves === r.moves,
  }));
  Charts.barList($("books-moves-list"), rows, {
    format: "count",
    labelWidth: "110px",
    onClick: (row) => {
      const sel = $("books-min");
      const value = "eq:" + row.moves;
      if (![...sel.options].some((opt) => opt.value === value)) {
        const opt = document.createElement("option");
        opt.value = value;
        opt.textContent = t("books_moves_exact", { n: row.moves });
        sel.appendChild(opt);
      }
      sel.value = value;
      booksUi.offset = 0;
      loadMovers();
    },
  });
}

function checkedValues(id) {
  return [...document.querySelectorAll(`#${id} input:checked`)].map((el) => el.value);
}

function refreshBooksLang() {
  if (!booksUi.activity || !booksUi.facets) return;
  renderBooksHead(booksUi.activity, booksUi.facets);
  fillBooksFilters(booksUi.facets);
  if (booksUi.spread) renderMoveSpread(booksUi.facets, booksUi.spread);
  if (booksUi.story) renderStory(booksUi.story);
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
  const names = ["palindrome", "repdigit", "round", "sequence", "paired", "year", "run", "other"];
  pats.innerHTML = menu("books-pattern", names.map((name) => checkBox("patterns", name, I18n.pattern(name))).join(""));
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
  ["books-story-month", "books-year-a", "books-year-b"].forEach((id) => {
    const el = $(id);
    if (!el) return;
    el.addEventListener("change", () => {
      booksUi.storyMonth = $("books-story-month").value;
      booksUi.yearA = $("books-year-a").value;
      booksUi.yearB = $("books-year-b").value;
      loadStory();
    });
  });
  $("books-filters").addEventListener("change", (e) => {
    if (!e.target.matches || !e.target.matches("input[type=checkbox]")) return;
    const box = e.target.closest("fieldset");
    if (!box) return;
    const key = box.id === "books-digits" ? "digits" : box.id === "books-category" ? "categories" : "patterns";
    booksUi.checks[key] = checkedValues(box.id);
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

const APP_TABS = ["market", "odesk", "books", "book", "available", "pattern", "value", "compare", "own"];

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
      metric: $("usage-metric") ? $("usage-metric").value : "aed",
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
  avState.offset = 0;
  showTab("available");
  await loadAvailable();
  return { ok: true, result: { total: avState.total } };
}

async function searchSold(opts) {
  const o = opts || {};
  const kinds = ["all", "private", "classic", "motorcycle"];
  const channels = ["", "live", "electronic"];
  const patterns = ["", "repdigit", "palindrome", "round", "paired"];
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
    marketUi.year = ALL_YEARS;
    marketUi.month = null;
    marketUi.eventKey = null;
    marketUi.events = {};
    marketUi.hidden = new Set();
    clearMarketPicks();
    syncGroupOptions();
    if (o.group_by && groups.includes(o.group_by) && $("usage-group")) $("usage-group").value = o.group_by;
    else if ($("usage-group")) $("usage-group").value = "digits";
    if (o.metric === "aed" || o.metric === "n") $("usage-metric").value = o.metric;
    else if ($("usage-metric")) $("usage-metric").value = "aed";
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
        metric: $("usage-metric") ? $("usage-metric").value : "aed",
      },
    };
  }
  if (o.plate_type && kinds.includes(o.plate_type) && $("market-type").value !== o.plate_type) {
    $("market-type").value = o.plate_type;
    marketUi.year = ALL_YEARS;
    marketUi.month = null;
    marketUi.eventKey = null;
    marketUi.events = {};
    syncGroupOptions();
    await loadMarket({ force: true, timeline: true });
  }
  if (o.digits != null) {
    const d = String(o.digits);
    $("market-digits").value = ["1", "2", "3", "4", "5"].includes(d) ? d : "";
    await loadMarket({ force: true, timeline: true });
  }
  const channels = ["live", "electronic"];
  const patterns = ["repdigit", "palindrome", "round", "paired"];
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
  if (o.metric === "aed" || o.metric === "n") $("usage-metric").value = o.metric;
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
      channel: marketUi.channelPick,
      pattern: marketUi.patternPick,
      year: marketUi.year === ALL_YEARS ? "all" : marketUi.year,
      month: marketUi.month,
      group_by: $("usage-group").value,
      metric: $("usage-metric").value,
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
    $("category").value = String(categoryId);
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
        }
      : {},
  };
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
    kpiCell(t("kpi_median"), aed(s.median), t("range_to", { low: aed(s.p10), high: aed(s.p90) }), "price") +
    kpiCell(t("kpi_mean"), aed(s.mean), s.top && s.top[0] ? t("compare_top", { plate: s.top[0].plate_number, v: aed(s.top[0].sale_value) }) : "", "estimate");
}

function deltaCell(label, d, isMoney) {
  if (!d) return "";
  const abs = Number(d.abs || 0);
  const sign = abs > 0 ? "+" : abs < 0 ? "-" : "";
  const shown = isMoney ? aed(Math.abs(abs)) : Math.abs(abs).toLocaleString();
  const pct = d.pct == null ? t("dash") : `${d.pct > 0 ? "+" : ""}${d.pct}%`;
  const cls = abs > 0 ? "is-up" : abs < 0 ? "is-down" : "";
  return `<div class="kpi delta ${cls}">
    <p class="kpi-label">${label}</p>
    <p class="kpi-value">${sign}${shown}</p>
    <p class="kpi-sub">${pct} · ${t("delta_dir")}</p>
  </div>`;
}

function mergeRows(aRows, bRows, keyOf, labelOf, valueOf) {
  const map = new Map();
  (aRows || []).forEach((r) => {
    const k = keyOf(r);
    map.set(k, { id: k, label: labelOf(r), a: valueOf(r), b: 0, n: Number(r.n) || 0 });
  });
  (bRows || []).forEach((r) => {
    const k = keyOf(r);
    const cur = map.get(k) || { id: k, label: labelOf(r), a: 0, b: 0, n: 0 };
    cur.b = valueOf(r);
    cur.n = Math.max(cur.n || 0, Number(r.n) || 0);
    map.set(k, cur);
  });
  return [...map.values()].filter((r) => r.a || r.b).map((r) => {
    if ((r.n || 0) < 25) return { ...r, a: 0, b: 0, thin: true };
    return r;
  });
}

function renderCompareCharts(data) {
  const wrap = $("compare-charts");
  if (!wrap) return;
  if (!data || typeof Charts === "undefined" || !Charts.groupedBars) {
    wrap.hidden = true;
    return;
  }
  wrap.hidden = false;
  const keys = [
    { id: "a", label: compareSideTitle(data.a), color: "var(--ink)" },
    { id: "b", label: compareSideTitle(data.b), color: "var(--up)" },
  ];
  const legend = $("compare-legend");
  if (legend) {
    legend.replaceChildren();
    keys.forEach((k) => {
      const chip = document.createElement("span");
      chip.className = "compare-key";
      const swatch = document.createElement("i");
      swatch.style.background = k.color;
      chip.appendChild(swatch);
      chip.appendChild(document.createTextNode(k.label));
      legend.appendChild(chip);
    });
  }
  const digitRows = mergeRows(
    data.a.by_digits,
    data.b.by_digits,
    (r) => String(r.n_digits),
    (r) => I18n.digitsLabel(r.n_digits),
    (r) => r.median
  ).sort((x, y) => Number(x.id) - Number(y.id));
  const gopts = { keys, bothValues: true, labelWidth: "118px" };
  Charts.groupedBars($("compare-chart-digits"), digitRows, gopts);
  const kindRows = mergeRows(data.a.kinds, data.b.kinds, (r) => r.id, (r) => I18n.kind(r.id), (r) => r.median);
  Charts.groupedBars($("compare-chart-kinds"), kindRows, gopts);
  const patRows = mergeRows(data.a.patterns, data.b.patterns, (r) => r.id, (r) => I18n.pattern(r.id), (r) => r.median);
  Charts.groupedBars($("compare-chart-patterns"), patRows, gopts);
  const catRows = mergeRows(
    data.a.by_category,
    data.b.by_category,
    (r) => r.id,
    (r) => I18n.categoryTitle(Number(r.id), r.label),
    (r) => r.median
  );
  Charts.groupedBars($("compare-chart-category"), catRows, gopts);
  const thin = [digitRows, kindRows, patRows, catRows].some((rows) => rows.some((r) => r.thin));
  const note = $("compare-note");
  if (thin && note && !String(note.textContent || "").includes(t("compare_thin"))) {
    note.textContent = note.textContent + " " + t("compare_thin");
  }
}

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
  $("compare-deltas").innerHTML =
    deltaCell(t("kpi_sales"), d.n_sales, false) +
    deltaCell(t("kpi_total"), d.total, true) +
    deltaCell(t("kpi_median"), d.median, true) +
    deltaCell(t("kpi_mean"), d.mean, true);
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
  const patterns = ["", "repdigit", "palindrome", "round", "paired"];
  if (!$("compare-type")) return { ok: false, error: t("err_market") };
  if (o.plate_type && kinds.includes(o.plate_type)) $("compare-type").value = o.plate_type;
  if (o.digits !== undefined) $("compare-digits").value = o.digits != null && o.digits !== "" ? String(o.digits) : "";
  if (o.pattern !== undefined) $("compare-pattern").value = o.pattern && patterns.includes(o.pattern) ? o.pattern : "";
  if (o.a) compareUi.a = sideFromAction(o.a);
  if (o.b) compareUi.b = sideFromAction(o.b);
  compareUi.catalog = null;
  showTab("compare");
  await loadCompare();
  const d = compareUi.data;
  if (!d) return { ok: false, error: $("compare-note").textContent || t("err_market") };
  return {
    ok: true,
    result: {
      a: { label: compareSideTitle(d.a), n_sales: d.a.n_sales, median: d.a.median, total: d.a.total },
      b: { label: compareSideTitle(d.b), n_sales: d.b.n_sales, median: d.b.median, total: d.b.total },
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
  searchUnsold,
  searchSold,
  filterMarket,
  estimate: estimateFromApp,
  setLanguage,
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
    valuePlate(n, type, cat);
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
    syncGroupOptions();
    loadMarket({ force: true, timeline: true });
  });
  $("market-digits").addEventListener("change", () => {
    marketUi.hidden = new Set();
    marketUi.eventKey = null;
    marketUi.events = {};
    loadMarket({ force: true, timeline: true });
  });
  ["market-pattern", "market-channel"].forEach((id) => {
    if (!$(id)) return;
    $(id).addEventListener("change", () => {
      marketUi.patternPick = $("market-pattern") ? $("market-pattern").value : "";
      marketUi.channelPick = $("market-channel") ? $("market-channel").value : "";
      loadMarket({ force: true, timeline: true });
    });
  });
  ["market-price-min", "market-price-max", "market-date-from", "market-date-to"].forEach((id) => {
    if (!$(id)) return;
    $(id).addEventListener("change", () => {
      marketUi.priceMin = $("market-price-min") && $("market-price-min").value ? Number($("market-price-min").value) : null;
      marketUi.priceMax = $("market-price-max") && $("market-price-max").value ? Number($("market-price-max").value) : null;
      marketUi.dateFrom = $("market-date-from") ? $("market-date-from").value : "";
      marketUi.dateTo = $("market-date-to") ? $("market-date-to").value : "";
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
    resetPage();
  });
  $("book-auction").addEventListener("input", (e) => {
    e.target.value = e.target.value.replace(/\D/g, "").slice(0, 4);
    resetPage();
  });
  $("book-year").addEventListener("input", (e) => {
    e.target.value = e.target.value.replace(/\D/g, "").slice(0, 4);
    resetPage();
  });
  ["av-type", "av-digits", "av-category", "av-pattern"].forEach((id) => {
    if ($(id)) $(id).addEventListener("change", resetAv);
  });
  $("av-q").addEventListener("input", (e) => {
    e.target.value = e.target.value.replace(/\D/g, "").slice(0, 5);
    resetAv();
  });
  $("prev-page").addEventListener("click", () => {
    state.offset = Math.max(0, state.offset - state.limit);
    loadLedger();
  });
  $("next-page").addEventListener("click", () => {
    if (state.offset + state.limit < state.total) {
      state.offset += state.limit;
      loadLedger();
    }
  });
  $("av-prev").addEventListener("click", () => {
    avState.offset = Math.max(0, avState.offset - avState.limit);
    loadAvailable();
  });
  $("av-next").addEventListener("click", () => {
    if (avState.offset + avState.limit < avState.total) {
      avState.offset += avState.limit;
      loadAvailable();
    }
  });

  const kpis = $("market-kpis");
  if (kpis) {
    kpis.addEventListener("click", (e) => {
      const card = e.target.closest("[data-kpi]");
      if (!card) return;
      if (card.dataset.kpi === "unsold") {
        searchUnsold({ plate_type: $("market-type").value, digits: $("market-digits").value || null });
        return;
      }
      if (card.dataset.kpi === "record" && card.dataset.n) {
        document.querySelector('[data-tab="value"]').click();
        valuePlate(card.dataset.n, card.dataset.t, card.dataset.c);
      }
    });
  }
  const tops = $("top-sales-list");
  if (tops) {
    tops.addEventListener("click", (e) => {
      const row = e.target.closest(".top-row");
      if (!row) return;
      document.querySelector('[data-tab="value"]').click();
      valuePlate(row.dataset.n, row.dataset.t, row.dataset.c);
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
