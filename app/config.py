# -*- coding: utf-8 -*-
"""إعدادات عامة ومسارات البيانات — بدون اسم تجاري وبدون شعار (حسب الاتفاق مع المستخدم).
مجلد البيانات مستقل عن مجلد التثبيت حتى لا تضيع البيانات عند التحديث:
- Windows: %APPDATA%\\TradingSystem\\data.db
- Linux/macOS (للاختبار): ~/.trading-system/data.db
العملة الأساسية: الدينار الليبي (LYD) بثلاث خانات عشرية، كما في نظام دلفي.
"""
import os, sys
from pathlib import Path

APP_NAME = ""          # بدون اسم تجاري — يُتفق عليه لاحقاً
APP_NAME_AR = ""       # بدون اسم تجاري — يُتفق عليه لاحقاً
TAGLINE = ""
DEVELOPER = ""
BASE_CURRENCY = "LYD"
CURRENCY_DECIMALS = 3
VERSION = "1.0.0"

# الألوان — أزرق داكن وأزرق ملكي وذهبي ورمادي فاتح (كما في شاشات دلفي)
COLORS = {
    "navy": "#0B2C4A", "navy_light": "#1F5FA8", "gold": "#C9A227",
    "gold_light": "#E3C565", "white": "#FFFFFF", "light_grey": "#F2F4F7",
    "grey": "#E8ECF0", "text": "#1A2733", "muted": "#6B7A88",
    "green": "#1E8E5A", "red": "#C0392B", "amber": "#B7791F",
}
FONT_FAMILY = "Segoe UI"  # خط واضح؛ على لينكس يقع تلقائياً على بديل متاح

def data_dir() -> Path:
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "TradingSystem"
    return Path.home() / ".trading-system"

def db_path() -> Path:
    d = data_dir(); d.mkdir(parents=True, exist_ok=True)
    return d / "data.db"

def backup_dir() -> Path:
    d = data_dir() / "backups"; d.mkdir(parents=True, exist_ok=True)
    return d
