import json
from pathlib import Path

TRANSCRIPT = Path(
    r"C:\Users\y.khalifa\.cursor\projects\c-Users-y-khalifa-Desktop-NumberPlate"
    r"\agent-transcripts\f8f4942c-a793-4f4d-b6f1-813d37f1e54d"
    r"\f8f4942c-a793-4f4d-b6f1-813d37f1e54d.jsonl"
)
ROOT = Path(r"C:\Users\y.khalifa\Desktop\NumberPlate")

def get_op(line_no, idx=None, min_new=0):
    n = 0
    for ln, line in enumerate(TRANSCRIPT.read_text(encoding="utf-8").splitlines(), 1):
        if ln != line_no:
            continue
        obj = json.loads(line)
        content = (obj.get("message") or {}).get("content")
        for i, block in enumerate(content or []):
            if not isinstance(block, dict) or block.get("name") != "StrReplace":
                continue
            inp = block.get("input") or {}
            if not str(inp.get("path") or "").endswith("styles.css"):
                continue
            new = inp.get("new_string") or ""
            if idx is not None and i != idx:
                continue
            if len(new) < min_new:
                continue
            return inp.get("old_string") or "", new
    return None, None

old, new = get_op(42, min_new=5000)
(ROOT / "_wizard.css.txt").write_text(new, encoding="utf-8")
print("L42 new", len(new), "old", len(old))
print("OLD:", old)
print("NEW HEAD:", new[:200])
print("NEW TAIL:", new[-200:])
