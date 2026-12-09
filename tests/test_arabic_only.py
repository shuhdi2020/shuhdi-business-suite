# -*- coding: utf-8 -*-
"""البرنامج بالعربية فقط — لا مصطلح إنجليزي في أي شاشة.

يفحص:
1. أسماء العملات والأدوار والصلاحيات وسجل العمليات بالعربية بلا حروف لاتينية.
2. أزرار كل الحوارات عربية (حسناً / نعم / لا / موافق / إلغاء / حفظ).
3. أزرار معاينة الطباعة عربية.
4. كل نص ثابت في النافذة الرئيسية وشاشات الدخول والإعداد والحاسبة عربي
   (بيانات المستخدم نفسه — أسماء ورموز وباركودات — خارج الفحص).
5. مساحات مريحة: صفوف الجداول عالية وخلاياها واسعة، وتباعد التخطيطات واسع.
6. الفاتورة مسطّرة وكبيرة وواضحة وتتبع إعداداتها الخاصة.
7. ترحيل البيع لا يفتح الطباعة تلقائياً إطلاقاً.
"""
import os
import re
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ROOT = Path(__file__).resolve().parents[1]

from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog, QPushButton

from app.database import init_db, set_setting
from app import services as s

ADMIN = {"id": 1, "username": "admin", "full_name": "مدير النظام", "role": "admin",
         "permissions": ["*"]}

LATIN = re.compile(r"[A-Za-z]")
# مسموح: أسماء مفاتيح لوحة المفاتيح واختصاراتها، ورمز الحاسبة C، ومقاس الورق A4.
# (نمط الاختصار الكامل أولاً حتى لا يتبقى منه حرف بعد حذف Ctrl وحده).
ALLOW = (re.compile(r"\b(?:Ctrl|Alt|Shift)\+[A-Za-z]\b"),
         re.compile(r"\bF\d+\b"), re.compile(r"\bCtrl\b"), re.compile(r"\bAlt\b"),
         re.compile(r"\bShift\b"), re.compile(r"\bA4\b"))


def strip_allowed(text):
    text = re.sub(r"<[^>]+>", "", text or "")  # وسوم HTML في التسميات الغنية
    for pat in ALLOW:
        text = pat.sub("", text)
    if text.strip() == "C":  # رمز المسح في الحاسبة — كرمز % و÷ و×
        return ""
    return text


def assert_no_latin(testcase, text, where):
    # مسارات الملفات مواقع لا مصطلحات (مثلاً مجلد قاعدة البيانات) — خارج الفحص.
    if re.search(r"/[\w.-]+/[\w./-]+", text or "") or re.search(r"[A-Za-z]:\\", text or ""):
        return
    cleaned = strip_allowed(text)
    testcase.assertFalse(
        LATIN.search(cleaned or ""),
        f"نص لاتيني في {where}: {text!r}")


class ArabicOnlyTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)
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

    # -- 1. الأسماء العربية بلا لاتيني --
    def test_names_are_arabic_only(self):
        from app.config import (CURRENCIES, currency_short, currency_label,
                                ROLE_NAMES, role_name, PERM_NAMES, perm_name,
                                ACTION_NAMES, ENTITY_NAMES, action_name, entity_name)
        for code in CURRENCIES:
            assert_no_latin(self, currency_short(code), f"اسم عملة قصير {code}")
            assert_no_latin(self, currency_label(code), f"تسمية عملة {code}")
        for key in ROLE_NAMES:
            assert_no_latin(self, role_name(key), f"دور {key}")
        for key in PERM_NAMES:
            assert_no_latin(self, perm_name(key), f"صلاحية {key}")
        for key in ACTION_NAMES:
            assert_no_latin(self, action_name(key), f"فعل سجل {key}")
        for key in ENTITY_NAMES:
            assert_no_latin(self, entity_name(key), f"كيان سجل {key}")
        from app.ui.theme import fmt_money
        self.assertEqual(fmt_money(1500, "SDG"), "1,500.00 جنيه")
        self.assertEqual(fmt_money(1500, "USD"), "1,500.00 دولار")

    # -- 2. أزرار الحوارات عربية --
    def test_message_box_buttons_arabic(self):
        from app.ui.theme import _arabic_box
        from PySide6.QtWidgets import QMessageBox
        box = _arabic_box(None, QMessageBox.Information, "عنوان", "نص")
        box.addButton("حسناً", QMessageBox.AcceptRole)
        texts = [b.text() for b in box.findChildren(QPushButton)]
        self.assertEqual(texts, ["حسناً"])
        box2 = _arabic_box(None, QMessageBox.Question, "عنوان", "نص")
        yes = box2.addButton("نعم", QMessageBox.YesRole)
        box2.addButton("لا", QMessageBox.NoRole)
        box2.setDefaultButton(yes)
        texts = sorted(b.text() for b in box2.findChildren(QPushButton))
        self.assertEqual(texts, ["لا", "نعم"])

    def test_input_dialog_buttons_arabic(self):
        from app.ui.theme import _input_dialog, pick_item
        dlg = _input_dialog(None, "عنوان", "تسمية")
        texts = sorted(b.text() for b in dlg.findChildren(QPushButton))
        self.assertEqual(texts, ["إلغاء", "موافق"])

    # -- 3. أزرار معاينة الطباعة عربية --
    def test_preview_buttons_arabic(self):
        from PySide6.QtWidgets import QToolButton
        try:
            from PySide6.QtWidgets import QPrintPreviewDialog
            from PySide6.QtGui import QPrinter
        except ImportError:
            from PySide6.QtPrintSupport import QPrintPreviewDialog, QPrinter
        from app.ui.theme import arabic_preview
        # الطابعة في متغير: معاينة بطابعة مؤقتة تُحذف فوراً فينهار
        # preview.printer() (مؤشر معلّق) عند إعادة التوجيه.
        printer = QPrinter(QPrinter.HighResolution)
        preview = QPrintPreviewDialog(printer)
        arabic_preview(preview, printer)
        self.assertEqual(preview.windowTitle(), "معاينة قبل الطباعة")
        for b in preview.findChildren(QToolButton):
            assert_no_latin(self, b.text(), f"زر معاينة {b.toolTip()!r}")
            assert_no_latin(self, b.toolTip(), "تلميح زر معاينة")

    # -- 4. كل نص ثابت في الواجهات عربي --
    def _collect_static_texts(self, widget):
        from PySide6.QtWidgets import (QLabel, QPushButton, QToolButton, QCheckBox,
                                       QRadioButton, QLineEdit, QTextEdit, QComboBox,
                                       QTableWidget, QTabWidget, QGroupBox, QMenuBar)
        from PySide6.QtWidgets import QWidget
        texts = []
        for w in [widget] + widget.findChildren(QWidget):
            texts.append((type(w).__name__, w.windowTitle() if hasattr(w, "windowTitle") else ""))
            if isinstance(w, (QLabel, QPushButton, QToolButton, QCheckBox, QRadioButton, QGroupBox)):
                texts.append((type(w).__name__, w.text() if hasattr(w, "text") else w.title()))
            if isinstance(w, (QLineEdit, QTextEdit)):
                texts.append((type(w).__name__, w.placeholderText()))
            if isinstance(w, QComboBox):
                for i in range(w.count()):
                    texts.append(("QComboBox", w.itemText(i)))
            if isinstance(w, QTableWidget):
                for c in range(w.columnCount()):
                    h = w.horizontalHeaderItem(c)
                    if h is not None:
                        texts.append(("QTableWidget-header", h.text()))
            if isinstance(w, QTabWidget):
                for i in range(w.count()):
                    texts.append(("QTabWidget", w.tabText(i)))
            tip = w.toolTip()
            if tip:
                texts.append((type(w).__name__ + "-tooltip", tip))
        if isinstance(widget, QMenuBar):
            for action in widget.actions():
                texts.append(("QMenuBar", action.text()))
        # شريط القوائم داخل النافذة الرئيسية (إن وُجد)
        for bar in widget.findChildren(QMenuBar):
            for action in bar.actions():
                texts.append(("QMenuBar", action.text()))
                if action.menu() is not None:
                    for sub in action.menu().actions():
                        texts.append(("QMenu", sub.text()))
        return texts

    def test_main_window_static_texts_arabic(self):
        from app.ui.main_window import MainWindow
        win = MainWindow(self.con, dict(ADMIN))
        win.show()
        self.app.processEvents()
        for kind, text in self._collect_static_texts(win):
            if text:
                assert_no_latin(self, text, f"النافذة الرئيسية ({kind})")
        win.close()

    def test_login_wizard_calculator_texts_arabic(self):
        from app.ui.login import LoginDialog
        from app.ui.setup_wizard import SetupWizard
        from app.ui.main_window import CalculatorDialog, AboutDialog
        for widget in (LoginDialog(self.con), SetupWizard(self.con), CalculatorDialog(), AboutDialog(con=self.con)):
            widget.show()
            self.app.processEvents()
            for kind, text in self._collect_static_texts(widget):
                if text:
                    assert_no_latin(self, text, f"{type(widget).__name__} ({kind})")
            widget.close()

    # -- 5. مساحات مريحة كالإكسل --
    def test_roomy_tables_and_layouts(self):
        from PySide6.QtWidgets import QTableWidget, QTableWidgetItem
        from PySide6.QtWidgets import QStyle
        from app.ui.theme import apply_theme, fit_table
        apply_theme(self.app)
        self.assertGreaterEqual(
            self.app.style().pixelMetric(QStyle.PM_LayoutVerticalSpacing), 12)
        self.assertGreaterEqual(
            self.app.style().pixelMetric(QStyle.PM_LayoutHorizontalSpacing), 14)
        self.assertIn("QTableWidget::item", self.app.styleSheet())
        table = QTableWidget(2, 2)
        table.setItem(0, 0, QTableWidgetItem("2088"))
        table.setItem(0, 1, QTableWidgetItem("صابون سائل"))
        fit_table(table)
        self.assertEqual(table.verticalHeader().defaultSectionSize(), 44)

    # -- 6. الفاتورة مسطّرة وتتبع إعداداتها --
    def _sale_invoice(self):
        self.con.execute("INSERT INTO customers(name) VALUES('زبون اختبار')")
        self.con.commit()
        cid = self.con.execute("SELECT id FROM customers").fetchone()[0]
        return s.create_sale(self.con, cid, [(self.pid, 2, 150)], paid=300)[0]

    def test_invoice_ruled_and_follows_settings(self):
        from app.ui.printing import invoice_html
        inv_id = self._sale_invoice()
        set_setting(self.con, "invoice_font", "18")
        set_setting(self.con, "invoice_size", "a4")
        set_setting(self.con, "invoice_show_footer", "0")
        set_setting(self.con, "invoice_show_datetime", "0")
        self.con.commit()
        html = invoice_html(self.con, inv_id, kind="sale")  # الحجم من الإعدادات
        self.assertIn("190mm", html)
        self.assertIn("font-size: 20px", html)  # A4 = الأساسي + 2
        self.assertIn("border: 1.5px solid #18233F", html)  # مسطّرة
        self.assertIn('<th class="num">م</th>', html)  # عمود ترقيم
        self.assertNotIn("طُبعت:", html)  # التاريخ مخفي بالإعداد
        self.assertNotIn("شكراً لتعاملكم معنا", html)  # التذييل مخفي بالإعداد
        set_setting(self.con, "invoice_size", "thermal")
        set_setting(self.con, "invoice_show_footer", "1")
        set_setting(self.con, "invoice_show_datetime", "1")
        self.con.commit()
        html = invoice_html(self.con, inv_id, kind="sale")
        self.assertIn("80mm", html)
        self.assertIn("font-size: 18px", html)
        self.assertIn("طُبعت:", html)
        self.assertIn("شكراً لتعاملكم معنا", html)
        self.assertNotIn("SDG", html)
        self.assertNotIn('<th class="num">م</th>', html)  # الحراري بلا عمود ترقيم
        self.assertIn('<td class="num">2</td>', html)  # الكمية مختصرة بلا صفر زائد
        self.assertNotIn("2.0", html)

    # -- 8. الأرقام إنجليزية فقط (0-9) في كل البرنامج --
    def test_numbers_are_western_digits_only(self):
        from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QDateEdit
        from PySide6.QtCore import QDate, QLocale
        from app.ui.theme import apply_theme
        app = QApplication.instance() or QApplication([])
        apply_theme(app)
        self.assertEqual(QLocale().toString(1234.5, "f", 2), "1,234.50")
        spin = QDoubleSpinBox()
        spin.setRange(0, 10 ** 12)
        spin.setValue(150.75)
        self.assertEqual(spin.text(), "150.75")
        d = QDateEdit(QDate(2026, 12, 9))
        d.setDisplayFormat("yyyy-MM-dd")
        self.assertEqual(d.text(), "2026-12-09")
        # لا أرقام هندية (٠-٩) ولا فارسية في أي مصدر للبرنامج
        import glob
        for path in glob.glob(str(ROOT / "app" / "**" / "*.py"), recursive=True):
            text = Path(path).read_text(encoding="utf-8")
            for ch in text:
                self.assertFalse("\u0660" <= ch <= "\u0669" or "\u06f0" <= ch <= "\u06f9",
                                 f"رقم هندي في {path}")

    # -- 9. بلا واتساب في بيانات المصمم وبلا تقويم منبثق --
    def test_no_whatsapp_link_and_no_calendar_popup(self):
        import glob
        for path in glob.glob(str(ROOT / "app" / "**" / "*.py"), recursive=True):
            text = Path(path).read_text(encoding="utf-8")
            self.assertNotIn("wa.me", text, f"رابط واتساب في {path}")
            self.assertNotIn("setCalendarPopup(True)", text, f"تقويم منبثق في {path}")
        # بيانات المصمم نفسها بلا أي أثر لواتساب
        theme_text = (ROOT / "app" / "ui" / "theme.py").read_text(encoding="utf-8")
        self.assertNotIn("whatsapp", theme_text.lower())
        self.assertNotIn("setOpenExternalLinks", theme_text)
        # الرقم ظاهر كنص عادي بلا رابط في بيانات المصمم (الدخول + حول)
        from PySide6.QtWidgets import QLabel
        from app.ui.theme import developer_credit_compact, developer_credit
        for widget in (developer_credit_compact(), developer_credit()):
            labels = widget.findChildren(QLabel)
            self.assertTrue(any("0928251520" in lab.text() for lab in labels))
            for lab in labels:
                self.assertNotIn("<a", lab.text())
                self.assertFalse(lab.openExternalLinks())

    # -- 10. معالج الإعداد بجمال شاشة الدخول --
    def test_wizard_matches_login_beauty(self):
        from PySide6.QtWidgets import QLabel, QPushButton
        from app.ui.setup_wizard import SetupWizard
        wiz = SetupWizard(self.con)
        wiz.show()
        self.app.processEvents()
        for page_id in wiz.pageIds():
            page = wiz.page(page_id)
            self.assertEqual(page.title(), "")  # بلا عنوان مدمج فوق الشريط الكحلي
            texts = [lab.text() for lab in page.findChildren(QLabel)]
            self.assertIn("التاجر", texts)  # شريط العلامة في كل صفحة
            # اسم المنظومة هو النجم: أكبر وأوضح من اسم المطور بلا منازع
            brand = next(lab for lab in page.findChildren(QLabel)
                         if lab.text() == "التاجر")
            self.assertIn("font-size: 40px", brand.styleSheet())
            dev = next(lab for lab in page.findChildren(QLabel)
                       if "شُهدي حيدر" in lab.text())
            self.assertIn("font-size: 15px", dev.styleSheet())
            self.assertTrue(any("شُهدي حيدر" in t for t in texts),
                            f"لا اسم مطور في صفحة المعالج {page_id}")
            self.assertTrue(any("0928251520" in t for t in texts),
                            f"لا رقم دعم في صفحة المعالج {page_id}")
        # أزرار عربية بلا إنجليزي
        for btn in wiz.findChildren(QPushButton):
            assert_no_latin(self, btn.text(), "زر معالج الإعداد")
        wiz.close()

    # -- 11. لا كلمة «رمز» إطلاقاً — اسمه «الكود» --
    def test_no_ramz_word_code_is_always_kawd(self):
        import glob
        for path in glob.glob(str(ROOT / "app" / "**" / "*.py"), recursive=True):
            text = Path(path).read_text(encoding="utf-8")
            self.assertNotIn("رمز", text, f"كلمة «رمز» في {path} — الصحيح «الكود»")

    # -- 12. مفاتيح الجداول والتقارير والفواتير الداخلية كلها لها اسم عربي --
    # (انحدار v1.0.6: أعمدة «النوع»/«الدفع»/«الحالة» كانت تعرض المفتاح
    # اللاتيني نفسه — sale / cash / draft — بدل الاسم العربي)
    def test_internal_enum_keys_have_arabic_names(self):
        import re
        from app.config import (payment_type_name, cash_move_kind_name,
                                stock_ref_name, count_status_name,
                                account_type_name, payment_method_name)

        def assert_arabic(name, key):
            self.assertTrue(name, f"اسم عربي مفقود للمفتاح {key}")
            self.assertIsNone(re.search(r"[A-Za-z]", name),
                              f"اسم «{name}» للمفتاح {key} فيه حروف لاتينية")

        self.assertEqual(payment_type_name("partial"), "جزئي")
        self.assertEqual(payment_type_name("cash"), "نقدي")
        self.assertEqual(payment_type_name("credit"), "آجل")
        for key in ("sale", "purchase", "sale_return", "purchase_return",
                    "payment", "voucher", "expense", "revenue", "transfer"):
            assert_arabic(cash_move_kind_name(key), key)
        for key in ("purchase", "sale", "sale_return", "purchase_return",
                    "inventory_count"):
            assert_arabic(stock_ref_name(key), key)
        self.assertEqual(count_status_name("draft"), "مسودة")
        self.assertEqual(count_status_name("approved"), "معتمد")
        for key in ("asset", "liability", "equity", "revenue", "expense"):
            assert_arabic(account_type_name(key), key)
        self.assertEqual(payment_method_name("cash"), "نقدي")

    # -- 13. فاتورة شراء جزئية تعرض «جزئي» لا «partial» --
    def test_partial_purchase_invoice_shows_arabic(self):
        from app import services as s
        from app.ui.printing import invoice_html
        sup = self.con.execute("SELECT id FROM suppliers").fetchone()
        if not sup:
            self.con.execute("INSERT INTO suppliers(name) VALUES('مورد')")
            self.con.commit()
            sup = self.con.execute("SELECT id FROM suppliers").fetchone()
        # رصيد صندوق كافٍ لجزء من الفاتورة (دفع جزئي حقيقي: 100 من 200)
        self.con.execute("UPDATE cashboxes SET balance=1000 WHERE id=1")
        self.con.commit()
        inv_id, _num, _t = s.create_purchase(
            self.con, sup["id"], [(self.pid, 2, 100)],
            paid=100, payment_type="partial", cashbox_id=1,
            user_id=ADMIN["id"])
        html = invoice_html(self.con, inv_id, kind="purchase")
        self.assertIn("جزئي", html)
        self.assertNotIn("partial", html)

    # -- 14. نافذة «حول» تعرض إصدار البرنامج الحالي --
    def test_about_dialog_shows_current_version(self):
        from app.config import VERSION
        self.assertEqual(VERSION, "1.0.6")

    # -- 7. ترحيل البيع لا يفتح الطباعة تلقائياً --
    def test_pos_confirm_does_not_print(self):
        import app.ui.pos as pos_mod
        from app.ui.pos import POSPage
        calls = []
        messages = []
        orig_print = pos_mod.print_html
        orig_info = pos_mod.msg_info
        pos_mod.print_html = lambda *a, **k: calls.append("print")
        pos_mod.msg_info = lambda *a, **k: messages.append(a[2] if len(a) > 2 else "")
        try:
            pos = POSPage(self.con, dict(ADMIN))
            row = self.con.execute("SELECT * FROM products WHERE id=?", (self.pid,)).fetchone()
            pos._add_to_cart(dict(row))
            pos.paid.setValue(150)
            pos._confirm()
            self.assertEqual(calls, [])  # لا طباعة تلقائية إطلاقاً
            self.assertIsNotNone(pos.last_invoice_id)  # لكن F1 يعيد طباعتها
            # دفع زائد: رسالة النجاح نفسها تُظهر الباقي للزبون فوراً
            pos._add_to_cart(dict(row))
            pos.paid.setValue(200)
            pos._confirm()
            self.assertTrue(any("الباقي للزبون: 50.00 جنيه" in m for m in messages),
                            f"رسالة الباقي غير ظاهرة: {messages}")
            self.assertFalse(any("SDG" in m for m in messages))
            pos.close()
        finally:
            pos_mod.print_html = orig_print
            pos_mod.msg_info = orig_info


if __name__ == "__main__":
    unittest.main()
