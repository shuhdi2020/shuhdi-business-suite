# -*- coding: utf-8 -*-
"""النافذة الرئيسية — على نمط نظام دلفي للتجارة (حسب مواصفة الفيديو):
- شريط قوائم علوي: حركة الفواتير | عملاء | المصروفات | الأصول | الموظفين |
  التقارير | الصلاحيات | الحاسبة | حول | خدمات الصيانة | خروج
  (بلا قوائم مكررة وبلا قائمة «بنود العمل» الميتة).
- قائمة جانبية كحلية (يمين النافذة): شعار «التاجر» + عنصر واحد لكل صفحة
  بأيقونة موحدة وتسمية واضحة وخط بارز، مع تمييز القسم النشط؛
  التنقل عبر فهرس الصفحة.
- نوافذ بعرض كامل + شريط عنوان كحلي باسم النافذة الحالية + صفحات مكدسة
  يُنتقل بينها من القائمة الجانبية أو القوائم أو الاختصارات.

قاعدة صارمة (درس خطأ v1.0.0 في الإصدار السابق): كل وحدات الصفحات مستوردة هنا
استيراداً ثابتاً بأسمائها، وتُبنى الصفحات مباشرة من أصنافها — لا يوجد
importlib ولا تحميل ديناميكي بأسماء نصية ولا صفحة «قيد التطوير» إطلاقاً.
أي صفحة تفشل في البناء تُرفع كخطأ فوراً ولا تُستبدل بصفحة بديلة.
بدون اسم تجاري وبدون شعار — العنوان محايد إلى حين الاتفاق على الاسم.
"""
import traceback
from datetime import datetime
from pathlib import Path
from PySide6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
                               QStackedWidget, QStatusBar, QMenuBar,
                               QDialog, QLabel, QPushButton, QFrame,
                               QLineEdit, QGridLayout, QListWidget, QListWidgetItem,
                               QSizePolicy)
from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QKeySequence, QShortcut
from ..config import COLORS, data_dir, VERSION, BASE_CURRENCY, currency_label, currency_name, APP_NAME_AR, role_name
from ..database import get_setting
from .theme import has_perm, load_permissions, toolbar_icon, developer_credit, msg_error, msg_info
# استيراد ثابت لكل وحدات الصفحات حتى يضمّها PyInstaller في الـ EXE
from . import dashboard, pos, purchases, inventory, parties, counts, cashbox, reports, users, settings, assets, employees  # noqa: F401
from .dashboard import DashboardPage
from .pos import POSWindow, ReturnWindow
from .purchases import PurchasesWindow
from .inventory import InventoryPage
from .parties import PartiesPage
from .counts import CountsWidget
from .cashbox import CashboxWidget
from .reports import ReportsWidget
from .assets import AssetsPage
from .employees import EmployeesPage
from .users import UsersWidget
from .settings import SettingsWidget


def _log_error(where, exc):
    """يسجّل أي خطأ في ملف سجل بجانب قاعدة البيانات لتشخيصه لاحقاً."""
    try:
        log = data_dir() / "error.log"
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"\n[{where}] {exc!r}\n{traceback.format_exc()}")
    except Exception:
        pass


def _fmt_num(value):
    """رقم بلا أصفار زائدة: 15.0 ← «15»، و 0.5 ← «0.5»."""
    s = f"{float(value):.10f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-") else "0"


