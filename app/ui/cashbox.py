# -*- coding: utf-8 -*-
"""الصندوق — عرض أرصدة الصناديق، سند قبض/صرف، مصروفات وإيرادات تشغيلية،
تحويل بين الصناديق، وفتح/إغلاق وردية مع مطابقة نقدية.
كل العمليات المغيّرة تتم عبر app.services فقط.
"""
import json

try:
    from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                                   QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
                                   QMessageBox, QDialog, QDialogButtonBox, QFormLayout,
                                   QDoubleSpinBox, QTabWidget, QInputDialog)
    from PySide6.QtCore import Qt
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False

    class _QtMissing:
        def __init__(self, *a, **k):
            raise RuntimeError("هذه الشاشة تتطلب PySide6 وهي غير مثبتة في هذه البيئة")
    QWidget = _QtMissing
    QDialog = _QtMissing

try:
    from .theme import has_perm, align_numbers, fit_table, stat_card
except ImportError:
    def has_perm(user, perm):
        if not user:
            return False
        if user.get("role") == "admin":
            return True
        perms = user.get("permissions") or []
        if "*" in perms or perm in perms:
            return True
        return any(p.endswith(".*") and perm.startswith(p[:-2]) for p in perms)

    def align_numbers(table, cols):
        pass

    def fit_table(table, stretch_col=None):
        pass

    def stat_card(title, value, subtitle=""):
        return None, None

try:
    from ..config import COLORS, BASE_CURRENCY, currency_decimals
    from ..database import init_db, get_setting
    from ..services import (create_voucher, add_expense, add_revenue,
                            transfer_cashbox, transfer_to_bank, create_bank,
                            list_banks, cashbox_summary, open_shift, close_shift)
except ImportError:
    from app.config import COLORS, BASE_CURRENCY, currency_decimals
    from app.database import init_db, get_setting
    from app.services import (create_voucher, add_expense, add_revenue,
                              transfer_cashbox, transfer_to_bank, create_bank,
                              list_banks, cashbox_summary, open_shift, close_shift)


