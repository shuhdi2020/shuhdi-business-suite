# -*- coding: utf-8 -*-
"""اختبار دخان للواجهات — نظام التجارة والمحاسبة (دلفي).

يُشغَّل مع QT_QPA_PLATFORM=offscreen (بلا شاشة):
    QT_QPA_PLATFORM=offscreen python3 -m unittest tests.test_screens -v

يفحص:
1. استيراد كل وحدات الصفحات استيراداً ثابتاً (كما في main_window).
2. بناء النافذة الرئيسية كاملة وكل صفحاتها العشر دون أي صفحة بديلة،
   ونقطة البيع والمشتريات نافذتان مستقلتان تملآن الشاشة وحدهما.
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

from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog, QPushButton, QWizard
from PySide6.QtCore import QObject

from app.database import init_db
from app import services as s

ADMIN = {"id": 1, "username": "admin", "full_name": "مدير النظام", "role": "admin",
         "permissions": ["*"]}


class ScreensSmokeTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)
        # الحوارات المنبثقة تحجب التنفيذ حتى في offscreen؛ تُستبدل بنسخ
        # صامتة أثناء الاختبار فقط. المساعدات العربية تبني QMessageBox
        # وتستدعي exec، وحوارات الإدخال تستدعي QInputDialog.exec.
        from PySide6.QtWidgets import QDialog
        cls._msgbox_exec_orig = QMessageBox.exec
        QMessageBox.exec = lambda self: QMessageBox.Accepted
        cls._input_exec_orig = QInputDialog.exec
        QInputDialog.exec = lambda self: QDialog.Accepted

    @classmethod
    def tearDownClass(cls):
        QMessageBox.exec = cls._msgbox_exec_orig
        QInputDialog.exec = cls._input_exec_orig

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

    # -- 2. النافذة الرئيسية: 11 صفحة حقيقية + نقطة بيع نافذة مستقلة --
    def test_main_window_builds_all_pages(self):
        from app.ui.main_window import MainWindow
        win = MainWindow(self.con, dict(ADMIN))
        self.assertFalse(hasattr(win, "nav"), "القائمة الجانبية المخفية أُزيلت")
        self.assertEqual(win.stack.count(), 10)
        expected = ["الشاشة الرئيسية", "بطاقة صنف", "بطاقة عميل",
                    "الجرد", "الصندوق والمصروفات", "التقارير", "الأصول", "الموظفون",
                    "المستخدمون والصلاحيات", "الإعدادات"]
        self.assertEqual(win._order, expected)
        self.assertNotIn("نقطة بيع", win.pages, "نقطة البيع نافذة مستقلة لا صفحة")
        self.assertNotIn("المشتريات", win.pages, "المشتريات نافذة مستقلة لا صفحة")
        # نقطة البيع والمشتريات في القائمة الجانبية عنصرا نافذتين
        # (العلامتان -1 و -2) باختصاري Alt+2 و Alt+3
        self.assertIn(-1, win._nav_map)
        self.assertIn(-2, win._nav_map)
        self.assertEqual(win._page_shortcuts.get("نقطة بيع"), "Alt+2")
        self.assertEqual(win._page_shortcuts.get("المشتريات"), "Alt+3")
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
        # القائمة الجانبية: عنصر واحد لكل صفحة من الصفحات العشر + عنصرا
        # النافذتين المستقلتين (البيع والمشتريات) — بلا تكرار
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
        self.assertEqual(headers[3], "الكمية\nبالقطعة")
        self.assertEqual(headers[5], "الكمية\nبالصندوق")
        self.assertEqual(headers[8], "الوحدة")
        self.assertGreaterEqual(pos.grid.count(), 1)  # شبكة الأصناف السريعة
        row = self.con.execute("SELECT * FROM products WHERE id=?", (self.pid,)).fetchone()
        pos._add_to_cart(dict(row))
        pos._add_to_cart(dict(row))
        self.assertEqual(len(pos.cart), 1)
        subtotal, total = pos._totals()
        self.assertEqual(total, 300)
        self.assertEqual(pos.total_big.text(), "300")
        # أزرار الدفع السريع نسبية للإجمالي (300): الدقيق + التقريب لأعلى
        self.assertEqual(pos._quick_btns["exact"].text(), "300")
        self.assertEqual(pos._quick_btns["up100"].text(), "400")
        self.assertEqual(pos._quick_btns["up500"].text(), "500")
        self.assertEqual(pos._quick_btns["up1000"].text(), "1,000")
        pos._quick_pay("up500")
        self.assertEqual(pos.paid.value(), 500)
        # رسالة تأكيد البيع الآجل (دلفي) موجودة حرفياً
        from app.ui.pos import CREDIT_CONFIRM_MSG
        self.assertIn("المدفوع لا يساوي إجمالي الفاتورة", CREDIT_CONFIRM_MSG)

    # -- 4ب. عمودا العبوة في نقطة البيع من بطاقة الصنف — لا صفر دائم --
    def test_pos_box_columns_use_pack_size(self):
        from app.ui.pos import POSPage
        pid2 = s.create_product(self.con, "سكر", barcode="3001",
                                purchase_price=4000, sale_price=500, qty=100,
                                pack_qty=12, pack_price=5000)
        pos = POSPage(self.con, dict(ADMIN))
        row = self.con.execute("SELECT * FROM products WHERE id=?", (pid2,)).fetchone()
        pos._add_to_cart(dict(row))
        for _ in range(11):
            pos._add_to_cart(dict(row))
        # 12 قطعة والعبوة فيها 12 قطعة = عبوة واحدة بسعر العبوة
        self.assertEqual(pos.lines_table.item(0, 5).text(), "1")
        self.assertIn("5,000", pos.lines_table.item(0, 6).text())
        # صنف بلا عبوة معرّفة: العمودان صفر — بلا كذب
        row1 = self.con.execute("SELECT * FROM products WHERE id=?", (self.pid,)).fetchone()
        pos._add_to_cart(dict(row1))
        self.assertEqual(pos.lines_table.item(1, 5).text(), "0")
        self.assertEqual(pos.lines_table.item(1, 6).text(), "0")

    # -- 4ج. المدفوع الذكي: يُملأ بالإجمالي تلقائياً ما لم يلمسه الكاشير —
    # أمر شُهدي 2026-12-09: «المدفوع إلا تكتبي أنت؟» + «بطريقة ذكية جداً».
    def test_pos_paid_autofills_total_until_touched(self):
        from app.ui.pos import POSPage
        pos = POSPage(self.con, dict(ADMIN))
        row = self.con.execute("SELECT * FROM products WHERE id=?", (self.pid,)).fetchone()
        self.assertEqual(pos.paid.value(), 0)  # سلة فارغة: المدفوع صفر
        pos._add_to_cart(dict(row))  # الإجمالي 150
        self.assertEqual(pos.paid.value(), 150)  # ملء تلقائي بلا كتابة
        pos._add_to_cart(dict(row))  # الإجمالي 300
        self.assertEqual(pos.paid.value(), 300)  # يتبع الإجمالي
        # لمسة يدوية (دفع جزئي 100): يثبت ولا يتبعه الملء بعدها
        pos.paid.setValue(100)
        pos._add_to_cart(dict(row))  # الإجمالي 450
        self.assertEqual(pos.paid.value(), 100)
        self.assertIn("350", pos.remain_amt.text())  # المتبقي ديناً
        # على الحساب: المدفوع 0 ويثبت صفراً حتى مع إضافة صنف
        self.con.execute("INSERT INTO customers(name) VALUES('زبون اختبار')")
        self.con.commit()
        pos.customer_edit.setText("زبون اختبار")
        self.assertIsNotNone(pos.customer_id)
        pos._on_account()
        self.assertEqual(pos.paid.value(), 0)
        pos._add_to_cart(dict(row))  # الإجمالي 600
        self.assertEqual(pos.paid.value(), 0)
        # فاتورة جديدة: الملء التلقائي يعود
        pos._clear()
        pos._add_to_cart(dict(row))
        self.assertEqual(pos.paid.value(), 150)
        pos.close()

    # -- 4د. كمية الصندوق بلا كسور طويلة: قطعة من صندوق 12 ← «0.08»
    # لا «0.083333» (أمر شُهدي 2026-12-09).
    def test_pos_box_qty_no_long_decimal(self):
        from app.ui.pos import POSPage
        from app.ui.theme import fmt_box_qty
        self.assertEqual(fmt_box_qty(1, 12), "0.08")
        self.assertEqual(fmt_box_qty(12, 12), "1")
        self.assertEqual(fmt_box_qty(25, 12), "2.08")
        self.assertEqual(fmt_box_qty(5, 0), "0")
        pid2 = s.create_product(self.con, "سكر", barcode="3001",
                                purchase_price=4000, sale_price=500, qty=100,
                                pack_qty=12, pack_price=5000)
        pos = POSPage(self.con, dict(ADMIN))
        row = self.con.execute("SELECT * FROM products WHERE id=?", (pid2,)).fetchone()
        pos._add_to_cart(dict(row))  # قطعة واحدة من صندوق 12
        self.assertEqual(pos.lines_table.item(0, 5).text(), "0.08")
        self.assertEqual(pos.lines_table.item(0, 6).text(), "5,000")
        pos.close()

    # -- 4هـ. لوحة الإجماليات ثابتة: الإجمالي والمدفوع والمتبقي وزر
    # الترحيل ظاهرة دائماً بلا تمرير — أمر شُهدي 2026-12-09: «تنزل تحت
    # عشان تبيع أو ترحل الفاتورة؟ ... دي م طريقة مهنية، اطلع وانزل».
    def test_pos_totals_visible_without_scrolling(self):
        from app.ui.pos import POSPage
        from PySide6.QtCore import QPoint
        for i, name in enumerate(["سكر", "شاي", "زيت", "عدس", "أرز", "دقيق",
                                  "ملح", "صابون", "شطة", "بصل", "طماطم", "لبن"]):
            s.create_product(self.con, name, barcode=f"200{i}",
                             purchase_price=200, sale_price=300, qty=50)
        page = POSPage(self.con, dict(ADMIN))
        row = self.con.execute("SELECT * FROM products WHERE id=?", (self.pid,)).fetchone()
        for _ in range(10):
            page._add_to_cart(dict(row))
        btns = [b for b in page.totals_box.findChildren(QPushButton)
                if "ترحيل" in b.text()]
        self.assertEqual(len(btns), 1)
        for w, h in ((1366, 768), (1024, 768)):
            page.resize(w, h)
            page.show()
            QApplication.processEvents()
            bottom = btns[0].mapTo(page, QPoint(0, btns[0].height())).y()
            self.assertLessEqual(bottom, page.height(),
                                 f"زر الترحيل تحت الطية عند {w}x{h}: أسفله {bottom} من {page.height()}")
            self.assertTrue(btns[0].isVisibleTo(page))
        page.close()

    # -- 4ز. نقطة البيع نافذة مستقلة: الشاشة كلها للبيع وخصائصه فقط —
    # بلا قائمة جانبية وبلا شريط قوائم وبلا شريط حالة؛ والرجوع يعيد
    # القائمة الرئيسية والسلة محفوظة (أمر شُهدي 2026-12-10: «مستقله
    # معناها الجزء الأبيض ده من فوق لتحت شاشة البيع وخصائصها فقط»).
    def test_pos_standalone_window(self):
        from app.ui.main_window import MainWindow
        from PySide6.QtWidgets import QListWidget, QMenuBar, QStatusBar
        from PySide6.QtCore import QPoint
        win = MainWindow(self.con, dict(ADMIN))
        win.show()
        win.open_pos_window()
        pos_win = win._pos_window
        self.assertIsNotNone(pos_win)
        self.assertTrue(win.isHidden(), "النافذة الرئيسية يجب أن تُخفى خلف البيع")
        self.assertTrue(pos_win.isVisible())
        self.assertIs(pos_win.centralWidget(), pos_win.page)
        self.assertIn("نقطة بيع", pos_win.windowTitle())
        # بلا أي أثر للنافذة الرئيسية داخل نافذة البيع
        self.assertEqual(pos_win.findChildren(QListWidget), [])
        self.assertEqual(pos_win.findChildren(QMenuBar), [])
        self.assertEqual(pos_win.findChildren(QStatusBar), [])
        self.assertIn("رجوع", pos_win.page._exit_btn.text())
        # عند 1366: زر الترحيل ظاهر والأعمدة التسعة كلها داخل الجدول
        pos_win.showNormal()
        pos_win.resize(1366, 768)
        pos_win.show()
        self.app.processEvents()
        pos = pos_win.page
        btns = [b for b in pos.totals_box.findChildren(QPushButton)
                if "ترحيل" in b.text()]
        self.assertEqual(len(btns), 1)
        bottom = btns[0].mapTo(pos_win, QPoint(0, btns[0].height())).y()
        self.assertLessEqual(bottom, pos_win.height())
        last_right = (pos.lines_table.columnViewportPosition(8)
                      + pos.lines_table.columnWidth(8))
        self.assertLessEqual(last_right, pos.lines_table.viewport().width(),
                             "العمود التاسع مقصوص في نافذة البيع المستقلة")
        # السلة تبقى محفوظة عند الرجوع وإعادة الفتح
        row = self.con.execute("SELECT * FROM products WHERE id=?", (self.pid,)).fetchone()
        pos._add_to_cart(dict(row))
        self.assertEqual(pos.total_big.text(), "150")
        pos._exit_btn.click()
        self.app.processEvents()
        self.assertTrue(win.isVisible())
        self.assertTrue(pos_win.isHidden())
        win.open_pos_window()
        self.app.processEvents()
        self.assertEqual(pos.total_big.text(), "150")
        # عنصر القائمة الجانبية «نقطة بيع» يفتح النافذة نفسها
        pos._exit_btn.click()
        self.app.processEvents()
        win._nav_list.setCurrentRow(win._nav_map.index(-1))
        self.app.processEvents()
        self.assertTrue(pos_win.isVisible())
        win.close()

    # -- 4ح. نقطة الترجيع نافذة مستقلة مثل البيع — من البيع ومن القائمة.
    def test_returns_standalone_window(self):
        from app.ui.main_window import MainWindow
        inv_id = s.create_sale(self.con, None, [(self.pid, 2, 150)], paid=300)
        self.assertIsNotNone(inv_id)
        win = MainWindow(self.con, dict(ADMIN))
        win.show()
        # من نافذة البيع: الترجيع يُخفي البيع ويعود إليه
        win.open_pos_window()
        pos_win = win._pos_window
        pos = pos_win.page
        self.app.processEvents()
        ret_win = pos.open_return_window()
        self.app.processEvents()
        self.assertTrue(pos_win.isHidden())
        self.assertTrue(ret_win.isVisible())
        self.assertIn("ترجيع", ret_win.windowTitle())
        page = ret_win.page
        self.assertGreaterEqual(page._ret_inv.count(), 1)
        self.assertEqual(page._ret_inv.itemText(0), "000001")
        self.assertEqual(page._ret_prod.count(), 1)
        self.assertEqual(page._ret_prod.itemText(0), "صابون سائل")
        # اعتماد مرتجع حقيقي: قطعة واحدة تعود للمخزون وتُغلق النافذة للبيع
        page._ret_qty.setValue(1)
        page._ret_reason.setText("تجربة")
        btns = [b for b in page.findChildren(QPushButton)
                if "اعتماد المرتجع" in b.text()]
        self.assertEqual(len(btns), 1)
        btns[0].click()
        self.app.processEvents()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM returns").fetchone()[0], 1)
        self.assertEqual(self.con.execute(
            "SELECT qty FROM products WHERE id=?", (self.pid,)).fetchone()[0], 9)
        self.assertTrue(pos_win.isVisible())
        # ومن القائمة العلوية: الترجيع يعود للنافذة الرئيسية
        pos._exit_btn.click()
        self.app.processEvents()
        win._open_returns()
        self.app.processEvents()
        ret2 = win._ret_window
        self.assertTrue(win.isHidden())
        self.assertTrue(ret2.isVisible())
        backs = [b for b in ret2.page.findChildren(QPushButton) if b.text() == "رجوع"]
        self.assertEqual(len(backs), 1)
        backs[0].click()
        self.app.processEvents()
        self.assertTrue(win.isVisible())
        self.assertTrue(ret2.isHidden())
        win.close()

    # -- 4خ. المشتريات نافذة مستقلة مثل البيع — نفس الهيكل: رأس الفاتورة
    # ولوحة الإجماليات الثابتة؛ ومستطيل المورد لا يتداخل مع ما تحته.
    def test_purchases_standalone_window(self):
        from app.ui.main_window import MainWindow
        from PySide6.QtWidgets import QListWidget, QMenuBar, QStatusBar, QPushButton
        from PySide6.QtCore import QPoint, QRect
        self.con.execute("INSERT INTO suppliers(name) VALUES('مورد اختبار')")
        sup_id = self.con.execute("SELECT id FROM suppliers WHERE name='مورد اختبار'").fetchone()["id"]
        win = MainWindow(self.con, dict(ADMIN))
        win.show()
        win.open_purchases_window()
        pur_win = win._purchases_window
        self.assertIsNotNone(pur_win)
        self.assertTrue(win.isHidden(), "النافذة الرئيسية يجب أن تُخفى خلف المشتريات")
        self.assertTrue(pur_win.isVisible())
        self.assertIs(pur_win.centralWidget(), pur_win.page)
        self.assertIn("المشتريات", pur_win.windowTitle())
        self.assertEqual(pur_win.findChildren(QListWidget), [])
        self.assertEqual(pur_win.findChildren(QMenuBar), [])
        self.assertEqual(pur_win.findChildren(QStatusBar), [])
        self.assertIn("رجوع", pur_win.page._exit_btn.text())
        pur_win.showNormal()
        pur_win.resize(1366, 768)
        pur_win.show()
        self.app.processEvents()
        pur = pur_win.page
        # زر الاعتماد ظاهر داخل النافذة بلا تمرير
        btns = [b for b in pur.totals_box.findChildren(QPushButton)
                if "اعتماد فاتورة الشراء" in b.text()]
        self.assertEqual(len(btns), 1)
        bottom = btns[0].mapTo(pur_win, QPoint(0, btns[0].height())).y()
        self.assertLessEqual(bottom, pur_win.height())
        # مستطيل المورد لا يتداخل مع جدول نتائج البحث تحته
        g1 = QRect(pur.supplier.mapToGlobal(pur.supplier.rect().topLeft()),
                   pur.supplier.rect().size())
        g2 = QRect(pur.results.mapToGlobal(pur.results.rect().topLeft()),
                   pur.results.rect().size())
        self.assertFalse(g1.intersects(g2))
        # شراء حقيقي: إضافة صنف + اعتماد فاتورة
        pur._search()
        self.app.processEvents()
        self.assertGreaterEqual(pur.results.rowCount(), 1)
        pur._add_from_results(0, 0)
        self.assertEqual(pur.total_big.text(), "100")
        self.assertEqual(pur.paid.value(), 100)  # المدفوع يُملأ تلقائياً كالبيع
        import app.ui.purchases as pur_mod
        orig_info = pur_mod.msg_info
        pur_mod.msg_info = lambda *a, **k: None
        try:
            btns[0].click()
            self.app.processEvents()
        finally:
            pur_mod.msg_info = orig_info
        self.assertEqual(self.con.execute(
            "SELECT COUNT(*) FROM purchase_invoices").fetchone()[0], 1)
        self.assertEqual(self.con.execute(
            "SELECT qty FROM products WHERE id=?", (self.pid,)).fetchone()[0], 11)
        # الرجوع يعيد القائمة الرئيسية؛ وعنصر القائمة يفتح النافذة نفسها
        pur._exit_btn.click()
        self.app.processEvents()
        self.assertTrue(win.isVisible())
        self.assertTrue(pur_win.isHidden())
        win._nav_list.setCurrentRow(win._nav_map.index(-2))
        self.app.processEvents()
        self.assertTrue(pur_win.isVisible())
        win.close()

    # -- 4و. الكميات بلا «.0»: 5.0 ← «5» في جدول المخزون (أمر شُهدي 2026-12-09).
    def test_inventory_qty_shows_whole_numbers(self):
        from app.ui.inventory import InventoryPage
        s.create_product(self.con, "عدس", barcode="11", purchase_price=2000,
                         sale_price=3000, qty=5, reorder_level=3)
        page = InventoryPage(self.con, dict(ADMIN))
        page.show()
        self.app.processEvents()
        found = None
        for r in range(page.table.rowCount()):
            if page.table.item(r, 0) and page.table.item(r, 0).text() == "عدس":
                found = r
                break
        self.assertIsNotNone(found, "صف العدس غير ظاهر في جدول المخزون")
        headers = [page.table.horizontalHeaderItem(c).text()
                   for c in range(page.table.columnCount())]
        self.assertEqual(page.table.item(found, headers.index("الكمية")).text(), "5")
        self.assertEqual(page.table.item(found, headers.index("حد إعادة الطلب")).text(), "3")
        page.close()

    # -- 5. بطاقة العميل مختصرة: بلا الحقول النادرة --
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
        card.f_opening.setValue(-450)  # مدين لنا 450
        card.sale_radios["جملة 1"].setChecked(True)
        card._save()
        self.assertEqual(card.table.rowCount(), 1)
        row = self.con.execute("SELECT * FROM customers WHERE name=?", ("عبدالرحمن الجنيدي",)).fetchone()
        self.assertEqual(row["phone"], "091245697")  # الصفر الأول محفوظ
        self.assertEqual(row["sale_type"], "جملة 1")
        self.assertEqual(row["region"], "مصراتة")
        self.assertEqual(s.customer_balance(self.con, row["id"]), -450)
        page.close()

    # -- 5ب. الحقول النادرة غير موجودة في بطاقة العميل أصلاً (أرضي،
    # بداية تعامل، إيميل، مندوب، باركود) — بلا خانة ولا تسمية ولا سمة —
    # وقيمها القديمة في قاعدة البيانات تبقى محفوظة عند الحفظ.
    def test_customer_card_has_no_rare_fields(self):
        from PySide6.QtWidgets import QLabel
        from app.ui.parties import PartiesPage
        page = PartiesPage(self.con, dict(ADMIN))
        card = page.cust_tab
        for attr in ("f_landline", "f_start", "f_email", "f_rep", "f_barcode"):
            self.assertFalse(hasattr(card, attr), f"بطاقة العميل ما زالت تحمل {attr}")
        labels = [w.text() for w in card.findChildren(QLabel)]
        for gone in ("الهاتف الأرضي", "بداية التعامل", "الإيميل", "المندوب", "الباركود"):
            self.assertFalse(any(gone in t for t in labels), f"تسمية {gone!r} ما زالت في البطاقة")
        # قيمة قديمة في عمود نادر تبقى بعد حفظ البطاقة (لا تُمسح)
        self.con.execute(
            "INSERT INTO customers(name, phone, landline, email, start_date, sales_rep, barcode)"
            " VALUES('قديم', '0911111111', '0183111111', 'q@example.com', '2020-01-01', 'سليم', 'C-1')")
        self.con.commit()
        row = self.con.execute("SELECT id FROM customers WHERE name='قديم'").fetchone()
        card._load_customer(row["id"])
        card.f_name.setText("قديم معدل")
        card._save()
        row2 = self.con.execute("SELECT * FROM customers WHERE id=?", (row["id"],)).fetchone()
        self.assertEqual(row2["landline"], "0183111111")
        self.assertEqual(row2["email"], "q@example.com")
        self.assertEqual(row2["start_date"], "2020-01-01")
        self.assertEqual(row2["sales_rep"], "سليم")
        self.assertEqual(row2["barcode"], "C-1")
        page.close()

    # -- 5ج. دمج التصنيفين: «عام» مرة واحدة في البطاقة كلها (نوع الزبون
    # عام/خاص)؛ وخانة «عام» الميتة في التصنيف غير موجودة أصلاً — تعليمها
    # كان لا يُحفظ ولا يغيّر شيئاً — وتصنيف العميل مورد/زبون فقط.
    def test_customer_card_general_appears_once(self):
        from PySide6.QtWidgets import QCheckBox, QLabel, QRadioButton
        from app.ui.parties import PartiesPage
        page = PartiesPage(self.con, dict(ADMIN))
        card = page.cust_tab
        self.assertFalse(hasattr(card, "c_is_general"))
        labels = [w.text() for w in card.findChildren(QLabel)]
        radios = [w.text() for w in card.findChildren(QRadioButton)]
        checks = [w.text() for w in card.findChildren(QCheckBox)]
        self.assertEqual(labels.count("عام") + radios.count("عام") + checks.count("عام"), 1)
        self.assertIn("عام", radios)  # نوع الزبون فقط
        self.assertNotIn("عام", checks)
        self.assertIn("مورد", checks)
        self.assertIn("زبون", checks)
        # سجل «لا مورد ولا زبون» يُفتح ويُحفظ بلا خطأ (كان يُظهر «عام» قبل الدمج)
        self.con.execute(
            "INSERT INTO customers(name, phone, is_supplier, is_customer, customer_type)"
            " VALUES('محايد', '0922222222', 0, 0, 'عام')")
        self.con.commit()
        row = self.con.execute("SELECT id FROM customers WHERE name='محايد'").fetchone()
        card._load_customer(row["id"])
        self.assertFalse(card.c_is_supplier.isChecked())
        self.assertFalse(card.c_is_customer.isChecked())
        card.f_name.setText("محايد معدل")
        card._save()
        row2 = self.con.execute("SELECT * FROM customers WHERE id=?", (row["id"],)).fetchone()
        self.assertEqual(row2["name"], "محايد معدل")
        self.assertEqual(row2["is_supplier"], 0)
        self.assertEqual(row2["is_customer"], 0)
        page.close()

    # -- 6ب. ترقيم الفواتير مهني وبسيط: متسلسل 000001… بلا ترقيم دلفي
    # (97000001)، وبلا لافتة حمراء «رقم الفاتورة» معروضة قبل البيع —
    # الرقم الحقيقي يظهر بعد الترحيل في رسالة النجاح والفاتورة والتقارير.
    def test_pos_sale_number_is_simple_sequence(self):
        from PySide6.QtWidgets import QLabel
        from app.ui.pos import POSPage
        _id1, n1, _t, _c = s.create_sale(self.con, None, [(self.pid, 1, 150)], paid=150)
        self.assertEqual(n1, "000001")
        _id2, n2, _t, _c = s.create_sale(self.con, None, [(self.pid, 1, 150)], paid=150)
        self.assertEqual(n2, "000002")
        page = POSPage(self.con, dict(ADMIN))
        page.show()
        labels = [w.text() for w in page.findChildren(QLabel)]
        self.assertFalse(any("رقم الفاتورة" in t for t in labels))
        self.assertFalse(hasattr(page, "inv_label"))
        page.close()

    # -- 6ج. بطاقة العميل: «خصم مكتسب» أُزيل (خانة ميتة بلا أثر) وبقي
    # «خصم مسموح به» وحده — وحفظ العميل يعمل والخصم المسموح يُحفظ.
    def test_customer_card_has_no_earned_discount(self):
        from PySide6.QtWidgets import QLabel
        from app.ui.parties import PartiesPage
        page = PartiesPage(self.con, dict(ADMIN))
        card = page.cust_tab
        labels = [w.text() for w in card.findChildren(QLabel)]
        self.assertFalse(any("خصم مكتسب" in t for t in labels))
        self.assertFalse(hasattr(card, "f_earned"))
        card._add()
        card.f_name.setText("عميل اختبار")
        card.f_phone.setText("0911111111")
        card.f_allowed.setValue(10)
        card._save()
        row = self.con.execute(
            "SELECT allowed_discount FROM customers WHERE name=?",
            ("عميل اختبار",)).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["allowed_discount"], 10)
        page.close()

    # -- 6د. المشتريات: نوع الدفع يُستنتج من المدفوع وحده — بلا قائمة
    # «طريقة الدفع»: كامل = نقدي، صفر = آجل، بينهما = جزئي.
    def test_purchases_payment_type_derived_from_paid(self):
        from app.ui.purchases import _payment_type_for, PurchasesPage
        self.assertEqual(_payment_type_for(1000, 1000), "cash")
        self.assertEqual(_payment_type_for(1500, 1000), "cash")
        self.assertEqual(_payment_type_for(0, 1000), "credit")
        self.assertEqual(_payment_type_for(400, 1000), "partial")
        page = PurchasesPage(self.con, dict(ADMIN))
        self.assertFalse(hasattr(page, "pay_type"))
        page.close()

    # -- 6هـ. شبكة الأصناف السريعة متدفقة: عند 1024px لا تتداخل
    # الأزرار ولا يظهر شريط أفقي — 5 أعمدة ثابتة كانت تُضغط في
    # 518px فتتداخل 21px.
    def test_pos_quick_grid_flows_at_1024(self):
        from app.ui.pos import POSPage
        for i, name in enumerate(["سكر", "شاي", "زيت", "عدس", "أرز", "دقيق",
                                  "ملح", "صابون", "شطة", "بصل", "طماطم", "لبن"]):
            s.create_product(self.con, name, barcode=f"200{i}",
                             purchase_price=200, sale_price=300, qty=50)
        page = POSPage(self.con, dict(ADMIN))
        page.resize(1024, 768)
        page.show()
        QApplication.processEvents()
        btns = [page.grid.itemAt(i).widget() for i in range(page.grid.count())]
        btns = [b for b in btns if b is not None and b.isVisibleTo(page)]
        expected = self.con.execute(
            "SELECT COUNT(*) FROM products WHERE active=1").fetchone()[0]
        self.assertEqual(len(btns), expected)
        for i in range(len(btns)):
            for j in range(i + 1, len(btns)):
                inter = btns[i].geometry().intersected(btns[j].geometry())
                self.assertFalse(inter.width() > 2 and inter.height() > 2,
                                 f"quick buttons overlap: {btns[i].text()!r} x {btns[j].text()!r}")
        self.assertEqual(page._quick_scroll.horizontalScrollBar().maximum(), 0)
        page.close()

    # -- 7. التقارير تستخدم عملة النظام وخاناتها (SDG بخانتين) --
    def test_reports_use_base_currency(self):
        from app.ui.reports import ReportsWidget
        s.create_sale(self.con, None, [(self.pid, 2, 150)], paid=300)
        page = ReportsWidget(self.con, dict(ADMIN))
        headers, rows, totals = page._run_report("sales", "2000-01-01", "2100-01-01")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][5], "300")  # الإجمالي بلا أصفار زائدة
        self.assertEqual(totals["إجمالي المبيعات"], "300")

    # -- 8. الشاشة الرئيسية: ملخص اليوم فوق زري البيع والترجيع --
    def test_dashboard_shows_summary_and_buttons(self):
        from app.ui.dashboard import DashboardPage
        page = DashboardPage(self.con, dict(ADMIN))
        self.assertIsNotNone(page.summary)
        self.assertEqual(page.summary.cards["sales_today"][0].text(), "0")
        self.assertEqual(page.summary.cards["sales_today"][1].text(), "")
        self.assertEqual(page.summary.cards["cash"][0].text(), "0")
        self.assertEqual(page.summary.cards["cash"][1].text(), "")
        self.assertIn("الجنيه السوداني", page.hint.text())
        self.assertTrue(page.pos_btn.isEnabled())
        self.assertTrue(page.ret_btn.isEnabled())

    # -- 9. نقطة البيع ذكية: الباقي للزبون عند الدفع الزائد + تحذير الدين القديم --
    def test_pos_change_and_debt_warning(self):
        from app.ui.pos import POSPage
        pos = POSPage(self.con, dict(ADMIN))
        row = self.con.execute("SELECT * FROM products WHERE id=?", (self.pid,)).fetchone()
        pos._add_to_cart(dict(row))
        pos._add_to_cart(dict(row))  # الإجمالي 300
        pos.paid.setValue(500)  # دفع زائد 200
        self.assertIn("الباقي للزبون", pos.remain_cap.text())
        self.assertIn("200", pos.remain_amt.text())
        pos.paid.setValue(100)  # دفع جزئي
        self.assertIn("المتبقي", pos.remain_cap.text())
        self.assertIn("200", pos.remain_amt.text())
        # عميل عليه دين قديم 450: كتابة اسمه تُظهر التحذير فوراً قبل البيع
        self.con.execute("INSERT INTO customers(name, phone, opening_balance) "
                         "VALUES('زبون مدين', '0911111111', -450)")
        self.con.commit()
        pos.customer_edit.setText("زبون مدين")
        self.assertIsNotNone(pos.customer_id)
        self.assertFalse(pos.debt_label.isHidden())  # ظاهر (الصفحة نفسها غير معروضة في الاختبار)
        self.assertIn("450", pos.debt_label.text())

    # -- 10. المشتريات ذكية: آخر سعر شراء + المورد الأخير --
    def test_purchases_last_price(self):
        from app.ui.purchases import PurchasesPage
        self.con.execute("INSERT INTO suppliers(name) VALUES('مورد اختبار')")
        sup_id = self.con.execute("SELECT id FROM suppliers WHERE name='مورد اختبار'").fetchone()["id"]
        s.create_purchase(self.con, sup_id, [(self.pid, 10, 120)], paid=0)
        self.con.commit()
        page = PurchasesPage(self.con, dict(ADMIN))
        self.assertEqual(page._last_purchase_price(self.pid), 120)
        self.assertEqual(page.supplier.currentData(), sup_id)  # المورد الأخير مختار تلقائياً

    # -- 11. بطاقة العميل ذكية: كتابة الهاتف تملأ البطاقة والرصيد --
    def test_customer_phone_autofill(self):
        from app.ui.parties import PartiesPage
        page = PartiesPage(self.con, dict(ADMIN))
        card = page.cust_tab
        card._add()
        card.f_name.setText("عميل الهاتف")
        card.f_phone.setText("0912222222")
        card.f_opening.setValue(-300)
        card._save()
        self.assertEqual(card.table.rowCount(), 1)
        card._add()  # بطاقة جديدة فارغة
        self.assertIsNone(card.current_id)
        card.f_phone.setText("0912222222")  # كتابة الهاتف فقط
        self.assertIsNotNone(card.current_id)
        self.assertEqual(card.f_name.text(), "عميل الهاتف")
        self.assertIn("300", card.f_current.text())

    # -- 12. الجرد بضغطة واحدة: زر «حفظ الجرد» --
    def test_counts_save_button(self):
        from app.ui.counts import CountsWidget
        page = CountsWidget(self.con, dict(ADMIN))
        self.assertEqual(page.approve_btn.text(), "حفظ الجرد")

    # -- 13. الشاشة الرئيسية: أزرار سريعة لأعمال اليوم --
    def test_dashboard_quick_buttons(self):
        from app.ui.dashboard import DashboardPage
        page = DashboardPage(self.con, dict(ADMIN))
        labels = [b.text() for b in page.findChildren(QPushButton)]
        for expected in ("شراء جديد", "صنف جديد", "تحصيل", "مصروف"):
            self.assertIn(expected, labels)

    # -- 14. شاشة الدخول: عنوان واحد فقط بلا جملة زائدة --
    def test_login_no_subtitle(self):
        from app.ui.login import LoginDialog
        from PySide6.QtWidgets import QLabel
        dlg = LoginDialog(self.con)
        texts = [w.text() for w in dlg.findChildren(QLabel)]
        self.assertNotIn("سجّل الدخول للمتابعة", texts)
        self.assertIn("تسجيل الدخول", texts)
        self.assertIn("التاجر", texts)
        dlg.close()

    # -- 15. نقطة البيع بعرض 1024: بلا شريط تمرير أفقي إطلاقاً --
    def test_pos_no_horizontal_scroll_at_1024(self):
        from app.ui.main_window import MainWindow
        from PySide6.QtWidgets import QScrollArea
        win = MainWindow(self.con, dict(ADMIN))
        win.show()
        win.open_pos_window()
        pos_win = win._pos_window
        pos_win.showNormal()
        pos_win.resize(1024, 768)
        pos_win.show()
        self.app.processEvents()
        pos = pos_win.page
        sa = pos.findChild(QScrollArea)
        self.assertIsNotNone(sa)
        self.assertFalse(sa.horizontalScrollBar().isVisible())
        self.assertEqual(sa.horizontalScrollBar().maximum(), 0)
        win.close()

    # -- 15ب. نقطة البيع بعرض 1024: لا قصّ بعد إعادة فتحها وسلّتها ممتلئة --
    # (انحدار: نص «الإجمالي النهائي» يكبر مع المبلغ فيدفع عرض المحتوى
    # فوق 800 فيُقصّ زرّا «جديدة» و«طباعة» من اليسار عند العودة للصفحة)
    def test_pos_no_clip_after_reopen_with_cart(self):
        from app.ui.main_window import MainWindow
        from PySide6.QtWidgets import QScrollArea
        win = MainWindow(self.con, dict(ADMIN))
        win.show()
        win.open_pos_window()
        pos_win = win._pos_window
        pos_win.showNormal()
        pos_win.resize(1024, 768)
        pos = pos_win.page
        self.app.processEvents()
        pid2 = s.create_product(self.con, "سكر", barcode="3001",
                                purchase_price=4000, sale_price=500, qty=100,
                                pack_qty=12, pack_price=5000)
        row = self.con.execute("SELECT * FROM products WHERE id=?", (pid2,)).fetchone()
        for _ in range(12):
            pos._add_to_cart(dict(row))
        self.app.processEvents()
        pos._exit_btn.click()  # رجوع للقائمة الرئيسية ثم فتح من جديد
        self.app.processEvents()
        self.assertTrue(win.isVisible())
        win.open_pos_window()
        self.app.processEvents()
        sa = pos.findChild(QScrollArea)
        self.assertLessEqual(sa.widget().width(), sa.viewport().width())
        self.assertEqual(sa.horizontalScrollBar().maximum(), 0)
        btn = pos._tb_btns["جديدة"]
        vis = btn.visibleRegion().boundingRect()
        self.assertEqual(vis.width(), btn.width())
        self.assertIn("6,000", pos.total_big.text())
        win.close()

    # -- 15ج. بطاقة الصنف: زر الحفظ يحفظ الكمية عند التعديل أيضاً،
    # والفرق يُقيَّد حركة «تعديل يدوي» في سجل الصنف (كان التعديل يرجع صفراً:
    # الخانة مقفولة والجدول خلاياه قابلة للكتابة بلا حفظ).
    def test_product_card_qty_saves_on_edit(self):
        from app.config import stock_ref_name
        from app.ui.inventory import ProductDialog
        from PySide6.QtWidgets import QDialog
        row = self.con.execute("SELECT * FROM products WHERE id=?", (self.pid,)).fetchone()
        dlg = ProductDialog(self.con, dict(row))
        self.assertFalse(dlg.qty.isReadOnly())
        self.assertEqual(dlg.qty.value(), 10)
        dlg.qty.setValue(25)
        dlg._save()
        self.assertEqual(dlg.result(), QDialog.Accepted)
        row2 = self.con.execute("SELECT qty FROM products WHERE id=?", (self.pid,)).fetchone()
        self.assertEqual(row2["qty"], 25)
        mv = self.con.execute(
            "SELECT ref_type, qty_change FROM stock_movements WHERE product_id=? ORDER BY id DESC LIMIT 1",
            (self.pid,)).fetchone()
        self.assertEqual(mv["ref_type"], "adjust")
        self.assertEqual(mv["qty_change"], 15)
        self.assertEqual(stock_ref_name("adjust"), "تعديل يدوي")
        dlg.close()
        # وعند الإضافة تبقى الكمية رصيداً افتتاحياً يُحفظ مع البطاقة
        dlg2 = ProductDialog(self.con, None)
        self.assertFalse(dlg2.qty.isReadOnly())
        dlg2.close()

    # -- 15د. الجرد: إدخال كمية فعلية غير صالحة لا يمسح مسودة باقي الأصناف —
    # (انحدار: إعادة تحميل الصفحة كانت تعيد كل المسودة للكمية الدفترية)
    def test_counts_invalid_input_keeps_draft(self):
        from app.ui.counts import CountsWidget
        from app import services as s
        pid2 = s.create_product(self.con, "سكر", barcode="3001",
                                purchase_price=4000, sale_price=500, qty=100,
                                pack_qty=12, pack_price=5000)
        cid, _num = s.create_inventory_count(self.con, "يومي", [self.pid, pid2],
                                             ADMIN["id"])
        w = CountsWidget(self.con, dict(ADMIN))
        w.current_count_id = cid
        w._load_lines(cid)
        row_of = {ln["product_id"]: i for i, ln in enumerate(w._lines)}
        r_soap, r_sugar = row_of[self.pid], row_of[pid2]
        # أدخل كمية فعلية صحيحة للصابون (دفترية 10)
        w.lines_table.item(r_soap, 2).setText("9")
        w._on_actual_edited(r_soap, 2)
        self.assertEqual(w._actuals[self.pid], 9)
        # ثم أدخل قيمة غير صالحة للسكر (دفترية 100)
        w.lines_table.item(r_sugar, 2).setText("abc")
        w._on_actual_edited(r_sugar, 2)
        # مسودة الصابون محفوظة، وخانة السكر عادت لقيمتها السابقة
        self.assertEqual(w._actuals[self.pid], 9)
        self.assertEqual(w.lines_table.item(r_sugar, 2).text(), "100")
        w.close()

    # -- 15هـ. النوافذ المنبثقة: حجم الفتح لا يقل عن الحد الأدنى لمحتواها —
    # (انحدار v1.0.6: نافذة «حول» 250px بينما محتواها يحتاج 286px،
    # فسُحق سطرا «تطوير وتصميم» و«الدعم الفني» فوق بعضهما حتى صارا
    # غير مقروءين؛ ونافذة تغيير كلمة المرور 380px بينما صفوفها تحتاج 413px)
    def test_dialogs_open_at_or_above_content_minimum(self):
        from app.ui.main_window import AboutDialog
        from app.ui.login import LoginDialog, ChangePasswordDialog
        from app.ui.parties import ReportDialog
        cases = [
            ("حول", AboutDialog(None, self.con)),
            ("الدخول", LoginDialog(self.con)),
            ("تغيير كلمة المرور", ChangePasswordDialog(self.con, {"id": 1})),
            ("تقرير", ReportDialog(None, "تقرير", ["أ", "ب"], [["1", "2"]])),
        ]
        for name, dlg in cases:
            try:
                need = dlg.layout().totalMinimumSize()
                self.assertGreaterEqual(
                    dlg.size().height(), need.height(),
                    f"نافذة {name}: ارتفاع الفتح {dlg.size().height()} أقل من الحد الأدنى {need.height()}")
                self.assertGreaterEqual(
                    dlg.size().width(), need.width(),
                    f"نافذة {name}: عرض الفتح {dlg.size().width()} أقل من الحد الأدنى {need.width()}")
                # الحد الأدنى الصريح (إن وُضع) يجب ألا يقل عن المحتوى؛
                # ومن لا حدَّ له تفرض Qt حدَّ التخطيط تلقائياً.
                if dlg.minimumSize().height() > 0:
                    self.assertGreaterEqual(
                        dlg.minimumSize().height(), need.height(),
                        f"نافذة {name}: الحد الأدنى للارتفاع أقل من المحتوى")
                if dlg.minimumSize().width() > 0:
                    self.assertGreaterEqual(
                        dlg.minimumSize().width(), need.width(),
                        f"نافذة {name}: الحد الأدنى للعرض أقل من المحتوى")
            finally:
                dlg.close()

    # -- 15ح. شبكة الأصناف السريعة: زر واحد لكل صنف مهما أعيد بناؤها —
    # (انحدار: إعادة البناء كانت تستخدم deleteLater فيترك الأزرار
    # القديمة مكدسة فوق الجديدة في نفس المكان، زر إضافي مع كل تبديل
    # صفحة؛ الحذف الآن فوري في _load_quick_grid)
    def test_quick_grid_no_duplicate_buttons_on_rebuild(self):
        from PySide6.QtWidgets import QPushButton
        from app.ui.main_window import MainWindow
        win = MainWindow(self.con, dict(ADMIN))
        win.show()
        win.open_pos_window()
        pos_win = win._pos_window
        pos_win.showNormal()
        pos_win.resize(1024, 768)
        self.app.processEvents()
        pos = pos_win.page
        pid2 = s.create_product(self.con, "سكر", barcode="3001",
                                purchase_price=4000, sale_price=500, qty=100,
                                pack_qty=12, pack_price=5000)
        for _ in range(3):
            pos._load_quick_grid()
            self.app.processEvents()
        pos._exit_btn.click()  # رجوع ثم فتح من جديد
        self.app.processEvents()
        win.open_pos_window()
        self.app.processEvents()
        for name in ("صابون سائل", "سكر"):
            btns = [b for b in pos.findChildren(QPushButton)
                    if name in b.text() and b.isVisible()]
            self.assertEqual(len(btns), 1,
                             f"زر مكرر للصنف «{name}»: {len(btns)} أزرار")
        win.close()

    # -- 15ز. أزرار المعالج وتذييله تحت آخر حقل مباشرة — لا في آخر
    # الشاشة (انحدار: الفاصل المرن كان يدفع التذييل لأسفل وشريط
    # أزرار QWizard المدمج مثبّت في أسفل النافذة فيترك فراغاً
    # كبيراً بين الحقول والأزرار؛ الأزرار الآن داخل كل صفحة تحت
    # آخر حقل، والتذييل تحت الأزرار، وارتفاع النافذة يلائم كل صفحة)
    def test_wizard_buttons_and_credit_follow_last_field(self):
        from PySide6.QtWidgets import (QPushButton, QScrollArea, QLabel,
                                       QLineEdit, QComboBox)
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        from app.ui.setup_wizard import SetupWizard
        wiz = SetupWizard(self.con)
        wiz.resize(760, 660)
        wiz.show()
        for page in range(3):
            wiz.setCurrentId(page)
            QApplication.processEvents()
            cur = wiz.currentPage()
            # أزرار QWizard المدمجة مخفية؛ الظاهرة هي أزرار الصفحة فقط
            builtin = wiz.button(QWizard.NextButton)
            self.assertFalse(builtin.isVisible(), "زر QWizard المدمج يجب أن يكون مخفياً")
            vis = [b for b in cur.findChildren(QPushButton) if b.isVisible()]
            self.assertEqual(len(vis), 3, f"صفحة {page}: يجب أن تظهر 3 أزرار فقط")
            texts = sorted(b.text() for b in vis)
            expect = sorted(["السابق", "إنهاء الإعداد" if page == 2 else "التالي", "إلغاء"])
            self.assertEqual(texts, expect, f"صفحة {page}: نصوص الأزرار {texts}")
            # الأزرار تحت آخر حقل مباشرة (فراغ صغير لا فراغ شاشة كاملة)
            inputs = [w for w in cur.findChildren(QLineEdit) + cur.findChildren(QComboBox)
                      if w.isVisible()]
            last_bottom = max(w.mapTo(wiz, w.rect().bottomLeft()).y() for w in inputs)
            btn_top = min(b.mapTo(wiz, b.rect().topLeft()).y() for b in vis)
            self.assertLessEqual(btn_top - last_bottom, 60,
                                 f"صفحة {page}: الأزرار بعيدة عن آخر حقل ({btn_top - last_bottom}px)")
            # التذييل تحت الأزرار لا فوقها
            credits = [l for l in cur.findChildren(QLabel) if "شُهدي حيدر" in l.text()]
            self.assertTrue(credits, f"صفحة {page}: تذييل المطور غير ظاهر")
            btn_bottom = max(b.mapTo(wiz, b.rect().bottomLeft()).y() for b in vis)
            cred_top = credits[0].mapTo(wiz, credits[0].rect().topLeft()).y()
            self.assertGreater(cred_top, btn_bottom,
                               f"صفحة {page}: التذييل ليس تحت الأزرار")
            # النافذة تلائم الصفحة ولا شريط تمرير عمودي ولا تجاوز للمساحة المتاحة
            self.assertLessEqual(wiz.height(), QApplication.primaryScreen().availableGeometry().height(),
                                 f"صفحة {page}: النافذة أطول من المساحة المتاحة")
            sa = cur.findChild(QScrollArea)
            self.assertEqual(sa.verticalScrollBar().maximum(), 0,
                             f"صفحة {page}: شريط تمرير عمودي ظاهر")
        # التنقل بالأزرار نفسها على معالج جديد (بلا قفز setCurrentId:
        # QWizard يرفض next() لصفحة سبق زيارتها في سجله، فالقفز
        # الاصطناعي بين الصفحات يعطّل التنقل — أما التنقل الحقيقي
        # بالتالي/السابق فيحافظ على السجل صحيحاً)
        wiz2 = SetupWizard(self.con)
        wiz2.show()
        QApplication.processEvents()
        nxt = [b for b in wiz2.currentPage().findChildren(QPushButton)
               if b.text() == "التالي"][0]
        QTest.mouseClick(nxt, Qt.LeftButton)
        QApplication.processEvents()
        self.assertEqual(wiz2.currentId(), 1)
        back = [b for b in wiz2.currentPage().findChildren(QPushButton)
                if b.text() == "السابق"][0]
        QTest.mouseClick(back, Qt.LeftButton)
        QApplication.processEvents()
        self.assertEqual(wiz2.currentId(), 0)
        wiz2.close()
        wiz.close()

    # -- 15و. أزرار المعالج في المنتصف تماماً في كل صفحة وعرض —
    # (انحدار: تخطيط أزرار QWizard فيه فاصل مرن في البداية فقط فكانت
    # مجموعة الأزرار متكتلة في اليسار — مركزها 222 في نافذة 760
    # بدل 380 — والمحاذاة مطلوبة في كل شيء حتى الأزرار)
    def test_wizard_buttons_centered_on_every_page(self):
        from PySide6.QtWidgets import QPushButton
        from app.ui.setup_wizard import SetupWizard
        for width in (760, 1300):
            wiz = SetupWizard(self.con)
            try:
                wiz.resize(width, 660)
                wiz.show()
                for page in range(3):
                    wiz.setCurrentId(page)
                    QApplication.processEvents()
                    vis = [b for b in wiz.findChildren(QPushButton)
                           if b.isVisible()]
                    self.assertTrue(vis, f"لا أزرار ظاهرة في صفحة {page}")
                    center = (min(b.x() for b in vis)
                              + max(b.x() + b.width() for b in vis)) / 2
                    self.assertAlmostEqual(
                        center, width / 2, delta=2,
                        msg=f"أزرار المعالج ليست في المنتصف: عرض {width} "
                            f"صفحة {page} مركزها {center} بدل {width / 2}")
            finally:
                wiz.close()

    # -- 16. الدخول بـ Enter: الاسم → كلمة المرور → فتح البرنامج بلا فأرة --
    def test_login_enter_chain(self):
        from app.ui import login as login_mod
        from app.ui.login import LoginDialog
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QDialog
        warned = []
        orig_warn = login_mod.msg_warn
        login_mod.msg_warn = lambda *a, **k: warned.append(a)
        try:
            dlg = LoginDialog(self.con)
            dlg.show()
            self.app.processEvents()
            dlg.username.setText("admin")
            dlg.username.setFocus()
            QTest.keyClick(dlg.username, Qt.Key_Return)
            self.assertTrue(dlg.password.hasFocus())
            # لا محاولة دخول إطلاقاً قبل كتابة كلمة المرور: Enter هنا للنزول
            # فقط، وزر الدخول الافتراضي لا يُفعَّل من خانة وسط السلسلة.
            self.assertEqual(warned, [])
            dlg.password.setText("admin123")
            QTest.keyClick(dlg.password, Qt.Key_Return)
            self.assertEqual(dlg.result(), QDialog.Accepted)
            self.assertIsNotNone(dlg.user)
            self.assertEqual(warned, [])
        finally:
            login_mod.msg_warn = orig_warn
            dlg.close()

    # -- 16ب. Enter في خانة وسط السلسلة لا يفعّل زر الحوار الافتراضي أبداً --
    def test_chain_enter_does_not_trigger_default_button(self):
        from PySide6.QtWidgets import QDialog, QLineEdit, QPushButton, QVBoxLayout
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        from app.ui.theme import chain_enter
        dlg = QDialog()
        a = QLineEdit(); b = QLineEdit()
        btn = QPushButton("حفظ")
        clicked = []
        finaled = []
        btn.clicked.connect(lambda: clicked.append(True))
        lay = QVBoxLayout(dlg)
        lay.addWidget(a); lay.addWidget(b); lay.addWidget(btn)
        chain_enter([a, b], final=lambda: finaled.append(True))
        dlg.show()
        self.app.processEvents()
        a.setFocus()
        QTest.keyClick(a, Qt.Key_Return)
        self.assertTrue(b.hasFocus())
        self.assertEqual(clicked, [])
        self.assertEqual(finaled, [])
        QTest.keyClick(b, Qt.Key_Return)
        self.assertEqual(finaled, [True])
        self.assertEqual(clicked, [])
        dlg.close()

    # -- 17. نقطة البيع بـ Enter: الخصم → المدفوع → ترحيل الفاتورة --
    def test_pos_paid_enter_triggers_confirm(self):
        from app.ui.pos import POSPage
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        orig = POSPage._confirm
        called = []
        POSPage._confirm = lambda self: called.append(True)
        try:
            pos = POSPage(self.con, dict(ADMIN))
            pos.show()
            self.app.processEvents()
            pos.discount.lineEdit().setFocus()
            QTest.keyClick(pos.discount.lineEdit(), Qt.Key_Return)
            self.assertIs(pos.focusWidget(), pos.paid)  # focusWidget يرجع السبين نفسه لا خانته الداخلية
            QTest.keyClick(pos.paid.lineEdit(), Qt.Key_Return)
            self.assertEqual(called, [True])
            pos.close()
        finally:
            POSPage._confirm = orig

    # -- 18. بطاقة الصنف بـ Enter: تنقّل بين الخانات وآخر خانة تحفظ --
    def test_product_dialog_enter_chain(self):
        from app.ui.inventory import ProductDialog
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QDialog
        dlg = ProductDialog(self.con, None)
        dlg.show()
        self.app.processEvents()
        dlg.name.setText("صنف الانتر")
        dlg.name.setFocus()
        QTest.keyClick(dlg.name, Qt.Key_Return)
        self.assertIs(dlg.focusWidget(), dlg.barcode)
        QTest.keyClick(dlg.barcode, Qt.Key_Return)
        self.assertIs(dlg.focusWidget(), dlg.unit)  # التصنيف قائمة يُتخطى
        dlg.reorder.setFocus()
        QTest.keyClick(dlg.reorder.lineEdit(), Qt.Key_Return)
        self.assertEqual(dlg.result(), QDialog.Accepted)
        row = self.con.execute("SELECT * FROM products WHERE name='صنف الانتر'").fetchone()
        self.assertIsNotNone(row)
        dlg.close()

    # -- 18ب. المشتريات: الإجمالي والمتبقي لا يتداخلان (تسمية فوق كل رقم) --
    def test_purchases_totals_do_not_overlap(self):
        from app.ui.purchases import PurchasesPage
        from PySide6.QtCore import QRect
        page = PurchasesPage(self.con, dict(ADMIN))
        page.resize(1100, 700)
        page.show()
        self.app.processEvents()
        total = page.total_big
        remain = page.remain_amt
        self.assertTrue(total.isVisible())
        self.assertTrue(remain.isVisible())
        g1 = QRect(total.mapToGlobal(total.rect().topLeft()), total.rect().size())
        g2 = QRect(remain.mapToGlobal(remain.rect().topLeft()), remain.rect().size())
        self.assertFalse(g1.intersects(g2))
        # الرقم وحده بلا تسمية داخله (التسمية فوقه) وبلا اسم عملة
        # وبلا أصفار زائدة — أمر شُهدي 2026-12-09.
        self.assertNotIn("الإجمالي", total.text())
        self.assertNotIn("المتبقي", remain.text())
        self.assertEqual(total.text(), "0")
        page.close()

    # -- 18ج. المخزون: لا «شركة» في أي شاشة (جدول/بحث/بطاقة الصنف) --
    def test_inventory_has_no_company_anywhere(self):
        from app.ui.inventory import InventoryPage, ProductDialog
        from PySide6.QtWidgets import QLabel, QTableWidget
        page = InventoryPage(self.con, dict(ADMIN))
        page.show()
        self.app.processEvents()
        headers = [page.table.horizontalHeaderItem(c).text()
                   for c in range(page.table.columnCount())]
        self.assertNotIn("الشركة", headers)
        self.assertNotIn("الشركة", page.search.placeholderText())
        # خلايا الجدول للعرض فقط — تعديلها كان يرجع صفراً لأنه بلا حفظ.
        from PySide6.QtCore import Qt
        self.assertGreater(page.table.rowCount(), 0)
        self.assertFalse(page.table.item(0, 0).flags() & Qt.ItemIsEditable)
        page.close()
        dlg = ProductDialog(self.con, None)
        self.assertFalse(hasattr(dlg, "company"))
        labels = [w.text() for w in dlg.findChildren(QLabel)]
        self.assertNotIn("الشركة:", labels)
        dlg.close()

    # -- 18د2. بطاقة الصنف: الكمية وحد إعادة الطلب فوق جنب الأسعار،
    # والأسعار المشتقة مطوية — تبسيط 2026-12-10 بأمر شُهدي:
    # «مفروض في شاشة الادخال تكون في الكميه و حد اعادة الطلب».
    def test_product_card_qty_reorder_up_top_folded_prices(self):
        from app.ui.inventory import ProductDialog
        from PySide6.QtWidgets import QLabel, QDialog
        dlg = ProductDialog(self.con, None)
        dlg.show()
        self.app.processEvents()
        # كل الحقول موجودة — لا حذف لأي خانة ولا بيانات.
        for attr in ("name", "barcode", "category", "unit", "buy", "sell",
                     "dozen", "pack", "pack_qty", "wholesale", "qty", "reorder"):
            self.assertTrue(hasattr(dlg, attr), attr)
        labels = [w.text() for w in dlg.findChildren(QLabel)]
        self.assertIn("السعر والمخزون", labels)
        self.assertNotIn("المخزون", labels)
        # الطيّة مقفولة افتراضياً، والكمية وحد الطلب ظاهران من أول نظرة.
        self.assertFalse(dlg._fold_body.isVisible())
        self.assertEqual(dlg._fold_btn.text(), "أسعار إضافية ▸")
        self.assertTrue(dlg.qty.isVisibleTo(dlg))
        self.assertTrue(dlg.reorder.isVisibleTo(dlg))
        # بلا تمرير عمودي في بطاقة جديدة، وبلا تداخل بين الخانتين المتجاورتين.
        self.assertEqual(dlg._scroll.verticalScrollBar().maximum(), 0)
        self.assertFalse(dlg.buy.geometry().intersects(dlg.qty.geometry()))
        self.assertFalse(dlg.sell.geometry().intersects(dlg.reorder.geometry()))
        # الحساب الذكي يعمل حتى والطيّة مقفولة.
        dlg.sell.setValue(300)
        self.assertEqual(dlg.dozen.value(), 3600)
        # فتح الطيّة يظهر الأسعار المشتقة، وإغلاقها يخفيها.
        dlg._fold_btn.click()
        self.assertTrue(dlg._fold_body.isVisible())
        self.assertTrue(dlg.dozen.isVisibleTo(dlg))
        self.assertEqual(dlg._fold_btn.text(), "أسعار إضافية ▾")
        dlg._fold_btn.click()
        self.assertFalse(dlg._fold_body.isVisible())
        # الحفظ يحفظ الكمية وحد الطلب مع البطاقة.
        dlg.name.setText("عدس")
        dlg.qty.setValue(7)
        dlg.reorder.setValue(3)
        dlg._save()
        self.assertEqual(dlg.result(), QDialog.Accepted)
        row = self.con.execute(
            "SELECT qty, reorder_level FROM products WHERE name='عدس'").fetchone()
        self.assertEqual(row["qty"], 7)
        self.assertEqual(row["reorder_level"], 3)
        dlg.close()

    # -- 18ج. تسكير اليوم: زر واحد + ملخص اليوم + فرق لحظي + تصفير الصندوق --
    def test_day_close_dialog_matches_and_zeroes(self):
        from app.ui.cashbox import CashboxWidget, DayCloseDialog
        from app.services import close_day
        # بيع نقدي 300 اليوم: المتوقع = رصيد الصندوق بعد البيع.
        s.create_sale(self.con, None, [(self.pid, 2, 150)], paid=300)
        expected = self.con.execute("SELECT balance FROM cashboxes WHERE id=1").fetchone()[0]
        page = CashboxWidget(self.con, dict(ADMIN))
        page.show()
        self.app.processEvents()
        self.assertEqual(page.close_day_btn.text(), "تسكير اليوم")
        dlg = DayCloseDialog(self.con, 1, page)
        dlg.show()
        self.app.processEvents()
        self.assertEqual(dlg.expected, expected)
        self.assertEqual(dlg.cash_in, 300)
        self.assertEqual(dlg.cash_out, 0)
        # الفرق لحظي: مطابق افتراضياً، فائض وعجز مع التغيير.
        self.assertIn("مطابق", dlg.diff_lab.text())
        dlg.actual.setValue(expected + 50)
        self.assertIn("فائض", dlg.diff_lab.text())
        self.assertIn("50", dlg.diff_lab.text())
        dlg.actual.setValue(expected - 50)
        self.assertIn("عجز", dlg.diff_lab.text())
        dlg.actual.setValue(expected)
        self.assertIn("مطابق", dlg.diff_lab.text())
        # الحقول ظاهرة كاملة بلا قص.
        self.assertTrue(dlg.actual.isVisibleTo(dlg))
        self.assertTrue(dlg.diff_lab.isVisibleTo(dlg))
        # التسكير يصفّر الصندوق.
        res = close_day(self.con, 1, dlg.actual.value(), 1)
        self.assertEqual(res["diff"], 0)
        self.assertEqual(res["deposited"], expected)
        self.assertEqual(self.con.execute("SELECT balance FROM cashboxes WHERE id=1").fetchone()[0], 0)
        dlg.close()
        page.close()

    # -- 18د. الطباعة: حوار إعداد الصفحة عربي بالكامل --
    def test_page_setup_dialog_is_fully_arabic(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QRadioButton, QGroupBox, QComboBox
        from PySide6.QtPrintSupport import QPrinter
        from app.ui.theme import install_qt_arabic, arabic_page_setup
        self.assertTrue(install_qt_arabic(self.app))
        printer = QPrinter(QPrinter.HighResolution)
        seen = {}

        def _collect_and_reject():
            for w in QApplication.topLevelWidgets():
                if isinstance(w, QDialog) and w.windowTitle() == "إعداد الصفحة":
                    texts = []
                    for child in (w.findChildren(QLabel) + w.findChildren(QPushButton)
                                  + w.findChildren(QRadioButton) + w.findChildren(QGroupBox)):
                        t = child.text() if hasattr(child, "text") else child.title()
                        if t:
                            texts.append(t)
                    for cb in w.findChildren(QComboBox):
                        texts += [cb.itemText(i) for i in range(cb.count())]
                    seen["texts"] = texts
                    w.reject()
                    return
            seen["texts"] = None

        QTimer.singleShot(300, _collect_and_reject)
        self.assertFalse(arabic_page_setup(printer, None))
        texts = seen.get("texts") or []
        self.assertIn("الحجم:", texts)
        self.assertIn("عمودي", texts)
        self.assertIn("أفقي", texts)
        self.assertIn("الهوامش (ملم)", texts)
        self.assertIn("موافق", texts)
        self.assertIn("إلغاء", texts)
        banned = {"Paper", "Size", "Source", "Orientation", "Portrait",
                  "Landscape", "Margins", "Left", "Right", "Top", "Bottom",
                  "OK", "Cancel"}
        self.assertEqual(banned.intersection(texts), set())

    # -- 18هـ. زر إعداد الصفحة في المعاينة يفتح حوارنا العربي لا حوار Qt --
    def test_preview_page_setup_button_opens_arabic_dialog(self):
        import re
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QDialog, QToolButton
        from PySide6.QtGui import QTextDocument
        from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
        from app.ui.theme import arabic_preview
        printer = QPrinter(QPrinter.HighResolution)
        preview = QPrintPreviewDialog(printer, None)
        arabic_preview(preview, printer)
        doc = QTextDocument()
        doc.setHtml("<h1>اختبار</h1>")
        preview.paintRequested.connect(lambda p: doc.print_(p))
        seen = {}

        def _norm(s):
            return re.sub(r"[\u064b-\u0652\u0640]", "", s or "").strip().lower()

        def _close_ours():
            for w in QApplication.topLevelWidgets():
                if isinstance(w, QDialog) and w.windowTitle() == "إعداد الصفحة":
                    seen["ours"] = True
                    w.reject()
                    return
            seen["ours"] = False

        found = None
        for b in preview.findChildren(QToolButton):
            if _norm(b.text()) in ("page setup", "إعداد الصفحة") or \
                    _norm(b.toolTip()) in ("page setup", "إعداد الصفحة"):
                found = b
                break
        self.assertIsNotNone(found)
        QTimer.singleShot(300, _close_ours)
        found.click()
        self.assertTrue(seen.get("ours"))
        preview.close()

    # -- 19. الرسم البياني ليوم واحد: عمود ضيق في المنتصف ورقمه ظاهر فوقه --
    def test_chart_single_day_value_not_covered(self):
        from app.ui.dashboard import SalesChart
        chart = SalesChart()
        chart.resize(600, 200)
        chart.set_data([("12-09", 2100)])
        chart.show()
        self.app.processEvents()
        img = chart.grab().toImage()

        def _is_dark(x, y):
            c = img.pixelColor(x, y)
            return c.red() < 60 and c.green() < 90 and c.blue() < 130

        # منتصف الرسم: العمود الواحد ضيق (أقل من نصف العرض) لا جدار كحلي
        y_mid = chart.height() // 2
        dark_mid = sum(1 for x in range(10, 590) if _is_dark(x, y_mid))
        self.assertLess(dark_mid / 580, 0.5)
        # الشريط العلوي: رقم القيمة مرسوم فعلاً (بعض البكسلات الداكنة للنص)
        dark_top = sum(1 for y in range(4, 22) for x in range(200, 400) if _is_dark(x, y))
        self.assertGreater(dark_top, 0)
        chart.close()

    # -- 20. الملاءمة: كل الصفحات الـ10 تظهر كاملة بعرض 1024 بلا قص أفقي --
    def test_all_pages_fit_at_1024(self):
        from app.ui.main_window import MainWindow
        from PySide6.QtWidgets import QScrollArea
        win = MainWindow(self.con, dict(ADMIN))
        win.resize(1024, 768)
        win.show()
        self.app.processEvents()
        titles = ["الشاشة الرئيسية", "بطاقة صنف", "بطاقة عميل",
                  "الجرد", "الصندوق والمصروفات", "التقارير", "الأصول", "الموظفون",
                  "المستخدمون والصلاحيات", "الإعدادات"]
        for title in titles:
            win.show_page(title)
            self.app.processEvents()
            page = win.pages[title]
            # المنطقة الخارجية فقط تخضع لهامش الأمان (المناطق المتداخلة مثل
            # شبكة الأصناف السريعة في نقطة البيع لها عرضها الخاص وتُقص داخلياً).
            def _is_outer(sa):
                p = sa.parentWidget()
                while p is not None:
                    if isinstance(p, QScrollArea):
                        return False
                    p = p.parentWidget()
                return True
            main_areas = [sa for sa in page.findChildren(QScrollArea) if _is_outer(sa)]
            for sa in page.findChildren(QScrollArea):
                self.assertEqual(sa.horizontalScrollBar().maximum(), 0, title)
            for sa in main_areas:
                # هامش أمان 5 بكسل على الحد الأدنى للعرض: الخطوط على ويندوز
                # أعرض قليلاً من لينكس، فالمحتوى يجب ألا يلامس حافة العرض
                # إطلاقاً (تشغيل 24 فشل ببكسلين فقط في «الإعدادات» على
                # ويندوز بينما نجح هنا). نستخدم الحد الأدنى لا الحجم
                # المفضل: الجداول الواسعة (نقطة البيع) تُضغط داخلياً بلا قص.
                self.assertLessEqual(sa.widget().minimumSizeHint().width(),
                                     sa.viewport().width() - 5, title)
            self.assertLessEqual(page.minimumSizeHint().width(), win.stack.width(), title)
        # نقطة البيع نافذة مستقلة: نفس فحص الملاءمة عند 1024
        win.open_pos_window()
        pos_win = win._pos_window
        pos_win.showNormal()
        pos_win.resize(1024, 768)
        pos_win.show()
        self.app.processEvents()
        pos = pos_win.page
        for sa in pos.findChildren(QScrollArea):
            self.assertEqual(sa.horizontalScrollBar().maximum(), 0, "نقطة بيع")
        pos_win.close()
        # المشتريات نافذة مستقلة: نفس فحص الملاءمة عند 1024 — ومستطيل
        # المورد لا يتداخل مع ما تحته (شكوى شُهدي 2026-12-10)
        win.open_purchases_window()
        pur_win = win._purchases_window
        pur_win.showNormal()
        pur_win.resize(1024, 768)
        pur_win.show()
        self.app.processEvents()
        pur = pur_win.page
        for sa in pur.findChildren(QScrollArea):
            self.assertEqual(sa.horizontalScrollBar().maximum(), 0, "المشتريات")
        from PySide6.QtCore import QRect
        sup = pur.supplier
        below = pur.results
        g1 = QRect(sup.mapToGlobal(sup.rect().topLeft()), sup.rect().size())
        g2 = QRect(below.mapToGlobal(below.rect().topLeft()), below.rect().size())
        self.assertFalse(g1.intersects(g2), "مستطيل المورد يتداخل مع جدول النتائج")
        win.close()

    # -- 22. الاختصارات كلها شغالة فعلاً: ضغطة المفتاح نفسها تنفذ الفعل --
    def test_function_keys_actually_fire(self):
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        import app.ui.pos as pos_mod
        from app.ui.pos import POSPage
        orig_info = pos_mod.msg_info
        pos_mod.msg_info = lambda *a, **k: None
        try:
            pos = POSPage(self.con, dict(ADMIN))
            pos.show()
            row = self.con.execute("SELECT * FROM products WHERE id=?", (self.pid,)).fetchone()
            pos._add_to_cart(dict(row))
            pos.paid.setValue(150)
            pos.setFocus()
            self.app.processEvents()
            QTest.keyClick(pos, Qt.Key_F5)  # تأكيد البيع
            self.app.processEvents()
            self.assertIsNotNone(pos.last_invoice_id, "F5 لم يؤكد البيع")
            pos._add_to_cart(dict(row))
            QTest.keyClick(pos, Qt.Key_F8)  # فاتورة جديدة
            self.app.processEvents()
            self.assertEqual(pos.cart, {}, "F8 لم يبدأ فاتورة جديدة")
            pos.close()
        finally:
            pos_mod.msg_info = orig_info
        # بطاقة العميل: F8 إضافة
        from app.ui.parties import _CustomerCard
        card = _CustomerCard(self.con, dict(ADMIN))
        card.show()
        called = []
        card._add = lambda: called.append(True)
        card.setFocus()
        self.app.processEvents()
        QTest.keyClick(card, Qt.Key_F8)
        self.app.processEvents()
        self.assertEqual(called, [True], "F8 لم ينفذ الإضافة في بطاقة العميل")
        card.close()

    # -- 21. الحاسبة احترافية: حساب صحيح بلا eval، وأزرار متساوية بلا قص --
    def test_calculator_professional(self):
        from app.ui.main_window import CalculatorDialog
        from PySide6.QtWidgets import QPushButton
        dlg = CalculatorDialog()
        for key in "12+3":
            dlg._press(key)
        dlg._press("=")
        self.assertEqual(dlg.display.text(), "15")
        self.assertEqual(dlg.expr_label.text(), "12+3 =")
        dlg._press("C")
        for key in "2+3×4":
            dlg._press(key)
        dlg._press("=")
        self.assertEqual(dlg.display.text(), "14")  # الأولوية: الضرب قبل الجمع
        dlg._press("C")
        for key in "5÷0":
            dlg._press(key)
        dlg._press("=")
        self.assertEqual(dlg.display.text(), "خطأ")
        dlg._press("C")
        for key in "50":
            dlg._press(key)
        dlg._press("%")
        self.assertEqual(dlg.display.text(), "0.5")
        dlg._press("⌫")
        dlg._press("⌫")
        self.assertEqual(dlg.display.text(), "0")
        # لوحة المفاتيح: كتابة 7 ثم Enter تحسب
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        dlg._press("C")
        dlg.show()
        self.app.processEvents()
        QTest.keyClick(dlg, Qt.Key_7)
        QTest.keyClick(dlg, Qt.Key_Plus)
        QTest.keyClick(dlg, Qt.Key_3)
        QTest.keyClick(dlg, Qt.Key_Return)
        self.assertEqual(dlg.display.text(), "10")
        # كل الأزرار (عدا الصفر الممتد) بنفس العرض — محاذاة دقيقة
        widths = {b.width() for b in dlg.findChildren(QPushButton) if b.text() != "0"}
        self.assertEqual(len(widths), 1)
        dlg.close()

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


class WizardLayoutTestCase(unittest.TestCase):
    """انحدار v1.0.6 — صفحة حساب المدير في المعالج تداخلت حقولها على
    لابتوب شُهدي (v1.0.5) وEnter لم يكن يمشي بين الخانات:
    - لا عنصران مرئيان شقيقان يتداخلان في أي صفحة من صفحات المعالج
      الثلاث، حتى بخط 14pt ونافذة صغيرة 640×500 (حيث يجب أن يتمدد
      المحتوى للأسفل لا أن يتداخل).
    - Enter ضغطة حقيقية: يمشي خانة خانة، وآخر خانة تنفذ (التالي/إنهاء)."""

    def setUp(self):
        self.con = init_db(":memory:")
        self.app = QApplication.instance() or QApplication(sys.argv)

    def tearDown(self):
        self.con.close()

    @staticmethod
    def _overlaps(page):
        from PySide6.QtWidgets import QWidget
        from PySide6.QtCore import QRect
        seen = []
        for w in page.findChildren(QWidget):
            if not w.isVisible() or w.width() == 0 or w.height() == 0:
                continue
            r = w.geometry()
            seen.append((w, QRect(w.mapToGlobal(r.topLeft()), r.size())))
        bad = []
        for i, (w1, g1) in enumerate(seen):
            for w2, g2 in seen[i + 1:]:
                if w1.parentWidget() is not w2.parentWidget():
                    continue
                inter = g1.intersected(g2)
                if inter.width() > 2 and inter.height() > 2 and inter.width() * inter.height() > 16:
                    bad.append(f"{type(w1).__name__} x {type(w2).__name__} {inter.width()}x{inter.height()}")
        return bad

    def test_wizard_pages_have_no_overlapping_widgets(self):
        from PySide6.QtGui import QFont
        from app.ui.setup_wizard import SetupWizard
        for font_pt, size in [(12, (760, 660)), (14, (760, 660)), (14, (640, 500))]:
            wiz = SetupWizard(self.con)
            wiz.setFont(QFont("Segoe UI", font_pt))
            wiz.resize(*size)
            wiz.show()
            self.app.processEvents()
            for pid in wiz.pageIds():
                wiz.setCurrentId(pid)
                self.app.processEvents()
                with self.subTest(font=font_pt, size=size, page=pid):
                    self.assertEqual(self._overlaps(wiz.page(pid)), [])
            wiz.close()

    def test_wizard_enter_walks_fields_and_finishes(self):
        from PySide6.QtWidgets import QDialog
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        import app.ui.setup_wizard as wiz_mod
        # الحوارات المنبثقة تحجب التنفيذ حتى في offscreen — تُستبدل بنسخ
        # صامتة تسجل الاستدعاء، حتى لا يعلّق الاختبار إن فشل التحقق.
        warned = []
        wiz_mod.msg_warn = lambda *a, **k: warned.append(a)
        wiz_mod.msg_error = lambda *a, **k: warned.append(a)
        from app.ui.setup_wizard import SetupWizard
        wiz = SetupWizard(self.con)
        wiz.resize(760, 660)
        wiz.show()
        self.app.processEvents()
        # صفحة المحل: Enter يمشي للعملة ثم ينتقل للصفحة التالية
        wiz.store_name.setFocus()
        QTest.keyClick(wiz.store_name, Qt.Key_Return)
        self.assertTrue(wiz.currency.hasFocus(), "Enter في اسم المحل ينقل للعملة")
        self.assertEqual(wiz.currentId(), 0, "Enter في خانة وسطى لا ينتقل للصفحة التالية")
        QTest.keyClick(wiz.currency, Qt.Key_Return)
        self.assertEqual(wiz.currentId(), 1, "Enter على العملة ينتقل لصفحة الطابعات")
        # صفحة الطابعات: Enter يمشي خانة خانة ثم ينتقل لصفحة المدير
        wiz.thermal.setFocus()
        QTest.keyClick(wiz.thermal, Qt.Key_Return)
        self.assertTrue(wiz.a4.hasFocus())
        QTest.keyClick(wiz.a4, Qt.Key_Return)
        self.assertTrue(wiz.footer.hasFocus())
        QTest.keyClick(wiz.footer, Qt.Key_Return)
        self.assertEqual(wiz.currentId(), 2, "Enter على التذييل ينتقل لصفحة حساب المدير")
        # صفحة المدير: Enter يمشي للخانة الأخيرة ثم ينهي الإعداد وينشئ المدير
        wiz.admin_username.setText("shuhdi")
        wiz.admin_password.setText("123456")
        wiz.admin_password2.setText("123456")
        wiz.admin_name.setFocus()
        QTest.keyClick(wiz.admin_name, Qt.Key_Return)
        self.assertTrue(wiz.admin_username.hasFocus())
        QTest.keyClick(wiz.admin_username, Qt.Key_Return)
        self.assertTrue(wiz.admin_password.hasFocus())
        QTest.keyClick(wiz.admin_password, Qt.Key_Return)
        self.assertTrue(wiz.admin_password2.hasFocus())
        QTest.keyClick(wiz.admin_password2, Qt.Key_Return)
        self.assertEqual(warned, [], "لا تحذير أثناء الإنهاء ببيانات صحيحة")
        self.assertEqual(wiz.result(), QDialog.Accepted, "Enter على تأكيد كلمة المرور ينهي الإعداد")
        row = self.con.execute("SELECT username FROM users WHERE username='shuhdi'").fetchone()
        self.assertIsNotNone(row, "حساب المدير أُنشئ عند الإنهاء بـ Enter")
        wiz.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
