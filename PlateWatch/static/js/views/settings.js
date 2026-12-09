// Settings drawer: which agents run, the Excel workbook, the desk link, and the reading rules.

import { closeLayer, copyText, fmt, h, icon, openDrawer, selectEl, SITES, toast } from "../ui.js";

function saved(text = "Saved") {
  toast(h("span", { class: "toast__text" }, h("b", null, text)), { force: true, ms: 1800 });
}

function miniSwitch(on, label, onChange) {
  const b = h("button", { class: "mini-switch", type: "button", role: "switch", "aria-checked": String(!!on), "aria-label": label });
  b.addEventListener("click", () => {
    const next = b.getAttribute("aria-checked") !== "true";
    b.setAttribute("aria-checked", String(next));
    onChange(next);
  });
  return b;
}

// one setting: title (+ a short line under it) on the left, its control on the right
function srow(title, sub, control) {
  return h("div", { class: "srow" }, h("div", { class: "srow__text" }, h("b", null, title), sub ? h("span", null, sub) : null), control);
}

function disclosure(title, ...body) {
  return h("details", { class: "disclosure" }, h("summary", null, icon("chevronDown", 16), title), h("div", { class: "disclosure__body" }, body));
}

function copyLine(label, url) {
  const btn = h("button", { class: "btn btn--sm icon-btn--sm", type: "button", "aria-label": `Copy the ${label} link`, title: "Copy" }, icon("copy", 15));
  btn.addEventListener("click", async () => {
    await copyText(url);
    btn.replaceChildren(icon("check", 15));
    setTimeout(() => btn.replaceChildren(icon("copy", 15)), 1600);
  });
  return h("div", { class: "field" }, h("span", { class: "label" }, label),
    h("div", { class: "codeline" }, h("input", { type: "text", readonly: true, value: url, "aria-label": `${label} live link` }), btn));
}