def _cur(con):
    """العملة الأساسية الحالية من الإعدادات (افتراضياً SDG)."""
    try:
        return get_setting(con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
    except Exception:
        return BASE_CURRENCY


def _fmt(value, currency=BASE_CURRENCY):
    try:
        return f"{float(value or 0):,.{currency_decimals(currency)}f}"
    except (TypeError, ValueError):
        return "" if value is None else str(value)


class _MoneyDialog(QDialog):
    """حوار عام: مبلغ + صندوق + بيان/طرف + ملاحظة."""

    def __init__(self, con, title, amount_label="المبلغ", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.con = con
        form = QFormLayout(self)
        self.amount = QDoubleSpinBox()
        self.amount.setRange(0.01, 10_000_000_000)
        self.amount.setDecimals(currency_decimals(_cur(con)))
        form.addRow(amount_label + f" ({_cur(con)}):", self.amount)
        self.cashbox = QComboBox()
        for row in con.execute("SELECT id, name FROM cashboxes ORDER BY id"):
            self.cashbox.addItem(row["name"], row["id"])
        form.addRow("الصندوق:", self.cashbox)
        self.party = QLineEdit()
        form.addRow("البيان / الطرف:", self.party)
        self.note = QLineEdit()
        form.addRow("ملاحظة:", self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addWidget(buttons)


class CashboxWidget(QWidget):
    """شاشة الصندوق."""

    def __init__(self, con=None, user=None, parent=None):
        if not QT_AVAILABLE:
            raise RuntimeError("شاشة الصندوق تتطلب PySide6")
        super().__init__(parent)
        self.con = con or init_db()
        self.user = user
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)
        title = QLabel("الصندوق")
        title.setStyleSheet(f"font-size:18px;font-weight:bold;color:{COLORS['navy']};")
        layout.addWidget(title)
        tabs = QTabWidget()
        layout.addWidget(tabs)

        # ---- تبويب الصناديق والحركات ----
        tab1 = QWidget()
        l1 = QVBoxLayout(tab1)
        # ملخص اليوم (مثل ملخص الفيديو): مقبوضات نقدية / بطاقة / صادر / صافي — بالألوان.
        from datetime import date as _date
        _today = _date.today().isoformat()
        summ = cashbox_summary(self.con, _today, _today)
        cur0 = _cur(self.con)
        srow = QHBoxLayout()
        self._summ_vals = {}
        for key, label, color in (("cash_in", "مقبوضات نقدية اليوم", COLORS["green"]),
                                  ("card_in", "مقبوضات بطاقة اليوم", COLORS["green"]),
                                  ("cash_out", "صادر اليوم", COLORS["red"]),
                                  ("net", "صافي اليوم", COLORS["green"] if summ["net"] >= 0 else COLORS["red"])):
            card, val = stat_card(label, _fmt(summ[key], cur0) + " " + cur0)
            val.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {color};")
            self._summ_vals[key] = val
            srow.addWidget(card)
        l1.addLayout(srow)
        bar = QHBoxLayout()
        self.add_box_btn = QPushButton("إضافة صندوق")
        self.add_box_btn.clicked.connect(self._on_add_cashbox)
        bar.addWidget(self.add_box_btn)
        self.add_bank_btn = QPushButton("إضافة بنك/شركة")
        self.add_bank_btn.clicked.connect(self._on_add_bank)
        bar.addWidget(self.add_bank_btn)
        bar.addStretch()
        l1.addLayout(bar)
        self.boxes_table = QTableWidget()
        self.boxes_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.boxes_table.setColumnCount(4)
        self.boxes_table.setHorizontalHeaderLabels(["الصندوق", "العملة", "الرصيد الافتتاحي", "الرصيد الحالي"])
        self.boxes_table.itemSelectionChanged.connect(self._load_movements)
        l1.addWidget(self.boxes_table)
        l1.addWidget(QLabel("البنوك والشركات:"))
        self.banks_table = QTableWidget()
        self.banks_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.banks_table.setColumnCount(3)
        self.banks_table.setHorizontalHeaderLabels(["الاسم", "النوع", "الرصيد"])
        l1.addWidget(self.banks_table)
        l1.addWidget(QLabel("حركات الصندوق المحدد:"))
        self.moves_table = QTableWidget()
        self.moves_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.moves_table.setColumnCount(6)
        self.moves_table.setHorizontalHeaderLabels(["التاريخ", "الاتجاه", "النوع", "المبلغ", "ملاحظة", "المستخدم"])
        l1.addWidget(self.moves_table)
        tabs.addTab(tab1, "الصناديق والحركات")

        # ---- تبويب السندات والمصروفات ----
        tab2 = QWidget()
        l2 = QVBoxLayout(tab2)
        bar2 = QHBoxLayout()
        self.receipt_btn = QPushButton("سند قبض")
        self.receipt_btn.clicked.connect(lambda: self._on_voucher("receipt"))
        bar2.addWidget(self.receipt_btn)
        self.payment_btn = QPushButton("سند صرف")
        self.payment_btn.clicked.connect(lambda: self._on_voucher("payment"))
        bar2.addWidget(self.payment_btn)
        self.expense_btn = QPushButton("مصروف تشغيلي")
        self.expense_btn.clicked.connect(self._on_expense)
        bar2.addWidget(self.expense_btn)
        self.revenue_btn = QPushButton("إيراد تشغيلي")
        self.revenue_btn.clicked.connect(self._on_revenue)
        bar2.addWidget(self.revenue_btn)
        self.transfer_btn = QPushButton("تحويل")
        self.transfer_btn.setToolTip("تحويل بين صندوقين أو إلى بنك/شركة")
        self.transfer_btn.clicked.connect(self._on_transfer)
        bar2.addWidget(self.transfer_btn)
        bar2.addStretch()
        l2.addLayout(bar2)
        self.vouchers_table = QTableWidget()
        self.vouchers_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.vouchers_table.setColumnCount(6)
        self.vouchers_table.setHorizontalHeaderLabels(["الرقم", "النوع", "المبلغ", "الطرف", "التاريخ", "ملاحظة"])
        l2.addWidget(self.vouchers_table)
        tabs.addTab(tab2, "سندات ومصروفات")

        # ---- تبويب الورديات ----
        tab3 = QWidget()
        l3 = QVBoxLayout(tab3)
        bar3 = QHBoxLayout()
        self.open_shift_btn = QPushButton("فتح وردية")
        self.open_shift_btn.clicked.connect(self._on_open_shift)
        bar3.addWidget(self.open_shift_btn)
        self.close_shift_btn = QPushButton("إغلاق وردية ومطابقة نقدية")
        self.close_shift_btn.clicked.connect(self._on_close_shift)
        bar3.addWidget(self.close_shift_btn)
        bar3.addStretch()
        l3.addLayout(bar3)
        self.shifts_table = QTableWidget()
        self.shifts_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.shifts_table.setColumnCount(7)
        self.shifts_table.setHorizontalHeaderLabels(
            ["رقم الوردية", "الصندوق", "الفتح", "الإغلاق", "النقد المتوقع", "النقد الفعلي", "الفرق"])
        l3.addWidget(self.shifts_table)
        tabs.addTab(tab3, "الورديات")

    def set_user(self, user):
        self.user = dict(user) if user else None
        if self.user:
            row = self.con.execute(
                "SELECT permissions FROM roles WHERE name=?", (self.user.get("role"),)).fetchone()
            if row:
                self.user["permissions"] = json.loads(row["permissions"])
        self.refresh()

    def _uid(self):
        return self.user.get("id") if self.user else None

    def _need_perm(self, perm):
        if self.user and not has_perm(self.user, perm):
            QMessageBox.warning(self, "صلاحية", "ليس لديك صلاحية تنفيذ هذه العملية.")
            return False
        return True

    def refresh(self):
        cur = _cur(self.con)
        from datetime import date as _date
        _today = _date.today().isoformat()
        summ = cashbox_summary(self.con, _today, _today)
        for key, val in self._summ_vals.items():
            val.setText(_fmt(summ[key], cur) + " " + cur)
        self._summ_vals["net"].setStyleSheet(
            f"font-size: 18px; font-weight: bold; color: {COLORS['green'] if summ['net'] >= 0 else COLORS['red']};")
        boxes = self.con.execute("SELECT * FROM cashboxes ORDER BY id").fetchall()
        self.boxes_table.setRowCount(len(boxes))
        for i, b in enumerate(boxes):
            for j, v in enumerate([b["name"], b["currency"], _fmt(b["opening_balance"], b["currency"]),
                                  _fmt(b["balance"], b["currency"])]):
                self.boxes_table.setItem(i, j, QTableWidgetItem(str(v)))
        fit_table(self.boxes_table, 0)
        align_numbers(self.boxes_table, (2, 3))
        banks = list_banks(self.con)
        self.banks_table.setRowCount(len(banks))
        for i, b in enumerate(banks):
            for j, v in enumerate([b["name"], b["kind"], _fmt(b["balance"], cur)]):
                self.banks_table.setItem(i, j, QTableWidgetItem(str(v)))
        fit_table(self.banks_table, 0)
        align_numbers(self.banks_table, (2,))
        vouchers = self.con.execute("SELECT * FROM vouchers ORDER BY id DESC LIMIT 200").fetchall()
        self.vouchers_table.setRowCount(len(vouchers))
        for i, v in enumerate(vouchers):
            kind = "قبض" if v["kind"] == "receipt" else "صرف"
            for j, val in enumerate([v["number"], kind, _fmt(v["amount"], cur), v["party"] or "",
                                     v["date"], v["note"] or ""]):
                self.vouchers_table.setItem(i, j, QTableWidgetItem(str(val)))
        fit_table(self.vouchers_table, 5)
        align_numbers(self.vouchers_table, (2,))
        shifts = self.con.execute(
            """SELECT s.*, b.name AS box_name FROM shifts s
               LEFT JOIN cashboxes b ON b.id=s.cashbox_id ORDER BY s.id DESC""").fetchall()
        self.shifts_table.setRowCount(len(shifts))
        for i, s in enumerate(shifts):
            for j, val in enumerate([s["id"], s["box_name"] or "", s["opened_at"] or "",
                                     s["closed_at"] or "", _fmt(s["expected_cash"], cur),
                                     _fmt(s["actual_cash"], cur) if s["actual_cash"] is not None else "—",
                                     _fmt(s["diff"], cur) if s["diff"] is not None else "—"]):
                self.shifts_table.setItem(i, j, QTableWidgetItem(str(val)))
        fit_table(self.shifts_table, 1)
        align_numbers(self.shifts_table, (4, 5, 6))
        self._load_movements()

    def _selected_cashbox_id(self):
        items = self.boxes_table.selectedItems()
        if not items:
            return 1
        row = self.con.execute("SELECT id FROM cashboxes WHERE name=?", (items[0].text(),)).fetchone()
        return row["id"] if row else 1

    def _load_movements(self):
        cb_id = self._selected_cashbox_id()
        rows = self.con.execute(
            """SELECT m.date, m.direction, m.kind, m.amount, m.note, COALESCE(u.username,'')
               FROM cash_movements m LEFT JOIN users u ON u.id=m.user_id
               WHERE m.cashbox_id=? ORDER BY m.id DESC LIMIT 200""", (cb_id,)).fetchall()
        self.moves_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, val in enumerate([r[0], "وارد" if r[1] == "in" else "صادر", r[2],
                                     _fmt(r[3], _cur(self.con)), r[4] or "", r[5]]):
                self.moves_table.setItem(i, j, QTableWidgetItem(str(val)))
        fit_table(self.moves_table, 4)
        align_numbers(self.moves_table, (3,))

    # ---------- عمليات ----------
    def _on_add_bank(self):
        if not self._need_perm("cash.manage"):
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("إضافة بنك/شركة")
        form = QFormLayout(dlg)
        name = QLineEdit()
        name.setPlaceholderText("مثال: مصرف الجمهورية")
        kind = QComboBox()
        kind.addItems(["بنك", "شركة"])
        form.addRow("الاسم:", name)
        form.addRow("النوع:", kind)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addWidget(buttons)
        if dlg.exec() != QDialog.Accepted or not name.text().strip():
            return
        try:
            create_bank(self.con, name.text().strip(), kind.currentText())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "خطأ", f"تعذّرت الإضافة: {exc}")
            return
        self.refresh()

    def _on_add_cashbox(self):
        if not self._need_perm("cash.manage"):
            return
        name, ok = QInputDialog.getText(self, "إضافة صندوق", "اسم الصندوق:")
        if not ok or not name.strip():
            return
        opening, ok = QInputDialog.getDouble(self, "إضافة صندوق", "الرصيد الافتتاحي:", 0, 0, 1e12, 3)
        if not ok:
            return
        try:
            self.con.execute("INSERT INTO cashboxes(name,opening_balance,balance) VALUES(?,?,?)",
                             (name.strip(), opening, opening))
            self.con.commit()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "خطأ", f"تعذّر إضافة الصندوق: {exc}")
            return
        self.refresh()

    def _on_voucher(self, kind):
        if not self._need_perm("cash.voucher"):
            return
        dlg = _MoneyDialog(self.con, "سند قبض" if kind == "receipt" else "سند صرف")
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            _vid, number = create_voucher(self.con, kind, dlg.amount.value(), dlg.party.text().strip(),
                                          dlg.cashbox.currentData(), self._uid(), dlg.note.text().strip())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "خطأ", f"تعذّر إنشاء السند: {exc}")
            return
        QMessageBox.information(self, "سند", f"تم إنشاء السند {number}.")
        self.refresh()

    def _on_expense(self):
        if not self._need_perm("cash.expense"):
            return
        dlg = _MoneyDialog(self.con, "مصروف تشغيلي")
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            add_expense(self.con, dlg.party.text().strip() or "مصروف", dlg.amount.value(),
                        "تشغيلية", dlg.cashbox.currentData(), self._uid(), dlg.note.text().strip())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "خطأ", f"تعذّر تسجيل المصروف: {exc}")
            return
        QMessageBox.information(self, "مصروف", "تم تسجيل المصروف بقيد متوازن وخصمه من الصندوق.")
        self.refresh()

    def _on_revenue(self):
        if not self._need_perm("cash.revenue"):
            return
        dlg = _MoneyDialog(self.con, "إيراد تشغيلي")
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            add_revenue(self.con, dlg.party.text().strip() or "إيراد", dlg.amount.value(),
                        "أخرى", dlg.cashbox.currentData(), self._uid(), dlg.note.text().strip())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "خطأ", f"تعذّر تسجيل الإيراد: {exc}")
            return
        QMessageBox.information(self, "إيراد", "تم تسجيل الإيراد بقيد متوازن وإضافته إلى الصندوق.")
        self.refresh()

    def _on_transfer(self):
        if not self._need_perm("cash.transfer"):
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("تحويل")
        form = QFormLayout(dlg)
        from_box = QComboBox()
        for row in self.con.execute("SELECT id, name FROM cashboxes ORDER BY id"):
            from_box.addItem(row["name"], row["id"])
        dest_kind = QComboBox()
        dest_kind.addItems(["إلى صندوق", "إلى بنك/شركة"])
        to_box = QComboBox()
        to_bank = QComboBox()
        for row in self.con.execute("SELECT id, name FROM cashboxes ORDER BY id"):
            to_box.addItem(row["name"], row["id"])
        for b in list_banks(self.con):
            to_bank.addItem(f"{b['name']} ({b['kind']})", b["id"])
        if to_box.count() > 1:
            to_box.setCurrentIndex(1)

        def _switch():
            is_bank = dest_kind.currentIndex() == 1
            to_box.setVisible(not is_bank)
            to_bank.setVisible(is_bank)

        dest_kind.currentIndexChanged.connect(_switch)
        amount = QDoubleSpinBox()
        amount.setRange(0.01, 10_000_000_000)
        amount.setDecimals(currency_decimals(_cur(self.con)))
        note = QLineEdit()
        form.addRow("من صندوق:", from_box)
        form.addRow("التحويل:", dest_kind)
        form.addRow("إلى صندوق:", to_box)
        form.addRow("إلى بنك/شركة:", to_bank)
        form.addRow(f"المبلغ ({_cur(self.con)}):", amount)
        form.addRow("ملاحظة:", note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addWidget(buttons)
        _switch()
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            if dest_kind.currentIndex() == 1:
                if not to_bank.currentData():
                    QMessageBox.warning(self, "تنبيه", "أضف بنكاً أو شركة أولاً من زر «إضافة بنك/شركة».")
                    return
                transfer_to_bank(self.con, from_box.currentData(), to_bank.currentData(),
                                 amount.value(), self._uid(), note.text().strip())
                QMessageBox.information(self, "تحويل", "تم التحويل إلى البنك/الشركة.")
            else:
                transfer_cashbox(self.con, from_box.currentData(), to_box.currentData(),
                                 amount.value(), self._uid(), note.text().strip())
                QMessageBox.information(self, "تحويل", "تم التحويل بين الصندوقين.")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "خطأ", f"تعذّر التحويل: {exc}")
            return
        self.refresh()

    def _on_open_shift(self):
        if not self._need_perm("cash.shift"):
            return
        open_rows = self.con.execute("SELECT id FROM shifts WHERE status='open'").fetchall()
        if open_rows:
            QMessageBox.warning(self, "وردية", "توجد وردية مفتوحة بالفعل — أغلقها أولاً.")
            return
        try:
            sid = open_shift(self.con, self._selected_cashbox_id(), self._uid())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "خطأ", f"تعذّر فتح الوردية: {exc}")
            return
        QMessageBox.information(self, "وردية", f"تم فتح الوردية رقم {sid}.")
        self.refresh()

    def _on_close_shift(self):
        if not self._need_perm("cash.shift"):
            return
        items = self.shifts_table.selectedItems()
        open_row = self.con.execute(
            "SELECT * FROM shifts WHERE status='open' ORDER BY id DESC LIMIT 1").fetchone()
        if not open_row:
            QMessageBox.information(self, "وردية", "لا توجد وردية مفتوحة.")
            return
        expected = self.con.execute("SELECT balance FROM cashboxes WHERE id=?",
                                    (open_row["cashbox_id"],)).fetchone()["balance"]
        actual, ok = QInputDialog.getDouble(
            self, "إغلاق وردية",
            f"النقد المتوقع في الصندوق: {_fmt(expected, _cur(self.con))} {_cur(self.con)}\nأدخل النقد الفعلي الذي تم عدّه:",
            float(expected), 0, 1e12, currency_decimals(_cur(self.con)))
        if not ok:
            return
        try:
            diff = close_shift(self.con, open_row["id"], actual, self._uid())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "خطأ", f"تعذّر إغلاق الوردية: {exc}")
            return
        if diff == 0:
            QMessageBox.information(self, "مطابقة", "الوردية مطابقة تماماً — لا يوجد فرق.")
        elif diff > 0:
            QMessageBox.warning(self, "مطابقة", f"يوجد زيادة نقدية: {_fmt(diff, _cur(self.con))} {_cur(self.con)}.")
        else:
            QMessageBox.warning(self, "مطابقة", f"يوجد عجز نقدي: {_fmt(abs(diff), _cur(self.con))} {_cur(self.con)}.")
        self.refresh()
