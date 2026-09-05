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
  const box = $("estimate-number");
  if (box && box.value !== n) box.value = n;
  const ar = $("plate-digits-ar");
  if (ar) ar.textContent = n ? toSpacedEastern(n) : "";
}

function setEstimateNumber(raw) {
  const n = String(raw || "").replace(/\D/g, "").slice(0, 5);
  if ($("plate-number")) $("plate-number").value = n;
  if ($("estimate-number")) $("estimate-number").value = n;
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
}

function syncFit(tab) {
  const name = tab || document.querySelector(".tab.is-on")?.dataset.tab || "";
  document.body.classList.toggle("fit", FIT_TABS.includes(name));
}

function bindTabs() {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("is-on", b === btn));
      $("panel-value").classList.toggle("is-on", btn.dataset.tab === "value");
      $("panel-available").classList.toggle("is-on", btn.dataset.tab === "available");
      $("panel-book").classList.toggle("is-on", btn.dataset.tab === "book");
      if ($("panel-pattern")) $("panel-pattern").classList.toggle("is-on", btn.dataset.tab === "pattern");
      $("panel-market").classList.toggle("is-on", btn.dataset.tab === "market");
      syncFit(btn.dataset.tab);
      applyTheme();
      if (btn.dataset.tab === "book") loadLedger();
      if (btn.dataset.tab === "available") loadAvailable();
      if (btn.dataset.tab === "market") loadMarket();
      if (btn.dataset.tab === "pattern" && typeof PatternPlan !== "undefined") PatternPlan.load();
      if (typeof Assistant !== "undefined" && Assistant.onTab) Assistant.onTab(btn.dataset.tab);
    });
  });
}

