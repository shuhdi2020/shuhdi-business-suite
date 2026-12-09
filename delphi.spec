# -*- mode: python ; coding: utf-8 -*-
r"""PyInstaller spec — نظام التاجر للتجارة والمحاسبة (Windows فقط).
يُشغَّل من جذر المشروع على Windows:
    build_windows.bat
    أو: python -m PyInstaller delphi.spec --noconfirm --clean
الناتج: dist\Tajer.exe (ملف واحد، واجهة رسومية بلا نافذة طرفية).
ملاحظة: لا يُبنى هذا الملف على Linux/macOS — EXE ويندوز يُبنى على Windows فقط.
الاسم التجاري: التاجر (Tajer) — بلا شعار بعد (الشعار يُركَّب لاحقاً).
"""
from pathlib import Path
import os

block_cipher = None
ROOT = Path(SPECPATH)

# ترجمة Qt العربية (qtbase_ar.qm) داخل الـ EXE صراحةً — بلا هذا الملف تبقى
# حوارات Qt الجاهزة (إعداد الصفحة...) إنجليزية؛ خطافات PySide6 تجمع
# الترجمات عادةً، وهذا يضمن وجود الملف حتى لو تغيّر سلوك الخطافات.
try:
    import PySide6
    _qt_ar = os.path.join(os.path.dirname(PySide6.__file__), "Qt", "translations", "qtbase_ar.qm")
    _qt_ar_datas = [(_qt_ar, os.path.join("PySide6", "Qt", "translations"))] if os.path.exists(_qt_ar) else []
except Exception:
    _qt_ar_datas = []

a = Analysis(
    ["main.py"],
    pathex=[str(ROOT)],
    binaries=[],
    datas=_qt_ar_datas,
    hiddenimports=[
        # صفحات الواجهة مستوردة استيراداً ثابتاً في main_window، لكنها تُذكر هنا
        # أيضاً احتياطاً حتى يضمّها PyInstaller في الـ EXE دون أي استثناء
        "app.ui.dashboard", "app.ui.pos", "app.ui.purchases", "app.ui.inventory",
        "app.ui.parties", "app.ui.counts", "app.ui.cashbox", "app.ui.reports",
        "app.ui.assets", "app.ui.employees", "app.ui.users", "app.ui.settings",
        "app.ui.printing", "app.ui.theme", "app.ui.setup_wizard", "app.ui.login",
        "app.ui.main_window",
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
    name="Tajer",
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
    icon=None,              # بدون أيقونة مخصصة — بدون شعار بعد
)
