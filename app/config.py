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

APP_NAME = "Tajer"       # الاسم التجاري (قرار المؤسس 2026-12-09)
APP_NAME_AR = "التاجر"    # الاسم التجاري بالعربية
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
    # هوية «التاجر» الفاخرة: كحلي ليلي + أزرق مخملي + شمبانيا، خلفية عاجية دافئة.
    "navy": "#18233F", "navy_light": "#232F4D", "royal": "#536D9D",
    "royal_dark": "#121A2E", "royal_light": "#7A8FB5",
    "gold": "#D7B8A1", "gold_light": "#EAD9C8",
    "white": "#FFFFFF", "light_grey": "#F5F0E9", "grey": "#E9ECF1",
    "text": "#292D38", "muted": "#737D8F",
    "green": "#1E9E6A", "red": "#D64545", "amber": "#E8A13D",
    "green_bg": "#E6F1EB", "red_bg": "#FDECEC", "amber_bg": "#FBF1DE",
    "select_blue": "#E8E5F0", "header_blue": "#18233F",
    "lavender": "#E8E5F0",
}
FONT_FAMILY = "Segoe UI"  # خط واضح؛ على لينكس يقع تلقائياً على بديل متاح

def data_dir() -> Path:
    # مجلد بيانات المستخدم — يبقى باسم TradingSystem عمداً حتى بعد تسمية
    # البرنامج «التاجر»، لئلا تفقد النسخ المثبتة قاعدة بياناتها القديمة.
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
