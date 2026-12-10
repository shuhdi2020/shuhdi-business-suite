# -*- coding: utf-8 -*-
"""نقطة البيع — على نمط نظام دلفي للتجارة (مواصفة الفيديو):
- شريط أدوات (10 أزرار): جديدة F8 | على الحساب Ctrl+Q | معلقة F9 | السعر F2 |
  الكمية F3 | حذف F12 | تحديث Ctrl+R | البطاقة F10 | ترحيل F5 | طباعة F1
  (اختصارا F6 لتعديل الكمية وF11 للطباعة يعملان من لوحة المفاتيح بلا زر ظاهر)
- رأس الفاتورة: رقم فاتورة تلقائي متسلسل (000001…)، العميل بإكمال تلقائي، ملاحظات.
- جدول أصناف الفاتورة بتسعة أعمدة بعربي واضح — وعمودا العبوة
  (الكمية بالصندوق/سعر الصندوق) من حجم العبوة وسعرها في بطاقة الصنف.
- شبكة أصناف سريعة مرقمة 00–31، ولوحة إجماليات (خصم/إجمالي/مدفوع/متبقي).
- عند الترحيل والمدفوع ≠ الإجمالي: رسالة دلفي حرفياً قبل تسجيل الفرق ديناً على العميل.
الاعتماد عبر services.create_sale (قيد مزدوج + مخزون + صندوق)، والطباعة عبر printing.py.
"""
import math
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QComboBox, QDoubleSpinBox,
                               QTextBrowser, QDialog, QGridLayout, QScrollArea, QMainWindow,
                               QCompleter, QDialogButtonBox, QFormLayout, QFrame)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QShortcut, QKeySequence
from shiboken6 import delete as _delete_cpp
from ..config import COLORS, BASE_CURRENCY, currency_decimals
from ..services import create_sale, record_return
from ..database import get_setting
from .theme import (has_perm, fmt_money, fmt_amount, fmt_box_qty, align_numbers, page_icon_button,
                      fit_table, chain_enter, input_number, msg_error, msg_info,
                      msg_warn, msg_confirm, arabic_button_box, toolbar_icon)
from .flowlayout import FlowLayout
from .printing import invoice_html, print_html

CREDIT_CONFIRM_MSG = ("عفواً.. المدفوع لا يساوي إجمالي الفاتورة. "
                      "سيتم تسجيل هذا المدفوع للعميل المذكور، هل ترغب في الاستمرار؟")


