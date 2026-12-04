# -*- coding: utf-8 -*-
"""العملاء والموردون: إضافة/تعديل/بحث، كشف حساب، تحصيل/دفع عبر services.collect_payment، طباعة الكشف."""
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QTabWidget, QMessageBox, QDialog,
                               QFormLayout, QDoubleSpinBox, QComboBox)
from PySide6.QtCore import Qt
try:
    # Qt6: QPrinter في QtGui، وQPrintPreviewDialog في QtWidgets
    # (وحدة QtPrintSupport كانت في Qt5 فقط)
    from PySide6.QtGui import QPrinter
    from PySide6.QtWidgets import QPrintPreviewDialog
except ImportError:  # pragma: no cover - توافق Qt5
    from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PySide6.QtGui import QTextDocument
from ..services import collect_payment
from .theme import fmt_money


class PartyDialog(QDialog):
    def __init__(self, con, kind, party=None, parent=None):
        super().__init__(parent)
        self.con, self.kind, self.party = con, kind, party
        self.setWindowTitle(("تعديل " if party else "إضافة ") + ("عميل" if kind == "customer" else "مورد"))
        self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(400)
        lay = QVBoxLayout(self); form = QFormLayout()
        self.name = QLineEdit(party["name"] if party else "")
        self.phone = QLineEdit(party["phone"] or "" if party else "")
        self.address = QLineEdit(party["address"] or "" if party else "")
        form.addRow("الاسم:", self.name); form.addRow("الهاتف:", self.phone); form.addRow("العنوان:", self.address)
        lay.addLayout(form)
        btn = QPushButton("حفظ"); btn.setObjectName("gold"); btn.clicked.connect(self._save); lay.addWidget(btn)

    def _save(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, "خطأ", "أدخل الاسم.")
            return
        table = "customers" if self.kind == "customer" else "suppliers"
        try:
            if self.party:
                self.con.execute(f"UPDATE {table} SET name=?, phone=?, address=? WHERE id=?",
                                 (self.name.text().strip(), self.phone.text().strip(), self.address.text().strip(), self.party["id"]))
            else:
                self.con.execute(f"INSERT INTO {table}(name,phone,address) VALUES(?,?,?)",
                                 (self.name.text().strip(), self.phone.text().strip(), self.address.text().strip()))
            self.con.commit()
        except Exception as e:
            QMessageBox.critical(self, "تعذّر الحفظ", str(e)); return
        self.accept()


