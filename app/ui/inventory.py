# -*- coding: utf-8 -*-
"""المخزون: أصناف (إضافة عبر services.create_product)، تصنيفات، باركود، أسعار، حد إعادة الطلب، حركة الصنف."""
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QComboBox, QDoubleSpinBox, QMessageBox,
                               QDialog, QFormLayout, QTabWidget)
from PySide6.QtCore import Qt
from ..services import create_product
from ..config import BASE_CURRENCY, currency_decimals
from ..database import get_setting
from .theme import fmt_money, fmt_amount, section_label, align_numbers, fit_table


class ProductDialog(QDialog):
    def __init__(self, con, product=None, parent=None):
        super().__init__(parent)
        self.con, self.product = con, product
        self.setWindowTitle("تعديل صنف" if product else "إضافة صنف")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(product["name"] if product else "")
        self.barcode = QLineEdit(product["barcode"] or "" if product else "")
        self.category = QComboBox(); self.category.addItem("بدون تصنيف", None)
        for r in con.execute("SELECT id, name FROM categories ORDER BY name").fetchall():
            self.category.addItem(r["name"], r["id"])
        if product and product["category_id"]:
            idx = self.category.findData(product["category_id"])
            if idx >= 0: self.category.setCurrentIndex(idx)
        self.unit = QLineEdit(product["unit"] if product else "قطعة")
        dec = currency_decimals(get_setting(con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY)
        self.buy = QDoubleSpinBox(); self.buy.setRange(0, 10**9); self.buy.setDecimals(dec); self.buy.setValue(product["purchase_price"] if product else 0)
        self.sell = QDoubleSpinBox(); self.sell.setRange(0, 10**9); self.sell.setDecimals(dec); self.sell.setValue(product["sale_price"] if product else 0)
        self.qty = QDoubleSpinBox(); self.qty.setRange(0, 10**9); self.qty.setValue(product["qty"] if product else 0)
        self.reorder = QDoubleSpinBox(); self.reorder.setRange(0, 10**9); self.reorder.setValue(product["reorder_level"] if product else 0)
        form.addRow("اسم الصنف:", self.name)
        form.addRow("الباركود:", self.barcode)
        form.addRow("التصنيف:", self.category)
        form.addRow("الوحدة:", self.unit)
        form.addRow("سعر الشراء:", self.buy)
        form.addRow("سعر البيع:", self.sell)
        form.addRow("الكمية الحالية:", self.qty)
        form.addRow("حد إعادة الطلب:", self.reorder)
        lay.addLayout(form)
        btn = QPushButton("حفظ"); btn.setObjectName("gold"); btn.clicked.connect(self._save)
        lay.addWidget(btn)

    def _save(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, "خطأ", "أدخل اسم الصنف.")
            return
        try:
            if self.product:
                # تحديث مباشر لحقول التعريف فقط (الكمية لا تتغير هنا إلا عند الإنشاء؛
                # حركة المخزون تتم عبر فواتير البيع/الشراء والجرد فقط).
                self.con.execute(
                    "UPDATE products SET name=?, barcode=?, category_id=?, unit=?, purchase_price=?, sale_price=?, reorder_level=? WHERE id=?",
                    (self.name.text().strip(), self.barcode.text().strip() or None, self.category.currentData(),
                     self.unit.text().strip() or "قطعة", self.buy.value(), self.sell.value(),
                     self.reorder.value(), self.product["id"]))
                self.con.commit()
            else:
                create_product(self.con, self.name.text().strip(),
                               barcode=self.barcode.text().strip() or None,
                               category_id=self.category.currentData(),
                               unit=self.unit.text().strip() or "قطعة",
                               purchase_price=self.buy.value(), sale_price=self.sell.value(),
                               qty=self.qty.value(), reorder_level=self.reorder.value())
        except Exception as e:
            QMessageBox.critical(self, "تعذّر الحفظ", str(e))
            return
        self.accept()


class InventoryPage(QWidget):
    def _cur(self):
        """العملة الأساسية الحالية من الإعدادات (افتراضياً SDG)."""
        try:
            return get_setting(self.con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        except Exception:
            return BASE_CURRENCY

    def __init__(self, con, user=None, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(8)
        title = QLabel("المخزون"); title.setObjectName("title"); lay.addWidget(title)

        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("ابحث بالاسم أو الباركود…")
        self.search.textChanged.connect(self.refresh)
        self.cat_filter = QComboBox(); self.cat_filter.addItem("كل التصنيفات", None)
        self.cat_filter.currentIndexChanged.connect(self.refresh)
        b_add = QPushButton("إضافة صنف"); b_add.setObjectName("gold"); b_add.clicked.connect(self._add)
        b_edit = QPushButton("تعديل المحدد"); b_edit.clicked.connect(self._edit)
        b_cat = QPushButton("إضافة تصنيف"); b_cat.setObjectName("ghost"); b_cat.clicked.connect(self._add_category)
        top.addWidget(self.search); top.addWidget(self.cat_filter); top.addWidget(b_add); top.addWidget(b_edit); top.addWidget(b_cat)
        lay.addLayout(top)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["الصنف", "الباركود", "التصنيف", "سعر الشراء", "سعر البيع", "الكمية", "حد إعادة الطلب"])
        self.table.setMaximumHeight(380)
        fit_table(self.table, 0)
        self.table.itemSelectionChanged.connect(self._show_movements)
        lay.addWidget(self.table)

        lay.addWidget(section_label("حركة الصنف المحدد:"))
        self.mov = QTableWidget(0, 5)
        self.mov.setHorizontalHeaderLabels(["التاريخ", "نوع الحركة", "التغير", "التكلفة", "المرجع"])
        self.mov.setMaximumHeight(220)
        fit_table(self.mov, 4)
        lay.addWidget(self.mov)
        self.refresh()

    def set_user(self, user):
        self.user = user

    def refresh(self):
        if self.con is None:
            return
        cur_cat = self.cat_filter.currentData()
        self.cat_filter.blockSignals(True)
        self.cat_filter.clear(); self.cat_filter.addItem("كل التصنيفات", None)
        for r in self.con.execute("SELECT id, name FROM categories ORDER BY name").fetchall():
            self.cat_filter.addItem(r["name"], r["id"])
        if cur_cat is not None:
            idx = self.cat_filter.findData(cur_cat)
            if idx >= 0: self.cat_filter.setCurrentIndex(idx)
        self.cat_filter.blockSignals(False)
        q = self.search.text().strip()
        sql = ("SELECT p.*, COALESCE(c.name,'') cat FROM products p LEFT JOIN categories c ON c.id=p.category_id "
               "WHERE p.active=1 AND (p.name LIKE ? OR p.barcode LIKE ?)")
        params = [f"%{q}%", f"%{q}%"]
        if self.cat_filter.currentData() is not None:
            sql += " AND p.category_id=?"; params.append(self.cat_filter.currentData())
        rows = self.con.execute(sql, params).fetchall()
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r["name"], r["barcode"] or "", r["cat"], fmt_money(r["purchase_price"], self._cur()),
                    fmt_money(r["sale_price"], self._cur()), str(r["qty"]), str(r["reorder_level"])]
            for j, v in enumerate(vals):
                self.table.setItem(i, j, QTableWidgetItem(str(v)))
            self.table.item(i, 0).setData(Qt.UserRole, r["id"])
        align_numbers(self.table, (3, 4, 5, 6))
        align_numbers(self.mov, (2, 3))
        fit_table(self.table, 0)
        fit_table(self.mov, 4)

    def _selected_id(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        return self.table.item(row, 0).data(Qt.UserRole)

    def _add(self):
        if ProductDialog(self.con, None, self).exec() == QDialog.Accepted:
            self.refresh()

    def _edit(self):
        pid = self._selected_id()
        if not pid:
            QMessageBox.warning(self, "تنبيه", "اختر صنفاً من الجدول أولاً.")
            return
        row = self.con.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if ProductDialog(self.con, dict(row), self).exec() == QDialog.Accepted:
            self.refresh()

    def _add_category(self):
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "إضافة تصنيف", "اسم التصنيف:")
        if ok and name.strip():
            try:
                self.con.execute("INSERT INTO categories(name) VALUES(?)", (name.strip(),))
                self.con.commit(); self.refresh()
            except Exception as e:
                QMessageBox.critical(self, "خطأ", str(e))

    def _show_movements(self):
        pid = self._selected_id()
        if not pid:
            self.mov.setRowCount(0); return
        rows = self.con.execute(
            "SELECT created_at, ref_type, qty_change, cost, ref_id FROM stock_movements WHERE product_id=? ORDER BY id DESC LIMIT 50",
            (pid,)).fetchall()
        self.mov.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, v in enumerate([r["created_at"], r["ref_type"] or "", str(r["qty_change"]), fmt_money(r["cost"], self._cur()), str(r["ref_id"] or "")]):
                self.mov.setItem(i, j, QTableWidgetItem(str(v)))
        align_numbers(self.mov, (2, 3))
        fit_table(self.mov, 4)
