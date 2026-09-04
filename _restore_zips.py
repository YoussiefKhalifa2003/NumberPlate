from pathlib import Path
import zipfile
from datetime import datetime

def stamp(p: Path):
    st = p.stat()
    return datetime.fromtimestamp(st.st_mtime).isoformat(sep=" ", timespec="seconds"), st.st_size

for name in ("NumberPlate.zip", "NumberPlate (2).zip"):
    p = Path(r"C:\Users\y.khalifa\Desktop") / name
    print("===", name, stamp(p))
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        print(" files", len(names))
        interesting = [n for n in names if n.replace("\\", "/").rstrip("/").endswith((
            "app.py", "app.js", "index.html", "styles.css", "i18n.js", "charts.js",
            "strategy.js", "predict.py", "dashboard.py", "train.py"
        ))]
        for n in interesting:
            info = z.getinfo(n)
            print(f"  {info.file_size:8d}  {n}")

recycle = Path(r"C:\$Recycle.Bin\S-1-5-21-2209680335-2278292944-794799064-1010")
for p in recycle.iterdir():
    if p.name.startswith("$I"):
        try:
            raw = p.read_bytes()
        except OSError as e:
            print("read fail", p, e)
            continue
        # Windows recycle $I files: original path is UTF-16 after a header
        text = raw.decode("utf-16le", errors="ignore")
        print(p.name, "sizeI", p.stat().st_size, "text", text.replace("\x00", " ")[:300])
