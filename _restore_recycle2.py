from pathlib import Path
import struct
from datetime import datetime, UTC

recycle = Path(r"C:\$Recycle.Bin\S-1-5-21-2209680335-2278292944-794799064-1010")
out = Path(r"C:\Users\y.khalifa\Desktop\NumberPlate\_restore_recycle.txt")
lines = []
for p in sorted(recycle.iterdir()):
    if not p.name.startswith("$I"):
        continue
    raw = p.read_bytes()
    path = ""
    if len(raw) >= 28:
        # Win10 $I: version(8) size(8) filetime(8) namelen(4) utf16 path
        version = int.from_bytes(raw[0:8], "little")
        size = int.from_bytes(raw[8:16], "little")
        ft = int.from_bytes(raw[16:24], "little")
        try:
            ts = datetime.fromtimestamp((ft - 116444736000000000) / 10_000_000, UTC)
        except Exception:
            ts = None
        namelen = int.from_bytes(raw[24:28], "little")
        path = raw[28:28 + namelen * 2].decode("utf-16le", errors="replace").rstrip("\x00")
        lines.append(f"{p.name} ver={version} size={size} ts={ts} path={path}")
    else:
        lines.append(f"{p.name} short {len(raw)}")
    rname = "$R" + p.name[2:]
    r = recycle / rname
    if r.exists():
        if r.is_dir():
            n = sum(1 for _ in r.rglob("*"))
            lines.append(f"  -> {rname} DIR entries~{n}")
            sample = [str(x.relative_to(r)) for x in list(r.rglob("*"))[:15]]
            lines.extend("     " + s for s in sample)
        else:
            lines.append(f"  -> {rname} file {r.stat().st_size}")
out.write_text("\n".join(lines), encoding="utf-8")
print("wrote", out, "lines", len(lines))
