const Marks = (() => {
  const I = {
    price:
      '<path d="M4 19V6"/><path d="M4 19h16"/><path d="M8 14l3.2-4 2.6 2.4L19 7"/>',
    plan:
      '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M8 3v4M16 3v4M4 10h16"/>',
    own:
      '<circle cx="8.5" cy="8" r="2.3"/><circle cx="15.5" cy="8" r="2.3"/><circle cx="12" cy="16.2" r="2.3"/><path d="M10.4 9.7l1.2 4.6M13.6 9.7l-1.2 4.6"/>',
    market:
      '<path d="M5 19V11M10 19V6M15 19v-5M20 19V8"/>',
    sales:
      '<path d="M8 6h12M8 12h12M8 18h12"/><circle cx="4.5" cy="6" r="1.1"/><circle cx="4.5" cy="12" r="1.1"/><circle cx="4.5" cy="18" r="1.1"/>',
    unsold:
      '<path d="M3.6 8.4l8.4-3.8 8.4 3.8v8.4l-8.4 3.8-8.4-3.8z"/><path d="M12 12.2v8.4M3.6 8.4l8.4 3.8 8.4-3.8"/>',
    compare:
      '<rect x="3.5" y="5" width="7.5" height="14" rx="1.4"/><rect x="13" y="5" width="7.5" height="14" rx="1.4"/>',
    marketplace:
      '<path d="M3.8 12.4V5.3a1.5 1.5 0 0 1 1.5-1.5h7.1l7.9 7.9a1.5 1.5 0 0 1 0 2.1l-6.9 6.9a1.5 1.5 0 0 1-2.1 0z"/><circle cx="8.4" cy="8.4" r="1.4"/>',
    strategy:
      '<path d="M5 20V5l8 3.2V20"/><path d="M5 20h14"/><path d="M13 8.2l6-2.2v12.2"/>',
    estimate:
      '<rect x="5" y="3.5" width="14" height="17" rx="2"/><path d="M9 8h6M9 12h6M9 16h3.5"/>',
    company:
      '<path d="M4 20V9l8-5 8 5v11"/><path d="M10 20v-6h4v6"/>',
    reviewer:
      '<path d="M8.5 11.5l2.2 2.2 5.3-6"/><circle cx="12" cy="12" r="9"/>',
    dg: '<path d="M12 3.2l2.1 6.4H21l-5.4 3.9 2.1 6.5L12 16.2l-5.7 3.8 2.1-6.5L3 9.6h6.9z"/>',
    admin:
      '<circle cx="12" cy="12" r="3"/><path d="M12 3.5v2.2M12 18.3v2.2M4.6 6.6l1.6 1.6M17.8 15.8l1.6 1.6M3.5 12h2.2M18.3 12h2.2M4.6 17.4l1.6-1.6M17.8 8.2l1.6-1.6"/>',
    waiting:
      '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    review:
      '<rect x="6" y="3.5" width="12" height="17" rx="2"/><path d="M9 8h6M9 12h6M9 16h4"/>',
    approved:
      '<circle cx="12" cy="12" r="8.5"/><path d="M8.2 12.3l2.4 2.4 5.2-5.4"/>',
    last:
      '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16"/><path d="M8 3v4M16 3v4"/>',
    money:
      '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v9M9.2 9.6c.7-1 2-1.5 3.2-1.2 1.6.4 1.8 2.2.2 2.8-1.6.6-1.8 2.4.1 2.9 1.2.3 2.5-.2 3.2-1.2"/>',
  };

  function svg(name, cls) {
    const inner = I[name] || I.price;
    return `<svg class="${cls || "mark-svg"}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">${inner}</svg>`;
  }

  function tile(name, extra) {
    const more = extra ? ` ${extra}` : "";
    return `<span class="mark mark-${name}${more}" aria-hidden="true">${svg(name)}</span>`;
  }

  function paint(root) {
    const scope = root && root.querySelectorAll ? root : document;
    scope.querySelectorAll("[data-mark]").forEach((el) => {
      if (el.querySelector("svg")) return;
      el.innerHTML = svg(el.getAttribute("data-mark"));
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => paint());
  } else {
    paint();
  }

  return { svg, tile, paint };
})();
