import subprocess
from pathlib import Path

root = Path(r"C:\Users\y.khalifa\Desktop\NumberPlate")
out = root / "_zip_ui"

html = subprocess.check_output(["git", "show", "HEAD:static/index.html"], cwd=root).decode("utf-8")
nav_s = html.find('<nav class="tabs"')
nav_e = html.find("</nav>", nav_s)
(out / "wizard_nav.html").write_text(html[nav_s : nav_e + 6], encoding="utf-8")
s = html.find('<section id="panel-strategy"')
e = html.find('<section id="panel-market"')
(out / "wizard_panels.html").write_text(html[s:e], encoding="utf-8")
print("nav", nav_e - nav_s, "panels", e - s)

i18n = subprocess.check_output(["git", "show", "HEAD:static/i18n.js"], cwd=root).decode("utf-8")
(out / "wizard_i18n.js").write_text(i18n, encoding="utf-8")
print("i18n", len(i18n))

app = subprocess.check_output(["git", "show", "HEAD:static/app.js"], cwd=root).decode("utf-8")
(out / "wizard_app.js").write_text(app, encoding="utf-8")
print("app", len(app))
