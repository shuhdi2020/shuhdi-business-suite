# -*- coding: utf-8 -*-
"""النافذة الرئيسية: قائمة جانبية أنيقة، صفحات تُستورد داخل try/except،
الصفحات غير الجاهزة بعد (الجرد/الصندوق/التقارير/المستخدمون/الإعدادات) تظهر صفحة «قيد التطوير» مؤقتاً.

ملاحظة مهمة للبناء: وحدات الصفحات مستوردة هنا استيراداً ثابتاً (وليس عبر
importlib فقط) حتى يراها PyInstaller ويضمّها في ملف EXE؛ الاستيراد الديناميكي
بأسماء نصية لا يكتشفه PyInstaller، فيفشل تحميل الصفحات في النسخة المبنية
وتظهر صفحة «قيد التطوير» بدلاً منها."""
import traceback
from pathlib import Path
from PySide6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QListWidget,
                               QListWidgetItem, QStackedWidget, QLabel, QStatusBar)
from PySide6.QtCore import Qt
from ..config import APP_NAME_AR, COLORS, data_dir
from ..database import get_setting
from .theme import has_perm, load_permissions
# استيراد ثابت لوحدات الصفحات حتى يضمّها PyInstaller في الـ EXE
from . import dashboard, pos, purchases, inventory, parties, counts, cashbox, reports, users, settings  # noqa: F401


def _log_page_error(title, exc):
    """يسجّل خطأ تحميل صفحة في ملف سجل بجانب قاعدة البيانات لتشخيصه لاحقاً."""
    try:
        log = data_dir() / "error.log"
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"\n[page-load] {title}: {exc!r}\n{traceback.format_exc()}")
    except Exception:
        pass


class PlaceholderPage(QWidget):
    def __init__(self, title, parent=None, error=""):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        t = QLabel(title); t.setObjectName("title"); lay.addWidget(t)
        lay.addWidget(QLabel("هذه الصفحة قيد التطوير في وحدة أخرى، وستتوفر قريباً."))
        if error:
            e = QLabel(f"سبب الفشل (للتشخيص): {error}")
            e.setWordWrap(True)
            lay.addWidget(e)
        lay.addStretch()

    def set_user(self, user):
        pass

    def refresh(self):
        pass


# (العنوان، مفتاح الصلاحية، وحدة الاستيراد، اسم الصنف)
PAGES = [
    ("لوحة التحكم", "", "app.ui.dashboard", "DashboardPage"),
    ("المبيعات POS", "sales.view", "app.ui.pos", "POSPage"),
    ("المشتريات", "purchases.view", "app.ui.purchases", "PurchasesPage"),
    ("المخزون", "inventory.view", "app.ui.inventory", "InventoryPage"),
    ("العملاء والموردون", "parties.view", "app.ui.parties", "PartiesPage"),
    ("الجرد", "counts.view", "app.ui.counts", "CountsWidget"),
    ("الصندوق", "cash.view", "app.ui.cashbox", "CashboxWidget"),
    ("التقارير", "reports.view", "app.ui.reports", "ReportsWidget"),
    ("المستخدمون", "users.view", "app.ui.users", "UsersWidget"),
    ("الإعدادات", "settings.view", "app.ui.settings", "SettingsWidget"),
]


class MainWindow(QMainWindow):
    def __init__(self, con, user, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        load_permissions(con, user)
        store = get_setting(con, "store_name", APP_NAME_AR)
        self.setWindowTitle(f"{store} — {APP_NAME_AR}")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(1200, 750)

        central = QWidget(); self.setCentralWidget(central)
        lay = QHBoxLayout(central)
        self.nav = QListWidget()
        self.nav.setFixedWidth(200)
        self.nav.currentRowChanged.connect(self._switch)
        lay.addWidget(self.nav)

        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)

        self.pages = []
        for title, perm, module, cls_name in PAGES:
            # إخفاء ما لا يملكه المستخدم (المدير يرى الكل)؛ صلاحية فارغة = ظاهرة للجميع
            if perm and not has_perm(user, perm):
                continue
            page = self._load_page(module, cls_name, title)
            self.pages.append(page)
            self.stack.addWidget(page)
            item = QListWidgetItem(title)
            self.nav.addItem(item)
        if self.nav.count():
            self.nav.setCurrentRow(0)

        status = QStatusBar()
        status.showMessage(f"المستخدم: {user.get('full_name') or user.get('username')} — الدور: {user.get('role')} — العملة: {get_setting(con, 'base_currency', 'SDG')}")
        self.setStatusBar(status)

    def _load_page(self, module, cls_name, title):
        try:
            import importlib
            mod = importlib.import_module(module)
            cls = getattr(mod, cls_name)
            try:
                page = cls(self.con, self.user)
            except TypeError:
                # بعض الصفحات بصيغة (con, parent=None) — مرّر الاتصال فقط ثم set_user
                page = cls(self.con)
            if hasattr(page, "set_user"):
                try: page.set_user(self.user)
                except Exception: pass
            return page
        except Exception as exc:
            _log_page_error(title, exc)
            return PlaceholderPage(title, error=f"{type(exc).__name__}: {exc}")

    def _switch(self, row):
        if row < 0 or row >= len(self.pages):
            return
        self.stack.setCurrentIndex(row)
        page = self.pages[row]
        if hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception:
                pass
