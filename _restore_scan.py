import json
from collections import defaultdict
from pathlib import Path

p = Path(
    r"C:\Users\y.khalifa\.cursor\projects\c-Users-y-khalifa-Desktop-NumberPlate"
    r"\agent-transcripts\f8f4942c-a793-4f4d-b6f1-813d37f1e54d"
    r"\f8f4942c-a793-4f4d-b6f1-813d37f1e54d.jsonl"
)
paths = defaultdict(lambda: {"write": 0, "replace": 0, "read": 0, "wlen": 0})
for line in p.read_text(encoding="utf-8").splitlines():
    obj = json.loads(line)
    content = (obj.get("message") or {}).get("content")
    if not isinstance(content, list):
        continue
    for b in content:
        if not isinstance(b, dict) or b.get("type") != "tool_use":
            continue
        inp = b.get("input") or {}
        path = inp.get("path") or ""
        name = b.get("name")
        if name == "Write" and path:
            paths[path]["write"] += 1
            paths[path]["wlen"] = len(inp.get("contents") or "")
        elif name == "StrReplace" and path:
            paths[path]["replace"] += 1
        elif name == "Read" and path:
            paths[path]["read"] += 1

for path, s in sorted(paths.items()):
    print(f"{s['write']:2d}W {s['replace']:3d}Rpl {s['read']:3d}Rd wlen={s['wlen']:6d}  {path}")
