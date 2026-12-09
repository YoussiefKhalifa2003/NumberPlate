// What the Abu Dhabi checks kept out this week, and why.

import { fmt, h, icon, openModal, safeUrl } from "../ui.js";

const HIDDEN_CODES = new Set(["", "?", "@", "_", "-", "x", "none", "null", "undefined"]);

// The plate as the website showed it: "?" where the seller hid the category.
function shownPlate(r) {
  const raw = String(r.code ?? "").trim();
  const code = HIDDEN_CODES.has(raw.toLowerCase()) ? "?" : raw.toUpperCase().slice(0, 3);
  const num = String(r.number ?? "").trim().slice(0, 8) || "?";
  return h("span", { class: "plate plate--xs plate--ghost", role: "img", "aria-label": `Shown as category ${code === "?" ? "hidden" : code}, number ${num}` },
    h("span", { class: "plate__code" }, code),
    h("span", { class: "plate__num" }, num));
}

export async function open(ctx) {
  let reason = "";
  const intro = h("p", { class: "ko-intro" }, "Only Abu Dhabi plates are saved. These listings failed a check in the last 7 days, so they are not in the Sheet or in Excel.");
  const chipsBox = h("div", { class: "ko-chips", role: "group", "aria-label": "Why it was kept out" });
  const list = h("div", { class: "ko-list" });
  const more = h("p", { class: "ko-more", hidden: true });
  openModal("Abu Dhabi only", [intro, chipsBox, list, more]);
  list.append(...Array.from({ length: 6 }, () => h("div", { class: "ko-row ko-row--skel", "aria-hidden": "true" }, h("span", { class: "skel", style: { width: "92px", height: "30px" } }), h("span", { class: "skel", style: { width: "60%", height: "14px" } }))));

  const chip = (value, label, n) => h("button", {
    class: "kchip", type: "button", "aria-pressed": String(reason === value),
    onclick: () => { if (reason !== value) { reason = value; load(); } },
  }, label, h("b", null, fmt.n(n)));

  function rowEl(r) {
    const url = safeUrl(r.url);
    const price = r.price ? fmt.aed(r.price) : null;
    // with one reason picked, the reason is already on the chip: lead with the website instead
    const main = reason ? r.site_label : r.reason_label;
    const sub = reason ? price || "No price shown" : [r.site_label, price].filter(Boolean).join(" · ");
    return h(url ? "a" : "div", { class: "ko-row", href: url, target: url ? "_blank" : null, rel: url ? "noopener noreferrer" : null, title: url ? "Open the listing" : null },
      h("span", { class: "ko-row__plate" }, shownPlate(r)),
      h("span", { class: "ko-row__text" }, h("b", null, main), h("span", null, sub)),
      h("span", { class: "ko-row__when" }, fmt.ago(r.last_ts)),
      url ? h("span", { class: "ko-row__go", "aria-hidden": "true" }, icon("external", 15)) : null);
  }

  async function load() {
    list.classList.add("is-loading");
    let data;
    try {
      data = await ctx.api.keptOut(reason);
    } catch (err) {
      list.classList.remove("is-loading");
      list.replaceChildren(h("div", { class: "note note--bad" }, err.message));
      return;
    }
    list.classList.remove("is-loading");
    if (!data.total) {
      intro.hidden = true;
      chipsBox.hidden = true;
      list.replaceChildren(h("div", { class: "empty" }, h("h2", null, "Nothing kept out"), h("p", null, "Only Abu Dhabi plates are saved, and every listing read this week passed the checks.")));
      return;
    }
    chipsBox.replaceChildren(chip("", "All", data.total), ...data.by_reason.map((b) => chip(b.reason, b.label, b.count)));
    list.replaceChildren(...data.rows.map(rowEl));
    const n = reason ? data.by_reason.find((b) => b.reason === reason)?.count || 0 : data.total;
    more.hidden = data.rows.length >= n;
    more.textContent = `Showing the newest ${fmt.n(data.rows.length)} of ${fmt.n(n)}. Excel has them all on the “Kept out” tab.`;
  }

  await load();
}
