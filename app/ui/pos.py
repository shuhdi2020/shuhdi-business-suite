# -*- coding: utf-8 -*-
"""شاشة نقاط البيع POS: بحث، سلة، خصم بصلاحية، نقدي/آجل/جزئي، اعتماد عبر services.create_sale، طباعة."""
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QComboBox, QDoubleSpinBox, QMessageBox,
                               QTextBrowser, QDialog, QInputDialog)
from PySide6.QtCore import Qt
from ..services import create_sale
from ..database import get_setting
from .theme import has_perm, fmt_money


def _invoice_html(con, inv_id, number, total):
    store = get_setting(con, "store_name", "")
    footer = get_setting(con, "receipt_footer", "")
    rows = con.execute("SELECT name, qty, price, total FROM sales_lines WHERE invoice_id=?", (inv_id,)).fetchall()
    body = "".join(f"<tr><td>{r['name']}</td><td>{r['qty']}</td><td>{r['price']}</td><td>{r['total']}</td></tr>" for r in rows)
    return (f"<html dir='rtl'><body><h2>{store}</h2><p>فاتورة بيع {number}</p>"
            f"<table border='1' width='100%'><tr><th>الصنف</th><th>الكمية</th><th>السعر</th><th>الإجمالي</th></tr>{body}</table>"
            f"<h3>الإجمالي: {total}</h3><p>{footer}</p></body></html>")


