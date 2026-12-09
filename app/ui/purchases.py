# -*- coding: utf-8 -*-
"""فواتير الشراء عبر services.create_purchase: مورد، أصناف، خصم ومصاريف، نقدي/آجل/جزئي."""
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QComboBox, QDoubleSpinBox, QDialog, QDialogButtonBox)
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from ..config import BASE_CURRENCY, currency_decimals, COLORS
from ..database import get_setting
from ..services import create_purchase
from .theme import (fmt_money, fmt_amount, fmt_qty, section_label, align_numbers, fit_table,
                      chain_enter, input_number, msg_error, msg_info, msg_warn,
                      arabic_button_box)


def _payment_type_for(paid, total):
    """نوع الدفع من المدفوع وحده — بلا اختيار يدوي «طريقة الدفع»:
    كامل = نقدي، صفر = آجل، بينهما = جزئي. نفس القيم المخزنة سابقاً."""
    if paid <= 0:
        return "credit"
    if paid >= total:
        return "cash"
    return "partial"


class _QtyDialog(QDialog):
    """إدخال الكمية بالعبوة أو بالقطعة: تكتب عدد العبوات فتتحول لقطع تلقائياً
    (العبوة فيها pack_qty قطعة)؛ ويمكن كتابة القطع مباشرة أيضاً."""

    def __init__(self, name, pack_qty, current_qty, parent=None):
        super().__init__(parent)
        self.pack_qty = pack_qty or 0
        self.setWindowTitle(f"كمية {name}")
        self.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(self)
        if self.pack_qty > 1:
            lay.addWidget(QLabel(f"العبوة فيها {self.pack_qty:g} قطعة — اكتب عدد العبوات:"))
            self.packs = QDoubleSpinBox()
            self.packs.setRange(0, 10**9)
            self.packs.setDecimals(0)
            self.packs.valueChanged.connect(self._on_packs)
            lay.addWidget(self.packs)
        lay.addWidget(QLabel("الكمية بالقطعة:"))
        self.pieces = QDoubleSpinBox()
        self.pieces.setRange(0.1, 10**9)
        self.pieces.setDecimals(3)
        self.pieces.setValue(current_qty)
        if self.pack_qty > 1:
            self.pieces.valueChanged.connect(self._on_pieces)
        lay.addWidget(self.pieces)
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        arabic_button_box(btns)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)
        # Enter: العبوات → القطع → تأكيد — بلا فأرة
        fields = ([self.packs] if self.pack_qty > 1 else []) + [self.pieces]
        chain_enter(fields, final=self.accept)
        if self.pack_qty > 1:
            if current_qty % self.pack_qty == 0:
                self.packs.setValue(current_qty / self.pack_qty)
            else:
                self.packs.setValue(0)

    def _on_packs(self, v):
        self.pieces.blockSignals(True)
        self.pieces.setValue(v * self.pack_qty)
        self.pieces.blockSignals(False)

    def _on_pieces(self, v):
        if self.pack_qty > 1 and v % self.pack_qty == 0:
            self.packs.blockSignals(True)
            self.packs.setValue(v / self.pack_qty)
            self.packs.blockSignals(False)


