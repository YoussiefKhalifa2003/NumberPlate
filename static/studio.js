const Studio = (() => {
  let cache = null;
  const t = (k, v) => I18n.t(k, v);

  function legend(mount, keys, onPick) {
    const host = mount.parentNode;
    if (!host) return;
    let box = host.querySelector(".studio-legend");
    if (!box) {
      box = document.createElement("div");
      box.className = "studio-legend";
      host.appendChild(box);
    }
    box.innerHTML = (keys || [])
      .map(
        (k, i) =>
          `<button type="button" data-id="${k.id}"><i style="background:${Charts.PALETTE[i % Charts.PALETTE.length]}"></i>${k.label}</button>`
      )
      .join("");
    if (typeof onPick !== "function") return;
    [...box.children].forEach((btn) => {
      btn.classList.add("is-live");
      btn.addEventListener("click", () => onPick(btn.dataset.id));
    });
  }

  function locColData(data) {
    if (!data) return data;
    const locKey = (k) => {
      if (["private", "classic", "motorcycle"].includes(k.id)) return I18n.kind(k.id);
      if (k.id === "live" || k.id === "electronic") return I18n.channel(k.id);
      if (["repdigit", "palindrome", "round", "paired", "alternating", "786", "other"].includes(String(k.id))) return I18n.pattern(k.id);
      if (/^[1-5]$/.test(String(k.id))) return I18n.digitsLabel(k.id);
      return I18n.locLabel(k.label);
    };
    return {
      ...data,
      keys: (data.keys || []).map((k) => ({ ...k, label: locKey(k) })),
      points: (data.points || []).map((p) => ({
        ...p,
        label: I18n.locMonthLabel(p.label),
      })),
    };
  }

  function liveCols(mount, data, opts = {}) {
    let focus = null;
    const paint = () => {
      const draw = opts.share ? Charts.shareCols : Charts.stackedCols;
      draw(mount, locColData(data), { ...opts, focus });
      legend(mount, locColData(data).keys, (id) => {
        focus = focus === id ? null : id;
        paint();
      });
      const box = mount.parentNode.querySelector(".studio-legend");
      if (!box) return;
      [...box.children].forEach((btn) => {
        btn.classList.toggle("is-on", focus && btn.dataset.id === focus);
        btn.classList.toggle("is-off", Boolean(focus) && btn.dataset.id !== focus);
      });
    };
    paint();
  }

  function colorKinds(rows) {
    return (rows || []).map((k, i) => ({ ...k, color: Charts.PALETTE[i % Charts.PALETTE.length] }));
  }

  function render(data) {
    $("st-room-prose").textContent = t("st_room_prose", {
      n: Charts.count(data.n_sales),
      min: prettyDate(data.date_min),
      max: prettyDate(data.date_max),
      total: aed(data.total),
      auctions: data.n_auctions,
    });
    $("st-kpis").innerHTML = [
      kpiCell(t("kpi_st_sales"), Charts.count(data.n_sales), `${prettyDate(data.date_min)} – ${prettyDate(data.date_max)}`),
      kpiCell(t("kpi_st_money"), aed(data.total), t("kpi_st_money_sub")),
      kpiCell(t("kpi_mean"), aed(data.mean), t("kpi_typical_sub")),
      kpiCell(t("kpi_st_unsold"), Charts.count(data.n_unsold), t("kpi_st_unsold_sub")),
    ].join("");

    const kinds = colorKinds(data.kinds).map((k) => ({ ...k, label: I18n.kind(k.id) || I18n.locLabel(k.label) }));
    Charts.waffle($("st-waffle"), kinds);
    Charts.pie($("st-kinds-pie"), kinds);
    Charts.pie($("st-kinds-value"), kinds, { slice: "total" });
    liveCols($("st-year-kind"), data.year_kind, { metric: "value", share: true });
    Charts.rangeList($("st-kind-range"), data.kind_ranges);

    const digitRows = (data.digits || []).map((d) => ({
      label: I18n.digitsLabel(d.n_digits),
      value: saleAvg(d),
      n: d.n,
      weak: d.n < 25,
      n_digits: d.n_digits,
      p10: d.p10,
      mean: saleAvg(d),
      median: saleAvg(d),
      p90: d.p90,
    }));
    Charts.barList($("st-digit-median"), digitRows, { log: true, labelWidth: "78px" });
    Charts.barList(
      $("st-digit-n"),
      digitRows.map((d) => ({ label: d.label, value: d.n, n: d.n })),
      { format: "count", labelWidth: "78px" }
    );
    Charts.rangeList($("st-digit-range"), digitRows);
    Charts.slope($("st-slope"), data.slope);
    Charts.histList($("st-buckets"), data.buckets);
    liveCols($("st-year-digits"), data.year_digits, { metric: "value", share: true });
    Charts.funnel($("st-funnel"), digitRows);
    Charts.pie($("st-digit-pie"), colorKinds(data.digit_pie).map((r) => ({ ...r, label: I18n.tx(r.label) })));
    Charts.bulletList(
      $("st-digit-bullet"),
      digitRows.map((d) => ({ label: d.label, value: d.median })),
      { mark: data.median }
    );

    Charts.heatGrid($("st-heat"), data.heatmap);
    liveCols($("st-monthly"), data.monthly, { metric: "value" });
    liveCols($("st-monthly-kind"), data.monthly_kind, { metric: "value" });
    const monthKeys = ((data.monthly || {}).keys) || [];
    let run = 0;
    const cumul = ((data.monthly || {}).points || []).map((p) => {
      const tot = monthKeys.reduce((s, k) => s + Number((p.inc_value || {})[k.id] || 0), 0);
      run += tot;
      return { label: p.year ? `${p.label} ${p.year}` : p.label, year: p.year, value: run };
    });
    Charts.areaLine($("st-cumul"), cumul);
    Charts.barList(
      $("st-seasonal"),
      (data.seasonal || []).map((d) => ({ label: I18n.locMonthLabel(d.label), value: d.total, n: d.n })),
      { labelWidth: "36px" }
    );
    Charts.sparkline($("st-year-spark"), data.years, { field: "median" });
    Charts.barList(
      $("st-weekday"),
      (data.weekday || []).map((d) => ({ label: I18n.locLabel(d.label), value: d.n, n: d.n })),
      { format: "count", labelWidth: "40px" }
    );

    const ch = data.channel || {};
    Charts.barList(
      $("st-channel-median"),
      [
        { label: t("channel_live"), value: (ch.live || {}).median, n: (ch.live || {}).n },
        { label: t("channel_electronic"), value: (ch.electronic || {}).median, n: (ch.electronic || {}).n },
      ],
      { log: true, labelWidth: "92px" }
    );
    Charts.barList(
      $("st-channel-n"),
      [
        { label: t("channel_live"), value: (ch.live || {}).n, n: (ch.live || {}).n },
        { label: t("channel_electronic"), value: (ch.electronic || {}).n, n: (ch.electronic || {}).n },
      ],
      { format: "count", labelWidth: "92px" }
    );
    liveCols($("st-year-channel"), data.year_channel, { metric: "n", share: true });
    Charts.pie($("st-channel-pie"), colorKinds(data.channel_rows).map((r) => ({ ...r, label: I18n.locLabel(r.label) })));
    Charts.groupedBars($("st-channel-digits"), data.channel_digits, {
      keys: [
        { id: "live", label: t("channel_live") },
        { id: "electronic", label: t("channel_electronic") },
      ],
    });

    Charts.deltaList(
      $("st-patterns"),
      (data.patterns || []).map((p) => ({
        label: I18n.pattern(p.id) || I18n.locLabel(p.label),
        sub: (p.examples || []).length ? t("eg", { list: p.examples.join(", ") }) : "",
        value: p.lift,
        n: p.n,
      })),
      { labelWidth: "148px" }
    );
    Charts.barList(
      $("st-first"),
      (data.first_digit || []).map((d) => ({ label: d.label, value: d.median, n: d.n })),
      { log: true, labelWidth: "28px" }
    );
    Charts.barList(
      $("st-last"),
      (data.last_digit || []).map((d) => ({ label: d.label, value: d.median, n: d.n })),
      { log: true, labelWidth: "28px" }
    );
    Charts.barList(
      $("st-zeros"),
      (data.zeros || []).map((d) => ({ label: d.label, value: d.median, n: d.n })),
      { log: true, labelWidth: "130px" }
    );

    Charts.barList(
      $("st-cats"),
      (data.categories || []).map((c) => ({ label: c.label, value: c.median, n: c.n })),
      { log: true, labelWidth: "88px" }
    );
    Charts.mosaic($("st-mosaic"), data.categories);
    Charts.scatter(
      $("st-scatter"),
      (data.categories || []).map((c) => ({ label: c.label, x: c.n, y: c.median, size: c.total })),
      { xLabel: "sales →", yLabel: "↑ average sale" }
    );
    Charts.barList(
      $("st-golden"),
      (data.golden || []).map((g) => ({ label: g.label, value: g.median, n: g.n })),
      { log: true, labelWidth: "120px" }
    );
    Charts.pie($("st-golden-pie"), colorKinds(data.golden), { slice: "total" });

    const conc = data.concentration || {};
    $("st-tail-prose").textContent = t("st_tail_prose", {
      top1: conc.top1,
      top10: conc.top10,
      cheap: Math.round((100 - conc.top50) * 10) / 10,
      gini: data.gini,
    });
    Charts.lorenz($("st-lorenz"), conc);
    Charts.barList($("st-top"), data.top, { log: true, labelWidth: "64px" });
    const mil = data.million || {};
    Charts.rings($("st-rings"), [
      { label: t("ring_top1"), pct: conc.top1 },
      { label: t("ring_top10"), pct: conc.top10 },
      { label: t("ring_million"), pct: mil.share_aed },
      { label: t("ring_private"), pct: kinds[0] ? Math.round((kinds[0].n / data.n_sales) * 1000) / 10 : 0 },
    ]);
    Charts.barList(
      $("st-conc-year"),
      (data.conc_year || []).map((y) => ({ label: String(y.year), value: y.top10, note: t("conc_note", { top10: y.top10, top1: y.top1 }) })),
      { format: "count", labelWidth: "48px" }
    );

    Charts.barList(
      $("st-year-total"),
      (data.years || []).map((y) => ({ label: String(y.year), value: y.total, n: y.n })),
      { labelWidth: "48px" }
    );
    const years = data.years || [];
    const yoy = [];
    for (let i = 1; i < years.length; i += 1) {
      yoy.push({
        label: `${years[i - 1].year}→${years[i].year}`,
        value: years[i].total - years[i - 1].total,
        n: years[i].n,
      });
    }
    Charts.waterfall($("st-yoy"), yoy);
    Charts.groupedBars(
      $("st-mean-med"),
      years.map((y) => ({ label: String(y.year), mean: y.mean, median: y.median })),
      { keys: [{ id: "median", label: t("typical") }, { id: "mean", label: t("average") }] }
    );
    const sparks = $("st-kind-sparks");
    sparks.innerHTML = "";
    (data.kind_years || []).forEach((k, i) => {
      const block = document.createElement("div");
      block.className = "chart-block";
      block.innerHTML = `<h3>${I18n.kind(k.id) || I18n.locLabel(k.label)}</h3><p class="chart-lead">${t("typical_by_year")}</p><div class="chart-mount"></div>`;
      sparks.appendChild(block);
      Charts.sparkline(block.querySelector(".chart-mount"), k.points, { field: "median" });
      block.querySelector("h3").style.color = Charts.PALETTE[i % Charts.PALETTE.length];
    });
    const kindDigits = $("st-kind-digits");
    kindDigits.innerHTML = "";
    (data.kind_digits || []).forEach((k, i) => {
      const block = document.createElement("div");
      block.className = "chart-block";
      block.innerHTML = `<h3>${I18n.kind(k.id) || I18n.locLabel(k.label)}</h3><div class="chart-mount"></div>`;
      kindDigits.appendChild(block);
      Charts.barList(
        block.querySelector(".chart-mount"),
        (k.digits || []).map((d) => ({
          label: `${d.n_digits}d`,
          value: d.median,
          n: d.n,
          weak: d.n < 25,
        })),
        { log: true, labelWidth: "36px" }
      );
      block.querySelector("h3").style.color = Charts.PALETTE[i % Charts.PALETTE.length];
    });

    Charts.pairBars(
      $("st-scarcity"),
      (data.scarcity || []).map((r) => ({ ...r, label: I18n.tx(r.label) }))
    );
    Charts.pairBars(
      $("st-kind-shelf"),
      (data.kind_shelf || []).map((r) => ({ ...r, label: I18n.locLabel(r.label) }))
    );
    if ((data.source || []).length <= 1) {
      $("st-source-block").hidden = true;
    } else {
      $("st-source-block").hidden = false;
      Charts.pie($("st-source"), colorKinds(data.source).map((r) => ({ ...r, label: I18n.locLabel(r.label) })));
    }

    const pile = $("st-pile-prose");
    if (pile) {
      pile.textContent = t("st_pile_dyn", {
        n: Charts.count(mil.n),
        share_n: mil.share_n,
        share_aed: mil.share_aed,
        mean: aed(data.mean),
        median: aed(data.median),
      });
    }
    Charts.histList($("st-loghist"), data.log_hist);
    Charts.histList($("st-loghist-aed"), data.log_hist, { field: "total" });
    Charts.barList(
      $("st-million-year"),
      (mil.years || []).map((y) => ({
        label: String(y.year),
        value: y.n,
        n: y.n,
        note: t("of_aed", { n: y.share_aed }),
      })),
      { format: "count", labelWidth: "48px" }
    );
    Charts.histList($("st-buckets-n"), data.buckets);

    Charts.matrixGrid($("st-matrix"), data.matrix);
    Charts.bump($("st-bump"), data.year_digits);

    const flagBars = (rows) =>
      (rows || []).map((r) => ({ label: I18n.locLabel(r.label), value: r.median, n: r.n }));
    Charts.barList($("st-pal"), flagBars(data.palindrome), { log: true, labelWidth: "140px" });
    Charts.barList($("st-rep"), flagBars(data.repdigit), { log: true, labelWidth: "140px" });
    Charts.barList($("st-786"), flagBars(data.lucky_786), { log: true, labelWidth: "80px" });
    Charts.barList($("st-yearish"), flagBars(data.year_plate), { log: true, labelWidth: "130px" });
    Charts.barList($("st-unique"), flagBars(data.unique_count), { log: true, labelWidth: "92px" });
    Charts.barList($("st-run"), flagBars(data.max_run), { log: true, labelWidth: "92px" });
  }

  async function load() {
    if (cache) {
      render(cache);
      return;
    }
    $("st-room-prose").textContent = t("loading_studio");
    try {
      const data = await jget("/api/studio");
      cache = data;
      render(data);
    } catch (err) {
      $("st-room-prose").textContent = err.message || t("err_studio");
    }
  }

  function refresh() {
    if (cache) render(cache);
  }

  return { load, refresh };
})();
