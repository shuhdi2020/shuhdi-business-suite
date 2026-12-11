# -*- coding: utf-8 -*-
"""إعدادات عامة ومسارات البيانات — بدون اسم تجاري وبدون شعار (حسب الاتفاق مع المستخدم).
مجلد البيانات مستقل عن مجلد التثبيت حتى لا تضيع البيانات عند التحديث:
- Windows: %APPDATA%\\TradingSystem\\data.db
- Linux/macOS (للاختبار): ~/.trading-system/data.db
العملة الأساسية: الجنيه السوداني (SDG) بخانتين عشريتين.
قائمة العملات المدعومة (الكود: الاسم العربي، عدد الخانات العشرية) — تُستخدم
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
    """الاسم العربي لعملة ما (أو الكود نفسه إن لم تكن في القائمة)."""
    return CURRENCIES.get((code or "").upper(), ((code or ""), 2))[0] or (code or "")


# أسماء عربية قصيرة للعملات تُعرض بعد المبالغ بدلاً من الكود اللاتيني
# (البرنامج بالعربية فقط — لا مصطلح إنجليزي في أي شاشة).
CURRENCY_SHORT = {
    "SDG": "جنيه", "LYD": "دينار", "USD": "دولار", "SAR": "ريال",
    "AED": "درهم", "EGP": "جنيه", "EUR": "يورو",
}


def currency_short(code):
    """الاسم العربي القصير لعملة ما بعد المبالغ: «جنيه» لا «SDG»."""
    return CURRENCY_SHORT.get((code or "").upper(), currency_name(code))


def currency_label(code):
    """تسمية عرض للعملة بالعربية فقط: «الجنيه السوداني — خانة عشرية 2»."""
    code = (code or "").upper()
    return f"{currency_name(code)} — {currency_decimals(code)} خانات عشرية"


# أسماء الأدوار بالعربية — المفاتيح الداخلية تبقى كما هي في قاعدة البيانات
# (لئلا تنكسر قواعد البيانات المثبتة)، والعرض في كل الشاشات بالعربية فقط.
ROLE_NAMES = {
    "admin": "مدير النظام", "accountant": "محاسب", "cashier": "أمين صندوق",
    "storekeeper": "أمين مخزن", "custom": "دور مخصص",
}


def role_name(key):
    """الاسم العربي لدور ما؛ الأدوار المخصصة تُعرض باسمها كما كتبه المدير."""
    return ROLE_NAMES.get(key or "", key or "")


# أسماء الصلاحيات بالعربية — تُعرض في حوارات الأدوار بدلاً من مفاتيحها.
PERM_NAMES = {
    "sales.view": "عرض المبيعات", "sales.add": "إضافة فواتير بيع",
    "sales.discount": "منح خصم في البيع", "sales.credit": "البيع الآجل",
    "sales.*": "المبيعات (كلها)",
    "purchases.view": "عرض المشتريات", "purchases.*": "المشتريات (كلها)",
    "accounting.*": "المحاسبة (كلها)", "reports.*": "التقارير (كلها)",
    "reports.sales": "تقرير المبيعات", "reports.inventory": "تقرير المخزون",
    "reports.parties": "تقرير العملاء والموردين", "reports.accounting": "تقرير المحاسبة",
    "reports.cash": "تقرير الصندوق",
    "cash.view": "عرض الصندوق", "cash.*": "الصندوق (كله)",
    "cash.voucher": "سندات القبض والصرف", "cash.expense": "تسجيل مصروف",
    "cash.revenue": "تسجيل إيراد", "cash.transfer": "تحويل بين الصناديق",
    "cash.shift": "فتح وإغلاق الورديات", "cash.manage": "إدارة الصناديق",
    "parties.view": "عرض العملاء والموردين", "parties.*": "العملاء والموردون (كلهم)",
    "inventory.view": "عرض المخزون", "inventory.*": "المخزون (كله)",
    "counts.*": "الجرد (كله)", "counts.create": "إنشاء جرد", "counts.approve": "اعتماد الجرد",
    "users.manage": "إدارة المستخدمين والأدوار", "settings.manage": "إدارة الإعدادات",
}


def perm_name(key):
    """الاسم العربي لصلاحية ما."""
    return PERM_NAMES.get(key or "", key or "")


# أسماء أفعال وكيانات سجل العمليات بالعربية — تُعرض في جدول السجل.
ACTION_NAMES = {
    "create": "إنشاء", "open": "فتح", "close": "إغلاق",
    "approve": "اعتماد", "reverse_journal": "قيد عكسي",
}
ENTITY_NAMES = {
    "purchase_invoices": "فاتورة شراء", "sales_invoices": "فاتورة بيع",
    "returns": "مرتجع", "payments": "دفعة", "vouchers": "سند",
    "expenses": "مصروف", "revenues": "إيراد", "cash_movements": "حركة صندوق",
    "shifts": "وردية", "inventory_counts": "جرد", "journal_entries": "قيد محاسبي",
}


def action_name(key):
    return ACTION_NAMES.get(key or "", key or "")


def entity_name(key):
    return ENTITY_NAMES.get(key or "", key or "")


# أسماء عربية للمفاتيح الداخلية التي تظهر في الجداول والتقارير والفواتير —
# المفتاح الداخلي يبقى لاتينياً في قاعدة البيانات (لئلا تنكسر البيانات
# المثبتة)، والعرض في كل شاشة بالعربية فقط، بلا أي مصطلح إنجليزي ظاهر.
PAYMENT_TYPE_NAMES = {
    "cash": "نقدي", "credit": "آجل", "partial": "جزئي",
}


def payment_type_name(key):
    return PAYMENT_TYPE_NAMES.get(key or "", key or "")


CASH_MOVE_KIND_NAMES = {
    "sale": "مبيعات", "purchase": "مشتريات", "sale_return": "مرتجع بيع",
    "purchase_return": "مرتجع شراء", "payment": "دفعة", "voucher": "سند",
    "expense": "مصروف", "revenue": "إيراد", "transfer": "تحويل",
    "day_close": "تسكير اليوم",
}


def cash_move_kind_name(key):
    return CASH_MOVE_KIND_NAMES.get(key or "", key or "")


STOCK_REF_NAMES = {
    "purchase": "مشتريات", "sale": "مبيعات", "sale_return": "مرتجع بيع",
    "purchase_return": "مرتجع شراء", "inventory_count": "جرد",
    "adjust": "تعديل يدوي",
}


def stock_ref_name(key):
    return STOCK_REF_NAMES.get(key or "", key or "")


COUNT_STATUS_NAMES = {"draft": "مسودة", "approved": "معتمد"}


def count_status_name(key):
    return COUNT_STATUS_NAMES.get(key or "", key or "")


ACCOUNT_TYPE_NAMES = {
    "asset": "أصل", "liability": "التزام", "equity": "حقوق ملكية",
    "revenue": "إيراد", "expense": "مصروف",
}


def account_type_name(key):
    return ACCOUNT_TYPE_NAMES.get(key or "", key or "")


PAYMENT_METHOD_NAMES = {"cash": "نقدي"}


def payment_method_name(key):
    return PAYMENT_METHOD_NAMES.get(key or "", key or "")


VERSION = "1.0.6"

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
