# -*- coding: utf-8 -*-
"""شاشة التقارير — تقرير واحد بتبويبات/قائمة مع فترة وتصفية وطباعة وتصدير CSV."""
import csv
try:
    from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                                   QDateEdit, QLineEdit, QPushButton, QTableWidget,
                                   QTableWidgetItem, QFileDialog, QTabWidget)
    from PySide6.QtCore import Qt, QDate
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False
    class _QtMissing:
        def __init__(self, *a, **k):
            raise RuntimeError("هذه الشاشة تتطلب PySide6 وهي غير مثبتة في هذه البيئة")
    QWidget = _QtMissing
    QDialog = _QtMissing
try:
    from .theme import has_perm, align_numbers, fit_table, msg_error, msg_info, msg_warn, currency_short
except ImportError:
    def has_perm(user, perm):
        """بديل محلي: المدير لديه كل الصلاحيات، وغيره حسب قائمة permissions في قاموس المستخدم."""
        if not user:
            return False
        if user.get("role") == "admin":
            return True
        perms = user.get("permissions") or []
        if "*" in perms:
            return True
        if perm in perms:
            return True
        return any(p.endswith(".*") and perm.startswith(p[:-2]) for p in perms)
    def align_numbers(table, cols):
        pass
    def fit_table(table, stretch_col=None):
        pass
try:
    from ..config import COLORS, BASE_CURRENCY, currency_decimals, currency_short, payment_type_name, cash_move_kind_name, stock_ref_name, count_status_name, account_type_name
    from ..database import init_db, get_setting
    from ..services import profit, settlement
    from ..models.accounting import trial_balance
    from .printing import table_html, print_html
    from .dashboard import SummaryPanel
except ImportError:
    from app.config import COLORS, BASE_CURRENCY, currency_decimals, currency_short, payment_type_name, cash_move_kind_name, stock_ref_name, count_status_name, account_type_name
    from app.database import init_db, get_setting
    from app.services import profit, settlement
    from app.models.accounting import trial_balance
    from app.ui.printing import table_html, print_html
    from app.ui.dashboard import SummaryPanel
def _fmt(value, currency=BASE_CURRENCY):
    try:
        return f"{float(value or 0):,.{currency_decimals(currency)}f}"
    except (TypeError, ValueError):
        return "" if value is None else str(value)
