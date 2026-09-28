import json
from pathlib import Path

TRANSCRIPT = Path(
    r"C:\Users\y.khalifa\.cursor\projects\c-Users-y-khalifa-Desktop-NumberPlate"
    r"\agent-transcripts\f8f4942c-a793-4f4d-b6f1-813d37f1e54d"
    r"\f8f4942c-a793-4f4d-b6f1-813d37f1e54d.jsonl"
)
out = Path(r"C:\Users\y.khalifa\Desktop\NumberPlate\_restore_index_ops.txt")
lines = []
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
        if not path.endswith("index.html"):
            continue
        old = inp.get("old_string") or ""
        new = inp.get("new_string") or ""
        lines.append(f"==== L{line_no}.{i} old={len(old)} new={len(new)} ====")
        lines.append("OLD START:")
        lines.append(old[:400])
        lines.append("NEW START:")
        lines.append(new[:400])
        lines.append("")
out.write_text("\n".join(lines), encoding="utf-8")
print("ops", len(lines))
