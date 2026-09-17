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

  function goApp(sess) {
    Session.set(sess);
    location.href = "/app";
  }

  function showUae(step) {
    document.querySelectorAll(".uae-step").forEach((el) => {
      el.hidden = el.getAttribute("data-uae-step") !== String(step);
    });
  }

  function bindLanding() {
    const demo = document.getElementById("land-demo");
    const sign = document.getElementById("land-signin");
    if (demo) {
      demo.addEventListener("click", () => {
        goApp({ name: Session.demoName("company"), role: "company", method: "demo" });
      });
    }
    if (sign) sign.addEventListener("click", () => (location.href = "/signin"));
    paintFan("land-fan");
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
    if (document.body.classList.contains("is-landing")) bindLanding();
    if (document.body.classList.contains("is-signin")) bindSignin();
  }

  return { boot, plateFace };
})();

Entry.boot();