async function valuePlate(number, type, categoryId) {
  setEstimateNumber(number);
  $("plate-type").value = type;
  setSkin(type);
  if (type === "private") {
    $("category").value = String(categoryId);
    $("plate-cat-chip").textContent = String(categoryId);
  }
  syncDigitClass();
  const data = await jpost("/api/predict", {
    number: String(number),
    plate_type: type,
    category_id: Number(categoryId),
  });
  renderResult(data);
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
  $("slip-id").textContent = `${data.plate} · ${I18n.categoryTitle(data.category_id, data.category_title)} · ${I18n.kind(data.plate_type)}`;
  $("slip-mid").textContent = aed(data.mid);
  renderForecast($("slip-forecast"), data.trend, data.plate_type, data.n_digits);
  $("slip-range").textContent = t("range_to", { low: aed(data.low), high: aed(data.high) });
  $("slip-conf").textContent = t(`conf_${data.confidence}`) || t("conf_low");
  const caveats = (data.caveats || []).map((c) => I18n.tx(c)).filter(Boolean);
  $("slip-caveat").textContent = caveats.join(" ");
  $("slip-note").textContent = I18n.tx(data.blend_note);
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
  if (raw && raw !== c.category_title && raw !== title) return `${title}<span class="raw-color">${raw}</span>`;
  return title;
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
    tb.innerHTML = `<tr class="empty"><td colspan="7">${t("empty_sales")}</td></tr>`;
  } else {
    tb.innerHTML = data.rows
      .map(
        (r) => `<tr data-n="${r.plate_number}" data-t="${$("book-type").value}" data-c="${r.category_id}">
        <td>${plateFace({ ...r, plate_type: $("book-type").value })}</td>
        <td>${catCell(r)}</td>
        <td class="paid">${aed(r.sale_value)}</td>
        <td>${r.sale_date}</td>
        <td>${r.auction_number ? "#" + r.auction_number : ""}</td>
        <td>${I18n.locLabel(r.auction_type || "")}</td>
        <td>${I18n.locLabel(r.plate_source || t("abu_dhabi"))}</td>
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
  if ($("av-q").value.trim()) params.set("q", $("av-q").value.trim());
  const data = await jget("/api/available?" + params.toString());
  // A newer load started while this one was in flight; its filters win.
  if (seq !== avState.seq) return;
  avState.total = data.total;
  const kind = $("av-type").value;
  const showCat = kind === "private";
  $("available-table").classList.toggle("hide-cat", !showCat);
  const tb = document.querySelector("#available-table tbody");
  if (!data.rows.length) {
    tb.innerHTML = `<tr class="empty"><td colspan="5">${t("empty_unsold")}</td></tr>`;
  } else {
    tb.innerHTML = data.rows
      .map(
        (r) => `<tr data-n="${r.plate_number}" data-t="${kind}" data-c="${r.category_id}">
        <td>${plateFace({ ...r, plate_type: kind })}</td>
        <td>${I18n.categoryTitle(r.category_id, r.category_title)}</td>
        <td>${r.n_digits}</td>
        <td>${r.distinction_grade || ""}</td>
        <td class="paid">${r.typical_sold ? aed(r.typical_sold) : t("dash")}</td>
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
  const kind = opts.plate_type === "all" ? "private" : opts.plate_type || "private";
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

function kpiCell(label, value, sub) {
  return `<div class="kpi">
    <p class="kpi-label">${label}</p>
    <p class="kpi-value">${value}</p>
    ${sub ? `<p class="kpi-sub">${sub}</p>` : ""}
  </div>`;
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
  return marketKind() !== "all" || Boolean(marketDigits()) || Boolean(marketUi.channelPick) || Boolean(marketUi.patternPick);
}

function clearMarketSlice() {
  $("market-type").value = "all";
  $("market-digits").value = "";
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
  $("market-kpis").innerHTML = [
    kpiCell(t("kpi_sales"), (ov.n_sales || 0).toLocaleString("en-AE"), marketSliceLabel()),
    kpiCell(t("kpi_typical"), aed(ov.median), t("kpi_typical_sub")),
    kpiCell(t("kpi_last"), prettyDate(ov.last_sale) || t("none"), ov.p10 && ov.p90 ? t("range_to", { low: aed(ov.p10), high: aed(ov.p90) }) : ""),
    kpiCell(t("kpi_unsold"), (ov.n_unsold || 0).toLocaleString("en-AE"), t("kpi_unsold_sub")),
  ].join("");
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
  const rows = (ov.by_digits || []).map((d) => {
    const id = String(d.n_digits);
    return {
      label: I18n.digitsLabel(d.n_digits),
      value: d.median,
      n: d.n,
      digits: d.n_digits,
      weak: d.n < 25,
      on: picked === id,
      off: Boolean(picked) && picked !== id,
    };
  });
  Charts.barList($("chart-digits"), rows, {
    log: true,
    labelWidth: "78px",
    onClick: (row) => {
      const next = String(row.digits);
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
  Charts.barList(
    $("chart-channel"),
    [
      { label: t("channel_live"), value: live.median, n: live.n, id: "live", on: picked === "live", off: Boolean(picked) && picked !== "live" },
      { label: t("channel_electronic"), value: elec.median, n: elec.n, id: "electronic", on: picked === "electronic", off: Boolean(picked) && picked !== "electronic" },
    ],
    {
      log: true,
      labelWidth: "78px",
      onClick: (row) => onChannelClick(row.id),
    }
  );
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
    sub: (p.examples || []).length ? t("eg", { list: p.examples.join(", ") }) : "",
    value: p.lift,
    n: p.n,
    on: picked === p.id,
    off: Boolean(picked) && picked !== p.id,
  }));
  // The picked pattern may have no rows in this slice; keep it so it can be clicked off.
  if (picked && !rows.some((r) => r.id === picked)) {
    rows.push({ id: picked, label: I18n.pattern(picked), sub: "", value: 0, n: 0, on: true, off: false });
  }
  Charts.deltaList($("chart-patterns"), rows, {
    labelWidth: "148px",
    onClick: (row) => onPatternClick(row.id),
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

function renderUsage() {
  const s = marketUi.series;
  const y = marketUi.year;
  const m = marketUi.month;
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
      const kind = marketKind() === "all" ? "private" : marketKind();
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
  } catch (err) {
    if (seq !== marketUi.loadSeq) return;
    $("market-kpis").innerHTML = "";
    $("market-holdout").textContent = err.message || t("err_market");
  } finally {
    if (seq === marketUi.loadSeq) marketUi.loading = false;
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
  applyTheme();
}

const APP_TABS = ["market", "pattern", "value", "book", "available"];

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
      }
    : null;
  return {
    tab,
    lang: I18n.get(),
    theme: marketNightOn() ? "night" : "paper",
    unsold: {
      plate_type: $("av-type") ? $("av-type").value : "private",
      digits: $("av-digits") && $("av-digits").value ? Number($("av-digits").value) : null,
      q: $("av-q") ? $("av-q").value.trim() : "",
      total: avState.total,
    },
    book: {
      plate_type: $("book-type") ? $("book-type").value : "private",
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
      last: est,
    },
    strategy: typeof PatternPlan !== "undefined" && PatternPlan.api ? PatternPlan.api.getState() : null,
  };
}

async function searchUnsold(opts) {
  const o = opts || {};
  const kinds = ["private", "classic", "motorcycle"];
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
  const kinds = ["private", "classic", "motorcycle"];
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

async function estimateFromApp(number, plateType, categoryId) {
  const kinds = ["private", "classic", "motorcycle"];
  const type = kinds.includes(plateType) ? plateType : $("plate-type") ? $("plate-type").value : "private";
  showTab("value");
  $("plate-type").value = type;
  setSkin(type);
  if (type === "private" && categoryId != null && categoryId !== "") {
    $("category").value = String(categoryId);
    $("plate-cat-chip").textContent = String(categoryId);
  }
  const typed = String(number == null ? "" : number).replace(/\D/g, "").slice(0, 5);
  const n = typed
    ? setEstimateNumber(typed)
    : String(($("plate-number") && $("plate-number").value) || "").replace(/\D/g, "").slice(0, 5);
  if (!n) {
    const focus = $("estimate-number") || $("plate-number");
    if (focus) focus.focus();
    return {
      ok: true,
      result: {
        opened: true,
        plate_type: type,
        category_id: type === "private" && $("category") ? Number($("category").value) : null,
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
      ? { plate: d.plate, plate_type: d.plate_type, category_id: d.category_id, mid: d.mid, low: d.low, high: d.high, status: d.status }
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

const App = {
  showTab,
  getUiState,
  searchUnsold,
  searchSold,
  filterMarket,
  estimate: estimateFromApp,
  setLanguage,
};

async function boot() {
  I18n.init();
  bindLang();
  bindTabs();
  bindTheme();
  bindSaleModal();
  const meta = await jget("/api/meta");
  lastMeta = meta;
  fillCategories(meta.categories);
  renderBookHeader(meta);
  renderFooter(meta);
  loadMarket();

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
  if ($("estimate-number")) {
    $("estimate-number").addEventListener("input", (e) => {
      setEstimateNumber(e.target.value);
    });
  }
  $("value-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const n = ($("estimate-number") && $("estimate-number").value.trim()) || $("plate-number").value.trim();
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
  $("market-filters").addEventListener("submit", (e) => e.preventDefault());
  if ($("market-clear")) $("market-clear").addEventListener("click", clearMarketSlice);
  $("usage-group").addEventListener("change", () => {
    marketUi.hidden = new Set();
    loadSeries();
  });
  $("usage-metric").addEventListener("change", () => renderUsage());
  $("usage-year").addEventListener("change", () => selectYear($("usage-year").value));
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
  ["av-type", "av-digits"].forEach((id) => $(id).addEventListener("change", resetAv));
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