class POSPage(QWidget):
    def __init__(self, con, user=None, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        self.cart = {}  # product_id -> {"name":, "price":, "qty":, "stock":}
        lay = QVBoxLayout(self)
        title = QLabel("نقاط البيع"); title.setObjectName("title"); lay.addWidget(title)

        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("ابحث بالاسم أو الباركود ثم اضغط Enter…")
        self.search.returnPressed.connect(self._search_add)
        btn_search = QPushButton("بحث / إضافة"); btn_search.clicked.connect(self._search_add)
        top.addWidget(self.search); top.addWidget(btn_search)
        lay.addLayout(top)

        self.results = QTableWidget(0, 4)
        self.results.setHorizontalHeaderLabels(["الصنف", "الباركود", "السعر", "المتاح"])
        self.results.cellDoubleClicked.connect(self._add_from_results)
        lay.addWidget(QLabel("نتائج البحث (انقر مرتين للإضافة):"))
        lay.addWidget(self.results)

        lay.addWidget(QLabel("السلة:"))
        self.cart_table = QTableWidget(0, 5)
        self.cart_table.setHorizontalHeaderLabels(["الصنف", "السعر", "الكمية", "الإجمالي", ""])
        self.cart_table.cellDoubleClicked.connect(self._edit_qty)
        lay.addWidget(self.cart_table)

        form = QHBoxLayout()
        self.customer = QComboBox(); self.customer.addItem("عميل نقدي", None)
        self.discount = QDoubleSpinBox(); self.discount.setRange(0, 10**9); self.discount.setPrefix("خصم: ")
        self.discount.valueChanged.connect(self._recalc)
        self.pay_type = QComboBox(); self.pay_type.addItems(["cash", "credit", "partial"])
        self.pay_type.setItemText(0, "نقدي"); self.pay_type.setItemText(1, "آجل"); self.pay_type.setItemText(2, "جزئي")
        self.pay_type.currentTextChanged.connect(self._on_pay_type)
        self.method = QComboBox(); self.method.addItems(["نقدي", "تحويل بنكي", "بطاقة"])
        self.paid = QDoubleSpinBox(); self.paid.setRange(0, 10**9); self.paid.setPrefix("المدفوع: ")
        self.paid.valueChanged.connect(self._recalc)
        form.addWidget(QLabel("العميل:")); form.addWidget(self.customer)
        form.addWidget(self.discount); form.addWidget(self.pay_type)
        form.addWidget(self.method); form.addWidget(self.paid)
        lay.addLayout(form)

        tot = QHBoxLayout()
        self.total_label = QLabel("الإجمالي: 0.00"); self.total_label.setObjectName("cardValue")
        self.remain_label = QLabel("المتبقي: 0.00")
        tot.addWidget(self.total_label); tot.addWidget(self.remain_label); tot.addStretch()
        lay.addLayout(tot)

        btns = QHBoxLayout()
        b_confirm = QPushButton("اعتماد البيع وطباعة الفاتورة"); b_confirm.setObjectName("gold")
        b_confirm.clicked.connect(self._confirm)
        b_clear = QPushButton("مسح السلة"); b_clear.setObjectName("ghost"); b_clear.clicked.connect(self._clear)
        btns.addWidget(b_confirm); btns.addWidget(b_clear); btns.addStretch()
        lay.addLayout(btns)
        self.refresh()

    def set_user(self, user):
        self.user = user

    def refresh(self):
        if self.con is None:
            return
        self.customer.clear(); self.customer.addItem("عميل نقدي", None)
        for r in self.con.execute("SELECT id, name FROM customers ORDER BY name").fetchall():
            self.customer.addItem(r["name"], r["id"])
        self._load_results("")

    def _load_results(self, q):
        rows = self.con.execute(
            "SELECT id, name, barcode, sale_price, qty FROM products WHERE active=1 AND (name LIKE ? OR barcode LIKE ?) LIMIT 50",
            (f"%{q}%", f"%{q}%")).fetchall()
        self.results.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.results.setItem(i, 0, QTableWidgetItem(r["name"]))
            self.results.setItem(i, 1, QTableWidgetItem(r["barcode"] or ""))
            self.results.setItem(i, 2, QTableWidgetItem(f"{r['sale_price']:.2f}"))
            self.results.setItem(i, 3, QTableWidgetItem(str(r["qty"])))
            self.results.item(i, 0).setData(Qt.UserRole, r["id"])

    def _search_add(self):
        q = self.search.text().strip()
        if not q:
            return
        # باركود مطابق تماماً يضاف مباشرة
        row = self.con.execute("SELECT id, name, sale_price, qty FROM products WHERE active=1 AND barcode=?", (q,)).fetchone()
        if row:
            self._add_to_cart(dict(row)); self.search.clear(); return
        self._load_results(q)
        if self.results.rowCount() == 1:
            pid = self.results.item(0, 0).data(Qt.UserRole)
            r = self.con.execute("SELECT id, name, sale_price, qty FROM products WHERE id=?", (pid,)).fetchone()
            self._add_to_cart(dict(r))

    def _add_from_results(self, row, _col):
        pid = self.results.item(row, 0).data(Qt.UserRole)
        r = self.con.execute("SELECT id, name, sale_price, qty FROM products WHERE id=?", (pid,)).fetchone()
        if r:
            self._add_to_cart(dict(r))

    def _add_to_cart(self, p):
        if p["qty"] <= 0:
            QMessageBox.warning(self, "غير متاح", f"الصنف {p['name']} غير متوفر في المخزون.")
            return
        item = self.cart.get(p["id"])
        if item:
            if item["qty"] + 1 > p["qty"]:
                QMessageBox.warning(self, "كمية غير كافية", f"الكمية المتاحة من {p['name']} هي {p['qty']}.")
                return
            item["qty"] += 1
        else:
            self.cart[p["id"]] = {"name": p["name"], "price": p["sale_price"], "qty": 1, "stock": p["qty"]}
        self._render_cart()

    def _render_cart(self):
        self.cart_table.setRowCount(len(self.cart))
        for i, (pid, it) in enumerate(self.cart.items()):
            self.cart_table.setItem(i, 0, QTableWidgetItem(it["name"]))
            self.cart_table.setItem(i, 1, QTableWidgetItem(f"{it['price']:.2f}"))
            self.cart_table.setItem(i, 2, QTableWidgetItem(str(it["qty"])))
            self.cart_table.setItem(i, 3, QTableWidgetItem(f"{it['price']*it['qty']:.2f}"))
            btn = QPushButton("حذف"); btn.clicked.connect(lambda _c, p=pid: self._remove(p))
            self.cart_table.setCellWidget(i, 4, btn)
        self._recalc()

    def _remove(self, pid):
        self.cart.pop(pid, None); self._render_cart()

    def _edit_qty(self, row, col):
        if col != 2:
            return
        pid = list(self.cart.keys())[row]
        it = self.cart[pid]
        qty, ok = QInputDialog.getDouble(self, "تعديل الكمية", f"كمية {it['name']}:", it["qty"], 0.1, it["stock"], 2)
        if ok:
            it["qty"] = qty; self._render_cart()

    def _totals(self):
        subtotal = sum(it["price"] * it["qty"] for it in self.cart.values())
        total = max(0.0, subtotal - self.discount.value())
        return subtotal, total

    def _on_pay_type(self):
        t = self.pay_type.currentData() if self.pay_type.currentData() else self.pay_type.currentText()
        # القيم المعروضة عربية في بعض الحالات؛ نعتمد النص
        txt = self.pay_type.currentText()
        if txt == "نقدي":
            self.paid.setValue(self._totals()[1])
        elif txt == "آجل":
            self.paid.setValue(0)
        self._recalc()

    def _recalc(self):
        _sub, total = self._totals()
        paid = self.paid.value()
        if paid > total:
            paid = total
        self.total_label.setText(f"الإجمالي: {fmt_money(total)}")
        self.remain_label.setText(f"المتبقي: {fmt_money(total - paid)}")

    def _clear(self):
        self.cart.clear(); self.discount.setValue(0); self.paid.setValue(0); self._render_cart()

    def _confirm(self):
        if not self.cart:
            QMessageBox.warning(self, "سلة فارغة", "أضف أصنافاً إلى السلة أولاً.")
            return
        if self.discount.value() > 0 and not has_perm(self.user, "sales.discount"):
            QMessageBox.warning(self, "لا توجد صلاحية", "ليس لديك صلاحية منح خصم. أزل الخصم أو اطلب من المدير.")
            return
        _sub, total = self._totals()
        paid = min(self.paid.value(), total)
        txt = self.pay_type.currentText()
        payment_type = "cash" if txt == "نقدي" else ("credit" if txt == "آجل" else "partial")
        if payment_type == "cash":
            paid = total
        elif payment_type == "credit":
            paid = 0
        allow_credit = has_perm(self.user, "sales.credit") or has_perm(self.user, "sales.*") or (self.user or {}).get("role") == "admin"
        if paid < total and not allow_credit:
            QMessageBox.warning(self, "بيع آجل غير مسموح", "ليس لديك صلاحية البيع الآجل أو الجزئي.")
            return
        lines = [(pid, it["qty"], it["price"]) for pid, it in self.cart.items()]
        try:
            inv_id, number, _t = create_sale(self.con, self.customer.currentData(), lines, paid=paid,
                                             payment_type=payment_type, discount=self.discount.value(),
                                             cashbox_id=1, user_id=(self.user or {}).get("id"),
                                             allow_credit=True)
        except Exception as e:
            QMessageBox.critical(self, "تعذّر اعتماد البيع", str(e))
            return
        QMessageBox.information(self, "تم البيع", f"تم اعتماد الفاتورة {number} بنجاح.")
        self._print_invoice(inv_id, number, total)
        self._clear()
        self.refresh()

    def _print_invoice(self, inv_id, number, total):
        html = None
        try:
            from .printing import invoice_html
            html = invoice_html(self.con, inv_id, kind="sale", size="thermal")
        except Exception:
            html = _invoice_html(self.con, inv_id, number, total)
        # الطباعة الحقيقية عبر printing.py؛ وإن لم تتوفر، معاينة HTML بسيطة
        try:
            from .printing import print_html as _ph
            _ph(self, html)
            return
        except Exception:
            pass
        dlg = QDialog(self); dlg.setWindowTitle(f"فاتورة {number}"); dlg.resize(420, 560)
        dlg.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(dlg)
        view = QTextBrowser(); view.setHtml(html); lay.addWidget(view)
        btn = QPushButton("إغلاق"); btn.clicked.connect(dlg.accept); lay.addWidget(btn)
        dlg.exec()
