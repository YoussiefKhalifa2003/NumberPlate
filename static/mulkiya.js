const Mulkiya = (() => {
  const ROLE_KEY = "plate-own-role";
  const t = (k, v) => I18n.t(k, v);

  let meta = null;
  let role = "company";
  let rows = [];
  let view = "home";
  let step = 1;
  let currentId = null;
  let draft = blankDraft();
  let quote = null;
  let quoteErr = "";
  let caseRow = null;
  let feed = { adtr: [], sms: [] };
  let remark = "";
  let busy = false;
  let err = "";
  let bound = false;
  let roleLock = false;
  let painting = false;
  let activity = null;
  let plateFact = null;

  function blankDraft() {
    return {
      entity_type: "private",
      entity_name: "",
      plate: "",
      plate_type: "private",
      category_id: 4,
      pattern: "palindrome",
      years: 5,
      file: null,
      letter_ok: false,
    };
  }

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function money(n) {
    if (n == null || n === "") return t("dash");
    const v = Math.round(Number(n) || 0);
    return t("money_aed", { n: v.toLocaleString("en-AE") });
  }

  function headers(extra) {
    const h = { "X-Mulkiya-Role": role, ...(extra || {}) };
    return h;
  }

  async function api(path, opts) {
    const o = opts || {};
    const init = { method: o.method || "GET", headers: headers(o.json ? { "Content-Type": "application/json" } : {}) };
    if (o.json) init.body = JSON.stringify(o.json);
    if (o.body) init.body = o.body;
    if (o.body && o.headers) Object.assign(init.headers, o.headers);
    const res = await fetch(path, init);
    const text = await res.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch (e) {
      data = { detail: text };
    }
    if (!res.ok) {
      const d = data.detail;
      throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg || x).join("; ") : t("own_err"));
    }
    return data;
  }

  function savedRole() {
    if (typeof Session !== "undefined" && Session.get) {
      const s = Session.get();
      if (s && s.role) return s.role;
    }
    try {
      return localStorage.getItem(ROLE_KEY) || "company";
    } catch (e) {
      return "company";
    }
  }

  function persistRole(next) {
    role = next;
    try {
      localStorage.setItem(ROLE_KEY, next);
    } catch (e) {
      /* ignore */
    }
  }

  function isReviewer() {
    return String(role).startsWith("reviewer-");
  }

  function statusLabel(s) {
    return t("own_status_" + s) !== "own_status_" + s ? t("own_status_" + s) : s;
  }

  function statusChip(s) {
    const cls = String(s || "").replace(/[^a-z0-9_-]/gi, "");
    return `<span class="status-pill is-${cls}">${esc(statusLabel(s))}</span>`;
  }

  function kindLabel(k) {
    if (k === "government") return t("kind_government");
    return t("kind_" + k) !== "kind_" + k ? t("kind_" + k) : k;
  }

  function patLabel(p) {
    const key = p === "other" ? "own_pat_other" : "pat_" + p;
    const line = t(key);
    return line && line !== key ? line : p;
  }

  function entityLabel(k) {
    return t("own_ent_" + k) !== "own_ent_" + k ? t("own_ent_" + k) : k;
  }

  function fillRoleSelect() {
    /* Role lives in the avatar menu. */
  }

  function plateCell(r) {
    const face =
      typeof plateFace === "function"
        ? plateFace(
            { plate_number: r.plate, category_id: r.category_id, plate_type: r.plate_type || "private" },
            "nano"
          )
        : esc(r.plate);
    return `<td class="own-plate-cell">${face}</td>`;
  }

  function emptyState(msg) {
    const ico = typeof Marks !== "undefined" ? Marks.tile("own", "mark-lg") : "";
    return `<div class="own-empty">
      ${ico}
      <p>${esc(msg)}</p>
    </div>`;
  }

  function kpiStrip() {
    const waiting = rows.filter((r) => {
      if (isReviewer()) return r.status === "in_review" && !(r.votes && r.votes[role]);
      if (role === "dg") return r.status === "awaiting_dg";
      if (role === "admin") return r.status === "in_review";
      return r.status === "draft";
    }).length;
    const review = rows.filter((r) => r.status === "in_review" || r.status === "awaiting_dg").length;
    const approved = rows.filter((r) => r.status === "approved").length;
    const cell = (lab, n, mark) =>
      `<article class="kpi"><div class="kpi-head">${typeof Marks !== "undefined" ? Marks.tile(mark, "mark-sm") : ""}<p class="kpi-label">${esc(lab)}</p></div><p class="kpi-value">${n}</p></article>`;
    return `<div class="kpi-strip own-kpis">
      ${cell(t("own_kpi_waiting"), waiting, "waiting")}
      ${cell(t("own_kpi_review"), review, "review")}
      ${cell(t("own_kpi_approved"), approved, "approved")}
    </div>`;
  }

  async function loadMeta() {
    meta = await api("/api/mulkiya/meta");
    role = savedRole();
    const allowed = new Set(["company", "dg", "admin", ...(meta.reviewer_ids || [])]);
    if (!allowed.has(role)) persistRole("company");
    if (draft.years == null && meta.settings) draft.years = meta.settings.default_years;
    if (!meta.categories.some((c) => c.category_id === draft.category_id) && meta.categories[0]) {
      draft.category_id = meta.categories[0].category_id;
    }
    fillRoleSelect();
  }

  async function loadRows() {
    const data = await api("/api/mulkiya/requests");
    rows = data.rows || [];
  }

  async function loadCase(id) {
    caseRow = await api("/api/mulkiya/requests/" + encodeURIComponent(id));
    currentId = caseRow.id;
  }

  async function loadFeed() {
    feed = await api("/api/mulkiya/feed");
  }

  async function loadActivity() {
    try {
      activity = await api("/api/mulkiya/activity");
    } catch (e) {
      activity = null;
    }
  }

  async function loadPlateFact() {
    if (!/^\d{1,6}$/.test(String(draft.plate || ""))) {
      plateFact = null;
      return;
    }
    try {
      plateFact = await api(
        "/api/mulkiya/lookup?plate=" +
          encodeURIComponent(draft.plate) +
          "&category_id=" +
          encodeURIComponent(draft.category_id)
      );
    } catch (e) {
      plateFact = null;
    }
  }

  function num(n) {
    return Number(n || 0).toLocaleString();
  }

  function activityBrief() {
    if (!activity || role !== "company") return "";
    const a = activity;
    const grants = Object.fromEntries((a.grants_by_year || []).map((r) => [r.year, r]));
    const transfers = Object.fromEntries((a.transfers_by_year || []).map((r) => [r.year, r]));
    const years = [...new Set([...Object.keys(grants), ...Object.keys(transfers)])].map(Number).sort((x, y) => x - y);
    const yearRows = years.length
      ? years
          .map((year) => {
            const g = grants[year];
            const tr = transfers[year];
            const partial = (g && g.partial) || (tr && tr.partial);
            return `<tr>
              <th>${year}${partial ? `<i>${esc(t("own_part"))}</i>` : ""}</th>
              <td>${g ? num(g.n) : esc(t("dash"))}</td>
              <td>${tr ? num(tr.n) : esc(t("dash"))}</td>
            </tr>`;
          })
          .join("")
      : "";
    const top = (a.transfers_by_category || []).slice(0, 4);
    const max = top.length ? top[0].n : 1;
    const bars = top.length
      ? top
          .map((r) => {
            const width = Math.max(4, Math.round((r.n / max) * 100));
            return `<div class="own-bar">
              <span>${esc(t("category_n", { n: r.category_id }))}</span>
              <span class="own-bar-track"><span style="width:${width}%"></span></span>
              <strong>${num(r.n)}</strong>
            </div>`;
          })
          .join("")
      : `<p class="own-mixline">${esc(t("dash"))}</p>`;
    const kind = a.transfers_by_kind || {};
    const mix = []
      .concat((a.transfers_by_digits || []).map((r) => `${r.digit_class} ${num(r.n)}`))
      .concat([
        `${t("kind_private")} ${num(kind.private)}`,
        `${t("kind_classic")} ${num(kind.classic)}`,
        `${t("kind_motorcycle")} ${num(kind.motorcycle)}`,
      ])
      .join(" · ");
    const cell = (lab, n) => `<article class="own-stat"><p>${esc(lab)}</p><strong>${num(n)}</strong></article>`;
    return `<section class="own-brief">
      <div class="own-stat-row">
        ${cell(t("own_fact_stock"), a.stock_n)}
        ${cell(t("own_fact_grants"), a.grant_n)}
        ${cell(t("own_fact_transfers"), a.transfer_n)}
        ${cell(t("own_fact_repeat"), a.repeat_keys)}
      </div>
      <div class="own-detail">
        <div>
          <h3>${esc(t("own_by_year"))}</h3>
          <table class="own-year">
            <thead><tr><th></th><th>${esc(t("own_fact_grants"))}</th><th>${esc(t("own_fact_transfers"))}</th></tr></thead>
            <tbody>${yearRows}</tbody>
          </table>
        </div>
        <div>
          <h3>${esc(t("own_busiest"))}</h3>
          ${bars}
          <p class="own-mixline">${esc(mix)}</p>
        </div>
      </div>
    </section>`;
  }

  function plateCard() {
    if (!/^\d{1,6}$/.test(String(draft.plate || ""))) return "";
    if (!plateFact) return `<p class="table-hint">${esc(t("own_lookup_wait"))}</p>`;
    const f = plateFact;
    const stock = f.on_stock ? t("own_on_stock") : t("own_not_stock");
    let grant = t("own_grant_none");
    if (f.grant_count === 1) grant = t("own_grant_one", { date: f.grant_first });
    else if (f.grant_count > 1) grant = t("own_grant_many", { n: f.grant_count, date: f.grant_first });
    let xfer = t("own_xfer_none");
    if (f.transfer_count === 1) xfer = t("own_xfer_one", { date: f.transfer_last });
    else if (f.transfer_count > 1 && f.transfer_count <= 5) {
      xfer = t("own_xfer_dates", { n: f.transfer_count, dates: (f.transfer_dates || []).join(", ") });
    } else if (f.transfer_count > 5) {
      xfer = t("own_xfer_span", { n: f.transfer_count, first: f.transfer_first, last: f.transfer_last });
    }
    const pattern = f.latest_pattern
      ? `<li>${esc(t("own_adtr_pattern", { code: f.latest_pattern }))}</li>`
      : "";
    const auction = f.auction
      ? `<li>${esc(t("own_auction_line", { date: f.auction.date, n: Number(f.auction.sale_value).toLocaleString("en-AE") }))}</li>`
      : "";
    const missing =
      !f.on_stock && !f.grant_count && !f.transfer_count
        ? `<p class="table-hint">${esc(t("own_not_found"))}</p>`
        : "";
    const warn = f.already_titled ? `<p class="honest">${esc(t("own_already"))}</p>` : "";
    return `<div class="own-plate-fact">
      <ul class="own-facts">
        <li>${esc(stock)}</li>
        <li>${esc(grant)}</li>
        <li>${esc(xfer)}</li>
        ${pattern}
        ${auction}
      </ul>
      ${missing}
      ${warn}
    </div>`;
  }

  async function refreshQuote() {
    quoteErr = "";
    quote = null;
    if (!draft.plate || draft.plate.length < 1) return;
    try {
      quote = await api("/api/mulkiya/quote", {
        method: "POST",
        json: {
          plate: draft.plate,
          category_id: Number(draft.category_id),
          pattern: draft.pattern,
          years: Number(draft.years),
        },
      });
      if (quote.suggested_pattern && !draft.pattern) draft.pattern = quote.suggested_pattern;
    } catch (e) {
      quoteErr = e.message;
    }
  }

  async function suggest() {
    if (!draft.plate || !/^\d{1,6}$/.test(draft.plate)) return;
    try {
      const s = await api("/api/mulkiya/suggest?plate=" + encodeURIComponent(draft.plate));
      draft.pattern = s.pattern;
    } catch (e) {
      /* keep */
    }
  }

  function desk() {
    return $("own-desk");
  }

  function rail(n) {
    const items = [
      [1, t("own_step_entity")],
      [2, t("own_step_plate")],
      [3, t("own_step_price")],
      [4, t("own_step_confirm")],
    ];
    return `<nav class="sk-rail own-rail" aria-label="${esc(t("own_steps"))}">
      ${items
        .map(
          ([i, lab]) =>
            `<button type="button" class="sk-rail-dot${i === n ? " is-on is-ready" : i < n ? " is-ready" : ""}" data-own-goto="${i}" ${i > n ? "disabled" : ""}><span>0${i}</span><strong>${esc(lab)}</strong></button>`
        )
        .join("")}
    </nav>`;
  }

  function fieldSelect(id, label, value, pairs) {
    return `<label class="own-field"><span>${esc(label)}</span>
      <select data-own-field="${id}">${pairs
        .map(([v, lab]) => `<option value="${esc(v)}" ${String(v) === String(value) ? "selected" : ""}>${esc(lab)}</option>`)
        .join("")}</select></label>`;
  }

  function companyHome() {
    const table = rows.length
        ? `<table class="ledger own-table"><thead><tr>
          <th>${esc(t("col_plate"))}</th>
          <th>${esc(t("own_price"))}</th><th>${esc(t("own_col_status"))}</th>
        </tr></thead><tbody>
        ${rows
          .map((r) => {
            const price = r.snapshot && r.snapshot.price != null ? money(r.snapshot.price) : t("dash");
            return `<tr data-own-open="${esc(r.id)}">
              ${plateCell(r)}
              <td class="paid">${esc(price)}</td><td>${statusChip(r.status)}</td></tr>`;
          })
          .join("")}
      </tbody></table>`
      : emptyState(t("own_empty_list"));
    const drafts = rows.filter((r) => r.status === "draft").length;
    const review = rows.filter((r) => r.status === "in_review" || r.status === "awaiting_dg").length;
    const approved = rows.filter((r) => r.status === "approved").length;
    return `<div class="own-panel">
      <div class="own-toolbar">
        <p class="own-workline">${esc(t("own_kpi_waiting"))} <strong>${drafts}</strong> · ${esc(t("own_kpi_review"))} <strong>${review}</strong> · ${esc(t("own_kpi_approved"))} <strong>${approved}</strong></p>
        <button type="button" class="stamp" data-own-new>${esc(t("own_new"))}</button>
      </div>${table}
    </div>`;
  }

  function wizNav() {
    const back = step > 1 ? `<button type="button" class="paper-btn" data-own-back>${esc(t("strategy_back"))}</button>` : `<button type="button" class="paper-btn" data-own-cancel>${esc(t("own_cancel"))}</button>`;
    let nextLab = t("strategy_next");
    if (step === 4) nextLab = t("own_submit");
    const nextOff = step === 3 && (!quote || quote.empty) ? " disabled" : "";
    const titled = plateFact && plateFact.already_titled;
    const nextOff4 = step === 4 && (!draft.file || !quote || quote.empty || titled) ? " disabled" : "";
    return `<footer class="sk-wiz-bar own-bar">${back}
      <button type="button" class="stamp" data-own-next${step === 4 ? nextOff4 : nextOff}>${esc(nextLab)}</button>
    </footer>`;
  }

  function stepEntity() {
    const types = (meta.entity_types || []).map((k) => [k, entityLabel(k)]);
    return `<section class="sk-card own-card">
      <header class="sk-card-head"><span class="sk-idx">01</span><div>
        <h2 class="sk-card-title">${esc(t("own_step_entity"))}</h2>
        <p class="sk-lead">${esc(t("own_entity_lead"))}</p>
      </div></header>
      <div class="own-grid">
        ${fieldSelect("entity_type", t("own_entity_type"), draft.entity_type, types)}
        <label class="own-field"><span>${esc(t("own_entity_name"))}</span>
          <input data-own-field="entity_name" type="text" maxlength="120" value="${esc(draft.entity_name)}" autocomplete="organization" />
        </label>
        <label class="own-field own-file"><span>${esc(t("own_letter"))}</span>
          <input data-own-file type="file" accept="application/pdf,.pdf" />
          <em>${draft.file ? esc(draft.file.name) : esc(t("own_letter_need"))}</em>
        </label>
      </div>
      <p class="table-hint">${esc(t("own_entity_pending"))}</p>
    </section>`;
  }

  function stepPlate() {
    const cats = (meta.categories || []).map((c) => [c.category_id, t("category_n", { n: c.category_id })]);
    const kinds = (meta.kinds || []).map((k) => [k, kindLabel(k)]);
    const pats = (meta.patterns || []).map((p) => [p, patLabel(p)]);
    const ymin = meta.settings.years_min;
    const ymax = meta.settings.years_max;
    return `<section class="sk-card own-card">
      <header class="sk-card-head"><span class="sk-idx">02</span><div>
        <h2 class="sk-card-title">${esc(t("own_step_plate"))}</h2>
        <p class="sk-lead">${esc(t("own_plate_lead"))}</p>
      </div></header>
      <div class="own-grid">
        <label class="own-field"><span>${esc(t("plate_number"))}</span>
          <input data-own-field="plate" type="text" inputmode="numeric" maxlength="6" dir="ltr" value="${esc(draft.plate)}" />
        </label>
        ${fieldSelect("plate_type", t("kind"), draft.plate_type, kinds)}
        ${fieldSelect("category_id", t("category"), draft.category_id, cats)}
        ${fieldSelect("pattern", t("pattern"), draft.pattern, pats)}
        <label class="own-field"><span>${esc(t("own_years"))}</span>
          <input data-own-field="years" type="number" min="${ymin}" max="${ymax}" value="${esc(draft.years)}" />
        </label>
      </div>
      <p class="table-hint">${esc(t("own_pattern_hint"))}</p>
      ${plateCard()}
    </section>`;
  }

  function stepPrice() {
    if (quoteErr) return `<section class="sk-card own-card"><p class="honest">${esc(quoteErr)}</p></section>`;
    if (!quote) return `<section class="sk-card own-card"><p class="table-hint">${esc(t("own_quote_wait"))}</p></section>`;
    if (quote.empty) {
      return `<section class="sk-card own-card">
        <header class="sk-card-head"><span class="sk-idx">03</span><div>
          <h2 class="sk-card-title">${esc(t("own_step_price"))}</h2>
          <p class="sk-lead">${esc(t("own_empty_window"))}</p>
        </div></header>
      </section>`;
    }
    const rowsHtml = (quote.rows || [])
      .map(
        (r) =>
          `<tr><td>${esc(r.plate)}</td><td>${esc(r.sale_date)}</td><td class="paid">${esc(money(r.sale_price))}</td></tr>`
      )
      .join("");
    return `<section class="sk-card own-card">
      <header class="sk-card-head"><span class="sk-idx">03</span><div>
        <h2 class="sk-card-title">${esc(t("own_step_price"))}</h2>
        <p class="sk-lead">${esc(t("own_price_lead"))}</p>
      </div></header>
      <div class="own-math">
        <p>${esc(t("own_math_n", { n: quote.n }))}</p>
        <p>${esc(t("own_math_avg"))} <strong>${esc(money(quote.average))}</strong></p>
        <p>${esc(t("own_math_pct", { n: quote.multiplier_pct }))}</p>
        <p class="own-price">${esc(t("own_math_price"))} <strong>${esc(money(quote.price))}</strong></p>
      </div>
      <p class="file-cite">${esc(t("own_sample_note"))}</p>
      <table class="ledger own-table"><thead><tr>
        <th>${esc(t("col_plate"))}</th><th>${esc(t("col_date"))}</th><th>${esc(t("col_price"))}</th>
      </tr></thead><tbody>${rowsHtml}</tbody></table>
    </section>`;
  }

  function stepConfirm() {
    const q = quote || {};
    return `<section class="sk-card own-card">
      <header class="sk-card-head"><span class="sk-idx">04</span><div>
        <h2 class="sk-card-title">${esc(t("own_step_confirm"))}</h2>
        <p class="sk-lead">${esc(t("own_confirm_lead"))}</p>
      </div></header>
      <ul class="own-facts">
        <li>${esc(draft.entity_name)} · ${esc(entityLabel(draft.entity_type))}</li>
        <li>${esc(draft.plate)} · ${esc(kindLabel(draft.plate_type))} · ${esc(t("category_n", { n: draft.category_id }))} · ${esc(patLabel(draft.pattern))}</li>
        <li>${esc(t("own_years_n", { n: draft.years }))} · ${esc(money(q.price))}</li>
        <li>${esc(draft.file ? draft.file.name : t("own_letter_need"))}</li>
      </ul>
      ${plateCard()}
      <p class="own-pay" aria-disabled="true">${esc(t("own_payment_off"))}</p>
    </section>`;
  }

  function companyWizard() {
    const body = step === 1 ? stepEntity() : step === 2 ? stepPlate() : step === 3 ? stepPrice() : stepConfirm();
    return `<div class="sk-wiz own-wiz">${rail(step)}<div class="sk-wiz-main">${body}${wizNav()}</div></div>`;
  }

  function fmtWhen(iso) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso || "");
    const loc = typeof I18n !== "undefined" && I18n.get() === "ar" ? "ar-AE" : "en-GB";
    return d.toLocaleString(loc, {
      day: "numeric",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function decisionChip(d) {
    const v = String(d || "");
    const low = v.toLowerCase();
    const cls = low === "accept" || low === "approved" ? "is-approved" : low === "reject" || low === "rejected" ? "is-rejected" : "is-draft";
    const label = v ? v.charAt(0).toUpperCase() + v.slice(1) : v;
    return `<span class="status-pill ${cls}">${esc(label)}</span>`;
  }

  function timeline(r) {
    const ev = r.events || [];
    if (!ev.length) return "";
    return `<section class="own-log">
      <h3 class="own-h">${esc(t("own_activity"))}</h3>
      <ol class="own-time">${ev
        .map((e) => {
          const poc = e.kind === "adtr" || e.kind === "sms";
          const lab = t("own_ev_" + e.kind) !== "own_ev_" + e.kind ? t("own_ev_" + e.kind) : e.kind;
          return `<li>
            <time>${esc(fmtWhen(e.at))}</time>
            <span>${esc(lab)}</span>
            ${poc ? `<em class="own-poc">${esc(t("own_poc"))}</em>` : ""}
          </li>`;
        })
        .join("")}</ol>
    </section>`;
  }

  function votesBlock(r) {
    const votes = r.votes || {};
    const keys = Object.keys(votes);
    const cards = keys.length
      ? keys
          .map((k) => {
            const v = votes[k];
            return `<article class="own-vote">
              <span class="own-vote-who">${esc(v.label || k)}</span>
              ${decisionChip(v.decision)}
              <span class="own-vote-note">${esc(v.remark || "")}</span>
            </article>`;
          })
          .join("")
      : `<article class="own-vote is-empty">${esc(t("own_no_votes"))}</article>`;
    const dg = r.dg
      ? `<article class="own-vote own-dg">
          <span class="own-vote-who">${esc(t("own_role_dg"))}</span>
          ${decisionChip(r.dg.decision)}
          <span class="own-vote-note">${esc(r.dg.remark || "")}</span>
        </article>`
      : "";
    return `<section class="own-board-wrap">
      <h3 class="own-h">${esc(t("own_committee"))}</h3>
      <div class="own-board">${cards}${dg}</div>
    </section>`;
  }

  function caseView(r, mode) {
    const snap = r.snapshot || r.quote || {};
    const letter = r.has_letter
      ? `<a class="open-book" href="/api/mulkiya/requests/${esc(r.id)}/letter?role=${encodeURIComponent(role)}" target="_blank" rel="noopener">${esc(t("own_open_letter"))}</a>`
      : "";
    let actions = "";
    if (mode === "review" && r.status === "in_review" && !(r.votes && r.votes[role])) {
      actions += `<div class="own-decide">
        <textarea data-own-remark rows="3" maxlength="500" placeholder="${esc(t("own_remark"))}">${esc(remark)}</textarea>
        <div class="own-actions">
          <button type="button" class="stamp" data-own-vote="accept">${esc(t("own_accept"))}</button>
          <button type="button" class="paper-btn" data-own-vote="reject">${esc(t("own_reject"))}</button>
        </div>
      </div>`;
    }
    if (mode === "dg" && r.status === "awaiting_dg") {
      actions += `<div class="own-decide">
        <textarea data-own-remark rows="3" maxlength="500" placeholder="${esc(t("own_remark"))}">${esc(remark)}</textarea>
        <div class="own-actions">
          <button type="button" class="stamp" data-own-decide="accept">${esc(t("own_accept"))}</button>
          <button type="button" class="paper-btn" data-own-decide="reject">${esc(t("own_reject"))}</button>
        </div>
      </div>`;
    }
    if (mode === "admin" && r.status === "approved") {
      actions += `<div class="own-actions"><button type="button" class="stamp" data-own-recalc="${esc(r.id)}">${esc(t("own_recalc"))}</button></div>`;
    }
    return `<article class="own-case">
      <header class="own-case-head">
        <button type="button" class="paper-btn" data-own-home>${esc(t("own_back_list"))}</button>
        ${statusChip(r.status)}
      </header>
      <div class="own-case-top">
        <div class="own-case-hero">${
          typeof plateFace === "function"
            ? plateFace(
                { plate_number: r.plate, category_id: r.category_id, plate_type: r.plate_type || "private" },
                "mini"
              )
            : ""
        }</div>
        <div class="own-case-id">
          <div class="own-case-title">
            <h2>${esc(r.plate)}</h2>
            <p>${esc(t("category_n", { n: r.category_id }))} · ${esc(kindLabel(r.plate_type || "private"))} · ${esc(r.entity_name || "")}</p>
          </div>
          <p class="own-price">${esc(money(snap.price))}</p>
          <ul class="own-formula">
            <li><span>${esc(t("own_math_avg"))}</span><strong>${esc(money(snap.average))}</strong></li>
            <li><span>${esc(t("own_share"))}</span><strong>${esc(snap.multiplier_pct)}%</strong></li>
            <li><span>${esc(t("own_years"))}</span><strong>${esc(t("own_years_n", { n: snap.years }))}</strong></li>
          </ul>
          ${letter ? `<div class="own-case-meta">${letter}</div>` : ""}
        </div>
      </div>
      ${votesBlock(r)}
      ${actions}
      ${timeline(r)}
    </article>`;
  }

  function queueView(mode) {
    const want = mode === "review" ? "in_review" : "awaiting_dg";
    const mine = rows.filter((r) => r.status === want);
    const extra = rows.filter((r) => r.status !== want);
    const table = (list) =>
      list.length
        ? `<table class="ledger own-table"><thead><tr>
            <th>${esc(t("col_plate"))}</th>
            <th>${esc(t("own_price"))}</th><th>${esc(t("own_col_status"))}</th>
          </tr></thead><tbody>
          ${list
            .map((r) => {
              const price = r.snapshot && r.snapshot.price != null ? money(r.snapshot.price) : t("dash");
              return `<tr data-own-open="${esc(r.id)}">${plateCell(r)}
                <td class="paid">${esc(price)}</td><td>${statusChip(r.status)}</td></tr>`;
            })
            .join("")}
        </tbody></table>`
        : emptyState(t("own_queue_empty"));
    if (view === "case" && caseRow) return caseView(caseRow, mode);
    return `${kpiStrip()}<h2 class="own-h">${esc(mode === "review" ? t("own_queue_review") : t("own_queue_dg"))}</h2>
      <div class="sheet-card">${table(mine)}</div>
      ${extra.length ? `<h2 class="own-h">${esc(t("own_queue_other"))}</h2><div class="sheet-card">${table(extra)}</div>` : ""}`;
  }

  function adminView() {
    if (view === "case" && caseRow) return caseView(caseRow, "admin");
    const s = meta.settings || {};
    const names = (s.reviewer_names || []).map((n, i) => `<input data-own-rname="${i}" type="text" value="${esc(n)}" />`).join("");
    const adtr = (feed.adtr || [])
      .slice()
      .reverse()
      .map((x) => `<li>${esc(x.at)} · ${esc(x.plate)} · ${esc(money(x.price))}</li>`)
      .join("") || `<li>${esc(t("dash"))}</li>`;
    const sms = (feed.sms || [])
      .slice()
      .reverse()
      .map((x) => `<li>${esc(x.at)} · ${esc(x.message || x.plate)}</li>`)
      .join("") || `<li>${esc(t("dash"))}</li>`;
    const approved = rows.filter((r) => r.status === "approved");
    const appTable = approved.length
      ? `<table class="ledger own-table"><thead><tr>
          <th>${esc(t("col_plate"))}</th><th>${esc(t("own_price"))}</th><th></th>
        </tr></thead><tbody>
        ${approved
          .map(
            (r) =>
              `<tr data-own-open="${esc(r.id)}">${plateCell(r)}
              <td class="paid">${esc(money(r.snapshot && r.snapshot.price))}</td>
              <td><button type="button" class="paper-btn" data-own-recalc="${esc(r.id)}">${esc(t("own_recalc"))}</button></td></tr>`
          )
          .join("")}
      </tbody></table>`
      : emptyState(t("own_no_approved"));
    return `${kpiStrip()}<form class="sk-card own-card" data-own-settings>
      <h2>${esc(t("own_settings"))}</h2>
      <div class="own-grid">
        <label class="own-field"><span>${esc(t("own_multiplier"))}</span>
          <input data-own-set="multiplier_pct" type="number" min="1" max="200" value="${esc(s.multiplier_pct)}" />
        </label>
        <label class="own-field"><span>${esc(t("own_default_years"))}</span>
          <input data-own-set="default_years" type="number" min="1" max="10" value="${esc(s.default_years)}" />
        </label>
        <label class="own-field"><span>${esc(t("own_reviewer_n"))}</span>
          <input data-own-set="reviewer_count" type="number" min="1" max="7" value="${esc(s.reviewer_count)}" />
        </label>
        <label class="own-check"><input data-own-set="include_category_10" type="checkbox" ${s.include_category_10 ? "checked" : ""} />
          <span>${esc(t("own_include_10"))}</span></label>
      </div>
      <p class="own-names-lab">${esc(t("own_reviewer_names"))}</p>
      <div class="own-names">${names}</div>
      <button type="submit" class="stamp">${esc(t("own_save_settings"))}</button>
    </form>
    <div class="own-split">
      <section class="sk-card own-card"><h2>${esc(t("own_adtr_feed"))}</h2><ol class="own-feed">${adtr}</ol></section>
      <section class="sk-card own-card"><h2>${esc(t("own_sms_log"))}</h2><ol class="own-feed">${sms}</ol></section>
    </div>
    <section class="sk-card own-card"><h2>${esc(t("own_approved"))}</h2>${appTable}</section>`;
  }

  function paint() {
    const el = desk();
    if (!el) return;
    if (painting) return;
    painting = true;
    try {
      fillRoleSelect();
      const workOnly = isReviewer() || role === "dg" || role === "admin";
      const panel = $("panel-own");
      if (panel) panel.classList.toggle("own-work", workOnly);
      const head = document.querySelector("#panel-own .own-head");
      if (head) head.hidden = view === "case" || view === "wizard";
      const banner = document.querySelector(".own-banner");
      if (banner) banner.hidden = true;
      let html = "";
      if (err) html += `<p class="honest">${esc(err)}</p>`;
      if (role === "company" && view !== "wizard" && view !== "case") html += activityBrief();
      if (role === "company") {
        html += view === "wizard" ? companyWizard() : view === "case" && caseRow ? caseView(caseRow, "company") : companyHome();
      } else if (isReviewer()) html += queueView("review");
      else if (role === "dg") html += queueView("dg");
      else html += adminView();
      el.innerHTML = html;
    } finally {
      painting = false;
    }
  }

  async function reloadDesk() {
    err = "";
    try {
      await loadMeta();
      await loadRows();
      if (role === "company") await loadActivity();
      else activity = null;
      if (role === "admin") {
        try {
          await loadFeed();
        } catch (e) {
          feed = { adtr: [], sms: [] };
        }
      }
      if (currentId && (view === "case" || view === "wizard")) {
        try {
          await loadCase(currentId);
        } catch (e) {
          currentId = null;
          caseRow = null;
          view = "home";
        }
      }
    } catch (e) {
      err = e.message;
    }
    paint();
  }

  async function goNext() {
    err = "";
    if (step === 1) {
      if (!draft.entity_name.trim()) {
        err = t("own_need_name");
        paint();
        return;
      }
      if (!draft.file) {
        err = t("own_letter_need");
        paint();
        return;
      }
      step = 2;
      paint();
      return;
    }
    if (step === 2) {
      if (!/^\d{1,6}$/.test(draft.plate)) {
        err = t("own_need_plate");
        paint();
        return;
      }
      await loadPlateFact();
      await refreshQuote();
      step = 3;
      paint();
      return;
    }
    if (step === 3) {
      if (!quote || quote.empty) {
        err = t("own_empty_window");
        paint();
        return;
      }
      step = 4;
      paint();
      return;
    }
    if (busy) return;
    await loadPlateFact();
    if (plateFact && plateFact.already_titled) {
      err = t("own_already");
      paint();
      return;
    }
    busy = true;
    paint();
    try {
      const created = await api("/api/mulkiya/requests", {
        method: "POST",
        json: {
          plate: draft.plate,
          category_id: Number(draft.category_id),
          plate_type: draft.plate_type,
          pattern: draft.pattern,
          years: Number(draft.years),
          entity_type: draft.entity_type,
          entity_name: draft.entity_name.trim(),
        },
      });
      const fd = new FormData();
      fd.append("file", draft.file, draft.file.name || "letter.pdf");
      await api("/api/mulkiya/requests/" + encodeURIComponent(created.id) + "/letter", { method: "POST", body: fd });
      const done = await api("/api/mulkiya/requests/" + encodeURIComponent(created.id) + "/submit", { method: "POST" });
      currentId = done.id;
      caseRow = done;
      view = "case";
      step = 1;
      draft = blankDraft();
      quote = null;
      await loadRows();
    } catch (e) {
      err = e.message;
    }
    busy = false;
    paint();
  }

  async function onVote(kind, decide) {
    if (!caseRow) return;
    const box = document.querySelector("[data-own-remark]");
    remark = box ? box.value.trim() : remark;
    if (!remark) {
      err = t("own_need_remark");
      paint();
      return;
    }
    try {
      const path = decide
        ? `/api/mulkiya/requests/${encodeURIComponent(caseRow.id)}/decide`
        : `/api/mulkiya/requests/${encodeURIComponent(caseRow.id)}/vote`;
      caseRow = await api(path, { method: "POST", json: { decision: kind, remark } });
      remark = "";
      await loadRows();
    } catch (e) {
      err = e.message;
    }
    paint();
  }

  function bind() {
    if (bound) return;
    bound = true;
    window.addEventListener("plate-session-change", async (e) => {
      const s = e.detail;
      if (!s || !s.role || s.role === role) return;
      persistRole(s.role);
      view = "home";
      currentId = null;
      caseRow = null;
      remark = "";
      await reloadDesk();
    });
    document.addEventListener("click", async (e) => {
      const n = e.target.closest("[data-own-new]");
      if (n) {
        view = "wizard";
        step = 1;
        draft = blankDraft();
        if (meta && meta.settings) {
          draft.years = meta.settings.default_years;
          if (meta.categories[0]) draft.category_id = meta.categories[0].category_id;
        }
        quote = null;
        plateFact = null;
        paint();
        return;
      }
      const cancel = e.target.closest("[data-own-cancel]");
      if (cancel) {
        view = "home";
        paint();
        return;
      }
      const home = e.target.closest("[data-own-home]");
      if (home) {
        view = "home";
        caseRow = null;
        currentId = null;
        await loadRows();
        paint();
        return;
      }
      const back = e.target.closest("[data-own-back]");
      if (back) {
        step = Math.max(1, step - 1);
        paint();
        return;
      }
      const next = e.target.closest("[data-own-next]");
      if (next && !next.disabled) {
        await goNext();
        return;
      }
      const goto = e.target.closest("[data-own-goto]");
      if (goto) {
        const nstep = Number(goto.getAttribute("data-own-goto"));
        if (nstep >= 1 && nstep <= step) {
          step = nstep;
          if (step === 3) await refreshQuote();
          paint();
        }
        return;
      }
      const open = e.target.closest("[data-own-open]");
      if (open && $("panel-own") && $("panel-own").contains(open)) {
        try {
          await loadCase(open.getAttribute("data-own-open"));
          view = "case";
          remark = "";
        } catch (ex) {
          err = ex.message;
        }
        paint();
        return;
      }
      const voteBtn = e.target.closest("[data-own-vote]");
      if (voteBtn) {
        await onVote(voteBtn.getAttribute("data-own-vote"), false);
        return;
      }
      const decBtn = e.target.closest("[data-own-decide]");
      if (decBtn) {
        await onVote(decBtn.getAttribute("data-own-decide"), true);
        return;
      }
      const rec = e.target.closest("[data-own-recalc]");
      if (rec) {
        try {
          const child = await api("/api/mulkiya/requests/" + encodeURIComponent(rec.getAttribute("data-own-recalc")) + "/recalculate", {
            method: "POST",
          });
          await loadRows();
          caseRow = child;
          currentId = child.id;
          view = "case";
        } catch (ex) {
          err = ex.message;
        }
        paint();
      }
    });
    document.addEventListener("change", async (e) => {
      const file = e.target.closest("[data-own-file]");
      if (file && file.files && file.files[0]) {
        draft.file = file.files[0];
        paint();
        return;
      }
      const field = e.target.closest("[data-own-field]");
      if (!field) return;
      const key = field.getAttribute("data-own-field");
      let val = field.value;
      if (key === "plate") val = String(val).replace(/\D/g, "").slice(0, 6);
      if (key === "category_id" || key === "years") val = Number(val);
      draft[key] = val;
      if (key === "plate") await suggest();
      if (step === 2 && (key === "plate" || key === "category_id")) await loadPlateFact();
      if (step === 3 && (key === "plate" || key === "pattern" || key === "category_id" || key === "years")) {
        await refreshQuote();
      }
      paint();
    });
    document.addEventListener("input", (e) => {
      const rem = e.target.closest("[data-own-remark]");
      if (rem) remark = rem.value;
    });
    document.addEventListener("submit", async (e) => {
      const form = e.target.closest("[data-own-settings]");
      if (!form) return;
      e.preventDefault();
      const body = {
        multiplier_pct: Number(form.querySelector('[data-own-set="multiplier_pct"]').value),
        default_years: Number(form.querySelector('[data-own-set="default_years"]').value),
        reviewer_count: Number(form.querySelector('[data-own-set="reviewer_count"]').value),
        include_category_10: form.querySelector('[data-own-set="include_category_10"]').checked,
        reviewer_names: [...form.querySelectorAll("[data-own-rname]")].map((i) => i.value.trim()),
      };
      try {
        await api("/api/mulkiya/settings", { method: "PUT", json: body });
        await reloadDesk();
      } catch (ex) {
        err = ex.message;
        paint();
      }
    });
  }

  async function init() {
    bind();
    persistRole(savedRole());
    try {
      await loadMeta();
      await loadRows();
      if (role === "company") await loadActivity();
      else activity = null;
      paint();
    } catch (e) {
      err = e.message;
      paint();
    }
  }

  async function load() {
    view = view === "wizard" ? "wizard" : "home";
    await reloadDesk();
  }

  function refresh() {
    paint();
  }

  function getState() {
    return { role, view, step, id: currentId, status: caseRow && caseRow.status };
  }

  return { init, load, refresh, api: { getState } };
})();

Mulkiya.init();
