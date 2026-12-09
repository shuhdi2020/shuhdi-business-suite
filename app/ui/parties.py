# -*- coding: utf-8 -*-
"""بطاقة العميل — على نمط نظام دلفي للتجارة (مواصفة الفيديو):
- شريط أدوات: بحث، إغلاق، من/إلى، كشف حساب، كشف SMS/WhatsApp، تحديث Ctrl+R،
  إضافة F8، تعديل F7، حفظ F6، حذف F11، بحث Ctrl+F، الأول/الأخير، تراجع F5، أدوات.
- حقول البطاقة كاملة: رقم العميل، الاسم، رصيد أول المدة (سالب = العميل مدين لنا،
  موجب = العميل دائن)، الرصيد الحالي، سقف الدين، الهاتف (يُحفظ بصفره الأول)، الأرضي،
  المنطقة، بداية التعامل، الإيميل، المندوب، الباركود، ملاحظات، نوع الزبون عام/خاص،
  نوع البيع قطاعي/جملة1/جملة2/تكلفة، مورد/زبون/عام، خصم مكتسب/مسموح به.
- القائمة الجانبية: 15 زر كشوفات — كلها حقيقية وتعمل.
- الجدول السفلي بأعمدة دلفي السبعة.
- تبويب ثانٍ للموردين (نفس حقول الطرف مع رصيد أول المدة).
إشارة الرصيد (دلفي): سالب = العميل مدين لنا (نطالبه) ويُعرض بالأحمر،
موجب = العميل دائن (يطالبنا) ويُعرض بالأخضر.
"""
import csv
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QTabWidget, QDialog,
                               QFormLayout, QGridLayout, QDoubleSpinBox, QComboBox, QDateEdit, QRadioButton,
                               QCheckBox, QButtonGroup, QMenu, QFileDialog, QGroupBox, QScrollArea)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QShortcut, QKeySequence, QTextDocument
try:
    # PySide6 6.12 (مُتحقق بالاستيراد المباشر): QPrinter وQPrintPreviewDialog
    # غير موجودين في QtGui/QtWidgets؛ هما في PySide6.QtPrintSupport فقط.
    # نحاول QtGui أولاً ثم نعود إلى QtPrintSupport حتى يعمل الكود على كل الإصدارات.
    from PySide6.QtGui import QPrinter
    from PySide6.QtWidgets import QPrintPreviewDialog
except ImportError:  # noqa: BLE001
    from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from ..config import COLORS, BASE_CURRENCY, currency_decimals, payment_method_name
from ..services import collect_payment, customer_balance, supplier_balance, debt_statement
from ..database import get_setting
from .theme import (fmt_money, fmt_amount, section_label, align_numbers, tidy_page,
                      page_icon_button, fit_table, chain_enter, msg_error, msg_info,
                      msg_warn, msg_confirm, arabic_preview)
from .flowlayout import FlowLayout
from .printing import table_html, print_html
SALE_TYPES = ["قطاعي", "جملة 1", "جملة 2", "تكلفة"]
def _clean_phone(phone):
    """تنظيف الهاتف: إزالة المسافات فقط — يُحفظ الصفر الأول كما هو
    (أرقام سودانية مثل 091... تبقى 091...؛ إزالة الصفر كانت عادة ليبية
    تُفسد الأرقام)."""
    return (phone or "").strip()
