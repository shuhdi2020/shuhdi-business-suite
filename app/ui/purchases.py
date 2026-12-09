# -*- coding: utf-8 -*-
"""فواتير الشراء عبر services.create_purchase: مورد، أصناف، خصم ومصاريف، نقدي/آجل/جزئي."""
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QComboBox, QDoubleSpinBox, QMessageBox,
                               QInputDialog)
from PySide6.QtCore import Qt
from ..config import BASE_CURRENCY, currency_decimals
from ..database import get_setting
from ..services import create_purchase
from .theme import fmt_money, fmt_amount, section_label, align_numbers, fit_table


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
        lay.addWidget(self.results)

        lay.addWidget(section_label("أصناف الفاتورة (انقر مرتين على الكمية أو السعر للتعديل):"))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["الصنف", "سعر الشراء", "الكمية", "الإجمالي", ""])
        self.table.setMaximumHeight(220)
        self.table.cellDoubleClicked.connect(self._edit_line)
        lay.addWidget(self.table)

        form = QHBoxLayout()
        self.supplier = QComboBox()
        self.discount = QDoubleSpinBox(); self.discount.setRange(0, 10**9); self.discount.setPrefix("خصم: ")
        self.discount.valueChanged.connect(self._recalc)
        self.expenses = QDoubleSpinBox(); self.expenses.setRange(0, 10**9); self.expenses.setPrefix("مصاريف: ")
        self.expenses.valueChanged.connect(self._recalc)
        self.pay_type = QComboBox(); self.pay_type.addItems(["نقدي", "آجل", "جزئي"])
        self.pay_type.currentTextChanged.connect(self._on_pay_type)
        self.paid = QDoubleSpinBox(); self.paid.setRange(0, 10**9); self.paid.setPrefix("المدفوع: ")
        self.paid.valueChanged.connect(self._recalc)
        form.addWidget(QLabel("المورد:")); form.addWidget(self.supplier)
        form.addWidget(self.discount); form.addWidget(self.expenses)
        form.addWidget(self.pay_type); form.addWidget(self.paid)
        lay.addLayout(form)

        tot = QHBoxLayout()
        self.total_label = QLabel("الإجمالي: 0.00"); self.total_label.setObjectName("cardValue")
        self.remain_label = QLabel("المتبقي: 0.000")
        tot.addWidget(self.total_label); tot.addWidget(self.remain_label); tot.addStretch()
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

    def set_user(self, user):
        self.user = user

    def refresh(self):
        if self.con is None:
            return
        self.supplier.clear()
        for r in self.con.execute("SELECT id, name FROM suppliers ORDER BY name").fetchall():
            self.supplier.addItem(r["name"], r["id"])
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
            self.results.setItem(i, 2, QTableWidgetItem(fmt_amount(r['purchase_price'], self._cur())))
            self.results.setItem(i, 3, QTableWidgetItem(str(r["qty"])))
            self.results.item(i, 0).setData(Qt.UserRole, r["id"])

    def _add_from_results(self, row, _col):
        pid = self.results.item(row, 0).data(Qt.UserRole)
        r = self.con.execute("SELECT id, name, purchase_price FROM products WHERE id=?", (pid,)).fetchone()
        if r:
            if pid in self.lines:
                self.lines[pid]["qty"] += 1
            else:
                self.lines[pid] = {"name": r["name"], "price": r["purchase_price"], "qty": 1}
            self._render()

    def _render(self):
        self.table.setRowCount(len(self.lines))
        for i, (pid, it) in enumerate(self.lines.items()):
            self.table.setItem(i, 0, QTableWidgetItem(it["name"]))
            self.table.setItem(i, 1, QTableWidgetItem(fmt_amount(it['price'], self._cur())))
            self.table.setItem(i, 2, QTableWidgetItem(str(it["qty"])))
            self.table.setItem(i, 3, QTableWidgetItem(fmt_amount(it['price']*it['qty'], self._cur())))
            btn = QPushButton("حذف"); btn.clicked.connect(lambda _c, p=pid: (self.lines.pop(p, None), self._render()))
            self.table.setCellWidget(i, 4, btn)
        self._recalc()

    def _edit_line(self, row, col):
        pid = list(self.lines.keys())[row]
        it = self.lines[pid]
        if col == 2:
            v, ok = QInputDialog.getDouble(self, "تعديل الكمية", f"كمية {it['name']}:", it["qty"], 0.1, 10**9, 3)
            if ok: it["qty"] = v
        elif col == 1:
            v, ok = QInputDialog.getDouble(self, "تعديل السعر", f"سعر شراء {it['name']}:", it["price"], 0, 10**9, 3)
            if ok: it["price"] = v
        self._render()

    def _totals(self):
        subtotal = sum(it["price"] * it["qty"] for it in self.lines.values())
        return max(0.0, subtotal - self.discount.value() + self.expenses.value())

    def _on_pay_type(self, txt):
        if txt == "نقدي":
            self.paid.setValue(self._totals())
        elif txt == "آجل":
            self.paid.setValue(0)
        self._recalc()

    def _recalc(self):
        total = self._totals()
        self.total_label.setText(f"الإجمالي: {fmt_money(total, self._cur())}")
        self.remain_label.setText(f"المتبقي: {fmt_money(total - min(self.paid.value(), total), self._cur())}")

    def _clear(self):
        self.lines.clear(); self.discount.setValue(0); self.expenses.setValue(0); self.paid.setValue(0); self._render()

    def _confirm(self):
        if not self.lines:
            QMessageBox.warning(self, "فاتورة فارغة", "أضف أصنافاً إلى الفاتورة أولاً.")
            return
        if self.supplier.count() == 0:
            QMessageBox.warning(self, "لا يوجد مورد", "أضف مورداً أولاً من صفحة العملاء والموردين.")
            return
        total = self._totals()
        paid = min(self.paid.value(), total)
        txt = self.pay_type.currentText()
        payment_type = "cash" if txt == "نقدي" else ("credit" if txt == "آجل" else "partial")
        if payment_type == "cash": paid = total
        elif payment_type == "credit": paid = 0
        lines = [(pid, it["qty"], it["price"]) for pid, it in self.lines.items()]
        try:
            inv_id, number, _t = create_purchase(self.con, self.supplier.currentData(), lines, paid=paid,
                                                 payment_type=payment_type, discount=self.discount.value(),
                                                 expenses=self.expenses.value(), cashbox_id=1,
                                                 user_id=(self.user or {}).get("id"))
        except Exception as e:
            QMessageBox.critical(self, "تعذّر اعتماد الشراء", str(e))
            return
        QMessageBox.information(self, "تم الشراء", f"تم اعتماد فاتورة الشراء {number} بنجاح.")
        self._clear(); self.refresh()
