const Charts = (() => {
  const PAPER_PALETTE = [
    "#1f4e46",
    "#3d5a80",
    "#c45c26",
    "#5b4b8a",
    "#2f6f4e",
    "#8a4a3b",
    "#2c6a7a",
    "#6b5344",
    "#4a6fa5",
    "#7a3e5c",
  ];
  const DASH_PALETTE = [
    "#3b82f6",
    "#22c55e",
    "#a78bfa",
    "#eab308",
    "#22d3ee",
    "#f97316",
    "#f43f5e",
    "#38bdf8",
    "#84cc16",
    "#818cf8",
  ];

  function isDash() {
    return document.documentElement.classList.contains("market-night")
      || document.body.classList.contains("market-night");
  }

  function palette() {
    return isDash() ? DASH_PALETTE : PAPER_PALETTE;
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
    if (el.tabIndex < 0 && el.tagName !== "BUTTON") el.tabIndex = 0;
    const show = (e) => {
      const tip = tipBox(mount);
      writeTip(tip, spec.html());
      const x = e.clientX != null ? e.clientX : mount.getBoundingClientRect().left + 24;
      const y = e.clientY != null ? e.clientY : mount.getBoundingClientRect().top + 24;
      moveTip(mount, tip, x, y);
      el.classList.add("is-hot");
    };
    el.addEventListener("mousemove", show);
    el.addEventListener("mouseenter", show);
    el.addEventListener("mouseleave", () => {
      const tip = mount.querySelector(":scope > .chart-tip");
      if (tip) tip.hidden = true;
      el.classList.remove("is-hot");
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

  function svgEl(tag, attrs) {
    const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attrs || {}).forEach(([k, v]) => n.setAttribute(k, String(v)));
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
    const keys = (data.keys || [])
      .filter((k) => !hidden.has(k.id))
      .sort((a, b) => (b.total || 0) - (a.total || 0));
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
    const colorOf = (id) => {
      const idx = (data.keys || []).findIndex((k) => k.id === id);
      return palette()[(idx < 0 ? 0 : idx) % palette().length];
    };
    const totalOf = (p) => keys.reduce((s, k) => s + Number((p[field] || {})[k.id] || 0), 0);
    const nOf = (p) => keys.reduce((s, k) => s + Number((p[nField] || {})[k.id] || 0), 0);
    const maxV = Math.max(1, ...pts.map(totalOf));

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
            rows: keys
              .map((k) => {
                const v = Number((p[field] || {})[k.id] || 0);
                const kn = Number((p[nField] || {})[k.id] || 0);
                if (!v && !kn) return null;
                return { swatch: colorOf(k.id), label: k.label, value: fmt(v) };
              })
              .filter(Boolean),
            hint: drill ? "Click to open this month" : "Click to hold this column",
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
    const r0 = 54;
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
      const color = row.color || palette()[i % palette().length];
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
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
      path.setAttribute("stroke", on ? (isDash() ? "#93a0b0" : "#12151c") : (isDash() ? "#151b24" : "#ffffff"));
      path.setAttribute("stroke-width", on ? "2.4" : "1.5");
      path.setAttribute("opacity", off ? "0.18" : "1");
      if (on) {
        const [tx, ty] = polar(0, 0, 5, (a0 + a1) / 2);
        path.setAttribute("transform", `translate(${tx} ${ty})`);
      }
      path.style.cursor = "pointer";
      svg.appendChild(path);
      return { row, path, on, off };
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
        node("strong", null, count(picked ? picked.n : items.reduce((s, r) => s + Number(r.n), 0)))
      );
      center.appendChild(node("span", null, picked ? picked.label : "sales"));
    }
    if (typeof opts.onCenter === "function") {
      center.addEventListener("click", opts.onCenter);
    } else {
      center.disabled = true;
    }
    plot.appendChild(center);
    wrap.appendChild(plot);

    const list = node("ul", "pie-legend");
    slices.forEach(({ row, path, on, off }, i) => {
      const li = node("li", `pie-item${on ? " is-on" : ""}${off ? " is-off" : ""}`);
      li.setAttribute("aria-pressed", on ? "true" : "false");
      const swatch = node("span", "swatch");
      swatch.style.background = row.color || palette()[i % palette().length];
      li.appendChild(swatch);
      const copy = node("span", "pie-copy");
      copy.appendChild(node("strong", null, row.label));
      copy.appendChild(
        node(
          "em",
          null,
            opts.slice === "total"
            ? `${pctLabel(sizeOf(row), totalN)} · ${moneyWords(row.total)} ${unitWord()}`
            : `${pctLabel(row.n, items.reduce((s, r) => s + Number(r.n), 0))} · ${sales(row.n)}${row.total ? ` · ${moneyWords(row.total)} ${unitWord()}` : ""}`
        )
      );
      li.appendChild(copy);
      if (typeof opts.onClick === "function") {
        li.tabIndex = 0;
        const go = () => opts.onClick(row);
        li.addEventListener("click", go);
        li.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            go();
          }
        });
        path.addEventListener("click", go);
        const hover = () => {
          if (off) path.setAttribute("opacity", "0.5");
          li.classList.add("is-hot");
        };
        const leave = () => {
          path.setAttribute("opacity", off ? "0.18" : "1");
          li.classList.remove("is-hot");
        };
        path.addEventListener("mouseenter", hover);
        path.addEventListener("mouseleave", leave);
        li.addEventListener("mouseenter", hover);
        li.addEventListener("mouseleave", leave);
      }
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
        cell.style.background = t ? `rgba(159, 29, 22, ${heat})` : "rgba(42,33,24,0.06)";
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
      const color = row.color || palette()[i % palette().length];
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
      cell.style.background = palette()[i % palette().length];
      cell.style.color = "#f6edd8";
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
      const mid = ((Number(row.median) || 0) / max) * 100;
      const span = node("span", "range-span");
      span.style.left = `${lo}%`;
      span.style.width = `${Math.max(hi - lo, 1)}%`;
      const dot = node("span", "range-dot");
      dot.style.left = `${mid}%`;
      track.appendChild(span);
      track.appendChild(dot);
      li.appendChild(track);
      const val = node("span", "bar-value");
      val.appendChild(node("strong", null, moneyShort(row.median)));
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
          total: moneyShort(row.median),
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
        stroke: palette()[i % palette().length],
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
    const field = opts.field || "median";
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
        stroke: isDash() ? "#5ee0c4" : "#1f4e46",
        "stroke-width": 2,
      })
    );
    const dots = [];
    xy.forEach((p) => {
      const vis = svgEl("circle", { cx: p.x, cy: p.y, r: 3, fill: isDash() ? "#5ee0c4" : "#1f4e46", opacity: 0 });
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
        stroke: "#5c4d3a",
        "stroke-dasharray": "3 4",
        opacity: 0.5,
      })
    );
    svg.appendChild(
      svgEl("polyline", {
        points: pts.map((p) => `${x(p.p)},${y(p.share)}`).join(" "),
        fill: "none",
        stroke: isDash() ? "#5ee0c4" : "#1f4e46",
        "stroke-width": 2,
      })
    );
    const dots = [];
    pts.forEach((p) => {
      const vis = svgEl("circle", { cx: x(p.p), cy: y(p.share), r: 3, fill: isDash() ? "#5ee0c4" : "#1f4e46", opacity: 0 });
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
        f.style.background = k.color || palette()[i % palette().length];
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
            swatch: k.color || palette()[ki % palette().length],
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
          sub: row.median ? moneyShort(row.median) : "",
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
      d.style.background = palette()[i % palette().length];
      plot.appendChild(d);
    });
    const axis = node("div", "scatter-axis");
    axis.appendChild(node("span", null, opts.xLabel || (typeof I18n !== "undefined" ? I18n.t("chart_volume") : "volume →")));
    axis.appendChild(node("span", null, opts.yLabel || (typeof I18n !== "undefined" ? I18n.t("chart_typical") : "↑ typical sale")));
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
      const color = palette()[ki % palette().length];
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
        fill: "#5c4d3a",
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
        fill: "rgba(159,29,22,0.18)",
      })
    );
    svg.appendChild(
      svgEl("polyline", {
        points: xy.map((p) => `${p.x},${p.y}`).join(" "),
        fill: "none",
        stroke: isDash() ? "#5ee0c4" : "#1f4e46",
        "stroke-width": 2,
      })
    );
    const dots = [];
    xy.forEach((p) => {
      const vis = svgEl("circle", { cx: p.x, cy: p.y, r: 3, fill: isDash() ? "#5ee0c4" : "#1f4e46", opacity: 0 });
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
          sub: typeof I18n !== "undefined" ? I18n.t("file_typical", { money: moneyShort(mark) }) : `Typical sale of the whole file ${moneyShort(mark)}`,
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
          stroke: "rgba(42,33,24,0.12)",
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
          stroke: palette()[i % palette().length],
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
        cell.style.background = n ? `rgba(159, 29, 22, ${heat})` : "rgba(42,33,24,0.05)";
        cell.style.color = heat > 0.45 ? "#f6edd8" : "#2a2118";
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
          sub: hit.median ? (typeof I18n !== "undefined" ? I18n.t("typical_short", { money: moneyShort(hit.median) }) : `typical ${moneyShort(hit.median)}`) : "",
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
    const stroke = isDash() ? "#5ee0c4" : "#1f4e46";
    const peak = isDash() ? "#ffb020" : "#e3941a";
    const grid = isDash() ? "rgba(255,255,255,0.09)" : "rgba(31,78,70,0.1)";
    const ink = isDash() ? "#9fb0c8" : "#7a8783";
    const gid = "moveFill" + Math.random().toString(36).slice(2, 8);
    const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, class: "move-line", preserveAspectRatio: "xMidYMid meet" });
    const defs = svgEl("defs", {});
    const grad = svgEl("linearGradient", { id: gid, x1: 0, y1: 0, x2: 0, y2: 1 });
    grad.appendChild(svgEl("stop", { offset: "0%", "stop-color": stroke, "stop-opacity": isDash() ? 0.32 : 0.22 }));
    grad.appendChild(svgEl("stop", { offset: "100%", "stop-color": stroke, "stop-opacity": 0 }));
    defs.appendChild(grad);
    svg.appendChild(defs);
    [0, 1].forEach((step) => {
      const y = yOf(max * step);
      svg.appendChild(svgEl("line", { x1: padL, x2: w - padR, y1: y, y2: y, stroke: grid, "stroke-width": 1 }));
      const lab = svgEl("text", { x: padL - 8, y: y + 4, "text-anchor": "end", class: "move-axis" });
      lab.textContent = count(Math.round(max * step));
      svg.appendChild(lab);
    });
    const area = `${xy[0].x},${yOf(0)} ${xy.map((p) => `${p.x},${p.y}`).join(" ")} ${xy[xy.length - 1].x},${yOf(0)}`;
    svg.appendChild(svgEl("polygon", { points: area, fill: `url(#${gid})` }));
    svg.appendChild(
      svgEl("polyline", {
        points: xy.map((p) => `${p.x},${p.y}`).join(" "),
        fill: "none",
        stroke,
        "stroke-width": 2.25,
        "stroke-linejoin": "round",
        "stroke-linecap": "round",
      })
    );
    const hits = [];
    xy.forEach((p) => {
      const hot = Boolean(p.p.peak);
      if (hot) {
        const halo = svgEl("circle", { cx: p.x, cy: p.y, r: 7, fill: "none", stroke: peak, "stroke-width": 2, class: "move-pulse" });
        halo.appendChild(svgEl("animate", { attributeName: "r", values: "7;16;7", dur: "1.3s", repeatCount: "indefinite" }));
        halo.appendChild(svgEl("animate", { attributeName: "opacity", values: "0.85;0;0.85", dur: "1.3s", repeatCount: "indefinite" }));
        svg.appendChild(halo);
      }
      const dot = svgEl("circle", {
        cx: p.x,
        cy: p.y,
        r: hot ? 5.5 : 3.2,
        fill: hot ? peak : stroke,
        stroke: isDash() ? "#0e1726" : "#fff",
        "stroke-width": hot ? 2 : 1.4,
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
    svg.querySelectorAll(".move-value").forEach((el) => el.setAttribute("fill", isDash() ? "#dbe6f5" : "#33413c"));
    svg.querySelectorAll(".move-peak").forEach((el) => el.setAttribute("fill", isDash() ? "#0e1726" : "#fff"));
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

  function slopeMonths(mount, rows, opts) {
    const years = opts.years || [];
    const w = Math.max(mount.clientWidth || 640, 320);
    const h = 280;
    const pad = { l: 36, r: 16, t: 16, b: 28 };
    const vals = rows.flatMap((row) => years.map((y) => Number((row.years || {})[String(y)] || (row.years || {})[y]) || 0));
    const max = Math.max(1, ...vals);
    const x = (i) => pad.l + (years.length < 2 ? (w - pad.l - pad.r) / 2 : (i * (w - pad.l - pad.r)) / (years.length - 1));
    const y = (n) => pad.t + (1 - n / max) * (h - pad.t - pad.b);
    const lines = rows.map((row) => {
      const pts = years.map((year, i) => {
        const n = Number((row.years || {})[String(year)] || (row.years || {})[year]) || 0;
        return `${x(i)},${y(n)}`;
      }).join(" ");
      const hot = row.month === opts.hot;
      return `<polyline data-month="${row.month}" points="${pts}" fill="none" stroke="${hot ? "var(--ink)" : "var(--line)"}" stroke-width="${hot ? 2.6 : 1.2}" />`;
    }).join("");
    const labels = years.map((year, i) => `<text x="${x(i)}" y="${h - 8}" text-anchor="middle" fill="currentColor" font-size="12">${year}</text>`).join("");
    mount.innerHTML = `<svg class="slope-svg" viewBox="0 0 ${w} ${h}" role="img">${lines}${labels}</svg>`;
    mount.querySelectorAll("polyline").forEach((line) => {
      line.addEventListener("mouseenter", () => opts.onHover && opts.onHover(Number(line.dataset.month)));
    });
  }

  function overlapDiscs(mount, overlap, opts) {
    const items = [
      { id: "stock", n: overlap.on_stock || 0, label: opts.stock, left: 48 },
      { id: "grant", n: overlap.granted || 0, label: opts.grant, left: 128 },
      { id: "auction", n: overlap.auction || 0, label: opts.auction, left: 88 },
    ];
    mount.innerHTML = `<div class="disc-stage">${items.map((item, i) => `<button type="button" class="disc disc-${i}" data-disc="${item.id}" style="left:${item.left}px"><b>${Number(item.n).toLocaleString("en-AE")}</b><span>${item.label}</span></button>`).join("")}<p class="disc-only">${opts.only}: <b>${Number(overlap.none_of_three || 0).toLocaleString("en-AE")}</b></p></div>`;
    mount.querySelectorAll("[data-disc]").forEach((btn) => btn.addEventListener("click", () => opts.onClick && opts.onClick(btn.dataset.disc)));
  }

  function moveTail(mount, rows, opts) {
    const max = Math.max(1, ...rows.map((row) => row.n));
    mount.innerHTML = `<div class="tail">${rows.map((row) => {
      const h = Math.max(8, Math.round(Math.sqrt(row.n / max) * 140));
      return `<button type="button" class="tail-col${opts.on === row.moves ? " is-on" : ""}" data-moves="${row.moves}"><i style="height:${h}px"></i><b>${row.n.toLocaleString("en-AE")}</b><span>${row.moves}</span></button>`;
    }).join("")}</div>`;
    mount.querySelectorAll("[data-moves]").forEach((btn) => btn.addEventListener("click", () => opts.onClick && opts.onClick(Number(btn.dataset.moves))));
  }

  function channelFields(mount, live, elec, opts) {
    const priceMax = Math.max(live.median || 0, elec.median || 0, 1);
    const countMax = Math.max(live.n || 0, elec.n || 0, 1);
    const field = (id, row, name) => {
      const dots = Math.max(4, Math.min(42, Math.round(6 + 36 * ((row.n || 0) / countMax))));
      const lift = Math.round(48 + 110 * ((row.median || 0) / priceMax));
      const size = 8 + 16 * ((row.median || 0) / priceMax);
      return `<button type="button" class="field${opts.on === id ? " is-on" : ""}" data-field="${id}"><span class="field-sky" style="height:${lift}px">${Array.from({ length: dots }, () => `<i style="width:${size}px;height:${size}px"></i>`).join("")}</span><b>${name}</b><em>${opts.money(row.median)} · ${Number(row.n || 0).toLocaleString("en-AE")}</em></button>`;
    };
    mount.innerHTML = `<div class="fields">${field("live", live, opts.live)}${field("electronic", elec, opts.electronic)}</div>`;
    mount.querySelectorAll("[data-field]").forEach((btn) => btn.addEventListener("click", () => opts.onClick && opts.onClick(btn.dataset.field)));
  }

  function digitPlates(mount, rows, opts) {
    const max = Math.max(1, ...rows.map((row) => row.median || 0));
    mount.innerHTML = `<div class="plate-row">${rows.map((row) => `<button type="button" class="plate-stat${opts.on === String(row.digits) ? " is-on" : ""}" data-digits="${row.digits}"><span class="plate-scale" style="transform:scale(${0.72 + 0.5 * ((row.median || 0) / max)})">${opts.face(row)}</span><b>${opts.money(row.median)}</b><em>${Number(row.n || 0).toLocaleString("en-AE")}</em></button>`).join("")}</div>`;
    mount.querySelectorAll("[data-digits]").forEach((btn) => btn.addEventListener("click", () => opts.onClick && opts.onClick(btn.dataset.digits)));
  }

  function patternPlates(mount, rows, opts) {
    mount.innerHTML = `<div class="plate-row pattern-row">${rows.map((row) => `<button type="button" class="plate-stat${opts.on === row.id ? " is-on" : ""}" data-pat="${row.id}">${opts.face(row)}<b class="lift">${(row.lift || 0) > 0 ? "+" : ""}${opts.money(row.lift)}</b><em>${row.label}</em></button>`).join("")}</div>`;
    mount.querySelectorAll("[data-pat]").forEach((btn) => btn.addEventListener("click", () => opts.onClick && opts.onClick(btn.dataset.pat)));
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
    overlapDiscs,
    moveTail,
    channelFields,
    digitPlates,
    patternPlates,
    waterfall,
    bulletList,
    rings,
    matrixGrid,
    get PALETTE() {
      return palette();
    },
  };
})();
