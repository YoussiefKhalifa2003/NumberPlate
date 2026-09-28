import json
from pathlib import Path

TRANSCRIPT = Path(
    r"C:\Users\y.khalifa\.cursor\projects\c-Users-y-khalifa-Desktop-NumberPlate"
    r"\agent-transcripts\f8f4942c-a793-4f4d-b6f1-813d37f1e54d"
    r"\f8f4942c-a793-4f4d-b6f1-813d37f1e54d.jsonl"
)
css = Path(r"C:\Users\y.khalifa\Desktop\NumberPlate\static\styles.css").read_text(encoding="utf-8")
out = []
ok = fail = 0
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
        if not path.endswith("styles.css"):
            continue
        old = inp.get("old_string") or ""
        new = inp.get("new_string") or ""
        present = old in css
        out.append(f"L{line_no}.{i} old={len(old)} new={len(new)} match={present} start={old[:80]!r}")
        if present:
            css = css.replace(old, new, 1)
            ok += 1
        else:
            fail += 1

Path(r"C:\Users\y.khalifa\Desktop\NumberPlate\static\styles.css").write_text(css, encoding="utf-8")
Path(r"C:\Users\y.khalifa\Desktop\NumberPlate\_restore_css.txt").write_text("\n".join(out), encoding="utf-8")
print("css ok", ok, "fail", fail, "size", len(css))
print("sk-page", "sk-page" in css, "sk-rail", ".sk-rail" in css)
