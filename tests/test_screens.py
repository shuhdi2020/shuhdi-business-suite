# -*- coding: utf-8 -*-
"""اختبار دخان للواجهات — نظام التجارة والمحاسبة (دلفي).

يُشغَّل مع QT_QPA_PLATFORM=offscreen (بلا شاشة):
    QT_QPA_PLATFORM=offscreen python3 -m unittest tests.test_screens -v

يفحص:
1. استيراد كل وحدات الصفحات استيراداً ثابتاً (كما في main_window).
2. بناء النافذة الرئيسية كاملة وكل صفحاتها الاثنتي عشرة دون أي صفحة بديلة.
3. بناء كل صفحة على حدة واستدعاء refresh() دون استثناء.
4. تدفق نقطة البيع الأساسي (إضافة صنف للسلة + الإجماليات) دون اعتماد البيع.
5. بطاقة العميل: حفظ عميل بحقول دلفي كاملة (الهاتف يُحفظ بصفره الأول،
   رصيد أول مدة سالب) وظهوره في الجدول بالرصيد الصحيح.
6. عدم وجود أي نص «قيد التطوير» أو أي إشارة لاسم تجاري/شعار في الواجهات.
"""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import QObject

from app.database import init_db
from app import services as s

ADMIN = {"id": 1, "username": "admin", "full_name": "مدير النظام", "role": "admin",
         "permissions": ["*"]}


class ScreensSmokeTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)
        # الحوارات المنبثقة (QMessageBox) تحجب التنفيذ حتى في offscreen؛
        # تُستبدل بنسخ صامتة أثناء الاختبار فقط.
        cls._msgbox_orig = {}
        for name in ("information", "warning", "critical"):
            cls._msgbox_orig[name] = getattr(QMessageBox, name)
            setattr(QMessageBox, name, staticmethod(lambda *a, **k: None))
        cls._msgbox_orig["question"] = QMessageBox.question
        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

    @classmethod
    def tearDownClass(cls):
        for name, fn in cls._msgbox_orig.items():
            setattr(QMessageBox, name, fn)

    def setUp(self):
        self.con = init_db(":memory:")
        s.create_user(self.con, "admin", "admin123", "مدير النظام", "admin", must_change=0)
        self.con.commit()
        self.pid = s.create_product(self.con, "صابون سائل", barcode="2088",
                                    purchase_price=100, sale_price=150, qty=10)

    def tearDown(self):
        self.con.close()

    # -- 1. كل وحدات الصفحات تُستورد ثابتاً --
    def test_all_page_modules_import_statically(self):
        import app.ui.main_window as mw
        for name in ("dashboard", "pos", "purchases", "inventory", "parties", "counts",
                     "cashbox", "reports", "assets", "employees", "users", "settings"):
            self.assertIn(f"app.ui.{name}", sys.modules, f"وحدة app.ui.{name} غير مستوردة ثابتاً")
        self.assertFalse(hasattr(mw, "PlaceholderPage"), "يجب ألا توجد صفحة بديلة إطلاقاً")
        src = Path(mw.__file__).read_text(encoding="utf-8")
        self.assertNotIn("import importlib", src)
        self.assertNotIn("importlib.import_module", src)

    # -- 2. النافذة الرئيسية: 12 صفحة حقيقية --
    def test_main_window_builds_all_pages(self):
        from app.ui.main_window import MainWindow
        win = MainWindow(self.con, dict(ADMIN))
        self.assertFalse(hasattr(win, "nav"), "القائمة الجانبية المخفية أُزيلت")
        self.assertEqual(win.stack.count(), 12)
        expected = ["الشاشة الرئيسية", "نقطة بيع", "المشتريات", "بطاقة صنف", "بطاقة عميل",
                    "الجرد", "الصندوق والمصروفات", "التقارير", "الأصول", "الموظفون",
                    "المستخدمون والصلاحيات", "الإعدادات"]
        self.assertEqual(win._order, expected)
        for title in expected:
            page = win.pages[title]
            self.assertIsNotNone(page)
            self.assertNotIn("Placeholder", type(page).__name__)
            self.assertNotIn("قيد التطوير", page.__class__.__module__)
        # شريط القوائم العلوي موجود بأسمائه — بلا قوائم مكررة وبلا «بنود العمل» الميتة
        menus = [a.text() for a in win.menuBar().actions()]
        for name in ("حركة الفواتير", "عملاء", "المصروفات", "الأصول", "الموظفين",
                     "التقارير", "الصلاحيات", "الحاسبة", "حول", "خدمات الصيانة", "خروج"):
            self.assertIn(name, menus)
        for name in ("المعاملات المالية", "القوائم", "بنود العمل"):
            self.assertNotIn(name, menus)
        # القائمة الجانبية: عنصر واحد لكل صفحة من الصفحات الاثنتي عشرة — بلا تكرار
        from PySide6.QtWidgets import QToolBar
        self.assertEqual(len(win.findChildren(QToolBar)), 0)
        nav = win._nav_list
        labels = [nav.item(r).text() for r in range(nav.count())
                  if win._nav_map[r] is not None]
        self.assertEqual(labels, ["الرئيسية", "نقطة بيع", "المشتريات", "بطاقة صنف",
                                  "بطاقة عميل", "الجرد", "الصندوق والمصروفات",
                                  "التقارير", "الأصول", "الموظفون",
                                  "المستخدمون والصلاحيات", "الإعدادات"])
        headers = [nav.item(r).text() for r in range(nav.count())
                   if win._nav_map[r] is None]
        self.assertEqual(headers, ["الرئيسية", "البيع والشراء",
                                   "المال والتقارير", "الإدارة"])
        # التنقل بين كل الصفحات دون استثناء
        for title in expected:
            win.show_page(title)
            self.app.processEvents()
        win.close()

    # -- 3. كل صفحة تُبنى وتُحدَّث منفردة --
    def test_each_page_builds_and_refreshes(self):
        from app.ui.dashboard import DashboardPage
        from app.ui.pos import POSPage
        from app.ui.purchases import PurchasesPage
        from app.ui.inventory import InventoryPage
        from app.ui.parties import PartiesPage
        from app.ui.counts import CountsWidget
        from app.ui.cashbox import CashboxWidget
        from app.ui.reports import ReportsWidget
        from app.ui.assets import AssetsPage
        from app.ui.employees import EmployeesPage
        from app.ui.users import UsersWidget
        from app.ui.settings import SettingsWidget
        from app.ui.login import LoginDialog
        from app.ui.setup_wizard import SetupWizard
        classes = [DashboardPage, POSPage, PurchasesPage, InventoryPage, PartiesPage,
                   CountsWidget, CashboxWidget, ReportsWidget, AssetsPage, EmployeesPage,
                   UsersWidget, SettingsWidget]
        for cls in classes:
            with self.subTest(page=cls.__name__):
                page = cls(self.con, dict(ADMIN))
                page.refresh()
                self.app.processEvents()
        LoginDialog(self.con)
        SetupWizard(self.con)

    # -- 4. نقطة البيع: سلة + إجماليات --
    def test_pos_cart_and_totals(self):
        from app.ui.pos import POSPage
        pos = POSPage(self.con, dict(ADMIN))
        self.assertEqual(pos.lines_table.columnCount(), 9)  # تسعة أعمدة
        headers = [pos.lines_table.horizontalHeaderItem(c).text()
                   for c in range(pos.lines_table.columnCount())]
        self.assertEqual(headers[2], "الكود")
        self.assertEqual(headers[3], "الكمية بالقطعة")
        self.assertEqual(headers[5], "الكمية بالصندوق")
        self.assertEqual(headers[8], "الوحدة")
        self.assertGreaterEqual(pos.grid.count(), 1)  # شبكة الأصناف السريعة
        row = self.con.execute("SELECT * FROM products WHERE id=?", (self.pid,)).fetchone()
        pos._add_to_cart(dict(row))
        pos._add_to_cart(dict(row))
        self.assertEqual(len(pos.cart), 1)
        subtotal, total = pos._totals()
        self.assertEqual(total, 300)
        self.assertIn("300.00", pos.total_big.text())  # SDG بخانتين
        # أزرار الدفع السريع نسبية للإجمالي (300): الدقيق + التقريب لأعلى
        self.assertEqual(pos._quick_btns["exact"].text(), "300.00")
        self.assertEqual(pos._quick_btns["up100"].text(), "400.00")
        self.assertEqual(pos._quick_btns["up500"].text(), "500.00")
        self.assertEqual(pos._quick_btns["up1000"].text(), "1,000.00")
        pos._quick_pay("up500")
        self.assertEqual(pos.paid.value(), 500)
        # رسالة تأكيد البيع الآجل (دلفي) موجودة حرفياً
        from app.ui.pos import CREDIT_CONFIRM_MSG
        self.assertIn("المدفوع لا يساوي إجمالي الفاتورة", CREDIT_CONFIRM_MSG)

    # -- 5. بطاقة العميل: حقول دلفي كاملة --
    def test_customer_card_save_and_balance(self):
        from app.ui.parties import PartiesPage
        page = PartiesPage(self.con, dict(ADMIN))
        card = page.cust_tab
        self.assertEqual(card.table.columnCount(), 7)  # أعمدة دلفي السبعة
        self.assertEqual(len(card._side_buttons), 15)  # 15 زر كشوفات
        card._add()
        card.f_name.setText("عبدالرحمن الجنيدي")
        card.f_phone.setText("091245697")  # بصفر أول — يجب أن يُحفظ كما هو
        card.f_region.setCurrentText("مصراتة")
        card.f_rep.setCurrentText("سليم")
        card.f_opening.setValue(-450)  # مدين لنا 450
        card.sale_radios["جملة 1"].setChecked(True)
        card._save()
        self.assertEqual(card.table.rowCount(), 1)
        row = self.con.execute("SELECT * FROM customers WHERE name=?", ("عبدالرحمن الجنيدي",)).fetchone()
        self.assertEqual(row["phone"], "091245697")  # الصفر الأول محفوظ
        self.assertEqual(row["sale_type"], "جملة 1")
        self.assertEqual(row["region"], "مصراتة")
        self.assertEqual(row["sales_rep"], "سليم")
        self.assertEqual(s.customer_balance(self.con, row["id"]), -450)
        # ترقيم الفواتير في نقطة البيع يبدأ 97000001
        from app.ui.pos import _invoice_number
        self.assertEqual(_invoice_number(self.con), "97000001")

    # -- 7. التقارير تستخدم عملة النظام وخاناتها (SDG بخانتين) --
    def test_reports_use_base_currency(self):
        from app.ui.reports import ReportsWidget
        s.create_sale(self.con, None, [(self.pid, 2, 150)], paid=300)
        page = ReportsWidget(self.con, dict(ADMIN))
        headers, rows, totals = page._run_report("sales", "2000-01-01", "2100-01-01")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][5], "300.00")  # الإجمالي بخانتين
        self.assertIn("300.00 SDG", totals["إجمالي المبيعات"])

    # -- 8. الشاشة الرئيسية: ملخص اليوم فوق زري البيع والترجيع --
    def test_dashboard_shows_summary_and_buttons(self):
        from app.ui.dashboard import DashboardPage
        page = DashboardPage(self.con, dict(ADMIN))
        self.assertIsNotNone(page.summary)
        self.assertEqual(page.summary.cards["sales_today"].text(), "0.00 SDG")
        self.assertEqual(page.summary.cards["cash"].text(), "0.00 SDG")
        self.assertIn("SDG", page.hint.text())
        self.assertTrue(page.pos_btn.isEnabled())
        self.assertTrue(page.ret_btn.isEnabled())

    # -- 6. لا نص «قيد التطوير» ولا اسم/شعار في الواجهات --
    def test_no_placeholder_text_or_brand_in_ui(self):
        from app.ui.main_window import MainWindow
        win = MainWindow(self.con, dict(ADMIN))
        texts = []
        for title, page in win.pages.items():
            texts.append(title)
            for w in page.findChildren(QObject):
                try:
                    texts.append(w.text())
                except Exception:
                    pass
                try:
                    texts.append(w.windowTitle())
                except Exception:
                    pass
        joined = " ".join(t for t in texts if isinstance(t, str))
        self.assertNotIn("قيد التطوير", joined)
        self.assertNotIn("SHUHDI", joined)
        self.assertNotIn("شُهدي", joined)
        self.assertNotIn("دلفي", joined)
        win.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
