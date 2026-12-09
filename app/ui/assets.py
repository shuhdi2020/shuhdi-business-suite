# -*- coding: utf-8 -*-
"""بطاقة الأصل — الأصول الثابتة (من قائمة «الأصول» في دلفي):
إضافة/تعديل/حذف أصل مع قيمته الشرائية والحالية وموقعه."""
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QDialog, QFormLayout,
                               QDoubleSpinBox, QDateEdit)
from PySide6.QtCore import Qt, QDate
from ..services import create_asset
from ..config import BASE_CURRENCY, currency_decimals
from ..database import get_setting
from .theme import fmt_money, align_numbers, fit_table, msg_error, msg_warn, msg_confirm, chain_enter
class AssetDialog(QDialog):
    def __init__(self, con, asset=None, parent=None):
        super().__init__(parent)
        self.con, self.asset = con, asset
        self.setWindowTitle("تعديل أصل" if asset else "إضافة أصل")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(asset["name"] if asset else "")
        self.code = QLineEdit(asset["code"] or "" if asset else "")
        self.category = QLineEdit(asset["category"] or "" if asset else "")
        self.date = QDateEdit()
        self.date.setDisplayFormat("yyyy-MM-dd")
        if asset and asset["purchase_date"]:
            self.date.setDate(QDate.fromString(asset["purchase_date"], "yyyy-MM-dd"))
        else:
            self.date.setDate(QDate.currentDate())
        self.buy = QDoubleSpinBox(); self.buy.setRange(0, 10**12); self.buy.setDecimals(currency_decimals(get_setting(con, 'base_currency', BASE_CURRENCY) or BASE_CURRENCY))
        self.buy.setValue(asset["purchase_value"] if asset else 0)
        self.current = QDoubleSpinBox(); self.current.setRange(0, 10**12); self.current.setDecimals(currency_decimals(get_setting(con, 'base_currency', BASE_CURRENCY) or BASE_CURRENCY))
        self.current.setValue(asset["current_value"] if asset else 0)
        self.location = QLineEdit(asset["location"] or "" if asset else "")
        self.note = QLineEdit(asset["note"] or "" if asset else "")
        form.addRow("اسم الأصل:", self.name)
        form.addRow("الكود:", self.code)
        form.addRow("التصنيف:", self.category)
        form.addRow("تاريخ الشراء:", self.date)
        form.addRow("قيمة الشراء:", self.buy)
        form.addRow("القيمة الحالية:", self.current)
        form.addRow("الموقع:", self.location)
        form.addRow("ملاحظة:", self.note)
        lay.addLayout(form)
        btn = QPushButton("حفظ"); btn.setObjectName("gold"); btn.clicked.connect(self._save)
        lay.addWidget(btn)
        # Enter: الاسم → الكود → التصنيف → التاريخ → الشراء → الحالية → الموقع → الملاحظة → حفظ
        chain_enter([self.name, self.code, self.category, self.date, self.buy,
                     self.current, self.location, self.note], final=self._save)
    def _save(self):
        if not self.name.text().strip():
            msg_warn(self, "خطأ", "أدخل اسم الأصل.")
            return
        try:
            if self.asset:
                self.con.execute(
                    "UPDATE assets SET name=?, code=?, category=?, purchase_date=?, purchase_value=?, current_value=?, location=?, note=? WHERE id=?",
                    (self.name.text().strip(), self.code.text().strip(), self.category.text().strip(),
                     self.date.date().toString("yyyy-MM-dd"), self.buy.value(), self.current.value(),
                     self.location.text().strip(), self.note.text().strip(), self.asset["id"]))
                self.con.commit()
            else:
                create_asset(self.con, self.name.text().strip(), code=self.code.text().strip(),
                             category=self.category.text().strip(),
                             purchase_date=self.date.date().toString("yyyy-MM-dd"),
                             purchase_value=self.buy.value(), current_value=self.current.value(),
                             location=self.location.text().strip(), note=self.note.text().strip())
        except Exception as e:
            msg_error(self, "تعذّر الحفظ", str(e))
            return
        self.accept()
class AssetsPage(QWidget):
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
        title = QLabel("الأصول"); title.setObjectName("title"); lay.addWidget(title)
        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("ابحث عن أصل…")
        self.search.textChanged.connect(self.refresh)
        b_add = QPushButton("إضافة أصل"); b_add.setObjectName("gold"); b_add.clicked.connect(self._add)
        b_edit = QPushButton("تعديل"); b_edit.clicked.connect(self._edit)
        b_del = QPushButton("حذف"); b_del.setObjectName("danger"); b_del.clicked.connect(self._delete)
        top.addWidget(self.search); top.addWidget(b_add); top.addWidget(b_edit); top.addWidget(b_del); top.addStretch()
        lay.addLayout(top)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["الاسم", "الكود", "التصنيف", "تاريخ الشراء", "قيمة الشراء", "القيمة الحالية", "الموقع"])
        lay.addWidget(self.table)
        self.total_label = QLabel("إجمالي القيمة الحالية: 0.000")
        self.total_label.setObjectName("cardValue")
        lay.addWidget(self.total_label)
        self.refresh()
    def set_user(self, user):
        self.user = user
    def refresh(self):
        if self.con is None:
            return
        q = self.search.text().strip()
        rows = self.con.execute(
            "SELECT * FROM assets WHERE name LIKE ? OR code LIKE ? OR category LIKE ? ORDER BY name",
            (f"%{q}%", f"%{q}%", f"%{q}%")).fetchall()
        self.table.setRowCount(len(rows))
        total = 0.0
        for i, r in enumerate(rows):
            total += r["current_value"] or 0
            vals = [r["name"], r["code"] or "", r["category"] or "", r["purchase_date"] or "",
                    fmt_money(r["purchase_value"], self._cur()), fmt_money(r["current_value"], self._cur()), r["location"] or ""]
            for j, v in enumerate(vals):
                self.table.setItem(i, j, QTableWidgetItem(str(v)))
            self.table.item(i, 0).setData(Qt.UserRole, r["id"])
        align_numbers(self.table, (4, 5))
        fit_table(self.table, 0)
        self.total_label.setText(f"إجمالي القيمة الحالية: {fmt_money(total, self._cur())}")
    def _selected_id(self):
        row = self.table.currentRow()
        return self.table.item(row, 0).data(Qt.UserRole) if row >= 0 else None
    def _add(self):
        if AssetDialog(self.con, None, self).exec() == QDialog.Accepted:
            self.refresh()
    def _edit(self):
        aid = self._selected_id()
        if not aid:
            msg_warn(self, "تنبيه", "اختر أصلاً من الجدول أولاً.")
            return
        row = self.con.execute("SELECT * FROM assets WHERE id=?", (aid,)).fetchone()
        if AssetDialog(self.con, dict(row), self).exec() == QDialog.Accepted:
            self.refresh()
    def _delete(self):
        aid = self._selected_id()
        if not aid:
            msg_warn(self, "تنبيه", "اختر أصلاً من الجدول أولاً.")
            return
        if not msg_confirm(self, "تأكيد الحذف", "هل تريد حذف هذا الأصل؟"):
            return
        self.con.execute("DELETE FROM assets WHERE id=?", (aid,))
        self.con.commit()
        self.refresh()
