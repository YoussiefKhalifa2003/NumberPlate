"""Restore NumberPlate from Sept 3 zip, then replay this chat's file edits."""
from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

ROOT = Path(r"C:\Users\y.khalifa\Desktop\NumberPlate")
ZIP = Path(r"C:\Users\y.khalifa\Desktop\NumberPlate (2).zip")
PREFIX = "NumberPlate/NumberPlate/"
TRANSCRIPT = Path(
    r"C:\Users\y.khalifa\.cursor\projects\c-Users-y-khalifa-Desktop-NumberPlate"
    r"\agent-transcripts\f8f4942c-a793-4f4d-b6f1-813d37f1e54d"
    r"\f8f4942c-a793-4f4d-b6f1-813d37f1e54d.jsonl"
)
LOG = ROOT / "_restore_log.txt"


def extract_zip() -> list[str]:
    restored = []
    skip_parts = {"__pycache__", "translated_files"}
    with zipfile.ZipFile(ZIP) as z:
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            if not name.startswith(PREFIX) or name.endswith("/"):
                continue
            rel = name[len(PREFIX) :]
            parts = Path(rel).parts
            if any(p in skip_parts for p in parts):
                continue
            dest = ROOT / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
            restored.append(rel)
    return restored


def replay() -> tuple[list[str], list[str]]:
    ok, fail = [], []
    for line_no, line in enumerate(TRANSCRIPT.read_text(encoding="utf-8").splitlines(), 1):
        obj = json.loads(line)
        content = (obj.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name = block.get("name")
            inp = block.get("input") or {}
            path = str(inp.get("path") or "")
            if not path.replace("/", "\\").startswith(str(ROOT)):
                continue
            dest = Path(path)
            if name == "Write":
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(inp.get("contents") or "", encoding="utf-8")
                ok.append(f"L{line_no} WRITE {dest.relative_to(ROOT)}")
            elif name == "StrReplace":
                if not dest.exists():
                    fail.append(f"L{line_no} MISSING {dest.relative_to(ROOT)}")
                    continue
                text = dest.read_text(encoding="utf-8")
                old = inp.get("old_string") or ""
                new = inp.get("new_string") or ""
                count = text.count(old)
                replace_all = bool(inp.get("replace_all"))
                if count == 0:
                    fail.append(f"L{line_no} NO_MATCH {dest.relative_to(ROOT)}")
                    continue
                if count > 1 and not replace_all:
                    fail.append(f"L{line_no} MULTI({count}) {dest.relative_to(ROOT)}")
                    continue
                dest.write_text(text.replace(old, new) if replace_all else text.replace(old, new, 1), encoding="utf-8")
                ok.append(f"L{line_no} PATCH {dest.relative_to(ROOT)}")
    return ok, fail


def main() -> None:
    restored = extract_zip()
    ok, fail = replay()
    lines = [
        f"extracted {len(restored)} files from zip",
        f"replay ok {len(ok)}",
        f"replay fail {len(fail)}",
        "",
        "== FAIL ==",
        *fail,
        "",
        "== OK ==",
        *ok,
    ]
    LOG.write_text("\n".join(lines), encoding="utf-8")
    print(f"extracted={len(restored)} ok={len(ok)} fail={len(fail)} log={LOG}")


if __name__ == "__main__":
    main()
