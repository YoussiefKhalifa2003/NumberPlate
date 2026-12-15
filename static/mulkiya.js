const Mulkiya = (() => {
  const ROLE_KEY = "plate-own-role";
  const t = (k, v) => I18n.t(k, v);

  let meta = null;
  let role = "company";
  let rows = [];
  let packs = [];
  let catalog = [];
  let catalogQ = "";
  let catalogFilt = blankCatFilt();
  let lookupNeedPick = false;
  let catalogMore = 0;
  let lookupGen = 0;
  let view = "home";
  let currentId = null;
  let currentKind = "pack";
  let evalForm = blankEval();
  let draft = blankDraft();
  let caseRow = null;
  let feed = { adtr: [], sms: [] };
  let remark = "";
  let busy = false;
  let err = "";
  let bound = false;
  let painting = false;

  function blankEval() {
    return {
      patterns: ["palindrome"],
      categories: [4, 5, 6, 7, 8, 9, 10],
      years: 5,
      multiplier_pct: 25,
      across_categories: "no",
    };
  }

  function blankCatFilt() {
    return { pattern: "", category_id: "", n_digits: "", plate_type: "" };
  }

  function blankDraft() {
    return {
      entity_type: "private",
      applicant: "company",
      entity_name: "",
      file: null,
      licenceFile: null,
      extraFiles: {},
      existingLetter: false,
      existingLicence: false,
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
    if (init.method !== "GET") loadStages(); // work moved: the counts on the role strip move with it
    return data;
  }

  // ------------------------------------------------------------------ view as (an admin walking the workflow)

  let stages = null;
  let switching = false;
  let stagesSeq = 0;

  async function loadStages() {
    if (typeof Session === "undefined" || !Session.isRealAdmin || !Session.isRealAdmin()) {
      stages = null;
      return paintStages();
    }
    try {
      const seq = ++stagesSeq;
      const res = await fetch("/api/mulkiya/stages", { credentials: "same-origin" });
      const next = res.ok ? await res.json() : null;
      if (seq !== stagesSeq) return; // a newer answer is on its way
      stages = next;
    } catch (e) {
      /* keep the last counts */
    }
    paintStages();
  }

  function paintStages() {
    const box = document.getElementById("own-stages");
    if (!box) return;
    box.hidden = !stages;
    if (!stages) {
      box.innerHTML = "";
      return;
    }
    const work = stages.work || {};
    const seats = stages.seats || [];
    const badge = (n) => (n ? `<em class="own-stage-n" title="${esc(t("act_waiting", { n }))}">${n}</em>` : "");
    const card = (i, id, name, n) => {
      const on = role === id;
      return `<li class="own-stage${on ? " is-on" : ""}">
        <button type="button" class="own-stage-btn" data-view-as="${esc(id)}" aria-pressed="${on}"${switching ? " disabled" : ""}>
          <i>${i}</i>
          <span><strong>${esc(name)}</strong><small>${esc(t("act_do_" + id))}</small></span>
          ${badge(n)}
        </button>
      </li>`;
    };
    // The committee is several people: the card opens the next seat that still has to vote, the numbers open any seat.
    const next = seats.find((s) => work[s.id]) || seats[0];
    const inSeat = seats.some((s) => s.id === role);
    const committee = next
      ? `<li class="own-stage has-seats${inSeat ? " is-on" : ""}">
        <button type="button" class="own-stage-btn" data-view-as="${esc(next.id)}" aria-pressed="${inSeat}"${switching ? " disabled" : ""}>
          <i>2</i>
          <span><strong>${esc(t("own_committee"))}</strong><small>${esc(t("act_do_committee"))}</small></span>
        </button>
        <span class="own-seats">${seats
          .map(
            (s) =>
              `<button type="button" class="own-seat${role === s.id ? " is-on" : ""}${work[s.id] ? " has-work" : ""}" data-view-as="${esc(s.id)}" aria-pressed="${role === s.id}" aria-label="${esc(t("act_seat", { n: s.seat }))}" title="${esc(t("act_seat", { n: s.seat }))}"${switching ? " disabled" : ""}>${esc(s.seat)}</button>`
          )
          .join("")}</span>
      </li>`
      : "";
    box.innerHTML = `<p class="own-stages-lab">${esc(t("act_stages"))}</p><ol>
      ${card(1, "evaluator", t("own_role_evaluator"), work.evaluator)}
      ${committee}
      ${card(3, "dg", t("own_role_dg"), work.dg)}
      ${card(4, "company", t("own_role_company"), work.company)}
      ${card(5, "admin", t("own_role_admin"), work.admin)}
    </ol>`;
  }

  async function switchRole(next) {
    if (switching || next === role) return;
    switching = true;
    paintStages();
    try {
      await Session.viewAs(next); // fires plate-session-change, which reloads this page as that role
      err = "";
    } catch (e) {
      err = e.message;
      paint();
    }
    switching = false;
    paintStages();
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
    return String(role).startsWith("reviewer-") || role === "committee";
  }

  function companyName() {
    if (draft.entity_name && draft.entity_name.trim()) return draft.entity_name.trim();
    if (typeof Session !== "undefined" && Session.get) {
      const s = Session.get();
      if (s && s.org) return s.org;
      if (s && s.name) return s.name;
    }
    return "";
  }

  function statusLabel(s) {
    return t("own_status_" + s) !== "own_status_" + s ? t("own_status_" + s) : s;
  }

  function statusChip(s) {
    const cls = String(s || "").replace(/[^a-z0-9_-]/gi, "");
    return `<span class="status-pill is-${cls}">${esc(statusLabel(s))}</span>`;
  }

  function canDeletePack(r) {
    return Boolean(r && r.id && (role === "evaluator" || role === "admin"));
  }

  function canDeleteReq(r) {
    if (!r || !r.id) return false;
    if (role === "admin") return true;
    return role === "company" && (r.status === "draft" || r.status === "approved");
  }

  function deleteBtn(id, kind) {
    return `<button type="button" class="paper-btn" data-own-delete="${esc(id)}" data-own-delete-kind="${esc(kind)}">${esc(t("own_delete"))}</button>`;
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

  function emptyState(msg, compact) {
    // "row": one line with a small mark, for a queue that is simply empty right now.
    const row = compact === "row";
    const ico = !compact || row ? (typeof Marks !== "undefined" ? Marks.tile("own", row ? "mark-sm" : "mark-lg") : "") : "";
    return `<div class="own-empty${row ? " is-row" : compact ? " is-compact" : ""}">
      ${ico}
      <p>${esc(msg)}</p>
    </div>`;
  }

  function desk() {
    return $("own-desk");
  }

  function fieldSelect(id, label, value, pairs) {
    return `<label class="own-field"><span>${esc(label)}</span>
      <select data-own-field="${id}">${pairs
        .map(([v, lab]) => `<option value="${esc(v)}" ${String(v) === String(value) ? "selected" : ""}>${esc(lab)}</option>`)
        .join("")}</select></label>`;
  }

  function catFilterSelect(id, label, value, pairs) {
    return `<label class="own-field"><span>${esc(label)}</span>
      <select data-own-cat-filter="${esc(id)}">${pairs
        .map(([v, lab]) => `<option value="${esc(v)}" ${String(v) === String(value) ? "selected" : ""}>${esc(lab)}</option>`)
        .join("")}</select></label>`;
  }

  function asCheckList(val) {
    if (Array.isArray(val)) return val.map(String);
    if (val == null || val === "") return [];
    return [String(val)];
  }

  function fieldChecks(id, label, selected, pairs, allLab, emptyLab) {
    const picked = new Set(asCheckList(selected));
    const allOn = pairs.length > 0 && pairs.every(([v]) => picked.has(String(v)));
    const names = pairs.filter(([v]) => picked.has(String(v))).map(([, lab]) => lab);
    const summary = allOn ? allLab : names.length ? names.join(", ") : emptyLab;
    const boxes = [
      `<label class="check-opt"><input type="checkbox" data-own-all="${esc(id)}" ${allOn ? "checked" : ""} /> ${esc(allLab)}</label>`,
      ...pairs.map(
        ([v, lab]) =>
          `<label class="check-opt"><input type="checkbox" data-own-check="${esc(id)}" value="${esc(v)}" ${
            picked.has(String(v)) ? "checked" : ""
          } /> ${esc(lab)}</label>`
      ),
    ].join("");
    return `<div class="own-field own-checks" data-own-checks="${esc(id)}">
      <span>${esc(label)}</span>
      <details class="check-drop own-check-drop">
        <summary>${esc(summary)}</summary>
        <div class="check-pop">${boxes}</div>
      </details>
    </div>`;
  }

  function readChecks(id) {
    const root = document.querySelector("#panel-own [data-own-checks='" + id + "']");
    if (!root) return asCheckList(id === "patterns" ? evalForm.patterns : evalForm.categories);
    return [...root.querySelectorAll("[data-own-check]:checked")].map((el) => el.value);
  }

  function paintCheckSummary(id) {
    const root = document.querySelector("#panel-own [data-own-checks='" + id + "']");
    if (!root) return;
    const boxes = [...root.querySelectorAll("[data-own-check]")];
    const on = boxes.filter((el) => el.checked);
    const all = root.querySelector("[data-own-all]");
    if (all) all.checked = boxes.length > 0 && on.length === boxes.length;
    const summary = root.querySelector("summary");
    if (!summary) return;
    const allLab = id === "patterns" ? t("own_all_patterns") : t("own_all_categories");
    const emptyLab = id === "patterns" ? t("own_pick_patterns") : t("own_pick_categories");
    if (all && all.checked) summary.textContent = allLab;
    else if (!on.length) summary.textContent = emptyLab;
    else summary.textContent = on.map((el) => el.parentElement.textContent.trim()).join(", ");
  }

  function syncChecks(id, allOn) {
    const root = document.querySelector("#panel-own [data-own-checks='" + id + "']");
    if (!root) return;
    if (allOn != null) {
      root.querySelectorAll("[data-own-check]").forEach((el) => {
        el.checked = allOn;
      });
    }
    const values = readChecks(id);
    if (id === "patterns") evalForm.patterns = values;
    else evalForm.categories = values.map((v) => Number(v)).filter((n) => Number.isFinite(n));
    paintCheckSummary(id);
  }

  function packPayload() {
    return {
      patterns: asCheckList(evalForm.patterns),
      categories: asCheckList(evalForm.categories).map((v) => Number(v)),
      years: Number(evalForm.years),
      multiplier_pct: Number(evalForm.multiplier_pct),
      across_categories: evalForm.across_categories === "yes" || evalForm.across_categories === true,
    };
  }

  function fillEval(row) {
    const pats = row.patterns && row.patterns.length ? row.patterns.slice() : row.pattern ? [row.pattern] : ["palindrome"];
    let cats = row.categories && row.categories.length ? row.categories.slice() : [];
    if (!cats.length && row.category_from != null && row.category_to != null) {
      const lo = Number(row.category_from);
      const hi = Number(row.category_to);
      const a = Math.min(lo, hi);
      const b = Math.max(lo, hi);
      for (let n = a; n <= b; n += 1) cats.push(n);
    }
    evalForm = {
      patterns: pats,
      categories: cats,
      years: row.years || 5,
      multiplier_pct: row.multiplier_pct || 25,
      across_categories: row.across_categories ? "yes" : "no",
    };
  }

  function kpiStrip() {
    const source = isReviewer() || role === "dg" || role === "evaluator" ? packs : rows;
    const waiting = source.filter((r) => {
      if (isReviewer()) return r.status === "in_review" && !(r.votes && r.votes[role]);
      if (role === "dg") return r.status === "awaiting_dg";
      if (role === "evaluator") return r.status === "draft";
      if (role === "admin") return r.status === "submitted" && r.applicant !== "individual";
      return r.status === "draft";
    }).length;
    const review = source.filter((r) => {
      if (role === "admin") return r.status === "in_review" || r.status === "awaiting_dg";
      return r.status === "in_review" || r.status === "awaiting_dg" || r.status === "submitted";
    }).length;
    const approved = source.filter((r) => r.status === "approved").length;
    const waitingLab =
      role === "admin" ? t("own_itc_queue") : role === "evaluator" ? t("own_eval_queue") : t("own_kpi_waiting");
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
    const allowed = new Set(["company", "evaluator", "dg", "admin", "committee", ...(meta.reviewer_ids || [])]);
    if (!allowed.has(role)) persistRole("company");
    if (meta.settings) {
      if (evalForm.years == null) evalForm.years = meta.settings.default_years;
      if (evalForm.multiplier_pct == null) evalForm.multiplier_pct = meta.settings.multiplier_pct;
    }
    const cats = meta.categories || [];
    if (cats.length) {
      const ids = cats.map((c) => Number(c.category_id));
      const picked = asCheckList(evalForm.categories).map(Number);
      const keep = picked.filter((n) => ids.includes(n));
      evalForm.categories = keep.length ? keep : ids.slice();
    }
  }

  async function loadRows() {
    const data = await api("/api/mulkiya/requests");
    rows = data.rows || [];
  }

  async function loadPacks() {
    const data = await api("/api/mulkiya/evaluations");
    packs = data.rows || [];
  }

  function catalogQuery() {
    const params = new URLSearchParams();
    const q = String(catalogQ || "")
      .replace(/\D/g, "")
      .slice(0, 6);
    catalogQ = q;
    if (q) params.set("q", q);
    Object.keys(catalogFilt).forEach((key) => {
      const val = String(catalogFilt[key] || "").trim();
      if (val) params.set(key, val);
    });
    const qs = params.toString();
    return "/api/mulkiya/catalog" + (qs ? "?" + qs : "");
  }

  async function loadCatalog() {
    const data = await api(catalogQuery());
    catalog = data.rows || [];
    catalogMore = Number(data.more || 0);
  }

  async function loadCase(id) {
    caseRow = await api("/api/mulkiya/requests/" + encodeURIComponent(id));
    currentId = caseRow.id;
    currentKind = "request";
  }

  async function loadPack(id) {
    caseRow = await api("/api/mulkiya/evaluations/" + encodeURIComponent(id));
    currentId = caseRow.id;
    currentKind = "pack";
    fillEval(caseRow);
  }

  async function loadFeed() {
    feed = await api("/api/mulkiya/feed");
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
            const who = /^reviewer(\s|-)?\d+$/i.test(String(v.label || k).trim()) ? t("own_committee") : (v.label || t("own_committee"));
            return `<article class="own-vote">
              <span class="own-vote-who">${esc(who)}</span>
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

  function lineRemark(ln) {
    if (!ln) return "";
    if (ln.remark === "across") return `<small class="own-note">${esc(t("own_note_across"))}</small>`;
    if (ln.remark === "model" || ln.source === "model") return `<small class="own-note">${esc(t("own_note_model"))}</small>`;
    if (ln.empty || ln.remark === "no_sale") return `<small class="own-note">${esc(t("own_note_no_sale"))}</small>`;
    return "";
  }

  function packTable(r, foot) {
    const lines = r.lines || [];
    if (!lines.length) return emptyState(t("own_no_plates"));
    const tot = r.totals || {};
    const body = lines
      .map((ln) => {
        const evalP = ln.empty ? t("dash") : money(ln.evaluation_price);
        const ownP = ln.empty ? t("dash") : money(ln.ownership_price);
        return `<tr>
          <td>${esc(t("category_n", { n: ln.category_id }))}</td>
          ${plateCell(ln)}
          <td>${esc(patLabel(ln.pattern || r.pattern))}</td>
          <td class="paid">${esc(evalP)}${lineRemark(ln)}</td>
          <td class="paid">${esc(ownP)}</td>
        </tr>`;
      })
      .join("");
    const totals = foot
      ? `<tfoot><tr>
          <td colspan="3">${esc(t("own_n_plates", { n: tot.n_plates || 0 }))}${
            tot.n_empty ? " · " + esc(t("own_n_empty", { n: tot.n_empty })) : ""
          }</td>
          <td class="paid">${esc(money(tot.sum_evaluation))}</td>
          <td class="paid">${esc(money(tot.sum_ownership))}</td>
        </tr></tfoot>`
      : "";
    return `<table class="ledger own-table"><thead><tr>
      <th>${esc(t("category"))}</th>
      <th>${esc(t("col_plate"))}</th>
      <th>${esc(t("pattern"))}</th>
      <th>${esc(t("own_eval_col"))}</th>
      <th>${esc(t("own_price"))}</th>
    </tr></thead><tbody>${body}</tbody>${totals}</table>`;
  }

  function evalFields() {
    const years = (meta.settings && meta.settings.year_options) || [3, 5, 10];
    const pcts = (meta.settings && meta.settings.percent_options) || [25];
    const cats = (meta.categories || []).map((c) => [c.category_id, t("category_n", { n: c.category_id })]);
    const pats = (meta.patterns || []).map((p) => [p, patLabel(p)]);
    return `<div class="own-grid">
      ${fieldChecks("patterns", t("pattern"), evalForm.patterns, pats, t("own_all_patterns"), t("own_pick_patterns"))}
      ${fieldChecks("categories", t("category"), evalForm.categories, cats, t("own_all_categories"), t("own_pick_categories"))}
      ${fieldSelect("years", t("own_years"), evalForm.years, years.map((n) => [n, String(n)]))}
      ${fieldSelect("multiplier_pct", t("own_multiplier"), evalForm.multiplier_pct, pcts.map((n) => [n, n + "%"]))}
      ${fieldSelect("across_categories", t("own_across"), evalForm.across_categories, [
        ["no", t("own_across_no")],
        ["yes", t("own_across_yes")],
      ])}
    </div>`;
  }

  function packPatLabel(r) {
    const pats = r.patterns && r.patterns.length ? r.patterns : r.pattern ? [r.pattern] : [];
    const all = (meta.patterns || []).map(String);
    if (all.length && pats.length === all.length && all.every((p) => pats.map(String).includes(p))) return t("own_all_patterns");
    return pats.map(patLabel).join(" · ") || t("dash");
  }

  function packCatLabel(r) {
    let cats = r.categories && r.categories.length ? r.categories.map(Number) : [];
    if (!cats.length && r.category_from != null && r.category_to != null) {
      const a = Math.min(Number(r.category_from), Number(r.category_to));
      const b = Math.max(Number(r.category_from), Number(r.category_to));
      for (let n = a; n <= b; n += 1) cats.push(n);
    }
    const all = (meta.categories || []).map((c) => Number(c.category_id));
    if (all.length && cats.length === all.length && all.every((id) => cats.includes(id))) return t("own_all_categories");
    return cats.map((id) => t("category_n", { n: id })).join(" · ") || t("dash");
  }

  function packFacts(r) {
    return `<ul class="own-formula">
      <li><span>${esc(t("pattern"))}</span><strong>${esc(packPatLabel(r))}</strong></li>
      <li><span>${esc(t("category"))}</span><strong>${esc(packCatLabel(r))}</strong></li>
      <li><span>${esc(t("own_years"))}</span><strong>${esc(t("own_years_n", { n: r.years }))}</strong></li>
      <li><span>${esc(t("own_share"))}</span><strong>${esc(r.multiplier_pct)}%</strong></li>
      <li><span>${esc(t("own_across"))}</span><strong>${esc(r.across_categories ? t("own_across_yes") : t("own_across_no"))}</strong></li>
    </ul>`;
  }

  const fmtN = (n) => Number(n || 0).toLocaleString("en-AE");

  function packPatChips(r) {
    const parts = String(packPatLabel(r) || "").split(" · ").filter(Boolean);
    return `<span class="own-pat-chips">${parts.map((p) => `<span class="own-pat-chip">${esc(p)}</span>`).join("")}</span>`;
  }

  // A pack where nothing could be priced has no price, not a price of zero.
  function packPriceCell(tot) {
    if (!(Number(tot.n_priced) > 0)) return `<span class="own-noprice">${esc(t("own_not_priced"))}</span>`;
    const part =
      Number(tot.n_empty) > 0
        ? `<small class="own-priced-of">${esc(t("own_priced_of", { n: fmtN(tot.n_priced), total: fmtN(tot.n_plates) }))}</small>`
        : "";
    return `${esc(money(tot.sum_ownership))}${part}`;
  }

  function packKpis(r) {
    const tot = r.totals || {};
    const cell = (lab, n, mark) =>
      `<article class="kpi"><div class="kpi-head">${typeof Marks !== "undefined" ? Marks.tile(mark, "mark-sm") : ""}<p class="kpi-label">${esc(lab)}</p></div><p class="kpi-value">${n}</p></article>`;
    return `<div class="kpi-strip own-kpis">
      ${cell(t("own_kpi_plates"), esc(fmtN(tot.n_plates)), "waiting")}
      ${cell(t("own_sum_eval"), Number(tot.n_priced) > 0 ? esc(money(tot.sum_evaluation)) : esc(t("dash")), "review")}
      ${cell(t("own_price"), packPriceCell(tot), "approved")}
    </div>`;
  }

  function evaluatorHome() {
    const mine = packs.filter((r) => r.status === "draft");
    const extra = packs.filter((r) => r.status !== "draft");
    const table = (list) =>
      list.length
        ? `<table class="ledger own-table"><thead><tr>
            <th>${esc(t("pattern"))}</th>
            <th>${esc(t("category"))}</th>
            <th>${esc(t("own_kpi_plates"))}</th>
            <th>${esc(t("own_price"))}</th>
            <th>${esc(t("own_col_status"))}</th>
            <th class="own-act-cell"></th>
          </tr></thead><tbody>
          ${list
            .map((r) => {
              const tot = r.totals || {};
              return `<tr data-own-open-pack="${esc(r.id)}">
                <td>${packPatChips(r)}</td>
                <td>${esc(packCatLabel(r))}</td>
                <td class="own-num">${esc(fmtN(tot.n_plates))}</td>
                <td class="paid">${packPriceCell(tot)}</td>
                <td>${statusChip(r.status)}</td>
                <td class="own-act-cell">${canDeletePack(r) ? `<span class="own-row-actions">${deleteBtn(r.id, "pack")}</span>` : ""}</td>
              </tr>`;
            })
            .join("")}
        </tbody></table>`
        : emptyState(t("own_eval_empty"));
    return `${kpiStrip()}
      <div class="own-toolbar">
        <p class="own-workline">${esc(t("own_eval_lead"))}</p>
        <button type="button" class="stamp" data-own-new-eval>${esc(t("own_new_eval"))}</button>
      </div>
      <h2 class="own-h">${esc(t("own_eval_queue"))}</h2>
      <div class="sheet-card">${table(mine)}</div>
      ${extra.length ? `<h2 class="own-h">${esc(t("own_queue_other"))}</h2><div class="sheet-card">${table(extra)}</div>` : ""}`;
  }

  function evaluatorForm(r) {
    const pack = r || caseRow;
    const rejected = pack && pack.rejection && pack.rejection.flag
      ? `<p class="honest">${esc(t("own_rejected_flag"))} ${esc(pack.rejection.remark || "")}</p>`
      : "";
    const prev = pack && pack.previous_totals && pack.previous_totals.sum_ownership != null
      ? `<p class="table-hint">${esc(t("own_prev_price", { n: money(pack.previous_totals.sum_ownership) }))}</p>`
      : "";
    const tot = (pack && pack.totals) || {};
    const canSubmit = pack && tot.n_priced > 0 && pack.status === "draft";
    const nonePriced = pack && (tot.n_plates || 0) > 0 && !(tot.n_priced > 0);
    const someEmpty = pack && !pack.across_categories && tot.n_empty > 0;
    const emptyHint = nonePriced
      ? `<p class="honest">${esc(t("own_empty_window"))}</p>`
      : someEmpty
        ? `<p class="honest">${esc(t("own_across_hint"))}</p>`
        : "";
    return `<article class="own-case">
      <header class="own-case-head">
        <button type="button" class="paper-btn" data-own-home>${esc(t("own_back_list"))}</button>
        <span class="own-row-actions">
          ${pack ? statusChip(pack.status) : ""}
          ${pack && canDeletePack(pack) ? deleteBtn(pack.id, "pack") : ""}
        </span>
      </header>
      ${rejected}
      ${prev}
      ${emptyHint}
      <h2 class="own-h">${esc(t("own_new_eval"))}</h2>
      <p class="chart-lead">${esc(t("own_eval_form_lead"))}</p>
      ${evalFields()}
      <div class="own-actions">
        <button type="button" class="stamp" data-own-generate${busy ? " disabled" : ""}>${esc(t("own_generate"))}</button>
        ${canSubmit ? `<button type="button" class="stamp" data-own-submit-pack>${esc(t("own_submit"))}</button>` : ""}
      </div>
      ${pack ? packKpis(pack) : ""}
      ${pack ? `<div class="sheet-card">${packTable(pack, true)}</div>` : ""}
    </article>`;
  }

  function packCase(r, mode) {
    const editable = mode === "eval" && r.status === "draft";
    if (editable) return evaluatorForm(r);
    let actions = "";
    if (mode === "review" && r.status === "in_review" && (role === "committee" || !(r.votes && r.votes[role]))) {
      actions = `<div class="own-decide">
        <textarea data-own-remark rows="3" maxlength="500" placeholder="${esc(t("own_remark"))}">${esc(remark)}</textarea>
        <div class="own-actions">
          <button type="button" class="stamp" data-own-vote="accept">${esc(t("own_accept"))}</button>
          <button type="button" class="paper-btn" data-own-vote="reject">${esc(t("own_reject"))}</button>
        </div>
      </div>`;
    }
    if (mode === "dg" && r.status === "awaiting_dg") {
      actions = `<div class="own-decide">
        <textarea data-own-remark rows="3" maxlength="500" placeholder="${esc(t("own_remark"))}">${esc(remark)}</textarea>
        <div class="own-actions">
          <button type="button" class="stamp" data-own-decide="accept">${esc(t("own_accept"))}</button>
          <button type="button" class="paper-btn" data-own-decide="reject">${esc(t("own_reject"))}</button>
        </div>
      </div>`;
    }
    return `<article class="own-case">
      <header class="own-case-head">
        <button type="button" class="paper-btn" data-own-home>${esc(t("own_back_list"))}</button>
        <span class="own-row-actions">
          ${statusChip(r.status)}
          ${canDeletePack(r) ? deleteBtn(r.id, "pack") : ""}
        </span>
      </header>
      ${r.rejection && r.rejection.flag ? `<p class="honest">${esc(t("own_rejected_flag"))} ${esc(r.rejection.remark || "")}</p>` : ""}
      <div class="own-case-id">
        <div class="own-case-title">
          <h2>${esc(packPatLabel(r))}</h2>
          <p>${esc(packCatLabel(r))}</p>
        </div>
        ${packFacts(r)}
      </div>
      ${packKpis(r)}
      <div class="sheet-card">${packTable(r, true)}</div>
      ${votesBlock(r)}
      ${actions}
      ${timeline(r)}
    </article>`;
  }

  function queueView(mode) {
    const want = mode === "review" ? "in_review" : "awaiting_dg";
    const mine = packs.filter((r) => r.status === want);
    const extra = packs.filter((r) => r.status !== want);
    const table = (list) =>
      list.length
        ? `<table class="ledger own-table"><thead><tr>
            <th>${esc(t("pattern"))}</th>
            <th>${esc(t("own_kpi_plates"))}</th>
            <th>${esc(t("own_price"))}</th>
            <th>${esc(t("own_col_status"))}</th>
          </tr></thead><tbody>
          ${list
            .map((r) => {
              const tot = r.totals || {};
              return `<tr data-own-open-pack="${esc(r.id)}">
                <td>${packPatChips(r)}</td>
                <td class="own-num">${esc(fmtN(tot.n_plates))}</td>
                <td class="paid">${packPriceCell(tot)}</td>
                <td>${statusChip(r.status)}</td>
              </tr>`;
            })
            .join("")}
        </tbody></table>`
        : emptyState(t("own_queue_empty"));
    if (view === "case" && caseRow) return packCase(caseRow, mode);
    return `${kpiStrip()}<h2 class="own-h">${esc(mode === "review" ? t("own_queue_review") : t("own_queue_dg"))}</h2>
      <div class="sheet-card">${table(mine)}</div>
      ${extra.length ? `<h2 class="own-h">${esc(t("own_queue_other"))}</h2><div class="sheet-card">${table(extra)}</div>` : ""}`;
  }

  function requestMatch(line) {
    return rows.find(
      (r) =>
        r.evaluation_id === line.evaluation_id &&
        String(r.plate) === String(line.plate) &&
        Number(r.category_id) === Number(line.category_id)
    );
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

  function companyHome() {
    const mine = rows.filter((r) => r.evaluation_id);
    const q = catalogQ;
    const filtered = Boolean(q || Object.values(catalogFilt).some((v) => String(v || "").trim()));
    let found = "";
    if (!catalog.length && filtered) found = emptyState(t("own_lookup_none"), true);
    else if (!catalog.length) found = emptyState(t("own_catalog_empty"), true);
    else if (lookupNeedPick && catalog.length > 1) found = `<p class="table-hint">${esc(t("own_lookup_pick"))}</p>`;
    const cats = (meta.categories || []).map((c) => [c.category_id, t("category_n", { n: c.category_id })]);
    const pats = (meta.patterns || []).map((p) => [p, patLabel(p)]);
    const kinds = (meta.kinds || ["private", "classic", "motorcycle"]).map((k) => [k, kindLabel(k)]);
    const digitOpts = [1, 2, 3, 4, 5, 6].map((n) => [n, t("n_digits_pl", { n })]);
    const hits = catalog.length
      ? `<div class="sheet-card own-lookup-hits"><table class="ledger own-table"><thead><tr>
          <th>${esc(t("col_plate"))}</th>
          <th>${esc(t("category"))}</th>
          <th>${esc(t("pattern"))}</th>
          <th>${esc(t("own_eval_col"))}</th>
          <th>${esc(t("own_price"))}</th>
          <th>${esc(t("own_col_status"))}</th>
        </tr></thead><tbody>
        ${catalog
          .map((line) => {
            const req = requestMatch(line);
            const st = req ? statusChip(req.status) : `<span class="status-pill is-draft">${esc(t("own_ready_price"))}</span>`;
            return `<tr data-own-catalog="${esc(line.evaluation_id)}|${esc(line.plate)}|${esc(line.category_id)}">
              ${plateCell(line)}
              <td>${esc(t("category_n", { n: line.category_id }))}</td>
              <td>${esc(patLabel(line.pattern))}</td>
              <td class="paid">${esc(money(line.evaluation_price))}${lineRemark(line)}</td>
              <td class="paid">${esc(money(line.ownership_price))}</td>
              <td>${st}</td>
            </tr>`;
          })
          .join("")}
      </tbody></table></div>`
      : "";
    const mineTable = `<section class="own-requests">
      <h2 class="own-h">${esc(t("own_my_requests"))}</h2>
      ${
        mine.length
          ? `<div class="sheet-card"><table class="ledger own-table"><thead><tr>
          <th>${esc(t("col_plate"))}</th>
          <th>${esc(t("own_price"))}</th>
          <th>${esc(t("own_col_status"))}</th>
          <th class="own-act-cell"></th>
        </tr></thead><tbody>
        ${mine
          .map((r) => {
            const price = r.snapshot && r.snapshot.price != null ? money(r.snapshot.price) : t("dash");
            return `<tr data-own-open-req="${esc(r.id)}">${plateCell(r)}
              <td class="paid">${esc(price)}</td>
              <td>${statusChip(r.status)}</td>
              <td class="own-act-cell">${canDeleteReq(r) ? `<span class="own-row-actions">${deleteBtn(r.id, "req")}</span>` : ""}</td>
            </tr>`;
          })
          .join("")}
        </tbody></table></div>`
          : `<div class="sheet-card"><p class="table-hint">${esc(t("own_empty_list"))}</p></div>`
      }
    </section>`;
    return `<div class="own-panel own-lookup">
      <p class="own-workline">${esc(t("own_catalog_lead"))}</p>
      <div class="own-catalog-filters">
        ${catFilterSelect("pattern", t("pattern"), catalogFilt.pattern, [["", t("own_all_patterns")], ...pats])}
        ${catFilterSelect("category_id", t("category"), catalogFilt.category_id, [["", t("own_all_categories")], ...cats])}
        ${catFilterSelect("n_digits", t("digits"), catalogFilt.n_digits, [["", t("own_all_digits")], ...digitOpts])}
        ${catFilterSelect("plate_type", t("kind"), catalogFilt.plate_type, [["", t("kind_all")], ...kinds])}
      </div>
      <form class="own-lookup-go" data-own-lookup-form>
        <label class="own-field"><span>${esc(t("own_lookup_plate"))}</span>
          <input data-own-lookup type="text" inputmode="numeric" maxlength="6" dir="ltr" autocomplete="off" value="${esc(q)}" placeholder="${esc(t("own_lookup_ph"))}" />
        </label>
        <button type="submit" class="stamp" data-own-start-req>${esc(t("own_start_request"))}</button>
      </form>
      ${catalog.length ? `<p class="table-hint">${esc(t("own_catalog_n", { n: catalog.length }))}</p>` : ""}
      ${found}
    </div>${hits}${mineTable}`;
  }

  function docLink(r, kind, label, lab) {
    if (!r.id) return "";
    const q = new URLSearchParams({ role, kind });
    if (label) q.set("label", label);
    return `<a class="open-book" href="/api/mulkiya/requests/${esc(r.id)}/letter?${q.toString()}" target="_blank" rel="noopener">${esc(lab)}</a>`;
  }

  function companyCase(r) {
    const snap = r.snapshot || {};
    const rejected = r.rejection && r.rejection.flag
      ? `<p class="honest">${esc(t("own_rejected_flag"))} ${esc(r.rejection.remark || "")}</p>`
      : "";
    const types = (meta.entity_types || []).map((k) => [k, entityLabel(k)]);
    const canEdit = r.status === "draft";
    const docs = canEdit
      ? `<div class="own-grid own-docs">
          ${fieldSelect("entity_type", t("own_entity_type"), draft.entity_type || r.entity_type, types)}
          <label class="own-field"><span>${esc(t("own_entity_name"))}</span>
            <input data-own-field="entity_name" type="text" maxlength="120" value="${esc(draft.entity_name || r.entity_name || "")}" autocomplete="organization" />
          </label>
          <label class="own-field own-file"><span>${esc(t("own_letter"))}</span>
            <input data-own-file="letter" type="file" accept="application/pdf,.pdf" />
            <em>${draft.file ? esc(draft.file.name) : draft.existingLetter || r.has_letter ? esc(t("own_letter_kept")) : esc(t("own_letter_need"))}</em>
          </label>
          <label class="own-field own-file"><span>${esc(t("own_licence"))}</span>
            <input data-own-file="licence" type="file" accept="application/pdf,.pdf" />
            <em>${draft.licenceFile ? esc(draft.licenceFile.name) : draft.existingLicence || r.has_licence ? esc(t("own_letter_kept")) : esc(t("own_licence_need"))}</em>
          </label>
          ${extraDocFields()}
        </div>
        <div class="own-actions">
          <button type="button" class="stamp" data-own-submit-docs>${esc(t("own_docs_submit"))}</button>
        </div>`
      : `<div class="own-case-meta">
          ${r.has_letter ? docLink(r, "letter", "", t("own_open_letter")) : ""}
          ${r.has_licence ? docLink(r, "licence", "", t("own_licence")) : ""}
        </div>
        <p class="table-hint">${esc(r.status === "submitted" ? t("own_docs_waiting") : t("own_payment_off"))}</p>`;
    return `<article class="own-case">
      <header class="own-case-head">
        <button type="button" class="paper-btn" data-own-home>${esc(t("own_back_list"))}</button>
        <span class="own-row-actions">
          ${statusChip(r.status)}
          ${canDeleteReq(r) ? deleteBtn(r.id, "req") : ""}
        </span>
      </header>
      ${rejected}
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
            <p>${esc(t("category_n", { n: r.category_id }))} · ${esc(kindLabel(r.plate_type || "private"))} · ${esc(patLabel(r.pattern))}</p>
          </div>
          <p class="own-price">${esc(money(snap.price))}</p>
          <ul class="own-formula">
            <li><span>${esc(t("own_eval_col"))}</span><strong>${esc(money(snap.average))}</strong></li>
            <li><span>${esc(t("own_share"))}</span><strong>${esc(snap.multiplier_pct)}%</strong></li>
            <li><span>${esc(t("own_years"))}</span><strong>${esc(t("own_years_n", { n: snap.years }))}</strong></li>
          </ul>
          ${snap.remark === "across" ? `<p class="own-note">${esc(t("own_note_across"))}</p>` : ""}
          ${snap.remark === "model" || snap.source === "model" ? `<p class="own-note">${esc(t("own_note_model"))}</p>` : ""}
          <p class="chart-lead">${esc(t("own_docs_lead"))}</p>
        </div>
      </div>
      ${docs}
      ${timeline(r)}
    </article>`;
  }

  function adminCase(r) {
    if (currentKind === "pack") return packCase(r, "admin");
    const snap = r.snapshot || {};
    const docs = `<div class="own-case-meta">
      ${r.has_letter ? docLink(r, "letter", "", t("own_open_letter")) : ""}
      ${r.has_licence ? docLink(r, "licence", "", t("own_licence")) : ""}
    </div>`;
    let actions = "";
    if (r.status === "submitted") {
      actions = `<div class="own-decide">
        <textarea data-own-remark rows="3" maxlength="500" placeholder="${esc(t("own_remark"))}">${esc(remark)}</textarea>
        <div class="own-actions">
          <button type="button" class="stamp" data-own-review="accept">${esc(t("own_docs_ok"))}</button>
          <button type="button" class="paper-btn" data-own-review="reject">${esc(t("own_docs_reject"))}</button>
        </div>
      </div>`;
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
            <p>${esc(t("category_n", { n: r.category_id }))} · ${esc(r.entity_name || "")}</p>
          </div>
          <p class="own-price">${esc(money(snap.price))}</p>
          ${docs}
          <p class="table-hint">${esc(t("own_itc_docs_lead"))}</p>
        </div>
      </div>
      ${actions}
      ${timeline(r)}
    </article>`;
  }

  let saleNote = { kind: "", text: "" };

  function adminView() {
    if (view === "case" && caseRow) return adminCase(caseRow);
    const s = meta.settings || {};
    const names = (s.reviewer_names || []).map((n, i) => `<input data-own-rname="${i}" type="text" value="${esc(n)}" />`).join("");
    const adtr = (feed.adtr || [])
      .slice()
      .reverse()
      .map((x) => `<li>${esc(x.at)} · ${esc(x.kind === "ownership" ? t("own_adtr_ownership") : t("own_adtr_price"))} · ${esc(x.plate || x.pattern || "")} · ${esc(money(x.price))}</li>`)
      .join("") || `<li>${esc(t("dash"))}</li>`;
    const sms = (feed.sms || [])
      .slice()
      .reverse()
      .map((x) => `<li>${esc(x.at)} · ${esc(x.message || x.plate || x.pattern || "")}</li>`)
      .join("") || `<li>${esc(t("dash"))}</li>`;
    const waiting = rows.filter((r) => r.status === "submitted" && r.applicant !== "individual");
    const serviceTable = waiting.length
      ? `<table class="ledger own-table"><thead><tr>
          <th>${esc(t("col_plate"))}</th><th>${esc(t("own_price"))}</th><th>${esc(t("own_col_status"))}</th>
          <th class="own-act-cell"></th>
        </tr></thead><tbody>
        ${waiting
          .map(
            (r) =>
              `<tr data-own-open-req="${esc(r.id)}">${plateCell(r)}
              <td class="paid">${esc(money(r.snapshot && r.snapshot.price))}</td>
              <td>${statusChip(r.status)}</td>
              <td class="own-act-cell">${canDeleteReq(r) ? `<span class="own-row-actions">${deleteBtn(r.id, "req")}</span>` : ""}</td></tr>`
          )
          .join("")}
      </tbody></table>`
      : emptyState(t("own_itc_empty"), "row");
    return `${kpiStrip()}
      <h2 class="own-h">${esc(t("own_itc_queue"))}</h2>
      <p class="chart-lead">${esc(t("own_itc_docs_lead"))}</p>
      <div class="sheet-card">${serviceTable}</div>
      <form class="sk-card own-card" data-own-settings>
      <h2>${esc(t("own_settings"))}</h2>
      <div class="own-grid own-grid-4">
        <label class="own-field"><span>${esc(t("own_year_options"))}</span>
          <input data-own-set="year_options" dir="ltr" type="text" value="${esc((s.year_options || []).join(", "))}" />
        </label>
        <label class="own-field"><span>${esc(t("own_percent_options"))}</span>
          <input data-own-set="percent_options" dir="ltr" type="text" value="${esc((s.percent_options || []).join(", "))}" />
        </label>
        <label class="own-field"><span>${esc(t("own_support"))}</span>
          <input data-own-set="support_contact" type="text" value="${esc(s.support_contact || "")}" />
        </label>
        <label class="own-field"><span>${esc(t("own_reviewer_n"))}</span>
          <input data-own-set="reviewer_count" dir="ltr" type="number" min="1" max="7" value="${esc(s.reviewer_count)}" />
        </label>
      </div>
      <div class="own-set-pair">
        <div class="own-field">
          <span class="own-names-lab">${esc(t("own_reviewer_names"))}</span>
          <div class="own-names">${names}</div>
        </div>
        <label class="own-field own-extras"><span>${esc(t("own_extra_docs"))}</span>
          <textarea data-own-extras rows="4">${esc((s.extra_docs || []).map((d) => (d.entity_type || "all") + " | " + d.label).join("\n"))}</textarea>
        </label>
      </div>
      <button type="submit" class="stamp">${esc(t("own_save_settings"))}</button>
    </form>
    <form class="sk-card own-card" data-manual-sale>
      <h2>${esc(t("own_manual_sale"))}</h2>
      <p class="table-hint">${esc(t("own_manual_lead"))}</p>
      <div class="own-grid own-grid-sale">
        <label class="own-field"><span>${esc(t("kind"))}</span>
          <select name="plate_type">
            <option value="private">${esc(I18n.kind("private"))}</option>
            <option value="classic">${esc(I18n.kind("classic"))}</option>
            <option value="motorcycle">${esc(I18n.kind("motorcycle"))}</option>
          </select></label>
        <label class="own-field"><span>${esc(t("plate_number"))}</span><input name="plate" inputmode="numeric" maxlength="5" pattern="[0-9]{1,5}" required dir="ltr" /></label>
        <label class="own-field"><span>${esc(t("category"))}</span><input name="category_id" type="number" min="1" max="50" value="17" dir="ltr" /></label>
        <label class="own-field"><span>${esc(t("col_price"))}</span><input name="sale_value" type="number" min="1" step="1" required dir="ltr" /></label>
        <label class="own-field"><span>${esc(t("col_date"))}</span><input name="sale_date" type="date" max="${new Date().toISOString().slice(0, 10)}" required /></label>
        <label class="own-field"><span>${esc(t("sold_via"))}</span>
          <select name="channel">
            <option value="electronic">${esc(t("channel_electronic"))}</option>
            <option value="live">${esc(t("channel_live"))}</option>
          </select></label>
        <label class="own-field"><span>${esc(t("own_manual_auction"))}</span><input name="auction_number" type="number" min="1" dir="ltr" /></label>
      </div>
      <p class="acct-note${saleNote.kind ? " is-" + esc(saleNote.kind) : ""}" aria-live="polite">${esc(saleNote.text)}</p>
      <button type="submit" class="stamp">${esc(t("own_manual_add"))}</button>
    </form>
    <div class="own-split">
      <section class="sk-card own-card"><h2>${esc(t("own_adtr_feed"))}</h2><ol class="own-feed">${adtr}</ol></section>
      <section class="sk-card own-card"><h2>${esc(t("own_sms_log"))}</h2><ol class="own-feed">${sms}</ol></section>
    </div>`;
  }

  function evaluatorView() {
    if (view === "form") return evaluatorForm(caseRow);
    if (view === "case" && caseRow) return packCase(caseRow, "eval");
    return evaluatorHome();
  }

  function paint() {
    const el = desk();
    if (!el) return;
    if (painting) return;
    painting = true;
    try {
      const workOnly = isReviewer() || role === "dg" || role === "admin" || role === "evaluator";
      const panel = $("panel-own");
      if (panel) panel.classList.toggle("own-work", workOnly);
      const head = document.querySelector("#panel-own .own-head");
      if (head) head.hidden = view === "case" || view === "form";
      const banner = document.querySelector(".own-banner");
      if (banner) banner.hidden = true;
      let html = "";
      if (err) html += `<p class="honest">${esc(err)}</p>`;
      if (role === "company") {
        html += view === "case" && caseRow ? companyCase(caseRow) : companyHome();
      } else if (role === "evaluator") html += evaluatorView();
      else if (isReviewer()) html += queueView("review");
      else if (role === "dg") html += queueView("dg");
      else html += adminView();
      el.innerHTML = html;
    } finally {
      painting = false;
    }
  }

  async function reloadDesk() {
    err = "";
    loadStages();
    try {
      await loadMeta();
      if (role === "company") {
        await Promise.all([loadRows(), loadCatalog()]);
      } else if (role === "admin") {
        await loadRows();
        try {
          await loadFeed();
        } catch (e) {
          feed = { adtr: [], sms: [] };
        }
      } else {
        await loadPacks();
      }
      if (currentId && (view === "case" || view === "form")) {
        try {
          if (currentKind === "request") await loadCase(currentId);
          else await loadPack(currentId);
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

  function readEvalFields() {
    const root = document.getElementById("panel-own");
    if (!root) return;
    root.querySelectorAll("[data-own-field]").forEach((field) => {
      const key = field.getAttribute("data-own-field");
      if (!key) return;
      let val = field.value;
      if (key === "years" || key === "multiplier_pct") val = Number(val);
      if (key === "entity_name" || key === "entity_type") draft[key] = val;
      else evalForm[key] = val;
    });
    syncChecks("patterns");
    syncChecks("categories");
  }

  async function generatePack() {
    readEvalFields();
    if (!asCheckList(evalForm.patterns).length) {
      err = t("own_need_patterns");
      paint();
      return;
    }
    if (!asCheckList(evalForm.categories).length) {
      err = t("own_need_categories");
      paint();
      return;
    }
    busy = true;
    err = "";
    paint();
    try {
      const body = packPayload();
      if (caseRow && caseRow.id && caseRow.status === "draft") {
        caseRow = await api("/api/mulkiya/evaluations/" + encodeURIComponent(caseRow.id), { method: "PATCH", json: body });
      } else {
        caseRow = await api("/api/mulkiya/evaluations", { method: "POST", json: body });
      }
      currentId = caseRow.id;
      currentKind = "pack";
      view = "form";
      await loadPacks();
    } catch (e) {
      err = e.message;
    }
    busy = false;
    paint();
  }

  async function submitPack() {
    if (!caseRow) return;
    busy = true;
    err = "";
    paint();
    try {
      caseRow = await api("/api/mulkiya/evaluations/" + encodeURIComponent(caseRow.id) + "/submit", { method: "POST" });
      await loadPacks();
      view = "home";
      currentId = null;
      caseRow = null;
    } catch (e) {
      err = e.message;
    }
    busy = false;
    paint();
  }

  async function removeItem(kind, id) {
    if (!id) return;
    const ask = kind === "pack" ? t("own_delete_pack_ask") : t("own_delete_ask");
    if (!window.confirm(ask)) return;
    busy = true;
    err = "";
    paint();
    try {
      const path =
        kind === "pack"
          ? "/api/mulkiya/evaluations/" + encodeURIComponent(id)
          : "/api/mulkiya/requests/" + encodeURIComponent(id);
      await api(path, { method: "DELETE" });
      if (currentId === id) {
        currentId = null;
        caseRow = null;
        view = "home";
      }
      if (kind === "pack") {
        await loadPacks();
        await loadRows();
        await loadCatalog();
      } else {
        await loadRows();
        if (role === "company" || role === "admin") await loadCatalog();
      }
    } catch (e) {
      err = e.message;
    }
    busy = false;
    paint();
  }

  async function startRequestFromLookup() {
    const box = document.querySelector("[data-own-lookup]");
    catalogQ = String((box && box.value) || catalogQ || "")
      .replace(/\D/g, "")
      .slice(0, 6);
    if (box) box.value = catalogQ;
    lookupNeedPick = false;
    lookupGen += 1;
    try {
      await loadCatalog();
      if (catalog.length === 1) {
        const line = catalog[0];
        await openCatalog(`${line.evaluation_id}|${line.plate}|${line.category_id}`);
        return;
      }
      lookupNeedPick = catalog.length > 1;
    } catch (e) {
      err = e.message;
    }
    paint();
    const next = document.querySelector("[data-own-lookup]");
    if (next) {
      next.focus();
      const n = next.value.length;
      try {
        next.setSelectionRange(n, n);
      } catch (ex) {
        /* ignore */
      }
    }
  }

  async function openCatalog(raw) {
    lookupGen += 1;
    lookupNeedPick = false;
    const bits = String(raw || "").split("|");
    const evaluationId = bits[0];
    const plate = bits[1];
    const categoryId = Number(bits[2]);
    err = "";
    try {
      const existing = rows.find(
        (r) => r.evaluation_id === evaluationId && String(r.plate) === plate && Number(r.category_id) === categoryId
      );
      if (existing) {
        await loadCase(existing.id);
        draft.entity_name = existing.entity_name || companyName();
        draft.entity_type = existing.entity_type || "private";
        draft.existingLetter = Boolean(existing.has_letter);
        draft.existingLicence = Boolean(existing.has_licence);
        view = "case";
        paint();
        return;
      }
      const created = await api("/api/mulkiya/requests", {
        method: "POST",
        json: {
          evaluation_id: evaluationId,
          plate,
          category_id: categoryId,
          entity_name: companyName(),
          entity_type: draft.entity_type || "private",
          applicant: "company",
        },
      });
      await loadRows();
      await loadCase(created.id);
      draft = blankDraft();
      draft.entity_name = created.entity_name || companyName();
      draft.entity_type = created.entity_type || "private";
      draft.existingLetter = Boolean(created.has_letter);
      draft.existingLicence = Boolean(created.has_licence);
      view = "case";
    } catch (e) {
      err = e.message;
    }
    paint();
  }

  async function submitDocs() {
    if (!caseRow) return;
    readEvalFields();
    if (!(draft.entity_name || caseRow.entity_name || "").trim()) {
      err = t("own_need_name");
      paint();
      return;
    }
    if (!draft.file && !draft.existingLetter && !caseRow.has_letter) {
      err = t("own_letter_need");
      paint();
      return;
    }
    if (!draft.licenceFile && !draft.existingLicence && !caseRow.has_licence) {
      err = t("own_licence_need");
      paint();
      return;
    }
    const extras = ((meta && meta.settings && meta.settings.extra_docs) || []).filter(
      (d) => !d.entity_type || d.entity_type === "all" || d.entity_type === (draft.entity_type || caseRow.entity_type)
    );
    for (const doc of extras) {
      const have = (caseRow.extra_files || []).some((item) => item.label === doc.label);
      if (!draft.extraFiles || !draft.extraFiles[doc.label]) {
        if (!have) {
          err = t("own_extra_need") + " " + doc.label;
          paint();
          return;
        }
      }
    }
    busy = true;
    err = "";
    paint();
    try {
      await api("/api/mulkiya/requests/" + encodeURIComponent(caseRow.id), {
        method: "PATCH",
        json: {
          entity_name: (draft.entity_name || caseRow.entity_name || "").trim(),
          entity_type: draft.entity_type || caseRow.entity_type,
        },
      });
      const uploads = [
        ["letter", draft.file],
        ["licence", draft.licenceFile],
      ];
      for (const [kind, file] of uploads) {
        if (!file) continue;
        const fd = new FormData();
        fd.append("file", file, file.name || kind + ".pdf");
        await api("/api/mulkiya/requests/" + encodeURIComponent(caseRow.id) + "/letter?kind=" + kind, { method: "POST", body: fd });
      }
      const extraFiles = draft.extraFiles || {};
      for (const label of Object.keys(extraFiles)) {
        const file = extraFiles[label];
        if (!file) continue;
        const fd = new FormData();
        fd.append("file", file, file.name || "extra.pdf");
        await api(
          "/api/mulkiya/requests/" + encodeURIComponent(caseRow.id) + "/letter?kind=extra&label=" + encodeURIComponent(label),
          { method: "POST", body: fd }
        );
      }
      caseRow = await api("/api/mulkiya/requests/" + encodeURIComponent(caseRow.id) + "/submit", { method: "POST" });
      draft = blankDraft();
      await loadRows();
      await loadCatalog();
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
        ? `/api/mulkiya/evaluations/${encodeURIComponent(caseRow.id)}/decide`
        : `/api/mulkiya/evaluations/${encodeURIComponent(caseRow.id)}/vote`;
      caseRow = await api(path, { method: "POST", json: { decision: kind, remark } });
      remark = "";
      await loadPacks();
    } catch (e) {
      err = e.message;
    }
    paint();
  }

  async function onReview(kind) {
    if (!caseRow) return;
    const box = document.querySelector("[data-own-remark]");
    remark = box ? box.value.trim() : remark;
    if (!remark) {
      err = t("own_need_remark");
      paint();
      return;
    }
    try {
      caseRow = await api(`/api/mulkiya/requests/${encodeURIComponent(caseRow.id)}/review`, {
        method: "POST",
        json: { decision: kind, remark },
      });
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
      draft = blankDraft();
      paintStages();
      await reloadDesk();
    });
    document.addEventListener("click", async (e) => {
      const as = e.target.closest("[data-view-as]");
      if (as) {
        await switchRole(as.getAttribute("data-view-as"));
        return;
      }
      const neu = e.target.closest("[data-own-new-eval]");
      if (neu) {
        view = "form";
        caseRow = null;
        currentId = null;
        currentKind = "pack";
        evalForm = blankEval();
        if (meta && meta.settings) {
          evalForm.years = meta.settings.default_years;
          evalForm.multiplier_pct = meta.settings.multiplier_pct;
        }
        if (meta && meta.categories && meta.categories.length) {
          evalForm.categories = meta.categories.map((c) => c.category_id);
        }
        err = "";
        paint();
        return;
      }
      const home = e.target.closest("[data-own-home]");
      if (home) {
        view = "home";
        caseRow = null;
        currentId = null;
        paint();
        return;
      }
      const del = e.target.closest("[data-own-delete]");
      if (del && $("panel-own") && $("panel-own").contains(del)) {
        await removeItem(del.getAttribute("data-own-delete-kind") || "req", del.getAttribute("data-own-delete"));
        return;
      }
      const gen = e.target.closest("[data-own-generate]");
      if (gen && !gen.disabled) {
        await generatePack();
        return;
      }
      const sub = e.target.closest("[data-own-submit-pack]");
      if (sub) {
        await submitPack();
        return;
      }
      const docs = e.target.closest("[data-own-submit-docs]");
      if (docs) {
        await submitDocs();
        return;
      }
      const cat = e.target.closest("[data-own-catalog]");
      if (cat && $("panel-own") && $("panel-own").contains(cat)) {
        await openCatalog(cat.getAttribute("data-own-catalog"));
        return;
      }
      const openPack = e.target.closest("[data-own-open-pack]");
      if (openPack && $("panel-own") && $("panel-own").contains(openPack)) {
        try {
          await loadPack(openPack.getAttribute("data-own-open-pack"));
          view = role === "evaluator" && caseRow.status === "draft" ? "form" : "case";
          remark = "";
        } catch (ex) {
          err = ex.message;
        }
        paint();
        return;
      }
      const openReq = e.target.closest("[data-own-open-req]");
      if (openReq && $("panel-own") && $("panel-own").contains(openReq)) {
        try {
          await loadCase(openReq.getAttribute("data-own-open-req"));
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
      const revBtn = e.target.closest("[data-own-review]");
      if (revBtn) {
        await onReview(revBtn.getAttribute("data-own-review"));
      }
    });
    document.addEventListener("change", async (e) => {
      const file = e.target.closest("[data-own-file]");
      if (file && file.files && file.files[0]) {
        const kind = file.getAttribute("data-own-file") || "letter";
        if (kind === "licence") draft.licenceFile = file.files[0];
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
      const all = e.target.closest("[data-own-all]");
      if (all) {
        syncChecks(all.getAttribute("data-own-all"), all.checked);
        return;
      }
      const chk = e.target.closest("[data-own-check]");
      if (chk) {
        syncChecks(chk.getAttribute("data-own-check"));
        return;
      }
      const catFilt = e.target.closest("[data-own-cat-filter]");
      if (catFilt) {
        catalogFilt[catFilt.getAttribute("data-own-cat-filter")] = catFilt.value;
        lookupNeedPick = false;
        lookupGen += 1;
        const gen = lookupGen;
        loadCatalog()
          .then(() => {
            if (gen !== lookupGen) return;
            paint();
          })
          .catch((ex) => {
            err = ex.message;
            paint();
          });
        return;
      }
      const field = e.target.closest("[data-own-field]");
      if (!field) return;
      const key = field.getAttribute("data-own-field");
      let val = field.value;
      if (key === "years" || key === "multiplier_pct") val = Number(val);
      if (key === "entity_name" || key === "entity_type") draft[key] = val;
      else evalForm[key] = val;
    });
    document.addEventListener("input", (e) => {
      const rem = e.target.closest("[data-own-remark]");
      if (rem) remark = rem.value;
      const look = e.target.closest("[data-own-lookup]");
      if (!look) return;
      lookupNeedPick = false;
      catalogQ = String(look.value || "")
        .replace(/\D/g, "")
        .slice(0, 6);
      look.value = catalogQ;
      const gen = ++lookupGen;
      window.setTimeout(async () => {
        if (gen !== lookupGen) return;
        try {
          await loadCatalog();
        } catch (ex) {
          err = ex.message;
        }
        if (gen !== lookupGen) return;
        paint();
        const box = document.querySelector("[data-own-lookup]");
        if (box) {
          box.focus();
          const n = box.value.length;
          try {
            box.setSelectionRange(n, n);
          } catch (ex) {
            /* ignore */
          }
        }
      }, 80);
    });
    document.addEventListener("submit", async (e) => {
      const lookupForm = e.target.closest("[data-own-lookup-form]");
      if (lookupForm) {
        e.preventDefault();
        await startRequestFromLookup();
        return;
      }
      const sale = e.target.closest("[data-manual-sale]");
      if (sale) {
        e.preventDefault();
        const data = new FormData(sale);
        const kind = String(data.get("plate_type") || "private");
        const btn = sale.querySelector("button[type=submit]");
        if (btn) btn.disabled = true;
        try {
          const res = await api("/api/admin/sales", {
            method: "POST",
            json: {
              plate: String(data.get("plate") || "").trim(),
              category_id: kind === "private" ? Number(data.get("category_id")) : 0,
              sale_value: Number(data.get("sale_value")),
              sale_date: String(data.get("sale_date") || ""),
              plate_type: kind,
              channel: String(data.get("channel") || "electronic"),
              auction_number: data.get("auction_number") ? Number(data.get("auction_number")) : null,
            },
          });
          const row = res.sale || {};
          saleNote = {
            kind: "good",
            text: t("own_manual_done", { plate: row.plate_number, price: money(row.sale_value), date: row.sale_date }),
          };
        } catch (ex) {
          saleNote = { kind: "bad", text: I18n.tx(ex.message) };
        }
        paint();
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
    await reloadDesk();
  }

  async function load() {
    bind();
    persistRole(savedRole());
    view = "home";
    await reloadDesk();
  }

  function refresh() {
    // A language switch before Ownership was ever opened: nothing loaded yet, nothing to repaint.
    if (!meta) return;
    paintStages();
    paint();
  }

  function getState() {
    return { role, view, id: currentId, kind: currentKind, status: caseRow && caseRow.status };
  }

  return { init, load, refresh, api: { getState } };
})();
