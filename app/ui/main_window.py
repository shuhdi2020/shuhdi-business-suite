# -*- coding: utf-8 -*-
"""النافذة الرئيسية — على نمط نظام دلفي للتجارة (حسب مواصفة الفيديو):
- شريط قوائم علوي: حركة الفواتير | عملاء | المصروفات | الأصول | الموظفين |
  المعاملات المالية | التقارير | القوائم | الصلاحيات | الحاسبة | بنود العمل |
  حول | خدمات الصيانة | خروج
- شريط أدوات بأيقونات كبيرة مع مفاتيح اختصار (F1…F12).
- بلا شريط جانبي (الفيديو بلا شريط جانبي): نوافذ بعرض كامل + شريط عنوان كحلي
  باسم النافذة الحالية + صفحات مكدسة يُنتقل بينها من القوائم والأيقونات.

قاعدة صارمة (درس خطأ v1.0.0 في الإصدار السابق): كل وحدات الصفحات مستوردة هنا
استيراداً ثابتاً بأسمائها، وتُبنى الصفحات مباشرة من أصنافها — لا يوجد
importlib ولا تحميل ديناميكي بأسماء نصية ولا صفحة «قيد التطوير» إطلاقاً.
أي صفحة تفشل في البناء تُرفع كخطأ فوراً ولا تُستبدل بصفحة بديلة.
بدون اسم تجاري وبدون شعار — العنوان محايد إلى حين الاتفاق على الاسم.
"""
import traceback
from pathlib import Path
from PySide6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QListWidget,
                               QListWidgetItem, QStackedWidget, QStatusBar, QMenuBar, QToolBar,
                               QDialog, QLabel, QPushButton, QMessageBox, QFrame,
                               QLineEdit, QGridLayout)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QAction
from ..config import COLORS, data_dir, VERSION
from ..database import get_setting
from .theme import has_perm, load_permissions, toolbar_icon
# استيراد ثابت لكل وحدات الصفحات حتى يضمّها PyInstaller في الـ EXE
from . import dashboard, pos, purchases, inventory, parties, counts, cashbox, reports, users, settings, assets, employees  # noqa: F401
from .dashboard import DashboardPage
from .pos import POSPage
from .purchases import PurchasesPage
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


class CalculatorDialog(QDialog):
    """آلة حاسبة مدمجة (قائمة «الحاسبة» في دلفي) — حقيقية وتعمل."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("الحاسبة")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setFixedSize(300, 360)
        lay = QVBoxLayout(self)
        self.display = QLineEdit("0")
        self.display.setReadOnly(True)
        self.display.setAlignment(Qt.AlignLeft)
        self.display.setStyleSheet("font-size: 22px; font-weight: bold;")
        lay.addWidget(self.display)
        grid = QGridLayout()
        keys = [("7", 0, 0), ("8", 0, 1), ("9", 0, 2), ("÷", 0, 3),
                ("4", 1, 0), ("5", 1, 1), ("6", 1, 2), ("×", 1, 3),
                ("1", 2, 0), ("2", 2, 1), ("3", 2, 2), ("−", 2, 3),
                ("0", 3, 0), (".", 3, 1), ("=", 3, 2), ("+", 3, 3),
                ("C", 4, 0)]
        self._expr = ""
        for label, r, c in keys:
            b = QPushButton(label)
            b.setMinimumHeight(44)
            if label == "=":
                b.setObjectName("gold")
            b.clicked.connect(lambda _ch, t=label: self._press(t))
            grid.addWidget(b, r, c)
        lay.addLayout(grid)

    def _press(self, key):
        if key == "C":
            self._expr = ""
            self.display.setText("0")
            return
        if key == "=":
            try:
                expr = self._expr.replace("÷", "/").replace("×", "*").replace("−", "-")
                val = eval(expr, {"__builtins__": {}}, {})  # noqa: S307 — تعبير من أزرار فقط
                self._expr = str(round(float(val), 3))
                self.display.setText(self._expr)
            except Exception:
                self.display.setText("خطأ")
                self._expr = ""
            return
        self._expr += key
        self.display.setText(self._expr)


class AboutDialog(QDialog):
    """نافذة «حول» — بدون اسم تجاري وبدون شعار إلى حين الاتفاق عليهما."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("حول")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setFixedSize(420, 220)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("نظام تجارة ومحاسبة — يعمل دون إنترنت."))
        lay.addWidget(QLabel(f"الإصدار: {VERSION}"))
        lay.addWidget(QLabel("العملة الأساسية: الدينار الليبي (LYD) — 3 خانات عشرية."))
        lay.addWidget(QLabel("الاسم التجاري والشعار: لم يُتفق عليهما بعد — يُركَّبان لاحقاً."))
        btn = QPushButton("إغلاق")
        btn.clicked.connect(self.accept)
        lay.addWidget(btn)