def _safe_eval(expr):
    """مقيّم حسابي آمن بلا eval إطلاقاً: أرقام و + − × ÷ فقط،
    مع أولوية × ÷ على + −. أي تعبير غير صالح يرفع استثناء."""
    if expr.startswith("-"):
        expr = "0" + expr
    tokens = []
    num = ""
    for ch in expr:
        if ch.isdigit() or ch == ".":
            num += ch
        elif ch in "+-*/":
            if num:
                tokens.append(float(num))
                num = ""
            tokens.append(ch)
        else:
            raise ValueError("bad char")
    if num:
        tokens.append(float(num))
    if not tokens or isinstance(tokens[-1], str):
        raise ValueError("bad expr")
    # أولاً: × ÷
    out = [tokens[0]]
    i = 1
    while i < len(tokens):
        op, val = tokens[i], tokens[i + 1]
        if op == "*":
            out[-1] = out[-1] * val
        elif op == "/":
            if val == 0:
                raise ZeroDivisionError("div by zero")
            out[-1] = out[-1] / val
        else:
            out.append(op)
            out.append(val)
        i += 2
    # ثانياً: + −
    result = out[0]
    i = 1
    while i < len(out):
        result = result + out[i + 1] if out[i] == "+" else result - out[i + 1]
        i += 2
    return result


