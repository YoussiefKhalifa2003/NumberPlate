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

  function goApp(sess) {
    Session.set(sess);
    location.href = "/app";
  }

  function showUae(step) {
    document.querySelectorAll(".uae-step").forEach((el) => {
      el.hidden = el.getAttribute("data-uae-step") !== String(step);
    });
  }

  function openDemo() {
    goApp({ name: Session.demoName("company"), role: "company", method: "demo" });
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
    if (demo) demo.addEventListener("click", openDemo);
    if (sign) sign.addEventListener("click", () => (location.href = "/signin"));
    document.querySelectorAll("[data-go]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (btn.getAttribute("data-go") === "demo") openDemo();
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

  async function fillSeats() {
    const sel = document.getElementById("in-seat");
    if (!sel) return;
    let ids = ["reviewer-1", "reviewer-2", "reviewer-3"];
    let names = [];
    try {
      const data = await fetch("/api/mulkiya/meta").then((r) => r.json());
      if (Array.isArray(data.reviewer_ids) && data.reviewer_ids.length) ids = data.reviewer_ids;
      names = (data.settings && data.settings.reviewer_names) || [];
    } catch (e) {
      /* keep */
    }
    sel.innerHTML = ids
      .map((id, i) => `<option value="${id}">${names[i] || t("own_role_reviewer", { n: i + 1 })}</option>`)
      .join("");
  }

  function bindSignin() {
    paintFan("in-fan");
    fillSeats();
    document.querySelectorAll("[data-demo-role]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        if (e.target.closest("select")) return;
        let role = btn.getAttribute("data-demo-role");
        if (role === "reviewer") {
          const sel = document.getElementById("in-seat");
          role = sel && sel.value ? sel.value : "reviewer-1";
        }
        goApp({ name: Session.demoName(role), role, method: "demo" });
      });
    });
    const seat = document.getElementById("in-seat");
    if (seat) seat.addEventListener("click", (e) => e.stopPropagation());
    const uae = document.getElementById("in-uae");
    const overlay = document.getElementById("uae-overlay");
    if (uae && overlay) {
      uae.addEventListener("click", () => {
        overlay.hidden = false;
        showUae(1);
        window.setTimeout(() => showUae(2), 900);
      });
    }
    const ok = document.getElementById("uae-ok");
    const cancel = document.getElementById("uae-cancel");
    if (ok) {
      ok.addEventListener("click", () => {
        showUae(3);
        Session.set({ name: "Yousef Khalifa", role: "company", method: "uaepass" });
        window.setTimeout(() => (location.href = "/app"), 700);
      });
    }
    if (cancel) {
      cancel.addEventListener("click", () => {
        overlay.hidden = true;
        showUae(1);
      });
    }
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
