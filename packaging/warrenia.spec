# -*- mode: python ; coding: utf-8 -*-
"""Ejecutable de ventana con las librerías nativas que PyInstaller no sigue solo."""

from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = []
binaries = []
hiddenimports = collect_submodules("warrenia")
datas += [("../src/warrenia/ui/icon.png", "warrenia/ui")]
for package in ("PyQt6", "yfinance", "curl_cffi", "certifi", "polars", "pandas", "openpyxl"):
    package_datas, package_binaries, package_hidden = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden

a = Analysis(
    ["entry.py"],
    pathex=["../src"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="WarrenIA",
    icon="warrenia.ico",
    console=False,
    upx=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="WarrenIA",
)