class CalculatorDialog(QDialog):
    """آلة حاسبة احترافية على نمط الحاسبة الحديثة: شاشة كحلية برقم كبير
    يميناً وسطر العملية فوقه، أزرار متساوية مربعة بمحاذاة دقيقة،
    أرقام بيضاء وعوامل زرقاء مخملية و«=» خضراء و«C» حمراء،
    ودعم كامل للوحة المفاتيح — بلا eval إطلاقاً."""

    _BTN = ("font-size: 20px; font-weight: bold; border-radius: 6px; "
            "min-height: 56px; min-width: 0px;")
    _DIGIT = _BTN + f"background: white; color: {COLORS['navy']}; border: 1px solid {COLORS['grey']};"
    _OP = _BTN + f"background: {COLORS['royal']}; color: white; border: none;"
    _EQ = _BTN + f"background: {COLORS['green']}; color: white; border: none;"
    _CLR = _BTN + f"background: {COLORS['red']}; color: white; border: none;"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("الحاسبة")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(340, 500)
        self.setMinimumSize(300, 440)  # قابلة لتغيير الحجم — لا حجم ثابت
        self._expr = ""
        self._done = ""
        self._result = False
        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        # شاشة كحلية: سطر العملية صغير ذهبي، والنتيجة كبيرة بيضاء يميناً
        screen = QFrame()
        screen.setStyleSheet(f"background: {COLORS['navy']}; border-radius: 8px;")
        slay = QVBoxLayout(screen)
        slay.setContentsMargins(14, 10, 14, 10)
        slay.setSpacing(2)
        self.expr_label = QLabel("")
        self.expr_label.setAlignment(Qt.AlignRight)
        self.expr_label.setStyleSheet(f"font-size: 14px; color: {COLORS['gold']}; "
                                      "background: transparent;")
        slay.addWidget(self.expr_label)
        self.display = QLabel("0")
        self.display.setAlignment(Qt.AlignRight)
        self.display.setStyleSheet("font-size: 30px; font-weight: bold; color: white; "
                                   "background: transparent;")
        slay.addWidget(self.display)
        lay.addWidget(screen)
        # شبكة 4×5 بأعمدة متساوية تماماً — لا عمود يُقص ولا زر يختلف
        grid = QGridLayout()
        grid.setSpacing(6)
        for c in range(4):
            grid.setColumnStretch(c, 1)
            grid.setColumnMinimumWidth(c, 64)  # أعمدة متساوية تماماً — لا عمود أوسع من آخر
        for r in range(5):
            grid.setRowStretch(r, 1)
        keys = [("C", 0, 0, "clr"), ("⌫", 0, 1, "op"), ("%", 0, 2, "op"), ("÷", 0, 3, "op"),
                ("7", 1, 0, "dig"), ("8", 1, 1, "dig"), ("9", 1, 2, "dig"), ("×", 1, 3, "op"),
                ("4", 2, 0, "dig"), ("5", 2, 1, "dig"), ("6", 2, 2, "dig"), ("−", 2, 3, "op"),
                ("1", 3, 0, "dig"), ("2", 3, 1, "dig"), ("3", 3, 2, "dig"), ("+", 3, 3, "op"),
                ("0", 4, 0, "dig"), (".", 4, 2, "dig"), ("=", 4, 3, "eq")]
        for label, r, c, role in keys:
            b = QPushButton(label)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            b.setMinimumWidth(64)  # حد أدنى واحد لكل الأزرار — المحاذاة الدقيقة
            b.setFocusPolicy(Qt.NoFocus)  # لوحة المفاتيح تصل للنافذة دائماً
            b.setStyleSheet({"dig": self._DIGIT, "op": self._OP,
                             "eq": self._EQ, "clr": self._CLR}[role])
            b.clicked.connect(lambda _ch, t=label: self._press(t))
            span = 2 if label == "0" else 1
            grid.addWidget(b, r, c, 1, span)
        lay.addLayout(grid)

    def _show(self):
        if self._result:
            self.expr_label.setText(self._done)
        else:
            self.expr_label.setText(self._expr)
        self.display.setText(self._expr if self._expr else "0")

    def _current_has_dot(self):
        i = len(self._expr)
        while i > 0 and (self._expr[i - 1].isdigit() or self._expr[i - 1] == "."):
            if self._expr[i - 1] == ".":
                return True
            i -= 1
        return False

    def _apply_percent(self):
        i = len(self._expr)
        while i > 0 and (self._expr[i - 1].isdigit() or self._expr[i - 1] == "."):
            i -= 1
        if i == len(self._expr):
            return
        self._expr = self._expr[:i] + _fmt_num(float(self._expr[i:]) / 100)

    def _press(self, key):
        if key == "C":
            self._expr = ""
            self._done = ""
            self._result = False
            self._show()
            return
        if key == "⌫":
            self._expr = self._expr[:-1]
            self._result = False
            self._show()
            return
        if key == "%":
            self._apply_percent()
            self._show()
            return
        if key == "=":
            if not self._expr:
                return
            try:
                expr = self._expr.replace("÷", "/").replace("×", "*").replace("−", "-")
                val = _safe_eval(expr)
                self._done = self._expr + " ="
                self._expr = _fmt_num(round(float(val), 3))
                self._result = True
            except Exception:
                self._expr = ""
                self._done = ""
                self._result = False
                self.display.setText("خطأ")
                self.expr_label.setText("")
                return
            self._show()
            return
        if key in "÷×−+":
            if not self._expr:
                return
            if self._expr[-1] in "÷×−+":
                self._expr = self._expr[:-1] + key  # استبدال العامل الأخير
            else:
                self._expr += key
            self._result = False
            self._show()
            return
        # رقم أو نقطة
        if self._result:
            self._expr = ""
            self._done = ""
            self._result = False
        if key == "." and self._current_has_dot():
            return
        self._expr += key
        self._show()

    def keyPressEvent(self, event):
        k = event.key()
        t = event.text()
        if k in (Qt.Key_Return, Qt.Key_Enter):
            self._press("=")
        elif k == Qt.Key_Escape:
            self._press("C")
        elif k == Qt.Key_Backspace:
            self._press("⌫")
        elif t in "0123456789.+-*/%":
            self._press({"*": "×", "/": "÷", "-": "−"}.get(t, t))
        else:
            super().keyPressEvent(event)


