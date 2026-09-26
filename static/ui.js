const DeskUi = (() => {
  function t(key) {
    return typeof I18n !== "undefined" ? I18n.t(key) : key;
  }

  function esc(s) {
    return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function paintCrumb() {
    const crumb = document.getElementById("app-crumb");
    if (!crumb) return;
    const on = document.querySelector(".app-nav .tab.is-on");
    const bits = [t("brand")];
    const group = on && on.closest(".nav-group");
    if (group) {
      const label = group.querySelector(".nav-parent [data-i18n]");
      if (label) bits.push(label.textContent.trim());
    } else if (on) {
      let prev = on.previousElementSibling;
      while (prev && !prev.classList.contains("nav-label")) prev = prev.previousElementSibling;
      if (prev) bits.push(prev.textContent.trim());
    }
    crumb.innerHTML = bits.map((b) => `<span>${esc(b)}</span>`).join("");
  }

  function bindScroll() {
    const top = document.querySelector(".app-top");
    if (!top) return;
    let queued = false;
    const paint = () => {
      queued = false;
      top.classList.toggle("is-scrolled", window.scrollY > 4);
    };
    window.addEventListener(
      "scroll",
      () => {
        if (queued) return;
        queued = true;
        window.requestAnimationFrame(paint);
      },
      { passive: true }
    );
    paint();
  }

  function bindTabs() {
    const nav = document.querySelector(".app-nav");
    if (!nav) return;
    new MutationObserver(paintCrumb).observe(nav, { subtree: true, attributes: true, attributeFilter: ["class"] });
    paintCrumb();
  }

  function boot() {
    bindScroll();
    bindTabs();
    if (typeof I18n !== "undefined" && I18n.onChange) I18n.onChange(() => window.setTimeout(paintCrumb, 0));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  return { paintCrumb };
})();
