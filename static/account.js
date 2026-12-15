const Account = (() => {
  // Account panel on the desk: change your password, and (admin) manage who can sign in.
  let host = null;
  let view = "password";
  let users = [];
  let roles = [];
  let query = "";
  let note = { kind: "", text: "" };
  let savedId = "";
  let mail = null;
  let mailPick = "";
  let testNote = { kind: "", text: "" };

  const t = (k, v) => (typeof I18n !== "undefined" ? I18n.t(k, v) : k);
  const esc = (s) => Session.esc(s);

  async function call(path, opts) {
    const o = opts || {};
    const init = { method: o.method || "GET", credentials: "same-origin", headers: {} };
    if (o.json) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(o.json);
    }
    let res;
    try {
      res = await fetch(path, init);
    } catch (e) {
      throw new Error(t("auth_err_network"));
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(Session.authError(typeof data.detail === "string" ? data.detail : "generic"));
    return data;
  }

  function me() {
    return Session.get() || {};
  }

  function roleName(id) {
    const r = roles.find((x) => x.id === id);
    if (r && r.seat) {
      const base = t("acct_role_seat", { n: r.seat });
      return r.name && r.name !== "Committee" ? `${base} · ${r.name}` : base;
    }
    return Session.roleLabel(id);
  }

  function when(iso) {
    if (!iso) return t("acct_never");
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    const loc = typeof I18n !== "undefined" && I18n.get() === "ar" ? "ar-AE-u-nu-latn" : "en-GB";
    return d.toLocaleString(loc, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  function noteHtml() {
    if (!note.text) return `<p class="acct-note" aria-live="polite"></p>`;
    return `<p class="acct-note is-${esc(note.kind)}" aria-live="polite">${esc(note.text)}</p>`;
  }

  function tabsHtml() {
    if (me().role !== "admin") return "";
    const tab = (id, key) =>
      `<button type="button" class="acct-tab${view === id ? " is-on" : ""}" data-acct-view="${id}" role="tab" aria-selected="${view === id}">${esc(t(key))}</button>`;
    return `<div class="acct-tabs" role="tablist">${tab("password", "acct_change_pw")}${tab("users", "acct_manage_users")}${tab("mail", "mail_tab")}</div>`;
  }

  // ------------------------------------------------------------------ email (admin)

  const PROVIDERS = [
    { id: "gmail", key: "mail_p_gmail", sub: "mail_p_gmail_sub" },
    { id: "microsoft", key: "mail_p_ms", sub: "mail_p_ms_sub" },
    { id: "smtp", key: "mail_p_smtp", sub: "mail_p_smtp_sub" },
    { id: "off", key: "mail_p_off", sub: "mail_p_off_sub" },
  ];

  function mailErr(raw) {
    const key = "mail_err_" + String(raw || "");
    const text = t(key);
    return text === key ? String(raw || t("auth_err_generic")) : text;
  }

  function mailStatusHtml() {
    if (!mail) return "";
    const mode = mail.mode;
    let head;
    if (mode === "outbox") {
      head = `<p class="mail-status is-off"><strong>${esc(t("mail_status_off"))}</strong> ${esc(t("mail_status_off_sub"))}</p>`;
    } else {
      const who =
        mode === "gmail"
          ? mail.gmail.address
          : mode === "microsoft"
            ? mail.microsoft.sender
            : (mail.smtp && (mail.smtp.from_address || mail.smtp.host)) || t("mail_env");
      const failing = mail.last && !mail.last.ok && mail.last.provider === mode;
      head = `<p class="mail-status ${failing ? "is-off" : "is-on"}"><strong>${esc(t("mail_status_on", { via: t("mail_via_" + mode) }))}</strong> <span dir="ltr">${esc(who || "")}</span></p>`;
    }
    const last = mail.last;
    const lastLine = last
      ? `<p class="mail-last ${last.ok ? "is-good" : "is-bad"}">${esc(
          t(last.ok ? "mail_last_ok" : "mail_last_bad", { when: when(last.at), to: last.to || "" })
        )}${last.ok ? "" : ` <em>${esc(mailErr(last.error))}</em>`}</p>`
      : "";
    return head + lastLine;
  }

  function field(label, name, value, opts) {
    const o = opts || {};
    return `<label class="auth-field"><span>${esc(t(label))}</span>
      <input name="${name}" type="${o.type || "text"}" value="${esc(value || "")}" dir="ltr"
        ${o.placeholder ? `placeholder="${esc(o.placeholder)}"` : ""} autocomplete="${o.auto || "off"}" spellcheck="false" />
      ${o.hint ? `<small>${esc(o.hint)}</small>` : ""}</label>`;
  }

  function secretField(label, name, has) {
    return field(label, name, "", {
      type: "password",
      auto: "new-password",
      placeholder: has ? t("mail_secret_saved") : "",
    });
  }

  function stepsHtml(keys) {
    return `<ol class="mail-steps">${keys.map((k) => `<li>${t(k)}</li>`).join("")}</ol>`;
  }

  function mailFieldsHtml(pick) {
    if (!mail) return "";
    if (pick === "gmail") {
      const g = mail.gmail;
      return `${stepsHtml(["mail_gmail_step1", "mail_gmail_step2", "mail_gmail_step3"])}
        <div class="mail-grid">
          ${field("mail_gmail_address", "gmail.address", g.address, { type: "email", placeholder: "name@gmail.com" })}
          ${secretField("mail_gmail_app_password", "gmail.app_password", g.has_app_password)}
        </div>`;
    }
    if (pick === "microsoft") {
      const m = mail.microsoft;
      return `${stepsHtml(["mail_ms_step1", "mail_ms_step2", "mail_ms_step3", "mail_ms_step4"])}
        <div class="mail-grid">
          ${field("mail_ms_tenant", "microsoft.tenant_id", m.tenant_id, { placeholder: "00000000-0000-0000-0000-000000000000" })}
          ${field("mail_ms_client", "microsoft.client_id", m.client_id, { placeholder: "00000000-0000-0000-0000-000000000000" })}
          ${secretField("mail_ms_secret", "microsoft.client_secret", m.has_client_secret)}
          ${field("mail_ms_sender", "microsoft.sender", m.sender, { type: "email", placeholder: "no-reply@tatweermea.com" })}
        </div>`;
    }
    if (pick === "smtp") {
      const s = mail.smtp;
      const sec = (v, k) => `<option value="${v}"${s.security === v ? " selected" : ""}>${esc(t(k))}</option>`;
      return `<p class="acct-lede">${esc(t("mail_smtp_lede"))}</p>
        <div class="mail-grid">
          ${field("mail_smtp_host", "smtp.host", s.host, { placeholder: "smtp.example.com" })}
          ${field("mail_smtp_port", "smtp.port", s.port, { type: "number" })}
          <label class="auth-field"><span>${esc(t("mail_smtp_security"))}</span>
            <select name="smtp.security" class="acct-role">${sec("starttls", "mail_sec_starttls")}${sec("ssl", "mail_sec_ssl")}${sec("none", "mail_sec_none")}</select></label>
          ${field("mail_smtp_from", "smtp.from_address", s.from_address, { type: "email", placeholder: "no-reply@example.com" })}
          ${field("mail_smtp_user", "smtp.username", s.username)}
          ${secretField("mail_smtp_password", "smtp.password", s.has_password)}
        </div>`;
    }
    return `<p class="acct-lede">${esc(t(mail.env_smtp ? "mail_off_env" : "mail_off_lede"))}</p>`;
  }

  function mailHtml() {
    if (!mail) return `<p class="acct-lede">${esc(t("mail_loading"))}</p>`;
    const pick = mailPick || mail.provider || "off";
    const cards = PROVIDERS.map(
      (p) => `<label class="mail-pick${pick === p.id ? " is-on" : ""}">
        <input type="radio" name="provider" value="${p.id}"${pick === p.id ? " checked" : ""} />
        <span class="mail-ico mail-ico-${p.id}" aria-hidden="true"></span>
        <span><strong>${esc(t(p.key))}</strong><small>${esc(t(p.sub))}</small></span>
      </label>`
    ).join("");
    const testDisabled = mail.mode === "outbox" ? " disabled" : "";
    return `<div class="mail-wrap">
      ${mailStatusHtml()}
      <form class="acct-form" data-mail-form novalidate>
        <p class="mail-lab">${esc(t("mail_pick"))}</p>
        <div class="mail-picks">${cards}</div>
        <div class="mail-fields">${mailFieldsHtml(pick)}</div>
        ${pick === "off" ? "" : `<div class="mail-grid">${field("mail_from_name", "from_name", mail.from_name || "Plates")}</div>`}
        ${noteHtml()}
        <button type="submit" class="stamp">${esc(t("mail_save"))}</button>
      </form>
      <form class="mail-test" data-mail-test novalidate>
        <p class="mail-lab">${esc(t("mail_test_title"))}</p>
        <p class="acct-lede">${esc(t("mail_test_lede"))}</p>
        <div class="mail-test-row">
          <input type="email" name="to" class="acct-search" dir="ltr" value="${esc(me().email || "")}" />
          <button type="submit" class="acct-toggle"${testDisabled}>${esc(t("mail_test_send"))}</button>
        </div>
        <p class="acct-note${testNote.kind ? " is-" + esc(testNote.kind) : ""}" aria-live="polite">${esc(testNote.text)}</p>
      </form>
    </div>`;
  }

  async function loadMail() {
    try {
      mail = await call("/api/auth/mail");
      mailPick = mail.provider || "off";
    } catch (e) {
      note = { kind: "bad", text: e.message };
    }
    paint();
  }

  function mailBody(form) {
    const body = { provider: mailPick || "off" };
    form.querySelectorAll("input[name], select[name]").forEach((el) => {
      if (el.name === "provider") return;
      const parts = el.name.split(".");
      if (parts.length === 2) {
        body[parts[0]] = body[parts[0]] || {};
        body[parts[0]][parts[1]] = el.value;
      } else {
        body[el.name] = el.value;
      }
    });
    return body;
  }

  async function saveMail(form) {
    const btn = form.querySelector("button[type=submit]");
    btn.disabled = true;
    try {
      const res = await fetch("/api/auth/mail", {
        method: "PUT",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(mailBody(form)),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(mailErr(typeof data.detail === "string" ? data.detail : "generic"));
      mail = data;
      mailPick = mail.provider;
      note = { kind: "good", text: t(mail.mode === "outbox" ? "mail_saved_off" : "mail_saved") };
      testNote = { kind: "", text: "" };
    } catch (ex) {
      note = { kind: "bad", text: ex.message };
    }
    paint();
  }

  async function testMail(form) {
    const to = form.elements.namedItem("to").value.trim();
    const btn = form.querySelector("button[type=submit]");
    btn.disabled = true;
    testNote = { kind: "", text: t("mail_testing") };
    const el = form.querySelector(".acct-note");
    if (el) el.textContent = testNote.text;
    try {
      const data = await call("/api/auth/mail/test", { method: "POST", json: { to } });
      mail = data.config || mail;
      testNote = data.ok
        ? { kind: "good", text: t("mail_test_ok", { to: data.to }) }
        : { kind: "bad", text: mailErr(data.error) };
    } catch (ex) {
      testNote = { kind: "bad", text: ex.message };
    }
    paint();
  }

  function passwordHtml() {
    return `<form class="acct-form" data-acct-pw novalidate>
      <p class="acct-lede">${esc(t("acct_pw_lede"))}</p>
      <label class="auth-field"><span>${esc(t("auth_current_password"))}</span>
        <input type="password" name="current" autocomplete="current-password" dir="ltr" required /></label>
      <label class="auth-field"><span>${esc(t("auth_new_password"))}</span>
        <input type="password" name="new" autocomplete="new-password" dir="ltr" required /></label>
      ${Session.pwMeterHtml("acct")}
      <label class="auth-field"><span>${esc(t("auth_confirm"))}</span>
        <input type="password" name="confirm" autocomplete="new-password" dir="ltr" required /></label>
      ${noteHtml()}
      <button type="submit" class="stamp">${esc(t("acct_pw_save"))}</button>
    </form>`;
  }

  function usersHtml() {
    const q = query.trim().toLowerCase();
    const list = users.filter(
      (u) => !q || [u.name, u.email, u.org].some((v) => String(v || "").toLowerCase().includes(q))
    );
    const self = me().id;
    const roleSelect = (u) =>
      `<select class="acct-role" data-acct-role="${esc(u.id)}" aria-label="${esc(t("acct_col_role"))}">
        ${roles.map((r) => `<option value="${esc(r.id)}"${r.id === u.role ? " selected" : ""}>${esc(roleName(r.id))}</option>`).join("")}
        ${roles.some((r) => r.id === u.role) ? "" : `<option value="${esc(u.role)}" selected>${esc(roleName(u.role))}</option>`}
      </select>`;
    const rows = list
      .map(
        (u) => `<tr class="${u.active ? "" : "is-off"}${savedId === u.id ? " is-saved" : ""}">
          <td><div class="acct-person">
            <span class="acct-av" aria-hidden="true">${esc(Session.initials(u.name))}</span>
            <span><strong>${esc(u.name)}${u.id === self ? ` <em class="acct-you">${esc(t("acct_you"))}</em>` : ""}</strong>
            <small dir="ltr">${esc(u.email)}</small>${u.org ? `<small>${esc(u.org)}</small>` : ""}</span>
          </div></td>
          <td>${u.id === self ? `<span class="acct-role-own">${esc(roleName(u.role))}</span>` : roleSelect(u)}</td>
          <td><span class="acct-state ${u.active ? "is-on" : "is-off"}">${esc(t(u.active ? "acct_active" : "acct_disabled"))}</span></td>
          <td class="acct-when">${esc(when(u.last_login))}</td>
          <td class="acct-act">${
            u.id === self
              ? ""
              : `<button type="button" class="acct-toggle" data-acct-active="${esc(u.id)}" data-next="${u.active ? "0" : "1"}">${esc(t(u.active ? "acct_turn_off" : "acct_turn_on"))}</button>`
          }</td>
        </tr>`
      )
      .join("");
    return `<div class="acct-users">
      <p class="acct-lede">${esc(t("acct_users_lede"))}</p>
      <div class="acct-bar">
        <input type="search" class="acct-search" data-acct-search value="${esc(query)}" placeholder="${esc(t("acct_search"))}" />
        <span class="acct-count">${esc(t("acct_users_count", { n: users.length }))}</span>
      </div>
      ${noteHtml()}
      <div class="acct-table-wrap">
        <table class="acct-table">
          <thead><tr>
            <th>${esc(t("acct_col_person"))}</th><th>${esc(t("acct_col_role"))}</th>
            <th>${esc(t("acct_col_status"))}</th><th>${esc(t("acct_col_last"))}</th><th></th>
          </tr></thead>
          <tbody>${rows || `<tr><td colspan="5" class="acct-empty">${esc(t("acct_none"))}</td></tr>`}</tbody>
        </table>
      </div>
    </div>`;
  }

  function paint() {
    if (!host) return;
    const title = view === "users" ? t("acct_manage_users") : view === "mail" ? t("mail_title") : t("acct_change_pw");
    host.querySelector(".acct-panel").innerHTML = `
      <header class="acct-head">
        <div>
          <p class="acct-kicker">${esc(me().name || "")}</p>
          <h2 id="acct-title">${esc(title)}</h2>
        </div>
        <button type="button" class="acct-close" data-acct-close aria-label="${esc(t("close"))}">×</button>
      </header>
      ${tabsHtml()}
      <div class="acct-body">${view === "users" ? usersHtml() : view === "mail" ? mailHtml() : passwordHtml()}</div>`;
    host.querySelector(".acct-panel").classList.toggle("is-wide", view === "users" || view === "mail");
  }

  async function loadUsers() {
    try {
      const data = await call("/api/auth/users");
      users = data.users || [];
      roles = data.roles || [];
    } catch (e) {
      note = { kind: "bad", text: e.message };
    }
    paint();
  }

  function ensure() {
    if (host) return host;
    host = document.createElement("div");
    host.className = "acct-modal";
    host.hidden = true;
    host.innerHTML = `<div class="acct-scrim" data-acct-close></div>
      <section class="acct-panel" role="dialog" aria-modal="true" aria-labelledby="acct-title"></section>`;
    document.body.appendChild(host);

    host.addEventListener("click", async (e) => {
      if (e.target.closest("[data-acct-close]")) return close();
      const tab = e.target.closest("[data-acct-view]");
      if (tab) return open(tab.getAttribute("data-acct-view"));
      const tog = e.target.closest("[data-acct-active]");
      if (tog) {
        tog.disabled = true;
        await patch(tog.getAttribute("data-acct-active"), { active: tog.getAttribute("data-next") === "1" });
      }
    });
    host.addEventListener("change", async (e) => {
      const sel = e.target.closest("[data-acct-role]");
      if (sel) await patch(sel.getAttribute("data-acct-role"), { role: sel.value });
      if (e.target.matches('[data-mail-form] input[name="provider"]')) {
        mailPick = e.target.value;
        note = { kind: "", text: "" };
        paint();
      }
    });
    host.addEventListener("input", (e) => {
      if (e.target.matches("[data-acct-search]")) {
        query = e.target.value;
        const pos = e.target.selectionStart;
        paint();
        const box = host.querySelector("[data-acct-search]");
        if (box) {
          box.focus();
          box.setSelectionRange(pos, pos);
        }
        return;
      }
      if (e.target.name === "new") Session.paintMeter(host, "acct", e.target.value);
    });
    host.addEventListener("submit", async (e) => {
      const mailForm = e.target.closest("[data-mail-form]");
      if (mailForm) {
        e.preventDefault();
        return saveMail(mailForm);
      }
      const testForm = e.target.closest("[data-mail-test]");
      if (testForm) {
        e.preventDefault();
        return testMail(testForm);
      }
      const form = e.target.closest("[data-acct-pw]");
      if (!form) return;
      e.preventDefault();
      const current = form.current.value;
      const next = form.new.value;
      if (!Session.pwCheck(next).ok) return flash("bad", Session.authError("weak_password"));
      if (next !== form.confirm.value) return flash("bad", Session.authError("mismatch"));
      const btn = form.querySelector("button[type=submit]");
      btn.disabled = true;
      try {
        await call("/api/auth/password", { method: "POST", json: { current, new: next } });
        note = { kind: "good", text: t("acct_pw_done") };
        paint();
      } catch (ex) {
        btn.disabled = false;
        flash("bad", ex.message);
      }
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && host && !host.hidden) close();
    });
    if (typeof I18n !== "undefined" && I18n.onChange) I18n.onChange(() => host && !host.hidden && paint());
    return host;
  }

  function flash(kind, text) {
    note = { kind, text };
    const el = host && host.querySelector(".acct-note");
    if (el) {
      el.className = `acct-note is-${kind}`;
      el.textContent = text;
    }
  }

  async function patch(id, body) {
    try {
      const data = await call(`/api/auth/users/${encodeURIComponent(id)}`, { method: "PATCH", json: body });
      users = users.map((u) => (u.id === id ? data.user : u));
      savedId = id;
      note = { kind: "good", text: t("acct_saved") };
      window.setTimeout(() => {
        savedId = "";
      }, 1600);
    } catch (e) {
      note = { kind: "bad", text: e.message };
    }
    paint();
  }

  function open(which) {
    ensure();
    const admin = me().role === "admin";
    view = admin && (which === "users" || which === "mail") ? which : "password";
    note = { kind: "", text: "" };
    testNote = { kind: "", text: "" };
    host.hidden = false;
    document.body.classList.add("acct-open");
    paint();
    if (view === "users") loadUsers();
    if (view === "mail") loadMail();
    const first = host.querySelector("input, select, button.acct-close");
    if (first) first.focus();
  }

  function close() {
    if (!host) return;
    host.hidden = true;
    document.body.classList.remove("acct-open");
  }

  return { open, close };
})();
