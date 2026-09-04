import zipfile
from pathlib import Path

zpath = Path(r"C:\Users\y.khalifa\Desktop\NumberPlate (2).zip")
with zipfile.ZipFile(zpath) as z:
    for n in z.namelist():
        info = z.getinfo(n)
        print(f"{info.file_size:10d}  {n}")