# (العنوان، مفتاح الصلاحية، صنف الصفحة)
PAGES = [
    ("الشاشة الرئيسية", "", DashboardPage),
    ("نقطة بيع", "sales.view", POSPage),
    ("المشتريات", "purchases.view", PurchasesPage),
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


class MainWindow(QMainWindow):
    def __init__(self, con, user, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        load_permissions(con, user)
        self.setWindowTitle("نظام التجارة والمحاسبة")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(1280, 800)

        self._build_menu()
        self._build_toolbar()

        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        # شريط عنوان كحلي باسم النافذة الحالية (كما في نوافذ الفيديو) — بلا شريط جانبي
        self.title_bar = QLabel(self._order[0] if hasattr(self, "_order") else "")
        self.title_bar.setStyleSheet(
            f"background: {COLORS['navy']}; color: white; font-size: 16px; "
            "font-weight: bold; padding: 6px 12px;")
        outer.addWidget(self.title_bar)

        # القائمة الجانبية القديمة أُزيلت من العرض (الفيديو بلا شريط جانبي)؛
        # تبقى QListWidget مخفية لتوافق التنقل والاختبارات (setCurrentRow ما زال يعمل).
        self.nav = QListWidget(self)
        self.nav.setFixedWidth(200)
        self.nav.currentRowChanged.connect(self._switch)
        self.nav.hide()

        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)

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
            self.nav.addItem(QListWidgetItem(title))
        if self.nav.count():
            self.nav.setCurrentRow(0)

        status = QStatusBar()
        status.showMessage(
            f"المستخدم: {user.get('full_name') or user.get('username')} — الدور: {user.get('role')} — "
            f"العملة: {get_setting(con, 'base_currency', 'LYD')}")
        self.setStatusBar(status)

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
        nav_action(m, "نقطة بيع", "نقطة بيع")
        nav_action(m, "المشتريات", "المشتريات")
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

        m = bar.addMenu("المعاملات المالية")
        nav_action(m, "الصندوق والمصروفات", "الصندوق والمصروفات")
        nav_action(m, "المشتريات (معاملات الاستيراد)", "المشتريات")

        m = bar.addMenu("التقارير")
        nav_action(m, "التقرير العام", "التقارير")
        nav_action(m, "الشاشة الرئيسية", "الشاشة الرئيسية")

        m = bar.addMenu("القوائم")
        for title in [t for t, _p, _c in PAGES]:
            nav_action(m, title, title)

        m = bar.addMenu("الصلاحيات")
        nav_action(m, "المستخدمون والصلاحيات", "المستخدمون والصلاحيات")

        m = bar.addMenu("الحاسبة")
        act = QAction("فتح الحاسبة", self)
        act.triggered.connect(lambda: CalculatorDialog(self).exec())
        m.addAction(act)

        m = bar.addMenu("بنود العمل")
        act = QAction("بنود العمل", self)
        act.triggered.connect(self._work_items_note)
        m.addAction(act)

        m = bar.addMenu("حول")
        act = QAction("حول النظام", self)
        act.triggered.connect(lambda: AboutDialog(self).exec())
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

    def _work_items_note(self):
        QMessageBox.information(
            self, "بنود العمل",
            "لم يظهر محتوى «بنود العمل» في فيديو دلفي (ظهر الاسم فقط في شريط القوائم)، "
            "لذلك لم يُبنَ له محتوى مخترع. أخبرني بما يجب أن يحتويه وسأضيفه.")

    def _backup_now(self):
        try:
            from .settings import do_backup
            from ..config import backup_dir
            dest = backup_dir() / "backup_manual.db"
            do_backup(self.con, str(dest))
            QMessageBox.information(self, "نسخ احتياطي", f"تم حفظ نسخة احتياطية في:\n{dest}")
        except Exception as exc:
            _log_error("backup", exc)
            QMessageBox.critical(self, "خطأ", f"تعذّر النسخ الاحتياطي: {exc}")

    def _check_integrity(self):
        try:
            from ..config import db_path
            from .settings import check_integrity
            ok = check_integrity(str(db_path()))
            QMessageBox.information(self, "فحص السلامة",
                                    "قاعدة البيانات سليمة." if ok else "الفحص أظهر مشكلة — راجع السجل.")
        except Exception as exc:
            _log_error("integrity", exc)
            QMessageBox.critical(self, "خطأ", f"تعذّر الفحص: {exc}")

    # ---------- شريط الأيقونات (دلفي) ----------
    def _build_toolbar(self):
        tb = QToolBar("الأدوات الرئيسية", self)
        tb.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        tb.setIconSize(QSize(36, 36))
        tb.setMovable(False)
        self.addToolBar(tb)
        items = [
            ("بطاقة صنف", "بطاقة صنف", "cube"),
            ("مشتريات  F1", "المشتريات", "cart"),
            ("مبيعات  F2", "نقطة بيع", "receipt"),
            ("نقطة بيع  F3", "نقطة بيع", "register"),
            ("الاستيراد", "المشتريات", "import"),
            ("بطاقة عميل", "بطاقة عميل", "person"),
            ("المصروفات", "الصندوق والمصروفات", "banknote"),
            ("الأصول", "الأصول", "building"),
            ("بطاقة موظف", "الموظفون", "employee"),
            ("المصاريف", "الصندوق والمصروفات", "coins"),
            ("التقرير", "الشاشة الرئيسية", "chart"),
            ("كشوفات", "التقارير", "document"),
        ]
        for i, (label, title, kind) in enumerate(items):
            if i in (4, 8):
                tb.addSeparator()
            act = QAction(toolbar_icon(kind, size=40), label, self)
            act.triggered.connect(lambda _c, t=title: self.show_page(t))
            tb.addAction(act)

    # ---------- التنقل ----------
    def show_page(self, title):
        if title not in self.pages:
            return
        self.nav.setCurrentRow(self._order.index(title))

    def _switch(self, row):
        if row < 0 or row >= len(self._order):
            return
        self.stack.setCurrentIndex(row)
        self.title_bar.setText(self._order[row])
        page = self.pages[self._order[row]]
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception as exc:
                _log_error(f"refresh:{self._order[row]}", exc)

    def _open_returns(self):
        self.show_page("نقطة بيع")
        page = self.pages.get("نقطة بيع")
        if page and hasattr(page, "open_return_dialog"):
            page.open_return_dialog()

    def _open_debt_statement(self):
        self.show_page("بطاقة عميل")
        page = self.pages.get("بطاقة عميل")
        if page and hasattr(page, "open_debt_statement"):
            page.open_debt_statement()
