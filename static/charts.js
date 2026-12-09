const Charts = (() => {
  /* Chart colours come from the --viz-* tokens in theme.css (one place, a day and a night
     step for each). These fallbacks are the same validated values, used only if the CSS is missing. */
  const FALLBACK = {
    day: {
      cat: ["#1d8e73", "#bc8930", "#91529b", "#c65d36", "#2a93b6", "#6d9137", "#4370b2", "#cd677d"],
      ord: ["#024939", "#046450", "#168369", "#439d84", "#6bb8a0"],
      other: "#a9b3b0", accent: "#bc8930", accentInk: "#1c1407", track: "#edf2f0", grid: "#e7ecea", axis: "#c5cecb",
      ink: "#0e1a17", ink2: "#3c4a46", muted: "#5e6b68", surface: "#ffffff", up: "#1f8a68", down: "#c43d3d",
    },
    night: {
      cat: ["#31aa8c", "#ba8a36", "#a96bb3", "#d26b46", "#35a0c4", "#779a45", "#638dcc", "#d26f83"],
      ord: ["#8beacd", "#59ccac", "#33ac8d", "#238a71", "#136a55"],
      other: "#4f5a69", accent: "#d9b45f", accentInk: "#15110a", track: "#1b2330", grid: "#222b37", axis: "#364250",
      ink: "#e8eef6", ink2: "#c3cdd9", muted: "#8e9bab", surface: "#121821", up: "#6fe0b7", down: "#f08a8a",
    },
  };
  const KIND_ORDER = ["private", "classic", "motorcycle"];
  const CHANNEL_ORDER = ["live", "electronic"];
  const MAX_SERIES = 8; // categorical slots; past this, series fold into "Other"

  function isDash() {
    return document.documentElement.classList.contains("market-night")
      || document.body.classList.contains("market-night");
  }

  /** Every chart colour, read from the tokens at draw time so day and night each get their own steps. */
  function viz() {
    const fb = isDash() ? FALLBACK.night : FALLBACK.day;
    let cs = null;
    try {
      cs = getComputedStyle(document.documentElement);
    } catch (e) {
      cs = null;
    }
    const v = (name, fallback) => {
      const got = cs ? cs.getPropertyValue(name).trim() : "";
      return got || fallback;
    };
    return {
      cat: fb.cat.map((hex, i) => v(`--viz-${i + 1}`, hex)),
      ord: fb.ord.map((hex, i) => v(`--viz-ord-${i + 1}`, hex)),
      other: v("--viz-other", fb.other),
      accent: v("--viz-accent", fb.accent),
      accentInk: v("--viz-accent-ink", fb.accentInk),
      track: v("--viz-track", fb.track),
      grid: v("--viz-grid", fb.grid),
      axis: v("--viz-axis", fb.axis),
      ink: v("--viz-ink", fb.ink),
      ink2: v("--viz-ink-2", fb.ink2),
      muted: v("--viz-muted", fb.muted),
      surface: v("--viz-surface", fb.surface),
      up: v("--viz-up", fb.up),
      down: v("--viz-down", fb.down),
    };
  }

  function palette() {
    return viz().cat;
  }

  /**
   * The colour of one series, by what it is rather than where it lands, so "5 digits" or
   * "Classic" is the same colour on every chart and a filter never repaints the survivors.
   * group: "digits" (ordinal emerald), "kind" and "channel" (fixed slots), anything else
   * (slot by position, never cycled). "other" is always the neutral.
   */
  function seriesColor(group, id, index) {
    const t = viz();
    const key = String(id == null ? "" : id);
    if (key === "other" || key === "none") return t.other;
    if (group === "digits") {
      const d = parseInt(key, 10);
      return Number.isFinite(d) ? t.ord[Math.min(Math.max(d, 1), 5) - 1] : t.other;
    }
    if (group === "kind") {
      const i = KIND_ORDER.indexOf(key);
      return i >= 0 ? t.cat[i] : t.other;
    }
    if (group === "channel") {
      const i = CHANNEL_ORDER.indexOf(key);
      return i >= 0 ? t.cat[i] : t.other;
    }
    const i = Number(index);
    return Number.isFinite(i) && i >= 0 && i < t.cat.length ? t.cat[i] : t.other;
  }

  /** Older years step through the emerald ramp; the latest year is the accent. */
  function yearColors(years) {
    const t = viz();
    const n = (years || []).length;
    return (years || []).map((_, i) => {
      if (i === n - 1) return t.accent;
      if (n <= 2) return t.ord[2];
      // spread the earlier years from the light end (oldest) toward the dark end
      const steps = [4, 3, 2, 1, 0];
      const pick = Math.round((i / Math.max(n - 2, 1)) * (steps.length - 2));
      return t.ord[steps[Math.min(pick, steps.length - 1)]];
    });
  }

  /**
   * Keep at most MAX_SERIES named series; the smallest of the rest join "Other".
   * Colours then follow the kept series in their original order.
   */
  function foldSeries(data, max = MAX_SERIES) {
    if (!data || !Array.isArray(data.keys)) return data;
    const named = data.keys.filter((k) => String(k.id) !== "other");
    if (named.length <= max) return data;
    const rank = named.slice().sort((a, b) => (Number(b.total) || 0) - (Number(a.total) || 0));
    const keep = new Set(rank.slice(0, max).map((k) => String(k.id)));
    const folded = new Set(named.filter((k) => !keep.has(String(k.id))).map((k) => String(k.id)));
    const merge = (bag) => {
      const out = {};
      Object.entries(bag || {}).forEach(([id, val]) => {
        const target = folded.has(String(id)) ? "other" : id;
        out[target] = (Number(out[target]) || 0) + (Number(val) || 0);
      });
      return out;
    };
    const otherTotal = data.keys
      .filter((k) => String(k.id) === "other" || folded.has(String(k.id)))
      .reduce((s, k) => s + (Number(k.total) || 0), 0);
    const existingOther = data.keys.find((k) => String(k.id) === "other");
    const keys = data.keys.filter((k) => keep.has(String(k.id)));
    const otherWord = typeof I18n !== "undefined" ? I18n.t("other") : "Other";
    keys.push({ ...(existingOther || {}), id: "other", label: existingOther ? existingOther.label : otherWord, total: otherTotal });
    return {
      ...data,
      keys,
      points: (data.points || []).map((p) => ({ ...p, inc_value: merge(p.inc_value), inc_n: merge(p.inc_n) })),
    };
  }

  function clear(mount) {
    if (!mount) return mount;
    mount.innerHTML = "";
    return mount;
  }

  function empty(mount, msg) {
    if (!mount) return;
    clear(mount);
    const p = document.createElement("p");
    p.className = "chart-empty";
    p.textContent = msg || (typeof I18n !== "undefined" ? I18n.t("empty_chart") : "Not enough sales for these filters.");
    mount.appendChild(p);
  }

  function trimNum(value) {
    const t = value >= 10 ? value.toFixed(1) : value.toFixed(2);
    return t.replace(/\.0$/, "").replace(/\.00$/, "");
  }

  // Never print four-digit millions (1823.9m). From ~1 billion, say billion.
  function moneyScale(n) {
    const raw = Number(n) || 0;
    const sign = raw < 0 ? "-" : "";
    const v = Math.abs(raw);
    if (v >= 999_950_000) {
      return { sign, value: v / 1_000_000_000, word: "billion", short: "bn" };
    }
    if (v >= 1_000_000) {
      const millions = v / 1_000_000;
      if (millions >= 999.95) {
        return { sign, value: v / 1_000_000_000, word: "billion", short: "bn" };
      }
      return { sign, value: millions, word: "million", short: "m" };
    }
    if (v >= 1000) {
      return { sign, value: v / 1000, word: null, short: "k" };
    }
    return { sign, value: Math.round(v), word: null, short: "" };
  }

  function moneyShort(n) {
    const { sign, value, word, short } = moneyScale(n);
    if (typeof I18n !== "undefined" && I18n.isAr()) {
      if (word === "billion") return `${sign}${trimNum(value)} ${I18n.t("billion")}`;
      if (word === "million") return `${sign}${trimNum(value)} ${I18n.t("million")}`;
      if (short === "k") {
        const k = value >= 100 ? value.toFixed(0) : value.toFixed(1);
        return `${sign}${k.replace(/\.0$/, "")} ألف`;
      }
      return `${sign}${Number(value).toLocaleString("en-AE")}`;
    }
    if (word === "billion") return `${sign}${trimNum(value)} billion`;
    if (word === "million") return `${sign}${trimNum(value)}m`;
    if (short === "k") {
      const k = value >= 100 ? value.toFixed(0) : value.toFixed(1);
      return `${sign}${k.replace(/\.0$/, "")}k`;
    }
    return `${sign}${Number(value).toLocaleString("en-AE")}`;
  }

  function saleAvg(row) {
    if (!row) return 0;
    if (row.mean != null && row.mean !== "") return Number(row.mean) || 0;
    if (row.average != null && row.average !== "") return Number(row.average) || 0;
    return Number(row.median) || 0;
  }

  function unitWord() {
    if (typeof I18n !== "undefined") return I18n.t("aed");
    return "AED";
  }

  function moneyWords(n) {
    const { sign, value, word, short } = moneyScale(n);
    if (typeof I18n !== "undefined" && I18n.isAr()) {
      if (word) return `${sign}${trimNum(value)} ${I18n.moneyUnit(word)}`;
      if (short === "k") return `${sign}${Math.round(Math.abs(Number(n) || 0)).toLocaleString("en-AE")}`;
      return `${sign}${Number(value).toLocaleString("en-AE")}`;
    }
    if (word) return `${sign}${trimNum(value)} ${word}`;
    if (short === "k") return `${sign}${Math.round(Math.abs(Number(n) || 0)).toLocaleString("en-AE")}`;
    return `${sign}${Number(value).toLocaleString("en-AE")}`;
  }

  function moneyParts(n) {
    const { sign, value, word } = moneyScale(n);
    if (typeof I18n !== "undefined") {
      if (word === "billion") return { n: `${sign}${trimNum(value)}`, unit: I18n.t("aed_billion") };
      if (word === "million") return { n: `${sign}${trimNum(value)}`, unit: I18n.t("aed_million") };
      return { n: `${sign}${Math.round(Math.abs(Number(n) || 0)).toLocaleString("en-AE")}`, unit: I18n.t("aed") };
    }
    if (word === "billion") return { n: `${sign}${trimNum(value)}`, unit: "billion AED" };
    if (word === "million") return { n: `${sign}${trimNum(value)}`, unit: "million AED" };
    return { n: `${sign}${Math.round(Math.abs(Number(n) || 0)).toLocaleString("en-AE")}`, unit: "AED" };
  }

  function count(n) {
    return Number(n || 0).toLocaleString("en-AE");
  }

  function sales(n) {
    if (typeof I18n !== "undefined") return I18n.saleCount(n);
    return `${count(n)} sale${Number(n) === 1 ? "" : "s"}`;
  }

  // Percentage widths keep bars readable whatever the column width, so the
  // type size never scales with the container the way an SVG viewBox does.
  function widthFn(values, log) {
    const pos = values.map((v) => Math.abs(v)).filter((v) => v > 0);
    if (!pos.length) return () => 0;
    const max = Math.max(...pos);
    if (!log) return (v) => (Math.abs(v) > 0 ? Math.max((Math.abs(v) / max) * 100, 1.5) : 0);
    const min = Math.min(...pos);
    const lo = Math.log10(Math.max(min * 0.55, 1));
    const hi = Math.log10(max);
    const span = Math.max(hi - lo, 0.2);
    return (v) => {
      const a = Math.abs(v);
      if (!(a > 0)) return 0;
      return Math.max(Math.min(((Math.log10(a) - lo) / span) * 100, 100), 5);
    };
  }

  function node(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function tipBox(mount) {
    if (!mount) return null;
    mount.classList.add("has-tip");
    let tip = mount.querySelector(":scope > .chart-tip");
    if (!tip) {
      tip = node("div", "chart-tip");
      tip.hidden = true;
      mount.appendChild(tip);
    }
    return tip;
  }

  function writeTip(tip, spec) {
    if (!tip || !spec) return;
    const rows = (spec.rows || [])
      .map(
        (r) =>
          `<div>${r.swatch ? `<span class="swatch" style="background:${r.swatch}"></span>` : ""}${r.label}<em>${r.value}</em></div>`
      )
      .join("");
    tip.innerHTML = `${spec.head ? `<p class="tip-head">${spec.head}</p>` : ""}${
      spec.total != null && spec.total !== ""
        ? `<p class="tip-total">${spec.total}${spec.sub ? `<span>${spec.sub}</span>` : ""}</p>`
        : ""
    }${rows}${spec.hint ? `<p class="tip-hint">${spec.hint}</p>` : ""}`;
  }

  function moveTip(mount, tip, clientX, clientY) {
    if (!mount || !tip) return;
    const box = mount.getBoundingClientRect();
    tip.hidden = false;
    tip.style.left = `${Math.min(box.width - 210, Math.max(8, clientX - box.left + 16))}px`;
    tip.style.top = `${Math.max(8, clientY - box.top - 12)}px`;
  }

  function pickAmong(els, el) {
    const was = el.classList.contains("is-on");
    els.forEach((n) => n.classList.remove("is-on", "is-off"));
    if (was) return;
    el.classList.add("is-on");
    els.forEach((n) => {
      if (n !== el) n.classList.add("is-off");
    });
  }

  function pickKey(els, key) {
    const cur = els.find((n) => n.classList.contains("is-on"));
    const curKey = cur ? cur.dataset.pick : "";
    const next = curKey === String(key) ? "" : String(key);
    els.forEach((n) => {
      n.classList.toggle("is-on", Boolean(next) && n.dataset.pick === next);
      n.classList.toggle("is-off", Boolean(next) && n.dataset.pick !== next);
    });
  }

  function liveItem(el, mount, spec) {
    if (!el || !mount) return;
    el.classList.add("is-live");
    if (el.namespaceURI !== "http://www.w3.org/2000/svg" && el.tabIndex < 0 && el.tagName !== "BUTTON") el.tabIndex = 0;
    const show = (e) => {
      const tip = tipBox(mount);
      writeTip(tip, spec.html());
      const x = e.clientX != null ? e.clientX : mount.getBoundingClientRect().left + 24;
      const y = e.clientY != null ? e.clientY : mount.getBoundingClientRect().top + 24;
      moveTip(mount, tip, x, y);
      el.classList.add("is-hot");
      if (spec.hoverRoot) spec.hoverRoot.classList.add("is-hovering");
    };
    el.addEventListener("mousemove", show);
    el.addEventListener("mouseenter", (e) => {
      show(e);
      if (typeof spec.onEnter === "function") spec.onEnter();
    });
    el.addEventListener("mouseleave", () => {
      const tip = mount.querySelector(":scope > .chart-tip");
      if (tip) tip.hidden = true;
      el.classList.remove("is-hot");
      if (spec.hoverRoot) spec.hoverRoot.classList.remove("is-hovering");
      if (typeof spec.onLeave === "function") spec.onLeave();
    });
    const go = (e) => {
      if (e.type === "keydown" && e.key !== "Enter" && e.key !== " ") return;
      if (e.type === "keydown" && e.key === " ") e.preventDefault();
      if (typeof spec.onClick === "function") spec.onClick(e);
      else if (el.dataset.pick && spec.group) pickKey(spec.group, el.dataset.pick);
      else if (spec.group) pickAmong(spec.group, el);
    };
    el.addEventListener("click", go);
    el.addEventListener("keydown", go);
  }

  function svgEl(tag, attrs, text) {
    const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attrs || {}).forEach(([k, v]) => n.setAttribute(k, String(v)));
    if (text != null) n.textContent = text;
    return n;
  }

  function labelCell(row) {
    const cell = node("span", "bar-label");
    cell.appendChild(node("span", "bar-name", row.label));
    if (row.sub) cell.appendChild(node("em", "bar-sub", row.sub));
    return cell;
  }

  /**
   * rows: { label, value, n, note, color, weak, onClick payload fields }
   * opts: { log, format: "money"|"count", labelWidth, onClick }
   */
  function barList(mount, rows, opts = {}) {
    const items = (rows || []).filter(Boolean);
    if (!items.length) {
      empty(mount, opts.emptyText);
      return;
    }
    const fmt = opts.format === "count" ? count : moneyShort;
    const w = widthFn(items.map((r) => Number(r.value) || 0), Boolean(opts.log));
    const list = node("ul", "bars");
    if (opts.labelWidth) list.style.setProperty("--bar-label", opts.labelWidth);
    items.forEach((row) => {
      const val = Number(row.value) || 0;
      const li = node(
        "li",
        `bar-row${row.weak ? " is-weak" : ""}${row.on ? " is-on" : ""}${row.off ? " is-off" : ""}`
      );
      li.appendChild(labelCell(row));
      const track = node("span", "bar-track");
      const fill = node("span", "bar-fill");
      fill.style.width = `${w(val)}%`;
      if (row.color) fill.style.background = row.color;
      track.appendChild(fill);
      li.appendChild(track);
      const value = node("span", "bar-value");
      value.appendChild(node("strong", null, fmt(val)));
      if (row.note) value.appendChild(node("em", null, row.note));
      else if (row.n != null) value.appendChild(node("em", null, sales(row.n)));
      li.appendChild(value);
      list.appendChild(li);
    });
    clear(mount).appendChild(list);
    const group = [...list.children];
    group.forEach((li, i) => {
      const row = items[i];
      const go = typeof opts.onClick === "function" && (row.n == null || row.n > 0 || row.on) ? () => opts.onClick(row) : null;
      liveItem(li, mount, {
        html: () => ({
          head: row.label,
          total: fmt(Number(row.value) || 0),
          sub: row.note || (row.n != null ? sales(row.n) : ""),
        }),
        group,
        onClick: go,
      });
    });
  }

  /** Signed bars around a zero rule. rows: { label, value, n } */
  function deltaList(mount, rows, opts = {}) {
    const items = (rows || []).filter(Boolean);
    if (!items.length) {
      empty(mount, opts.emptyText);
      return;
    }
    const hasNeg = items.some((r) => Number(r.value) < 0);
    const w = widthFn(items.map((r) => Number(r.value) || 0), false);
    const list = node("ul", `bars deltas${hasNeg ? " has-neg" : ""}`);
    if (opts.labelWidth) list.style.setProperty("--bar-label", opts.labelWidth);
    items.forEach((row) => {
      const val = Number(row.value) || 0;
      const li = node("li", `bar-row${row.on ? " is-on" : ""}${row.off ? " is-off" : ""}`);
      li.appendChild(labelCell(row));
      const track = node("span", "bar-track");
      const fill = node("span", `bar-fill${val < 0 ? " is-neg" : ""}`);
      const pct = w(val) * (hasNeg ? 0.5 : 1);
      fill.style.width = `${pct}%`;
      if (row.color && val >= 0) fill.style.background = row.color;
      if (hasNeg) {
        if (val < 0) fill.style.right = "50%";
        else fill.style.left = "50%";
      }
      track.appendChild(fill);
      li.appendChild(track);
      const value = node("span", "bar-value");
      value.appendChild(node("strong", null, `${val >= 0 ? "+" : ""}${moneyShort(val)}`));
      if (row.n != null) value.appendChild(node("em", null, sales(row.n)));
      li.appendChild(value);
      list.appendChild(li);
    });
    clear(mount).appendChild(list);
    const group = [...list.children];
    group.forEach((li, i) => {
      const row = items[i];
      const val = Number(row.value) || 0;
      liveItem(li, mount, {
        html: () => ({
          head: row.label,
          total: `${val >= 0 ? "+" : ""}${moneyShort(val)}`,
          sub: row.n != null ? sales(row.n) : "",
        }),
        group,
        onClick: typeof opts.onClick === "function" ? () => opts.onClick(row) : null,
      });
    });
  }

  function stackedCols(mount, data, opts = {}) {
    const hidden = opts.hidden || new Set();
    const ordinal = opts.group === "digits";
    // Ordered groups stack in their own order (1 digit at the base); the rest stack largest first.
    const keys = (data.keys || [])
      .filter((k) => !hidden.has(k.id))
      .sort((a, b) =>
        ordinal ? (Number(a.id) || 99) - (Number(b.id) || 99) : (b.total || 0) - (a.total || 0)
      );
    const field = opts.metric === "n" ? "inc_n" : "inc_value";
    const nField = "inc_n";
    const fmt = opts.metric === "n" ? count : moneyShort;
    const pts = (data.points || []).filter((p) =>
      keys.some((k) => Number((p[field] || {})[k.id] || 0) > 0)
    );
    if (!pts.length || !keys.length) {
      empty(mount, typeof I18n !== "undefined" ? I18n.t("empty_window") : "No sales in this window.");
      return;
    }
    const focus = opts.focus || null;
    const named = (data.keys || []).filter((k) => String(k.id) !== "other");
    const colorOf = (id) => seriesColor(opts.group, id, named.findIndex((k) => k.id === id));
    const totalOf = (p) => keys.reduce((s, k) => s + Number((p[field] || {})[k.id] || 0), 0);
    const nOf = (p) => keys.reduce((s, k) => s + Number((p[nField] || {})[k.id] || 0), 0);
    const scale = niceScale(Math.max(1, ...pts.map(totalOf)), 4);
    const maxV = scale.max;

    // All-years still names every month. The year sits under January.
    const namedMonths = data.grain === "month" && pts.length > 14;
    const chart = node("div", `col-chart${namedMonths ? " has-months" : ""}`);
    const axis = node("div", "col-y");
    [1, 0.75, 0.5, 0.25, 0].forEach((f) => {
      axis.appendChild(node("span", null, opts.percent ? (f === 0 ? "0" : `${Math.round(f * 100)}%`) : f === 0 ? "0" : fmt(maxV * f)));
    });
    chart.appendChild(axis);

    const body = node("div", "col-body");
    const grid = node("div", "col-grid");
    for (let i = 0; i < 5; i += 1) grid.appendChild(node("i"));
    body.appendChild(grid);

    const colEls = [];
    pts.forEach((p, i) => {
      const total = totalOf(p);
      const newYear = i > 0 && pts[i - 1].year !== p.year;
      const col = node("button", `col${newYear ? " is-year-start" : ""}`);
      col.type = "button";
      const track = node("span", "col-track");
      const stack = node("span", "col-stack");
      stack.style.height = `${(total / maxV) * 100}%`;
      keys.forEach((k) => {
        const v = Number((p[field] || {})[k.id] || 0);
        if (!v) return;
        const seg = node("span", "col-seg");
        seg.style.flex = `${v} 0 0`;
        seg.style.background = colorOf(k.id);
        if (focus && focus !== k.id) seg.style.opacity = "0.18";
        stack.appendChild(seg);
      });
      track.appendChild(stack);
      col.appendChild(track);
      const label = node("span", `col-label${namedMonths ? " is-wide" : ""}`);
      if (namedMonths) {
        label.appendChild(node("span", "col-month", p.label));
        label.appendChild(node("span", "col-year", i === 0 || newYear ? String(p.year) : ""));
      } else {
        label.textContent = p.label;
      }
      col.appendChild(label);
      body.appendChild(col);
      colEls.push(col);
    });

    chart.appendChild(body);
    clear(mount).appendChild(chart);
    colEls.forEach((col, i) => {
      const p = pts[i];
      const drill = data.grain === "month" && typeof opts.onPointClick === "function";
      liveItem(col, mount, {
        html: () => {
          const total = totalOf(p);
          const n = nOf(p);
          return {
            head: data.grain === "month" ? `${p.label} ${p.year}` : p.label,
            total: fmt(total),
            sub: opts.metric === "n" ? "" : sales(n),
            // Listed top to bottom, the way the stack reads.
            rows: keys
              .map((k) => {
                const v = Number((p[field] || {})[k.id] || 0);
                const kn = Number((p[nField] || {})[k.id] || 0);
                if (!v && !kn) return null;
                return { swatch: colorOf(k.id), label: k.label, value: fmt(v) };
              })
              .filter(Boolean)
              .reverse(),
            hint: drill
              ? (typeof I18n !== "undefined" ? I18n.t("chart_open_month") : "Click to open this month")
              : (typeof I18n !== "undefined" ? I18n.t("chart_hold_col") : "Click to hold this column"),
          };
        },
        group: colEls,
        onClick: drill ? () => opts.onPointClick(p) : null,
      });
    });
  }

  function polar(cx, cy, r, deg) {
    const a = ((deg - 90) * Math.PI) / 180;
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
  }

  function donutPath(cx, cy, r, r0, a0, a1) {
    const [x0, y0] = polar(cx, cy, r, a0);
    const [x1, y1] = polar(cx, cy, r, a1);
    const [ix1, iy1] = polar(cx, cy, r0, a1);
    const [ix0, iy0] = polar(cx, cy, r0, a0);
    const large = a1 - a0 > 180 ? 1 : 0;
    return `M ${x0} ${y0} A ${r} ${r} 0 ${large} 1 ${x1} ${y1} L ${ix1} ${iy1} A ${r0} ${r0} 0 ${large} 0 ${ix0} ${iy0} Z`;
  }

  function slicePath(cx, cy, r, a0, a1) {
    if (r <= 0 || a1 - a0 <= 0) return "";
    const [x0, y0] = polar(cx, cy, r, a0);
    const [x1, y1] = polar(cx, cy, r, a1);
    const large = a1 - a0 > 180 ? 1 : 0;
    return `M ${cx} ${cy} L ${x0} ${y0} A ${r} ${r} 0 ${large} 1 ${x1} ${y1} Z`;
  }

  function curvePath(pts) {
    if (!pts.length) return "";
    if (pts.length === 1) return `M ${pts[0].x} ${pts[0].y}`;
    let d = `M ${pts[0].x} ${pts[0].y}`;
    for (let i = 0; i < pts.length - 1; i += 1) {
      const p0 = pts[i - 1] || pts[i];
      const p1 = pts[i];
      const p2 = pts[i + 1];
      const p3 = pts[i + 2] || p2;
      const c1x = p1.x + (p2.x - p0.x) / 6;
      const c1y = p1.y + (p2.y - p0.y) / 6;
      const c2x = p2.x - (p3.x - p1.x) / 6;
      const c2y = p2.y - (p3.y - p1.y) / 6;
      d += ` C ${c1x} ${c1y} ${c2x} ${c2y} ${p2.x} ${p2.y}`;
    }
    return d;
  }

  function pctLabel(n, total) {
    if (!total) return "0%";
    const p = (n / total) * 100;
    if (p < 0.1) return "<0.1%";
    if (p < 10) return `${p.toFixed(1)}%`;
    return `${Math.round(p)}%`;
  }

  /**
   * Donut of counts. rows: { id, label, n, total, median, color }
   * opts: { active, onClick, onCenter, emptyText }
   */
  function pie(mount, rows, opts = {}) {
    if (!opts._selfPick && typeof opts.onClick !== "function") {
      const state = { id: opts.active && opts.active !== "all" ? opts.active : "all" };
      const draw = () => {
        pie(mount, rows, {
          ...opts,
          _selfPick: true,
          active: state.id,
          onClick: (row) => {
            const id = row.id || row.label;
            state.id = state.id === id ? "all" : id;
            draw();
          },
          onCenter: () => {
            state.id = "all";
            draw();
          },
        });
      };
      draw();
      return;
    }
    const sizeOf = (r) => Number(opts.slice === "total" ? r.total : r.n) || 0;
    const items = (rows || []).filter((r) => sizeOf(r) > 0);
    if (!items.length) {
      empty(mount, opts.emptyText);
      return;
    }
    const totalN = items.reduce((s, r) => s + sizeOf(r), 0);
    const cx = 100;
    const cy = 100;
    const r = 88;
    const r0 = 62; // a thinner ring reads lighter than a thick disc
    const idOf = (row) => row.id || row.label;
    const picked = items.find((row) => opts.active && opts.active !== "all" && idOf(row) === opts.active) || null;
    const wrap = node("div", `pie-wrap${picked ? " has-pick" : ""}`);
    const plot = node("div", "pie-plot");
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "-8 -8 216 216");
    svg.setAttribute("class", "pie-svg");
    svg.setAttribute("role", "img");

    let angle = 0;
    const slices = items.map((row, i) => {
      const n = sizeOf(row);
      const sweep = (n / totalN) * 360;
      const a0 = angle;
      const a1 = angle + sweep;
      angle = a1;
      const on = Boolean(picked && idOf(picked) === idOf(row));
      const off = Boolean(picked && !on);
      const color = row.color || seriesColor(opts.group || null, idOf(row), i);
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.style.transition = "opacity 180ms ease";
      const outer = on ? r + 4 : r;
      if (sweep >= 359.9) {
        path.setAttribute(
          "d",
          `M ${cx} ${cy - outer} A ${outer} ${outer} 0 1 1 ${cx} ${cy + outer} A ${outer} ${outer} 0 1 1 ${cx} ${cy - outer} M ${cx} ${cy - r0} A ${r0} ${r0} 0 1 0 ${cx} ${cy + r0} A ${r0} ${r0} 0 1 0 ${cx} ${cy - r0}`
        );
        path.setAttribute("fill-rule", "evenodd");
      } else {
        path.setAttribute("d", donutPath(cx, cy, outer, r0, a0, a1));
      }
      path.setAttribute("fill", color);
      // A 2px gap in the card colour between slices; the pick shows by moving out, not by an outline.
      path.setAttribute("stroke", viz().surface);
      path.setAttribute("stroke-width", "2");
      path.setAttribute("stroke-linejoin", "round");
      path.setAttribute("opacity", off ? "0.18" : "1");
      if (on) {
        const [tx, ty] = polar(0, 0, 5, (a0 + a1) / 2);
        path.setAttribute("transform", `translate(${tx} ${ty})`);
      }
      path.style.cursor = "pointer";
      svg.appendChild(path);
      return { row, path, on, off, a0, a1 };
    });

    plot.appendChild(svg);
    const center = node("button", `pie-center${picked ? " is-on" : ""}`);
    center.type = "button";
    if (opts.slice === "total") {
      const amt = moneyParts(picked ? picked.total : totalN);
      center.appendChild(node("strong", null, amt.n));
      center.appendChild(node("span", null, amt.unit));
    } else {
      center.appendChild(
        node("strong", null, count(opts.centerN != null && !picked ? opts.centerN : (picked ? picked.n : items.reduce((s, r) => s + Number(r.n), 0))))
      );
      center.appendChild(node("span", null, picked ? picked.label : (opts.centerLabel || "sales")));
    }
    if (typeof opts.onCenter === "function") {
      center.addEventListener("click", opts.onCenter);
    } else {
      center.disabled = true;
    }
    plot.appendChild(center);
    wrap.appendChild(plot);

    const shareBase = Number(opts.shareBase) || items.reduce((s, r) => s + Number(r.n), 0);
    slices.forEach(({ row, path, on, off, a0, a1 }) => {
      const mid = (a0 + a1) / 2;
      path.addEventListener("mouseenter", () => {
        if (!on) {
          const [tx, ty] = polar(0, 0, 5, mid);
          path.setAttribute("transform", `translate(${tx} ${ty})`);
        }
        if (off) path.setAttribute("opacity", "0.55");
      });
      path.addEventListener("mouseleave", () => {
        if (!on) path.removeAttribute("transform");
        path.setAttribute("opacity", off ? "0.18" : "1");
      });
      liveItem(path, mount, {
        html: () => ({
          head: row.label,
          total: opts.slice === "total" ? `${moneyWords(row.total)} ${unitWord()}` : count(row.n),
          sub: pctLabel(sizeOf(row), totalN),
        }),
        hoverRoot: wrap,
        onClick: typeof opts.onClick === "function" ? () => opts.onClick(row) : null,
      });
    });

    if (opts.legend === false) {
      clear(mount).appendChild(wrap);
      return;
    }
    const list = node("ul", "pie-legend");
    slices.forEach(({ row, path, on, off }, i) => {
      const li = node("li", `pie-item${on ? " is-on" : ""}${off ? " is-off" : ""}`);
      li.setAttribute("aria-pressed", on ? "true" : "false");
      const swatch = node("span", "swatch");
      swatch.style.background = row.color || seriesColor(opts.group || null, idOf(row), i);
      li.appendChild(swatch);
      const copy = node("span", "pie-copy");
      copy.appendChild(node("strong", null, row.label));
      copy.appendChild(
        node(
          "em",
          null,
            opts.slice === "total"
            ? `${pctLabel(sizeOf(row), totalN)} · ${moneyWords(row.total)} ${unitWord()}`
            : `${pctLabel(row.n, shareBase)} · ${opts.countWord != null ? `${count(row.n)}${opts.countWord ? " " + opts.countWord : ""}` : sales(row.n)}${row.total ? ` · ${moneyWords(row.total)} ${unitWord()}` : ""}`
        )
      );
      li.appendChild(copy);
      const hover = () => {
        if (off) path.setAttribute("opacity", "0.5");
        li.classList.add("is-hot");
        path.classList.add("is-hot");
      };
      const leave = () => {
        path.setAttribute("opacity", off ? "0.18" : "1");
        li.classList.remove("is-hot");
        if (!path.matches(":hover")) path.classList.remove("is-hot");
      };
      path.addEventListener("mouseenter", hover);
      path.addEventListener("mouseleave", leave);
      li.addEventListener("mouseenter", hover);
      li.addEventListener("mouseleave", leave);
      liveItem(li, mount, {
        html: () => ({
          head: row.label,
          total: opts.slice === "total" ? `${moneyWords(row.total)} ${unitWord()}` : count(row.n),
          sub: pctLabel(sizeOf(row), totalN),
        }),
        hoverRoot: wrap,
        onClick: typeof opts.onClick === "function" ? () => opts.onClick(row) : null,
      });
      list.appendChild(li);
    });
    wrap.appendChild(list);
    clear(mount).appendChild(wrap);
  }

  function histList(mount, rows, opts = {}) {
    const items = (rows || []).filter(Boolean);
    if (!items.length) {
      empty(mount, opts.emptyText);
      return;
    }
    const field = opts.field === "total" ? "total" : "n";
    const max = Math.max(1, ...items.map((r) => Number(r[field]) || 0));
    const fmt = field === "total" ? moneyShort : count;
    const wrap = node("div", "hist");
    items.forEach((row) => {
      const v = Number(row[field]) || 0;
      const col = node("button", "hist-col");
      col.type = "button";
      const bar = node("span", "hist-bar");
      bar.style.height = `${(v / max) * 100}%`;
      col.appendChild(bar);
      col.appendChild(node("span", "hist-label", row.label));
      wrap.appendChild(col);
    });
    clear(mount).appendChild(wrap);
    const group = [...wrap.children];
    group.forEach((col, i) => {
      const row = items[i];
      const v = Number(row[field]) || 0;
      liveItem(col, mount, {
        html: () => ({
          head: row.label,
          total: fmt(v),
          sub: row.n != null && field !== "n" ? sales(row.n) : "",
        }),
        group,
      });
    });
  }

  function heatGrid(mount, data) {
    const years = (data && data.years) || [];
    const cells = (data && data.cells) || [];
    if (!years.length) {
      empty(mount);
      return;
    }
    const max = Math.max(1, Number(data.max) || 1);
    const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const wrap = node("div", "heat");
    const head = node("div", "heat-row heat-head");
    head.appendChild(node("span", "heat-y", ""));
    for (let m = 1; m <= 12; m += 1) head.appendChild(node("span", "heat-cell", ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"][m - 1]));
    wrap.appendChild(head);
    const hits = [];
    years.forEach((y) => {
      const row = node("div", "heat-row");
      row.appendChild(node("span", "heat-y", String(y)));
      for (let m = 1; m <= 12; m += 1) {
        const c = cells.find((x) => x.year === y && x.month === m) || { n: 0, total: 0, label: months[m - 1] };
        const cell = node("button", "heat-cell");
        cell.type = "button";
        const t = Number(c.total) || 0;
        const heat = t ? 0.08 + 0.82 * (t / max) : 0;
        cell.style.background = t ? `color-mix(in srgb, var(--viz-1) ${Math.round(heat * 100)}%, var(--viz-track))` : "var(--viz-track)";
        row.appendChild(cell);
        hits.push({ el: cell, c, y, m, t });
      }
      wrap.appendChild(row);
    });
    clear(mount).appendChild(wrap);
    const group = hits.map((h) => h.el);
    hits.forEach(({ el, c, y, m, t }) => {
      liveItem(el, mount, {
        html: () => ({
          head: `${c.label || months[m - 1]} ${y}`,
          total: t ? moneyShort(t) : typeof I18n !== "undefined" ? I18n.t("no_sales") : "No sales",
          sub: t ? sales(c.n) : "",
        }),
        group,
      });
    });
  }

  function waffle(mount, rows) {
    const items = (rows || []).filter((r) => Number(r.n) > 0);
    const total = items.reduce((s, r) => s + Number(r.n), 0);
    if (!total) {
      empty(mount);
      return;
    }
    const cells = [];
    let used = 0;
    items.forEach((row, i) => {
      const n = i === items.length - 1 ? Math.max(0, 100 - used) : Math.max(0, Math.round((row.n / total) * 100));
      used += n;
      const color = row.color || seriesColor(null, null, i);
      const id = String(row.id || row.label);
      for (let k = 0; k < n; k += 1) cells.push({ color, row, id });
    });
    const grid = node("div", "waffle");
    const els = [];
    cells.slice(0, 100).forEach((c) => {
      const b = node("button", "waffle-cell");
      b.type = "button";
      b.style.background = c.color;
      b.dataset.pick = c.id;
      grid.appendChild(b);
      els.push(b);
    });
    clear(mount).appendChild(grid);
    els.forEach((b, i) => {
      const row = cells[i].row;
      liveItem(b, mount, {
        html: () => ({
          head: row.label,
          total: pctLabel(row.n, total),
          sub: sales(row.n),
        }),
        group: els,
      });
    });
  }

  function mosaic(mount, rows) {
    const items = (rows || []).filter((r) => Number(r.total) > 0);
    if (!items.length) {
      empty(mount);
      return;
    }
    const all = items.reduce((s, r) => s + Number(r.total), 0) || 1;
    const wrap = node("div", "mosaic");
    items.forEach((row, i) => {
      const cell = node("button", "mosaic-cell");
      cell.type = "button";
      cell.style.flexGrow = String(Math.max(Number(row.total) || 1, 1));
      cell.style.background = seriesColor(null, null, i);
      cell.style.color = "#ffffff";
      if (Number(row.total) / all > 0.06) cell.appendChild(node("strong", null, row.label));
      wrap.appendChild(cell);
    });
    clear(mount).appendChild(wrap);
    const group = [...wrap.children];
    group.forEach((cell, i) => {
      const row = items[i];
      liveItem(cell, mount, {
        html: () => ({
          head: row.label,
          total: moneyShort(row.total),
          sub: row.n != null ? sales(row.n) : "",
        }),
        group,
      });
    });
  }

  function rangeList(mount, rows) {
    const items = (rows || []).filter((r) => Number(r.p90) > 0);
    if (!items.length) {
      empty(mount);
      return;
    }
    const max = Math.max(...items.map((r) => Number(r.p90) || 0));
    const list = node("ul", "ranges");
    items.forEach((row) => {
      const li = node("li", "range-row");
      li.appendChild(node("span", "bar-label", row.label));
      const track = node("span", "range-track");
      const lo = ((Number(row.p10) || 0) / max) * 100;
      const hi = ((Number(row.p90) || 0) / max) * 100;
      const mid = (saleAvg(row) / max) * 100;
      const span = node("span", "range-span");
      span.style.left = `${lo}%`;
      span.style.width = `${Math.max(hi - lo, 1)}%`;
      const dot = node("span", "range-dot");
      dot.style.left = `${mid}%`;
      track.appendChild(span);
      track.appendChild(dot);
      li.appendChild(track);
      const val = node("span", "bar-value");
      val.appendChild(node("strong", null, moneyShort(saleAvg(row))));
      val.appendChild(node("em", null, `${moneyShort(row.p10)}–${moneyShort(row.p90)}`));
      li.appendChild(val);
      list.appendChild(li);
    });
    clear(mount).appendChild(list);
    const group = [...list.children];
    group.forEach((li, i) => {
      const row = items[i];
      liveItem(li, mount, {
        html: () => ({
          head: row.label,
          total: moneyShort(saleAvg(row)),
          sub: `${moneyShort(row.p10)} – ${moneyShort(row.p90)}`,
        }),
        group,
      });
    });
  }

  function shareCols(mount, data, opts = {}) {
    const field = opts.metric === "n" ? "inc_n" : "inc_value";
    const copy = {
      ...data,
      points: (data.points || []).map((p) => {
        const tot = (data.keys || []).reduce((s, k) => s + Number((p[field] || {})[k.id] || 0), 0) || 1;
        const scaled = {};
        (data.keys || []).forEach((k) => {
          scaled[k.id] = Math.round((Number((p[field] || {})[k.id] || 0) / tot) * 1000);
        });
        return { ...p, [field]: scaled };
      }),
    };
    stackedCols(mount, copy, { ...opts, percent: true });
  }

  function slope(mount, rows) {
    const items = rows || [];
    if (!items.length) {
      empty(mount);
      return;
    }
    const max = Math.max(...items.flatMap((r) => [Number(r.left) || 0, Number(r.right) || 0]), 1);
    const wrap = node("div", "slope");
    const head = node("div", "slope-head");
    head.appendChild(node("span", null, String(items[0].left_year)));
    head.appendChild(node("span", null, String(items[0].right_year)));
    wrap.appendChild(head);
    const plot = node("div", "slope-plot");
    const svg = svgEl("svg", { viewBox: "0 0 100 100", preserveAspectRatio: "none", class: "slope-link" });
    plot.appendChild(svg);
    const lines = [];
    items.forEach((row, i) => {
      const y1 = 100 - ((Number(row.left) || 0) / max) * 100;
      const y2 = 100 - ((Number(row.right) || 0) / max) * 100;
      const hit = svgEl("line", { x1: 8, x2: 92, y1, y2, stroke: "transparent", "stroke-width": 8 });
      const ln = svgEl("line", {
        x1: 8,
        x2: 92,
        y1,
        y2,
        stroke: seriesColor(null, null, i),
        "stroke-width": 1.8,
      });
      svg.appendChild(hit);
      svg.appendChild(ln);
      const a = node("span", "slope-end is-left");
      a.style.top = `${y1}%`;
      a.appendChild(node("strong", null, moneyShort(row.left)));
      a.appendChild(node("em", null, row.label));
      const b = node("span", "slope-end is-right");
      b.style.top = `${y2}%`;
      b.appendChild(node("strong", null, moneyShort(row.right)));
      b.appendChild(node("em", null, row.label));
      plot.appendChild(a);
      plot.appendChild(b);
      const ghost = node("button", "slope-hit");
      ghost.type = "button";
      plot.appendChild(ghost);
      lines.push({ ghost, hit, ln, a, b, row, i });
    });
    wrap.appendChild(plot);
    clear(mount).appendChild(wrap);
    const group = lines.map((x) => x.ghost);
    lines.forEach(({ ghost, hit, ln, a, b, row }) => {
      const sync = () => {
        const on = ghost.classList.contains("is-on") || ghost.classList.contains("is-hot");
        const off = ghost.classList.contains("is-off");
        ln.setAttribute("opacity", off ? "0.15" : "1");
        ln.setAttribute("stroke-width", on ? "2.6" : "1.8");
        a.classList.toggle("is-show", on);
        b.classList.toggle("is-show", on);
      };
      liveItem(ghost, mount, {
        html: () => ({
          head: row.label,
          total: moneyShort(row.right),
          sub: `${row.left_year} ${moneyShort(row.left)} → ${row.right_year}`,
        }),
        group,
      });
      ghost.addEventListener("mouseenter", sync);
      ghost.addEventListener("mouseleave", sync);
      ghost.addEventListener("click", sync);
      hit.addEventListener("mouseenter", () => ghost.dispatchEvent(new Event("mouseenter")));
      hit.addEventListener("mouseleave", () => ghost.dispatchEvent(new Event("mouseleave")));
      hit.addEventListener("click", () => ghost.click());
      ghost.style.position = "absolute";
      ghost.style.inset = "0";
      ghost.style.opacity = "0";
      ghost.style.pointerEvents = "none";
      hit.style.pointerEvents = "stroke";
      hit.style.cursor = "pointer";
    });
  }

  function sparkline(mount, rows, opts = {}) {
    const items = rows || [];
    if (!items.length) {
      empty(mount);
      return;
    }
    const field = opts.field || "mean";
    const vals = items.map((r) => Number(r[field]) || 0);
    const max = Math.max(1, ...vals);
    const min = Math.min(...vals);
    const w = 320;
    const h = 64;
    const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, class: "spark" });
    const span = Math.max(items.length - 1, 1);
    const xy = items.map((r, i) => {
      const x = (i / span) * (w - 16) + 8;
      const y = 8 + (1 - ((Number(r[field]) || 0) - min) / Math.max(max - min, 1)) * (h - 24);
      return { x, y, r };
    });
    svg.appendChild(
      svgEl("polyline", {
        points: xy.map((p) => `${p.x},${p.y}`).join(" "),
        fill: "none",
        stroke: viz().cat[0],
        "stroke-width": 2,
      })
    );
    const dots = [];
    xy.forEach((p) => {
      const vis = svgEl("circle", { cx: p.x, cy: p.y, r: 3, fill: viz().cat[0], opacity: 0 });
      const hit = svgEl("circle", { cx: p.x, cy: p.y, r: 10, fill: "transparent" });
      hit.style.cursor = "pointer";
      svg.appendChild(vis);
      svg.appendChild(hit);
      dots.push({ hit, vis, row: p.r });
    });
    const wrap = node("div", "spark-wrap");
    wrap.appendChild(svg);
    const axis = node("div", "spark-axis");
    items.forEach((r) => axis.appendChild(node("span", null, String(r.year || r.label || ""))));
    wrap.appendChild(axis);
    clear(mount).appendChild(wrap);
    const group = dots.map((d) => d.hit);
    dots.forEach(({ hit, vis, row }) => {
      liveItem(hit, mount, {
        html: () => ({
          head: String(row.year || row.label || ""),
          total: moneyShort(row[field]),
          sub: row.n != null ? sales(row.n) : "",
        }),
        group,
      });
      const sync = () => {
        const on = hit.classList.contains("is-on") || hit.classList.contains("is-hot");
        vis.setAttribute("opacity", on ? "1" : "0");
        vis.setAttribute("r", on ? "4.5" : "3");
      };
      hit.addEventListener("mouseenter", sync);
      hit.addEventListener("mouseleave", sync);
      hit.addEventListener("click", sync);
    });
  }

  function lorenz(mount, data) {
    const pts = (data && data.points) || [];
    if (pts.length < 2) {
      empty(mount);
      return;
    }
    const w = 280;
    const h = 180;
    const pad = 18;
    const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, class: "lorenz" });
    const x = (p) => pad + (p / 100) * (w - pad * 2);
    const y = (s) => h - pad - (s / 100) * (h - pad * 2);
    svg.appendChild(
      svgEl("line", {
        x1: x(0),
        y1: y(0),
        x2: x(100),
        y2: y(100),
        stroke: viz().muted,
        "stroke-dasharray": "3 4",
        opacity: 0.5,
      })
    );
    svg.appendChild(
      svgEl("polyline", {
        points: pts.map((p) => `${x(p.p)},${y(p.share)}`).join(" "),
        fill: "none",
        stroke: viz().cat[0],
        "stroke-width": 2,
      })
    );
    const dots = [];
    pts.forEach((p) => {
      const vis = svgEl("circle", { cx: x(p.p), cy: y(p.share), r: 3, fill: viz().cat[0], opacity: 0 });
      const hit = svgEl("circle", { cx: x(p.p), cy: y(p.share), r: 9, fill: "transparent" });
      hit.style.cursor = "pointer";
      svg.appendChild(vis);
      svg.appendChild(hit);
      dots.push({ hit, vis, p });
    });
    clear(mount).appendChild(svg);
    const group = dots.map((d) => d.hit);
    dots.forEach(({ hit, vis, p }) => {
      liveItem(hit, mount, {
        html: () => ({
          head: `Dearest ${p.p}%`,
          total: typeof I18n !== "undefined" ? I18n.t("of_aed", { n: p.share }) : `${p.share}% of AED`,
        }),
        group,
      });
      const sync = () => vis.setAttribute("opacity", hit.classList.contains("is-on") || hit.classList.contains("is-hot") ? "1" : "0");
      hit.addEventListener("mouseenter", sync);
      hit.addEventListener("mouseleave", sync);
      hit.addEventListener("click", sync);
    });
  }

  function pairBars(mount, rows) {
    const items = rows || [];
    if (!items.length) {
      empty(mount);
      return;
    }
    const max = Math.max(1, ...items.flatMap((r) => [Number(r.sold) || 0, Number(r.unsold) || 0]));
    const list = node("ul", "pairs");
    items.forEach((row) => {
      const li = node("li", "pair-row");
      li.appendChild(node("span", "bar-label", row.label));
      const tracks = node("span", "pair-tracks");
      [["sold", row.sold], ["unsold", row.unsold]].forEach(([cls, v]) => {
        const t = node("span", "pair-track");
        const f = node("span", `pair-fill is-${cls}`);
        f.style.width = `${((Number(v) || 0) / max) * 100}%`;
        t.appendChild(f);
        tracks.appendChild(t);
      });
      li.appendChild(tracks);
      const val = node("span", "bar-value");
      val.appendChild(node("strong", null, count(row.sold)));
      val.appendChild(node("em", null, typeof I18n !== "undefined" ? I18n.t("unsold_n", { n: count(row.unsold) }) : `${count(row.unsold)} unsold`));
      li.appendChild(val);
      list.appendChild(li);
    });
    clear(mount).appendChild(list);
    const group = [...list.children];
    group.forEach((li, i) => {
      const row = items[i];
      liveItem(li, mount, {
        html: () => ({
          head: row.label,
          total: typeof I18n !== "undefined" ? I18n.t("sold_n", { n: count(row.sold) }) : `${count(row.sold)} sold`,
          sub: typeof I18n !== "undefined" ? I18n.t("unsold_n", { n: count(row.unsold) }) : `${count(row.unsold)} unsold`,
        }),
        group,
      });
    });
  }

  function groupedBars(mount, rows, opts = {}) {
    const items = rows || [];
    const keys = opts.keys || [];
    if (!items.length || keys.length < 2) {
      empty(mount);
      return;
    }
    const fmt = opts.format === "count" ? count : moneyShort;
    const max = Math.max(1, ...items.flatMap((r) => keys.map((k) => Number(r[k.id]) || 0)));
    const list = node("ul", "pairs grouped");
    if (opts.labelWidth) list.style.setProperty("--bar-label", opts.labelWidth);
    items.forEach((row) => {
      const li = node("li", "pair-row");
      li.appendChild(node("span", "bar-label", row.label));
      const tracks = node("span", "pair-tracks");
      keys.forEach((k, i) => {
        const t = node("span", "pair-track");
        const f = node("span", "pair-fill");
        f.style.background = k.color || seriesColor(null, null, i);
        f.style.width = `${((Number(row[k.id]) || 0) / max) * 100}%`;
        t.appendChild(f);
        tracks.appendChild(t);
      });
      li.appendChild(tracks);
      const val = node("span", "bar-value");
      val.appendChild(node("strong", null, fmt(row[keys[0].id])));
      if (opts.bothValues && keys[1]) val.appendChild(node("em", null, fmt(row[keys[1].id])));
      li.appendChild(val);
      list.appendChild(li);
    });
    clear(mount).appendChild(list);
    const group = [...list.children];
    group.forEach((li, i) => {
      const row = items[i];
      liveItem(li, mount, {
        html: () => ({
          head: row.label,
          rows: keys.map((k, ki) => ({
            swatch: k.color || seriesColor(null, null, ki),
            label: k.label,
            value: fmt(row[k.id]),
          })),
        }),
        group,
      });
    });
  }

  function funnel(mount, rows) {
    const items = (rows || []).filter((r) => Number(r.n) > 0);
    if (!items.length) {
      empty(mount);
      return;
    }
    const max = Math.max(...items.map((r) => Number(r.n) || 0));
    const wrap = node("div", "funnel");
    items.forEach((row) => {
      const step = node("div", "funnel-step");
      const inner = node("button", "funnel-inner");
      inner.type = "button";
      inner.style.width = `${Math.max(12, (Number(row.n) / max) * 100)}%`;
      inner.appendChild(node("strong", null, row.label));
      step.appendChild(inner);
      wrap.appendChild(step);
    });
    clear(mount).appendChild(wrap);
    const group = [...wrap.querySelectorAll(".funnel-inner")];
    group.forEach((inner, i) => {
      const row = items[i];
      liveItem(inner, mount, {
        html: () => ({
          head: row.label,
          total: sales(row.n),
          sub: saleAvg(row) ? moneyShort(saleAvg(row)) : "",
        }),
        group,
      });
    });
  }

  function scatter(mount, rows, opts = {}) {
    const items = (rows || []).filter((r) => Number(r.x) > 0 && Number(r.y) > 0);
    if (!items.length) {
      empty(mount);
      return;
    }
    const maxX = Math.max(...items.map((r) => Number(r.x)));
    const maxY = Math.max(...items.map((r) => Number(r.y)));
    const maxS = Math.max(1, ...items.map((r) => Number(r.size) || 1));
    const plot = node("div", "scatter");
    items.forEach((row, i) => {
      const d = node("button", "scatter-dot");
      d.type = "button";
      d.style.left = `${(Number(row.x) / maxX) * 86 + 6}%`;
      d.style.bottom = `${(Number(row.y) / maxY) * 78 + 8}%`;
      const r = 7 + (Math.sqrt(Number(row.size) || 1) / Math.sqrt(maxS)) * 16;
      d.style.width = `${r}px`;
      d.style.height = `${r}px`;
      d.style.background = seriesColor(null, null, i);
      plot.appendChild(d);
    });
    const axis = node("div", "scatter-axis");
    axis.appendChild(node("span", null, opts.xLabel || (typeof I18n !== "undefined" ? I18n.t("chart_volume") : "volume →")));
    axis.appendChild(node("span", null, opts.yLabel || (typeof I18n !== "undefined" ? I18n.t("chart_typical") : "↑ average sale")));
    plot.appendChild(axis);
    clear(mount).appendChild(plot);
    const group = [...plot.querySelectorAll(".scatter-dot")];
    group.forEach((d, i) => {
      const row = items[i];
      liveItem(d, mount, {
        html: () => ({
          head: row.label,
          total: moneyShort(row.y),
          sub: typeof I18n !== "undefined" ? I18n.t("n_sales", { n: count(row.x) }) : `${count(row.x)} sales`,
        }),
        group,
      });
    });
  }

  function bump(mount, data) {
    const keys = (data && data.keys) || [];
    const pts = (data && data.points) || [];
    if (keys.length < 2 || pts.length < 2) {
      empty(mount);
      return;
    }
    const field = "inc_value";
    const ranks = pts.map((p) => {
      const ordered = [...keys].sort((a, b) => (Number((p[field] || {})[b.id]) || 0) - (Number((p[field] || {})[a.id]) || 0));
      const map = {};
      ordered.forEach((k, i) => {
        map[k.id] = i + 1;
      });
      return map;
    });
    const w = 360;
    const h = 18 + keys.length * 22;
    const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, class: "bump" });
    const span = Math.max(pts.length - 1, 1);
    const series = [];
    keys.forEach((k, ki) => {
      const line = pts.map((p, i) => {
        const x = 28 + (i / span) * (w - 90);
        const y = 10 + ((ranks[i][k.id] || keys.length) - 1) * 22;
        return { x, y, p };
      });
      const color = seriesColor(null, null, ki);
      const vis = svgEl("polyline", {
        points: line.map((p) => `${p.x},${p.y}`).join(" "),
        fill: "none",
        stroke: color,
        "stroke-width": 2,
      });
      const hit = svgEl("polyline", {
        points: line.map((p) => `${p.x},${p.y}`).join(" "),
        fill: "none",
        stroke: "transparent",
        "stroke-width": 12,
      });
      hit.style.cursor = "pointer";
      svg.appendChild(vis);
      svg.appendChild(hit);
      const last = line[line.length - 1];
      const lab = svgEl("text", {
        x: last.x + 8,
        y: last.y + 4,
        fill: color,
        "font-size": 10,
        "font-family": "IBM Plex Mono, monospace",
      });
      lab.textContent = k.label;
      svg.appendChild(lab);
      series.push({ hit, vis, lab, k, line, color });
    });
    pts.forEach((p, i) => {
      const x = 28 + (i / span) * (w - 90);
      const t = svgEl("text", {
        x,
        y: h - 2,
        "text-anchor": "middle",
        fill: viz().muted,
        "font-size": 10,
        "font-family": "IBM Plex Mono, monospace",
      });
      t.textContent = p.label;
      svg.appendChild(t);
    });
    clear(mount).appendChild(svg);
    const group = series.map((s) => s.hit);
    series.forEach(({ hit, vis, lab, k, line }) => {
      liveItem(hit, mount, {
        html: () => ({
          head: k.label,
          rows: line.map((pt, i) => ({
            label: pts[i].label,
            value: `#${ranks[i][k.id]} · ${moneyShort((pts[i][field] || {})[k.id])}`,
          })),
        }),
        group,
      });
      const sync = () => {
        const off = hit.classList.contains("is-off");
        const on = hit.classList.contains("is-on") || hit.classList.contains("is-hot");
        vis.setAttribute("opacity", off ? "0.15" : "1");
        vis.setAttribute("stroke-width", on ? "3" : "2");
        lab.setAttribute("opacity", off ? "0.2" : "1");
      };
      hit.addEventListener("mouseenter", sync);
      hit.addEventListener("mouseleave", sync);
      hit.addEventListener("click", sync);
    });
  }

  function areaLine(mount, rows, opts = {}) {
    const items = rows || [];
    if (items.length < 2) {
      empty(mount);
      return;
    }
    const field = opts.field || "value";
    const vals = items.map((r) => Number(r[field]) || 0);
    const max = Math.max(1, ...vals);
    const w = 420;
    const h = 88;
    const pad = 8;
    const span = Math.max(items.length - 1, 1);
    const xy = items.map((r, i) => {
      const x = pad + (i / span) * (w - pad * 2);
      const y = pad + (1 - (Number(r[field]) || 0) / max) * (h - pad * 2);
      return { x, y, r };
    });
    const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, class: "area" });
    svg.appendChild(
      svgEl("polygon", {
        points: `${xy[0].x},${h - pad} ${xy.map((p) => `${p.x},${p.y}`).join(" ")} ${xy[xy.length - 1].x},${h - pad}`,
        fill: viz().cat[0], "fill-opacity": 0.12,
      })
    );
    svg.appendChild(
      svgEl("polyline", {
        points: xy.map((p) => `${p.x},${p.y}`).join(" "),
        fill: "none",
        stroke: viz().cat[0],
        "stroke-width": 2,
      })
    );
    const dots = [];
    xy.forEach((p) => {
      const vis = svgEl("circle", { cx: p.x, cy: p.y, r: 3, fill: viz().cat[0], opacity: 0 });
      const hit = svgEl("circle", { cx: p.x, cy: p.y, r: 9, fill: "transparent" });
      hit.style.cursor = "pointer";
      svg.appendChild(vis);
      svg.appendChild(hit);
      dots.push({ hit, vis, row: p.r });
    });
    const wrap = node("div", "spark-wrap");
    wrap.appendChild(svg);
    const axis = node("div", "spark-axis");
    const ticks = [items[0], items[Math.floor(items.length / 2)], items[items.length - 1]];
    ticks.forEach((r) => axis.appendChild(node("span", null, String(r.label || r.year || ""))));
    wrap.appendChild(axis);
    clear(mount).appendChild(wrap);
    const group = dots.map((d) => d.hit);
    dots.forEach(({ hit, vis, row }) => {
      liveItem(hit, mount, {
        html: () => ({
          head: String(row.label || row.year || ""),
          total: moneyShort(row[field]),
        }),
        group,
      });
      const sync = () => vis.setAttribute("opacity", hit.classList.contains("is-on") || hit.classList.contains("is-hot") ? "1" : "0");
      hit.addEventListener("mouseenter", sync);
      hit.addEventListener("mouseleave", sync);
      hit.addEventListener("click", sync);
    });
  }

  function waterfall(mount, rows) {
    const items = rows || [];
    if (!items.length) {
      empty(mount);
      return;
    }
    const max = Math.max(1, ...items.map((r) => Math.abs(Number(r.value) || 0)));
    const list = node("ul", "bars deltas has-neg");
    items.forEach((row) => {
      const val = Number(row.value) || 0;
      const li = node("li", "bar-row");
      li.appendChild(labelCell(row));
      const track = node("span", "bar-track");
      const fill = node("span", `bar-fill${val < 0 ? " is-neg" : ""}`);
      fill.style.width = `${(Math.abs(val) / max) * 50}%`;
      if (val < 0) fill.style.right = "50%";
      else fill.style.left = "50%";
      track.appendChild(fill);
      li.appendChild(track);
      const value = node("span", "bar-value");
      value.appendChild(node("strong", null, `${val >= 0 ? "+" : ""}${moneyShort(val)}`));
      if (row.n != null) value.appendChild(node("em", null, sales(row.n)));
      li.appendChild(value);
      list.appendChild(li);
    });
    clear(mount).appendChild(list);
    const group = [...list.children];
    group.forEach((li, i) => {
      const row = items[i];
      const val = Number(row.value) || 0;
      liveItem(li, mount, {
        html: () => ({
          head: row.label,
          total: `${val >= 0 ? "+" : ""}${moneyShort(val)}`,
          sub: row.n != null ? sales(row.n) : "",
        }),
        group,
      });
    });
  }

  function bulletList(mount, rows, opts = {}) {
    const items = (rows || []).filter((r) => Number(r.value) > 0);
    if (!items.length) {
      empty(mount);
      return;
    }
    const mark = Number(opts.mark) || Math.max(...items.map((r) => Number(r.value) || 0));
    const max = Math.max(mark, ...items.map((r) => Number(r.value) || 0));
    const list = node("ul", "bullets");
    items.forEach((row) => {
      const li = node("li", "bullet-row");
      li.appendChild(node("span", "bar-label", row.label));
      const track = node("span", "bullet-track");
      const fill = node("span", "bullet-fill");
      fill.style.width = `${((Number(row.value) || 0) / max) * 100}%`;
      const tick = node("span", "bullet-mark");
      tick.style.left = `${(mark / max) * 100}%`;
      track.appendChild(fill);
      track.appendChild(tick);
      li.appendChild(track);
      const val = node("span", "bar-value");
      val.appendChild(node("strong", null, moneyShort(row.value)));
      li.appendChild(val);
      list.appendChild(li);
    });
    clear(mount).appendChild(list);
    const group = [...list.children];
    group.forEach((li, i) => {
      const row = items[i];
      liveItem(li, mount, {
        html: () => ({
          head: row.label,
          total: moneyShort(row.value),
          sub: typeof I18n !== "undefined" ? I18n.t("file_typical", { money: moneyShort(mark) }) : `Average sale of the whole file ${moneyShort(mark)}`,
        }),
        group,
      });
    });
  }

  function rings(mount, rows) {
    const items = (rows || []).filter((r) => Number(r.pct) >= 0);
    if (!items.length) {
      empty(mount);
      return;
    }
    const wrap = node("div", "rings");
    items.forEach((row, i) => {
      const pct = Math.max(0, Math.min(100, Number(row.pct) || 0));
      const cell = node("button", "ring");
      cell.type = "button";
      const svg = svgEl("svg", { viewBox: "0 0 72 72" });
      svg.appendChild(
        svgEl("circle", {
          cx: 36,
          cy: 36,
          r: 28,
          fill: "none",
          stroke: viz().track,
          "stroke-width": 6,
        })
      );
      const c = 2 * Math.PI * 28;
      svg.appendChild(
        svgEl("circle", {
          cx: 36,
          cy: 36,
          r: 28,
          fill: "none",
          stroke: seriesColor(null, null, i),
          "stroke-width": 6,
          "stroke-dasharray": `${(pct / 100) * c} ${c}`,
          "stroke-linecap": "round",
          transform: "rotate(-90 36 36)",
        })
      );
      cell.appendChild(svg);
      cell.appendChild(node("strong", null, `${pct}%`));
      cell.appendChild(node("span", null, row.label));
      wrap.appendChild(cell);
    });
    clear(mount).appendChild(wrap);
    const group = [...wrap.children];
    group.forEach((cell, i) => {
      const row = items[i];
      liveItem(cell, mount, {
        html: () => ({
          head: row.label,
          total: `${Math.max(0, Math.min(100, Number(row.pct) || 0))}%`,
        }),
        group,
      });
    });
  }

  function matrixGrid(mount, data) {
    const rows = (data && data.rows) || [];
    const cols = (data && data.cols) || [];
    const cells = (data && data.cells) || [];
    if (!rows.length || !cols.length) {
      empty(mount);
      return;
    }
    const max = Math.max(1, Number(data.max) || 1);
    const wrap = node("div", "matrix");
    wrap.style.setProperty("--matrix-cols", String(cols.length));
    const head = node("div", "matrix-row");
    head.appendChild(node("span", "matrix-lab", data.row_title || ""));
    cols.forEach((c) => head.appendChild(node("span", "matrix-h", `${c}d`)));
    wrap.appendChild(head);
    const hits = [];
    rows.forEach((r) => {
      const line = node("div", "matrix-row");
      line.appendChild(node("span", "matrix-lab", r));
      cols.forEach((c) => {
        const hit = cells.find((x) => String(x.row) === String(r) && String(x.col) === String(c)) || { n: 0 };
        const cell = node("button", "matrix-cell");
        cell.type = "button";
        const n = Number(hit.n) || 0;
        const heat = n ? 0.08 + 0.82 * (n / max) : 0;
        cell.style.background = n ? `color-mix(in srgb, var(--viz-1) ${Math.round(heat * 100)}%, var(--viz-track))` : "var(--viz-track)";
        cell.style.color = heat > 0.7 && !isDash() ? "#ffffff" : viz().ink;
        cell.textContent = n ? count(n) : "";
        line.appendChild(cell);
        hits.push({ el: cell, r, c, hit, n });
      });
      wrap.appendChild(line);
    });
    clear(mount).appendChild(wrap);
    const group = hits.map((h) => h.el);
    hits.forEach(({ el, r, c, hit, n }) => {
      liveItem(el, mount, {
        html: () => ({
          head: typeof I18n !== "undefined" ? I18n.t("starts_with", { r, c }) : `Starts with ${r} · ${c} digits`,
          total: n ? sales(n) : typeof I18n !== "undefined" ? I18n.t("no_sales") : "No sales",
          sub: saleAvg(hit) ? (typeof I18n !== "undefined" ? I18n.t("typical_short", { money: moneyShort(saleAvg(hit)) }) : `average ${moneyShort(saleAvg(hit))}`) : "",
        }),
        group,
      });
    });
  }
  function moveLine(mount, points, opts = {}) {
    const items = points || [];
    if (!items.length) {
      empty(mount, opts.emptyText);
      return;
    }
    const vals = items.map((p) => Number(p.n) || 0);
    const max = Math.max(1, ...vals);
    const dense = items.length > 12;
    const w = 760;
    const h = 168;
    const padL = 44;
    const padR = 14;
    const padT = 30;
    const padB = 26;
    const span = Math.max(items.length - 1, 1);
    const xOf = (i) => padL + (i / span) * (w - padL - padR);
    const yOf = (v) => padT + (1 - (Number(v) || 0) / max) * (h - padT - padB);
    const xy = items.map((p, i) => ({ x: xOf(i), y: yOf(p.n), p }));
    const t = viz();
    const stroke = t.cat[0];
    const peak = t.accent;
    const grid = t.grid;
    const ink = t.muted;
    const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, class: "move-line", preserveAspectRatio: "xMidYMid meet" });
    [0, 1].forEach((step) => {
      const y = yOf(max * step);
      svg.appendChild(svgEl("line", { x1: padL, x2: w - padR, y1: y, y2: y, stroke: step === 0 ? t.axis : grid, "stroke-width": 1 }));
      const lab = svgEl("text", { x: padL - 8, y: y + 4, "text-anchor": "end", class: "move-axis" });
      lab.textContent = count(Math.round(max * step));
      svg.appendChild(lab);
    });
    // A flat wash of the line's colour under it, not a gradient.
    const area = `${xy[0].x},${yOf(0)} ${xy.map((p) => `${p.x},${p.y}`).join(" ")} ${xy[xy.length - 1].x},${yOf(0)}`;
    svg.appendChild(svgEl("polygon", { points: area, fill: stroke, "fill-opacity": isDash() ? 0.14 : 0.1 }));
    svg.appendChild(
      svgEl("polyline", {
        points: xy.map((p) => `${p.x},${p.y}`).join(" "),
        fill: "none",
        stroke,
        "stroke-width": 2,
        "stroke-linejoin": "round",
        "stroke-linecap": "round",
      })
    );
    const hits = [];
    xy.forEach((p) => {
      const hot = Boolean(p.p.peak);
      const dot = svgEl("circle", {
        cx: p.x,
        cy: p.y,
        r: hot ? 5.5 : dense ? 3 : 4,
        fill: hot ? peak : stroke,
        stroke: t.surface,
        "stroke-width": 2,
      });
      svg.appendChild(dot);
      if (hot && opts.peakLabel) {
        const badgeText = `${opts.peakLabel} · ${count(p.p.n)}`;
        const bw = Math.max(46, badgeText.length * 6.1 + 14);
        const bx = Math.min(Math.max(p.x - bw / 2, padL), w - padR - bw);
        const by = Math.max(p.y - 30, 2);
        svg.appendChild(svgEl("rect", { x: bx, y: by, width: bw, height: 17, rx: 8.5, fill: peak }));
        const tag = svgEl("text", { x: bx + bw / 2, y: by + 12, "text-anchor": "middle", class: "move-peak" });
        tag.textContent = badgeText;
        svg.appendChild(tag);
      } else if (opts.showValues && !dense) {
        const lab = svgEl("text", { x: p.x, y: p.y - 9, "text-anchor": "middle", class: "move-value" });
        lab.textContent = count(p.p.n);
        svg.appendChild(lab);
      }
      const lastDay = items[items.length - 1].day;
      const showLabel = !dense || p.p.day == null || p.p.day === 1 || p.p.day % 5 === 0 || p.p.day === lastDay;
      if (showLabel) {
        const lab = svgEl("text", { x: p.x, y: h - 8, "text-anchor": "middle", class: "move-axis" });
        lab.textContent = String(p.p.label || "");
        svg.appendChild(lab);
      }
      const hit = svgEl("circle", { cx: p.x, cy: p.y, r: 13, fill: "transparent" });
      hit.style.cursor = opts.onClick ? "pointer" : "default";
      svg.appendChild(hit);
      hits.push({ hit, row: p.p });
    });
    svg.querySelectorAll(".move-axis").forEach((el) => el.setAttribute("fill", ink));
    svg.querySelectorAll(".move-value").forEach((el) => el.setAttribute("fill", t.ink2));
    svg.querySelectorAll(".move-peak").forEach((el) => el.setAttribute("fill", t.accentInk));
    const wrap = node("div", "move-line-wrap");
    wrap.appendChild(svg);
    clear(mount).appendChild(wrap);
    const group = hits.map((h) => h.hit);
    hits.forEach(({ hit, row }) => {
      liveItem(hit, mount, {
        html: () => ({
          head: String(row.label || ""),
          total: count(row.n),
          sub: row.partialLabel || "",
        }),
        group,
        onClick: opts.onClick ? () => opts.onClick(row) : null,
      });
    });
  }

  function chartGrid(n) {
    return `<div class="dchart-grid" aria-hidden="true">${Array.from({ length: n }, () => "<i></i>").join("")}</div>`;
  }

  function colChart(mount, rows, opts) {
    if (!mount) return;
    const items = rows || [];
    if (!items.length) {
      empty(mount, opts.emptyText);
      return;
    }
    const max = Math.max(1, ...items.map((row) => Number(row.n) || 0));
    const h = opts.height || 220;
    const ticks = [max, Math.round(max * 0.75), Math.round(max * 0.5), Math.round(max * 0.25), 0];
    const plot = items.map((row) => {
      const n = Number(row.n) || 0;
      const pct = Math.max(n ? 4 : 0, Math.round((n / max) * 100));
      const pin = opts.hot && opts.hot(row) ? " is-pin" : "";
      return `<button type="button" class="dcol${pin}" data-id="${row.id || ""}"><span class="dcol-fill"><span class="dcol-val">${n.toLocaleString("en-AE")}</span><i style="height:${pct}%"></i></span><em>${row.label}</em>${row.sub ? `<small>${row.sub}</small>` : ""}</button>`;
    }).join("");
    mount.innerHTML = `<div class="dchart" style="--h:${h}px"><div class="dchart-y">${ticks.map((n) => `<span>${n.toLocaleString("en-AE")}</span>`).join("")}</div><div class="dchart-stage">${chartGrid(5)}<div class="dchart-plot">${plot}</div></div></div>`;
    const chart = mount.querySelector(".dchart");
    mount.querySelectorAll(".dcol").forEach((btn) => {
      const row = items.find((item) => String(item.id) === btn.dataset.id);
      liveItem(btn, mount, {
        html: () => ({
          head: row.head || [row.label, row.sub].filter(Boolean).join(" "),
          total: count(row.n),
          sub: opts.unit || "",
          hint: opts.hint || "",
        }),
        hoverRoot: chart,
        onEnter: opts.onHover ? () => opts.onHover(row) : null,
        onLeave: opts.onLeave || null,
        onClick: opts.onClick ? () => opts.onClick(row) : null,
      });
    });
  }

  let measureCtx = null;
  /** Width of a label as the chart draws it (Manrope 600), so axis text is fitted, not guessed. */
  function textWidth(txt, size, weight = 600) {
    try {
      if (!measureCtx) measureCtx = document.createElement("canvas").getContext("2d");
      measureCtx.font = `${weight} ${size}px Manrope, "IBM Plex Sans", sans-serif`;
      return measureCtx.measureText(String(txt || "")).width;
    } catch (e) {
      return String(txt || "").length * size * 0.6;
    }
  }

  function niceMax(n) {
    const v = Math.max(Number(n) || 0, 1);
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    const m = v / p;
    const nice = m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10;
    return nice * p;
  }

  /** A top for the axis made of `steps` clean steps (0 / 40m / 80m ...), never below the data. */
  function niceScale(n, steps = 4) {
    const v = Math.max(Number(n) || 0, 1);
    const raw = v / steps;
    const p = Math.pow(10, Math.floor(Math.log10(raw)));
    const m = raw / p;
    const nice = m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10;
    let step = nice * p;
    if (step * steps < v) step = (nice === 2.5 ? 5 : nice * 2) * p;
    // whole numbers for small counts (a step of 2.5 sales reads oddly)
    if (step < 1) step = 1;
    else if (step % 1 !== 0) step = Math.ceil(step);
    return { max: step * steps, step };
  }

  function shortCount(n) {
    const v = Math.abs(Number(n) || 0);
    const fmt = (x) => String(parseFloat(x.toFixed(2)));
    if (v >= 1e6) return `${fmt(v / 1e6)}M`;
    if (v >= 1000) return `${fmt(v / 1000)}k`;
    return count(n);
  }

  function roundBar(x, y, w, h, r) {
    const height = Math.max(h, 0);
    const rr = Math.min(r, w / 2, height);
    if (height <= 0) return "";
    return `M ${x} ${y + height} L ${x} ${y + rr} Q ${x} ${y} ${x + rr} ${y} L ${x + w - rr} ${y} Q ${x + w} ${y} ${x + w} ${y + rr} L ${x + w} ${y + height} Z`;
  }

  function axisParts(label) {
    const raw = String(label || "");
    const m = raw.match(/^(.*)\s+\(([^)]+)\)$/);
    return m ? { main: m[1], code: m[2] } : { main: raw, code: "" };
  }

  function comboCols(mount, rows, opts = {}) {
    if (!mount) return;
    const items = rows || [];
    const has = items.some((row) => Number(row.n) > 0 || Number(row.line) > 0);
    if (!items.length || !has) {
      empty(mount, opts.emptyText);
      return;
    }
    // One axis only. An optional line rides the bars' own scale; there is never a second y-scale.
    const dual = Boolean(opts.dual) && items.some((row) => row.line != null);
    const peakN = Math.max(1, ...items.map((row) => Number(row.n) || 0), ...(dual ? items.map((row) => Number(row.line) || 0) : []));
    const scale = niceScale(peakN, 4);
    const barMax = scale.max;
    const drawn = items.reduce((sum, row) => sum + (Number(row.n) || 0), 0);
    const total = Number(opts.totalN) > 0 ? Number(opts.totalN) : drawn;
    const t = viz();
    const barColor = t.cat[0];
    const lineColor = t.accent;
    const n = items.length;
    const dense = n >= 12;
    const W = Math.max(240, Math.round(mount.getBoundingClientRect().width) || 560);
    const padL = 46;
    const padR = 12;
    const plotW = W - padL - padR;
    const slot = plotW / Math.max(n, 1);
    const parts = items.map((row) => axisParts(row.label));
    const coded = parts.some((p) => p.code);
    // Labels stay level: measured, a step smaller when slots are narrow, and clipped (full name in the tip) before any slant.
    const widest = (size) => Math.max(0, ...parts.map((p) => textWidth(p.main, size)));
    const xFont = widest(12) <= slot - 4 ? 12 : widest(11) <= slot - 4 ? 11 : 10;
    const room = slot - 2;
    // A label a little too wide is drawn whole and gently condensed to its slot; only a much wider one is clipped.
    const clip = (txt) => {
      const s = String(txt || "");
      if (textWidth(s, xFont) <= room || textWidth(s, xFont) * 0.72 <= room) return s;
      let cut = s;
      while (cut.length > 1 && textWidth(cut + "…", xFont) > room) cut = cut.slice(0, -1);
      return cut + "…";
    };
    const squeeze = (el, txt) => {
      const w = textWidth(txt, xFont);
      if (w > room && w * 0.72 <= room) {
        el.setAttribute("textLength", String(Math.max(4, room)));
        el.setAttribute("lengthAdjust", "spacingAndGlyphs");
      }
    };
    const padT = 18;
    const padB = coded ? 46 : 30;
    const H = coded ? 246 : 232;
    const plotH = H - padT - padB;
    const barW = Math.min(dense ? 16 : 24, Math.max(8, slot * 0.56));
    const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const yBar = (v) => padT + (1 - (Number(v) || 0) / barMax) * plotH;
    const xAt = (i) => padL + (i + 0.5) * slot;
    const wrap = node("div", "combo-cols");
    wrap.style.setProperty("--combo-ar", `${W} / ${H}`);
    if (opts.barName || (dual && opts.lineName)) {
      // One series: its name as a quiet caption, not a legend box.
      const legend = node("div", "combo-legend");
      if (opts.barName) {
        const bit = node("span", "combo-key");
        if (dual) bit.appendChild(node("i", "is-bar"));
        bit.appendChild(document.createTextNode(opts.barName));
        legend.appendChild(bit);
      }
      if (dual && opts.lineName) {
        const bit = node("span", "combo-key");
        bit.appendChild(node("i", "is-line"));
        bit.appendChild(document.createTextNode(opts.lineName));
        legend.appendChild(bit);
      }
      wrap.appendChild(legend);
    }
    const svg = svgEl("svg", {
      class: "combo-svg",
      viewBox: `0 0 ${W} ${H}`,
      preserveAspectRatio: "xMidYMid meet",
    });
    [1, 0.75, 0.5, 0.25].forEach((step) => {
      const y = padT + (1 - step) * plotH;
      svg.appendChild(svgEl("line", { x1: padL, x2: W - padR, y1: y, y2: y, stroke: t.grid, "stroke-width": 1 }));
      svg.appendChild(
        svgEl("text", {
          x: padL - 8,
          y: y + 4,
          "text-anchor": "end",
          class: "combo-axis",
          fill: t.muted,
          "font-size": "11",
        }, shortCount(Math.round(barMax * step)))
      );
    });
    const baseY = padT + plotH;
    svg.appendChild(
      svgEl("line", {
        x1: padL,
        x2: W - padR,
        y1: baseY,
        y2: baseY,
        stroke: t.axis,
        "stroke-width": 1,
        class: "combo-base",
      })
    );
    const maxI = items.reduce((best, row, i) => ((Number(row.n) || 0) > (Number(items[best].n) || 0) ? i : best), 0);
    // Every cap gets its value only when the values fit side by side; otherwise just the tallest bar.
    const valuesFit = !dense && Math.max(0, ...items.map((row) => textWidth(shortCount(row.n), 11, 700))) <= slot - 6;
    items.forEach((row, i) => {
      const h = Math.max(0, baseY - yBar(row.n));
      const x = xAt(i) - barW / 2;
      const d = roundBar(x, yBar(row.n), barW, h, Math.min(4, barW / 2));
      if (!d) return;
      const bar = svgEl("path", { d, fill: barColor, class: "combo-bar", "data-i": String(i) });
      if (!reduce) bar.style.animationDelay = `${Math.min(i * 18, 280)}ms`;
      svg.appendChild(bar);
    });
    if (dual) {
      const pts = items.map((row, i) => ({ x: xAt(i), y: yBar(row.line) }));
      const lineD = curvePath(pts);
      if (lineD) {
        svg.appendChild(
          svgEl("path", {
            d: lineD,
            fill: "none",
            stroke: lineColor,
            "stroke-width": "2",
            "stroke-linejoin": "round",
            "stroke-linecap": "round",
            class: "combo-line",
          })
        );
      }
      pts.forEach((p, i) => {
        const dot = svgEl("circle", {
          cx: p.x,
          cy: p.y,
          r: dense ? "3.5" : "4",
          fill: lineColor,
          stroke: t.surface,
          "stroke-width": "2",
          class: "combo-dot",
          "data-i": String(i),
        });
        if (!reduce) dot.style.animationDelay = `${0.42 + Math.min(i * 0.025, 0.28)}s`;
        svg.appendChild(dot);
      });
    }
    items.forEach((row, i) => {
      const x = xAt(i);
      const bit = parts[i];
      const y = baseY + (coded ? 15 : 18);
      const lab = svgEl("text", {
        x,
        y,
        "text-anchor": "middle",
        class: "combo-axis combo-x",
        fill: t.muted,
        "font-size": String(xFont),
        style: `font-size:${xFont}px`,
        "font-weight": "600",
        "data-i": String(i),
      });
      if (!bit.code) {
        lab.textContent = clip(row.label);
        squeeze(lab, lab.textContent);
      } else {
        lab.appendChild(svgEl("tspan", { x, dy: "0" }, clip(bit.main)));
        lab.appendChild(svgEl("tspan", { x, dy: "13", class: "combo-x-code", "font-size": "10", "font-weight": "700" }, clip(bit.code)));
      }
      svg.appendChild(lab);
      svg.appendChild(
        svgEl("line", {
          x1: x,
          x2: x,
          y1: padT,
          y2: baseY,
          class: "combo-guide",
          "data-i": String(i),
        })
      );
      // Values ride the caps: all of them when there are few bars, only the tallest when the chart is busy.
      const shown = valuesFit || i === maxI;
      svg.appendChild(
        svgEl("text", {
          x,
          y: Math.max(padT + 9, yBar(row.n) - 7),
          "text-anchor": "middle",
          class: `combo-val${shown ? " is-shown" : ""}`,
          "data-i": String(i),
          fill: t.ink2,
          "font-size": dense ? "10" : "11",
          style: `font-size:${dense ? 10 : 11}px`,
          "font-weight": "700",
        }, shortCount(row.n))
      );
      svg.appendChild(
        svgEl("rect", {
          x: padL + i * slot,
          y: padT,
          width: slot,
          height: plotH + Math.min(padB, 28),
          fill: "transparent",
          class: "combo-hit",
          "data-i": String(i),
        })
      );
    });
    if (reduce) svg.classList.add("is-static");
    wrap.appendChild(svg);
    clear(mount).appendChild(wrap);
    if (!reduce) {
      svg.querySelectorAll(".combo-line").forEach((p) => {
        try {
          const len = p.getTotalLength();
          p.style.strokeDasharray = String(len);
          p.style.strokeDashoffset = String(len);
        } catch (err) {}
      });
      requestAnimationFrame(() => {
        svg.querySelectorAll(".combo-line").forEach((p) => {
          p.style.transition = "stroke-dashoffset 0.65s cubic-bezier(.22,.8,.2,1) 0.18s";
          p.style.strokeDashoffset = "0";
        });
      });
    }
    svg.querySelectorAll(".combo-hit").forEach((hit) => {
      const i = Number(hit.getAttribute("data-i"));
      const row = items[i];
      const share = total ? Math.round((Number(row.n) / total) * 100) : 0;
      liveItem(hit, mount, {
        html: () => {
          const tip = {
            head: row.head || row.label,
            total: count(row.n),
            sub: opts.barName || opts.unit || "",
            hint: typeof opts.ofTotal === "function" ? opts.ofTotal(share) : opts.hint || "",
          };
          if (dual) {
            tip.rows = [
              { swatch: barColor, label: opts.barName || "", value: count(row.n) },
              { swatch: lineColor, label: opts.lineName || "", value: count(row.line) },
            ];
            tip.total = "";
            tip.sub = "";
          }
          return tip;
        },
        hoverRoot: wrap,
        onEnter: () => {
          wrap.querySelectorAll(`[data-i="${i}"]`).forEach((el) => el.classList.add("is-hot"));
          if (typeof opts.onHover === "function") opts.onHover(row);
        },
        onLeave: () => {
          wrap.querySelectorAll(`[data-i="${i}"]`).forEach((el) => el.classList.remove("is-hot"));
          if (typeof opts.onLeave === "function") opts.onLeave(row);
        },
        onClick: opts.onClick ? () => opts.onClick(row) : null,
      });
    });
  }

  function groupCols(mount, rows, opts) {
    if (!mount) return;
    const items = rows || [];
    if (!items.length) {
      empty(mount, opts.emptyText);
      return;
    }
    const max = Math.max(1, ...items.flatMap((row) => [Number(row.a) || 0, Number(row.b) || 0]));
    const h = opts.height || 200;
    const ticks = [max, Math.round(max * 0.75), Math.round(max * 0.5), Math.round(max * 0.25), 0];
    const plot = items.map((row) => {
      const a = Number(row.a) || 0;
      const b = Number(row.b) || 0;
      const ha = Math.max(a ? 4 : 0, Math.round((a / max) * 100));
      const hb = Math.max(b ? 4 : 0, Math.round((b / max) * 100));
      const on = opts.active != null && String(opts.active) === String(row.id) ? " is-on" : "";
      return `<button type="button" class="cluster${on}" data-id="${row.id}"><span class="pair"><span class="bar"><b>${a.toLocaleString("en-AE")}</b><i class="pair-stock" style="height:${ha}%"></i></span><span class="bar"><b>${b.toLocaleString("en-AE")}</b><i class="pair-grants" style="height:${hb}%"></i></span></span><em>${row.label}</em></button>`;
    }).join("");
    mount.innerHTML = `<div class="dchart" style="--h:${h}px"><div class="dchart-y">${ticks.map((n) => `<span>${n.toLocaleString("en-AE")}</span>`).join("")}</div><div class="dchart-stage">${chartGrid(5)}<div class="dchart-plot">${plot}</div></div></div>`;
    const chart = mount.querySelector(".dchart");
    mount.querySelectorAll(".cluster").forEach((btn) => {
      const row = items.find((item) => String(item.id) === btn.dataset.id);
      liveItem(btn, mount, {
        html: () => ({
          head: row.head || row.label,
          rows: [
            { swatch: viz().cat[0], label: opts.aName || "A", value: count(row.a) },
            { swatch: viz().cat[1], label: opts.bName || "B", value: count(row.b) },
          ],
          hint: opts.hint || "",
        }),
        hoverRoot: chart,
        onEnter: opts.onHover ? () => opts.onHover(row) : null,
        onLeave: opts.onLeave || null,
        onClick: opts.onClick ? () => opts.onClick(row) : null,
      });
    });
  }

  function slopeMonths(mount, rows, opts) {
    const years = opts.years || [];
    const colors = yearColors(years);
    const vals = rows.flatMap((row) => years.map((y) => Number((row.years || {})[String(y)] || (row.years || {})[y]) || 0));
    const max = niceScale(Math.max(1, ...vals), 4).max;
    const h = 220;
    const ticks = [max, Math.round(max * 0.75), Math.round(max * 0.5), Math.round(max * 0.25), 0];
    const legend = years.map((year, i) => `<span class="year-key"><i style="background:${colors[i % colors.length]}"></i>${year}</span>`).join("");
    const cols = Math.max(rows.length, 1);
    const body = rows.map((row) => {
      const bars = years.map((year, i) => {
        const n = Number((row.years || {})[String(year)] || (row.years || {})[year]) || 0;
        const pct = Math.max(n ? 4 : 0, Math.round((n / max) * 100));
        return `<i style="height:${pct}%;background:${colors[i % colors.length]}"></i>`;
      }).join("");
      const pin = !opts.plain && row.month === opts.hot ? " is-pin" : "";
      const name = opts.monthName ? opts.monthName(row.month) : String(row.month);
      const pct = !opts.plain && row.pct != null ? `${row.pct > 0 ? "+" : ""}${row.pct}%` : "";
      const flag = !opts.plain && row.month === opts.hot ? `<b class="hot-flag">${opts.hotLabel || "Highest change"}</b>` : "";
      return `<button type="button" class="month-bars${pin}" data-month="${row.month}"><span class="month-bars-plot">${bars}</span>${flag}<em>${name}</em>${pct ? `<small class="month-pct">${pct}</small>` : ""}</button>`;
    }).join("");
    mount.innerHTML = `<div class="month-legend">${legend}</div><div class="dchart" style="--h:${h}px"><div class="dchart-y">${ticks.map((n) => `<span>${n.toLocaleString("en-AE")}</span>`).join("")}</div><div class="dchart-stage">${chartGrid(5)}<div class="month-bars-row" style="--cols:${cols}">${body}</div></div></div>`;
    const chart = mount.querySelector(".dchart");
    mount.querySelectorAll(".month-bars").forEach((btn) => {
      const row = rows.find((item) => Number(item.month) === Number(btn.dataset.month));
      liveItem(btn, mount, {
        html: () => {
          const yearRows = years.map((year, i) => {
            const n = Number((row.years || {})[String(year)] || (row.years || {})[year]) || 0;
            return { swatch: colors[i % colors.length], label: String(year), value: count(n) };
          });
          const totalN = years.reduce((s, year) => s + (Number((row.years || {})[String(year)] || (row.years || {})[year]) || 0), 0);
          return {
            head: opts.monthName ? opts.monthName(row.month) : String(row.month),
            total: count(totalN),
            sub: opts.plain || row.pct == null ? "" : `${row.pct > 0 ? "+" : ""}${row.pct}%`,
            rows: yearRows,
          };
        },
        hoverRoot: chart,
        onEnter: opts.onHover ? () => opts.onHover(Number(btn.dataset.month)) : null,
      });
    });
  }

  function overlapDiscs(mount, overlap, opts) {
    const items = [
      { id: "stock", n: overlap.on_stock || 0, label: opts.stock },
      { id: "grant", n: overlap.granted || 0, label: opts.grant },
      { id: "auction", n: overlap.auction || 0, label: opts.auction },
    ];
    mount.innerHTML = `<div class="venn">${items.map((item, i) => `<button type="button" class="venn-item" data-disc="${item.id}"><i class="venn-bubble venn-${i}"></i><b>${Number(item.n).toLocaleString("en-AE")}</b><span>${item.label}</span></button>`).join("")}<p class="disc-only">${opts.only}: <b>${Number(overlap.none_of_three || 0).toLocaleString("en-AE")}</b></p></div>`;
    mount.querySelectorAll("[data-disc]").forEach((btn) => {
      const item = items.find((row) => row.id === btn.dataset.disc);
      liveItem(btn, mount, {
        html: () => ({ head: item.label, total: count(item.n) }),
        onClick: opts.onClick ? () => opts.onClick(btn.dataset.disc) : null,
      });
    });
  }

  function moveTail(mount, rows, opts) {
    const max = Math.max(1, ...rows.map((row) => row.n));
    mount.innerHTML = `<div class="hbar-list">${rows.map((row) => {
      const w = Math.max(4, Math.round((row.n / max) * 100));
      const label = row.label || row.moves;
      const share = row.pct == null || !opts.ofTotal ? "" : `<small>${opts.ofTotal(row.pct)}</small>`;
      return `<button type="button" class="hbar${opts.on === row.moves ? " is-on" : ""}" data-moves="${row.moves}"><span>${label}</span><i><b style="width:${w}%"></b></i><em>${Number(row.n || 0).toLocaleString("en-AE")}${share}</em></button>`;
    }).join("")}</div>`;
    const list = mount.querySelector(".hbar-list");
    mount.querySelectorAll("[data-moves]").forEach((btn) => {
      const row = rows.find((item) => String(item.moves) === btn.dataset.moves);
      liveItem(btn, mount, {
        html: () => ({
          head: opts.headOf ? opts.headOf(row) : (row.label || String(row.moves)),
          total: count(row.n),
          sub: row.pct != null && opts.ofTotal ? opts.ofTotal(row.pct) : "",
          hint: opts.hint || "",
        }),
        hoverRoot: list,
        onClick: opts.onClick ? () => opts.onClick(Number(btn.dataset.moves)) : null,
      });
    });
  }

  function channelFields(mount, live, elec, opts) {
    const priceMax = Math.max(saleAvg(live), saleAvg(elec), 1);
    const field = (id, row, name) => {
      const width = Math.max(8, Math.round(100 * (saleAvg(row) / priceMax)));
      return `<button type="button" class="channel-card${opts.on === id ? " is-on" : ""}" data-field="${id}"><span>${name}</span><strong>${opts.money(saleAvg(row))}</strong><em>${Number(row.n || 0).toLocaleString("en-AE")} ${opts.sales || ""}</em><span class="meter"><i style="width:${width}%;background:${seriesColor("channel", id)}"></i></span></button>`;
    };
    mount.innerHTML = `<div class="channel-pair">${field("live", live, opts.live)}${field("electronic", elec, opts.electronic)}</div>`;
    const pair = mount.querySelector(".channel-pair");
    mount.querySelectorAll("[data-field]").forEach((btn) => {
      const id = btn.dataset.field;
      const row = id === "live" ? live : elec;
      const name = id === "live" ? opts.live : opts.electronic;
      liveItem(btn, mount, {
        html: () => ({
          head: name,
          total: opts.money(saleAvg(row)),
          sub: `${count(row.n)} ${opts.sales || ""}`.trim(),
          hint: opts.hint || "",
        }),
        hoverRoot: pair,
        onClick: opts.onClick ? () => opts.onClick(id) : null,
      });
    });
  }

  function digitPlates(mount, rows, opts) {
    mount.innerHTML = `<div class="plate-row">${rows.map((row) => {
      const kicker = opts.digitsLabel ? `<span class="plate-kicker">${opts.digitsLabel(row.digits)}</span>` : "";
      const sales = opts.sales ? ` ${opts.sales}` : "";
      const selected = opts.on === String(row.digits);
      const range = selected && row.high != null && row.low != null && opts.range
        ? `<span class="plate-range">${opts.range(row)}</span>`
        : "";
      return `<button type="button" class="plate-stat${selected ? " is-on" : ""}" data-digits="${row.digits}">${kicker}${opts.face(row)}<b>${opts.money(saleAvg(row))}</b>${range}<em>${Number(row.n || 0).toLocaleString("en-AE")}${sales}</em></button>`;
    }).join("")}</div>`;
    const rowWrap = mount.querySelector(".plate-row");
    mount.querySelectorAll("[data-digits]").forEach((btn) => {
      const row = rows.find((item) => String(item.digits) === btn.dataset.digits);
      liveItem(btn, mount, {
        html: () => ({
          head: opts.digitsLabel ? opts.digitsLabel(row.digits) : String(row.digits),
          total: opts.money(saleAvg(row)),
          sub: [
            opts.range && row.high != null && row.low != null ? String(opts.range(row)).replace(/<br\s*\/?>/gi, " · ") : "",
            `${count(row.n)}${opts.sales ? " " + opts.sales : ""}`.trim(),
          ].filter(Boolean).join(" · "),
        }),
        hoverRoot: rowWrap,
        onClick: opts.onClick ? () => opts.onClick(btn.dataset.digits) : null,
      });
    });
  }

  function patternPlates(mount, rows, opts) {
    mount.innerHTML = `<div class="plate-row pattern-row">${rows.map((row) => {
      const sales = opts.sales ? ` ${opts.sales}` : "";
      return `<button type="button" class="plate-stat${opts.on === row.id ? " is-on" : ""}" data-pat="${row.id}"><span class="plate-kicker">${row.label}</span>${opts.face(row)}<b class="lift">${opts.money(row.lift)}</b><em>${Number(row.n || 0).toLocaleString("en-AE")}${sales}</em></button>`;
    }).join("")}</div>`;
    const rowWrap = mount.querySelector(".plate-row");
    mount.querySelectorAll("[data-pat]").forEach((btn) => {
      const row = rows.find((item) => item.id === btn.dataset.pat);
      liveItem(btn, mount, {
        html: () => ({
          head: row.label,
          total: opts.money(row.lift),
          sub: `${count(row.n)}${opts.sales ? " " + opts.sales : ""}`.trim(),
          hint: opts.hint || "",
        }),
        hoverRoot: rowWrap,
        onClick: opts.onClick ? () => opts.onClick(btn.dataset.pat) : null,
      });
    });
  }

  function sharePct(n, total) {
    if (!total) return "0%";
    const p = (Number(n) / Number(total)) * 100;
    if (p > 0 && p < 1) return "<1%";
    return `${Math.round(p)}%`;
  }

  function sliceBars(mount, spec, opts = {}) {
    if (!mount) return;
    const rows = ((spec && spec.rows) || []).slice().sort((a, b) => (Number(b.n) || 0) - (Number(a.n) || 0));
    const total = Number(spec.total) || rows.reduce((sum, row) => sum + (Number(row.n) || 0), 0);
    const color = opts.color || viz().cat[0];
    const wrap = node("div", `slicebars${opts.grant || color === "#2563eb" ? " is-grant" : ""}`);
    const banner = node("div", "slice-banner");
    if (spec.kicker) banner.appendChild(node("p", "slice-kicker", spec.kicker));
    if (spec.title) banner.appendChild(node("p", "slice-title", spec.title));
    if (spec.note) banner.appendChild(node("p", "slice-note", spec.note));
    wrap.appendChild(banner);
    if (!rows.length || !total) {
      wrap.appendChild(node("p", "slice-empty", spec.empty || ""));
      clear(mount).appendChild(wrap);
      return;
    }
    const max = Math.max(1, ...rows.map((row) => Number(row.n) || 0));
    const list = node("div", "slice-list");
    rows.forEach((row) => {
      const n = Number(row.n) || 0;
      const share = sharePct(n, total);
      const item = node("div", "slice-row");
      item.appendChild(node("span", "slice-lab", row.label));
      item.appendChild(node("span", "slice-n", count(n)));
      item.appendChild(node("span", "slice-pct", share));
      const track = node("span", "slice-track");
      const fill = node("i");
      fill.style.width = `${Math.max(n ? 4 : 0, Math.round((n / max) * 100))}%`;
      fill.style.background = color;
      track.appendChild(fill);
      item.appendChild(track);
      liveItem(item, mount, {
        html: () => ({
          head: [spec.title, row.label].filter(Boolean).join(" · "),
          total: count(n),
          sub: share,
          hint: spec.hint || opts.hint || "",
        }),
      });
      list.appendChild(item);
    });
    wrap.appendChild(list);
    clear(mount).appendChild(wrap);
  }

  function grantArea(mount, rows, opts = {}) {
    if (!mount) return;
    const items = rows || [];
    if (items.length < 2) {
      empty(mount, opts.emptyText);
      return;
    }
    const vals = items.map((row) => Number(row.n) || 0);
    const peakV = Math.max(1, ...vals);
    const max = niceScale(peakV, 2).max;
    const w = 720;
    const h = 196;
    const padL = 64;
    const padR = 16;
    const padT = 28;
    const padB = 14;
    const span = Math.max(items.length - 1, 1);
    const xOf = (i) => padL + (i / span) * (w - padL - padR);
    const yOf = (v) => padT + (1 - (Number(v) || 0) / max) * (h - padT - padB);
    const pts = items.map((row, i) => ({ x: xOf(i), y: yOf(row.n), row }));
    const t = viz();
    const teal = t.cat[0];
    const grid = t.grid;
    const ink = t.muted;
    const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, class: "garea-svg", preserveAspectRatio: "xMidYMid meet" });
    [1, 0.5, 0].forEach((step) => {
      const y = yOf(max * step);
      svg.appendChild(svgEl("line", { x1: padL, x2: w - padR, y1: y, y2: y, stroke: step === 0 ? t.axis : grid, "stroke-width": 1 }));
      const lab = svgEl("text", { x: padL - 8, y: y + 4, "text-anchor": "end", class: "garea-axis" });
      lab.textContent = count(Math.round(max * step));
      svg.appendChild(lab);
    });
    const line = curvePath(pts);
    const y0 = yOf(0);
    svg.appendChild(svgEl("path", {
      d: `${line} L ${pts[pts.length - 1].x} ${y0} L ${pts[0].x} ${y0} Z`,
      fill: teal,
      "fill-opacity": isDash() ? 0.14 : 0.1,
    }));
    svg.appendChild(svgEl("path", {
      d: line,
      fill: "none",
      stroke: teal,
      "stroke-width": 2,
      "stroke-linejoin": "round",
      "stroke-linecap": "round",
    }));
    const guide = svgEl("line", {
      x1: pts[0].x, x2: pts[0].x, y1: padT, y2: y0,
      stroke: t.axis, "stroke-width": 1, opacity: 0, class: "garea-guide",
    });
    svg.appendChild(guide);
    const gap = Math.max(18, (w - padL - padR) / items.length);
    const hits = [];
    pts.forEach((p) => {
      const pin = Boolean(opts.hot && opts.hot(p.row));
      const dot = svgEl("circle", {
        cx: p.x,
        cy: p.y,
        r: pin ? 5.5 : 4,
        fill: pin ? t.accent : teal,
        stroke: t.surface,
        "stroke-width": 2,
        class: pin ? "garea-dot is-pin" : "garea-dot",
      });
      svg.appendChild(dot);
      const hit = svgEl("rect", {
        x: p.x - gap / 2,
        y: 8,
        width: gap,
        height: h - 16,
        fill: "transparent",
      });
      hit.style.cursor = "pointer";
      svg.appendChild(hit);
      hits.push({ hit, row: p.row, x: p.x, dot });
    });
    svg.querySelectorAll(".garea-axis").forEach((el) => el.setAttribute("fill", ink));
    const nCols = items.length;
    const years = [];
    items.forEach((row) => {
      const y = String(row.sub || row.year || "");
      const last = years[years.length - 1];
      if (!y) return;
      if (!last || last.y !== y) years.push({ y, n: 1 });
      else last.n += 1;
    });
    const yearRow = node("div", "garea-years");
    years.forEach((g) => {
      const lab = node("span", "garea-year", g.y);
      lab.style.gridColumn = `span ${g.n}`;
      yearRow.appendChild(lab);
    });
    const strip = node("div", "garea-strip");
    const maxN = peakV;
    items.forEach((row) => {
      const n = Number(row.n) || 0;
      const heat = n ? 0.14 + 0.86 * (n / maxN) : 0.06;
      const btn = node("button", `garea-cell${opts.hot && opts.hot(row) ? " is-pin" : ""}`);
      btn.type = "button";
      btn.dataset.id = String(row.id || `${row.year}-${row.month}`);
      // One emerald, deeper where the month is busier (sequential: one hue, light to dark).
      btn.style.background = n ? `color-mix(in srgb, var(--viz-1) ${Math.round(heat * 100)}%, var(--viz-track))` : "var(--viz-track)";
      btn.style.color = !isDash() && heat > 0.7 ? "#ffffff" : t.ink;
      const year = String(row.sub || row.year || "");
      const yy = year.slice(-2);
      const full = row.head || [row.label, year].filter(Boolean).join(" ");
      btn.title = full;
      btn.setAttribute("aria-label", full);
      btn.innerHTML = yy ? `${row.label}<small>${yy}</small>` : row.label;
      strip.appendChild(btn);
    });
    const axisX = node("div", "garea-axis-x");
    axisX.style.setProperty("--garea-n", String(nCols));
    if (years.length) axisX.appendChild(yearRow);
    axisX.appendChild(strip);
    const wrap = node("div", "garea");
    wrap.appendChild(svg);
    wrap.appendChild(axisX);
    clear(mount).appendChild(wrap);
    const cells = [...strip.children];
    const markDot = (dot, on, pin) => {
      dot.setAttribute("r", on || pin ? "5.5" : "3.4");
      dot.setAttribute("stroke-width", on || pin ? "2.4" : "1.5");
    };
    const bind = (el, row, extra) => {
      liveItem(el, mount, {
        html: () => ({
          head: row.head || [row.label, row.sub].filter(Boolean).join(" "),
          total: count(row.n),
          sub: opts.unit || "",
          hint: opts.hint || "",
        }),
        hoverRoot: wrap,
        onEnter: () => {
          const id = String(row.id || `${row.year}-${row.month}`);
          cells.forEach((cell) => cell.classList.toggle("is-hot", cell.dataset.id === id));
          hits.forEach((h) => {
            const hid = String(h.row.id || `${h.row.year}-${h.row.month}`);
            markDot(h.dot, hid === id, Boolean(opts.hot && opts.hot(h.row)));
          });
          if (extra && extra.x != null) {
            guide.setAttribute("x1", extra.x);
            guide.setAttribute("x2", extra.x);
            guide.setAttribute("opacity", "0.55");
          }
          if (typeof opts.onHover === "function") opts.onHover(row);
        },
        onLeave: () => {
          cells.forEach((cell) => cell.classList.remove("is-hot"));
          hits.forEach((h) => markDot(h.dot, false, Boolean(opts.hot && opts.hot(h.row))));
          guide.setAttribute("opacity", "0");
          if (typeof opts.onLeave === "function") opts.onLeave();
        },
        onClick: opts.onClick ? () => opts.onClick(row) : null,
      });
    };
    hits.forEach((h) => bind(h.hit, h.row, h));
    cells.forEach((btn, i) => bind(btn, items[i], hits[i]));
  }

  function lengthBoard(mount, rows, opts = {}) {
    if (!mount) return;
    const items = rows || [];
    if (!items.length) {
      empty(mount, opts.emptyText);
      return;
    }
    const totalA = items.reduce((sum, row) => sum + (Number(row.a) || 0), 0);
    const widthA = widthFn(items.map((row) => Number(row.a) || 0));
    const widthB = widthFn(items.map((row) => Number(row.b) || 0));
    const wrap = node("div", "lenboard");
    items.forEach((row) => {
      const a = Number(row.a) || 0;
      const b = Number(row.b) || 0;
      const on = opts.active != null && String(opts.active) === String(row.id) ? " is-on" : "";
      const btn = node("button", `lenboard-row${on}`);
      btn.type = "button";
      btn.dataset.id = String(row.id);
      const top = node("span", "lenboard-top");
      top.appendChild(node("b", null, row.label));
      const share = typeof opts.ofA === "function" ? opts.ofA(sharePct(a, totalA)) : sharePct(a, totalA);
      top.appendChild(node("em", null, share));
      btn.appendChild(top);
      const fileA = node("span", "lenboard-file is-a");
      fileA.appendChild(node("span", "lenboard-file-lab", opts.aName || ""));
      fileA.appendChild(node("span", "lenboard-file-n", count(a)));
      const trackA = node("span", "lenboard-track");
      const fillA = node("i");
      fillA.style.width = `${widthA(a)}%`;
      trackA.appendChild(fillA);
      fileA.appendChild(trackA);
      btn.appendChild(fileA);
      const fileB = node("span", `lenboard-file is-b${b ? "" : " is-none"}`);
      fileB.appendChild(node("span", "lenboard-file-lab", opts.bName || ""));
      fileB.appendChild(node("span", "lenboard-file-n", b ? count(b) : opts.none || "—"));
      if (b) {
        const trackB = node("span", "lenboard-track");
        const fillB = node("i");
        fillB.style.width = `${widthB(b)}%`;
        trackB.appendChild(fillB);
        fileB.appendChild(trackB);
      } else {
        fileB.appendChild(node("span", "lenboard-none", opts.noneNote || ""));
      }
      btn.appendChild(fileB);
      wrap.appendChild(btn);
    });
    clear(mount).appendChild(wrap);
    wrap.querySelectorAll(".lenboard-row").forEach((btn) => {
      const row = items.find((item) => String(item.id) === btn.dataset.id);
      liveItem(btn, mount, {
        html: () => ({
          head: row.head || row.label,
          rows: [
            { swatch: viz().cat[0], label: opts.aName || "A", value: count(row.a) },
            { swatch: viz().cat[1], label: opts.bName || "B", value: Number(row.b) ? count(row.b) : opts.none || "—" },
          ],
          hint: opts.hint || "",
        }),
        hoverRoot: wrap,
        onEnter: opts.onHover ? () => opts.onHover(row) : null,
        onLeave: opts.onLeave || null,
        onClick: opts.onClick ? () => opts.onClick(row) : null,
      });
    });
  }

  function dumbbell(mount, rows, opts = {}) {
    if (!mount) return;
    const items = rows || [];
    if (!items.length) {
      empty(mount, opts.emptyText);
      return;
    }
    const max = Math.max(1, ...items.flatMap((row) => [Number(row.a) || 0, Number(row.b) || 0]));
    const at = (n) => (!n ? 0 : Math.max(4, Math.round((100 * n) / max)));
    const wrap = node("div", "dumb");
    items.forEach((row) => {
      const a = Number(row.a) || 0;
      const b = Number(row.b) || 0;
      const xa = at(a);
      const xb = at(b);
      const left = Math.min(xa, xb);
      const span = Math.abs(xb - xa);
      const btn = node("button", "dumb-row");
      btn.type = "button";
      btn.dataset.id = String(row.id);
      btn.innerHTML = `<span class="dumb-lab">${row.label}</span><span class="dumb-track">${span ? `<i class="dumb-join" style="left:${left}%;width:${span}%"></i>` : ""}<i class="dumb-dot is-a" style="left:${xa}%"></i>${b ? `<i class="dumb-dot is-b" style="left:${xb}%"></i>` : ""}</span><span class="dumb-vals"><em class="is-a">${count(a)}</em><em class="is-b">${count(b)}</em></span>`;
      wrap.appendChild(btn);
    });
    clear(mount).appendChild(wrap);
    wrap.querySelectorAll(".dumb-row").forEach((btn) => {
      const row = items.find((item) => String(item.id) === btn.dataset.id);
      liveItem(btn, mount, {
        html: () => ({
          head: row.head || row.label,
          rows: [
            { swatch: viz().cat[0], label: opts.aName || "A", value: count(row.a) },
            { swatch: viz().cat[1], label: opts.bName || "B", value: count(row.b) },
          ],
          hint: opts.hint || "",
        }),
        hoverRoot: wrap,
        onEnter: opts.onHover ? () => opts.onHover(row) : null,
        onLeave: opts.onLeave || null,
        onClick: opts.onClick ? () => opts.onClick(row) : null,
      });
    });
  }

  function coxcomb(mount, rows, opts = {}) {
    if (!mount) return;
    const items = (rows || []).filter((row) => (Number(row.a) || 0) + (Number(row.b) || 0) > 0);
    if (!items.length) {
      empty(mount, opts.emptyText);
      return;
    }
    const max = Math.max(1, ...items.flatMap((row) => [Number(row.a) || 0, Number(row.b) || 0]));
    const size = 320;
    const cx = 160;
    const cy = 158;
    const r0 = 32;
    const rMax = 112;
    const gap = items.length > 6 ? 2.8 : 4;
    const sweep = 360 / items.length;
    const teal = viz().cat[0];
    const blue = viz().cat[1];
    const ink = viz().ink2;
    const svg = svgEl("svg", { viewBox: `0 0 ${size} ${size}`, class: "cox-svg", preserveAspectRatio: "xMidYMid meet" });
    const wrap = node("div", "cox");
    const hits = [];
    items.forEach((row, i) => {
      const a0 = i * sweep + gap / 2;
      const a1 = (i + 1) * sweep - gap / 2;
      const ra = r0 + Math.max(10, ((Number(row.a) || 0) / max) * (rMax - r0));
      const rb = r0 + ((Number(row.b) || 0) / max) * (rMax - r0);
      const g = svgEl("g", { class: "cox-slice" });
      g.appendChild(svgEl("path", { d: donutPath(cx, cy, ra, r0, a0, a1), fill: teal, class: "cox-stock", opacity: "0.92" }));
      if (rb > r0 + 1) {
        g.appendChild(svgEl("path", { d: donutPath(cx, cy, rb, r0, a0, a1), fill: blue, class: "cox-grant", opacity: "0.82" }));
      }
      const mid = (a0 + a1) / 2;
      const [lx, ly] = polar(cx, cy, rMax + 20, mid);
      const lab = svgEl("text", {
        x: lx,
        y: ly + 4,
        "text-anchor": lx < cx - 8 ? "end" : lx > cx + 8 ? "start" : "middle",
        class: "cox-lab",
        fill: ink,
      });
      lab.textContent = row.label;
      g.appendChild(lab);
      const hit = svgEl("path", { d: donutPath(cx, cy, rMax + 6, r0 - 4, a0, a1), fill: "transparent", class: "cox-hit" });
      hit.style.cursor = "pointer";
      g.appendChild(hit);
      svg.appendChild(g);
      hits.push({ hit, row });
    });
    wrap.appendChild(svg);
    clear(mount).appendChild(wrap);
    hits.forEach(({ hit, row }) => {
      liveItem(hit, mount, {
        html: () => ({
          head: row.head || row.label,
          rows: [
            { swatch: viz().cat[0], label: opts.aName || "A", value: count(row.a) },
            { swatch: viz().cat[1], label: opts.bName || "B", value: count(row.b) },
          ],
          hint: opts.hint || "",
        }),
        hoverRoot: wrap,
        onEnter: opts.onHover ? () => opts.onHover(row) : null,
        onLeave: opts.onLeave || null,
        onClick: opts.onClick ? () => opts.onClick(row) : null,
      });
    });
  }

  function fileVenn(mount, spec, opts = {}) {
    if (!mount) return;
    const stock = Number(spec.stock) || 0;
    const grants = Number(spec.grants) || 0;
    const both = Number(spec.both) || 0;
    const onlyA = Math.max(0, stock - both);
    const onlyB = Math.max(0, grants - both);
    if (!stock && !grants) {
      empty(mount, opts.emptyText);
      return;
    }
    const w = 280;
    const h = 150;
    const k = 0.48;
    const rA = Math.max(36, Math.sqrt(Math.max(stock, 1)) * k);
    const rB = Math.max(22, Math.sqrt(Math.max(grants, 1)) * k);
    const scale = Math.min(1, 58 / Math.max(rA, rB));
    const ra = rA * scale;
    const rb = rB * scale;
    const cy = 76;
    const d = Math.max(10, ra - rb + 12);
    const pairW = ra + d + rb;
    const ax = (w - pairW) / 2 + ra;
    const bx = ax + d;
    const teal = `color-mix(in srgb, ${viz().cat[0]} 38%, transparent)`;
    const blue = `color-mix(in srgb, ${viz().cat[1]} 40%, transparent)`;
    const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, class: "fvenn-svg", preserveAspectRatio: "xMidYMid meet" });
    svg.appendChild(svgEl("circle", { cx: ax, cy, r: ra, fill: teal, stroke: viz().cat[0], "stroke-width": 1.4 }));
    svg.appendChild(svgEl("circle", { cx: bx, cy, r: rb, fill: blue, stroke: viz().cat[1], "stroke-width": 1.4 }));
    const wrap = node("div", "fvenn");
    const stats = node("div", "fvenn-stats");
    const tiles = [
      { n: onlyA, label: opts.onlyA || "", tone: "stock", head: opts.onlyA || "", sub: opts.stock || "" },
      { n: both, label: opts.both || "", tone: "both", head: opts.both || "", sub: opts.both || "" },
      { n: onlyB, label: opts.onlyB || "", tone: "grant", head: opts.onlyB || "", sub: opts.grants || "" },
    ];
    tiles.forEach((tile) => {
      const btn = node("button", `fvenn-tile is-${tile.tone}`);
      btn.type = "button";
      btn.innerHTML = `<b>${count(tile.n)}</b><span>${tile.label}</span>`;
      stats.appendChild(btn);
      liveItem(btn, mount, {
        html: () => ({ head: tile.head, total: count(tile.n), sub: tile.sub }),
      });
    });
    wrap.appendChild(stats);
    wrap.appendChild(svg);
    clear(mount).appendChild(wrap);
  }

  return {
    empty,
    moneyShort,
    moneyWords,
    count,
    sales,
    barList,
    deltaList,
    stackedCols,
    pie,
    histList,
    heatGrid,
    waffle,
    mosaic,
    rangeList,
    shareCols,
    slope,
    sparkline,
    lorenz,
    pairBars,
    groupedBars,
    funnel,
    scatter,
    bump,
    areaLine,
    moveLine,
    slopeMonths,
    colChart,
    comboCols,
    groupCols,
    overlapDiscs,
    moveTail,
    channelFields,
    digitPlates,
    patternPlates,
    waterfall,
    bulletList,
    rings,
    matrixGrid,
    sliceBars,
    grantArea,
    lengthBoard,
    coxcomb,
    dumbbell,
    fileVenn,
    seriesColor,
    foldSeries,
    yearColors,
    viz,
    get PALETTE() {
      return palette();
    },
  };
})();