class PurchasesPage(QWidget):
    def _cur(self):
        try:
            return get_setting(self.con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        except Exception:
            return BASE_CURRENCY

    def _apply_currency(self):
        dec = currency_decimals(self._cur())
        for sp in (self.discount, self.expenses, self.paid):
            sp.setDecimals(dec)

    def __init__(self, con, user=None, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        self.lines = {}  # product_id -> {name, price, qty}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(8)
        title = QLabel("المشتريات"); title.setObjectName("title"); lay.addWidget(title)

        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("ابحث عن صنف بالاسم أو الباركود…")
        self.search.returnPressed.connect(self._search)
        b = QPushButton("بحث"); b.clicked.connect(self._search)
        top.addWidget(self.search); top.addWidget(b); lay.addLayout(top)

        self.results = QTableWidget(0, 4)
        self.results.setHorizontalHeaderLabels(["الصنف", "الباركود", "سعر الشراء", "الكمية الحالية"])
        self.results.setMaximumHeight(220)
        self.results.cellDoubleClicked.connect(self._add_from_results)
        # Enter على الصنف المحدد يضيفه للفاتورة — مثل النقر المزدوج، بلا فأرة
        sc = QShortcut(QKeySequence("Return"), self.results)
        sc.setContext(Qt.WidgetWithChildrenShortcut)
        sc.activated.connect(self._add_selected_result)
        lay.addWidget(self.results)

        lay.addWidget(section_label("أصناف الفاتورة (انقر مرتين على الكمية أو السعر للتعديل):"))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["الصنف", "سعر الشراء", "الكمية", "الإجمالي", ""])
        self.table.setMaximumHeight(220)
        self.table.cellDoubleClicked.connect(self._edit_line)
        lay.addWidget(self.table)

        # صفان بدل صف واحد طويل: المورد، ثم الخصم والمصاريف والمدفوع —
        # حتى لا يتجاوز عرض الصف الشاشة الضيقة
        form = QVBoxLayout()
        form1 = QHBoxLayout()
        self.supplier = QComboBox()
        form1.addWidget(QLabel("المورد:")); form1.addWidget(self.supplier, 1)
        form.addLayout(form1)
        form2 = QHBoxLayout()
        self.discount = QDoubleSpinBox(); self.discount.setRange(0, 10**9); self.discount.setPrefix("خصم: ")
        self.discount.setMaximumWidth(170)
        self.discount.valueChanged.connect(self._recalc)
        self.expenses = QDoubleSpinBox(); self.expenses.setRange(0, 10**9); self.expenses.setPrefix("مصاريف: ")
        self.expenses.setMaximumWidth(170)
        self.expenses.valueChanged.connect(self._recalc)
        self.paid = QDoubleSpinBox(); self.paid.setRange(0, 10**9); self.paid.setPrefix("المدفوع: ")
        self.paid.setMaximumWidth(170)
        self.paid.valueChanged.connect(self._recalc)
        form2.addWidget(self.discount); form2.addWidget(self.expenses)
        form2.addWidget(self.paid); form2.addStretch()
        form.addLayout(form2)
        lay.addLayout(form)

        # الإجماليات: التسمية فوق الرقم لكلٍّ منهما (مثل نقطة البيع) — حتى لا
        # يتداخل «الإجمالي» الكبير مع «المتبقي» مهما طال الرقم أو كبر الخط.
        tot = QHBoxLayout()
        tot.setSpacing(24)
        total_col = QVBoxLayout(); total_col.setSpacing(0)
        total_cap = QLabel("الإجمالي"); total_cap.setObjectName("cardLabel")
        total_col.addWidget(total_cap)
        self.total_big = QLabel(fmt_money(0, self._cur())); self.total_big.setObjectName("cardValue")
        self.total_big.setWordWrap(True)
        total_col.addWidget(self.total_big)
        remain_col = QVBoxLayout(); remain_col.setSpacing(0)
        remain_cap = QLabel("المتبقي"); remain_cap.setObjectName("cardLabel")
        remain_col.addWidget(remain_cap)
        self.remain_amt = QLabel(fmt_money(0, self._cur()))
        self.remain_amt.setStyleSheet(f"font-size: 20px; font-weight: bold; color: {COLORS['navy']};")
        self.remain_amt.setWordWrap(True)
        remain_col.addWidget(self.remain_amt)
        tot.addLayout(total_col); tot.addLayout(remain_col); tot.addStretch()
        lay.addLayout(tot)

        btns = QHBoxLayout()
        b_ok = QPushButton("اعتماد فاتورة الشراء"); b_ok.setObjectName("gold"); b_ok.clicked.connect(self._confirm)
        b_cl = QPushButton("مسح"); b_cl.setObjectName("ghost"); b_cl.clicked.connect(self._clear)
        btns.addWidget(b_ok); btns.addWidget(b_cl); btns.addStretch()
        lay.addLayout(btns)

        lay.addWidget(section_label("آخر فواتير الشراء:"))
        self.hist = QTableWidget(0, 5)
        self.hist.setHorizontalHeaderLabels(["الرقم", "التاريخ", "المورد", "الإجمالي", "المتبقي"])
        self.hist.setMaximumHeight(200)
        lay.addWidget(self.hist)
        self.refresh()
        self._recalc()  # الإجمالي/المتبقي بصيغة العملة من أول فتح — لا «0.000» بلا عملة

    def set_user(self, user):
        self.user = user

    def _last_purchase_price(self, pid):
        """آخر سعر شراء فعلي للصنف من فواتير الشراء؛ وإلا سعر بطاقة الصنف."""
        row = self.con.execute(
            "SELECT pl.price FROM purchase_lines pl JOIN purchase_invoices pi ON pi.id=pl.invoice_id "
            "WHERE pl.product_id=? ORDER BY pi.id DESC, pl.id DESC LIMIT 1", (pid,)).fetchone()
        if row:
            return row["price"]
        r = self.con.execute("SELECT purchase_price FROM products WHERE id=?", (pid,)).fetchone()
        return r["purchase_price"] if r else 0

    def refresh(self):
        if self.con is None:
            return
        self.supplier.clear()
        for r in self.con.execute("SELECT id, name FROM suppliers ORDER BY name").fetchall():
            self.supplier.addItem(r["name"], r["id"])
        # ذكي: المورد الأخير يُختار تلقائياً — غالباً نفس مورد المرة الماضية
        last_sup = self.con.execute(
            "SELECT supplier_id FROM purchase_invoices ORDER BY id DESC LIMIT 1").fetchone()
        if last_sup and last_sup["supplier_id"]:
            idx = self.supplier.findData(last_sup["supplier_id"])
            if idx >= 0:
                self.supplier.setCurrentIndex(idx)
        self._search()
        rows = self.con.execute(
            "SELECT i.number, i.date, COALESCE(s.name,'—') sup, i.total, i.remaining FROM purchase_invoices i "
            "LEFT JOIN suppliers s ON s.id=i.supplier_id ORDER BY i.id DESC LIMIT 15").fetchall()
        self.hist.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, v in enumerate([r["number"], r["date"], r["sup"], fmt_money(r["total"], self._cur()), fmt_money(r["remaining"], self._cur())]):
                self.hist.setItem(i, j, QTableWidgetItem(str(v)))
        align_numbers(self.results, (2, 3))
        align_numbers(self.table, (1, 2, 3))
        align_numbers(self.hist, (3, 4))
        fit_table(self.results, 0)
        fit_table(self.table, 0)
        fit_table(self.hist, 2)

    def _search(self):
        q = self.search.text().strip()
        rows = self.con.execute(
            "SELECT id, name, barcode, purchase_price, qty FROM products WHERE active=1 AND (name LIKE ? OR barcode LIKE ?) LIMIT 50",
            (f"%{q}%", f"%{q}%")).fetchall()
        self.results.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.results.setItem(i, 0, QTableWidgetItem(r["name"]))
            self.results.setItem(i, 1, QTableWidgetItem(r["barcode"] or ""))
            self.results.setItem(i, 2, QTableWidgetItem(fmt_amount(self._last_purchase_price(r["id"]), self._cur())))
            self.results.setItem(i, 3, QTableWidgetItem(fmt_qty(r["qty"])))
            self.results.item(i, 0).setData(Qt.UserRole, r["id"])

    def _add_selected_result(self):
        row = self.results.currentRow()
        if row >= 0:
            self._add_from_results(row, 0)

    def _add_from_results(self, row, _col):
        pid = self.results.item(row, 0).data(Qt.UserRole)
        r = self.con.execute("SELECT id, name, purchase_price FROM products WHERE id=?", (pid,)).fetchone()
        if r:
            if pid in self.lines:
                self.lines[pid]["qty"] += 1
            else:
                # ذكي: سعر الشراء يُملأ تلقائياً من آخر فاتورة شراء للصنف
                self.lines[pid] = {"name": r["name"], "price": self._last_purchase_price(pid), "qty": 1}
            self._render()

    def _render(self):
        self.table.setRowCount(len(self.lines))
        for i, (pid, it) in enumerate(self.lines.items()):
            self.table.setItem(i, 0, QTableWidgetItem(it["name"]))
            self.table.setItem(i, 1, QTableWidgetItem(fmt_amount(it['price'], self._cur())))
            self.table.setItem(i, 2, QTableWidgetItem(fmt_qty(it["qty"])))
            self.table.setItem(i, 3, QTableWidgetItem(fmt_amount(it['price']*it['qty'], self._cur())))
            btn = QPushButton("حذف"); btn.clicked.connect(lambda _c, p=pid: (self.lines.pop(p, None), self._render()))
            self.table.setCellWidget(i, 4, btn)
        self._recalc()

    def _edit_line(self, row, col):
        pid = list(self.lines.keys())[row]
        it = self.lines[pid]
        if col == 2:
            pq = self.con.execute("SELECT pack_qty FROM products WHERE id=?", (pid,)).fetchone()
            pack_qty = pq["pack_qty"] if pq else 0
            dlg = _QtyDialog(it["name"], pack_qty, it["qty"], self)
            if dlg.exec() == QDialog.Accepted:
                it["qty"] = dlg.pieces.value()
        elif col == 1:
            v, ok = input_number(self, "تعديل السعر", f"سعر شراء {it['name']}:", it["price"], 0, 10**9, 3)
            if ok: it["price"] = v
        self._render()

    def _totals(self):
        subtotal = sum(it["price"] * it["qty"] for it in self.lines.values())
        return max(0.0, subtotal - self.discount.value() + self.expenses.value())

    def _recalc(self):
        total = self._totals()
        self.total_big.setText(fmt_money(total, self._cur()))
        self.remain_amt.setText(fmt_money(total - min(self.paid.value(), total), self._cur()))

    def _clear(self):
        self.lines.clear(); self.discount.setValue(0); self.expenses.setValue(0); self.paid.setValue(0); self._render()

    def _confirm(self):
        if not self.lines:
            msg_warn(self, "فاتورة فارغة", "أضف أصنافاً إلى الفاتورة أولاً.")
            return
        if self.supplier.count() == 0:
            msg_warn(self, "لا يوجد مورد", "أضف مورداً أولاً من صفحة العملاء والموردين.")
            return
        total = self._totals()
        paid = min(self.paid.value(), total)
        # نوع الدفع يُستنتج من المدفوع وحده — بلا اختيار «طريقة الدفع»:
        # كامل = نقدي، صفر = آجل، بينهما = جزئي.
        payment_type = _payment_type_for(paid, total)
        lines = [(pid, it["qty"], it["price"]) for pid, it in self.lines.items()]
        try:
            inv_id, number, _t = create_purchase(self.con, self.supplier.currentData(), lines, paid=paid,
                                                 payment_type=payment_type, discount=self.discount.value(),
                                                 expenses=self.expenses.value(), cashbox_id=1,
                                                 user_id=(self.user or {}).get("id"))
        except Exception as e:
            msg_error(self, "تعذّر اعتماد الشراء", str(e))
            return
        msg_info(self, "تم الشراء", f"تم اعتماد فاتورة الشراء {number} بنجاح.")
        self._clear(); self.refresh()