class ReportDialog(QDialog):
    """حوار تقرير عام: جدول + طباعة (معاينة) + تصدير CSV."""
    def __init__(self, parent, title, headers, rows, totals=None, period=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(760, 480)
        self._title, self._headers, self._rows = title, headers, rows
        self._totals, self._period = totals or {}, period
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(title))
        self.table = QTableWidget(len(rows), len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        for i, row in enumerate(rows):
            for j, v in enumerate(row):
                self.table.setItem(i, j, QTableWidgetItem(str(v)))
        fit_table(self.table)
        lay.addWidget(self.table)
        if totals:
            lay.addWidget(QLabel(" | ".join(f"{k}: {v}" for k, v in totals.items())))
        btns = QHBoxLayout()
        b_print = QPushButton("طباعة")
        b_print.clicked.connect(self._print)
        b_csv = QPushButton("تصدير جدول")
        b_csv.clicked.connect(self._csv)
        b_close = QPushButton("إغلاق")
        b_close.clicked.connect(self.accept)
        btns.addWidget(b_print); btns.addWidget(b_csv); btns.addStretch(); btns.addWidget(b_close)
        lay.addLayout(btns)
    def _print(self):
        html_doc = table_html(self._title, self._headers,
                              [[self.table.item(i, j).text() if self.table.item(i, j) else ""
                                for j in range(self.table.columnCount())]
                               for i in range(self.table.rowCount())],
                              self._period, self._totals)
        try:
            print_html(self, html_doc)
        except RuntimeError as exc:
            msg_warn(self, "الطباعة", str(exc))
    def _csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "حفظ التقرير", "report.csv", "جدول بيانات (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(self._headers)
                for i in range(self.table.rowCount()):
                    w.writerow([self.table.item(i, j).text() if self.table.item(i, j) else ""
                                for j in range(self.table.columnCount())])
            msg_info(self, "تصدير", f"تم حفظ التقرير في:\n{path}")
        except OSError as exc:
            msg_error(self, "خطأ", f"تعذّر حفظ الملف: {exc}")
class _CustomerCard(QWidget):
    """بطاقة عميل دلفي الكاملة."""
    def _cur(self):
        """العملة الأساسية الحالية من الإعدادات (افتراضياً SDG)."""
        try:
            return get_setting(self.con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        except Exception:
            return BASE_CURRENCY
    def __init__(self, con, user, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        self.current_id = None
        self.editing = False
        self._build_ui()
        self._build_shortcuts()
        self.refresh()
    # ---------- بناء الواجهة ----------
    def _build_ui(self):
        # المحتوى داخل منطقة تمرير حتى لا يُقصّ على الشاشات القصيرة
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(8)
        # صف أيقونات واحد (كما في الفيديو): أيقونة + تسمية + اختصار لكل عملية —
        # يلتف لصف ثانٍ على الشاشة الضيقة بدل أن يقصّ المحتوى
        tb = FlowLayout()
        tb.setSpacing(4)
        self.b_add = page_icon_button("إضافة  F8", "plus", self._add)
        self.b_edit = page_icon_button("تعديل  F7", "pencil", self._edit)
        self.b_save = page_icon_button("حفظ  F6", "disk", self._save)
        self.b_del = page_icon_button("حذف  F11", "trash", self._delete)
        self.b_first = page_icon_button("السجل الأول", "first", lambda: self._navigate(first=True))
        self.b_last = page_icon_button("السجل الأخير", "last", lambda: self._navigate(first=False))
        self.b_undo = page_icon_button("تراجع  F5", "undo", self._undo)
        self.b_tools = page_icon_button("أدوات", "gear", self._tools_menu)
        self.b_search = page_icon_button("بحث  Ctrl+F", "search", self._focus_search)
        self.b_refresh = page_icon_button("تحديث  Ctrl+R", "refresh", self.refresh)
        self.b_close = page_icon_button("إغلاق", "close", self._go_home)
        for b in (self.b_add, self.b_edit, self.b_save, self.b_del, self.b_first,
                  self.b_last, self.b_undo, self.b_tools, self.b_search,
                  self.b_refresh, self.b_close):
            tb.addWidget(b)
        lay.addLayout(tb)
        # صف التصفية: بحث سريع + فترة + كشف حساب — يلتف لصف ثانٍ على
        # الشاشة الضيقة بدل أن يدفع المحتوى أعرض منها (كان عرضه الأدنى
        # 758 يساوي عرض الشاشة تماماً بلا أي هامش).
        srow = FlowLayout()
        srow.addWidget(QLabel("بحث:"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("ابحث بالاسم أو الهاتف أو الرقم…")
        self.search.textChanged.connect(self.refresh)
        srow.addWidget(self.search)
        srow.addWidget(QLabel("من:"))
        self.date_from = QDateEdit(QDate.currentDate().addDays(1 - QDate.currentDate().day())); self.date_from.setDisplayFormat("yyyy-MM-dd")
        srow.addWidget(self.date_from)
        srow.addWidget(QLabel("إلى:"))
        self.date_to = QDateEdit(QDate.currentDate()); self.date_to.setDisplayFormat("yyyy-MM-dd")
        srow.addWidget(self.date_to)
        self.b_stmt = QPushButton("كشف حساب"); self.b_stmt.clicked.connect(self._customer_details)
        self.b_share = QPushButton("مشاركة الكشف"); self.b_share.clicked.connect(self._share_statement)
        self.b_share.setToolTip("مشاركة كشف الحساب عبر رسالة / واتساب")
        srow.addWidget(self.b_stmt); srow.addWidget(self.b_share)
        lay.addLayout(srow)
        # الوسط: الحقول (يمين) + أزرار العمليات والكشوفات (يسار)
        mid = QHBoxLayout()
        mid.setSpacing(10)
        card_box = QGroupBox("بطاقة العميل")
        # شبكة حقول كثيفة (زوجا حقول في كل صف) بدل نموذج صفٍّ واحد لكل حقل
        form = QGridLayout(card_box)
        form.setSpacing(8)
        form.setColumnStretch(1, 1)
        form.setColumnStretch(3, 2)
        def _flabel(text):
            lab = QLabel(text)
            lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            return lab
        self.f_id = QLineEdit(); self.f_id.setReadOnly(True)
        self.f_name = QLineEdit()
        self.f_opening = QDoubleSpinBox(); self.f_opening.setRange(-10**12, 10**12); self.f_opening.setDecimals(currency_decimals(self._cur()))
        self.f_opening.setMaximumWidth(170)  # حتى لا يمدّ الشبكة بعرض 13 رقماً
        self.f_current = QLineEdit(); self.f_current.setReadOnly(True)
        self.f_current.setStyleSheet("font-size: 18px; font-weight: bold;")
        self.f_credit_limit = QDoubleSpinBox(); self.f_credit_limit.setRange(0, 10**12); self.f_credit_limit.setDecimals(currency_decimals(self._cur()))
        self.f_credit_limit.setMaximumWidth(170)
        self.f_phone = QLineEdit(); self.f_phone.setPlaceholderText("مثال: 0912345678")
        # ذكي: كتابة هاتف عميل موجود تملأ بطاقته ورصيده فوراً — بلا بحث
        self.f_phone.textChanged.connect(self._on_phone_typed)
        self.f_landline = QLineEdit()
        self.f_region = QComboBox(); self.f_region.setEditable(True)
        self.f_start = QDateEdit(QDate.currentDate()); self.f_start.setDisplayFormat("yyyy-MM-dd")
        self.f_email = QLineEdit()
        self.f_rep = QComboBox(); self.f_rep.setEditable(True)
        self.f_barcode = QLineEdit()
        self.f_notes = QLineEdit()
        form.addWidget(_flabel("رقم العميل:"), 0, 0); form.addWidget(self.f_id, 0, 1)
        form.addWidget(_flabel("اسم العميل:"), 0, 2); form.addWidget(self.f_name, 0, 3)
        form.addWidget(_flabel("رصيد أول المدة:"), 1, 0); form.addWidget(self.f_opening, 1, 1)
        self.f_opening.setToolTip("سالب = العميل مدين لنا، موجب = دائن لنا")
        form.addWidget(_flabel("الرصيد الحالي:"), 1, 2); form.addWidget(self.f_current, 1, 3)
        form.addWidget(_flabel("سقف الدين:"), 2, 0); form.addWidget(self.f_credit_limit, 2, 1)
        form.addWidget(_flabel("الهاتف النقال:"), 2, 2); form.addWidget(self.f_phone, 2, 3)
        form.addWidget(_flabel("الهاتف الأرضي:"), 3, 0); form.addWidget(self.f_landline, 3, 1)
        form.addWidget(_flabel("المنطقة:"), 3, 2); form.addWidget(self.f_region, 3, 3)
        form.addWidget(_flabel("بداية التعامل:"), 4, 0); form.addWidget(self.f_start, 4, 1)
        form.addWidget(_flabel("الإيميل:"), 4, 2); form.addWidget(self.f_email, 4, 3)
        form.addWidget(_flabel("المندوب:"), 5, 0); form.addWidget(self.f_rep, 5, 1)
        form.addWidget(_flabel("الباركود:"), 5, 2); form.addWidget(self.f_barcode, 5, 3)
        form.addWidget(_flabel("ملاحظات:"), 6, 0); form.addWidget(self.f_notes, 6, 1, 1, 3)
        # نوع الزبون / نوع البيع / التصنيف / الخصومات
        type_row = QHBoxLayout()
        self.g_cust_type = QButtonGroup(self)
        self.r_general = QRadioButton("عام"); self.r_special = QRadioButton("خاص")
        self.r_general.setChecked(True)
        self.g_cust_type.addButton(self.r_general); self.g_cust_type.addButton(self.r_special)
        type_row.addWidget(QLabel("نوع الزبون:")); type_row.addWidget(self.r_general); type_row.addWidget(self.r_special)
        type_row.addStretch()
        form.addLayout(type_row, 7, 0, 1, 4)
        sale_row = QHBoxLayout()
        self.g_sale_type = QButtonGroup(self)
        self.sale_radios = {}
        for st in SALE_TYPES:
            rb = QRadioButton(st)
            self.g_sale_type.addButton(rb)
            self.sale_radios[st] = rb
            sale_row.addWidget(rb)
        self.sale_radios["قطاعي"].setChecked(True)
        sale_row.insertWidget(0, QLabel("نوع البيع:"))
        sale_row.addStretch()
        form.addLayout(sale_row, 8, 0, 1, 4)
        cls_row = QHBoxLayout()
        self.c_is_supplier = QCheckBox("مورد")
        self.c_is_customer = QCheckBox("زبون"); self.c_is_customer.setChecked(True)
        self.c_is_general = QCheckBox("عام")
        cls_row.addWidget(self.c_is_supplier); cls_row.addWidget(self.c_is_customer); cls_row.addWidget(self.c_is_general)
        cls_row.insertWidget(0, QLabel("تصنيف العميل:"))
        cls_row.addStretch()
        form.addLayout(cls_row, 9, 0, 1, 4)
        disc_row = QHBoxLayout()
        self.f_earned = QDoubleSpinBox(); self.f_earned.setRange(0, 100); self.f_earned.setDecimals(2); self.f_earned.setSuffix(" %")
        self.f_allowed = QDoubleSpinBox(); self.f_allowed.setRange(0, 100); self.f_allowed.setDecimals(2); self.f_allowed.setSuffix(" %")
        disc_row.addWidget(QLabel("خصم مكتسب:")); disc_row.addWidget(self.f_earned)
        disc_row.addWidget(QLabel("خصم مسموح به:")); disc_row.addWidget(self.f_allowed)
        disc_row.addStretch()
        form.addLayout(disc_row, 10, 0, 1, 4)
        # أزرار العمليات على العميل
        ops = QHBoxLayout()
        self.b_collect = QPushButton("استلام مبلغ من عميل"); self.b_collect.setObjectName("gold")
        self.b_collect.clicked.connect(lambda: self._collect("in"))
        self.b_pay = QPushButton("صرف مبلغ لعميل"); self.b_pay.setObjectName("danger")
        self.b_pay.clicked.connect(lambda: self._collect("out"))
        self.b_pos = QPushButton("نقطة بيع"); self.b_pos.clicked.connect(self._go_pos)
        ops.addWidget(self.b_collect); ops.addWidget(self.b_pay); ops.addWidget(self.b_pos)
        form.addLayout(ops, 11, 0, 1, 4)
        mid.addWidget(card_box, 2)
        # القائمة الجانبية: 15 زر كشوفات
        side_box = QGroupBox("كشوفات العميل")
        side = QVBoxLayout(side_box)
        side.setSpacing(4)
        self._side_buttons = []
        for label, slot in [
            ("كشف الديون", self.open_debt_statement),
            ("تفاصيل عميل", self._customer_details),
            ("طباعة كل العملاء", self._print_all_customers),
            ("كشف بالاستلامات", self._receipts_statement),
            ("كشف بالمدفوعات", self._payments_statement),
            ("المدينون حسب المناطق", lambda: self._by_group("debtors", "region")),
            ("الدائنون حسب المناطق", lambda: self._by_group("creditors", "region")),
            ("آخر استلامات نقدية", self._latest_receipts),
            ("المدينون حسب المندوبين", lambda: self._by_group("debtors", "rep")),
            ("الدائنون حسب المندوبين", lambda: self._by_group("creditors", "rep")),
            ("الأرباح من العملاء", self._profits_by_customer),
            ("كشف بالعائد", self._returns_statement),
            ("كشف مشتريات العملاء", self._customer_purchases),
            ("حركات كل العملاء", self._all_moves),
            ("إكسل", self._export_excel),
        ]:
            b = QPushButton(label)
            b.setMinimumHeight(30)
            b.clicked.connect(slot)
            self._side_buttons.append(b)
            side.addWidget(b)
        side.addStretch()
        mid.addWidget(side_box, 1)
        lay.addLayout(mid)
        # الجدول السفلي — أعمدة دلفي السبعة
        lay.addWidget(section_label("قائمة العملاء:"))
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["رقم العميل", "اسم العميل", "المحمول", "الرصيد الحالي", "تاريخ آخر تعامل", "المنطقة", "المندوب"])
        self.table.setMaximumHeight(220)
        self.table.itemSelectionChanged.connect(self._on_select)
        lay.addWidget(self.table)
        lay.addWidget(section_label("كشف حساب العميل المحدد:"))
        self.stmt = QTableWidget(0, 4)
        self.stmt.setHorizontalHeaderLabels(["التاريخ", "البيان", "مدين", "دائن"])
        self.stmt.setMaximumHeight(160)
        lay.addWidget(self.stmt)
        self.balance_label = QLabel("الرصيد: 0.000")
        self.balance_label.setObjectName("bigBalance")
        lay.addWidget(self.balance_label)
        scroll = QScrollArea()
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # لا تمرير أفقي أبداً — المحتوى يلتف
        page_lay = QVBoxLayout(self)
        page_lay.setContentsMargins(0, 0, 0, 0)
        page_lay.addWidget(scroll)
    def _build_shortcuts(self):
        def sc(key, fn):
            s = QShortcut(QKeySequence(key), self)
            s.setContext(Qt.WidgetWithChildrenShortcut)
            s.activated.connect(fn)
        sc("F8", self._add)
        sc("F7", self._edit)
        sc("F6", self._save)
        sc("F11", self._delete)
        sc("F5", self._undo)
        sc("Ctrl+F", self._focus_search)
        sc("Ctrl+R", self.refresh)
    # ---------- أدوات مساعدة ----------
    def set_user(self, user):
        self.user = user
    def _period(self):
        return (self.date_from.date().toString("yyyy-MM-dd"),
                self.date_to.date().toString("yyyy-MM-dd"))
    def _go_home(self):
        win = self.window()
        if win is not None and hasattr(win, "show_page"):
            win.show_page("الشاشة الرئيسية")
    def _go_pos(self):
        win = self.window()
        if win is not None and hasattr(win, "show_page"):
            win.show_page("نقطة بيع")
    def _focus_search(self):
        self.search.setFocus()
        self.search.selectAll()
    def _show_report(self, title, headers, rows, totals=None):
        start, end = self._period()
        ReportDialog(self, title, headers, rows, totals, period=f"{start} إلى {end}").exec()
    def _fill_combos(self):
        for combo, col in ((self.f_region, "region"), (self.f_rep, "sales_rep")):
            cur = combo.currentText()
            vals = [r[0] for r in self.con.execute(
                f"SELECT DISTINCT {col} FROM customers WHERE {col} IS NOT NULL AND {col}<>'' ORDER BY {col}").fetchall()]
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(vals)
            combo.setCurrentText(cur)
            combo.blockSignals(False)
    # ---------- العرض والتحديد ----------
    def refresh(self):
        if self.con is None:
            return
        self._fill_combos()
        q = self.search.text().strip()
        rows = self.con.execute(
            "SELECT * FROM customers WHERE name LIKE ? OR phone LIKE ? OR CAST(id AS TEXT) LIKE ? ORDER BY name",
            (f"%{q}%", f"%{q}%", f"%{q}%")).fetchall()
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            bal = customer_balance(self.con, r["id"])
            last = self.con.execute(
                "SELECT MAX(d) FROM (SELECT date d FROM sales_invoices WHERE customer_id=? "
                "UNION ALL SELECT date FROM payments WHERE party_type='customer' AND party_id=?)",
                (r["id"], r["id"])).fetchone()[0]
            vals = [str(r["id"]), r["name"], r["phone"] or "", fmt_amount(bal, self._cur()),
                    last or "", r["region"] or "", r["sales_rep"] or ""]
            for j, v in enumerate(vals):
                item = QTableWidgetItem(v)
                if j == 3:
                    item.setForeground(Qt.red if bal < 0 else Qt.darkGreen)
                self.table.setItem(i, j, item)
            self.table.item(i, 0).setData(Qt.UserRole, r["id"])
        if self.current_id:
            self._load_customer(self.current_id)
        elif rows and not self.editing:
            # لا عميل محدد: اعرض أول عميل كما في الفيديو (بطاقة مملوءة ورصيد ظاهر)
            self._load_customer(rows[0]["id"])
            self.table.setCurrentCell(0, 0)
        self._show_statement()
        align_numbers(self.table, (3,))
        fit_table(self.table, 1)
    def _selected_id(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        return self.table.item(row, 0).data(Qt.UserRole)
    def _on_select(self):
        pid = self._selected_id()
        if pid:
            self._load_customer(pid)
        self._show_statement()
    def _on_phone_typed(self, text):
        """عند كتابة هاتف عميل مسجَّل أثناء إضافة عميل جديد: تُملأ بطاقته
        ورصيده فوراً بدل إعادة إدخال بياناته."""
        if self.current_id or self.con is None:
            return
        phone = _clean_phone(text)
        if len(phone) < 9:
            return
        row = self.con.execute(
            "SELECT id FROM customers WHERE phone=? ORDER BY id LIMIT 1", (phone,)).fetchone()
        if row:
            self._load_customer(row["id"])
            for i in range(self.table.rowCount()):
                if self.table.item(i, 0) and self.table.item(i, 0).data(Qt.UserRole) == row["id"]:
                    self.table.setCurrentCell(i, 0)
                    break
    def _load_customer(self, pid):
        row = self.con.execute("SELECT * FROM customers WHERE id=?", (pid,)).fetchone()
        if not row:
            return
        self.current_id = pid
        self.editing = False
        self.f_id.setText(str(row["id"]))
        self.f_name.setText(row["name"])
        self.f_opening.setValue(row["opening_balance"] or 0)
        bal = customer_balance(self.con, pid)
        self.f_current.setText(f"{fmt_money(bal, self._cur())}  ({'مدين لنا' if bal < 0 else 'دائن' if bal > 0 else 'متوازن'})")
        self.f_current.setStyleSheet(
            f"font-size: 18px; font-weight: bold; color: {COLORS['red']}; background: {COLORS['red_bg']};" if bal < 0 else
            f"font-size: 18px; font-weight: bold; color: {COLORS['green']}; background: {COLORS['green_bg']};" if bal > 0 else
            "font-size: 18px; font-weight: bold;")
        self.f_credit_limit.setValue(row["credit_limit"] or 0)
        self.f_phone.setText(row["phone"] or "")
        self.f_landline.setText(row["landline"] or "")
        self.f_region.setCurrentText(row["region"] or "")
        if row["start_date"]:
            self.f_start.setDate(QDate.fromString(row["start_date"], "yyyy-MM-dd"))
        self.f_email.setText(row["email"] or "")
        self.f_rep.setCurrentText(row["sales_rep"] or "")
        self.f_barcode.setText(row["barcode"] or "")
        self.f_notes.setText(row["notes"] or "")
        (self.r_special if row["customer_type"] == "خاص" else self.r_general).setChecked(True)
        self.sale_radios.get(row["sale_type"] or "قطاعي", self.sale_radios["قطاعي"]).setChecked(True)
        self.c_is_supplier.setChecked(bool(row["is_supplier"]))
        self.c_is_customer.setChecked(bool(row["is_customer"]))
        self.c_is_general.setChecked(row["customer_type"] == "عام" and not row["is_customer"] and not row["is_supplier"])
        self.f_earned.setValue(row["earned_discount"] or 0)
        self.f_allowed.setValue(row["allowed_discount"] or 0)
    # ---------- إضافة / تعديل / حفظ / حذف / تراجع ----------
    def _clear_form(self):
        self.current_id = None
        self.editing = True
        for w in (self.f_id, self.f_name, self.f_phone, self.f_landline, self.f_email,
                  self.f_barcode, self.f_notes):
            w.clear()
        self.f_opening.setValue(0)
        self.f_current.clear()
        self.f_credit_limit.setValue(0)
        self.f_region.setCurrentText("")
        self.f_rep.setCurrentText("")
        self.f_start.setDate(QDate.currentDate())
        self.r_general.setChecked(True)
        self.sale_radios["قطاعي"].setChecked(True)
        self.c_is_supplier.setChecked(False)
        self.c_is_customer.setChecked(True)
        self.c_is_general.setChecked(False)
        self.f_earned.setValue(0)
        self.f_allowed.setValue(0)
        self.f_name.setFocus()
    def _add(self):
        self._clear_form()
    def _edit(self):
        if not self.current_id:
            msg_warn(self, "تنبيه", "اختر عميلاً من الجدول أولاً.")
            return
        self.editing = True
        self.f_name.setFocus()
    def _save(self):
        name = self.f_name.text().strip()
        if not name:
            msg_warn(self, "خطأ", "أدخل اسم العميل.")
            return
        phone = _clean_phone(self.f_phone.text())
        landline = _clean_phone(self.f_landline.text())
        cust_type = "خاص" if self.r_special.isChecked() else "عام"
        sale_type = next((k for k, rb in self.sale_radios.items() if rb.isChecked()), "قطاعي")
        vals = (name, phone, self.f_region.currentText().strip(), self.f_rep.currentText().strip(),
                self.f_barcode.text().strip(), landline, self.f_email.text().strip(),
                self.f_start.date().toString("yyyy-MM-dd"), self.f_notes.text().strip(),
                cust_type, sale_type, self.f_earned.value(), self.f_allowed.value(),
                1 if self.c_is_supplier.isChecked() else 0,
                1 if self.c_is_customer.isChecked() else 0,
                self.f_credit_limit.value(), self.f_opening.value())
        try:
            if self.current_id:
                self.con.execute(
                    """UPDATE customers SET name=?, phone=?, region=?, sales_rep=?, barcode=?,
                       landline=?, email=?, start_date=?, notes=?, customer_type=?, sale_type=?,
                       earned_discount=?, allowed_discount=?, is_supplier=?, is_customer=?,
                       credit_limit=?, opening_balance=? WHERE id=?""",
                    vals + (self.current_id,))
            else:
                cur = self.con.cursor()
                cur.execute(
                    """INSERT INTO customers(name, phone, region, sales_rep, barcode, landline, email,
                       start_date, notes, customer_type, sale_type, earned_discount, allowed_discount,
                       is_supplier, is_customer, credit_limit, opening_balance)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", vals)
                self.current_id = cur.lastrowid
            self.con.commit()
        except Exception as e:
            msg_error(self, "تعذّر الحفظ", str(e))
            return
        self.editing = False
        self.refresh()
        msg_info(self, "تم", "تم حفظ بطاقة العميل بنجاح.")
    def _delete(self):
        if not self.current_id:
            msg_warn(self, "تنبيه", "اختر عميلاً من الجدول أولاً.")
            return
        n = self.con.execute("SELECT COUNT(*) c FROM sales_invoices WHERE customer_id=?",
                             (self.current_id,)).fetchone()["c"]
        if n:
            msg_warn(self, "لا يمكن الحذف",
                                f"هذا العميل لديه {n} فاتورة بيع — لا يُحذف عميل له معاملات.")
            return
        if not msg_confirm(self, "تأكيد الحذف", "هل تريد حذف هذا العميل؟"):
            return
        self.con.execute("DELETE FROM customers WHERE id=?", (self.current_id,))
        self.con.commit()
        self.current_id = None
        self._clear_form()
        self.refresh()
    def _undo(self):
        if self.current_id:
            self._load_customer(self.current_id)
        else:
            self._clear_form()
        self.editing = False
    def _navigate(self, first=True):
        rows = self.con.execute("SELECT id FROM customers ORDER BY id").fetchall()
        if not rows:
            return
        self._load_customer(rows[0]["id"] if first else rows[-1]["id"])
        self._show_statement()
    def _tools_menu(self):
        menu = QMenu(self)
        a1 = menu.addAction("تحديث جميع العملاء")
        a2 = menu.addAction("طباعة كل العملاء")
        a3 = menu.addAction("تصدير العملاء إلى جدول")
        act = menu.exec(self.b_tools.mapToGlobal(self.b_tools.rect().bottomLeft()))
        if act == a1:
            self.refresh()
            msg_info(self, "تحديث", "تم تحديث أرصدة جميع العملاء.")
        elif act == a2:
            self._print_all_customers()
        elif act == a3:
            self._export_excel()
    # ---------- تحصيل / صرف ----------
    def _collect(self, direction):
        if not self.current_id:
            msg_warn(self, "تنبيه", "اختر عميلاً من الجدول أولاً.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("استلام مبلغ من عميل" if direction == "in" else "صرف مبلغ لعميل")
        dlg.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(dlg)
        form = QFormLayout()
        amt = QDoubleSpinBox(); amt.setRange(0.001, 10**12); amt.setDecimals(currency_decimals(self._cur()))
        note = QLineEdit()
        form.addRow("المبلغ:", amt); form.addRow("ملاحظة:", note)
        lay.addLayout(form)
        btn = QPushButton("تأكيد"); btn.setObjectName("gold")
        def _do():
            try:
                collect_payment(self.con, "customer", self.current_id, amt.value(),
                                method="cash",
                                cashbox_id=1, user_id=(self.user or {}).get("id"), note=note.text())
            except Exception as e:
                msg_error(dlg, "خطأ", str(e))
                return
            msg_info(dlg, "تم", "تم تسجيل العملية بنجاح.")
            dlg.accept()
            self.refresh()
        btn.clicked.connect(_do)
        lay.addWidget(btn)
        dlg.exec()
    # ---------- كشف الحساب ----------
    def _statement_rows(self, pid, start=None, end=None):
        rows = []
        opening = self.con.execute("SELECT opening_balance FROM customers WHERE id=?", (pid,)).fetchone()
        rows.append((start or "—", "رصيد أول المدة", opening["opening_balance"] if opening else 0, 0))
        for r in self.con.execute(
                "SELECT date, number, total FROM sales_invoices WHERE customer_id=? AND status='posted' ORDER BY date",
                (pid,)).fetchall():
            if start and r["date"] < start:
                continue
            if end and r["date"] > end:
                continue
            rows.append((r["date"], f"فاتورة بيع {r['number']}", r["total"], 0))
        for r in self.con.execute(
                "SELECT date, amount, note FROM payments WHERE party_type='customer' AND party_id=? ORDER BY date",
                (pid,)).fetchall():
            if start and r["date"] < start:
                continue
            if end and r["date"] > end:
                continue
            rows.append((r["date"], f"تحصيل {r['note'] or ''}", 0, r["amount"]))
        return sorted(rows)
    def _show_statement(self):
        if not self.current_id:
            self.stmt.setRowCount(0)
            self.balance_label.setText("الرصيد: 0.000")
            return
        rows = self._statement_rows(self.current_id)
        self.stmt.setRowCount(len(rows))
        for i, (d, desc, dr, cr) in enumerate(rows):
            for j, v in enumerate([d, desc, fmt_money(dr, self._cur()), fmt_money(cr, self._cur())]):
                self.stmt.setItem(i, j, QTableWidgetItem(str(v)))
        bal = customer_balance(self.con, self.current_id)
        self.balance_label.setText(
            f"الرصيد الحالي: {fmt_money(bal, self._cur())}  ({'مدين لنا' if bal < 0 else 'دائن' if bal > 0 else 'متوازن'})")
        self.balance_label.setStyleSheet(f"color: {COLORS['red']};" if bal < 0 else
                                         f"color: {COLORS['green']};" if bal > 0 else "")
        align_numbers(self.stmt, (2, 3))
        fit_table(self.stmt, 1)
    def _customer_details(self):
        if not self.current_id:
            msg_warn(self, "تنبيه", "اختر عميلاً من الجدول أولاً.")
            return
        start, end = self._period()
        name = self.con.execute("SELECT name FROM customers WHERE id=?", (self.current_id,)).fetchone()["name"]
        rows = self._statement_rows(self.current_id, start, end)
        bal = customer_balance(self.con, self.current_id)
        self._show_report(f"تفاصيل عميل — {name}",
                          ["التاريخ", "البيان", "مدين", "دائن"],
                          [[d, desc, fmt_money(dr, self._cur()), fmt_money(cr, self._cur())] for d, desc, dr, cr in rows],
                          {"الرصيد الحالي": fmt_money(bal, self._cur())})
    def _statement_html(self, pid):
        name = self.con.execute("SELECT name FROM customers WHERE id=?", (pid,)).fetchone()["name"]
        rows = self._statement_rows(pid)
        bal = customer_balance(self.con, pid)
        body = "".join(f"<tr><td>{d}</td><td>{desc}</td><td>{fmt_money(dr, self._cur())}</td><td>{fmt_money(cr, self._cur())}</td></tr>"
                       for d, desc, dr, cr in rows)
        return (f"<html dir='rtl'><body><h2>كشف حساب — {name}</h2>"
                f"<table border='1' width='100%'><tr><th>التاريخ</th><th>البيان</th><th>مدين</th><th>دائن</th></tr>{body}</table>"
                f"<h3>الرصيد الحالي: {fmt_money(bal, self._cur())}</h3></body></html>")
    def _share_statement(self):
        """كشف حساب SMS / WhatsApp: يُصدَّر الكشف كملف HTML ليُشارَك عبر واتساب من الهاتف
        (لا يوجد إرسال مباشر من برنامج سطح المكتب)."""
        if not self.current_id:
            msg_warn(self, "تنبيه", "اختر عميلاً من الجدول أولاً.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "حفظ كشف الحساب للمشاركة", "statement.html", "HTML (*.html)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self._statement_html(self.current_id))
            msg_info(self, "تم", f"تم حفظ كشف الحساب في:\n{path}\nأرسله للعميل عبر واتساب من هاتفك.")
        except OSError as exc:
            msg_error(self, "خطأ", f"تعذّر حفظ الملف: {exc}")
    def _print_statement(self):
        if not self.current_id:
            msg_warn(self, "تنبيه", "اختر عميلاً من الجدول أولاً.")
            return
        printer = QPrinter(QPrinter.HighResolution)
        dlg = QPrintPreviewDialog(printer, self)
        arabic_preview(dlg)
        doc = QTextDocument()
        doc.setHtml(self._statement_html(self.current_id))
        dlg.paintRequested.connect(lambda p: doc.print_(p))
        dlg.exec()
    # ---------- كشف الديون (قائمة دلفي المنسدلة بمستويين) ----------
    def open_debt_statement(self):
        menu = QMenu(self)
        for basis, basis_label in (("opening", "أول المدة (المرحلة)"), ("current", "الحالي (الآن)")):
            sub = menu.addMenu(basis_label)
            for kind, kind_label in (("debtors", "كشف المدينين"), ("creditors", "كشف الدائنين")):
                sub2 = sub.addMenu(kind_label)
                for sale_type in [None, "قطاعي", "جملة 1", "جملة 2", "تكلفة"]:
                    label = "الكل" if sale_type is None else sale_type
                    act = sub2.addAction(label)
                    act.triggered.connect(
                        lambda _c, b=basis, k=kind, st=sale_type: self._show_debt(b, k, st))
        menu.exec(self.b_tools.mapToGlobal(self.b_tools.rect().bottomLeft())
                  if hasattr(self, "b_tools") else self.mapToGlobal(self.rect().topLeft()))
    def _show_debt(self, basis, kind, sale_type):
        rows = debt_statement(self.con, "customer", basis, kind, sale_type)
        total = sum(abs(r[2]) for r in rows)
        basis_label = "أول المدة" if basis == "opening" else "الحالي"
        kind_label = "المدينين" if kind == "debtors" else "الدائنين"
        st_label = sale_type or "الكل"
        self._show_report(f"كشف الديون — {basis_label} — {kind_label} — {st_label}",
                          ["رقم العميل", "اسم العميل", "الرصيد", "المنطقة", "المندوب"],
                          [[r[0], r[1], fmt_money(r[2], self._cur()), r[3], r[4]] for r in rows],
                          {"عدد العملاء": len(rows), "الإجمالي": fmt_money(total, self._cur())})
    # ---------- الكشوفات الجانبية ----------
    def _print_all_customers(self):
        rows = self.con.execute("SELECT * FROM customers ORDER BY name").fetchall()
        data = [[r["id"], r["name"], r["phone"] or "", fmt_money(customer_balance(self.con, r["id"]), self._cur()),
                 r["region"] or "", r["sales_rep"] or ""] for r in rows]
        html_doc = table_html("قائمة كل العملاء",
                              ["رقم العميل", "اسم العميل", "المحمول", "الرصيد الحالي", "المنطقة", "المندوب"],
                              data, totals={"عدد العملاء": len(rows)})
        try:
            print_html(self, html_doc)
        except RuntimeError as exc:
            msg_warn(self, "الطباعة", str(exc))
    def _receipts_statement(self):
        start, end = self._period()
        rows = self.con.execute(
            """SELECT p.date, COALESCE(c.name,'—'), p.amount, p.note FROM payments p
               LEFT JOIN customers c ON c.id=p.party_id
               WHERE p.party_type='customer' AND p.direction='in' AND p.date BETWEEN ? AND ?
               ORDER BY p.date""", (start, end)).fetchall()
        total = sum(r["amount"] for r in rows)
        self._show_report("كشف بالاستلامات", ["التاريخ", "العميل", "المبلغ", "ملاحظة"],
                          [[r[0], r[1], fmt_money(r[2], self._cur()), r[3] or ""] for r in rows],
                          {"الإجمالي": fmt_money(total, self._cur())})
    def _payments_statement(self):
        start, end = self._period()
        rows = self.con.execute(
            """SELECT p.date, COALESCE(c.name,'—'), p.amount, p.note FROM payments p
               LEFT JOIN customers c ON c.id=p.party_id
               WHERE p.party_type='customer' AND p.direction='out' AND p.date BETWEEN ? AND ?
               ORDER BY p.date""", (start, end)).fetchall()
        total = sum(r["amount"] for r in rows)
        self._show_report("كشف بالمدفوعات", ["التاريخ", "العميل", "المبلغ", "ملاحظة"],
                          [[r[0], r[1], fmt_money(r[2], self._cur()), r[3] or ""] for r in rows],
                          {"الإجمالي": fmt_money(total, self._cur())})
    def _by_group(self, kind, group):
        col = "region" if group == "region" else "sales_rep"
        label = "المنطقة" if group == "region" else "المندوب"
        kind_label = "المدينون" if kind == "debtors" else "الدائنون"
        agg = {}
        for r in self.con.execute("SELECT * FROM customers").fetchall():
            bal = customer_balance(self.con, r["id"])
            if kind == "debtors" and bal >= -0.0005:
                continue
            if kind == "creditors" and bal <= 0.0005:
                continue
            key = r[col] or "—"
            cnt, tot = agg.get(key, (0, 0.0))
            agg[key] = (cnt + 1, tot + abs(bal))
        rows = [[k, v[0], fmt_money(v[1], self._cur())] for k, v in sorted(agg.items(), key=lambda kv: -kv[1][1])]
        self._show_report(f"{kind_label} حسب {label}", [label, "عدد العملاء", "إجمالي الرصيد"], rows,
                          {"الإجمالي": fmt_money(sum(v[1] for v in agg.values()), self._cur())})
    def _latest_receipts(self):
        rows = self.con.execute(
            """SELECT p.date, COALESCE(c.name,'—'), p.amount, p.method FROM payments p
               LEFT JOIN customers c ON c.id=p.party_id
               WHERE p.party_type='customer' AND p.direction='in'
               ORDER BY p.date DESC, p.id DESC LIMIT 50""").fetchall()
        total = sum(r["amount"] for r in rows)
        self._show_report("آخر استلامات نقدية", ["التاريخ", "العميل", "المبلغ", "الطريقة"],
                          [[r[0], r[1], fmt_money(r[2], self._cur()), payment_method_name(r[3])] for r in rows],
                          {"الإجمالي": fmt_money(total, self._cur())})
    def _profits_by_customer(self):
        start, end = self._period()
        rows = self.con.execute(
            """SELECT COALESCE(c.name,'—'), COALESCE(SUM(l.qty*l.price),0) sales,
                      COALESCE(SUM(l.qty*l.cost),0) cogs
               FROM sales_lines l JOIN sales_invoices i ON i.id=l.invoice_id
               LEFT JOIN customers c ON c.id=i.customer_id
               WHERE i.date BETWEEN ? AND ? AND i.status='posted'
               GROUP BY i.customer_id ORDER BY 1""", (start, end)).fetchall()
        data = [[r[0], fmt_money(r[1], self._cur()), fmt_money(r[2], self._cur()), fmt_money(r[1] - r[2], self._cur())] for r in rows]
        total = sum(r[1] - r[2] for r in rows)
        self._show_report("الأرباح من العملاء", ["العميل", "المبيعات", "التكلفة", "الربح"], data,
                          {"إجمالي الربح": fmt_money(total, self._cur())})
    def _returns_statement(self):
        start, end = self._period()
        rows = self.con.execute(
            """SELECT r.date, r.number, COALESCE(c.name,'—'), r.amount, r.reason FROM returns r
               JOIN sales_invoices i ON i.id=r.ref_invoice_id
               LEFT JOIN customers c ON c.id=i.customer_id
               WHERE r.kind='sale' AND r.date BETWEEN ? AND ? ORDER BY r.date""", (start, end)).fetchall()
        total = sum(r["amount"] for r in rows)
        self._show_report("كشف بالعائد (مرتجعات البيع)", ["التاريخ", "رقم المرتجع", "العميل", "المبلغ", "السبب"],
                          [[r[0], r[1], r[2], fmt_money(r[3], self._cur()), r[4] or ""] for r in rows],
                          {"الإجمالي": fmt_money(total, self._cur())})
    def _customer_purchases(self):
        start, end = self._period()
        rows = self.con.execute(
            """SELECT i.date, i.number, s.name, i.total, i.remaining FROM purchase_invoices i
               JOIN suppliers s ON s.id=i.supplier_id
               WHERE i.date BETWEEN ? AND ? AND i.status='posted'
               AND EXISTS (SELECT 1 FROM customers c WHERE c.is_supplier=1 AND c.name=s.name)
               ORDER BY i.date""", (start, end)).fetchall()
        total = sum(r["total"] for r in rows)
        self._show_report("كشف مشتريات العملاء (عملاء هم أيضاً موردون)",
                          ["التاريخ", "رقم الفاتورة", "العميل/المورد", "الإجمالي", "المتبقي"],
                          [[r[0], r[1], r[2], fmt_money(r[3], self._cur()), fmt_money(r[4], self._cur())] for r in rows],
                          {"الإجمالي": fmt_money(total, self._cur())})
    def _all_moves(self):
        start, end = self._period()
        rows = self.con.execute(
            """SELECT i.date, COALESCE(c.name,'—'), 'فاتورة بيع ' || i.number, i.total, 0
               FROM sales_invoices i LEFT JOIN customers c ON c.id=i.customer_id
               WHERE i.date BETWEEN ? AND ? AND i.status='posted'
               UNION ALL
               SELECT p.date, COALESCE(c.name,'—'), 'تحصيل', 0, p.amount
               FROM payments p LEFT JOIN customers c ON c.id=p.party_id
               WHERE p.party_type='customer' AND p.direction='in' AND p.date BETWEEN ? AND ?
               ORDER BY 1""", (start, end, start, end)).fetchall()
        self._show_report("حركات كل العملاء", ["التاريخ", "العميل", "البيان", "مدين", "دائن"],
                          [[r[0], r[1], r[2], fmt_money(r[3], self._cur()), fmt_money(r[4], self._cur())] for r in rows])
    def _export_excel(self):
        rows = self.con.execute("SELECT * FROM customers ORDER BY name").fetchall()
        path, _ = QFileDialog.getSaveFileName(self, "حفظ العملاء", "customers.csv", "جدول بيانات (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["رقم العميل", "اسم العميل", "المحمول", "الرصيد الحالي", "المنطقة", "المندوب",
                            "نوع الزبون", "نوع البيع", "رصيد أول المدة", "سقف الدين"])
                for r in rows:
                    w.writerow([r["id"], r["name"], r["phone"] or "", fmt_amount(customer_balance(self.con, r['id']), self._cur()),
                                r["region"] or "", r["sales_rep"] or "", r["customer_type"], r["sale_type"],
                                fmt_amount(r['opening_balance'] or 0, self._cur()), fmt_amount(r['credit_limit'] or 0, self._cur())])
            msg_info(self, "تصدير", f"تم حفظ ملف العملاء في:\n{path}")
        except OSError as exc:
            msg_error(self, "خطأ", f"تعذّر حفظ الملف: {exc}")
class _SupplierTab(QWidget):
    """تبويب الموردين — بطاقة مورد مبسطة بنفس حقول الطرف."""
    def _cur(self):
        """العملة الأساسية الحالية من الإعدادات (افتراضياً SDG)."""
        try:
            return get_setting(self.con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        except Exception:
            return BASE_CURRENCY
    def __init__(self, con, user, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(8)
        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("ابحث عن مورد…")
        self.search.textChanged.connect(self.refresh)
        b_add = QPushButton("إضافة مورد"); b_add.setObjectName("gold"); b_add.clicked.connect(self._add)
        b_edit = QPushButton("تعديل"); b_edit.clicked.connect(self._edit)
        b_pay = QPushButton("دفع"); b_pay.clicked.connect(self._pay)
        b_print = QPushButton("طباعة كشف الحساب"); b_print.setObjectName("ghost"); b_print.clicked.connect(self._print_statement)
        top.addWidget(self.search); top.addWidget(b_add); top.addWidget(b_edit); top.addWidget(b_pay); top.addWidget(b_print)
        lay.addLayout(top)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["الاسم", "الهاتف", "العنوان", "الرصيد المستحق"])
        self.table.itemSelectionChanged.connect(self._show_statement)
        lay.addWidget(self.table)
        lay.addWidget(QLabel("كشف الحساب (فواتير + دفعات):"))
        self.stmt = QTableWidget(0, 4)
        self.stmt.setHorizontalHeaderLabels(["التاريخ", "البيان", "مدين", "دائن"])
        lay.addWidget(self.stmt)
        self.balance_label = QLabel("الرصيد: 0.000"); self.balance_label.setObjectName("cardValue")
        lay.addWidget(self.balance_label)
        self.refresh()
    def set_user(self, user):
        self.user = user
    def refresh(self):
        if self.con is None:
            return
        q = self.search.text().strip()
        rows = self.con.execute(
            "SELECT * FROM suppliers WHERE name LIKE ? OR phone LIKE ? ORDER BY name",
            (f"%{q}%", f"%{q}%")).fetchall()
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            bal = supplier_balance(self.con, r["id"])
            for j, v in enumerate([r["name"], r["phone"] or "", r["address"] or "", fmt_money(bal, self._cur())]):
                self.table.setItem(i, j, QTableWidgetItem(str(v)))
            self.table.item(i, 0).setData(Qt.UserRole, r["id"])
        align_numbers(self.table, (3,))
        fit_table(self.table, 0)
        self._show_statement()
    def _selected(self):
        row = self.table.currentRow()
        if row < 0:
            return None, None
        return self.table.item(row, 0).data(Qt.UserRole), self.table.item(row, 0).text()
    def _dialog(self, party=None):
        dlg = QDialog(self)
        dlg.setWindowTitle("تعديل مورد" if party else "إضافة مورد")
        dlg.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(dlg); form = QFormLayout()
        name = QLineEdit(party["name"] if party else "")
        phone = QLineEdit(party["phone"] or "" if party else "")
        address = QLineEdit(party["address"] or "" if party else "")
        opening = QDoubleSpinBox(); opening.setRange(-10**12, 10**12); opening.setDecimals(currency_decimals(self._cur()))
        opening.setValue(party["opening_balance"] if party else 0)
        form.addRow("الاسم:", name); form.addRow("الهاتف:", phone); form.addRow("العنوان:", address)
        form.addRow("رصيد أول المدة:", opening)
        lay.addLayout(form)
        btn = QPushButton("حفظ"); btn.setObjectName("gold")
        def _save():
            if not name.text().strip():
                msg_warn(dlg, "خطأ", "أدخل الاسم.")
                return
            try:
                if party:
                    self.con.execute("UPDATE suppliers SET name=?, phone=?, address=?, opening_balance=? WHERE id=?",
                                     (name.text().strip(), _clean_phone(phone.text()), address.text().strip(),
                                      opening.value(), party["id"]))
                else:
                    self.con.execute("INSERT INTO suppliers(name,phone,address,opening_balance) VALUES(?,?,?,?)",
                                     (name.text().strip(), _clean_phone(phone.text()), address.text().strip(), opening.value()))
                self.con.commit()
            except Exception as e:
                msg_error(dlg, "تعذّر الحفظ", str(e)); return
            dlg.accept()
        btn.clicked.connect(_save)
        lay.addWidget(btn)
        # Enter: الاسم → الهاتف → العنوان → الرصيد → الحفظ — بلا فأرة
        chain_enter([name, phone, address, opening], final=_save)
        return dlg
    def _open_card(self, row=None):
        """بطاقة المورد حوار غير مشروط: يبقى مفتوحاً ويمكن التنقل لباقي
        الشاشات أثناءه؛ إن كانت بطاقة مفتوحة تُغلق وتُفتح المطلوبة بدل نسخة ثانية."""
        if getattr(self, "_card_dlg", None) is not None:
            try:
                self._card_dlg.close()
            except RuntimeError:
                pass
            self._card_dlg = None
        dlg = self._dialog(row)
        self._card_dlg = dlg
        dlg.finished.connect(lambda _r: self.refresh())
        dlg.finished.connect(lambda _r: setattr(self, "_card_dlg", None))
        dlg.show()
    def _add(self):
        self._open_card(None)
    def _edit(self):
        pid, _n = self._selected()
        if not pid:
            msg_warn(self, "تنبيه", "اختر مورداً من الجدول أولاً.")
            return
        row = self.con.execute("SELECT * FROM suppliers WHERE id=?", (pid,)).fetchone()
        self._open_card(dict(row))
    def _pay(self):
        pid, name = self._selected()
        if not pid:
            msg_warn(self, "تنبيه", "اختر مورداً من الجدول أولاً.")
            return
        dlg = QDialog(self); dlg.setWindowTitle("دفع لمورد")
        dlg.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(dlg); form = QFormLayout()
        amt = QDoubleSpinBox(); amt.setRange(0.001, 10**12); amt.setDecimals(currency_decimals(self._cur()))
        note = QLineEdit()
        form.addRow("المبلغ:", amt); form.addRow("ملاحظة:", note)
        lay.addLayout(form)
        btn = QPushButton("تأكيد"); btn.setObjectName("gold")
        def _do():
            try:
                collect_payment(self.con, "supplier", pid, amt.value(), cashbox_id=1,
                                user_id=(self.user or {}).get("id"), note=note.text())
            except Exception as e:
                msg_error(dlg, "خطأ", str(e)); return
            msg_info(dlg, "تم", "تم تسجيل الدفع بنجاح.")
            dlg.accept(); self.refresh()
        btn.clicked.connect(_do); lay.addWidget(btn)
        dlg.exec()
    def _statement_rows(self, pid):
        rows = []
        opening = self.con.execute("SELECT opening_balance FROM suppliers WHERE id=?", (pid,)).fetchone()
        rows.append(("—", "رصيد أول المدة", opening["opening_balance"] if opening else 0, 0))
        for r in self.con.execute("SELECT date, number, total FROM purchase_invoices WHERE supplier_id=? ORDER BY date", (pid,)).fetchall():
            rows.append((r["date"], f"فاتورة شراء {r['number']}", 0, r["total"]))
        for r in self.con.execute("SELECT date, amount, note FROM payments WHERE party_type='supplier' AND party_id=? ORDER BY date", (pid,)).fetchall():
            rows.append((r["date"], f"دفع {r['note'] or ''}", r["amount"], 0))
        return sorted(rows)
    def _show_statement(self):
        pid, _n = self._selected()
        if not pid:
            self.stmt.setRowCount(0); self.balance_label.setText("الرصيد: 0.000"); return
        rows = self._statement_rows(pid)
        self.stmt.setRowCount(len(rows))
        for i, (d, desc, dr, cr) in enumerate(rows):
            for j, v in enumerate([d, desc, fmt_money(dr, self._cur()), fmt_money(cr, self._cur())]):
                self.stmt.setItem(i, j, QTableWidgetItem(str(v)))
        self.balance_label.setText(f"الرصيد: {fmt_money(supplier_balance(self.con, pid), self._cur())}")
    def _print_statement(self):
        pid, name = self._selected()
        if not pid:
            msg_warn(self, "تنبيه", "اختر مورداً من الجدول أولاً.")
            return
        rows = self._statement_rows(pid)
        body = "".join(f"<tr><td>{d}</td><td>{desc}</td><td>{fmt_money(dr, self._cur())}</td><td>{fmt_money(cr, self._cur())}</td></tr>"
                       for d, desc, dr, cr in rows)
        html_doc = (f"<html dir='rtl'><body><h2>كشف حساب — {name}</h2>"
                    f"<table border='1' width='100%'><tr><th>التاريخ</th><th>البيان</th><th>مدين</th><th>دائن</th></tr>{body}</table>"
                    f"<h3>الرصيد المستحق: {fmt_money(supplier_balance(self.con, pid), self._cur())}</h3></body></html>")
        printer = QPrinter(QPrinter.HighResolution)
        dlg = QPrintPreviewDialog(printer, self)
        arabic_preview(dlg)
        doc = QTextDocument(); doc.setHtml(html_doc)
        dlg.paintRequested.connect(lambda p: doc.print_(p))
        dlg.exec()
class PartiesPage(QWidget):
    """صفحة العملاء والموردين — تبويب بطاقة عميل (دلفي) + تبويب الموردين."""
    def __init__(self, con, user=None, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(8)
        title = QLabel("بطاقة عميل"); title.setObjectName("title"); lay.addWidget(title)
        tabs = QTabWidget()
        self.cust_tab = _CustomerCard(con, user)
        self.sup_tab = _SupplierTab(con, user)
        tabs.addTab(self.cust_tab, "العملاء")
        tabs.addTab(self.sup_tab, "الموردون")
        lay.addWidget(tabs)
    def set_user(self, user):
        self.user = user
        self.cust_tab.set_user(user)
        self.sup_tab.set_user(user)
    def refresh(self):
        self.cust_tab.refresh()
        self.sup_tab.refresh()
    def open_debt_statement(self):
        self.cust_tab.open_debt_statement()
