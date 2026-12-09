# -*- coding: utf-8 -*-
"""إعدادات عامة ومسارات البيانات — بدون اسم تجاري وبدون شعار (حسب الاتفاق مع المستخدم).
مجلد البيانات مستقل عن مجلد التثبيت حتى لا تضيع البيانات عند التحديث:
- Windows: %APPDATA%\\TradingSystem\\data.db
- Linux/macOS (للاختبار): ~/.trading-system/data.db
العملة الأساسية: الجنيه السوداني (SDG) بخانتين عشريتين.
قائمة العملات المدعومة (الرمز: الاسم العربي، عدد الخانات العشرية) — تُستخدم
لتنسيق المبالغ في كل الشاشات ولتغذية قوائم العملات في الإعدادات ومعالج الإعداد.
"""
import os, sys
from pathlib import Path

APP_NAME = ""          # بدون اسم تجاري — يُتفق عليه لاحقاً
APP_NAME_AR = ""       # بدون اسم تجاري — يُتفق عليه لاحقاً
TAGLINE = ""
DEVELOPER = ""
BASE_CURRENCY = "SDG"
CURRENCY_DECIMALS = 2
# (الاسم العربي، عدد الخانات العشرية) — الجنيه السوداني هو الافتراضي،
# والدينار الليبي وحده بثلاث خانات (كما في نظام دلفي القديم).
CURRENCIES = {
    "SDG": ("الجنيه السوداني", 2),
    "LYD": ("الدينار الليبي", 3),
    "USD": ("الدولار الأمريكي", 2),
    "SAR": ("الريال السعودي", 2),
    "AED": ("الدرهم الإماراتي", 2),
    "EGP": ("الجنيه المصري", 2),
    "EUR": ("اليورو", 2),
}


def currency_decimals(code):
    """عدد الخانات العشرية لعملة ما (افتراضياً 2؛ LYD بثلاث خانات)."""
    try:
        return int(CURRENCIES.get((code or "").upper(), ("", 2))[1])
    except Exception:
        return 2


def currency_name(code):
    """الاسم العربي لعملة ما (أو الرمز نفسه إن لم تكن في القائمة)."""
    return CURRENCIES.get((code or "").upper(), ((code or ""), 2))[0] or (code or "")


def currency_label(code):
    """تسمية عرض للعملة: «الجنيه السوداني (SDG) — خانة عشرية 2» مثلاً."""
    code = (code or "").upper()
    return f"{currency_name(code)} ({code}) — {currency_decimals(code)} خانات عشرية"
VERSION = "1.0.0"

# الألوان — كما في شاشات الفيديو: أزرق داكن جداً للشرائط العلوية، أزرق ملكي
# للأزرار والشبكات، رمادي فاتح لخلفيات النوافذ والجداول، أبيض للحقول،
# ذهبي لعناوين الشاشة الرئيسية، أحمر للأرصدة السالبة، أخضر للموجبة/القبول.
COLORS = {
    "navy": "#0A2A5E", "navy_light": "#1F5FA8", "royal": "#1F5FA8",
    "royal_dark": "#174A7C", "royal_light": "#2A6FC0",
    "gold": "#C9A227", "gold_light": "#E3C565",
    "white": "#FFFFFF", "light_grey": "#EDEFF2", "grey": "#C5CDD5",
    "text": "#1A2733", "muted": "#5A6B7A",
    "green": "#1E8E5A", "red": "#C0392B", "amber": "#B7791F",
    "select_blue": "#BFD9F2", "header_blue": "#1F5FA8",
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