class _PartyTab(QWidget):
    def __init__(self, con, user, kind, parent=None):
        super().__init__(parent)
        self.con, self.user, self.kind = con, user, kind
        self.table_name = "customers" if kind == "customer" else "suppliers"
        self.label = "عميل" if kind == "customer" else "مورد"
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText(f"ابحث عن {self.label}…")
        self.search.textChanged.connect(self.refresh)
        b_add = QPushButton(f"إضافة {self.label}"); b_add.setObjectName("gold"); b_add.clicked.connect(self._add)
        b_edit = QPushButton("تعديل"); b_edit.clicked.connect(self._edit)
        b_pay = QPushButton("تحصيل" if kind == "customer" else "دفع"); b_pay.clicked.connect(self._collect)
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
        self.balance_label = QLabel("الرصيد: 0.00"); self.balance_label.setObjectName("cardValue")
        lay.addWidget(self.balance_label)
        self.refresh()

    def set_user(self, user):
        self.user = user

    def refresh(self):
        if self.con is None:
            return
        q = self.search.text().strip()
        rows = self.con.execute(
            f"SELECT * FROM {self.table_name} WHERE name LIKE ? OR phone LIKE ? ORDER BY name",
            (f"%{q}%", f"%{q}%")).fetchall()
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            bal = self._balance(r["id"])
            for j, v in enumerate([r["name"], r["phone"] or "", r["address"] or "", fmt_money(bal)]):
                self.table.setItem(i, j, QTableWidgetItem(str(v)))
            self.table.item(i, 0).setData(Qt.UserRole, r["id"])
        self._show_statement()

    def _balance(self, pid):
        if self.kind == "customer":
            inv = self.con.execute("SELECT COALESCE(SUM(remaining),0) s FROM sales_invoices WHERE customer_id=? AND status='posted'", (pid,)).fetchone()["s"]
            return (inv or 0)
        inv = self.con.execute("SELECT COALESCE(SUM(remaining),0) s FROM purchase_invoices WHERE supplier_id=? AND status='posted'", (pid,)).fetchone()["s"]
        return (inv or 0)

    def _selected(self):
        row = self.table.currentRow()
        if row < 0:
            return None, None
        return self.table.item(row, 0).data(Qt.UserRole), self.table.item(row, 0).text()

    def _add(self):
        if PartyDialog(self.con, self.kind, None, self).exec() == QDialog.Accepted:
            self.refresh()

    def _edit(self):
        pid, _n = self._selected()
        if not pid:
            QMessageBox.warning(self, "تنبيه", f"اختر {self.label}اً من الجدول أولاً."); return
        row = self.con.execute(f"SELECT * FROM {self.table_name} WHERE id=?", (pid,)).fetchone()
        if PartyDialog(self.con, self.kind, dict(row), self).exec() == QDialog.Accepted:
            self.refresh()

    def _collect(self):
        pid, name = self._selected()
        if not pid:
            QMessageBox.warning(self, "تنبيه", f"اختر {self.label}اً من الجدول أولاً."); return
        dlg = QDialog(self); dlg.setWindowTitle("تحصيل" if self.kind == "customer" else "دفع")
        dlg.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(dlg); form = QFormLayout()
        amt = QDoubleSpinBox(); amt.setRange(0.01, 10**9)
        method = QComboBox(); method.addItems(["نقدي", "تحويل بنكي", "بطاقة"])
        note = QLineEdit()
        form.addRow("المبلغ:", amt); form.addRow("طريقة الدفع:", method); form.addRow("ملاحظة:", note)
        lay.addLayout(form)
        btn = QPushButton("تأكيد"); btn.setObjectName("gold")
        def _do():
            try:
                collect_payment(self.con, self.kind, pid, amt.value(),
                                method="cash" if method.currentText() == "نقدي" else "transfer",
                                cashbox_id=1, user_id=(self.user or {}).get("id"), note=note.text())
            except Exception as e:
                QMessageBox.critical(dlg, "خطأ", str(e)); return
            QMessageBox.information(dlg, "تم", "تم تسجيل العملية بنجاح.")
            dlg.accept(); self.refresh()
        btn.clicked.connect(_do); lay.addWidget(btn)
        dlg.exec()

    def _statement_rows(self, pid):
        rows = []
        if self.kind == "customer":
            for r in self.con.execute("SELECT date, number, total, remaining FROM sales_invoices WHERE customer_id=? ORDER BY date", (pid,)).fetchall():
                rows.append((r["date"], f"فاتورة بيع {r['number']}", r["total"], 0))
            for r in self.con.execute("SELECT date, amount, note FROM payments WHERE party_type='customer' AND party_id=? ORDER BY date", (pid,)).fetchall():
                rows.append((r["date"], f"تحصيل {r['note'] or ''}", 0, r["amount"]))
        else:
            for r in self.con.execute("SELECT date, number, total, remaining FROM purchase_invoices WHERE supplier_id=? ORDER BY date", (pid,)).fetchall():
                rows.append((r["date"], f"فاتورة شراء {r['number']}", 0, r["total"]))
            for r in self.con.execute("SELECT date, amount, note FROM payments WHERE party_type='supplier' AND party_id=? ORDER BY date", (pid,)).fetchall():
                rows.append((r["date"], f"دفع {r['note'] or ''}", r["amount"], 0))
        return sorted(rows)

    def _show_statement(self):
        pid, _n = self._selected()
        if not pid:
            self.stmt.setRowCount(0); self.balance_label.setText("الرصيد: 0.00"); return
        rows = self._statement_rows(pid)
        self.stmt.setRowCount(len(rows))
        for i, (d, desc, dr, cr) in enumerate(rows):
            for j, v in enumerate([d, desc, fmt_money(dr), fmt_money(cr)]):
                self.stmt.setItem(i, j, QTableWidgetItem(str(v)))
        self.balance_label.setText(f"الرصيد: {fmt_money(self._balance(pid))}")

    def _statement_html(self, pid, name):
        rows = self._statement_rows(pid)
        body = "".join(f"<tr><td>{d}</td><td>{desc}</td><td>{dr}</td><td>{cr}</td></tr>" for d, desc, dr, cr in rows)
        return (f"<html dir='rtl'><body><h2>كشف حساب — {name}</h2>"
                f"<table border='1' width='100%'><tr><th>التاريخ</th><th>البيان</th><th>مدين</th><th>دائن</th></tr>{body}</table>"
                f"<h3>الرصيد المستحق: {fmt_money(self._balance(pid))}</h3></body></html>")

    def _print_statement(self):
        pid, name = self._selected()
        if not pid:
            QMessageBox.warning(self, "تنبيه", f"اختر {self.label}اً من الجدول أولاً."); return
        printer = QPrinter(QPrinter.HighResolution)
        dlg = QPrintPreviewDialog(printer, self)
        doc = QTextDocument(); doc.setHtml(self._statement_html(pid, name))
        dlg.paintRequested.connect(lambda p: doc.print(p))
        dlg.exec()


class PartiesPage(QWidget):
    def __init__(self, con, user=None, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        lay = QVBoxLayout(self)
        title = QLabel("العملاء والموردون"); title.setObjectName("title"); lay.addWidget(title)
        tabs = QTabWidget()
        self.cust_tab = _PartyTab(con, user, "customer")
        self.sup_tab = _PartyTab(con, user, "supplier")
        tabs.addTab(self.cust_tab, "العملاء")
        tabs.addTab(self.sup_tab, "الموردون")
        lay.addWidget(tabs)

    def set_user(self, user):
        self.user = user
        self.cust_tab.set_user(user); self.sup_tab.set_user(user)

    def refresh(self):
        self.cust_tab.refresh(); self.sup_tab.refresh()