class AboutDialog(QDialog):
    """نافذة «حول» — الاسم التجاري: التاجر؛ الشعار يُركَّب لاحقاً."""

    def __init__(self, parent=None, con=None):
        super().__init__(parent)
        self.con = con
        self.setWindowTitle("حول")
        self.setLayoutDirection(Qt.RightToLeft)
        # الارتفاع 320: المحتوى يحتاج 286 كحد أدنى (4 أسطر + شريط المصمم
        # + زر الإغلاق)، و250 السابقة كانت تسحق سطري المصمم فوق بعضهما.
        self.resize(420, 320)
        self.setMinimumSize(380, 300)  # قابلة لتغيير الحجم — لا حجم ثابت
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("التاجر — نظام تجارة ومحاسبة — يعمل دون إنترنت."))
        lay.addWidget(QLabel(f"الإصدار: {VERSION}"))
        _cur = get_setting(con, "base_currency", BASE_CURRENCY) if con is not None else BASE_CURRENCY
        lay.addWidget(QLabel(f"العملة الأساسية: {currency_label(_cur)}."))
        lay.addWidget(QLabel("الشعار: يُركَّب لاحقاً."))
        lay.addWidget(developer_credit())
        btn = QPushButton("إغلاق")
        btn.clicked.connect(self.accept)
        lay.addWidget(btn)


# أسماء الأيام والشهور بالعربية لعرض التاريخ والساعة في شريط الحالة.
_DAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
_MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
              "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def clock_text(now=None):
    """نص التاريخ والساعة الحية، مثال: «الأربعاء 09 ديسمبر 2026 | 09:05:22»."""
    now = now or datetime.now()
    return (f"{_DAYS_AR[now.weekday()]} {now.day:02d} {_MONTHS_AR[now.month - 1]} "
            f"{now.year} | {now.hour:02d}:{now.minute:02d}:{now.second:02d}")


# (العنوان، مفتاح الصلاحية، صنف الصفحة)
# نقطة البيع والمشتريات ليستا صفحتين في المكدس: نافذتان مستقلتان
# تملآن الشاشة وحدهما (أمر شُهدي 2026-12-10) — تُفتحان من القائمة
# الجانبية والقوائم والاختصارات.
PAGES = [
    ("الشاشة الرئيسية", "", DashboardPage),
    ("بطاقة صنف", "inventory.view", InventoryPage),
    ("بطاقة عميل", "parties.view", PartiesPage),
    ("الجرد", "counts.view", CountsWidget),
    ("الصندوق والمصروفات", "cash.view", CashboxWidget),
    ("التقارير", "reports.view", ReportsWidget),
    ("الأصول", "assets.view", AssetsPage),
    ("الموظفون", "employees.view", EmployeesPage),
    ("المستخدمون والصلاحيات", "users.view", UsersWidget),
    ("الإعدادات", "settings.view", SettingsWidget),
]


# مجموعات القائمة الجانبية: (عنوان المجموعة، [(التسمية، عنوان الصفحة، نوع الأيقونة)])
_NAV_GROUPS = [
    ("الرئيسية", [("الرئيسية", "الشاشة الرئيسية", "chart")]),
    ("البيع والشراء", [
        ("نقطة بيع", "نقطة بيع", "receipt"),
        ("المشتريات", "المشتريات", "cart"),
        ("بطاقة صنف", "بطاقة صنف", "cube"),
        ("بطاقة عميل", "بطاقة عميل", "person"),
        ("الجرد", "الجرد", "check"),
    ]),
    ("المال والتقارير", [
        ("الصندوق والمصروفات", "الصندوق والمصروفات", "banknote"),
        ("التقارير", "التقارير", "document"),
        ("الأصول", "الأصول", "building"),
    ]),
    ("الإدارة", [
        ("الموظفون", "الموظفون", "employee"),
        ("المستخدمون والصلاحيات", "المستخدمون والصلاحيات", "idcard"),
        ("الإعدادات", "الإعدادات", "gear"),
    ]),
]


