from pathlib import Path

needles = ["def predict_plate", "const Charts = (() => {", "function createPlanner"]
roots = [
    Path(r"C:\Users\y.khalifa\.cursor"),
    Path(r"C:\Users\y.khalifa\AppData\Roaming\Cursor"),
    Path(r"C:\Users\y.khalifa\AppData\Local\Cursor"),
]
exts = {".py", ".js", ".css", ".html", ".json", ".jsonl", ".txt", ".md"}
hits = []
for root in roots:
    if not root.exists():
        print("missing", root)
        continue
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if p.suffix.lower() not in exts:
            continue
        if p.stat().st_size > 20_000_000:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for n in needles:
            if n in text:
                hits.append((str(p), n, p.stat().st_size))
                break
print("hits", len(hits))
for h in hits[:80]:
    print(f"{h[2]:8d} {h[1][:24]:24s} {h[0]}")
