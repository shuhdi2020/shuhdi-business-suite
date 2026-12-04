# -*- coding: utf-8 -*-
"""SHUHDI BUSINESS SUITE — إعدادات عامة ومسارات البيانات.
مجلد البيانات مستقل عن مجلد التثبيت حتى لا تضيع البيانات عند التحديث:
- Windows: %APPDATA%\\ShuhdiBusinessSuite\\data.db
- Linux/macOS (للاختبار): ~/.shuhdi/data.db
"""
import os, sys
from pathlib import Path

APP_NAME = "SHUHDI BUSINESS SUITE"
APP_NAME_AR = "شُهدي لإدارة الأعمال"
TAGLINE = "إدارة ذكية لأعمالك."
DEVELOPER = "شُهدي حيدر"
BASE_CURRENCY = "SDG"
VERSION = "1.0.1"  # 1.0.1: إصلاح تحميل صفحات الواجهة في الـ EXE (استيراد ثابت + hiddenimports) وإصلاح استيراد الطباعة في Qt6

# الألوان — كحلي بترولي داكن، ذهبي هادئ
COLORS = {
    "navy": "#0B2C4A", "navy_light": "#14486E", "gold": "#C9A227",
    "gold_light": "#E3C565", "white": "#FFFFFF", "light_grey": "#F2F4F7",
    "grey": "#E8ECF0", "text": "#1A2733", "muted": "#6B7A88",
    "green": "#1E8E5A", "red": "#C0392B", "amber": "#B7791F",
}
FONT_FAMILY = "Segoe UI"  # خط واضح؛ على لينكس يقع تلقائياً على بديل متاح

def data_dir() -> Path:
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "ShuhdiBusinessSuite"
    return Path.home() / ".shuhdi"

def db_path() -> Path:
    d = data_dir(); d.mkdir(parents=True, exist_ok=True)
    return d / "data.db"

def backup_dir() -> Path:
    d = data_dir() / "backups"; d.mkdir(parents=True, exist_ok=True)
    return d
