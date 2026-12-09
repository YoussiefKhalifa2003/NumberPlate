# -*- mode: python ; coding: utf-8 -*-
# PyInstaller recipe for PlateWatch.exe. Build with build_exe.bat.

from PyInstaller.utils.hooks import collect_submodules

hidden = collect_submodules("uvicorn") + collect_submodules("platewatch")

a = Analysis(
    ["run_platewatch.py"],
    pathex=[],
    binaries=[],
    datas=[("static", "static")],
    hiddenimports=hidden,
    excludes=["tkinter", "pytest", "PIL", "numpy", "pandas"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="PlateWatch",
    icon="assets/PlateWatch.ico",
    console=True,
    upx=False,
    version=None,
)
