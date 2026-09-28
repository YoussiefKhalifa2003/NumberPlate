import os
from pathlib import Path

# Recycle bin SID folders
root = Path(r"C:\$Recycle.Bin")
print("recycle exists", root.exists())
if root.exists():
    try:
        for p in root.iterdir():
            print("sid", p.name)
            try:
                kids = list(p.iterdir())[:20]
                print("  kids", len(list(p.iterdir())))
                for k in kids:
                    print(" ", k.name, k.stat().st_size if k.is_file() else "dir")
            except PermissionError as e:
                print("  perm", e)
    except PermissionError as e:
        print("root perm", e)

# Windows File History
fh = Path(r"C:\Users\y.khalifa\AppData\Local\Microsoft\Windows\FileHistory")
print("filehistory", fh.exists(), list(fh.glob('*'))[:10] if fh.exists() else None)

# Volume shadow via wmic is slow; skip
# Search Desktop for leftover copies
desk = Path(r"C:\Users\y.khalifa\Desktop")
for p in desk.iterdir():
    if "plate" in p.name.lower() or "number" in p.name.lower():
        print("desktop", p)
