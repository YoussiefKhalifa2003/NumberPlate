const Session = (() => {
  // The server owns the session (HttpOnly cookie). This keeps a copy of the signed-in
  // user so scripts can read the name and role synchronously.
  const KEY = "plate-session";
  const ROLE_KEY = "plate-own-role";
  const EVENT = "plate-session-change";

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function t(k, v) {
    return typeof I18n !== "undefined" ? I18n.t(k, v) : k;
  }

  function shape(obj) {
    if (!obj || typeof obj !== "object") return null;
    const name = String(obj.name || "").trim();
    const role = String(obj.role || "").trim();
    if (!name || !role) return null;
    return {
      id: String(obj.id || ""),
      name,
      role,
      // The account's own role. It differs from `role` only while an admin views the desk as someone else.
      accountRole: String(obj.account_role || obj.accountRole || role),
      email: String(obj.email || ""),
      org: String(obj.org || ""),
      method: "account",
    };
  }

  function get() {
    try {
      return shape(JSON.parse(localStorage.getItem(KEY) || "null"));
    } catch (e) {
      return null;
    }
  }

  function set(next) {
    const sess = shape(next);
    if (!sess) return null;
    const before = get();
    try {
      localStorage.setItem(KEY, JSON.stringify(sess));
      localStorage.setItem(ROLE_KEY, sess.role);
    } catch (e) {
      /* ignore */
    }
    if (!before || before.role !== sess.role || before.name !== sess.name || before.id !== sess.id) {
      window.dispatchEvent(new CustomEvent(EVENT, { detail: sess }));
    }
    return sess;
  }

  function clear() {
    try {
      localStorage.removeItem(KEY);
      localStorage.removeItem(ROLE_KEY);
    } catch (e) {
      /* ignore */
    }
    window.dispatchEvent(new CustomEvent(EVENT, { detail: null }));
  }

  function toSignin(expired) {
    clear();
    location.replace("/signin?next=%2Fapp" + (expired ? "&expired=1" : ""));
  }

  // Any API call that comes back 401 means the session ended (idle, signed out elsewhere,
  // or disabled by the admin). Send the person to sign-in once.
  let leaving = false;
  function watchFetch() {
    if (window.__plateFetchWatched || typeof window.fetch !== "function") return;
    window.__plateFetchWatched = true;
    const raw = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const res = await raw(input, init);
      const url = typeof input === "string" ? input : (input && input.url) || "";
      const path = url.replace(location.origin, "");
      if (res.status === 401 && path.startsWith("/api/") && !path.startsWith("/api/auth/") && !leaving) {
        leaving = true;
        toSignin(true);
      }
      return res;
    };
  }

  // Called inline on the desk page. The server injects window.__PLATE_USER__ when the cookie is valid.
  function require() {
    const fromServer = shape(window.__PLATE_USER__);
    if (fromServer) {
      set(fromServer);
      watchFetch();
      return get();
    }
    const cached = get();
    watchFetch();
    fetch("/api/auth/me", { credentials: "same-origin" })
      .then((res) => {
        if (res.status === 401) toSignin(Boolean(cached));
        return res.ok ? res.json() : null;
      })
      .then((data) => {
        if (data && data.user) set(data.user);
      })
      .catch(() => {
        /* offline: keep the cached copy */
      });
    return cached;
  }

  function isRealAdmin() {
    const s = get();
    return Boolean(s && s.accountRole === "admin");
  }

  function isActing() {
    const s = get();
    return Boolean(s && s.accountRole === "admin" && s.role !== "admin");
  }

  // An admin sees the desk as another role, in this sign-in only. The account stays admin, so going back always works.
  async function viewAs(role) {
    const res = await fetch("/api/auth/view-as", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role }),
    });
    if (res.status === 401) return toSignin(true);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(authError(data.detail));
    return set(data.user);
  }

  async function signOut() {
    try {
      await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" });
    } catch (e) {
      /* the cookie is cleared server-side when reachable */
    }
    clear();
    location.href = "/signin";
  }

  // Same rule as the server: 8+ characters with a letter and a number. Score drives the meter.
  function pwCheck(pw) {
    const s = String(pw || "");
    const len = s.length >= 8;
    const letter = /[A-Za-z؀-ۿ]/.test(s);
    const digit = /\d/.test(s);
    let score = 0;
    if (s.length >= 8) score += 1;
    if (s.length >= 12) score += 1;
    if (/[a-z]/.test(s) && /[A-Z]/.test(s)) score += 1;
    if (/[^A-Za-z0-9؀-ۿ]/.test(s)) score += 1;
    if (!(len && letter && digit)) score = Math.min(score, 1);
    if (!s) score = 0;
    return { len, letter, digit, ok: len && letter && digit && s.length <= 128, score };
  }

  // Bars on one row; the three rules and the strength word share the row under it.
  function pwMeterHtml(prefix) {
    return `<div class="pw-box" data-pw-meter="${prefix}" data-score="-1">
      <div class="pw-bars" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
      <div class="pw-foot">
        <ul class="pw-rules">
          <li data-rule="len">${esc(t("auth_rule_len"))}</li>
          <li data-rule="letter">${esc(t("auth_rule_letter"))}</li>
          <li data-rule="digit">${esc(t("auth_rule_digit"))}</li>
        </ul>
        <span class="pw-word" aria-live="polite"></span>
      </div>
    </div>`;
  }

  function paintMeter(root, prefix, pw) {
    const box = root && root.querySelector(`[data-pw-meter="${prefix}"]`);
    const c = pwCheck(pw);
    if (!box) return c;
    box.setAttribute("data-score", String(pw ? c.score : -1));
    const word = box.querySelector(".pw-word");
    if (word) word.textContent = pw ? t("auth_strength_" + c.score) : "";
    box.querySelectorAll("[data-rule]").forEach((li) => li.classList.toggle("is-ok", Boolean(c[li.getAttribute("data-rule")])));
    return c;
  }

  function authError(code) {
    const key = "auth_err_" + String(code || "generic");
    const text = t(key);
    return text === key ? t("auth_err_generic") : text;
  }

  function initials(name) {
    const parts = String(name || "")
      .trim()
      .split(/\s+/)
      .filter(Boolean);
    if (!parts.length) return "P";
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  }

  function roleLabel(role) {
    const id = String(role || "");
    if (id === "company") return t("own_role_company");
    if (id === "evaluator") return t("own_role_evaluator");
    if (id === "dg") return t("own_role_dg");
    if (id === "admin") return t("own_role_admin");
    if (id.startsWith("reviewer-")) return t("acct_role_seat", { n: id.split("-")[1] || "" });
    if (id === "committee") return t("own_committee");
    return id;
  }

  function paintChrome() {
    const s = get();
    if (!s) return;
    const put = (id, text) => {
      const el = document.getElementById(id);
      if (el) el.textContent = text;
    };
    put("user-name", s.name);
    put("user-role", roleLabel(s.role));
    put("user-av", initials(s.name));
    put("user-pop-name", s.name);
    put("user-email", s.email);
    put("user-org", s.org);
    put("user-method", roleLabel(s.role));
    const org = document.getElementById("user-org");
    if (org) org.hidden = !s.org;
    const acting = isActing();
    const back = document.getElementById("acting-pill");
    if (back) {
      back.hidden = !acting;
      put("acting-role", t("act_viewing", { role: roleLabel(s.role) }));
    }
    const as = document.getElementById("user-viewas");
    if (as) {
      as.hidden = !isRealAdmin();
      as.textContent = t(acting ? "act_back" : "act_menu");
    }
    const manage = document.getElementById("user-manage");
    if (manage) manage.hidden = s.role !== "admin";
    const mailItem = document.getElementById("user-mail");
    if (mailItem) mailItem.hidden = s.role !== "admin";
  }

  function closePop() {
    const pop = document.getElementById("user-pop");
    const btn = document.getElementById("user-btn");
    if (pop) pop.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
  }

  function bindChrome() {
    const btn = document.getElementById("user-btn");
    const pop = document.getElementById("user-pop");
    const menu = document.getElementById("user-menu");
    if (!btn || !pop || !menu) return;
    paintChrome();
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const open = pop.hidden;
      pop.hidden = !open;
      btn.setAttribute("aria-expanded", open ? "true" : "false");
    });
    document.addEventListener("click", (e) => {
      if (!menu.contains(e.target)) closePop();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closePop();
    });
    pop.addEventListener("click", (e) => {
      const acct = e.target.closest("[data-account]");
      if (acct) {
        closePop();
        if (typeof Account !== "undefined") Account.open(acct.getAttribute("data-account"));
        return;
      }
      if (e.target.closest("#user-viewas")) {
        closePop();
        if (isActing()) return viewAs("admin").catch(() => {});
        const tab = document.querySelector('[data-tab="own"]');
        if (tab) tab.click();
        return;
      }
      if (e.target.closest("[data-signout]")) signOut();
    });
    const pill = document.getElementById("acting-pill");
    if (pill) pill.addEventListener("click", () => viewAs("admin").catch(() => {}));
    // Another tab of this browser shares the sign-in: follow its role.
    window.addEventListener("storage", (e) => {
      if (e.key === KEY && e.newValue) window.dispatchEvent(new CustomEvent(EVENT, { detail: get() }));
    });
    window.addEventListener(EVENT, paintChrome);
    if (typeof I18n !== "undefined" && I18n.onChange) I18n.onChange(paintChrome);
  }

  return {
    KEY,
    EVENT,
    esc,
    get,
    set,
    clear,
    require,
    signOut,
    viewAs,
    isActing,
    isRealAdmin,
    pwCheck,
    pwMeterHtml,
    paintMeter,
    authError,
    initials,
    roleLabel,
    bindChrome,
    paintChrome,
  };
})();
