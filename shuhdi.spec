# -*- mode: python ; coding: utf-8 -*-
r"""PyInstaller spec — SHUHDI BUSINESS SUITE (Windows فقط).
يُشغَّل من جذر المشروع على Windows:
    build_windows.bat
    أو: python -m PyInstaller shuhdi.spec --noconfirm --clean
الناتج: dist\SHUHDI-Business-Suite.exe (ملف واحد، واجهة رسومية بلا نافذة طرفية).
ملاحظة: لا يُبنى هذا الملف على Linux/macOS — EXE ويندوز يُبنى على Windows فقط.
"""
import os
from pathlib import Path

block_cipher = None
ROOT = Path(SPECPATH)

# الأيقونة: تُستخدم فقط إن وُجد ملف .ico (PyInstaller على Windows يقبل .ico فقط).
icon_file = ROOT / "assets" / "logo" / "logo.ico"
ICON = str(icon_file) if icon_file.exists() else None

a = Analysis(
    ["main.py"],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[(str(ROOT / "assets" / "logo"), "assets/logo")],
    hiddenimports=[
        # صفحات الواجهة: تُحمَّل ديناميكياً عبر importlib في main_window،
        # فلا يكتشفها PyInstaller تلقائياً — بدونها تظهر «قيد التطوير»
        "app.ui.dashboard", "app.ui.pos", "app.ui.purchases", "app.ui.inventory",
        "app.ui.parties", "app.ui.counts", "app.ui.cashbox", "app.ui.reports",
        "app.ui.users", "app.ui.settings", "app.ui.printing", "app.ui.theme",
        "app.ui.setup_wizard", "app.ui.login", "app.ui.main_window",
        "app.services", "app.database", "app.models.accounting",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="SHUHDI-Business-Suite",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,          # windowed: بلا نافذة طرفية
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON,
)
