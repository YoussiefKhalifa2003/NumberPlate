import sqlite3
from pathlib import Path

db = Path(
    r"C:\Users\y.khalifa\AppData\Roaming\Cursor\User\workspaceStorage"
    r"\4d0317b5f884ad03b20d4ad0b76f7b7e\state.vscdb"
)
con = sqlite3.connect(str(db))
print("tables:")
for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
    print(" ", row[0])
    try:
        n = con.execute(f"SELECT COUNT(*) FROM {row[0]}").fetchone()[0]
        print("   count", n)
        cols = [c[1] for c in con.execute(f"PRAGMA table_info({row[0]})")]
        print("   cols", cols)
    except sqlite3.Error as e:
        print("   err", e)

# sample keys
for table in ("ItemTable", "cursorDiskKV"):
    try:
        rows = con.execute(f"SELECT key FROM {table} LIMIT 40").fetchall()
    except sqlite3.Error:
        continue
    print("keys", table)
    for r in rows:
        print(" ", r[0][:200] if isinstance(r[0], str) else r[0])