class _KeypadDialog(QDialog):
    """لوحة مفاتيح على الشاشة (F4) — تدخل رقماً وتعيده."""

    def __init__(self, parent=None, title="لوحة المفاتيح"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(self)
        self.display = QLineEdit("0")
        self.display.setReadOnly(True)
        self.display.setAlignment(Qt.AlignLeft)
        self.display.setStyleSheet("font-size: 20px; font-weight: bold;")
        lay.addWidget(self.display)
        grid = QGridLayout()
        self._val = ""
        for i, key in enumerate(["7", "8", "9", "4", "5", "6", "1", "2", "3", "0", ".", "C"]):
            b = QPushButton(key)
            b.setMinimumSize(60, 44)
            b.clicked.connect(lambda _c, k=key: self._press(k))
            grid.addWidget(b, i // 3, i % 3)
        lay.addLayout(grid)
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        arabic_button_box(btns, ok_text="موافق")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    def _press(self, key):
        if key == "C":
            self._val = ""
        else:
            self._val += key
        self.display.setText(self._val or "0")

    def value(self):
        try:
            return float(self._val or 0)
        except ValueError:
            return 0.0


class POSPage(QWidget):
    def _cur(self):
        """العملة الأساسية الحالية من الإعدادات (افتراضياً SDG)."""
        try:
            return get_setting(self.con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        except Exception:
            return BASE_CURRENCY

    def _apply_currency(self):
        """خانات المبالغ (خصم/مدفوع) تتبع العملة الحالية."""
        dec = currency_decimals(self._cur())
        self.discount.setDecimals(dec)
        self.paid.setDecimals(dec)

    def __init__(self, con, user=None, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        self.cart = {}  # product_id -> {"name":, "price":, "qty":, "stock":, "code":, "unit":}
        self.held = {}  # الفواتير المعلقة: label -> cart copy
        self.last_invoice_id = None
        # المدفوع الذكي: يُملأ تلقائياً بالإجمالي ما لم يلمسه الكاشير
        # يدوياً (كتابة/زر دفع سريع/لوحة مفاتيح/على الحساب) — أمر شُهدي
        # 2026-12-09: «المدفوع إلا تكتبي أنت؟» + «تكون بطريقة ذكية جداً».
        self._paid_touched = False
        self._auto_paid = False
        # الرجوع للقائمة الرئيسية: تضبطه نافذة البيع المستقلة (POSWindow)
        # على إغلاقها؛ بلا نافذة يبقى الزر بلا أثر (اختبارات الصفحة منفردة).
        self.on_exit = None
        self._build_ui()
        self._build_shortcuts()
        self.refresh()

    # ---------- الواجهة ----------
    def _build_ui(self):
        # المحتوى داخل منطقة تمرير حتى لا يُقصّ على الشاشات القصيرة
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(6, 8, 6, 8)
        lay.setSpacing(8)
        title_row = QHBoxLayout()
        title = QLabel("نقطة بيع"); title.setObjectName("title")
        title_row.addWidget(title)
        title_row.addStretch()
        # رجوع للقائمة الرئيسية — في أعلى الشاشة على الطرف: السلة تبقى
        # محفوظة في نافذة البيع وتعود كما هي عند فتحها من جديد.
        self._exit_btn = QPushButton(toolbar_icon("undo", color=COLORS["navy"]),
                                     "رجوع للقائمة الرئيسية")
        self._exit_btn.setObjectName("ghost")
        self._exit_btn.setToolTip("العودة للقائمة الرئيسية — تبقى سلة البيع محفوظة")
        self._exit_btn.clicked.connect(self._exit_pos)
        title_row.addWidget(self._exit_btn)
        lay.addLayout(title_row)

        # شريط أدوات نقطة البيع — أزرار تلتف لصف جديد عند ضيق النافذة
        # (FlowLayout) بدل قصّها أو إظهار شريط تمرير أفقي.
        self._tb_btns = {}
        tb = FlowLayout()
        for short, full, slot, kind in [
            ("جديدة", "فاتورة جديدة — F8", self._new_invoice, "plus"),
            ("على الحساب", "بيع على الحساب — Ctrl+Q", self._on_account, "person"),
            ("معلقة", "فواتير معلقة — F9", self._held_dialog, "clock"),
            ("السعر", "تعديل السعر — F2", self._edit_price, "tag"),
            ("الكمية", "تعديل الكمية — F3", self._edit_qty, "pencil"),
            ("حذف", "حذف الصنف — F12", self._delete_line, "trash"),
            ("تحديث", "تحديث — Ctrl+R", self.refresh, "refresh"),
            ("البطاقة", "بطاقة العميل — F10", self._show_customer_card, "idcard"),
            ("ترحيل", "ترحيل الفاتورة — F5", self._confirm, "check"),
            ("طباعة", "طباعة — F1", self._reprint_last, "printer"),
        ]:
            b = page_icon_button(short, kind, slot)
            b.setToolTip(full)
            self._tb_btns[short] = b
            tb.addWidget(b)
        lay.addLayout(tb)

        # رأس الفاتورة — إطار بعنوان داخلي (لا عنوان على الحد: كان يتداخل
        # مع شريط الأدوات فوقه) وحقول بعرض محدود لا تتمدد (كانت عريضة
        # وشينة) — أمر شُهدي 2026-12-10: «بنفس تنسيق الجهة اليسرى مظبوط».
        head_box = QFrame()
        head_box.setStyleSheet(
            f"QFrame {{ background: white; border: 1px solid {COLORS['royal']}; border-radius: 4px; }}")
        head_outer = QVBoxLayout(head_box)
        head_outer.setContentsMargins(10, 8, 10, 10)
        head_outer.setSpacing(8)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        head_title = QLabel("بيانات الفاتورة")
        head_title.setStyleSheet(f"font-size: 15px; font-weight: bold; color: {COLORS['navy']};")
        title_row.addWidget(head_title)
        title_row.addStretch(1)
        # نوع البيع شارة في صف العنوان — لا تأكل عرض صف الحقول (كان
        # يضيق الصف 114 بكسل فيضغط الحقول عند 1024).
        self.sale_kind = QLabel("مبيعات نقدية")
        self.sale_kind.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {COLORS['royal']};")
        title_row.addWidget(self.sale_kind)
        head_outer.addLayout(title_row)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(QLabel("العميل:"))
        self.customer_edit = QLineEdit()
        self.customer_edit.setPlaceholderText("اسم العميل…")
        self.customer_edit.textChanged.connect(self._on_customer_text)
        # Enter في العميل ينزل للقارئ مباشرة — بلا فأرة
        self.customer_edit.returnPressed.connect(lambda: self.barcode.setFocus())
        head.addWidget(self.customer_edit, 2)
        self.customer_id = None
        head.addWidget(QLabel("ملاحظات:"))
        self.note = QLineEdit()
        self.note.returnPressed.connect(lambda: self.barcode.setFocus())
        head.addWidget(self.note, 2)
        head.addWidget(QLabel("القارئ:"))
        self.barcode = QLineEdit()
        self.barcode.setPlaceholderText("باركود…")
        self.barcode.returnPressed.connect(self._scan_barcode)
        head.addWidget(self.barcode, 2)
        head_outer.addLayout(head)
        # تحذير الدين القديم: يظهر فور اختيار عميل عليه دين — قبل البيع.
        self.debt_label = QLabel("")
        self.debt_label.setWordWrap(True)
        self.debt_label.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {COLORS['red']};")
        self.debt_label.hide()
        head_outer.addWidget(self.debt_label)
        lay.addWidget(head_box)

        # جدول أصناف الفاتورة (أعمدة دلفي التسعة)
        self.lines_table = QTableWidget(0, 9)
        self.lines_table.setMinimumHeight(180)
        # سقف الارتفاع حتى تبقى لوحة الإجماليات والمدفوع ظاهرة في شاشة 768
        # بلا تمرير طويل — الجدول نفسه يمرر داخلياً عند كثرة الأصناف.
        self.lines_table.setMaximumHeight(240)
        self.lines_table.setHorizontalHeaderLabels(
            ["رقم\nالصنف", "الوصف", "الكود", "الكمية\nبالقطعة", "سعر\nالقطعة",
             "الكمية\nبالصندوق", "سعر\nالصندوق", "القيمة", "الوحدة"])
        self.lines_table.cellDoubleClicked.connect(self._lines_double_clicked)
        lay.addWidget(self.lines_table, 1)

        # الوسط: شبكة الأصناف السريعة — بعرض الصفحة كاملاً داخل منطقة
        # التمرير (لوحة الإجماليات ثابتة خارجها، انظر أسفل _build_ui).
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        # حد أدنى 3 أعمدة للأصناف السريعة (3×110 + فواصل) حتى في شاشة 1024
        scroll.setMinimumWidth(322)
        self._quick_scroll = scroll
        grid_wrap = QWidget()
        # شبكة الأصناف السريعة متدفقة (FlowLayout) لا أعمدة ثابتة:
        # 5 أعمدة ثابتة كانت تحتاج ~640px فتُضغط في 518px عند
        # 1024px فتتداخل الأزرار 21px ويظهر شريط أفقي — أما التدفق
        # فيلفّ الأزرار لصف جديد حسب العرض المتاح فلا تداخل ولا تمرير.
        self.grid = FlowLayout(grid_wrap)
        scroll.setWidget(grid_wrap)
        lay.addWidget(scroll)

        # لوحة أرقام كبيرة (كما في الفيديو): الإجمالي أصفر على أزرق، المدفوع أخضر، المتبقي أزرق
        totals_box = QFrame()
        totals_box.setObjectName("totalsPanel")
        totals_box.setStyleSheet(
            f"QFrame#totalsPanel {{ background: white; border: 1px solid {COLORS['royal']}; border-radius: 4px; }}")
        totals = QVBoxLayout(totals_box)
        totals.setSpacing(6)
        self.discount = QDoubleSpinBox()
        self.discount.setRange(0, 10**9); self.discount.setDecimals(currency_decimals(self._cur())); self.discount.setPrefix("خصم: ")
        self.discount.valueChanged.connect(self._recalc)
        totals.addWidget(self.discount)
        # الإجمالي: تسمية صغيرة فوق المبلغ الكبير (كنمط «المدفوع نقداً»
        # أسفله) — التسمية والمبلغ معاً في سطر واحد كان عرضهما الأدنى
        # يكبر مع المبلغ فيدفع محتوى الصفحة أعرض من نافذة 1024 فيُقصّ
        # زرّا «جديدة» و«طباعة» عند العودة للصفحة وسلّتها ممتلئة.
        # المبلغ وحده أقصر بكثير فيبقى ظاهراً كاملاً على سطر واحد
        # مهما كبر، والتفافه احتياط أخير لا يفرض عرضاً.
        total_box = QFrame()
        total_box.setStyleSheet(
            f"background: {COLORS['navy']}; border-radius: 3px;")
        tb_lay = QVBoxLayout(total_box)
        tb_lay.setContentsMargins(8, 6, 8, 6)
        tb_lay.setSpacing(0)
        total_cap = QLabel("الإجمالي النهائي")
        total_cap.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {COLORS['gold_light']};")
        tb_lay.addWidget(total_cap)
        self.total_big = QLabel(fmt_money(0, self._cur()))
        self.total_big.setStyleSheet(f"font-size: 28px; font-weight: bold; color: {COLORS['gold_light']};")
        self.total_big.setWordWrap(True)
        tb_lay.addWidget(self.total_big)
        totals.addWidget(total_box)
        # التسمية فوق الخانة بدل بادئة طويلة داخلها — اللوحة أضيق فتناسب
        # الشاشات الصغيرة، والرقم يبقى كبيراً واضحاً.
        paid_lbl = QLabel("المدفوع نقداً")
        paid_lbl.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {COLORS['green']};")
        totals.addWidget(paid_lbl)
        self.paid = QDoubleSpinBox()
        self.paid.setRange(0, 10**9); self.paid.setDecimals(currency_decimals(self._cur()))
        self.paid.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {COLORS['green']}; background: {COLORS['green_bg']}; border: 2px solid {COLORS['green']};")
        self.paid.valueChanged.connect(self._on_paid_changed)
        totals.addWidget(self.paid)
        # Enter: الخصم → المدفوع → ترحيل الفاتورة — بلا فأرة
        chain_enter([self.discount, self.paid], final=self._confirm)
        # المتبقي: تسمية صغيرة فوق المبلغ الكبير — كالإجمالي تماماً.
        self._remain_box = QFrame()
        self._remain_box.setStyleSheet("background: white; border-radius: 3px;")
        rb_lay = QVBoxLayout(self._remain_box)
        rb_lay.setContentsMargins(6, 4, 6, 4)
        rb_lay.setSpacing(0)
        self.remain_cap = QLabel("المتبقي")
        self.remain_cap.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {COLORS['navy']};")
        rb_lay.addWidget(self.remain_cap)
        self.remain_amt = QLabel(fmt_money(0, self._cur()))
        self.remain_amt.setStyleSheet(f"font-size: 28px; font-weight: bold; color: {COLORS['navy']};")
        self.remain_amt.setWordWrap(True)
        rb_lay.addWidget(self.remain_amt)
        totals.addWidget(self._remain_box)
        quick = FlowLayout()
        # أزرار الدفع السريع نسبية للإجمالي: المبلغ الدقيق + التقريب لأعلى
        # لأقرب 100 / 500 / 1000 — لا مبالغ مقطوعة ثابتة.
        self._quick_btns = {}
        for key, tip in (("exact", "المبلغ الدقيق"),
                         ("up100", "التقريب لأعلى لأقرب 100"),
                         ("up500", "التقريب لأعلى لأقرب 500"),
                         ("up1000", "التقريب لأعلى لأقرب 1000")):
            b = QPushButton("—")
            b.setToolTip(tip)
            b.clicked.connect(lambda _c, k=key: self._quick_pay(k))
            self._quick_btns[key] = b
            quick.addWidget(b)
        b_pad = QPushButton("مفاتيح  F4")
        b_pad.clicked.connect(self._keypad_paid)
        quick.addWidget(b_pad)
        totals.addLayout(quick)
        actions = FlowLayout()
        b_post = QPushButton("ترحيل فاتورة  F5")
        b_post.setObjectName("gold")
        b_post.clicked.connect(self._confirm)
        actions.addWidget(b_post)
        b_ret = QPushButton("نقطة ترجيع (مرتجع)")
        b_ret.setObjectName("ghost")
        b_ret.clicked.connect(self.open_return_window)
        actions.addWidget(b_ret)
        totals.addLayout(actions)
        totals.addStretch()
        # لوحة الإجماليات ثابتة خارج منطقة التمرير: الإجمالي والمدفوع
        # والمتبقي وزر الترحيل ظاهرة دائماً بلا تمرير — أمر شُهدي
        # 2026-12-09: «تنزل تحت عشان تبيع أو ترحل الفاتورة؟ ... دي م
        # طريقة مهنية، اطلع وانزل». الصفحة: تمرير (يسار) + لوحة (يمين).
        totals_box.setFixedWidth(350)
        self.totals_box = totals_box

        outer = QScrollArea()
        outer.setWidget(content)
        outer.setWidgetResizable(True)
        # لا شريط تمرير أفقي أبداً: الصفوف تلتف بدل القصّ.
        outer.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.setFrameShape(QScrollArea.NoFrame)
        self._outer_scroll = outer
        page_lay = QHBoxLayout(self)
        page_lay.setContentsMargins(0, 0, 0, 0)
        page_lay.setSpacing(6)
        page_lay.addWidget(outer, 1)
        page_lay.addWidget(totals_box)

    def _build_shortcuts(self):
        def sc(key, fn):
            s = QShortcut(QKeySequence(key), self)
            s.setContext(Qt.WidgetWithChildrenShortcut)
            s.activated.connect(fn)
        sc("F1", self._reprint_last)
        sc("F2", self._edit_price)
        sc("F3", self._edit_qty)
        sc("F5", self._confirm)
        sc("F6", self._edit_qty)
        sc("F8", self._new_invoice)
        sc("F9", self._held_dialog)
        sc("F10", self._show_customer_card)
        sc("F11", self._reprint_last)
        sc("F12", self._delete_line)
        sc("F4", self._keypad_paid)
        sc("Ctrl+Q", self._on_account)
        sc("Ctrl+R", self.refresh)

    # ---------- عام ----------
    def _exit_pos(self):
        """رجوع للقائمة الرئيسية — السلة تبقى محفوظة في نافذة البيع."""
        if callable(getattr(self, "on_exit", None)):
            self.on_exit()

    def set_user(self, user):
        self.user = user

    def refresh(self):
        if self.con is None:
            return
        self._apply_currency()
        self._load_quick_grid()
        self._render_lines()

    def _load_quick_grid(self):
        # حذف فوري لا مؤجل: deleteLater يترك الأزرار القديمة أبناءً
        # ظاهرين فوق مكانهم (فوق الأزرار الجديدة نفسها) حتى تعود دورة
        # الأحداث؛ فكل إعادة بناء كانت تكدّس زراً مكرراً فوق سابقه،
        # ويتكاثر مع كل تبديل صفحة. الحذف الفوري يبقي زراً واحداً
        # لكل صنف في كل لحظة.
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                _delete_cpp(item.widget())
        rows = self.con.execute(
            "SELECT id, name, barcode, sale_price, qty, pack_qty, pack_price FROM products WHERE active=1 ORDER BY id LIMIT 32").fetchall()
        for i, r in enumerate(rows):
            b = QPushButton(f"{i:02d}\n{r['name']}\n{fmt_amount(r['sale_price'], self._cur())}")
            b.setMinimumSize(110, 64)
            b.clicked.connect(lambda _c, row=dict(r): self._add_to_cart(row))
            self.grid.addWidget(b)
        # بلا أصناف سريعة تُخفى اللوحة كلها بدل مستطيل أزرق فارغ
        if hasattr(self, "_quick_scroll"):
            self._quick_scroll.setVisible(bool(rows))

    # ---------- السلة ----------
    def _price_for_customer(self, product):
        """سعر البيع حسب نوع بيع العميل (دلفي): قطاعي = سعر البيع،
        جملة1/جملة2 = سعر البيع بعد الخصم المسموح به إن وُجد،
        تكلفة = متوسط التكلفة."""
        base = float(product["sale_price"])
        if not self.customer_id:
            return base
        row = self.con.execute("SELECT sale_type, allowed_discount FROM customers WHERE id=?",
                               (self.customer_id,)).fetchone()
        if not row:
            return base
        if row["sale_type"] == "تكلفة":
            return float(product.get("avg_cost") or base)
        if row["sale_type"] in ("جملة 1", "جملة 2") and (row["allowed_discount"] or 0):
            return round(base * (1 - float(row["allowed_discount"]) / 100), 3)
        return base

    def _add_to_cart(self, p):
        if p["qty"] <= 0:
            msg_warn(self, "غير متاح", f"الصنف {p['name']} غير متوفر في المخزون.")
            return
        price = self._price_for_customer(p)
        item = self.cart.get(p["id"])
        if item:
            if item["qty"] + 1 > p["qty"]:
                msg_warn(self, "كمية غير كافية", f"الكمية المتاحة من {p['name']} هي {p['qty']}.")
                return
            item["qty"] += 1
        else:
            self.cart[p["id"]] = {"name": p["name"], "price": price, "qty": 1,
                                  "stock": p["qty"], "code": p.get("barcode") or "",
                                  "unit": p.get("unit") or "قطعة",
                                  "pack_qty": p.get("pack_qty") or 0,
                                  "pack_price": p.get("pack_price") or 0}
        self._render_lines()

    def _scan_barcode(self):
        q = self.barcode.text().strip()
        if not q:
            return
        # يجد الصنف بباركوده أو بباركود إحدى نكهاته.
        from ..services import find_product_by_barcode
        row = find_product_by_barcode(self.con, q)
        if row:
            self._add_to_cart(row)
            self.barcode.clear()
        else:
            msg_warn(self, "غير موجود", f"لا يوجد صنف بالباركود {q}.")

    def _render_lines(self):
        self.lines_table.setRowCount(len(self.cart))
        for i, (pid, it) in enumerate(self.cart.items()):
            # عمودا العبوة من بطاقة الصنف: الكمية بالصندوق = القطع ÷ عدد
            # القطع في العبوة، وسعر الصندوق = سعر العبوة — بلا كسور طويلة
            # (قطعة من صندوق 12 ← «0.08» لا «0.083333»).
            pack = it.get("pack_qty") or 0
            box_qty = fmt_box_qty(it["qty"], pack)
            box_price = fmt_amount(it.get("pack_price") or 0, self._cur()) if pack > 0 else fmt_amount(0, self._cur())
            vals = [str(pid), it["name"], it["code"], f"{it['qty']:g}", fmt_amount(it['price'], self._cur()),
                    box_qty, box_price, fmt_amount(it['price'] * it['qty'], self._cur()), it["unit"]]
            for j, v in enumerate(vals):
                self.lines_table.setItem(i, j, QTableWidgetItem(v))
        align_numbers(self.lines_table, (3, 4, 5, 6, 7))
        fit_table(self.lines_table, 1)
        self._recalc()

    def _totals(self):
        subtotal = sum(it["price"] * it["qty"] for it in self.cart.values())
        return round(subtotal, 3), round(max(0.0, subtotal - self.discount.value()), 3)

    def _quick_values(self, total):
        """قيم أزرار الدفع السريع لإجمالي معين: الدقيق + التقريب لأعلى
        لأقرب 100/500/1000 (قيم مميزة دائماً — إن تطابقت قيمتان تُرفع الأكبر خطوة)."""
        vals = {"exact": total}
        seen = {total}
        for key, step in (("up100", 100), ("up500", 500), ("up1000", 1000)):
            v = math.ceil(total / step) * step
            if v <= total:
                v += step
            while v in seen:
                v += step
            seen.add(v)
            vals[key] = v
        return vals

    def _on_paid_changed(self):
        """أي تغيير في المدفوع من الكاشير (كتابة/زر/لوحة مفاتيح/على
        الحساب) يوقف الملء التلقائي لهذه الفاتورة — التلقائي فقط ما
        لم يُلمس، أما القيمة البرمجية من الملء نفسه فلا تُلغيها."""
        if not self._auto_paid:
            self._paid_touched = True
        self._recalc()

    def _quick_pay(self, key):
        _sub, total = self._totals()
        if total <= 0:
            return
        self._paid_touched = True
        self.paid.setValue(self._quick_values(total)[key])

    def _recalc(self):
        _sub, total = self._totals()
        # الملء الذكي للمدفوع: ما لم يلمسه الكاشير، المدفوع = الإجمالي
        # دائماً (بيع نقدي عادي بلا كتابة إطلاقاً)؛ وإن صار الإجمالي
        # صفراً (سلة فارغة) عاد المدفوع صفراً.
        if not self._paid_touched:
            target = total if total > 0 else 0
            if self.paid.value() != target:
                self._auto_paid = True
                self.paid.blockSignals(True)
                self.paid.setValue(target)
                self.paid.blockSignals(False)
                self._auto_paid = False
        paid = self.paid.value()
        cur = self._cur()
        self.total_big.setText(fmt_money(total, cur))
        if total > 0 and paid > total:
            # دفع أكثر من الإجمالي: الباقي يُرجع للزبون — يُعرض واضحاً بدل سالب مربك
            self.remain_cap.setText("الباقي للزبون")
            self.remain_amt.setText(fmt_money(paid - total, cur))
            self._remain_box.setStyleSheet(
                f"background: {COLORS['green_bg']}; border-radius: 3px;")
            self.remain_cap.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {COLORS['green']};")
            self.remain_amt.setStyleSheet(f"font-size: 28px; font-weight: bold; color: {COLORS['green']};")
        else:
            remaining = max(0.0, total - paid)
            self.remain_cap.setText("المتبقي")
            self.remain_amt.setText(fmt_money(remaining, cur))
            self._remain_box.setStyleSheet("background: white; border-radius: 3px;")
            self.remain_cap.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {COLORS['navy']};")
            self.remain_amt.setStyleSheet(f"font-size: 28px; font-weight: bold; color: {COLORS['navy']};")
        for key, b in self._quick_btns.items():
            if total <= 0:
                b.setEnabled(False)
                b.setText("المبلغ الدقيق" if key == "exact" else "—")
            else:
                b.setEnabled(True)
                b.setText(fmt_amount(self._quick_values(total)[key], cur))
        self.sale_kind.setText("مبيعات آجلة" if (self.customer_id and total - paid > 0) else "مبيعات نقدية")

    def _selected_pid(self):
        row = self.lines_table.currentRow()
        if row < 0 or row >= len(self.cart):
            return None
        return list(self.cart.keys())[row]

    def _lines_double_clicked(self, row, col):
        if col == 3:
            self._edit_qty()
        elif col == 4:
            self._edit_price()

    def _edit_qty(self):
        pid = self._selected_pid()
        if not pid:
            msg_warn(self, "تنبيه", "اختر صنفاً من الفاتورة أولاً.")
            return
        it = self.cart[pid]
        qty, ok = input_number(self, "تعديل الكمية", f"كمية {it['name']}:", it["qty"], 0.1, it["stock"], 3)
        if ok:
            it["qty"] = qty
            self._render_lines()

    def _edit_price(self):
        pid = self._selected_pid()
        if not pid:
            msg_warn(self, "تنبيه", "اختر صنفاً من الفاتورة أولاً.")
            return
        it = self.cart[pid]
        price, ok = input_number(self, "تعديل السعر", f"سعر {it['name']}:", it["price"], 0, 10**9, currency_decimals(self._cur()))
        if ok:
            it["price"] = price
            self._render_lines()

    def _delete_line(self):
        pid = self._selected_pid()
        if not pid:
            return
        self.cart.pop(pid, None)
        self._render_lines()

    # ---------- العميل ----------
    def _on_customer_text(self, text):
        text = text.strip()
        self.customer_id = None
        self.debt_label.hide()
        if not text:
            self._recalc()
            return
        row = self.con.execute("SELECT id, name FROM customers WHERE name LIKE ? ORDER BY name LIMIT 1",
                               (f"%{text}%",)).fetchone()
        if row and row["name"] == text:
            self.customer_id = row["id"]
        elif row:
            # إكمال تلقائي: إن كان هناك تطابق واحد فقط يُعتمد
            n = self.con.execute("SELECT COUNT(*) c FROM customers WHERE name LIKE ?", (f"%{text}%",)).fetchone()["c"]
            if n == 1:
                self.customer_id = row["id"]
        if self.customer_id:
            # ذكي: دين قديم؟ حذّر البائع فوراً قبل البيع — لا مفاجآت بعد الترحيل
            from ..services import customer_balance
            bal = customer_balance(self.con, self.customer_id)
            if bal < 0:
                self.debt_label.setText(
                    f"⚠ عليه دين قديم: {fmt_money(-bal, self._cur())} — اطلب السداد قبل البيع")
                self.debt_label.setStyleSheet(
                    f"font-size: 16px; font-weight: bold; color: {COLORS['red']};")
                self.debt_label.show()
            elif bal > 0:
                self.debt_label.setText(f"له رصيد دائن: {fmt_money(bal, self._cur())}")
                self.debt_label.setStyleSheet(
                    f"font-size: 16px; font-weight: bold; color: {COLORS['green']};")
                self.debt_label.show()
        self._recalc()

    def _show_customer_card(self):
        if not self.customer_id:
            msg_info(self, "البطاقة", "اكتب اسم العميل أولاً في حقل العميل.")
            return
        row = self.con.execute("SELECT * FROM customers WHERE id=?", (self.customer_id,)).fetchone()
        if not row:
            return
        from ..services import customer_balance
        bal = customer_balance(self.con, self.customer_id)
        msg_info(
            self, "بطاقة العميل",
            f"العميل: {row['name']}\nالهاتف: {row['phone'] or '—'}\n"
            f"المنطقة: {row['region'] or '—'} — المندوب: {row['sales_rep'] or '—'}\n"
            f"نوع البيع: {row['sale_type']} — الرصيد الحالي: {fmt_money(bal, self._cur())}")

    def _keypad_paid(self):
        dlg = _KeypadDialog(self, "لوحة المفاتيح — المدفوع")
        if dlg.exec() == QDialog.Accepted:
            # صريح حتى لو ساوت القيمة الحالية (بلا إشارة valueChanged)
            self._paid_touched = True
            self.paid.setValue(dlg.value())

    # ---------- فواتير معلقة / جديدة / على الحساب ----------
    def _new_invoice(self):
        if self.cart:
            label = f"معلقة {len(self.held) + 1}"
            self.held[label] = (dict(self.cart), self.customer_id, self.customer_edit.text(),
                                self.discount.value(), self.paid.value(), self.note.text())
        self._clear()

    def _held_dialog(self):
        if not self.held:
            msg_info(self, "فواتير معلقة", "لا توجد فواتير معلقة.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("فواتير معلقة")
        dlg.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(dlg)
        for label in list(self.held):
            b = QPushButton(f"استئناف: {label}")
            def _resume(_c, lab=label):
                cart, cid, cname, disc, paid, note = self.held.pop(lab)
                self.cart = cart
                self.customer_id = cid
                self.customer_edit.setText(cname)
                self.discount.setValue(disc)
                self.paid.setValue(paid)
                # قيمة مستعادة من اختيار سابق — لا ملء تلقائي عليها
                self._paid_touched = True
                self.note.setText(note)
                self._render_lines()
                dlg.accept()
            b.clicked.connect(_resume)
            lay.addWidget(b)
        dlg.exec()

    def _on_account(self):
        """ع الحساب: البيع الآجل على حساب العميل المحدد."""
        if not self.customer_id:
            msg_warn(self, "على الحساب", "اكتب اسم العميل أولاً — العميل يجب أن يكون مسجَّلاً في بطاقة العميل.")
            return
        self.paid.setValue(0)
        self._recalc()
        msg_info(self, "على الحساب", "الفاتورة على حساب العميل — المدفوع 0 وسيُسجَّل الباقي ديناً عليه عند الترحيل.")
        self._paid_touched = True  # اختيار صريح: لا ملء تلقائي بعدها

    def _clear(self):
        self.cart.clear()
        self.customer_id = None
        self.customer_edit.clear()
        self.note.clear()
        self.discount.setValue(0)
        self.paid.setValue(0)
        # فاتورة جديدة: الملء التلقائي يعود (بعد setValue لأن الإشارة
        # نفسها تُعلِّم «مُلموساً»).
        self._paid_touched = False
        self._render_lines()
        self.refresh()

    # ---------- الترحيل والطباعة ----------
    def _confirm(self):
        if not self.cart:
            msg_warn(self, "سلة فارغة", "أضف أصنافاً إلى الفاتورة أولاً.")
            return
        if self.discount.value() > 0 and not has_perm(self.user, "sales.discount"):
            msg_warn(self, "لا توجد صلاحية", "ليس لديك صلاحية منح خصم. أزل الخصم أو اطلب من المدير.")
            return
        _sub, total = self._totals()
        paid = min(self.paid.value(), total)
        allow_credit = has_perm(self.user, "sales.credit") or has_perm(self.user, "sales.*") or (self.user or {}).get("role") == "admin"
        if paid < total:
            if not self.customer_id:
                msg_warn(self, "بيع آجل", "المدفوع أقل من الإجمالي — اختر عميلاً مسجَّلاً لتسجيل الباقي ديناً عليه.")
                return
            if not allow_credit:
                msg_warn(self, "بيع آجل غير مسموح", "ليس لديك صلاحية البيع الآجل أو الجزئي.")
                return
            # رسالة دلفي حرفياً قبل الترحيل الآجل
            if not msg_confirm(self, "تأكيد الترحيل", CREDIT_CONFIRM_MSG):
                return
        lines = [(pid, it["qty"], it["price"]) for pid, it in self.cart.items()]
        try:
            # الرقم تلقائي متسلسل من create_sale (000001…) — بلا ترقيم دلفي.
            inv_id, number, _t, _cogs = create_sale(
                self.con, self.customer_id, lines, paid=paid,
                payment_type="cash" if paid >= total else "credit",
                discount=self.discount.value(), cashbox_id=1,
                user_id=(self.user or {}).get("id"), allow_credit=True)
        except Exception as e:
            msg_error(self, "تعذّر اعتماد البيع", str(e))
            return
        self.last_invoice_id = inv_id
        # الباقي للزبون يظهر فوراً في رسالة النجاح — بلا تمرير للأسفل
        typed = self.paid.value()
        change = typed - total
        if change > 0:
            msg_info(self, "تم البيع",
                     f"تم ترحيل الفاتورة {number} بنجاح. "
                     f"الباقي للزبون: {fmt_money(change, self._cur())}.")
        elif paid < total:
            msg_info(self, "تم البيع",
                     f"تم ترحيل الفاتورة {number} بنجاح. "
                     f"المتبقي ديناً على العميل: {fmt_money(total - paid, self._cur())}.")
        else:
            msg_info(self, "تم البيع", f"تم ترحيل الفاتورة {number} بنجاح.")
        # لا طباعة تلقائية إطلاقاً — الفاتورة تُطبع فقط عند طلبها بزر الطباعة (F1).
        self._clear()

    def _print_invoice(self, inv_id, number):
        try:
            # حجم الفاتورة وخطها من إعدادات الفاتورة الخاصة (بلا مقاس مثبت هنا).
            html = invoice_html(self.con, inv_id, kind="sale")
            print_html(self, html)
        except Exception:
            dlg = QDialog(self)
            dlg.setWindowTitle(f"فاتورة {number}")
            dlg.resize(420, 560)
            dlg.setLayoutDirection(Qt.RightToLeft)
            lay = QVBoxLayout(dlg)
            view = QTextBrowser()
            view.setHtml(f"<html dir='rtl'><body><h2>فاتورة بيع {number}</h2></body></html>")
            lay.addWidget(view)
            btn = QPushButton("إغلاق")
            btn.clicked.connect(dlg.accept)
            lay.addWidget(btn)
            dlg.exec()

    def _reprint_last(self):
        if not self.last_invoice_id:
            msg_info(self, "الطباعات", "لا توجد فاتورة مرّحلة في هذه الجلسة بعد.")
            return
        number = self.con.execute("SELECT number FROM sales_invoices WHERE id=?", (self.last_invoice_id,)).fetchone()
        self._print_invoice(self.last_invoice_id, number["number"] if number else "")

    # ---------- المرتجعات (نقطة ترجيع) ----------
    def open_return_window(self):
        """نقطة ترجيع نافذة مستقلة: تُخفي نافذة البيع وتعود إليها عند الإغلاق.
        نافذة واحدة تُعاد استخدامها فتحافظ على آخر اختيار؛ وقائمة الفواتير
        تُحدَّث عند كل فتح."""
        win = self.window()
        ret = getattr(win, "_ret_window", None) if win is not self else None
        if ret is None:
            ret = ReturnWindow(self.con, self.user,
                               return_to=win if win is not self else None,
                               on_done=self.refresh)
            if win is not self:
                win._ret_window = ret
        ret.show_standalone()
        return ret


class ReturnPage(QWidget):
    """نموذج المرتجع — محتوى نافذة نقطة ترجيع المستقلة (بطاقة وسط الشاشة)."""

    def __init__(self, con, user=None, on_exit=None, on_done=None, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        self.on_exit, self.on_done = on_exit, on_done
        self._build_ui()
        self.refresh()

    def _cur(self):
        try:
            return get_setting(self.con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        except Exception:
            return BASE_CURRENCY

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        card = QFrame()
        card.setMaximumWidth(640)
        card.setMinimumWidth(420)
        card.setStyleSheet(
            f"QFrame {{ background: white; border: 1px solid {COLORS['royal']}; border-radius: 6px; }}")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        title = QLabel("نقطة ترجيع"); title.setObjectName("title")
        lay.addWidget(title)
        form = QFormLayout()
        form.setSpacing(10)
        self._ret_inv = QComboBox()
        self._ret_prod = QComboBox()
        self._ret_qty = QDoubleSpinBox(); self._ret_qty.setRange(0.001, 10**9); self._ret_qty.setDecimals(3)
        self._ret_qty.setValue(1)  # الافتراضي قطعة واحدة — الغالب في المرتجع
        self._ret_reason = QLineEdit()
        form.addRow("فاتورة البيع:", self._ret_inv)
        form.addRow("الصنف:", self._ret_prod)
        form.addRow("الكمية:", self._ret_qty)
        form.addRow("السبب:", self._ret_reason)
        lay.addLayout(form)
        btns = QHBoxLayout()
        btn = QPushButton("اعتماد المرتجع"); btn.setObjectName("gold")
        btn.clicked.connect(self._do_return)
        btns.addWidget(btn)
        back = QPushButton(toolbar_icon("undo", color=COLORS["navy"]), "رجوع")
        back.setObjectName("ghost")
        back.clicked.connect(self._exit)
        btns.addWidget(back)
        lay.addLayout(btns)
        row.addWidget(card)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(1)
        self._ret_inv.currentIndexChanged.connect(self._load_products)

    def _exit(self):
        if callable(getattr(self, "on_exit", None)):
            self.on_exit()

    def refresh(self):
        """تحديث قائمة فواتير البيع (آخر 50) — عند كل فتح للنافذة."""
        if self.con is None:
            return
        current = self._ret_inv.currentData()
        self._ret_inv.blockSignals(True)
        self._ret_inv.clear()
        for r in self.con.execute(
                "SELECT id, number FROM sales_invoices ORDER BY id DESC LIMIT 50").fetchall():
            self._ret_inv.addItem(r["number"], r["id"])
        if current is not None:
            idx = self._ret_inv.findData(current)
            if idx >= 0:
                self._ret_inv.setCurrentIndex(idx)
        self._ret_inv.blockSignals(False)
        self._load_products()

    def _load_products(self):
        self._ret_prod.clear()
        inv = self._ret_inv.currentData()
        if inv is None:
            return
        for r in self.con.execute(
                "SELECT product_id, name FROM sales_lines WHERE invoice_id=?", (inv,)).fetchall():
            self._ret_prod.addItem(r["name"], r["product_id"])

    def _do_return(self):
        try:
            pid = self._ret_prod.currentData()
            if not pid:
                msg_warn(self, "تنبيه", "اختر الصنف.")
                return
            _rid, number, amount = record_return(
                self.con, "sale", self._ret_inv.currentData(), pid, self._ret_qty.value(),
                reason=self._ret_reason.text(), user_id=(self.user or {}).get("id"))
        except Exception as e:
            msg_error(self, "خطأ", str(e))
            return
        msg_info(self, "تم", f"تم تسجيل المرتجع {number} بقيمة {fmt_money(amount, self._cur())}.")
        if callable(getattr(self, "on_done", None)):
            self.on_done()
        self._exit()


class ReturnWindow(QMainWindow):
    """نافذة نقطة ترجيع المستقلة — من أعلى الشاشة لأسفلها، بلا قوائم
    جانبية وبلا شريط قوائم وبلا شريط حالة؛ والرجوع يعيد النافذة السابقة."""

    def __init__(self, con, user=None, return_to=None, on_done=None, parent=None):
        super().__init__(parent)
        self._return_to = return_to
        self._app_exiting = False
        self.setWindowTitle("نقطة ترجيع — التاجر")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(1280, 800)
        self._page = ReturnPage(con, user, on_exit=self.close, on_done=on_done)
        self.setCentralWidget(self._page)

    @property
    def page(self):
        return self._page

    def show_standalone(self):
        """إظهار النافذة مملوءة الشاشة مع إخفاء النافذة السابقة مؤقتاً."""
        if self._return_to is not None:
            self._return_to.hide()
        self._page.refresh()
        self.showMaximized()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self._app_exiting:
            event.accept()
            return
        # إغلاق عادي (زر رجوع أو ×): إخفاء وإعادة النافذة السابقة — لا إتلاف.
        event.ignore()
        self.hide()
        if self._return_to is not None:
            self._return_to.show()
            self._return_to.raise_()
            self._return_to.activateWindow()

    def force_close(self):
        """إغلاق حقيقي عند خروج التطبيق كاملاً."""
        self._app_exiting = True
        self.close()


class POSWindow(QMainWindow):
    """نافذة نقطة بيع المستقلة — الشاشة كلها للبيع وخصائصه فقط، من أعلى
    الشاشة لأسفلها: بلا قائمة جانبية وبلا شريط قوائم وبلا شريط حالة.
    السلة تبقى محفوظة فيها عند الرجوع للقائمة الرئيسية وفتحها من جديد."""

    def __init__(self, con, user=None, return_to=None, parent=None):
        super().__init__(parent)
        self._return_to = return_to
        self._app_exiting = False
        self._ret_window = None
        self.setWindowTitle("نقطة بيع — التاجر")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(1280, 800)
        self._page = POSPage(con, user)
        self._page.on_exit = self.close
        self.setCentralWidget(self._page)

    @property
    def page(self):
        return self._page

    def show_standalone(self):
        """إظهار نافذة البيع مملوءة الشاشة مع إخفاء النافذة الرئيسية مؤقتاً."""
        if self._return_to is not None:
            self._return_to.hide()
        self._page.refresh()
        self.showMaximized()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self._app_exiting:
            if self._ret_window is not None:
                self._ret_window.force_close()
            event.accept()
            return
        # إغلاق عادي (زر رجوع أو ×): إخفاء وإعادة النافذة الرئيسية — لا إتلاف.
        event.ignore()
        self.hide()
        if self._return_to is not None:
            self._return_to.show()
            self._return_to.raise_()
            self._return_to.activateWindow()

    def force_close(self):
        """إغلاق حقيقي عند خروج التطبيق كاملاً."""
        self._app_exiting = True
        self.close()
