const Session = (() => {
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

  function parse(raw) {
    try {
      const obj = JSON.parse(raw);
      if (!obj || typeof obj !== "object") return null;
      const name = String(obj.name || "").trim();
      const role = String(obj.role || "").trim();
      const method = String(obj.method || "demo").trim();
      if (!name || !role) return null;
      const seen = Number(obj.seen) || 0;
      if (seen && Date.now() - seen > 8 * 60 * 60 * 1000) return null;
      return { name, role, method, seen: seen || Date.now() };
    } catch (e) {
      return null;
    }
  }

  function get() {
    try {
      const raw = localStorage.getItem(KEY);
      const sess = parse(raw);
      if (!sess) {
        if (raw) localStorage.removeItem(KEY);
        return null;
      }
      sess.seen = Date.now();
      localStorage.setItem(KEY, JSON.stringify(sess));
      return sess;
    } catch (e) {
      return null;
    }
  }

  function set(next) {
    const sess = {
      name: String((next && next.name) || "").trim(),
      role: String((next && next.role) || "company").trim(),
      method: String((next && next.method) || "demo").trim(),
      seen: Date.now(),
    };
    if (!sess.name) sess.name = demoName(sess.role);
    try {
      localStorage.setItem(KEY, JSON.stringify(sess));
      document.body.classList.toggle("is-company", false);
      localStorage.setItem(ROLE_KEY, sess.role);
    } catch (e) {
      /* ignore */
    }
    window.dispatchEvent(new CustomEvent(EVENT, { detail: sess }));
    return sess;
  }

  function clear() {
    try {
      localStorage.removeItem(KEY);
    } catch (e) {
      /* ignore */
    }
    window.dispatchEvent(new CustomEvent(EVENT, { detail: null }));
  }

  function require() {
    const s = get();
    if (s) return s;
    location.replace("/signin");
    return null;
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

  function demoName(role) {
    const id = String(role || "company");
    if (id === "evaluator") return "Evaluator";
    if (id === "dg") return "Director General";
    if (id === "admin") return "ITC Admin";
    if (id.startsWith("reviewer-")) return "Reviewer " + id.slice("reviewer-".length);
    if (id === "uaepass") return "Yousef Khalifa";
    return "Al Ain Motors";
  }

  function roleLabel(role) {
    const t = typeof I18n !== "undefined" ? I18n.t : (k) => k;
    const id = String(role || "");
    if (id === "company") return t("own_role_company");
    if (id === "evaluator") return t("own_role_evaluator");
    if (id === "dg") return t("own_role_dg");
    if (id === "admin") return t("own_role_admin");
    if (id.startsWith("reviewer-")) return t("own_role_reviewer", { n: id.slice("reviewer-".length) });
    return id;
  }

  function methodLabel(method) {
    const t = typeof I18n !== "undefined" ? I18n.t : (k) => k;
    return method === "uaepass" ? t("user_method_uaepass") : t("user_method_demo");
  }

  function paintChrome() {
    const s = get();
    const nameEl = document.getElementById("user-name");
    const roleEl = document.getElementById("user-role");
    const av = document.getElementById("user-av");
    const methodEl = document.getElementById("user-method");
    if (!s) return;
    document.body.classList.toggle("is-company", false);
    if (nameEl) nameEl.textContent = s.name;
    if (roleEl) roleEl.textContent = roleLabel(s.role);
    if (av) av.textContent = initials(s.name);
    if (methodEl) methodEl.textContent = methodLabel(s.method);
    document.querySelectorAll("[data-switch-role]").forEach((btn) => {
      btn.classList.toggle("is-on", btn.getAttribute("data-switch-role") === s.role);
    });
  }

  function closePop() {
    const pop = document.getElementById("user-pop");
    const btn = document.getElementById("user-btn");
    if (pop) pop.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
  }

  async function fillSwitchList() {
    const list = document.getElementById("user-roles");
    if (!list || typeof I18n === "undefined") return;
    let ids = ["reviewer-1", "reviewer-2", "reviewer-3"];
    let names = [];
    let users = [];
    try {
      const res = await fetch("/api/mulkiya/meta");
      const data = await res.json();
      if (Array.isArray(data.reviewer_ids) && data.reviewer_ids.length) ids = data.reviewer_ids;
      names = (data.settings && data.settings.reviewer_names) || [];
      users = (data.settings && data.settings.users) || [];
    } catch (e) {
      /* keep defaults */
    }
    users = users.filter((u) => u && u.role && u.name);
    const opts = users.length
      ? users.map((u) => [u.role, u.name])
      : [
          ["company", I18n.t("own_role_company")],
          ["evaluator", I18n.t("own_role_evaluator")],
          ...ids.map((id, i) => [id, names[i] || I18n.t("own_role_reviewer", { n: i + 1 })]),
          ["dg", I18n.t("own_role_dg")],
          ["admin", I18n.t("own_role_admin")],
        ];
    const s = get();
    list.innerHTML = opts
      .map(
        ([v, lab]) =>
          `<button type="button" class="user-role-btn${s && s.role === v ? " is-on" : ""}" data-switch-role="${esc(v)}" role="menuitem">${esc(lab)}</button>`
      )
      .join("");
  }

  function bindChrome() {
    const btn = document.getElementById("user-btn");
    const pop = document.getElementById("user-pop");
    const menu = document.getElementById("user-menu");
    if (!btn || !pop || !menu) return;
    paintChrome();
    fillSwitchList();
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
      const sw = e.target.closest("[data-switch-role]");
      if (sw) {
        const role = sw.getAttribute("data-switch-role");
        const cur = get() || {};
        const name = cur.method === "uaepass" ? cur.name : demoName(role);
        set({ name, role, method: cur.method || "demo" });
        closePop();
        return;
      }
      const out = e.target.closest("[data-signout]");
      if (out) {
        clear();
        location.href = "/signin";
      }
    });
    window.addEventListener(EVENT, paintChrome);
    if (typeof I18n !== "undefined" && I18n.onChange) {
      I18n.onChange(() => {
        paintChrome();
        fillSwitchList();
      });
    }
  }

  return {
    KEY,
    EVENT,
    get,
    set,
    clear,
    require,
    initials,
    demoName,
    roleLabel,
    bindChrome,
    paintChrome,
  };
})();
