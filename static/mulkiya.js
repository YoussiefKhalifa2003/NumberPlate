const Mulkiya = (() => {
  const ROLE_KEY = "plate-own-role";
  const t = (k, v) => I18n.t(k, v);

  let meta = null;
  let role = "company";
  let rows = [];
  let view = "home";
  let step = 1;
  let currentId = null;
  let editingId = null;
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
  let plateFact = null;
  let ignorePlateChange = false;
  let lookupGen = 0;

  function blankDraft() {
    return {
      entity_type: "private",
      applicant: "company",
      entity_name: "",
      plate: "",
      plate_type: "private",
      category_id: 4,
      pattern: "palindrome",
      years: 5,
      multiplier_pct: 25,
      file: null,
      licenceFile: null,
      repFile: null,
      extraFiles: {},
      letter_ok: false,
      existingLetter: false,
      existingLicence: false,
      existingRep: false,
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
      if (role === "evaluator") return r.status === "submitted" || r.status === "needs_reeval";
      if (role === "admin") return r.status === "approved" && r.applicant !== "individual" && !(r.itc && r.itc.paid);
      return r.status === "draft";
    }).length;
    const review = rows.filter((r) => r.status === "in_review" || r.status === "awaiting_dg").length;
    const approved = rows.filter((r) => r.status === "approved").length;
    const waitingLab = role === "admin" ? t("own_itc_queue") : role === "evaluator" ? t("own_eval_queue") : t("own_kpi_waiting");
    const cell = (lab, n, mark) =>
      `<article class="kpi"><div class="kpi-head">${typeof Marks !== "undefined" ? Marks.tile(mark, "mark-sm") : ""}<p class="kpi-label">${esc(lab)}</p></div><p class="kpi-value">${n}</p></article>`;
    return `<div class="kpi-strip own-kpis">
      ${cell(waitingLab, waiting, "waiting")}
      ${cell(t("own_kpi_review"), review, "review")}
      ${cell(t("own_kpi_approved"), approved, "approved")}
    </div>`;
  }

  async function loadMeta() {
    meta = await api("/api/mulkiya/meta");
    role = savedRole();
    const allowed = new Set(["company", "evaluator", "dg", "admin", ...(meta.reviewer_ids || [])]);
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

  async function loadPlateFact(gen) {
    const token = gen == null ? lookupGen : gen;
    const plate = String(draft.plate || "");
    const cid = draft.category_id;
    if (!/^\d{1,6}$/.test(plate)) {
      if (token === lookupGen) plateFact = null;
      return;
    }
    try {
      const hit = await api(
        "/api/mulkiya/lookup?plate=" + encodeURIComponent(plate) + "&category_id=" + encodeURIComponent(cid)
      );
      if (token !== lookupGen) return;
      plateFact = hit;
    } catch (e) {
      if (token !== lookupGen) return;
      plateFact = null;
    }
  }

  async function syncPlate() {
    const gen = ++lookupGen;
    await loadPlateFact(gen);
    await refreshQuote(gen);
    return gen === lookupGen;
  }

  function plateCard() {
    if (!plateFact || !/^\d{1,6}$/.test(String(draft.plate || ""))) return "";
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
    return `<div class="own-plate-fact">
      <ul class="own-facts">
        <li>${esc(stock)}</li>
        <li>${esc(grant)}</li>
        <li>${esc(xfer)}</li>
        ${pattern}
        ${auction}
      </ul>
    </div>`;
  }

  function plateVerdict() {
    if (!/^\d{1,6}$/.test(String(draft.plate || ""))) return "";
    if (!plateFact) return `<p class="table-hint">${esc(t("own_lookup_wait"))}</p>`;
    if (plateFact.already_titled) return `<p class="honest">${esc(t("own_already"))}</p>`;
    if (role === "company") return `<p class="own-ready">${esc(t("own_ready"))}</p>`;
    if (!quote) return `<p class="table-hint">${esc(t("own_lookup_wait"))}</p>`;
    if (quote.empty) return `<p class="honest">${esc(t("own_empty_window"))}</p>`;
    return `<p class="own-ready">${esc(t("own_ready"))}</p>`;
  }

  async function refreshQuote(gen) {
    const token = gen == null ? lookupGen : gen;
    const plate = String(draft.plate || "");
    const cid = Number(draft.category_id);
    const pattern = draft.pattern;
    const years = Number(draft.years);
    if (token === lookupGen) {
      quoteErr = "";
      quote = null;
    }
    if (!plate) return;
    try {
      const next = await api("/api/mulkiya/quote", {
        method: "POST",
        json: { plate, category_id: cid, pattern, years },
      });
      if (token !== lookupGen) return;
      quote = next;
      if (quote.suggested_pattern && !draft.pattern) draft.pattern = quote.suggested_pattern;
    } catch (e) {
      if (token !== lookupGen) return;
      quoteErr = e.message;
    }
  }

  let suggestGen = 0;

  async function suggest() {
    const plate = draft.plate;
    if (!plate || !/^\d{1,6}$/.test(plate)) return;
    const gen = ++suggestGen;
    try {
      const s = await api("/api/mulkiya/suggest?plate=" + encodeURIComponent(plate));
      if (gen !== suggestGen || draft.plate !== plate) return;
      draft.pattern = s.pattern;
      const sel = document.querySelector('#own-desk [data-own-field="pattern"]');
      if (sel) sel.value = draft.pattern;
    } catch (e) {
      /* keep the pattern they picked */
    }
  }

  function desk() {
    return $("own-desk");
  }

  function rail(n) {
    const items = [
      [1, t("own_step_entity")],
      [2, t("own_step_plate")],
      [3, t("own_step_confirm")],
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
          <th>${esc(t("own_price"))}</th><th>${esc(t("own_col_status"))}</th><th class="own-act-cell"></th>
        </tr></thead><tbody>
        ${rows
          .map((r) => {
            const price = r.snapshot && r.snapshot.price != null ? money(r.snapshot.price) : t("dash");
            const edit = r.status === "draft" ? `<button type="button" class="paper-btn" data-own-edit="${esc(r.id)}">${esc(t("own_edit"))}</button>` : "";
            const drop = r.status === "draft" || r.status === "approved" ? `<button type="button" class="paper-btn" data-own-delete="${esc(r.id)}">${esc(t("own_delete"))}</button>` : "";
            return `<tr data-own-open="${esc(r.id)}">
              ${plateCell(r)}
              <td class="paid">${esc(price)}</td><td>${statusChip(r.status)}</td>
              <td class="own-act-cell"><div class="own-row-actions">${edit}${drop}</div></td></tr>`;
          })
          .join("")}
      </tbody></table>`
      : emptyState(t("own_empty_list"));
    const drafts = rows.filter((r) => r.status === "draft").length;
    const review = rows.filter((r) => r.status === "in_review" || r.status === "awaiting_dg").length;
    const approved = rows.filter((r) => r.status === "approved").length;
    const saved = rows.filter((r) => r.status === "completed").length;
    return `<div class="own-panel">
      <div class="own-toolbar">
        <p class="own-workline">${esc(t("own_kpi_waiting"))} <strong>${drafts}</strong> · ${esc(t("own_kpi_review"))} <strong>${review}</strong> · ${esc(t("own_kpi_approved"))} <strong>${approved}</strong> · ${esc(t("own_kpi_saved"))} <strong>${saved}</strong></p>
        <button type="button" class="stamp" data-own-new>${esc(t("own_new"))}</button>
      </div>${table}
    </div>`;
  }

  function wizNav() {
    const back = step > 1 ? `<button type="button" class="paper-btn" data-own-back>${esc(t("strategy_back"))}</button>` : `<button type="button" class="paper-btn" data-own-cancel>${esc(t("own_cancel"))}</button>`;
    let nextLab = t("strategy_next");
    if (step === 3) nextLab = t("own_submit_company");
    const plateBlocked =
      step === 2 &&
      /^\d{1,6}$/.test(String(draft.plate || "")) &&
      plateFact &&
      quote &&
      (plateFact.already_titled || quote.empty);
    const nextOff = plateBlocked || (step === 3 && (!quote || quote.empty)) ? " disabled" : "";
    const titled = plateFact && plateFact.already_titled;
    const docsReady =
      draft.applicant === "individual" ||
      ((draft.file || draft.existingLetter) && (draft.licenceFile || draft.existingLicence) && (draft.repFile || draft.existingRep));
    const nextOff4 = step === 3 && (!docsReady || titled) ? " disabled" : "";
    return `<footer class="sk-wiz-bar">${back}
      <button type="button" class="stamp" data-own-next${step === 3 ? nextOff4 : nextOff}>${esc(nextLab)}</button>
    </footer>`;
  }

  function extraDocFields() {
    const docs = ((meta && meta.settings && meta.settings.extra_docs) || []).filter(
      (d) => !d.entity_type || d.entity_type === "all" || d.entity_type === draft.entity_type
    );
    return docs
      .map((d) => {
        const file = draft.extraFiles && draft.extraFiles[d.label];
        return `<label class="own-field own-file"><span>${esc(d.label)}</span>
          <input data-own-extra="${esc(d.label)}" type="file" accept="application/pdf,.pdf" />
          <em>${file ? esc(file.name) : esc(t("own_extra_need"))}</em>
        </label>`;
      })
      .join("");
  }

  function stepEntity() {
    const types = (meta.entity_types || []).map((k) => [k, entityLabel(k)]);
    return `<section class="sk-card own-card">
      <header class="sk-card-head"><span class="sk-idx">01</span><div>
        <h2 class="sk-card-title">${esc(t("own_step_entity"))}</h2>
        <p class="sk-lead">${esc(t("own_entity_lead"))}</p>
      </div></header>
      <div class="own-grid own-identity">
        ${fieldSelect("applicant", t("own_applicant"), draft.applicant || "company", [["company", t("own_applicant_company")], ["individual", t("own_applicant_individual")]])}
        ${draft.applicant === "individual" ? "" : fieldSelect("entity_type", t("own_entity_type"), draft.entity_type, types)}
        <label class="own-field"><span>${esc(draft.applicant === "individual" ? t("own_person_name") : t("own_entity_name"))}</span>
          <input data-own-field="entity_name" type="text" maxlength="120" value="${esc(draft.entity_name)}" autocomplete="organization" />
        </label>
      </div>
      ${draft.applicant === "individual" ? `<p class="table-hint">${esc(t("own_tamm_later"))}</p>` : `<div class="own-grid own-docs">
        <label class="own-field own-file"><span>${esc(t("own_letter"))}</span>
          <input data-own-file="letter" type="file" accept="application/pdf,.pdf" />
          <em>${draft.file ? esc(draft.file.name) : draft.existingLetter ? esc(t("own_letter_kept")) : esc(t("own_letter_need"))}</em>
        </label>
        <label class="own-field own-file"><span>${esc(t("own_licence"))}</span>
          <input data-own-file="licence" type="file" accept="application/pdf,.pdf" />
          <em>${draft.licenceFile ? esc(draft.licenceFile.name) : draft.existingLicence ? esc(t("own_letter_kept")) : esc(t("own_licence_need"))}</em>
        </label>
        <label class="own-field own-file"><span>${esc(t("own_rep_card"))}</span>
          <input data-own-file="rep_card" type="file" accept="application/pdf,.pdf" />
          <em>${draft.repFile ? esc(draft.repFile.name) : draft.existingRep ? esc(t("own_letter_kept")) : esc(t("own_rep_need"))}</em>
        </label>
        ${extraDocFields()}
      </div>`}
      <p class="table-hint">${esc(t("own_entity_pending"))}</p>
    </section>`;
  }

  function stepPlate() {
    const cats = (meta.categories || []).map((c) => [c.category_id, t("category_n", { n: c.category_id })]);
    const kinds = (meta.kinds || []).map((k) => [k, kindLabel(k)]);
    const pats = (meta.patterns || []).map((p) => [p, patLabel(p)]);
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
      </div>
      <p class="table-hint">${esc(t("own_pattern_hint"))}</p>
      <div class="own-plate-help">
        <p>${esc(t("own_pick_rule"))}</p>
        <button type="button" class="paper-btn" data-own-example>${esc(t("own_try_example"))}</button>
      </div>
      ${plateVerdict()}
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
    return `<section class="sk-card own-card">
      <header class="sk-card-head"><span class="sk-idx">03</span><div>
        <h2 class="sk-card-title">${esc(t("own_step_confirm"))}</h2>
        <p class="sk-lead">${esc(t("own_confirm_lead"))}</p>
      </div></header>
      <ul class="own-facts">
        <li>${esc(draft.entity_name)} · ${esc(draft.applicant === "individual" ? t("own_applicant_individual") : entityLabel(draft.entity_type))}</li>
        <li>${esc(draft.plate)} · ${esc(kindLabel(draft.plate_type))} · ${esc(t("category_n", { n: draft.category_id }))} · ${esc(patLabel(draft.pattern))}</li>
        ${draft.applicant === "individual" ? "" : `<li>${esc(draft.file ? draft.file.name : t("own_letter_need"))}</li>
        <li>${esc(draft.licenceFile ? draft.licenceFile.name : t("own_licence_need"))}</li>
        <li>${esc(draft.repFile ? draft.repFile.name : t("own_rep_need"))}</li>`}
      </ul>
      <p class="table-hint">${esc(draft.applicant === "individual" ? t("own_tamm_later") : t("own_evaluator_next"))}</p>
      ${plateVerdict()}
      ${plateCard()}
      <p class="own-pay" aria-disabled="true">${esc(t("own_itc_later"))}</p>
    </section>`;
  }

  function companyWizard() {
    const body = step === 1 ? stepEntity() : step === 2 ? stepPlate() : stepConfirm();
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

  function historyFacts(r) {
    const h = r.history;
    const lines = [];
    if (h) {
      lines.push(`<li>${esc(h.on_stock ? t("own_on_stock") : t("own_not_stock"))}</li>`);
      lines.push(`<li>${esc(h.grant_count ? t("own_history_grants", { n: h.grant_count }) : t("own_grant_none"))}</li>`);
      lines.push(`<li>${esc(h.transfer_count ? t("own_history_moves", { n: h.transfer_count }) : t("own_xfer_none"))}</li>`);
    }
    const path = r.applicant === "individual" ? t("own_tamm_path") : t("own_company_finish");
    return `${lines.length ? `<ul class="own-facts">${lines.join("")}</ul>` : ""}<p class="table-hint">${esc(path)}</p>`;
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
    if (mode === "company" && r.applicant === "individual" && r.status === "approved") {
      const done = r.tamm || {};
      const stepBtn = (step, label, ready) =>
        `<button type="button" class="stamp" data-own-tamm="${esc(step)}" ${ready ? "" : "disabled"}>${esc(label)}</button>`;
      actions += `<div class="own-actions">
        <p class="table-hint">${esc(t("own_tamm_lead"))}</p>
        ${stepBtn("open", t("own_tamm_open"), !done.open)}
        ${stepBtn("choose", t("own_tamm_choose"), done.open && !done.choose)}
        ${stepBtn("pay", t("own_tamm_pay"), done.choose && !done.pay)}
      </div>`;
    }
    if (r.status === "completed") {
      actions += `<p class="table-hint">${esc(t("own_saved_note"))}</p>`;
    }
    const rowActs = [];
    if (mode === "admin" && r.status === "approved" && r.applicant !== "individual") {
      rowActs.push(`<button type="button" class="stamp" data-own-recalc="${esc(r.id)}">${esc(t("own_recalc"))}</button>`);
      if (!r.itc || !r.itc.paid) {
        rowActs.push(`<button type="button" class="paper-btn" data-own-itc="${esc(r.id)}">${esc(t("own_itc_mark"))}</button>`);
      }
    }
    if ((mode === "company" || mode === "admin") && r.status === "draft") {
      rowActs.push(`<button type="button" class="paper-btn" data-own-edit="${esc(r.id)}">${esc(t("own_edit"))}</button>`);
    }
    if ((mode === "company" || mode === "admin") && (r.status === "draft" || r.status === "approved")) {
      rowActs.push(`<button type="button" class="paper-btn" data-own-delete="${esc(r.id)}">${esc(t("own_delete"))}</button>`);
    }
    if (rowActs.length) actions += `<div class="own-actions">${rowActs.join("")}</div>`;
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
          ${historyFacts(r)}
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
      .map((x) => `<li>${esc(x.at)} · ${esc(x.kind === "ownership" ? t("own_adtr_ownership") : t("own_adtr_price"))} · ${esc(x.plate)} · ${esc(money(x.price))}</li>`)
      .join("") || `<li>${esc(t("dash"))}</li>`;
    const sms = (feed.sms || [])
      .slice()
      .reverse()
      .map((x) => `<li>${esc(x.at)} · ${esc(x.message || x.plate)}</li>`)
      .join("") || `<li>${esc(t("dash"))}</li>`;
    const approved = rows.filter((r) => r.status === "approved");
    const service = approved.filter((r) => r.applicant !== "individual" && !(r.itc && r.itc.paid));
    const serviceTable = service.length
      ? `<table class="ledger own-table"><thead><tr>
          <th>${esc(t("col_plate"))}</th><th>${esc(t("own_price"))}</th><th class="own-act-cell"></th>
        </tr></thead><tbody>
        ${service
          .map(
            (r) =>
              `<tr data-own-open="${esc(r.id)}">${plateCell(r)}
              <td class="paid">${esc(money(r.snapshot && r.snapshot.price))}</td>
              <td class="own-act-cell"><div class="own-row-actions"><button type="button" class="stamp" data-own-itc="${esc(r.id)}">${esc(t("own_itc_mark"))}</button></div></td></tr>`
          )
          .join("")}
      </tbody></table>`
      : emptyState(t("own_itc_empty"));
    const appTable = approved.length
      ? `<table class="ledger own-table"><thead><tr>
          <th>${esc(t("col_plate"))}</th><th>${esc(t("own_price"))}</th><th class="own-act-cell"></th>
        </tr></thead><tbody>
        ${approved
          .map(
            (r) =>
              `<tr data-own-open="${esc(r.id)}">${plateCell(r)}
              <td class="paid">${esc(money(r.snapshot && r.snapshot.price))}</td>
              <td class="own-act-cell"><div class="own-row-actions"><button type="button" class="paper-btn" data-own-recalc="${esc(r.id)}">${esc(t("own_recalc"))}</button><button type="button" class="paper-btn" data-own-delete="${esc(r.id)}">${esc(t("own_delete"))}</button></div></td></tr>`
          )
          .join("")}
      </tbody></table>`
      : emptyState(t("own_no_approved"));
    return `${kpiStrip()}
      <h2 class="own-h">${esc(t("own_itc_queue"))}</h2>
      <p class="chart-lead">${esc(t("own_itc_lead"))}</p>
      <div class="sheet-card">${serviceTable}</div>
      <form class="sk-card own-card" data-own-settings>
      <h2>${esc(t("own_settings"))}</h2>
      <div class="own-grid">
        <label class="own-field"><span>${esc(t("own_year_options"))}</span>
          <input data-own-set="year_options" type="text" value="${esc((s.year_options || []).join(", "))}" />
        </label>
        <label class="own-field"><span>${esc(t("own_percent_options"))}</span>
          <input data-own-set="percent_options" type="text" value="${esc((s.percent_options || []).join(", "))}" />
        </label>
        <label class="own-field"><span>${esc(t("own_support"))}</span>
          <input data-own-set="support_contact" type="text" value="${esc(s.support_contact || "")}" />
        </label>
        <label class="own-field"><span>${esc(t("own_reviewer_n"))}</span>
          <input data-own-set="reviewer_count" type="number" min="1" max="7" value="${esc(s.reviewer_count)}" />
        </label>
        <label class="own-field"><span>${esc(t("own_users"))}</span>
          <textarea data-own-users rows="6">${esc((s.users || []).map((u) => u.name + " | " + u.role).join("\n"))}</textarea>
        </label>
        <label class="own-field"><span>${esc(t("own_extra_docs"))}</span>
          <textarea data-own-extras rows="4">${esc((s.extra_docs || []).map((d) => (d.entity_type || "all") + " | " + d.label).join("\n"))}</textarea>
        </label>
      </div>
      <p class="own-names-lab">${esc(t("own_reviewer_names"))}</p>
      <div class="own-names">${names}</div>
      <button type="submit" class="stamp">${esc(t("own_save_settings"))}</button>
    </form>
    <form class="sk-card own-card" data-manual-sale>
      <h2>${esc(t("own_manual_sale"))}</h2>
      <div class="own-grid">
        <label class="own-field"><span>${esc(t("plate_number"))}</span><input name="plate" required /></label>
        <label class="own-field"><span>${esc(t("category"))}</span><input name="category_id" type="number" min="1" required /></label>
        <label class="own-field"><span>${esc(t("col_price"))}</span><input name="sale_value" type="number" min="1" required /></label>
        <label class="own-field"><span>${esc(t("col_date"))}</span><input name="sale_date" type="date" required /></label>
      </div>
      <button type="submit" class="stamp">${esc(t("own_manual_add"))}</button>
    </form>
    <div class="own-split">
      <section class="sk-card own-card"><h2>${esc(t("own_adtr_feed"))}</h2><ol class="own-feed">${adtr}</ol></section>
      <section class="sk-card own-card"><h2>${esc(t("own_sms_log"))}</h2><ol class="own-feed">${sms}</ol></section>
    </div>
    <section class="sk-card own-card"><h2>${esc(t("own_approved"))}</h2>${appTable}</section>`;
  }

  function stashEval() {
    if (role !== "evaluator" || !caseRow) return;
    const pick = (name) => {
      const el = document.querySelector(`[data-own-field="${name}"]`);
      return el ? el.value : "";
    };
    if (!document.querySelector('[data-own-field="years"]')) return;
    caseRow.years = Number(pick("years"));
    caseRow.multiplier_pct = Number(pick("multiplier_pct"));
    caseRow.category_id = Number(pick("category_id"));
    caseRow.pattern = pick("pattern");
    const held = rows.find((r) => r.id === caseRow.id);
    if (held) Object.assign(held, caseRow);
  }

  async function previewEval() {
    if (!caseRow) return;
    const pick = (name) => {
      const el = document.querySelector(`[data-own-field="${name}"]`);
      return el ? el.value : "";
    };
    const box = document.getElementById("eval-price");
    if (!box) return;
    try {
      const q = await api("/api/mulkiya/quote", {
        method: "POST",
        json: {
          plate: caseRow.plate,
          category_id: Number(pick("category_id")),
          pattern: pick("pattern"),
          years: Number(pick("years")),
          multiplier_pct: Number(pick("multiplier_pct")),
        },
      });
      box.textContent = q && q.price != null ? money(q.price) : t("own_empty_window");
    } catch (e) {
      box.textContent = e.message || t("own_empty_window");
    }
  }

  function evaluatorView() {
    if (view === "case" && caseRow) return evaluatorCase(caseRow);
    const mine = rows.filter((r) => r.status === "submitted" || r.status === "needs_reeval");
    const table = mine.length
      ? `<table class="ledger own-table"><thead><tr>
          <th>${esc(t("col_plate"))}</th><th>${esc(t("own_col_status"))}</th>
        </tr></thead><tbody>
        ${mine
          .map((r) => `<tr data-own-open="${esc(r.id)}">${plateCell(r)}<td>${statusChip(r.status)}</td></tr>`)
          .join("")}
        </tbody></table>`
      : emptyState(t("own_eval_empty"));
    return `${kpiStrip()}
      <h2 class="own-h">${esc(t("own_eval_queue"))}</h2>
      <p class="chart-lead">${esc(t("own_eval_lead"))}</p>
      <div class="sheet-card">${table}</div>`;
  }

  function evaluatorCase(r) {
    const years = (meta.settings && meta.settings.year_options) || [5];
    const pcts = (meta.settings && meta.settings.percent_options) || [25];
    const cats = (meta.categories || []).map((c) => [c.category_id, t("category_n", { n: c.category_id })]);
    const pats = (meta.patterns || []).map((p) => [p, patLabel(p)]);
    const rejected = r.rejection && r.rejection.flag
      ? `<p class="honest">${esc(t("own_rejected_flag"))} ${esc(r.rejection.remark || "")}</p>`
      : "";
    const prev = r.previous_snapshot && r.previous_snapshot.price != null
      ? `<p class="table-hint">${esc(t("own_prev_price", { n: money(r.previous_snapshot.price) }))}</p>`
      : "";
    return `<article class="own-case">
      <header class="own-case-head">
        <button type="button" class="paper-btn" data-own-home>${esc(t("own_back_list"))}</button>
        ${statusChip(r.status)}
      </header>
      ${rejected}
      ${prev}
      <p class="sk-lead">${esc(r.plate)} · ${esc(r.entity_name || "")}</p>
      <div class="own-grid">
        ${fieldSelect("category_id", t("category"), r.category_id, cats)}
        ${fieldSelect("pattern", t("pattern"), r.pattern, pats)}
        ${fieldSelect("years", t("own_years"), r.years || years[0], years.map((n) => [n, String(n)]))}
        ${fieldSelect("multiplier_pct", t("own_multiplier"), r.multiplier_pct || pcts[0], pcts.map((n) => [n, n + "%"]))}
      </div>
      <div class="own-actions">
        <p class="own-price" id="eval-price">${esc(t("own_eval_price_wait"))}</p>
        <button type="button" class="stamp" data-own-eval="${esc(r.id)}">${esc(t("own_send_review"))}</button>
      </div>
    </article>`;
  }

  function paint() {
    const el = desk();
    if (!el) return;
    if (painting) return;
    painting = true;
    try {
      fillRoleSelect();
      const workOnly = isReviewer() || role === "dg" || role === "admin" || role === "evaluator";
      const panel = $("panel-own");
      if (panel) panel.classList.toggle("own-work", workOnly);
      const head = document.querySelector("#panel-own .own-head");
      if (head) head.hidden = view === "case" || view === "wizard";
      const banner = document.querySelector(".own-banner");
      if (banner) banner.hidden = true;
      let html = "";
      if (err) html += `<p class="honest">${esc(err)}</p>`;
      if (role === "company") {
        html += view === "wizard" ? companyWizard() : view === "case" && caseRow ? caseView(caseRow, "company") : companyHome();
      } else if (role === "evaluator") html += evaluatorView();
      else if (isReviewer()) html += queueView("review");
      else if (role === "dg") html += queueView("dg");
      else html += adminView();
      el.innerHTML = html;
      if (role === "evaluator" && view === "case") previewEval();
    } finally {
      painting = false;
    }
  }

  async function reloadDesk() {
    err = "";
    try {
      await loadMeta();
      await loadRows();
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

  function fillDraft(row) {
    draft = {
      entity_type: row.entity_type || "private",
      applicant: row.applicant || "company",
      entity_name: row.entity_name || "",
      plate: row.plate || "",
      plate_type: row.plate_type || "private",
      category_id: row.category_id,
      pattern: row.pattern || "palindrome",
      years: row.years,
      file: null,
      letter_ok: false,
      existingLetter: Boolean(row.has_letter),
      existingLicence: Boolean(row.has_licence),
      existingRep: Boolean(row.has_rep_card),
    };
  }

  async function beginEdit(id) {
    const row = await api("/api/mulkiya/requests/" + encodeURIComponent(id));
    if (row.status !== "draft") return;
    editingId = row.id;
    fillDraft(row);
    quote = null;
    plateFact = null;
    currentId = row.id;
    caseRow = null;
    view = "wizard";
    step = 1;
    err = "";
    paint();
  }

  async function removeRequest(id) {
    if (!window.confirm(t("own_delete_ask"))) return;
    try {
      await api("/api/mulkiya/requests/" + encodeURIComponent(id), { method: "DELETE" });
      if (currentId === id || editingId === id) {
        currentId = null;
        editingId = null;
        caseRow = null;
        view = "home";
        draft = blankDraft();
      }
      await loadRows();
    } catch (e) {
      err = e.message;
    }
    paint();
  }

  function readDraftFields() {
    const root = document.getElementById("panel-own");
    if (!root) return;
    root.querySelectorAll("[data-own-field]").forEach((field) => {
      const key = field.getAttribute("data-own-field");
      if (!key) return;
      let val = field.value;
      if (key === "plate") val = String(val).replace(/\D/g, "").slice(0, 6);
      if (key === "category_id" || key === "years" || key === "multiplier_pct") val = Number(val);
      draft[key] = val;
    });
  }

  async function goNext() {
    err = "";
    readDraftFields();
    if (step === 1) {
      if (!draft.entity_name.trim()) {
        err = t("own_need_name");
        paint();
        return;
      }
      if (draft.applicant !== "individual") {
      if (!draft.file && !draft.existingLetter) {
        err = t("own_letter_need");
        paint();
        return;
      }
      if (!draft.licenceFile && !draft.existingLicence) {
        err = t("own_licence_need");
        paint();
        return;
      }
      if (!draft.repFile && !draft.existingRep) {
        err = t("own_rep_need");
        paint();
        return;
      }
      const extras = ((meta && meta.settings && meta.settings.extra_docs) || []).filter(
        (d) => !d.entity_type || d.entity_type === "all" || d.entity_type === draft.entity_type
      );
      for (const doc of extras) {
        if (!draft.extraFiles || !draft.extraFiles[doc.label]) {
          err = t("own_extra_need") + " " + doc.label;
          paint();
          return;
        }
      }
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
      if (!(await syncPlate())) return;
      if (plateFact && plateFact.already_titled) {
        paint();
        return;
      }
      step = 3;
      paint();
      return;
    }
    if (busy) return;
    if (!(await syncPlate())) return;
    if (plateFact && plateFact.already_titled) {
      err = t("own_already");
      paint();
      return;
    }
    busy = true;
    paint();
    try {
      const payload = {
        plate: draft.plate,
        category_id: Number(draft.category_id),
        plate_type: draft.plate_type,
        pattern: draft.pattern,
        years: Number(draft.years),
        entity_type: draft.entity_type,
        applicant: draft.applicant || "company",
        entity_name: draft.entity_name.trim(),
      };
      const created = editingId
        ? await api("/api/mulkiya/requests/" + encodeURIComponent(editingId), { method: "PATCH", json: payload })
        : await api("/api/mulkiya/requests", { method: "POST", json: payload });
      const uploads = [
        ["letter", draft.file],
        ["licence", draft.licenceFile],
        ["rep_card", draft.repFile],
      ];
      for (const [kind, file] of uploads) {
        if (!file) continue;
        const fd = new FormData();
        fd.append("file", file, file.name || kind + ".pdf");
        await api("/api/mulkiya/requests/" + encodeURIComponent(created.id) + "/letter?kind=" + kind, { method: "POST", body: fd });
      }
      const extras = draft.extraFiles || {};
      for (const label of Object.keys(extras)) {
        const file = extras[label];
        if (!file) continue;
        const fd = new FormData();
        fd.append("file", file, file.name || "extra.pdf");
        await api(
          "/api/mulkiya/requests/" + encodeURIComponent(created.id) + "/letter?kind=extra&label=" + encodeURIComponent(label),
          { method: "POST", body: fd }
        );
      }
      const done = await api("/api/mulkiya/requests/" + encodeURIComponent(created.id) + "/submit", { method: "POST" });
      currentId = done.id;
      caseRow = done;
      view = "case";
      step = 1;
      draft = blankDraft();
      editingId = null;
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
      const example = e.target.closest("[data-own-example]");
      if (example) {
        ignorePlateChange = false;
        err = "";
        const params = new URLSearchParams();
        if (draft.category_id) params.set("category_id", String(draft.category_id));
        if (draft.years) params.set("years", String(draft.years));
        try {
          const ex = await api("/api/mulkiya/example?" + params.toString());
          draft.plate = String(ex.plate);
          draft.category_id = ex.category_id;
          draft.pattern = ex.pattern;
          if (!(await syncPlate())) return;
        } catch (ex) {
          err = t("own_example_none");
        }
        paint();
        return;
      }
      const n = e.target.closest("[data-own-new]");
      if (n) {
        view = "wizard";
        step = 1;
        editingId = null;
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
        if (role === "evaluator") stashEval();
        view = "home";
        caseRow = null;
        currentId = null;
        if (role !== "evaluator") await loadRows();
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
          if (step === 3) await syncPlate();
          paint();
        }
        return;
      }
      const edit = e.target.closest("[data-own-edit]");
      if (edit) {
        e.preventDefault();
        try {
          await beginEdit(edit.getAttribute("data-own-edit"));
        } catch (ex) {
          err = ex.message;
          paint();
        }
        return;
      }
      const evalBtn = e.target.closest("[data-own-eval]");
      if (evalBtn) {
        const pick = (name) => {
          const el = document.querySelector(`[data-own-field="${name}"]`);
          return el ? el.value : "";
        };
        try {
          await api("/api/mulkiya/requests/" + encodeURIComponent(evalBtn.getAttribute("data-own-eval")) + "/evaluate", {
            method: "POST",
            json: {
              years: Number(pick("years")),
              multiplier_pct: Number(pick("multiplier_pct")),
              category_id: Number(pick("category_id")),
              pattern: pick("pattern"),
            },
          });
          view = "home";
          caseRow = null;
          await loadRows();
        } catch (ex) {
          err = ex.message;
        }
        paint();
        return;
      }
      const tammBtn = e.target.closest("[data-own-tamm]");
      if (tammBtn && caseRow) {
        try {
          caseRow = await api(
            "/api/mulkiya/requests/" + encodeURIComponent(caseRow.id) + "/tamm?step=" + encodeURIComponent(tammBtn.getAttribute("data-own-tamm")),
            { method: "POST" }
          );
          await loadRows();
        } catch (ex) {
          err = ex.message;
        }
        paint();
        return;
      }
      const itcBtn = e.target.closest("[data-own-itc]");
      if (itcBtn) {
        try {
          caseRow = await api("/api/mulkiya/requests/" + encodeURIComponent(itcBtn.getAttribute("data-own-itc")) + "/itc", {
            method: "POST",
            json: { signed: true, paid: true },
          });
          await loadRows();
        } catch (ex) {
          err = ex.message;
        }
        paint();
        return;
      }
      const drop = e.target.closest("[data-own-delete]");
      if (drop) {
        e.preventDefault();
        await removeRequest(drop.getAttribute("data-own-delete"));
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
        const kind = file.getAttribute("data-own-file") || "letter";
        if (kind === "licence") draft.licenceFile = file.files[0];
        else if (kind === "rep_card") draft.repFile = file.files[0];
        else draft.file = file.files[0];
        paint();
        return;
      }
      const extra = e.target.closest("[data-own-extra]");
      if (extra && extra.files && extra.files[0]) {
        draft.extraFiles = draft.extraFiles || {};
        draft.extraFiles[extra.getAttribute("data-own-extra")] = extra.files[0];
        paint();
        return;
      }
      const field = e.target.closest("[data-own-field]");
      if (!field) return;
      const key = field.getAttribute("data-own-field");
      if (key === "plate" && ignorePlateChange) {
        ignorePlateChange = false;
        return;
      }
      let val = field.value;
      if (key === "plate") val = String(val).replace(/\D/g, "").slice(0, 6);
      if (key === "category_id" || key === "years") val = Number(val);
      draft[key] = val;
      if (role === "evaluator" && view === "case" && caseRow && key !== "plate") {
        caseRow[key] = val;
        const held = rows.find((r) => r.id === caseRow.id);
        if (held) Object.assign(held, { [key]: val });
        previewEval();
        return;
      }
      if (key === "entity_name") return;
      if (key === "plate") await suggest();
      if ((step === 2 || step === 3) && (key === "plate" || key === "pattern" || key === "category_id" || key === "years")) {
        if (!(await syncPlate())) return;
      }
      if (key === "applicant" || key === "entity_type" || key === "plate" || key === "pattern" || key === "category_id" || key === "years" || key === "plate_type") {
        paint();
      }
    });
    document.addEventListener("mousedown", (e) => {
      if (e.target.closest("[data-own-example]")) ignorePlateChange = true;
    });
    document.addEventListener("input", async (e) => {
      const rem = e.target.closest("[data-own-remark]");
      if (rem) {
        remark = rem.value;
        return;
      }
      const field = e.target.closest('[data-own-field="plate"]');
      const panel = $("panel-own");
      if (!field || !panel || !panel.contains(field)) return;
      const raw = String(field.value).replace(/\D/g, "").slice(0, 6);
      if (field.value !== raw) {
        const end = field.selectionStart == null ? raw.length : field.selectionStart;
        const before = String(field.value).slice(0, end).replace(/\D/g, "").length;
        field.value = raw;
        const pos = Math.min(before, raw.length);
        try {
          field.setSelectionRange(pos, pos);
        } catch (err) {
          /* number inputs can refuse a caret */
        }
      }
      if (draft.plate === raw) return;
      draft.plate = raw;
      await suggest();
    });
    document.addEventListener("submit", async (e) => {
      const sale = e.target.closest("[data-manual-sale]");
      if (sale) {
        e.preventDefault();
        const data = new FormData(sale);
        try {
          await api("/api/admin/sales", {
            method: "POST",
            json: {
              plate: String(data.get("plate") || ""),
              category_id: Number(data.get("category_id")),
              sale_value: Number(data.get("sale_value")),
              sale_date: String(data.get("sale_date") || ""),
              plate_type: "private",
              channel: "live",
            },
          });
          err = "";
          sale.reset();
        } catch (ex) {
          err = ex.message;
          paint();
        }
        return;
      }
      const form = e.target.closest("[data-own-settings]");
      if (!form) return;
      e.preventDefault();
      const nums = (sel) =>
        String(form.querySelector(sel).value || "")
          .split(/[^0-9]+/)
          .map((n) => Number(n))
          .filter((n) => n > 0);
      const years = nums('[data-own-set="year_options"]');
      const pcts = nums('[data-own-set="percent_options"]');
      const users = String((form.querySelector("[data-own-users]") || {}).value || "")
        .split("\n")
        .map((line) => {
          const bits = line.split("|");
          return { name: (bits[0] || "").trim(), role: (bits[1] || "").trim() };
        })
        .filter((u) => u.name && u.role);
      const extraDocs = String((form.querySelector("[data-own-extras]") || {}).value || "")
        .split("\n")
        .map((line) => {
          const bits = line.split("|");
          if (bits.length < 2) return { entity_type: "all", label: line.trim() };
          return { entity_type: bits[0].trim() || "all", label: bits.slice(1).join("|").trim() };
        })
        .filter((d) => d.label);
      const body = {
        year_options: years,
        percent_options: pcts,
        default_years: years[0] || 5,
        multiplier_pct: pcts[0] || 25,
        reviewer_count: Number(form.querySelector('[data-own-set="reviewer_count"]').value),
        reviewer_names: [...form.querySelectorAll("[data-own-rname]")].map((i) => i.value.trim()),
        support_contact: form.querySelector('[data-own-set="support_contact"]').value.trim(),
        users,
        extra_docs: extraDocs,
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
