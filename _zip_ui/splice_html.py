from pathlib import Path

root = Path(r"C:\Users\y.khalifa\Desktop\NumberPlate")
html_path = root / "static" / "index.html"
html = html_path.read_text(encoding="utf-8")
panels = (root / "_zip_ui" / "wizard_panels.html").read_text(encoding="utf-8").rstrip() + "\n\n"

html = html.replace(
    '      <button class="tab" data-tab="strategy" type="button" data-i18n="tab_strategy">Auction strategy</button>\n      <button class="tab" data-tab="market" type="button" data-i18n="tab_market">Market</button>',
    '      <button class="tab" data-tab="strategy" type="button" data-i18n="tab_strategy">Auction strategy</button>\n      <button class="tab" data-tab="pattern" type="button" data-i18n="tab_pattern">By pattern</button>\n      <button class="tab" data-tab="market" type="button" data-i18n="tab_market">Market</button>',
)

start = html.find('    <section id="panel-strategy"')
end = html.find('    <section id="panel-market"')
if start < 0 or end < 0:
    raise SystemExit(f"markers missing start={start} end={end}")
html = html[:start] + panels + html[end:]

html = html.replace(
    """      <h1 class="page-title" data-i18n="market_title">Market</h1>
      <p class="lede" data-i18n="lede_market">
        Premium auction sales only. Ordinary general-lot prices are not in these charts.
      </p>
      <p class="file-cite" data-i18n="file_cite">Source: translated_files/Premium numbers sold at auction.xlsx</p>""",
    """      <div class="market-head">
        <div>
          <h1 class="page-title" data-i18n="market_title">Market</h1>
          <p class="lede" data-i18n="lede_market">
            Premium auction sales only. Ordinary general-lot prices are not in these charts.
          </p>
          <p class="file-cite" data-i18n="file_cite">Source: translated_files/Premium numbers sold at auction.xlsx</p>
        </div>
        <button type="button" class="theme-toggle" id="market-theme" aria-pressed="false">
          <span data-i18n="theme_night">Night</span>
        </button>
      </div>""",
)

html = html.replace("styles.css?v=trend", "styles.css?v=cards")
html = html.replace("i18n.js?v=trend", "i18n.js?v=cards")
html = html.replace("charts.js?v=lang", "charts.js?v=cards")
html = html.replace("app.js?v=trend", "app.js?v=cards")
html = html.replace("studio.js?v=lang", "studio.js?v=cards")
html = html.replace("strategy.js?v=trend", "strategy.js?v=cards")

html_path.write_text(html, encoding="utf-8")
print("spliced", html_path, "len", len(html))
print("pattern tab", "data-tab=\"pattern\"" in html)
print("strategy-page", "strategy-page" in html)
print("pattern-page", "pattern-page" in html)
print("market-theme", "market-theme" in html)