class MainWindow(QMainWindow):
    def __init__(self, con, user, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        self._pos_window = None   # نافذة البيع المستقلة (تُبنى عند أول فتح)
        self._purchases_window = None  # نافذة المشتريات المستقلة (تُبنى عند أول فتح)
        self._ret_window = None   # نافذة الترجيع المستقلة من القائمة العلوية
        load_permissions(con, user)
        self.setWindowTitle(f"{APP_NAME_AR} — نظام التجارة والمحاسبة")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(1280, 800)
        # أصغر حجم مسموح: النافذة تتصغّر بحرية حتى هذا الحد، لا أقل —
        # وبداية التشغيل مملوءة الشاشة (من main.py).
        self.setMinimumSize(960, 600)

        self._build_menu()

        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # عمود المحتوى: شريط عنوان كحلي باسم النافذة الحالية + الصفحات المكدسة
        content = QWidget()
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.title_bar = QLabel("")
        self.title_bar.setStyleSheet(
            f"background: {COLORS['navy']}; color: white; font-size: 16px; "
            "font-weight: bold; padding: 6px 12px;")
        col.addWidget(self.title_bar)

        self.stack = QStackedWidget()
        col.addWidget(self.stack, 1)

        # بناء كل الصفحات مباشرة من أصنافها المستوردة ثابتاً — لا تحميل ديناميكي
        self.pages = {}  # title -> widget
        self._order = []
        for title, perm, cls in PAGES:
            if perm and not has_perm(user, perm):
                continue
            page = self._build_page(title, cls)
            self.pages[title] = page
            self._order.append(title)
            self.stack.addWidget(page)

        # اختصارات عامة للتنقل بين الصفحات — تعمل من أي صفحة
        self._build_shortcuts()
        # القائمة الجانبية (يمين النافذة في RTL) — تُبنى من الصفحات المتاحة فقط
        self._build_sidebar()
        outer.addWidget(self._sidebar)
        outer.addWidget(content, 1)

        if self._order:
            self._show_index(0)

        status = QStatusBar()
        status.showMessage(
            f"المستخدم: {user.get('full_name') or user.get('username')} — الدور: {role_name(user.get('role'))} — "
            f"العملة: {currency_name(get_setting(con, 'base_currency', BASE_CURRENCY))}")
        self.setStatusBar(status)
        # ساعة وتاريخ حيّان في شريط الحالة (مثل الأنظمة الكبيرة)، يتحدثان كل ثانية —
        # شارة كحلية بارزة بخط أبيض عريض حتى تُرى من بعيد.
        self._clock_label = QLabel(clock_text())
        self._clock_label.setStyleSheet(
            f"background: {COLORS['navy']}; color: white; font-weight: bold; "
            "font-size: 13px; border-radius: 10px; padding: 3px 12px;")
        status.addPermanentWidget(self._clock_label)
        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._tick_clock)
        self._clock_timer.start(1000)

    def _tick_clock(self):
        self._clock_label.setText(clock_text())

    def _build_page(self, title, cls):
        """يبني صفحة من صنفها المستورد ثابتاً؛ أي فشل يرفع الخطأ ولا يُخفى بصفحة بديلة."""
        try:
            page = cls(self.con, self.user)
        except TypeError:
            page = cls(self.con)
        if hasattr(page, "set_user"):
            try:
                page.set_user(self.user)
            except Exception:
                pass
        return page

    # ---------- شريط القوائم (دلفي) ----------
    def _build_menu(self):
        bar = QMenuBar(self)
        self.setMenuBar(bar)

        def nav_action(menu, label, title):
            act = QAction(label, self)
            act.triggered.connect(lambda: self.show_page(title))
            menu.addAction(act)

        m = bar.addMenu("حركة الفواتير")
        act = QAction("نقطة بيع", self)
        act.triggered.connect(self.open_pos_window)
        m.addAction(act)
        act = QAction("المشتريات", self)
        act.triggered.connect(self.open_purchases_window)
        m.addAction(act)
        act = QAction("المرتجعات (نقطة ترجيع)", self)
        act.triggered.connect(self._open_returns)
        m.addAction(act)
        nav_action(m, "التقارير", "التقارير")

        m = bar.addMenu("عملاء")
        nav_action(m, "بطاقة عميل", "بطاقة عميل")
        act = QAction("كشف الديون", self)
        act.triggered.connect(self._open_debt_statement)
        m.addAction(act)

        m = bar.addMenu("المصروفات")
        nav_action(m, "الصندوق والمصروفات", "الصندوق والمصروفات")

        m = bar.addMenu("الأصول")
        nav_action(m, "بطاقة أصل", "الأصول")

        m = bar.addMenu("الموظفين")
        nav_action(m, "بطاقة موظف", "الموظفون")

        m = bar.addMenu("التقارير")
        nav_action(m, "التقرير العام", "التقارير")

        m = bar.addMenu("الصلاحيات")
        nav_action(m, "المستخدمون والصلاحيات", "المستخدمون والصلاحيات")

        m = bar.addMenu("الحاسبة")
        act = QAction("فتح الحاسبة", self)
        act.triggered.connect(lambda: CalculatorDialog(self).exec())
        m.addAction(act)

        m = bar.addMenu("حول")
        act = QAction("حول النظام", self)
        act.triggered.connect(lambda: AboutDialog(self, con=self.con).exec())
        m.addAction(act)

        m = bar.addMenu("خدمات الصيانة")
        act = QAction("نسخ احتياطي الآن", self)
        act.triggered.connect(self._backup_now)
        m.addAction(act)
        act = QAction("فحص سلامة قاعدة البيانات", self)
        act.triggered.connect(self._check_integrity)
        m.addAction(act)

        m = bar.addMenu("خروج")
        act = QAction("إغلاق النظام", self)
        act.triggered.connect(self.close)
        m.addAction(act)

    def _backup_now(self):
        try:
            from .settings import do_backup
            from ..config import backup_dir
            dest = backup_dir() / "backup_manual.db"
            do_backup(self.con, str(dest))
            msg_info(self, "نسخ احتياطي", f"تم حفظ نسخة احتياطية في:\n{dest}")
        except Exception as exc:
            _log_error("backup", exc)
            msg_error(self, "خطأ", f"تعذّر النسخ الاحتياطي: {exc}")

    def _check_integrity(self):
        try:
            from ..config import db_path
            from .settings import check_integrity
            ok = check_integrity(str(db_path()))
            msg_info(self, "فحص السلامة",
                                    "قاعدة البيانات سليمة." if ok else "الفحص أظهر مشكلة — راجع السجل.")
        except Exception as exc:
            _log_error("integrity", exc)
            msg_error(self, "خطأ", f"تعذّر الفحص: {exc}")

    def _build_shortcuts(self):
        """اختصارات عامة للتنقل بين الصفحات (Alt+رقم) — تعمل من أي صفحة،
        وتظهر في تلميح كل عنصر في القائمة الجانبية حتى يتعلمها المستخدم
        من أول نظرة دون حفظ. نقطة البيع نافذة مستقلة لكن اختصارها Alt+2
        ثابت كما كان حين كانت صفحة."""
        keys = ["Alt+1", "Alt+2", "Alt+3", "Alt+4", "Alt+5", "Alt+6",
                "Alt+7", "Alt+8", "Alt+9", "Alt+0", "Alt+U", "Alt+E"]
        self._page_shortcuts = {}
        order = ["الشاشة الرئيسية", "نقطة بيع", "المشتريات"] + [t for t in self._order
                                                   if t != "الشاشة الرئيسية"]
        for idx, title in enumerate(order):
            if idx >= len(keys):
                break
            key = keys[idx]
            self._page_shortcuts[title] = key
            sc = QShortcut(QKeySequence(key), self)
            if title == "نقطة بيع":
                sc.activated.connect(self.open_pos_window)
            elif title == "المشتريات":
                sc.activated.connect(self.open_purchases_window)
            else:
                sc.activated.connect(lambda t=title: self.show_page(t))

    # ---------- القائمة الجانبية (هوية «التاجر» الفاخرة) ----------
    def _build_sidebar(self):
        """قائمة جانبية كحلية: شعار + عناصر تنقل موحدة (أيقونة + تسمية بخط بارز)
        في مجموعات هرمية، مع تمييز القسم النشط. تُبنى من الصفحات المتاحة فقط
        (تحترم الصلاحيات: الصفحة غير المتاحة لا تظهر أصلاً)."""
        frame = QFrame()
        frame.setFixedWidth(210)
        frame.setStyleSheet(f"background: {COLORS['navy']};")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        brand = QLabel(APP_NAME_AR)
        brand.setAlignment(Qt.AlignCenter)
        brand.setStyleSheet("font-size: 26px; font-weight: bold; color: white; "
                            "background: transparent; padding: 12px 0px 2px 0px;")
        lay.addWidget(brand)
        sub = QLabel("نظام التجارة والمحاسبة")
        sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet(f"font-size: 12px; color: {COLORS['gold']}; "
                          "background: transparent; padding: 0px 0px 14px 0px;")
        lay.addWidget(sub)
        div = QFrame()
        div.setFrameShape(QFrame.HLine)
        div.setStyleSheet(f"background: {COLORS['gold']}; max-height: 1px; margin: 0px 16px;")
        lay.addWidget(div)

        nav = QListWidget()
        nav.setIconSize(QSize(24, 24))
        nav.setStyleSheet(f"""
            QListWidget {{ background: transparent; border: none; outline: none; }}
            QListWidget::item {{ color: white; background: transparent; border: none;
                border-left: 4px solid transparent; padding: 9px 12px;
                font-size: 15px; font-weight: bold; }}
            QListWidget::item:hover {{ background: {COLORS['navy_light']}; }}
            QListWidget::item:selected {{ background: {COLORS['royal']};
                border-left: 4px solid {COLORS['gold']}; color: white; }}
        """)
        self._nav_map = []          # صف القائمة -> فهرس الصفحة في _order (None للعنوان)
        self._nav_row_for_page = {}  # فهرس الصفحة -> صف القائمة
        for header, items in _NAV_GROUPS:
            # نقطة البيع والمشتريات نافذتان مستقلتان لا صفحتان: تظهران في
            # القائمة إن كان للمستخدم الصلاحية، وتُفتحان بلا تبديل صفحة.
            visible = [(label, title, kind) for label, title, kind in items
                       if title in self.pages
                       or (title == "نقطة بيع" and has_perm(self.user, "sales.view"))
                       or (title == "المشتريات" and has_perm(self.user, "purchases.view"))]
            if not visible:
                continue
            hdr = QListWidgetItem(header)
            hdr.setFlags(Qt.ItemIsEnabled)  # عنوان مجموعة: ظاهر غير قابل للاختيار
            hf = QFont()
            hf.setBold(True)
            hf.setPixelSize(12)
            hdr.setFont(hf)
            hdr.setForeground(QColor(COLORS['gold']))
            hdr.setBackground(QColor(COLORS['royal_dark']))
            nav.addItem(hdr)
            self._nav_map.append(None)
            for label, title, kind in visible:
                item = QListWidgetItem(toolbar_icon(kind, size=32), label)
                sc = self._page_shortcuts.get(title, "")
                if sc:
                    item.setToolTip(f"{label} — {sc}")
                nav.addItem(item)
                if title == "نقطة بيع":
                    self._nav_map.append(-1)  # -1 = نافذة بيع مستقلة
                elif title == "المشتريات":
                    self._nav_map.append(-2)  # -2 = نافذة مشتريات مستقلة
                else:
                    self._nav_map.append(self._order.index(title))
                    self._nav_row_for_page[self._order.index(title)] = nav.count() - 1
        nav.currentRowChanged.connect(self._on_nav_row)
        lay.addWidget(nav, 1)
        self._nav_list = nav

        foot = QLabel(f"{self.user.get('full_name') or self.user.get('username')} — "
                      f"{role_name(self.user.get('role'))}")
        foot.setAlignment(Qt.AlignCenter)
        foot.setStyleSheet("font-size: 12px; color: #A9B4C4; "
                           "background: transparent; padding: 12px 8px;")
        lay.addWidget(foot)
        self._sidebar = frame

    def _on_nav_row(self, row):
        """نقرة في القائمة الجانبية: انتقل للصفحة؛ تجاهل عناوين المجموعات."""
        if row < 0 or row >= len(self._nav_map):
            return
        page_idx = self._nav_map[row]
        if page_idx is None:
            self._nav_list.blockSignals(True)
            self._nav_list.setCurrentRow(
                self._nav_row_for_page.get(self.stack.currentIndex(), 0))
            self._nav_list.blockSignals(False)
            return
        if page_idx == -1:
            # عنصر نافذة مستقلة (نقطة بيع): افتحها وأعد تمييز الصفحة الحالية
            self.open_pos_window()
            self._nav_list.blockSignals(True)
            self._nav_list.setCurrentRow(
                self._nav_row_for_page.get(self.stack.currentIndex(), 0))
            self._nav_list.blockSignals(False)
            return
        if page_idx == -2:
            # عنصر نافذة مستقلة (المشتريات): افتحها وأعد تمييز الصفحة الحالية
            self.open_purchases_window()
            self._nav_list.blockSignals(True)
            self._nav_list.setCurrentRow(
                self._nav_row_for_page.get(self.stack.currentIndex(), 0))
            self._nav_list.blockSignals(False)
            return
        if page_idx != self.stack.currentIndex():
            self._show_index(page_idx)

    # ---------- التنقل ----------
    def show_page(self, title):
        if title not in self.pages:
            return
        self._show_index(self._order.index(title))

    def _show_index(self, row):
        if row < 0 or row >= len(self._order):
            return
        self.stack.setCurrentIndex(row)
        self.title_bar.setText(self._order[row])
        if hasattr(self, "_nav_list") and row in self._nav_row_for_page:
            self._nav_list.blockSignals(True)
            self._nav_list.setCurrentRow(self._nav_row_for_page[row])
            self._nav_list.blockSignals(False)
        page = self.pages[self._order[row]]
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception as exc:
                _log_error(f"refresh:{self._order[row]}", exc)

    def open_pos_window(self):
        """نقطة بيع نافذة مستقلة مملوءة الشاشة — نافذة واحدة تُعاد استخدامها
        فتحافظ على السلة عند الرجوع للقائمة الرئيسية وفتحها من جديد."""
        if self._pos_window is None:
            self._pos_window = POSWindow(self.con, self.user, return_to=self)
        self._pos_window.show_standalone()

    def open_purchases_window(self):
        """المشتريات نافذة مستقلة مملوءة الشاشة — نفس نافذة البيع؛ نافذة
        واحدة تُعاد استخدامها."""
        if self._purchases_window is None:
            self._purchases_window = PurchasesWindow(self.con, self.user, return_to=self)
        self._purchases_window.show_standalone()

    def _open_returns(self):
        """نقطة ترجيع نافذة مستقلة — تُفتح من القائمة العلوية وتعود إليها."""
        if self._ret_window is None:
            self._ret_window = ReturnWindow(self.con, self.user, return_to=self)
        self._ret_window.show_standalone()

    def closeEvent(self, event):
        # خروج التطبيق كاملاً: أغلق النوافذ المستقلة إغلاقاً حقيقياً معه
        for w in (getattr(self, "_pos_window", None), getattr(self, "_purchases_window", None),
                  getattr(self, "_ret_window", None)):
            if w is not None:
                w.force_close()
        super().closeEvent(event)

    def _open_debt_statement(self):
        self.show_page("بطاقة عميل")
        page = self.pages.get("بطاقة عميل")
        if page and hasattr(page, "open_debt_statement"):
            page.open_debt_statement()
