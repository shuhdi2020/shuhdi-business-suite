# -*- coding: utf-8 -*-
"""اختبارات منطق الأعمال — نظام التجارة والمحاسبة (دلفي).

تشغيل:
    python3 -m pytest tests/ -v          (إن توفّر pytest)
    python3 -m unittest tests.test_business_logic -v
    python3 tests/test_business_logic.py

- تُستخدم مكتبة unittest القياسية فقط، فلا حاجة لأي اعتماد خارجي.
- كل اختبار ينشئ قاعدة بيانات SQLite نظيفة خاصة به في الذاكرة عبر
  init_db(':memory:')، فلا يشارك اختبارٌ بياناتِ اختبارٍ آخر.
- لا يستورد هذا الملف PySide6 إطلاقاً: منطق الأعمال مستقل عن الواجهة.
- العملة الافتراضية: الجنيه السوداني SDG بخانتين عشريتين (LYD بثلاث).
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import init_db
from app import services as s
from app.models.accounting import post_journal, reverse_journal, trial_balance

START = "2000-01-01"
END = "2100-01-01"


class BusinessLogicTestCase(unittest.TestCase):
    """قاعدة مشتركة: قاعدة نظيفة + عميل ومورّد + صندوق رئيسي (id=1)."""

    def setUp(self):
        self.con = init_db(":memory:")
        self.con.execute("INSERT INTO customers(name, phone) VALUES('عميل تجريبي', '0900000001')")
        self.customer_id = self.con.execute("SELECT id FROM customers").fetchone()[0]
        self.con.execute("INSERT INTO suppliers(name, phone) VALUES('مورد تجريبي', '0900000002')")
        self.supplier_id = self.con.execute("SELECT id FROM suppliers").fetchone()[0]
        self.con.commit()

    def tearDown(self):
        self.con.close()

    # -- مساعدات (تجهيز بيانات الاختبار فقط، وليست منطق أعمال) --
    def _fund_cashbox(self, amount):
        """تمويل الصندوق مباشرةً بـ SQL كتجهيز للاختبار (وليس عبر منطق الأعمال)."""
        self.con.execute("UPDATE cashboxes SET balance=? WHERE id=1", (amount,))
        self.con.commit()

    def _cashbox_balance(self):
        return self.con.execute("SELECT balance FROM cashboxes WHERE id=1").fetchone()[0]

    def _product(self, name="صنف أ", purchase_price=100, sale_price=150, qty=0, reorder_level=0):
        return s.create_product(self.con, name, purchase_price=purchase_price,
                                sale_price=sale_price, qty=qty, reorder_level=reorder_level)

    def _stocked_product(self, qty=10, purchase_price=100, sale_price=150):
        """صنف لديه مخزون، عبر فاتورة شراء آجلة (paid=0)."""
        pid = self._product(purchase_price=purchase_price, sale_price=sale_price)
        s.create_purchase(self.con, self.supplier_id, [(pid, qty, purchase_price)], paid=0)
        return pid

    def _qty(self, pid):
        return self.con.execute("SELECT qty FROM products WHERE id=?", (pid,)).fetchone()[0]

    def _avg_cost(self, pid):
        return self.con.execute("SELECT avg_cost FROM products WHERE id=?", (pid,)).fetchone()[0]

    # -- 1. إنشاء صنف وبيعه --
    def test_create_product_initial_values(self):
        pid = self._product("سكر 1كغ", purchase_price=80, sale_price=120, qty=5)
        row = self.con.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        self.assertEqual(row["name"], "سكر 1كغ")
        self.assertEqual(row["qty"], 5)
        self.assertEqual(row["purchase_price"], 80)
        self.assertEqual(row["sale_price"], 120)
        # متوسط التكلفة الافتتاحي = سعر الشراء
        self.assertEqual(row["avg_cost"], 80)

    def test_create_product_and_credit_sale_reduces_stock(self):
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        inv_id, number, total, cogs = s.create_sale(
            self.con, self.customer_id, [(pid, 4, 150)], paid=0)
        self.assertTrue(number.isdigit())  # رقم صافٍ بلا بادئة لاتينية
        self.assertEqual(total, 600)
        self.assertEqual(cogs, 400)  # 4 × متوسط التكلفة 100
        self.assertEqual(self._qty(pid), 6)
        inv = self.con.execute("SELECT * FROM sales_invoices WHERE id=?", (inv_id,)).fetchone()
        self.assertEqual(inv["paid"], 0)
        self.assertEqual(inv["remaining"], 600)
        line = self.con.execute("SELECT * FROM sales_lines WHERE invoice_id=?", (inv_id,)).fetchone()
        self.assertEqual(line["cost"], 100)  # تكلفة السطر مخزّنة وقت البيع ولا تتغير لاحقاً

    def test_cash_sale_increases_cashbox(self):
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        inv_id, number, total, cogs = s.create_sale(
            self.con, self.customer_id, [(pid, 2, 150)], paid=300)
        self.assertEqual(total, 300)
        self.assertEqual(self._cashbox_balance(), 300)
        inv = self.con.execute("SELECT * FROM sales_invoices WHERE id=?", (inv_id,)).fetchone()
        self.assertEqual(inv["paid"], 300)
        self.assertEqual(inv["remaining"], 0)
        self.assertEqual(self._qty(pid), 8)

    # -- 2. فاتورة شراء وتحديث المخزون والمتوسط المرجح --
    def test_purchase_updates_stock_and_weighted_average(self):
        pid = self._product(purchase_price=100, sale_price=150)
        s.create_purchase(self.con, self.supplier_id, [(pid, 10, 100)], paid=0)
        self.assertEqual(self._qty(pid), 10)
        self.assertEqual(self._avg_cost(pid), 100)
        s.create_purchase(self.con, self.supplier_id, [(pid, 10, 200)], paid=0)
        self.assertEqual(self._qty(pid), 20)
        # المتوسط المرجح: (10×100 + 10×200) / 20 = 150
        self.assertEqual(self._avg_cost(pid), 150)

    def test_purchase_with_cash_payment_reduces_cashbox_and_supplier_due(self):
        self._fund_cashbox(10000)
        pid = self._product(purchase_price=100, sale_price=150)
        inv_id, number, total = s.create_purchase(
            self.con, self.supplier_id, [(pid, 10, 100)], paid=400)
        self.assertEqual(total, 1000)
        self.assertEqual(self._cashbox_balance(), 9600)
        inv = self.con.execute("SELECT * FROM purchase_invoices WHERE id=?", (inv_id,)).fetchone()
        self.assertEqual(inv["paid"], 400)
        self.assertEqual(inv["remaining"], 600)  # الباقي مستحق للمورد
        self.assertEqual(self._qty(pid), 10)

    # -- 3. مرتجع بيع ومرتجع شراء --
    def test_sale_return_restores_stock_and_refunds_cash(self):
        self._fund_cashbox(10000)
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        sale_id, _, _, _ = s.create_sale(self.con, self.customer_id, [(pid, 2, 150)], paid=300)
        self.assertEqual(self._cashbox_balance(), 10300)
        self.assertEqual(self._qty(pid), 8)
        rid, number, amount = s.record_return(
            self.con, "sale", sale_id, pid, 1, reason="تالف", user_id=1)
        self.assertEqual(amount, 150)  # الكمية × سعر البيع
        self.assertEqual(self._qty(pid), 9)  # الكمية تعود للمخزون
        self.assertEqual(self._cashbox_balance(), 10150)  # استرداد نقدي للعميل
        row = self.con.execute("SELECT * FROM returns WHERE id=?", (rid,)).fetchone()
        self.assertEqual(row["kind"], "sale")

    def test_purchase_return_reduces_stock(self):
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        pur_id = self.con.execute("SELECT id FROM purchase_invoices").fetchone()[0]
        rid, number, amount = s.record_return(
            self.con, "purchase", pur_id, pid, 2, reason="معيب", user_id=1)
        self.assertEqual(amount, 200)  # الكمية × سعر الشراء
        self.assertEqual(self._qty(pid), 8)
        row = self.con.execute("SELECT * FROM returns WHERE id=?", (rid,)).fetchone()
        self.assertEqual(row["kind"], "purchase")

    # -- 4. بيع آجل وتحصيل يقلّل المديونية --
    def test_credit_sale_and_collection_reduces_customer_debt(self):
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        inv_id, _, total, _ = s.create_sale(self.con, self.customer_id, [(pid, 4, 150)], paid=0)
        self.assertEqual(total, 600)
        self.assertEqual(
            self.con.execute("SELECT remaining FROM sales_invoices WHERE id=?", (inv_id,)).fetchone()[0],
            600)
        pid_pay = s.collect_payment(self.con, "customer", self.customer_id, 300, cashbox_id=1, user_id=1)
        # التحصيل مسجَّل كدفعة
        pay = self.con.execute("SELECT * FROM payments WHERE id=?", (pid_pay,)).fetchone()
        self.assertEqual(pay["amount"], 300)
        self.assertEqual(pay["direction"], "in")
        # النقدية دخلت الصندوق
        self.assertEqual(self._cashbox_balance(), 300)
        # القيد خفّض حساب العميل (1100) دائناً بـ 300
        cust_credit = self.con.execute(
            """SELECT COALESCE(SUM(l.credit),0) FROM journal_lines l
               JOIN chart_of_accounts a ON a.id=l.account_id
               JOIN journal_entries e ON e.id=l.entry_id
               WHERE a.code='1100' AND e.ref_type='payment'""").fetchone()[0]
        self.assertEqual(cust_credit, 300)
        # المديونية المتبقية على الفاتورة يجب أن تنقص من 600 إلى 300
        self.assertEqual(
            self.con.execute("SELECT remaining FROM sales_invoices WHERE id=?", (inv_id,)).fetchone()[0],
            300)

    # -- 5. COGS والأرباح --
    def test_cogs_and_profit(self):
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        _, _, total, cogs = s.create_sale(self.con, self.customer_id, [(pid, 4, 150)], paid=0)
        self.assertEqual(total, 600)
        self.assertEqual(cogs, 400)
        rep = s.profit(self.con, START, END)
        self.assertEqual(rep["sales_today"], 600)
        self.assertEqual(rep["cogs"], 400)
        self.assertEqual(rep["gross_profit"], 200)  # 600 − 400
        self.assertEqual(rep["net_profit"], 200)    # لا مصروفات في هذا الاختبار

    # -- 6. تعدد عملات: سعر الصرف محفوظ وقت المعاملة --
    def test_multi_currency_invoice_keeps_rate_at_transaction_time(self):
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        pur_id, _, _ = s.create_purchase(
            self.con, self.supplier_id, [(pid, 1, 10)], paid=0, currency="USD", exchange_rate=600)
        sale_id, _, _, _ = s.create_sale(
            self.con, self.customer_id, [(pid, 1, 20)], paid=0, currency="USD", exchange_rate=600)
        pur = self.con.execute("SELECT * FROM purchase_invoices WHERE id=?", (pur_id,)).fetchone()
        sale = self.con.execute("SELECT * FROM sales_invoices WHERE id=?", (sale_id,)).fetchone()
        self.assertEqual(pur["currency"], "USD")
        self.assertEqual(pur["exchange_rate"], 600)
        self.assertEqual(sale["currency"], "USD")
        self.assertEqual(sale["exchange_rate"], 600)
        # تحديث سعر الصرف العام لاحقاً (600 ← 700) يجب ألا يغيّر الفواتير المحفوظة
        self.con.execute("INSERT INTO exchange_rates(currency, rate) VALUES('USD', 700)")
        self.con.commit()
        pur = self.con.execute("SELECT * FROM purchase_invoices WHERE id=?", (pur_id,)).fetchone()
        sale = self.con.execute("SELECT * FROM sales_invoices WHERE id=?", (sale_id,)).fetchone()
        self.assertEqual(pur["exchange_rate"], 600)
        self.assertEqual(sale["exchange_rate"], 600)
        latest = self.con.execute(
            "SELECT rate FROM exchange_rates WHERE currency='USD' ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertEqual(latest, 700)  # السعر الجديد محفوظ في جدول الأسعار فقط

    # -- 7. الجرد: ربع سنوي / نصف سنوي / سنوي --
    def test_quarterly_inventory_count_with_shortage(self):
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        cid, number = s.create_inventory_count(self.con, "quarterly", [pid], user_id=1)
        line = self.con.execute(
            "SELECT * FROM inventory_count_lines WHERE count_id=?", (cid,)).fetchone()
        self.assertEqual(line["book_qty"], 10)  # الكمية الدفترية مجمّدة وقت الإنشاء
        self.assertEqual(
            self.con.execute("SELECT status FROM inventory_counts WHERE id=?", (cid,)).fetchone()[0],
            "draft")
        s.approve_inventory_count(self.con, cid, {pid: 8}, approver_id=1)
        self.assertEqual(self._qty(pid), 8)
        line = self.con.execute(
            "SELECT * FROM inventory_count_lines WHERE count_id=?", (cid,)).fetchone()
        self.assertEqual(line["actual_qty"], 8)
        self.assertEqual(line["diff"], -2)
        self.assertEqual(line["diff_value"], -200)  # 2 × متوسط التكلفة 100
        self.assertEqual(
            self.con.execute("SELECT status FROM inventory_counts WHERE id=?", (cid,)).fetchone()[0],
            "approved")

    def test_semiannual_inventory_count_with_surplus(self):
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        cid, number = s.create_inventory_count(self.con, "semiannual", [pid], user_id=1)
        s.approve_inventory_count(self.con, cid, {pid: 12}, approver_id=1)
        self.assertEqual(self._qty(pid), 12)
        line = self.con.execute(
            "SELECT * FROM inventory_count_lines WHERE count_id=?", (cid,)).fetchone()
        self.assertEqual(line["diff"], 2)
        self.assertEqual(line["diff_value"], 200)
        # قيد الزيادة: مدين مخزون 1200 / دائن إيرادات أخرى 4100
        je = self.con.execute(
            "SELECT COUNT(*) FROM journal_entries WHERE ref_type='count' AND ref_id=?", (cid,)).fetchone()[0]
        self.assertEqual(je, 1)

    def test_annual_inventory_count_without_difference(self):
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        cid, number = s.create_inventory_count(self.con, "annual", [pid], user_id=1)
        s.approve_inventory_count(self.con, cid, {pid: 10}, approver_id=1)
        self.assertEqual(self._qty(pid), 10)
        line = self.con.execute(
            "SELECT * FROM inventory_count_lines WHERE count_id=?", (cid,)).fetchone()
        self.assertEqual(line["diff"], 0)
        self.assertEqual(line["diff_value"], 0)
        # بلا فرق فلا قيد تسوية
        je = self.con.execute(
            "SELECT COUNT(*) FROM journal_entries WHERE ref_type='count' AND ref_id=?", (cid,)).fetchone()[0]
        self.assertEqual(je, 0)
        self.assertEqual(
            self.con.execute("SELECT status FROM inventory_counts WHERE id=?", (cid,)).fetchone()[0],
            "approved")

    # -- 8. توازن ميزان المراجعة --
    def test_trial_balance_is_balanced(self):
        pid = self._stocked_product(qty=20, purchase_price=100, sale_price=150)
        s.create_purchase(self.con, self.supplier_id, [(pid, 10, 200)], paid=0)
        s.create_sale(self.con, self.customer_id, [(pid, 5, 150)], paid=0)
        s.record_return(self.con, "purchase", 1, pid, 1, reason="معيب", user_id=1)
        cid, _ = s.create_inventory_count(self.con, "quarterly", [pid], user_id=1)
        s.approve_inventory_count(self.con, cid, {pid: 24}, approver_id=1)
        rows, total_debit, total_credit = trial_balance(self.con)
        self.assertGreater(total_debit, 0)
        self.assertEqual(total_debit, total_credit)

    # -- 9. منع قيد غير متوازن --
    def test_unbalanced_journal_raises_value_error(self):
        with self.assertRaises(ValueError):
            post_journal(self.con, "قيد غير متوازن",
                         [("1000", 100, 0), ("4000", 0, 50)], user_id=1)
        # قيد صفري أيضاً مرفوض
        with self.assertRaises(ValueError):
            post_journal(self.con, "قيد صفري",
                         [("1000", 0, 0), ("4000", 0, 0)], user_id=1)
        # لا قيد حُفظ من المحاولتين المرفوضتين
        n = self.con.execute("SELECT COUNT(*) FROM journal_entries").fetchone()[0]
        self.assertEqual(n, 0)

    # -- 10. منع البيع بكمية أكبر من المخزون --
    def test_oversell_raises_value_error(self):
        pid = self._stocked_product(qty=3, purchase_price=100, sale_price=150)
        with self.assertRaises(ValueError):
            s.create_sale(self.con, self.customer_id, [(pid, 5, 150)], paid=0)
        self.assertEqual(self._qty(pid), 3)  # المخزون لم يتغير
        with self.assertRaises(ValueError):
            s.record_return(self.con, "purchase", 1, pid, 5, reason="معيب", user_id=1)
        self.assertEqual(self._qty(pid), 3)

    # -- 11. الصلاحيات: دور cashier لا يملك accounting.* --
    def test_cashier_role_has_no_accounting_permission(self):
        roles = {r["name"]: json.loads(r["permissions"])
                 for r in self.con.execute("SELECT * FROM roles").fetchall()}
        self.assertIn("cashier", roles)
        cashier_perms = roles["cashier"]
        self.assertNotIn("*", cashier_perms)
        self.assertNotIn("accounting.*", cashier_perms)
        self.assertFalse(any(p.startswith("accounting") for p in cashier_perms))
        # المقارنة: المدير يملك كل شيء، والمحاسب يملك المحاسبة
        self.assertIn("*", roles["admin"])
        self.assertIn("accounting.*", roles["accountant"])
        # مستخدم فعلي بدور cashier يُحفظ بدوره الصحيح
        uid = s.create_user(self.con, "cashier1", "secret123", "أمين صندوق", "cashier")
        user = self.con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        self.assertEqual(user["role"], "cashier")
        self.assertTrue(s.check_pw("secret123", user["password_hash"]))
        self.assertFalse(s.check_pw("wrong", user["password_hash"]))

    # -- 12. إلغاء بقيد عكسي دون حذف القيد الأصلي --
    def test_reverse_journal_keeps_original_and_balances(self):
        eid, number = post_journal(
            self.con, "قيد بيع تجريبي",
            [("1000", 500, 0), ("4000", 0, 500)], user_id=1)
        self.con.commit()
        rev_id = reverse_journal(self.con, eid, user_id=1, reason="تصحيح خطأ")
        # القيد الأصلي ما زال موجوداً لكن حالته reversed
        orig = self.con.execute("SELECT * FROM journal_entries WHERE id=?", (eid,)).fetchone()
        self.assertIsNotNone(orig)
        self.assertEqual(orig["status"], "reversed")
        self.assertEqual(orig["number"], number)
        # القيد العكسي يعكس المدين/الدائن سطراً بسطر
        rev_lines = self.con.execute(
            """SELECT a.code, l.debit, l.credit FROM journal_lines l
               JOIN chart_of_accounts a ON a.id=l.account_id
               WHERE l.entry_id=? ORDER BY a.code""", (rev_id,)).fetchall()
        self.assertEqual([(r["code"], r["debit"], r["credit"]) for r in rev_lines],
                         [("1000", 0, 500), ("4000", 500, 0)])
        # الميزان ما زال متوازناً بعد العكس
        _, td, tc = trial_balance(self.con)
        self.assertEqual(td, tc)
        # توثيق العكس في سجل التدقيق
        log = self.con.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action='reverse_journal' AND entity_id=?",
            (eid,)).fetchone()[0]
        self.assertEqual(log, 1)
        # عكس قيد ملغى مسبقاً مرفوض
        with self.assertRaises(ValueError):
            reverse_journal(self.con, eid, user_id=1, reason="محاولة ثانية")

    # -- إضافي: مصروف وإيراد عبر الصندوق (دوال agent C الجديدة) --
    def test_expense_and_revenue_affect_cashbox(self):
        self._fund_cashbox(5000)
        eid = s.add_expense(self.con, "كهرباء", 1000, cashbox_id=1, user_id=1)
        self.assertEqual(self._cashbox_balance(), 4000)
        rid = s.add_revenue(self.con, "عمولة", 500, cashbox_id=1, user_id=1)
        self.assertEqual(self._cashbox_balance(), 4500)
        self.assertIsNotNone(self.con.execute("SELECT * FROM expenses WHERE id=?", (eid,)).fetchone())
        self.assertIsNotNone(self.con.execute("SELECT * FROM revenues WHERE id=?", (rid,)).fetchone())
        _, td, tc = trial_balance(self.con)
        self.assertEqual(td, tc)

    # -- دلفي: رصيد العميل بإشارة دلفي (سالب = مدين لنا) --
    def test_customer_balance_delphi_sign_rule(self):
        # عميل مدين لنا برصيد أول مدة 450 (يُدخل سالباً حسب قاعدة دلفي)
        self.con.execute("UPDATE customers SET opening_balance=-450 WHERE id=?", (self.customer_id,))
        self.con.commit()
        self.assertEqual(s.customer_balance(self.con, self.customer_id), -450)
        # مثال الفيديو: بيع آجل 13 دينار يرفع الدين إلى 463
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        s.create_sale(self.con, self.customer_id, [(pid, 1, 13)], paid=0)
        self.assertEqual(s.customer_balance(self.con, self.customer_id), -463)
        # تحصيل 13 يعيده إلى 450
        s.collect_payment(self.con, "customer", self.customer_id, 13, cashbox_id=1, user_id=1)
        self.assertEqual(s.customer_balance(self.con, self.customer_id), -450)

    def test_debt_statement_filters(self):
        self.con.execute("UPDATE customers SET opening_balance=-450, sale_type='قطاعي' WHERE id=?",
                         (self.customer_id,))
        self.con.execute(
            "INSERT INTO customers(name, opening_balance, sale_type) VALUES('عميل دائن', 200, 'جملة 1')")
        self.con.commit()
        debtors = s.debt_statement(self.con, "customer", "current", "debtors")
        self.assertEqual(len(debtors), 1)
        self.assertEqual(debtors[0][1], "عميل تجريبي")
        self.assertEqual(debtors[0][2], -450)
        creditors = s.debt_statement(self.con, "customer", "current", "creditors")
        self.assertEqual(len(creditors), 1)
        self.assertEqual(creditors[0][1], "عميل دائن")
        # تصفية حسب نوع البيع
        self.assertEqual(len(s.debt_statement(self.con, "customer", "current", "debtors", "جملة 1")), 0)
        self.assertEqual(len(s.debt_statement(self.con, "customer", "current", "creditors", "جملة 1")), 1)
        # أساس أول المدة يفصل رصيد أول المدة عن الحالي
        opening = s.debt_statement(self.con, "customer", "opening", "debtors")
        self.assertEqual(opening[0][2], -450)

    def test_pos_custom_invoice_number(self):
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        inv_id, number, _t, _c = s.create_sale(
            self.con, self.customer_id, [(pid, 1, 150)], paid=150, number="000099")
        self.assertEqual(number, "000099")
        row = self.con.execute("SELECT number FROM sales_invoices WHERE id=?", (inv_id,)).fetchone()
        self.assertEqual(row["number"], "000099")
        # الرقم المكرر مرفوض (عمود UNIQUE)
        with self.assertRaises(Exception):
            s.create_sale(self.con, self.customer_id, [(pid, 1, 150)], paid=150, number="000099")

    def test_create_asset_and_employee(self):
        aid = s.create_asset(self.con, "سيارة توصيل", code="AST-1", category="مركبات",
                             purchase_value=50000, current_value=45000)
        row = self.con.execute("SELECT * FROM assets WHERE id=?", (aid,)).fetchone()
        self.assertEqual(row["name"], "سيارة توصيل")
        self.assertEqual(row["current_value"], 45000)
        eid = s.create_employee(self.con, "أحمد محمد", phone="91234567", job="مندوب مبيعات", salary=3000)
        row = self.con.execute("SELECT * FROM employees WHERE id=?", (eid,)).fetchone()
        self.assertEqual(row["job"], "مندوب مبيعات")
        self.assertEqual(row["salary"], 3000)
        with self.assertRaises(ValueError):
            s.create_asset(self.con, "   ")
        with self.assertRaises(ValueError):
            s.create_employee(self.con, "")

    def test_money_formatting_follows_currency(self):
        from app.ui.theme import fmt_money
        # بلا اسم عملة وبلا أصفار زائدة (أمر شُهدي 2026-12-09)؛ الخانات
        # العشرية تظهر فقط عند الحاجة، وفاصلة الآلاف محفوظة.
        self.assertEqual(fmt_money(1500, "LYD"), "1,500")  # LYD بثلاث خانات
        self.assertEqual(fmt_money(13, "LYD"), "13")
        self.assertEqual(fmt_money(1500, "SDG"), "1,500")  # SDG بخانتين
        self.assertEqual(fmt_money(1500, "USD"), "1,500")
        self.assertEqual(fmt_money(2500.5, "SDG"), "2,500.5")
        self.assertEqual(fmt_money(0), "0")  # الافتراضي SDG

    def test_invoice_html_thermal_no_logo(self):
        from app.ui.printing import invoice_html
        pid = self._stocked_product(qty=10, purchase_price=100, sale_price=150)
        inv_id, number, _t, _c = s.create_sale(
            self.con, self.customer_id, [(pid, 2, 150)], paid=300)
        html = invoice_html(self.con, inv_id, kind="sale", size="thermal")
        self.assertIn("80mm", html)
        self.assertNotIn("<img", html)  # بدون شعار
        self.assertIn("300", html)  # مبلغ صافٍ بلا كسر سطر وبلا أصفار زائدة
        self.assertNotIn("300.00", html)
        self.assertIn("الجنيه السوداني", html)  # العملة مذكورة مرة واحدة في البيانات
        self.assertNotIn("SDG", html)  # لا رمز لاتيني في الفاتورة
        self.assertIn(number, html)


class ItemCardTestCase(unittest.TestCase):
    """بطاقة الصنف (مطابقة الفيديو): أسعار متعددة + شركة + نكهات بباركودات + ترحيل قواعد قديمة."""

    def setUp(self):
        self.con = init_db(":memory:")

    def tearDown(self):
        self.con.close()

    def test_product_multi_prices_and_company(self):
        pid = s.create_product(
            self.con, "عصير مانجو 1لتر", barcode="1001", company="شركة النيل",
            purchase_price=5, sale_price=5.5, dozen_price=60, pack_price=30,
            pack_qty=12, wholesale_price=5.2, qty=48, reorder_level=10)
        row = self.con.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        self.assertEqual(row["company"], "شركة النيل")
        self.assertEqual(row["dozen_price"], 60)
        self.assertEqual(row["pack_price"], 30)
        self.assertEqual(row["pack_qty"], 12)
        self.assertEqual(row["wholesale_price"], 5.2)

    def test_update_product_keeps_qty(self):
        pid = s.create_product(self.con, "سكر", qty=20)
        s.update_product(self.con, pid, sale_price=200, company="شركة السكر")
        row = self.con.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        self.assertEqual(row["sale_price"], 200)
        self.assertEqual(row["company"], "شركة السكر")
        self.assertEqual(row["qty"], 20)  # الكمية لا تتغير من بطاقة الصنف

    def test_flavors_crud_and_barcode_lookup(self):
        pid = s.create_product(self.con, "عصير", barcode="2001", sale_price=10, qty=5)
        f1 = s.add_flavor(self.con, pid, "مانجو", "20011")
        f2 = s.add_flavor(self.con, pid, "فراولة", "20012")
        self.assertEqual(len(s.list_flavors(self.con, pid)), 2)
        # مسح باركود الصنف نفسه
        self.assertEqual(s.find_product_by_barcode(self.con, "2001")["id"], pid)
        # مسح باركود نكهة يجد الصنف
        found = s.find_product_by_barcode(self.con, "20012")
        self.assertIsNotNone(found)
        self.assertEqual(found["id"], pid)
        self.assertIsNone(s.find_product_by_barcode(self.con, "99999"))
        s.delete_flavor(self.con, f1)
        self.assertEqual(len(s.list_flavors(self.con, pid)), 1)
        self.assertEqual(s.list_flavors(self.con, pid)[0]["id"], f2)

    def test_migrate_adds_product_columns_to_old_db(self):
        import sqlite3
        from app.database import _migrate
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        # قاعدة قديمة: جدول products بلا الأعمدة الجديدة، وبلا جدول نكهات.
        con.execute("""CREATE TABLE products(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            barcode TEXT UNIQUE, category_id INTEGER, unit TEXT DEFAULT 'قطعة',
            purchase_price REAL DEFAULT 0, sale_price REAL DEFAULT 0, avg_cost REAL DEFAULT 0,
            qty REAL DEFAULT 0, reorder_level REAL DEFAULT 0, warehouse_id INTEGER DEFAULT 1,
            active INTEGER DEFAULT 1, created_at TEXT DEFAULT (datetime('now')))""")
        con.execute("CREATE TABLE customers(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)")
        con.execute("CREATE TABLE currencies(code TEXT, name TEXT, is_base INTEGER)")
        con.execute("CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT)")
        con.execute("INSERT INTO settings VALUES('base_currency','SDG')")
        _migrate(con)
        cols = {r[1] for r in con.execute("PRAGMA table_info(products)").fetchall()}
        for col in ("pack_qty", "dozen_price", "pack_price", "wholesale_price", "company"):
            self.assertIn(col, cols)
        self.assertIsNotNone(con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='product_flavors'").fetchone())
        con.close()


class CashboxTestCase(unittest.TestCase):
    """التحويل بين صندوقين + ملخص الصندوق نقداً + التصفية — كاش بس، بلا بنوك."""

    def setUp(self):
        self.con = init_db(":memory:")
        self.con.execute("UPDATE cashboxes SET balance=1000 WHERE id=1")
        self.con.commit()

    def tearDown(self):
        self.con.close()

    def _product(self, qty=10, purchase_price=100, sale_price=150):
        return s.create_product(self.con, "صنف أ", purchase_price=purchase_price,
                                sale_price=sale_price, qty=qty)

    def test_transfer_between_cashboxes(self):
        self.con.execute("INSERT INTO cashboxes(name,opening_balance,balance) VALUES('صندوق 2',0,0)")
        self.con.commit()
        s.transfer_cashbox(self.con, 1, 2, 400, note="تحويل")
        cb1 = self.con.execute("SELECT balance FROM cashboxes WHERE id=1").fetchone()[0]
        cb2 = self.con.execute("SELECT balance FROM cashboxes WHERE id=2").fetchone()[0]
        self.assertEqual(cb1, 600)
        self.assertEqual(cb2, 400)

    def test_cash_sale_is_cash_only(self):
        pid = self._product()
        inv_id, _num, total, _cogs = s.create_sale(
            self.con, None, [(pid, 2, 150)], paid=300)
        self.assertEqual(total, 300)
        cb = self.con.execute("SELECT balance FROM cashboxes WHERE id=1").fetchone()[0]
        self.assertEqual(cb, 1300)  # النقدي كله يدخل الصندوق
        inv = self.con.execute("SELECT paid, remaining, payment_type FROM sales_invoices WHERE id=?",
                               (inv_id,)).fetchone()
        self.assertEqual(inv["paid"], 300)
        self.assertEqual(inv["remaining"], 0)
        self.assertEqual(inv["payment_type"], "cash")

    def test_partial_cash_sale_is_credit(self):
        pid = self._product()
        inv_id, _num, total, _cogs = s.create_sale(
            self.con, None, [(pid, 2, 150)], paid=100)
        inv = self.con.execute("SELECT paid, remaining, payment_type FROM sales_invoices WHERE id=?",
                               (inv_id,)).fetchone()
        self.assertEqual(inv["paid"], 100)
        self.assertEqual(inv["remaining"], 200)
        self.assertEqual(inv["payment_type"], "credit")

    def test_cashbox_summary(self):
        from datetime import date as _date
        today = _date.today().isoformat()
        pid = self._product()
        s.create_sale(self.con, None, [(pid, 2, 150)], paid=300)
        summ = s.cashbox_summary(self.con, today, today)
        self.assertEqual(summ["cash_in"], 300)
        self.assertEqual(summ["cash_out"], 0)
        self.assertEqual(summ["net"], 300)
        self.assertNotIn("card_in", summ)  # بلا بنوك ولا بطاقات

    def test_settlement_plain_numbers(self):
        from datetime import date as _date
        today = _date.today().isoformat()
        pid = self._product(qty=10, purchase_price=100, sale_price=150)
        s.create_sale(self.con, None, [(pid, 2, 150)], paid=300)
        d = s.settlement(self.con, today, today)
        self.assertEqual(d["sales"], 300)
        self.assertEqual(d["cogs"], 200)
        self.assertEqual(d["gross_profit"], 100)
        self.assertEqual(d["net_profit"], 100)
        self.assertEqual(d["stock_value"], 800)  # 8 قطع متبقية × 100
        self.assertEqual(d["cash"], 1300)  # رصيد الصندوق الأولي 1000 + بيع 300
        self.assertEqual(d["own_now"], 1300 + 800)  # نقد 1300 + بضاعة 800
        self.assertEqual(d["after_debts"], d["own_now"])
        self.assertNotIn("banks", d)  # بلا بنوك

    def test_sale_dates_use_local_time_not_utc(self):
        """انحدار: مبيعات بعد منتصف الليل محلياً كانت تُسجَّل بتاريخ أمس
        لأن SQLite يعطي date('now') بتوقيت UTC — فتختفي من تقارير «اليوم»
        (الصندوق والتصفية) حتى 02:00 صباحاً بتوقيت الخرطوم."""
        from datetime import date as _date
        today = _date.today().isoformat()
        pid = self._product(qty=10, purchase_price=100, sale_price=150)
        s.create_sale(self.con, None, [(pid, 2, 150)], paid=300)
        inv_date = self.con.execute("SELECT date FROM sales_invoices").fetchone()[0]
        self.assertEqual(inv_date, today)
        mv_date = self.con.execute("SELECT date FROM cash_movements").fetchone()[0]
        self.assertTrue(mv_date.startswith(today))

    def test_close_day_exact_match_zeroes_cashbox(self):
        pid = self._product(qty=10, purchase_price=100, sale_price=150)
        s.create_sale(self.con, None, [(pid, 2, 150)], paid=300)
        res = s.close_day(self.con, 1, 1300)  # 1000 افتتاحي + 300 بيع
        self.assertEqual(res["expected"], 1300)
        self.assertEqual(res["diff"], 0)
        self.assertEqual(res["deposited"], 1300)
        self.assertEqual(self.con.execute("SELECT balance FROM cashboxes WHERE id=1").fetchone()[0], 0)
        mv = self.con.execute("SELECT kind, direction, amount FROM cash_movements WHERE kind='day_close'").fetchone()
        self.assertEqual((mv["direction"], mv["amount"]), ("out", 1300))
        sh = self.con.execute("SELECT status, diff FROM shifts WHERE id=?", (res["shift_id"],)).fetchone()
        self.assertEqual((sh["status"], sh["diff"]), ("closed", 0))
        self.assertEqual(self.con.execute("SELECT COUNT(*) c FROM revenues").fetchone()["c"], 0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) c FROM expenses").fetchone()["c"], 0)

    def test_close_day_surplus_records_revenue_settlement(self):
        pid = self._product(qty=10, purchase_price=100, sale_price=150)
        s.create_sale(self.con, None, [(pid, 2, 150)], paid=300)
        res = s.close_day(self.con, 1, 1350)  # فائض 50
        self.assertEqual(res["diff"], 50)
        self.assertEqual(res["deposited"], 1350)
        self.assertEqual(self.con.execute("SELECT balance FROM cashboxes WHERE id=1").fetchone()[0], 0)
        rev = self.con.execute("SELECT title, amount FROM revenues").fetchone()
        self.assertEqual(rev["title"], "تسوية فائض تسكير اليوم")
        self.assertEqual(rev["amount"], 50)

    def test_close_day_shortage_records_expense_settlement(self):
        pid = self._product(qty=10, purchase_price=100, sale_price=150)
        s.create_sale(self.con, None, [(pid, 2, 150)], paid=300)
        res = s.close_day(self.con, 1, 1250)  # عجز 50
        self.assertEqual(res["diff"], -50)
        self.assertEqual(res["deposited"], 1250)
        self.assertEqual(self.con.execute("SELECT balance FROM cashboxes WHERE id=1").fetchone()[0], 0)
        exp = self.con.execute("SELECT title, amount FROM expenses").fetchone()
        self.assertEqual(exp["title"], "تسوية عجز تسكير اليوم")
        self.assertEqual(exp["amount"], 50)

    def test_close_day_twice_without_new_moves_is_blocked(self):
        pid = self._product(qty=10, purchase_price=100, sale_price=150)
        s.create_sale(self.con, None, [(pid, 2, 150)], paid=300)
        s.close_day(self.con, 1, 1300)
        with self.assertRaises(ValueError):
            s.close_day(self.con, 1, 0)
        # وبحركات جديدة بعد التسكير، التسكير الثاني مسموح
        s.create_sale(self.con, None, [(pid, 1, 150)], paid=150)
        res = s.close_day(self.con, 1, 150)
        self.assertEqual(res["diff"], 0)

    def test_close_day_opens_shift_when_none_open(self):
        pid = self._product(qty=10, purchase_price=100, sale_price=150)
        s.create_sale(self.con, None, [(pid, 2, 150)], paid=300)
        self.assertEqual(self.con.execute("SELECT COUNT(*) c FROM shifts").fetchone()["c"], 0)
        s.close_day(self.con, 1, 1300)
        self.assertEqual(self.con.execute("SELECT COUNT(*) c FROM shifts").fetchone()["c"], 1)

    def test_close_shift_closed_at_is_local_date(self):
        """انحدار: closed_at كان datetime('now') بتوقيت UTC فيُسجَّل إغلاق
        ما بعد منتصف الليل بتاريخ أمس — نفس فئة خطأ تواريخ البيع."""
        from datetime import date as _date
        today = _date.today().isoformat()
        sid = s.open_shift(self.con, 1)
        s.close_shift(self.con, sid, 1000)
        closed = self.con.execute("SELECT closed_at FROM shifts WHERE id=?", (sid,)).fetchone()[0]
        self.assertTrue(closed.startswith(today))


if __name__ == "__main__":
    unittest.main(verbosity=2)