export async function open(ctx, focus) {
  const { api, store } = ctx;
  let cfg;
  try {
    cfg = await api.settings();
  } catch {
    toast(h("span", { class: "toast__text" }, h("b", null, "Settings didn't load"), h("span", null, "PlateWatch may be restarting. Try again in a moment.")), { force: true });
    return;
  }
  const save = async (patch, msg) => {
    try {
      cfg = await api.saveSettings(patch);
      saved(msg);
      ctx.refreshSummary();
      return true;
    } catch (err) {
      toast(h("span", { class: "toast__text" }, h("b", null, "Not saved"), h("span", null, err.message)), { force: true });
      return false;
    }
  };

  // ----- agents -----
  const agentList = h("div", { class: "stack" });
  const agentSub = (a) => (a.enabled ? `New listings every ${a.quick_minutes} min · full sweep every ${a.sweep_hours} h` : "Off · not reading this website");
  function paintAgents() {
    agentList.replaceChildren(...Object.entries(SITES).map(([site, info]) => {
      const a = cfg.agents[site];
      return srow(info.label, agentSub(a), miniSwitch(a.enabled, `${info.label} on or off`, async (on) => {
        if (await save({ agents: { [site]: { enabled: on } } }, on ? `${info.label} on` : `${info.label} off`)) paintAgents();
      }));
    }));
  }
  paintAgents();
  const pick = (site, key, options, suffix) => {
    const label = `${SITES[site].label}: ${{ quick_minutes: "check new listings every", sweep_hours: "full sweep every", delay_seconds: "pause between pages" }[key]}`;
    const wrap = selectEl(options.map((v) => [v, `${v} ${suffix}`]), cfg.agents[site][key], { "aria-label": label });
    wrap.querySelector("select").addEventListener("change", async (e) => {
      if (await save({ agents: { [site]: { [key]: Number(e.target.value) } } })) paintAgents();
    });
    return wrap;
  };
  const timing = disclosure("Timing",
    h("div", { class: "timing" },
      h("span"), h("span", { class: "timing__head" }, "New listings"), h("span", { class: "timing__head" }, "Full sweep"), h("span", { class: "timing__head" }, "Pause"),
      Object.entries(SITES).map(([site, info]) => [
        h("span", { class: "timing__site", title: info.label }, info.label),
        pick(site, "quick_minutes", [2, 5, 10, 15, 30, 60], "min"),
        pick(site, "sweep_hours", [1, 2, 3, 6, 12, 24], "h"),
        pick(site, "delay_seconds", [3, 4, 5, 8, 10, 15], "s"),
      ])),
    h("small", { class: "hint" }, "Pause is the wait between pages, so no website is rushed."));

  // ----- excel -----
  const every = selectEl([5, 15, 30, 60, 120].map((v) => [v, `Also every ${v} min`]), cfg.excel.every_minutes, { "aria-label": "Regular save, as well as after every change" });
  every.querySelector("select").addEventListener("change", (e) => save({ excel: { every_minutes: Number(e.target.value) } }));
  const pathShown = h("span", { class: "path" }, cfg.excel.resolved_path);
  const pathIn = h("input", { type: "text", value: cfg.excel.path || cfg.excel.resolved_path, "aria-label": "Where to save the workbook", spellcheck: "false" });
  const links = [["All plates", "/live/plates.csv"], ...Object.entries(SITES).map(([k, s]) => [s.label, `/live/${k}.csv`])];
  const excel = h("div", { class: "group" },
    h("h3", null, "Excel"),
    srow("Save automatically", "Within a minute or two of every change", h("div", { class: "row gap-8" }, every,
      miniSwitch(cfg.excel.autosave, "Save automatically", (on) => save({ excel: { autosave: on } }, on ? "Autosave on" : "Autosave off")))),
    h("div", { class: "path-line" },
      h("span", { class: "label" }, "Saved to"), pathShown,
      h("button", { class: "btn btn--sm", type: "button", onclick: () => api.openFolder().catch(() => {}) }, icon("folder", 15), "Show in folder")),
    disclosure("Save somewhere else",
      h("div", { class: "field" }, pathIn,
        h("button", { class: "btn btn--sm", type: "button", style: { alignSelf: "flex-start" }, onclick: async () => {
          if (await save({ excel: { path: pathIn.value.trim() } }, "Location saved")) pathShown.textContent = cfg.excel.resolved_path;
        } }, "Use this location"))),
    disclosure("Live links for Excel",
      h("small", { class: "hint" }, "In Excel: Data → From Web → paste a link. The table then refreshes itself."),
      links.map(([label, path]) => copyLine(label, `${location.origin}${path}`))));

  // ----- desk -----
  const deskBox = h("div", { class: "group", id: "desk-settings" });
  async function paintDesk() {
    const st = await api.desk().catch(() => null);
    deskBox.replaceChildren(h("h3", null, "Plates desk"));
    if (!st) { deskBox.append(h("div", { class: "note note--bad" }, "Could not reach PlateWatch's own server.")); return; }
    store.desk = { ...store.desk, ...st };
    const urlIn = h("input", { type: "url", value: st.url, "aria-label": "Desk address", spellcheck: "false" });
    const stateNote = st.state === "ready"
      ? h("div", { class: "note note--ok" }, st.user ? `Connected as ${st.user}. ` : "Connected. ", `Estimates ready for ${fmt.n(st.coverage.estimated)} of ${fmt.n(st.coverage.plates)} plates.`)
      : st.state === "offline" ? h("div", { class: "note note--warn" }, "The desk isn't running at this address. Start it, then come back.")
      : st.state === "signed_out" ? h("div", { class: "note" }, "Sign in with your desk account. PlateWatch keeps the session only, never the password.")
      : h("div", { class: "note" }, "Checking the desk…");
    deskBox.append(
      srow("Show desk estimates", "Adds the desk's estimate next to asking prices", miniSwitch(st.show, "Show desk estimates", async (on) => {
        await api.deskShow(on).catch(() => {});
        store.desk = { ...store.desk, show: on };
        store.emit("desk", store.desk);
        store.emit("deskchange", store.desk);
        paintDesk();
      })),
      stateNote);
    if (st.state === "signed_out") {
      const email = h("input", { type: "email", value: st.email || "", autocomplete: "username", "aria-label": "Desk email" });
      const pass = h("input", { type: "password", autocomplete: "current-password", "aria-label": "Desk password" });
      const msg = h("div");
      const submit = h("button", { class: "btn btn--primary", type: "submit", style: { alignSelf: "flex-start" } }, "Sign in");
      deskBox.append(h("form", { class: "stack gap-10", onsubmit: async (e) => {
        e.preventDefault();
        msg.replaceChildren();
        submit.disabled = true;
        try {
          await api.deskLogin(email.value.trim(), pass.value);
          pass.value = "";
          saved("Connected to the desk");
          store.emit("deskchange", store.desk);
          paintDesk();
        } catch (err) {
          msg.replaceChildren(h("div", { class: "note note--bad" }, err.message));
        } finally {
          submit.disabled = false;
        }
      } },
        h("div", { class: "field" }, h("label", null, "Email"), email),
        h("div", { class: "field" }, h("label", null, "Password"), pass),
        msg,
        submit));
    } else if (st.state === "ready" && st.auth_on) {
      deskBox.append(h("button", { class: "btn btn--sm btn--danger", type: "button", style: { alignSelf: "flex-start" }, onclick: async () => { await api.deskLogout().catch(() => {}); paintDesk(); } }, "Sign out of the desk"));
    }
    const address = disclosure("Desk address",
      h("div", { class: "field" }, urlIn,
        h("button", { class: "btn btn--sm", type: "button", style: { alignSelf: "flex-start" }, onclick: async () => { if (await save({ desk: { url: urlIn.value.trim() } }, "Address saved")) paintDesk(); } }, "Check this address")));
    address.open = st.state === "offline";
    deskBox.append(address);
  }

  const rules = ["Abu Dhabi plates only, every listing checked", "Seller names and phone numbers are never saved", "Follows each website's robots.txt and pauses between pages", "Stops at any bot check"];
  const body = [
    h("div", { class: "group" }, h("h3", null, "Agents"), agentList, timing),
    excel,
    deskBox,
    h("div", { class: "group" }, h("h3", null, "How PlateWatch reads"),
      h("ul", { class: "rules" }, rules.map((t) => h("li", null, icon("check", 15), t))),
      h("small", { class: "hint" }, `Data folder: ${cfg.data_dir}`)),
  ];
  const panel = openDrawer("Settings", body);
  await paintDesk();
  if (focus === "desk") {
    panel.querySelector("#desk-settings")?.scrollIntoView({ block: "start" });
    panel.querySelector("#desk-settings input[type=email]")?.focus();
  }
  return closeLayer;
}