class SettlementPanel(QWidget):
    """تصفية مبسطة بلغة واضحة — صفحة واحدة: رأس المال، الربح، البضاعة، النقدية،
    ما لك وما عليك. بلا مصطلحات محاسبية، قابلة للطباعة."""
    def __init__(self, con, user=None, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(8)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("من:"))
        self.from_date = QDateEdit(QDate.currentDate().addDays(1 - QDate.currentDate().day())); self.from_date.setDisplayFormat("yyyy-MM-dd")
        bar.addWidget(self.from_date)
        bar.addWidget(QLabel("إلى:"))
        self.to_date = QDateEdit(QDate.currentDate()); self.to_date.setDisplayFormat("yyyy-MM-dd")
        bar.addWidget(self.to_date)
        btn = QPushButton("عرض التصفية")
        btn.clicked.connect(self.refresh)
        bar.addWidget(btn)
        pbtn = QPushButton("طباعة")
        pbtn.clicked.connect(self._on_print)
        bar.addWidget(pbtn)
        bar.addStretch()
        lay.addLayout(bar)
        self.rows = {}
        self._data = {}
        for key, label, color, big in [
                ("capital", "رأس المال الذي بدأت به", COLORS["muted"], False),
                ("sales", "مبيعات هذه الفترة", COLORS["text"], False),
                ("cogs", "ما كلفك البيع (تكلفة البضاعة)", COLORS["text"], False),
                ("gross_profit", "الربح الإجمالي", COLORS["green"], False),
                ("expenses", "المصروفات", COLORS["red"], False),
                ("net_profit", "صافي الربح", COLORS["green"], True),
                ("stock_value", "قيمة البضاعة الموجودة الآن", COLORS["text"], False),
                ("cash", "النقدية في الصناديق", COLORS["text"], False),
                ("customers_debt", "لك عند العملاء (ديون لك)", COLORS["green"], False),
                ("suppliers_due", "عليك للموردين (ديون عليك)", COLORS["red"], False),
                ("own_now", "إجمالي ما تملكه الآن", COLORS["navy"], True),
                ("after_debts", "الصافي بعد خصم ما عليك", COLORS["navy"], True)]:
            row = QHBoxLayout()
            lab = QLabel(label)
            lab.setStyleSheet(f"font-size: {20 if big else 16}px; {'font-weight: bold;' if big else ''} color: {COLORS['text']};")
            val = QLabel("—")
            val.setStyleSheet(f"font-size: {22 if big else 18}px; font-weight: bold; color: {color};")
            row.addWidget(lab)
            row.addStretch()
            row.addWidget(val)
            lay.addLayout(row)
            self.rows[key] = (val, color, big)
        lay.addStretch()
        self.refresh()
    def set_user(self, user):
        self.user = user
        self.refresh()
    def refresh(self):
        if self.con is None:
            return
        start = self.from_date.date().toString("yyyy-MM-dd")
        end = self.to_date.date().toString("yyyy-MM-dd")
        cur = get_setting(self.con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        self._data = settlement(self.con, start, end)
        self._data["_period"] = (start, end)
        for key, (val, color, _big) in self.rows.items():
            v = self._data.get(key, 0)
            if key == "net_profit":
                color = COLORS["green"] if v >= 0 else COLORS["red"]
            val.setText(_fmt(v, cur) + " " + currency_short(cur))
            val.setStyleSheet(f"font-size: {22 if _big else 18}px; font-weight: bold; color: {color};")
    def _on_print(self):
        d = self._data
        if not d:
            return
        cur = get_setting(self.con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        start, end = d.get("_period", ("", ""))
        labels = {"capital": "رأس المال الذي بدأت به", "sales": "مبيعات الفترة",
                  "cogs": "تكلفة البضاعة", "gross_profit": "الربح الإجمالي",
                  "expenses": "المصروفات", "net_profit": "صافي الربح",
                  "stock_value": "قيمة البضاعة الموجودة", "cash": "النقدية في الصناديق",
                  "customers_debt": "لك عند العملاء", "suppliers_due": "عليك للموردين",
                  "own_now": "إجمالي ما تملكه الآن", "after_debts": "الصافي بعد خصم ما عليك"}
        rows_html = "".join(
            f"<tr><td>{labels[k]}</td><td style='text-align:left'>{_fmt(d[k], cur)} {currency_short(cur)}</td></tr>"
            for k in labels)
        html = (f"<h2>تصفية الأرباح ورأس المال</h2><p>الفترة: {start} إلى {end}</p>"
                f"<table border='1' cellspacing='0' cellpadding='6' style='width:100%'>{rows_html}</table>")
        print_html(self, html)
class ReportsWidget(QWidget):
    """شاشة تقارير واحدة: اختيار التقرير + فترة + تصفية نصية + طباعة + CSV."""
    REPORTS = [
        ("sales", "تقرير المبيعات", "reports.sales"),
        ("purchases", "تقرير المشتريات", "reports.purchases"),
        ("profit", "الأرباح والخسائر", "reports.profit"),
        ("stock_moves", "حركة المخزون", "reports.inventory"),
        ("counts", "تقارير الجرد", "reports.inventory"),
        ("best_sellers", "الأصناف الأكثر مبيعاً", "reports.sales"),
        ("slow_moving", "الأصناف الراكدة", "reports.inventory"),
        ("customer_debts", "ديون العملاء", "reports.parties"),
        ("supplier_dues", "مستحقات الموردين", "reports.parties"),
        ("expenses_revenues", "المصروفات والإيرادات", "reports.accounting"),
        ("cash_moves", "حركة الصندوق", "reports.cash"),
        ("trial_balance", "ميزان المراجعة", "reports.accounting"),
        ("income", "قائمة الدخل", "reports.accounting"),
        ("balance_sheet", "الميزانية العمومية (مبسطة)", "reports.accounting"),
    ]
    def __init__(self, con=None, user=None, parent=None):
        if not QT_AVAILABLE:
            raise RuntimeError("شاشة التقارير تتطلب PySide6")
        super().__init__(parent)
        self.con = con or init_db()
        self.user = user
        self._headers = []
        self._rows = []
        self._totals = {}
        self._build_ui()
        self.refresh()
    # ---------- بناء الواجهة ----------
    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)
        title = QLabel("التقارير")
        title.setStyleSheet(f"font-size:18px;font-weight:bold;color:{COLORS['navy']};")
        layout.addWidget(title)
        # تبويب التقارير + تبويب «ملخص اليوم» (لوحة التحليلات التي كانت في الرئيسية)
        tabs = QTabWidget()
        reports_tab = QWidget()
        rlay = QVBoxLayout(reports_tab)
        rlay.setContentsMargins(10, 8, 10, 8)
        rlay.setSpacing(8)
        # صفان بدل صف واحد طويل — لا قص على الشاشة الضيقة
        controls = QHBoxLayout()
        controls.addWidget(QLabel("التقرير:"))
        self.report_combo = QComboBox()
        for _key, label, _perm in self.REPORTS:
            self.report_combo.addItem(label)
        controls.addWidget(self.report_combo)
        controls.addWidget(QLabel("من:"))
        self.date_from = QDateEdit(QDate.currentDate().addDays(1 - QDate.currentDate().day())); self.date_from.setDisplayFormat("yyyy-MM-dd")
        controls.addWidget(self.date_from)
        controls.addWidget(QLabel("إلى:"))
        self.date_to = QDateEdit(QDate.currentDate()); self.date_to.setDisplayFormat("yyyy-MM-dd")
        controls.addWidget(self.date_to)
        controls.addStretch()
        rlay.addLayout(controls)
        controls2 = QHBoxLayout()
        controls2.addWidget(QLabel("تصفية:"))
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("ابحث في نتائج التقرير…")
        self.filter_edit.textChanged.connect(self._apply_filter)
        controls2.addWidget(self.filter_edit, 1)
        self.run_btn = QPushButton("عرض التقرير")
        self.run_btn.clicked.connect(self.refresh)
        controls2.addWidget(self.run_btn)
        self.print_btn = QPushButton("طباعة")
        self.print_btn.clicked.connect(self._on_print)
        controls2.addWidget(self.print_btn)
        self.csv_btn = QPushButton("تصدير جدول")
        self.csv_btn.clicked.connect(self._on_export_csv)
        controls2.addWidget(self.csv_btn)
        rlay.addLayout(controls2)
        self.summary_label = QLabel("")
        self.summary_label.setStyleSheet(f"color:{COLORS['muted']};")
        rlay.addWidget(self.summary_label)
        self.table = QTableWidget()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setMinimumSectionSize(40)  # الأعمدة تضغط بدل أن تمدّ الصفحة
        rlay.addWidget(self.table)
        self.summary = SummaryPanel(self.con, self.user)
        self.settlement = SettlementPanel(self.con, self.user)
        tabs.addTab(reports_tab, "التقارير")
        tabs.addTab(self.summary, "ملخص اليوم")
        tabs.addTab(self.settlement, "تصفية الأرباح ورأس المال")
        layout.addWidget(tabs)
    # ---------- واجهة عامة ----------
    def set_user(self, user):
        self.user = dict(user) if user else None
        if self.user:
            row = self.con.execute(
                "SELECT permissions FROM roles WHERE name=?", (self.user.get("role"),)).fetchone()
            if row:
                import json
                self.user["permissions"] = json.loads(row["permissions"])
        if hasattr(self, "summary"):
            self.summary.set_user(self.user)
        if hasattr(self, "settlement"):
            self.settlement.set_user(self.user)
        self.refresh()
    def refresh(self):
        if not hasattr(self, "report_combo"):
            return
        key, _label, perm = self.REPORTS[self.report_combo.currentIndex()]
        if self.user and not has_perm(self.user, perm):
            msg_warn(self, "صلاحية", "ليس لديك صلاحية عرض هذا التقرير.")
            self.table.setRowCount(0)
            self.summary_label.setText("")
            return
        start = self.date_from.date().toString("yyyy-MM-dd")
        end = self.date_to.date().toString("yyyy-MM-dd")
        if start > end:
            msg_warn(self, "الفترة", "تاريخ البداية بعد تاريخ النهاية.")
            return
        try:
            headers, rows, totals = self._run_report(key, start, end)
        except Exception as exc:  # noqa: BLE001 — عرض الخطأ للمستخدم بالعربية
            msg_error(self, "خطأ", f"تعذّر توليد التقرير: {exc}")
            return
        self._headers, self._rows, self._totals = headers, rows, totals
        self._fill_table(rows)
        self.summary_label.setText(" | ".join(f"{k}: {v}" for k, v in totals.items()))
        if hasattr(self, "summary"):
            self.summary.refresh()
        if hasattr(self, "settlement"):
            self.settlement.refresh()
    # ---------- توليد التقارير ----------
    def _run_report(self, key, start, end):
        con = self.con
        cur = get_setting(con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        f = lambda v: _fmt(v, cur)  # تنسيق كل المبالغ بعملة النظام الحالية
        q = lambda sql, p=(): con.execute(sql, p).fetchall()
        if key == "sales":
            rows = q("""SELECT i.number, i.date, COALESCE(c.name,'—'), i.subtotal, i.discount,
                        i.total, i.paid, i.remaining, i.payment_type
                        FROM sales_invoices i LEFT JOIN customers c ON c.id=i.customer_id
                        WHERE i.date BETWEEN ? AND ? AND i.status='posted' ORDER BY i.date, i.id""",
                     (start, end))
            total = sum(r["total"] for r in rows)
            return (["رقم الفاتورة", "التاريخ", "العميل", "المجموع الفرعي", "الخصم",
                     "الإجمالي", "المدفوع", "المتبقي", "الدفع"],
                    [[r[0], r[1], r[2], f(r[3]), f(r[4]), f(r[5]), f(r[6]), f(r[7]), payment_type_name(r[8])]
                     for r in rows],
                    {"عدد الفواتير": len(rows), "إجمالي المبيعات": f(total) + " " + currency_short(cur)})
        if key == "purchases":
            rows = q("""SELECT i.number, i.date, COALESCE(s.name,'—'), i.subtotal, i.discount,
                        i.expenses, i.total, i.paid, i.remaining
                        FROM purchase_invoices i LEFT JOIN suppliers s ON s.id=i.supplier_id
                        WHERE i.date BETWEEN ? AND ? AND i.status='posted' ORDER BY i.date, i.id""",
                     (start, end))
            total = sum(r["total"] for r in rows)
            return (["رقم الفاتورة", "التاريخ", "المورد", "المجموع الفرعي", "الخصم",
                     "مصروفات", "الإجمالي", "المدفوع", "المتبقي"],
                    [[r[0], r[1], r[2], f(r[3]), f(r[4]), f(r[5]), f(r[6]), f(r[7]), f(r[8])]
                     for r in rows],
                    {"عدد الفواتير": len(rows), "إجمالي المشتريات": f(total) + " " + currency_short(cur)})
        if key == "profit":
            d = profit(con, start, end)
            rows = [("إجمالي المبيعات", d["sales_today"]), ("تكلفة البضاعة المباعة", d["cogs"]),
                    ("مجمل الربح", d["gross_profit"]), ("المصروفات التشغيلية", d["expenses"]),
                    ("صافي الربح", d["net_profit"])]
            return (["البند", f"المبلغ ({currency_short(cur)})"],
                    [[k, f(v)] for k, v in rows],
                    {"صافي الربح": f(d["net_profit"]) + " " + currency_short(cur)})
        if key == "stock_moves":
            rows = q("""SELECT m.created_at, p.name, m.qty_change, m.cost, m.ref_type, m.ref_id
                        FROM stock_movements m JOIN products p ON p.id=m.product_id
                        WHERE substr(m.created_at,1,10) BETWEEN ? AND ? ORDER BY m.created_at""",
                     (start, end))
            return (["التاريخ", "الصنف", "التغير", "التكلفة", "نوع المرجع", "رقم المرجع"],
                    [[r[0], r[1], r[2], f(r[3]), stock_ref_name(r[4]), r[5] or ""] for r in rows],
                    {"عدد الحركات": len(rows)})
        if key == "counts":
            rows = q("""SELECT c.number, c.kind, c.start_date, c.end_date, c.status,
                        COUNT(l.id), COALESCE(SUM(l.diff),0), COALESCE(SUM(l.diff_value),0)
                        FROM inventory_counts c LEFT JOIN inventory_count_lines l ON l.count_id=c.id
                        GROUP BY c.id ORDER BY c.id DESC""")
            return (["رقم الجرد", "النوع", "البداية", "النهاية", "الحالة",
                     "عدد الأصناف", "إجمالي الفرق", "قيمة الفرق"],
                    [[r[0], r[1], r[2] or "", r[3] or "", count_status_name(r[4]), r[5], r[6], f(r[7])] for r in rows],
                    {"عدد عمليات الجرد": len(rows)})
        if key == "best_sellers":
            rows = q("""SELECT l.name, SUM(l.qty), SUM(l.total)
                        FROM sales_lines l JOIN sales_invoices i ON i.id=l.invoice_id
                        WHERE i.date BETWEEN ? AND ? AND i.status='posted'
                        GROUP BY l.product_id, l.name ORDER BY SUM(l.qty) DESC""", (start, end))
            return (["الصنف", "الكمية المباعة", "قيمة المبيعات"],
                    [[r[0], r[1], f(r[2])] for r in rows], {"عدد الأصناف": len(rows)})
        if key == "slow_moving":
            rows = q("""SELECT p.name, p.qty, p.avg_cost
                        FROM products p WHERE p.active=1 AND p.qty > 0 AND NOT EXISTS (
                          SELECT 1 FROM sales_lines l JOIN sales_invoices i ON i.id=l.invoice_id
                          WHERE l.product_id=p.id AND i.date BETWEEN ? AND ? AND i.status='posted')
                        ORDER BY p.qty DESC""", (start, end))
            return (["الصنف", "الكمية الحالية", "متوسط التكلفة"],
                    [[r[0], r[1], f(r[2])] for r in rows],
                    {"أصناف راكدة (لم تُبع في الفترة)": len(rows)})
        if key == "customer_debts":
            rows = q("""SELECT COALESCE(c.name,'بدون عميل'), SUM(i.remaining), COUNT(i.id)
                        FROM sales_invoices i LEFT JOIN customers c ON c.id=i.customer_id
                        WHERE i.status='posted' AND i.remaining > 0 GROUP BY i.customer_id ORDER BY 2 DESC""")
            total = sum(r[1] for r in rows)
            return (["العميل", "إجمالي الدين", "عدد الفواتير"],
                    [[r[0], f(r[1]), r[2]] for r in rows],
                    {"إجمالي ديون العملاء": f(total) + " " + currency_short(cur)})
        if key == "supplier_dues":
            rows = q("""SELECT COALESCE(s.name,'بدون مورد'), SUM(i.remaining), COUNT(i.id)
                        FROM purchase_invoices i LEFT JOIN suppliers s ON s.id=i.supplier_id
                        WHERE i.status='posted' AND i.remaining > 0 GROUP BY i.supplier_id ORDER BY 2 DESC""")
            total = sum(r[1] for r in rows)
            return (["المورد", "المستحق", "عدد الفواتير"],
                    [[r[0], f(r[1]), r[2]] for r in rows],
                    {"إجمالي مستحقات الموردين": f(total) + " " + currency_short(cur)})
        if key == "expenses_revenues":
            rows = q("""SELECT 'مصروف', title, amount, category, date FROM expenses WHERE date BETWEEN ? AND ?
                        UNION ALL
                        SELECT 'إيراد', title, amount, category, date FROM revenues WHERE date BETWEEN ? AND ?
                        ORDER BY 5""", (start, end, start, end))
            exp = sum(r[2] for r in rows if r[0] == "مصروف")
            rev = sum(r[2] for r in rows if r[0] == "إيراد")
            return (["النوع", "البيان", "المبلغ", "التصنيف", "التاريخ"],
                    [[r[0], r[1], f(r[2]), r[3] or "", r[4]] for r in rows],
                    {"إجمالي المصروفات": f(exp), "إجمالي الإيرادات": f(rev),
                     "الصافي": f(rev - exp)})
        if key == "cash_moves":
            rows = q("""SELECT m.date, b.name, m.direction, m.kind, m.amount, m.note
                        FROM cash_movements m JOIN cashboxes b ON b.id=m.cashbox_id
                        WHERE substr(m.date,1,10) BETWEEN ? AND ? ORDER BY m.date""", (start, end))
            inn = sum(r[4] for r in rows if r[2] == "in")
            out = sum(r[4] for r in rows if r[2] == "out")
            return (["التاريخ", "الصندوق", "الاتجاه", "النوع", "المبلغ", "ملاحظة"],
                    [[r[0], r[1], "وارد" if r[2] == "in" else "صادر", cash_move_kind_name(r[3]), f(r[4]), r[5] or ""]
                     for r in rows],
                    {"وارد": f(inn), "صادر": f(out), "الصافي": f(inn - out)})
        if key == "trial_balance":
            tb_rows, td, tc = trial_balance(con)
            diff = round(td - tc, 3)
            headers = ["كود الحساب", "اسم الحساب", "النوع", "مدين", "دائن"]
            data = [[r["code"], r["name"], account_type_name(r["type"]), f(r["debit"]), f(r["credit"])]
                    for r in tb_rows]
            data.append(["", "الإجمالي", "", f(td), f(tc)])
            return (headers, data,
                    {"إجمالي المدين": f(td), "إجمالي الدائن": f(tc),
                     "الحالة": "متوازن ✓" if diff == 0 else f"غير متوازن — الفرق {diff}"})
        if key == "income":
            d = profit(con, start, end)
            rows = [("إجمالي المبيعات", d["sales_today"]), ("تكلفة البضاعة المباعة", -d["cogs"]),
                    ("مجمل الربح", d["gross_profit"]), ("المصروفات التشغيلية", -d["expenses"]),
                    ("صافي الربح", d["net_profit"])]
            return (["البند", f"المبلغ ({currency_short(cur)})"],
                    [[k, f(v)] for k, v in rows],
                    {"صافي الربح": f(d["net_profit"]) + " " + currency_short(cur)})
        if key == "balance_sheet":
            # ميزانية مبسطة على أساس واحد متسق: القيم الفعلية للأصول (مخزون فعلي + صندوق + عملاء)
            # مقابل الخصوم وحقوق الملكية المستمدة من ميزان المراجعة، مع تسوية بندين حقيقيين:
            # (1) مخزون افتتاحي أُدخل بكمية أولية دون قيد محاسبي مقابل رأس المال،
            # (2) صافي ربح الفترة وفق القيود (يشمل تسويات الجرد) لا وفق services.profit وحده.
            tb_rows, _td, _tc = trial_balance(con)
            tb = {r["code"]: r for r in tb_rows}
            tb_balance = lambda code: round(tb.get(code, {}).get("debit", 0) - tb.get(code, {}).get("credit", 0), 3)
            stock = con.execute("SELECT COALESCE(SUM(qty*avg_cost),0) FROM products WHERE active=1").fetchone()[0]
            cash = con.execute("SELECT COALESCE(SUM(balance),0) FROM cashboxes").fetchone()[0]
            cust = con.execute("SELECT COALESCE(SUM(remaining),0) FROM sales_invoices WHERE status='posted'").fetchone()[0]
            supp = con.execute("SELECT COALESCE(SUM(remaining),0) FROM purchase_invoices WHERE status='posted'").fetchone()[0]
            tb_stock = tb_balance("1200")
            unrecorded_opening = round(stock - tb_stock, 3)
            capital = round(-tb_balance("3000") - tb_balance("3100"), 3)
            net_income_tb = 0.0
            for r in tb_rows:
                if r["type"] == "revenue":
                    net_income_tb += r["credit"] - r["debit"]
                elif r["type"] == "expense":
                    net_income_tb -= r["debit"] - r["credit"]
            net_income_tb = round(net_income_tb, 3)
            equity = round(capital + net_income_tb + unrecorded_opening, 3)
            assets = round(stock + cash + cust, 3)
            total_le = round(supp + equity, 3)
            rows = [("المخزون (بالقيمة الفعلية)", stock, "الموردون (مستحق)", supp),
                    ("الصندوق", cash, "رأس المال والأرباح المحتجزة", capital),
                    ("العملاء (ديون)", cust, "صافي ربح الفترة (وفق القيود)", net_income_tb),
                    ("", "", "مخزون افتتاحي غير مقيّد بقيد", unrecorded_opening),
                    ("إجمالي الأصول", assets, "إجمالي الخصوم وحقوق الملكية", total_le)]
            return (["الأصول", "المبلغ", "الخصوم وحقوق الملكية", "المبلغ"],
                    [[a, f(b) if b != "" else "", c, f(e)] for a, b, c, e in rows],
                    {"إجمالي الأصول": f(assets),
                     "إجمالي الخصوم وحقوق الملكية": f(total_le),
                     "الحالة": "متوازنة ✓" if assets == total_le
                              else f"فرق {round(assets - total_le, 3)}"})
        raise ValueError("تقرير غير معروف")
    # ---------- عرض وتصدير وطباعة ----------
    def _fill_table(self, rows):
        self.table.setColumnCount(len(self._headers))
        self.table.setHorizontalHeaderLabels(self._headers)
        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                self.table.setItem(i, j, QTableWidgetItem(str(value)))
        fit_table(self.table, 2)
        # محاذاة أعمدة الأرقام إلى اليمين (كل الأعمدة بعد العمودين الأولين في
        # معظم التقارير أرقام؛ وجداول البنود يُحاذى فيها عمود المبلغ فقط).
        if self._headers:
            align_numbers(self.table, tuple(range(1, len(self._headers))))
    def _apply_filter(self, text):
        text = (text or "").strip()
        for i in range(self.table.rowCount()):
            visible = not text or any(
                text in (self.table.item(i, j).text() if self.table.item(i, j) else "")
                for j in range(self.table.columnCount()))
            self.table.setRowHidden(i, not visible)
    def _visible_rows(self):
        rows = []
        for i in range(self.table.rowCount()):
            if not self.table.isRowHidden(i):
                rows.append([self.table.item(i, j).text() if self.table.item(i, j) else ""
                             for j in range(self.table.columnCount())])
        return rows
    def _on_print(self):
        label = self.REPORTS[self.report_combo.currentIndex()][1]
        period = f"{self.date_from.date().toString('yyyy-MM-dd')} إلى {self.date_to.date().toString('yyyy-MM-dd')}"
        html_doc = table_html(label, self._headers, self._visible_rows(), period, self._totals)
        try:
            print_html(self, html_doc, printer_name=get_setting(self.con, "a4_printer", "") or None)
        except RuntimeError as exc:
            msg_warn(self, "الطباعة", str(exc))
    def _on_export_csv(self):
        if not self._headers:
            msg_info(self, "تصدير", "لا توجد بيانات لتصديرها.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "حفظ التقرير", "report.csv", "جدول بيانات (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(self._headers)
                writer.writerows(self._visible_rows())
            msg_info(self, "تصدير", f"تم حفظ التقرير في:\n{path}")
        except OSError as exc:
            msg_error(self, "خطأ", f"تعذّر حفظ الملف: {exc}")
