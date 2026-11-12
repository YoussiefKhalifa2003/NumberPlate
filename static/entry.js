const Entry = (() => {
  const THEME_KEY = "plate-market-theme";

  function t(k, v) {
    return typeof I18n !== "undefined" ? I18n.t(k, v) : k;
  }

  function plateFace(n, cat, kind) {
    const k = kind || "private";
    return `<div class="plate skin-${k} mini" aria-hidden="true">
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
          <span class="plate-cat">${cat || ""}</span>
        </div>
        <span class="plate-digits">${n}</span>
        <div class="plate-foot">
          <span class="plate-uae-en">U.A.E</span>
          <span class="plate-uae-ar">الامارات</span>
        </div>
      </div>
    </div>`;
  }

  function applyTheme() {
    let night = false;
    try {
      night = localStorage.getItem(THEME_KEY) === "night";
    } catch (e) {
      night = false;
    }
    document.documentElement.classList.toggle("market-night", night);
    document.body.classList.toggle("market-night", night);
    document.querySelectorAll(".theme-seg").forEach((btn) => {
      btn.classList.toggle("is-on", btn.getAttribute("data-theme") === (night ? "night" : "paper"));
    });
  }

  function bindChrome() {
    if (typeof I18n !== "undefined") I18n.init();
    if (typeof Marks !== "undefined") Marks.paint();
    applyTheme();
    document.querySelectorAll("[data-set-lang]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (typeof I18n === "undefined") return;
        if (btn.getAttribute("data-set-lang") === I18n.get()) return;
        I18n.set(btn.getAttribute("data-set-lang"));
      });
    });
    document.querySelectorAll(".theme-seg").forEach((btn) => {
      btn.addEventListener("click", () => {
        try {
          localStorage.setItem(THEME_KEY, btn.getAttribute("data-theme") === "night" ? "night" : "paper");
        } catch (e) {
          /* ignore */
        }
        applyTheme();
      });
    });
  }

  function paintFan(id) {
    const el = document.getElementById(id);
    if (!el) return;
    el.innerHTML = [
      ["1", "5"],
      ["77", "7"],
      ["1221", "4"],
    ]
      .map(
        ([n, cat]) =>
          `<div class="fan-slot"><div class="fan-bob">${plateFace(n, cat)}</div></div>`
      )
      .join("");
  }

  function bez(pts, t) {
    const u = 1 - t;
    const [a, b, c, d] = pts;
    return [
      u * u * u * a[0] + 3 * u * u * t * b[0] + 3 * u * t * t * c[0] + t * t * t * d[0],
      u * u * u * a[1] + 3 * u * u * t * b[1] + 3 * u * t * t * c[1] + t * t * t * d[1],
    ];
  }

  function auroraPaths() {
    return [
      { c: "#e8c97a", w: 2.3, s: 0.3, n: 3, p: [[-0.14, 0.74], [0.16, 0.56], [0.5, 0.82], [1.08, 0.62]] },
      { c: "#f3e0a8", w: 1.5, s: 0.36, n: 3, p: [[-0.1, 0.84], [0.2, 0.68], [0.54, 0.92], [1.1, 0.74]] },
      { c: "#5ee0c4", w: 1.7, s: 0.24, n: 2, p: [[-0.12, 0.64], [0.26, 0.48], [0.6, 0.7], [1.12, 0.54]] },
      { c: "#e8c97a", w: 1.45, s: 0.22, n: 2, p: [[1.12, 0.28], [0.72, 0.18], [0.36, 0.36], [-0.1, 0.24]] },
      { c: "#7dcea0", w: 1.4, s: 0.32, n: 2, p: [[1.14, 0.8], [0.68, 0.64], [0.3, 0.86], [-0.12, 0.72]] },
    ];
  }

  function startAurora(host) {
    const canvas = document.createElement("canvas");
    canvas.className = "au-canvas";
    host.appendChild(canvas);
    const fibers = auroraPaths();
    const state = { ctx: null, w: 0, h: 0, t0: 0, raf: 0 };

    function fit() {
      const rect = host.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = Math.max(1, Math.round(rect.width));
      const h = Math.max(1, Math.round(rect.height));
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      const ctx = canvas.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      state.ctx = ctx;
      state.w = w;
      state.h = h;
    }

    function drawFiber(fiber, now) {
      const { ctx, w, h } = state;
      ctx.save();
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.globalAlpha = 0.28;
      ctx.strokeStyle = fiber.c;
      ctx.lineWidth = fiber.w * 0.85;
      ctx.beginPath();
      for (let i = 0; i <= 40; i++) {
        const [x, y] = bez(fiber.p, i / 40);
        if (i === 0) ctx.moveTo(x * w, y * h);
        else ctx.lineTo(x * w, y * h);
      }
      ctx.stroke();
      ctx.globalAlpha = 1;
      for (let n = 0; n < fiber.n; n++) {
        const t = (now * fiber.s + n / fiber.n) % 1;
        const tail = 0.2;
        const segs = 20;
        for (let i = 0; i < segs; i++) {
          const t0 = t - tail * (1 - i / segs);
          const t1 = t - tail * (1 - (i + 1) / segs);
          if (t1 < 0) continue;
          const a = bez(fiber.p, Math.max(0, t0));
          const b = bez(fiber.p, Math.min(1, t1));
          ctx.beginPath();
          ctx.moveTo(a[0] * w, a[1] * h);
          ctx.lineTo(b[0] * w, b[1] * h);
          ctx.globalAlpha = 0.2 + 0.8 * (i / segs);
          ctx.strokeStyle = fiber.c;
          ctx.lineWidth = fiber.w * (0.45 + 0.7 * (i / segs));
          ctx.stroke();
        }
        const head = bez(fiber.p, t);
        ctx.globalAlpha = 0.95;
        ctx.fillStyle = "#fff6d0";
        ctx.shadowColor = fiber.c;
        ctx.shadowBlur = 18;
        ctx.beginPath();
        ctx.arc(head[0] * w, head[1] * h, Math.max(1.6, fiber.w * 1.15), 0, Math.PI * 2);
        ctx.fill();
        ctx.shadowBlur = 0;
      }
      ctx.restore();
    }

    function frame(ts) {
      if (!state.t0) state.t0 = ts;
      const now = (ts - state.t0) / 1000;
      const { ctx, w, h } = state;
      if (ctx && !document.hidden) {
        ctx.clearRect(0, 0, w, h);
        ctx.globalCompositeOperation = "lighter";
        fibers.forEach((fiber) => drawFiber(fiber, now));
        ctx.globalCompositeOperation = "source-over";
      }
      state.raf = window.requestAnimationFrame(frame);
    }

    fit();
    if (typeof ResizeObserver !== "undefined") {
      new ResizeObserver(fit).observe(host);
    } else {
      window.addEventListener("resize", fit);
    }
    state.raf = window.requestAnimationFrame(frame);
  }

  function paintAurora() {
    if (!document.body.classList.contains("is-signin")) return;
    document.querySelectorAll(".entry-aurora").forEach((el) => {
      if (el.dataset.au === "1") return;
      el.dataset.au = "1";
      startAurora(el);
    });
  }

  function openSignup() {
    location.href = "/signin#create";
  }

  function countUp(el, target, suffix) {
    const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const done = () => (el.textContent = target.toLocaleString("en-AE") + (suffix || ""));
    if (reduce || !target) {
      done();
      return;
    }
    const t0 = performance.now();
    const dur = 1400;
    const step = (now) => {
      const p = Math.min(1, (now - t0) / dur);
      const eased = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(target * eased).toLocaleString("en-AE") + (suffix || "");
      if (p < 1) window.requestAnimationFrame(step);
      else done();
    };
    window.requestAnimationFrame(step);
  }

  async function paintStats() {
    const box = document.getElementById("land-stats");
    if (!box) return;
    let meta;
    try {
      meta = await fetch("/api/meta").then((r) => r.json());
    } catch (e) {
      return;
    }
    const y0 = Number(String(meta.date_min || "").slice(0, 4));
    const y1 = Number(String(meta.date_max || "").slice(0, 4));
    const values = {
      sales: Number(meta.n_sales) || 0,
      unsold: Number(meta.n_unsold) || 0,
      cats: (meta.categories || []).length,
      years: y0 && y1 ? y1 - y0 + 1 : 0,
    };
    const range = document.getElementById("land-range");
    if (range && meta.date_min && meta.date_max) range.textContent = `${meta.date_min} → ${meta.date_max}`;
    const run = () =>
      box.querySelectorAll("[data-stat]").forEach((el) => countUp(el, values[el.getAttribute("data-stat")] || 0));
    if (typeof IntersectionObserver === "undefined") {
      run();
      return;
    }
    const io = new IntersectionObserver((entries) => {
      if (!entries.some((e) => e.isIntersecting)) return;
      io.disconnect();
      run();
    }, { threshold: 0.3 });
    io.observe(box);
  }

  function bindReveal() {
    const items = document.querySelectorAll("[data-reveal]");
    if (typeof IntersectionObserver === "undefined") {
      items.forEach((el) => el.classList.add("is-in"));
      return;
    }
    const io = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("is-in");
        io.unobserve(entry.target);
      });
    }, { threshold: 0.12, rootMargin: "0px 0px -40px 0px" });
    items.forEach((el) => io.observe(el));
  }

  function bindLanding() {
    const demo = document.getElementById("land-demo");
    const sign = document.getElementById("land-signin");
    if (demo) demo.addEventListener("click", openSignup);
    if (sign) sign.addEventListener("click", () => (location.href = "/signin"));
    document.querySelectorAll("[data-go]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (btn.getAttribute("data-go") === "signup") openSignup();
        else location.href = "/signin";
      });
    });
    paintFan("land-fan");
    paintStats();
    bindReveal();
    const hero = document.querySelector(".land-hero");
    const fan = document.getElementById("land-fan");
    if (hero && fan && window.matchMedia && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      hero.addEventListener("pointermove", (e) => {
        const r = hero.getBoundingClientRect();
        const x = (e.clientX - r.left) / r.width;
        const y = (e.clientY - r.top) / r.height;
        hero.style.setProperty("--mx", `${Math.round(x * 100)}%`);
        hero.style.setProperty("--my", `${Math.round(y * 100)}%`);
        fan.style.setProperty("--tx", `${((x - 0.5) * 14).toFixed(1)}deg`);
        fan.style.setProperty("--ty", `${((0.5 - y) * 10).toFixed(1)}deg`);
      });
      hero.addEventListener("pointerleave", () => {
        fan.style.setProperty("--tx", "0deg");
        fan.style.setProperty("--ty", "0deg");
      });
    }
  }

  // ------------------------------------------------------------------ sign in, sign up, reset

  const auth = {
    view: "signin",
    email: "",
    mail: "outbox",
    hasUsers: true,
    next: "/app",
    cooldown: 0,
    timer: 0,
  };
  const VIEWS = ["signin", "signup", "forgot", "reset"];
  const HASH = { signup: "#create", forgot: "#forgot" };
  const FIELD_OF = {
    bad_email: "email",
    email_taken: "email",
    weak_password: "password",
    bad_name: "name",
    mismatch: "confirm",
    code_invalid: "code",
    code_expired: "code",
    code_format: "code",
  };

  function safeNext(raw) {
    const s = String(raw || "");
    if (!s.startsWith("/") || s.startsWith("//") || s.startsWith("/signin")) return "/app";
    return s;
  }

  function card() {
    return document.querySelector(".auth-card");
  }

  function inp(f, name) {
    return f.elements.namedItem(name);
  }

  function form(name) {
    return document.querySelector(`[data-form="${name}"]`);
  }

  function setFieldErr(f, field, msg) {
    const box = f.querySelector(`[data-field="${field}"]`);
    if (!box) return false;
    box.classList.toggle("is-bad", Boolean(msg));
    const em = box.querySelector(".field-err");
    if (em) em.textContent = msg || "";
    return true;
  }

  function clearErrs(f) {
    f.querySelectorAll("[data-field]").forEach((box) => setFieldErr(f, box.getAttribute("data-field"), ""));
    alertBox(f, "");
  }

  function alertBox(f, msg, kind) {
    const el = f.querySelector(".auth-alert");
    if (!el) return;
    el.hidden = !msg;
    el.textContent = msg || "";
    el.classList.toggle("is-good", kind === "good");
  }

  function showError(f, code) {
    const msg = Session.authError(code);
    const field = FIELD_OF[code];
    if (!field || !setFieldErr(f, field, msg)) alertBox(f, msg);
    const bad = f.querySelector(".is-bad input");
    if (bad) bad.focus();
  }

  function busy(f, on) {
    const btn = f.querySelector(".auth-submit");
    if (!btn) return;
    btn.disabled = on;
    btn.classList.toggle("is-busy", on);
  }

  async function post(path, body) {
    let res;
    try {
      res = await fetch(path, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
    } catch (e) {
      const err = new Error("network");
      err.code = "network";
      throw err;
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error("auth");
      err.code = typeof data.detail === "string" ? data.detail : "generic";
      throw err;
    }
    return data;
  }

  function enterDesk(user) {
    Session.set(user);
    const c = card();
    if (c) c.classList.add("is-done");
    window.setTimeout(() => location.replace(auth.next), 380);
  }

  function showView(name, opts) {
    const o = opts || {};
    auth.view = VIEWS.includes(name) ? name : "signin";
    const c = card();
    if (c) c.setAttribute("data-view", auth.view);
    VIEWS.forEach((v) => {
      const f = form(v);
      if (f) f.hidden = v !== auth.view;
    });
    document.querySelectorAll(".auth-tab").forEach((tab) => {
      const on = tab.getAttribute("data-go-view") === auth.view;
      tab.classList.toggle("is-on", on);
      tab.setAttribute("aria-selected", on ? "true" : "false");
    });
    const tabs = document.querySelector(".auth-tabs");
    if (tabs) tabs.hidden = auth.view === "forgot" || auth.view === "reset";
    const f = form(auth.view);
    if (f && !o.keepErrors) clearErrs(f);
    if (!o.keepHash) {
      const hash = HASH[auth.view] || "";
      history.replaceState(null, "", location.pathname + location.search + hash);
    }
    if (auth.view === "forgot" && auth.email) {
      const em = form("forgot").querySelector('input[name="email"]');
      if (em && !em.value) em.value = auth.email;
    }
    if (auth.view === "reset") paintResetLede();
    if (f && !o.noFocus) {
      const first = [...f.querySelectorAll("input")].find((i) => !i.value && i.type !== "checkbox") || f.querySelector("input");
      if (first) window.setTimeout(() => first.focus(), 30);
    }
  }

  function paintResetLede() {
    const el = document.getElementById("reset-lede");
    if (el) el.textContent = t("auth_reset_lede", { email: auth.email || "" });
  }

  function paintMeters() {
    document.querySelectorAll("[data-pw-slot]").forEach((slot) => {
      const key = slot.getAttribute("data-pw-slot");
      slot.innerHTML = Session.pwMeterHtml(key);
      const f = slot.closest("form");
      const pw = f && f.querySelector('input[name="password"]');
      Session.paintMeter(f, key, pw ? pw.value : "");
    });
  }

  function paintEyes() {
    document.querySelectorAll("[data-eye]").forEach((btn) => {
      const input = btn.parentElement.querySelector("input");
      btn.textContent = t(input && input.type === "text" ? "auth_hide" : "auth_show");
    });
  }

  function paintMailNote() {
    document.querySelectorAll("[data-mail-note]").forEach((el) => (el.hidden = auth.mail !== "outbox"));
    const first = document.getElementById("auth-first");
    if (first) first.hidden = auth.hasUsers;
  }

  function paintResend() {
    const btn = document.getElementById("auth-resend");
    if (!btn) return;
    btn.disabled = auth.cooldown > 0;
    btn.textContent = auth.cooldown > 0 ? t("auth_resend_wait", { s: auth.cooldown }) : t("auth_resend");
  }

  function startCooldown() {
    auth.cooldown = 60;
    window.clearInterval(auth.timer);
    paintResend();
    auth.timer = window.setInterval(() => {
      auth.cooldown -= 1;
      if (auth.cooldown <= 0) {
        auth.cooldown = 0;
        window.clearInterval(auth.timer);
      }
      paintResend();
    }, 1000);
  }

  function codeBoxes() {
    return [...document.querySelectorAll("[data-code]")];
  }

  function codeValue() {
    return codeBoxes()
      .map((i) => i.value)
      .join("");
  }

  function fillCode(from, digits) {
    const boxes = codeBoxes();
    let i = from;
    for (const ch of digits) {
      if (i >= boxes.length) break;
      boxes[i].value = ch;
      i += 1;
    }
    (boxes[Math.min(i, boxes.length - 1)] || boxes[0]).focus();
  }

  function bindCode() {
    const boxes = codeBoxes();
    boxes.forEach((box, idx) => {
      box.addEventListener("input", () => {
        const digits = box.value.replace(/\D/g, "");
        box.value = "";
        if (digits) fillCode(idx, digits);
        const f = form("reset");
        if (f) setFieldErr(f, "code", "");
      });
      box.addEventListener("keydown", (e) => {
        if (e.key === "Backspace" && !box.value && idx > 0) {
          boxes[idx - 1].value = "";
          boxes[idx - 1].focus();
          e.preventDefault();
        } else if (e.key === "ArrowLeft" && idx > 0) {
          boxes[idx - 1].focus();
        } else if (e.key === "ArrowRight" && idx < boxes.length - 1) {
          boxes[idx + 1].focus();
        }
      });
      box.addEventListener("paste", (e) => {
        const text = (e.clipboardData || window.clipboardData).getData("text") || "";
        const digits = text.replace(/\D/g, "").slice(0, 6);
        if (!digits) return;
        e.preventDefault();
        boxes.forEach((b) => (b.value = ""));
        fillCode(0, digits);
      });
      box.addEventListener("focus", () => box.select());
    });
  }

  function validEmail(v) {
    return /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(String(v || "").trim());
  }

  function checkNewPassword(f) {
    const pw = f.querySelector('input[name="password"]').value;
    const confirm = f.querySelector('input[name="confirm"]').value;
    let ok = true;
    if (!Session.pwCheck(pw).ok) {
      setFieldErr(f, "password", Session.authError("weak_password"));
      ok = false;
    }
    if (pw !== confirm) {
      setFieldErr(f, "confirm", Session.authError("mismatch"));
      ok = false;
    }
    return ok ? pw : null;
  }

  async function onSignin(f) {
    clearErrs(f);
    const email = inp(f, "email").value.trim();
    const password = inp(f, "password").value;
    let ok = true;
    if (!validEmail(email)) ok = setFieldErr(f, "email", Session.authError("bad_email")) && false;
    if (!password) ok = setFieldErr(f, "password", Session.authError("need_password")) && false;
    if (!ok) return showFirstBad(f);
    busy(f, true);
    try {
      const data = await post("/api/auth/login", { email, password, remember: inp(f, "remember").checked });
      enterDesk(data.user);
    } catch (e) {
      busy(f, false);
      showError(f, e.code);
      if (e.code === "bad_credentials") {
        inp(f, "password").value = "";
        inp(f, "password").focus();
      }
    }
  }

  async function onSignup(f) {
    clearErrs(f);
    const name = inp(f, "name").value.trim();
    const org = inp(f, "org").value.trim();
    const email = inp(f, "email").value.trim();
    let ok = true;
    if (name.length < 2) ok = setFieldErr(f, "name", Session.authError("bad_name")) && false;
    if (!validEmail(email)) ok = setFieldErr(f, "email", Session.authError("bad_email")) && false;
    const password = checkNewPassword(f);
    if (!ok || !password) return showFirstBad(f);
    busy(f, true);
    try {
      const data = await post("/api/auth/signup", { name, org, email, password });
      enterDesk(data.user);
    } catch (e) {
      busy(f, false);
      showError(f, e.code);
    }
  }

  async function sendCode(email) {
    const data = await post("/api/auth/forgot", { email, lang: typeof I18n !== "undefined" ? I18n.get() : "en" });
    if (data && data.mail) auth.mail = data.mail;
    paintMailNote();
    startCooldown();
  }

  async function onForgot(f) {
    clearErrs(f);
    const email = inp(f, "email").value.trim();
    if (!validEmail(email)) {
      setFieldErr(f, "email", Session.authError("bad_email"));
      return showFirstBad(f);
    }
    busy(f, true);
    try {
      await sendCode(email);
      auth.email = email;
      codeBoxes().forEach((b) => (b.value = ""));
      busy(f, false);
      showView("reset");
    } catch (e) {
      busy(f, false);
      showError(f, e.code);
    }
  }

  async function onReset(f) {
    clearErrs(f);
    const code = codeValue();
    let ok = true;
    if (!/^\d{6}$/.test(code)) ok = setFieldErr(f, "code", Session.authError("code_format")) && false;
    const password = checkNewPassword(f);
    if (!ok || !password) return showFirstBad(f);
    busy(f, true);
    try {
      const data = await post("/api/auth/reset", { email: auth.email, code, password });
      alertBox(f, t("auth_reset_done"), "good");
      enterDesk(data.user);
    } catch (e) {
      busy(f, false);
      showError(f, e.code);
      if (e.code === "code_invalid" || e.code === "code_expired") {
        codeBoxes().forEach((b) => (b.value = ""));
        const first = codeBoxes()[0];
        if (first) first.focus();
      }
    }
  }

  function showFirstBad(f) {
    const bad = f.querySelector(".is-bad input");
    if (bad) bad.focus();
  }

  async function loadStatus() {
    try {
      const res = await fetch("/api/auth/status", { credentials: "same-origin" });
      const data = await res.json();
      auth.mail = data.mail || "outbox";
      auth.hasUsers = Boolean(data.has_users);
    } catch (e) {
      /* keep defaults */
    }
    paintMailNote();
    if (!auth.hasUsers && auth.view === "signin" && !location.hash) showView("signup");
  }

  function bindSignin() {
    paintFan("in-fan");
    const params = new URLSearchParams(location.search);
    auth.next = safeNext(params.get("next"));
    if (params.get("expired")) {
      const banner = document.getElementById("auth-banner");
      if (banner) {
        banner.hidden = false;
        banner.setAttribute("data-i18n", "auth_expired");
        banner.textContent = t("auth_expired");
      }
    }
    paintMeters();
    paintEyes();
    bindCode();

    document.addEventListener("click", (e) => {
      const go = e.target.closest("[data-go-view]");
      if (go) {
        e.preventDefault();
        if (go.getAttribute("data-go-view") === "forgot") {
          const em = inp(form("signin"), "email").value.trim();
          if (em) auth.email = em;
        }
        showView(go.getAttribute("data-go-view"));
        return;
      }
      const eye = e.target.closest("[data-eye]");
      if (eye) {
        const input = eye.parentElement.querySelector("input");
        if (input) input.type = input.type === "password" ? "text" : "password";
        paintEyes();
        if (input) input.focus();
      }
    });

    document.getElementById("auth-resend").addEventListener("click", async () => {
      if (auth.cooldown > 0 || !auth.email) return;
      const f = form("reset");
      try {
        await sendCode(auth.email);
        alertBox(f, t("auth_resent"), "good");
      } catch (e) {
        showError(f, e.code);
      }
    });

    document.querySelectorAll("[data-form]").forEach((f) => {
      f.addEventListener("submit", (e) => {
        e.preventDefault();
        const kind = f.getAttribute("data-form");
        if (kind === "signin") onSignin(f);
        else if (kind === "signup") onSignup(f);
        else if (kind === "forgot") onForgot(f);
        else if (kind === "reset") onReset(f);
      });
      f.addEventListener("input", (e) => {
        const box = e.target.closest("[data-field]");
        if (box && box.classList.contains("is-bad")) setFieldErr(f, box.getAttribute("data-field"), "");
        if (e.target.name === "password") {
          const slot = f.querySelector("[data-pw-slot]");
          if (slot) Session.paintMeter(f, slot.getAttribute("data-pw-slot"), e.target.value);
        }
      });
    });

    if (typeof I18n !== "undefined" && I18n.onChange) {
      I18n.onChange(() => {
        paintMeters();
        paintEyes();
        paintResend();
        if (auth.view === "reset") paintResetLede();
      });
    }

    const start = location.hash === "#create" ? "signup" : location.hash === "#forgot" ? "forgot" : "signin";
    showView(start, { keepHash: true, noFocus: false });
    loadStatus();
  }

  function boot() {
    bindChrome();
    paintAurora();
    if (document.body.classList.contains("is-landing")) bindLanding();
    if (document.body.classList.contains("is-signin")) bindSignin();
  }

  return { boot, plateFace };
})();

Entry.boot();
