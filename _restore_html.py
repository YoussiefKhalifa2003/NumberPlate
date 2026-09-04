"""Apply the two large HTML rewrites that failed exact-match."""
import json
from pathlib import Path

ROOT = Path(r"C:\Users\y.khalifa\Desktop\NumberPlate")
TRANSCRIPT = Path(
    r"C:\Users\y.khalifa\.cursor\projects\c-Users-y-khalifa-Desktop-NumberPlate"
    r"\agent-transcripts\f8f4942c-a793-4f4d-b6f1-813d37f1e54d"
    r"\f8f4942c-a793-4f4d-b6f1-813d37f1e54d.jsonl"
)


def ops():
    found = []
    for line_no, line in enumerate(TRANSCRIPT.read_text(encoding="utf-8").splitlines(), 1):
        obj = json.loads(line)
        content = (obj.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for i, block in enumerate(content):
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            if block.get("name") != "StrReplace":
                continue
            inp = block.get("input") or {}
            path = str(inp.get("path") or "")
            found.append((line_no, i, Path(path).name, inp.get("old_string") or "", inp.get("new_string") or ""))
    return found


def main():
    all_ops = ops()
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")

    # L32.0 wizard panels
    wizard = next(n for (ln, i, name, o, n) in all_ops if ln == 32 and name == "index.html" and len(n) > 10000)
    start = html.index('<section id="panel-strategy"')
    end = html.index('<section id="panel-market"')
    html = html[:start] + wizard + "\n\n    " + html[end:]

    # L75.0 market dashboard — may now match after wizard insert; apply by span
    market = next(n for (ln, i, name, o, n) in all_ops if ln == 75 and name == "index.html")
    start = html.index('<section id="panel-market"')
    studio = html.find('<section id="panel-studio"')
    if studio < 0:
        raise SystemExit("no studio panel")
    html = html[:start] + market + "\n\n    " + html[studio:]

    dest = ROOT / "static" / "index.html"
    dest.write_text(html, encoding="utf-8")
    print("index.html", dest.stat().st_size, "has pattern-page", "id=\"pattern-page\"" in html, "dash-jump", "dash-jump" in html)


if __name__ == "__main__":
    main()
