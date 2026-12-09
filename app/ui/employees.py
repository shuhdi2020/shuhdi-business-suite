# -*- coding: utf-8 -*-
"""بطاقة الموظف — الموظفون (من قائمة «الموظفين» في دلفي):
إضافة/تعديل/حذف موظف مع وظيفته وراتبه وتاريخ التعيين."""
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QDialog, QFormLayout,
                               QDoubleSpinBox, QDateEdit, QCheckBox)
from PySide6.QtCore import Qt, QDate
from ..services import create_employee
from ..config import BASE_CURRENCY, currency_decimals
from ..database import get_setting
from .theme import fmt_money, align_numbers, fit_table, msg_error, msg_warn, msg_confirm, chain_enter
class EmployeeDialog(QDialog):
    def __init__(self, con, employee=None, parent=None):
        super().__init__(parent)
        self.con, self.employee = con, employee
        self.setWindowTitle("تعديل موظف" if employee else "إضافة موظف")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(employee["name"] if employee else "")
        self.phone = QLineEdit(employee["phone"] or "" if employee else "")
        self.job = QLineEdit(employee["job"] or "" if employee else "")
        self.salary = QDoubleSpinBox(); self.salary.setRange(0, 10**12); self.salary.setDecimals(currency_decimals(get_setting(con, 'base_currency', BASE_CURRENCY) or BASE_CURRENCY))
        self.salary.setValue(employee["salary"] if employee else 0)
        self.hire = QDateEdit()
        self.hire.setDisplayFormat("yyyy-MM-dd")
        if employee and employee["hire_date"]:
            self.hire.setDate(QDate.fromString(employee["hire_date"], "yyyy-MM-dd"))
        else:
            self.hire.setDate(QDate.currentDate())
        self.note = QLineEdit(employee["note"] or "" if employee else "")
        self.active = QCheckBox("نشط")
        self.active.setChecked(bool(employee["active"]) if employee else True)
        form.addRow("اسم الموظف:", self.name)
        form.addRow("الهاتف:", self.phone)
        form.addRow("الوظيفة:", self.job)
        form.addRow("الراتب الشهري:", self.salary)
        form.addRow("تاريخ التعيين:", self.hire)
        form.addRow("ملاحظة:", self.note)
        form.addRow("", self.active)
        lay.addLayout(form)
        btn = QPushButton("حفظ"); btn.setObjectName("gold"); btn.clicked.connect(self._save)
        lay.addWidget(btn)
        # Enter: الاسم → الهاتف → الوظيفة → الراتب → التاريخ → الملاحظة → حفظ
        chain_enter([self.name, self.phone, self.job, self.salary, self.hire, self.note],
                    final=self._save)
    def _save(self):
        if not self.name.text().strip():
            msg_warn(self, "خطأ", "أدخل اسم الموظف.")
            return
        try:
            if self.employee:
                self.con.execute(
                    "UPDATE employees SET name=?, phone=?, job=?, salary=?, hire_date=?, note=?, active=? WHERE id=?",
                    (self.name.text().strip(), self.phone.text().strip(), self.job.text().strip(),
                     self.salary.value(), self.hire.date().toString("yyyy-MM-dd"),
                     self.note.text().strip(), 1 if self.active.isChecked() else 0, self.employee["id"]))
                self.con.commit()
            else:
                eid = create_employee(self.con, self.name.text().strip(), phone=self.phone.text().strip(),
                                      job=self.job.text().strip(), salary=self.salary.value(),
                                      hire_date=self.hire.date().toString("yyyy-MM-dd"),
                                      note=self.note.text().strip())
                if not self.active.isChecked():
                    self.con.execute("UPDATE employees SET active=0 WHERE id=?", (eid,))
                    self.con.commit()
        except Exception as e:
            msg_error(self, "تعذّر الحفظ", str(e))
            return
        self.accept()
class EmployeesPage(QWidget):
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
        title = QLabel("الموظفون"); title.setObjectName("title"); lay.addWidget(title)
        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("ابحث عن موظف…")
        self.search.textChanged.connect(self.refresh)
        b_add = QPushButton("إضافة موظف"); b_add.setObjectName("gold"); b_add.clicked.connect(self._add)
        b_edit = QPushButton("تعديل"); b_edit.clicked.connect(self._edit)
        b_del = QPushButton("حذف"); b_del.setObjectName("danger"); b_del.clicked.connect(self._delete)
        top.addWidget(self.search); top.addWidget(b_add); top.addWidget(b_edit); top.addWidget(b_del); top.addStretch()
        lay.addLayout(top)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["الاسم", "الهاتف", "الوظيفة", "الراتب الشهري", "تاريخ التعيين", "الحالة"])
        lay.addWidget(self.table)
        self.total_label = QLabel("إجمالي رواتب النشطين: 0.000")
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
            "SELECT * FROM employees WHERE name LIKE ? OR job LIKE ? OR phone LIKE ? ORDER BY name",
            (f"%{q}%", f"%{q}%", f"%{q}%")).fetchall()
        self.table.setRowCount(len(rows))
        total = 0.0
        for i, r in enumerate(rows):
            if r["active"]:
                total += r["salary"] or 0
            vals = [r["name"], r["phone"] or "", r["job"] or "", fmt_money(r["salary"], self._cur()),
                    r["hire_date"] or "", "نشط" if r["active"] else "موقوف"]
            for j, v in enumerate(vals):
                self.table.setItem(i, j, QTableWidgetItem(str(v)))
            self.table.item(i, 0).setData(Qt.UserRole, r["id"])
        align_numbers(self.table, (3,))
        fit_table(self.table, 0)
        self.total_label.setText(f"إجمالي رواتب النشطين: {fmt_money(total, self._cur())}")
    def _selected_id(self):
        row = self.table.currentRow()
        return self.table.item(row, 0).data(Qt.UserRole) if row >= 0 else None
    def _add(self):
        if EmployeeDialog(self.con, None, self).exec() == QDialog.Accepted:
            self.refresh()
    def _edit(self):
        eid = self._selected_id()
        if not eid:
            msg_warn(self, "تنبيه", "اختر موظفاً من الجدول أولاً.")
            return
        row = self.con.execute("SELECT * FROM employees WHERE id=?", (eid,)).fetchone()
        if EmployeeDialog(self.con, dict(row), self).exec() == QDialog.Accepted:
            self.refresh()
    def _delete(self):
        eid = self._selected_id()
        if not eid:
            msg_warn(self, "تنبيه", "اختر موظفاً من الجدول أولاً.")
            return
        if not msg_confirm(self, "تأكيد الحذف", "هل تريد حذف هذا الموظف؟"):
            return
        self.con.execute("DELETE FROM employees WHERE id=?", (eid,))
        self.con.commit()
        self.refresh()
