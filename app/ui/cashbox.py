# -*- coding: utf-8 -*-
"""الصندوق — عرض أرصدة الصناديق، سند قبض/صرف، مصروفات وإيرادات تشغيلية،
تحويل بين الصناديق، وفتح/إغلاق وردية مع مطابقة نقدية.
كل العمليات المغيّرة تتم عبر app.services فقط.
"""
import json

try:
    from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                                   QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QDialog, QDialogButtonBox, QFormLayout,
                                   QDoubleSpinBox, QTabWidget)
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
    from .theme import (has_perm, align_numbers, fit_table, stat_card, chain_enter,
                          input_number, input_text, msg_error, msg_info, msg_warn,
                          arabic_button_box)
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

    def chain_enter(fields, final=None):
        pass

try:
    from ..config import COLORS, BASE_CURRENCY, currency_decimals, currency_short, cash_move_kind_name
    from ..database import init_db, get_setting
    from ..services import (create_voucher, add_expense, add_revenue,
                            transfer_cashbox, cashbox_summary, open_shift, close_shift, close_day)
except ImportError:
    from app.config import COLORS, BASE_CURRENCY, currency_decimals, currency_short, cash_move_kind_name
    from app.database import init_db, get_setting
    from app.services import (create_voucher, add_expense, add_revenue,
                              transfer_cashbox, cashbox_summary, open_shift, close_shift, close_day)


def _cur(con):
    """العملة الأساسية الحالية من الإعدادات (افتراضياً SDG)."""
    try:
        return get_setting(con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
    except Exception:
        return BASE_CURRENCY


def _fmt(value, currency=BASE_CURRENCY):
    """مبلغ منسق بلا أصفار زائدة (أمر شُهدي 2026-12-09 — بلا «.00»)."""
    try:
        s = f"{float(value or 0):,.{currency_decimals(currency)}f}"
        return s.rstrip("0").rstrip(".") if "." in s else s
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
        form.addRow(amount_label + ":", self.amount)
        self.cashbox = QComboBox()
        for row in con.execute("SELECT id, name FROM cashboxes ORDER BY id"):
            self.cashbox.addItem(row["name"], row["id"])
        form.addRow("الصندوق:", self.cashbox)
        self.party = QLineEdit()
        form.addRow("البيان / الطرف:", self.party)
        self.note = QLineEdit()
        form.addRow("ملاحظة:", self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        arabic_button_box(buttons)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addWidget(buttons)
        # Enter: المبلغ → البيان → الملاحظة → تأكيد — بلا فأرة
        chain_enter([self.amount, self.party, self.note], final=self.accept)


class DayCloseDialog(QDialog):
    """حوار تسكير اليوم: ملخص اليوم + العد الفعلي + الفرق لحظياً + زر واحد.
    لا يغيّر شيئاً بنفسه — التنفيذ كله في services.close_day عند التأكيد."""

    def __init__(self, con, cashbox_id, parent=None):
        super().__init__(parent)
        self.setWindowTitle("تسكير اليوم")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(420)
        self.con, self.cashbox_id = con, cashbox_id
        cur = _cur(con)
        from datetime import date as _date
        today = _date.today().isoformat()
        summ = cashbox_summary(con, today, today)
        bal = con.execute("SELECT balance FROM cashboxes WHERE id=?", (cashbox_id,)).fetchone()
        self.expected = round((bal["balance"] if bal else 0) or 0, 3)
        self.cash_in, self.cash_out = summ["cash_in"], summ["cash_out"]
        net = round(summ["cash_in"] - summ["cash_out"], 3)
        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        form = QFormLayout()
        def _row(label, text, color=None, bold=False):
            lab = QLabel(text)
            lab.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            if color or bold:
                lab.setStyleSheet(f"color: {color or COLORS['navy']};"
                                  f"{' font-weight: bold;' if bold else ''}")
            form.addRow(label + ":", lab)
            return lab
        _row("مقبوضات اليوم", _fmt(self.cash_in, cur), COLORS["green"])
        _row("صادر اليوم", _fmt(self.cash_out, cur), COLORS["red"])
        _row("صافي اليوم", _fmt(net, cur), COLORS["green"] if net >= 0 else COLORS["red"])
        self.expected_lab = _row("الرصيد المتوقع في الدرج", _fmt(self.expected, cur),
                                 COLORS["navy"], bold=True)
        self.actual = QDoubleSpinBox()
        self.actual.setRange(0, 10 ** 9)
        self.actual.setDecimals(currency_decimals(cur))
        self.actual.setValue(self.expected)
        form.addRow("النقد الفعلي الذي تم عدّه:", self.actual)
        self.diff_lab = QLabel()
        self.diff_lab.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.addRow("الفرق:", self.diff_lab)
        lay.addLayout(form)
        self.actual.valueChanged.connect(self._refresh_diff)
        self._refresh_diff()
        brow = QHBoxLayout()
        btn = QPushButton("تسكير اليوم")
        btn.setObjectName("gold")
        btn.clicked.connect(self.accept)
        brow.addWidget(btn)
        b_cancel = QPushButton("إلغاء")
        b_cancel.setObjectName("ghost")
        b_cancel.clicked.connect(self.reject)
        brow.addWidget(b_cancel)
        lay.addLayout(brow)
        chain_enter([self.actual], final=self.accept)

    def _refresh_diff(self):
        diff = round(self.actual.value() - self.expected, 3)
        cur = _cur(self.con)
        if diff == 0:
            self.diff_lab.setText("مطابق — لا يوجد فرق")
            self.diff_lab.setStyleSheet(f"color: {COLORS['green']}; font-weight: bold;")
        elif diff > 0:
            self.diff_lab.setText(f"فائض: {_fmt(diff, cur)}")
            self.diff_lab.setStyleSheet(f"color: {COLORS['green']}; font-weight: bold;")
        else:
            self.diff_lab.setText(f"عجز: {_fmt(abs(diff), cur)}")
            self.diff_lab.setStyleSheet(f"color: {COLORS['red']}; font-weight: bold;")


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
        # ملخص اليوم: مقبوضات نقدية / صادر / صافي — بالألوان. كاش بس، بلا بنوك.
        from datetime import date as _date
        _today = _date.today().isoformat()
        summ = cashbox_summary(self.con, _today, _today)
        cur0 = _cur(self.con)
        srow = QHBoxLayout()
        self._summ_vals = {}
        for key, label, color in (("cash_in", "مقبوضات نقدية اليوم", COLORS["green"]),
                                  ("cash_out", "صادر اليوم", COLORS["red"]),
                                  ("net", "صافي اليوم", COLORS["green"] if summ["net"] >= 0 else COLORS["red"])):
            card, val, cur_lab = stat_card(label, _fmt(summ[key], cur0))
            cur_lab.setText("")  # بلا تسمية عملة — أمر شُهدي 2026-12-09
            val.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {color};")
            self._summ_vals[key] = (val, cur_lab)
            srow.addWidget(card)
        l1.addLayout(srow)
        bar = QHBoxLayout()
        self.add_box_btn = QPushButton("إضافة صندوق")
        self.add_box_btn.clicked.connect(self._on_add_cashbox)
        bar.addWidget(self.add_box_btn)
        bar.addStretch()
        l1.addLayout(bar)
        self.boxes_table = QTableWidget()
        self.boxes_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.boxes_table.setColumnCount(4)
        self.boxes_table.setHorizontalHeaderLabels(["الصندوق", "العملة", "الرصيد الافتتاحي", "الرصيد الحالي"])
        self.boxes_table.itemSelectionChanged.connect(self._load_movements)
        l1.addWidget(self.boxes_table)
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
        self.transfer_btn.setToolTip("تحويل بين صندوقين")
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
        self.close_day_btn = QPushButton("تسكير اليوم")
        self.close_day_btn.setObjectName("gold")
        self.close_day_btn.clicked.connect(self._on_close_day)
        bar3.addWidget(self.close_day_btn)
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
            msg_warn(self, "صلاحية", "ليس لديك صلاحية تنفيذ هذه العملية.")
            return False
        return True

    def refresh(self):
        cur = _cur(self.con)
        from datetime import date as _date
        _today = _date.today().isoformat()
        summ = cashbox_summary(self.con, _today, _today)
        for key, (val, cur_lab) in self._summ_vals.items():
            val.setText(_fmt(summ[key], cur))
            cur_lab.setText("")  # بلا تسمية عملة — أمر شُهدي 2026-12-09
        self._summ_vals["net"][0].setStyleSheet(
            f"font-size: 18px; font-weight: bold; color: {COLORS['green'] if summ['net'] >= 0 else COLORS['red']};")
        boxes = self.con.execute("SELECT * FROM cashboxes ORDER BY id").fetchall()
        self.boxes_table.setRowCount(len(boxes))
        for i, b in enumerate(boxes):
            for j, v in enumerate([b["name"], currency_short(b["currency"]), _fmt(b["opening_balance"], b["currency"]),
                                  _fmt(b["balance"], b["currency"])]):
                self.boxes_table.setItem(i, j, QTableWidgetItem(str(v)))
        fit_table(self.boxes_table, 0)
        align_numbers(self.boxes_table, (2, 3))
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
            for j, val in enumerate([r[0], "وارد" if r[1] == "in" else "صادر", cash_move_kind_name(r[2]),
                                     _fmt(r[3], _cur(self.con)), r[4] or "", r[5]]):
                self.moves_table.setItem(i, j, QTableWidgetItem(str(val)))
        fit_table(self.moves_table, 4)
        align_numbers(self.moves_table, (3,))

    # ---------- عمليات ----------
    def _on_add_cashbox(self):
        if not self._need_perm("cash.manage"):
            return
        name, ok = input_text(self, "إضافة صندوق", "اسم الصندوق:")
        if not ok or not name.strip():
            return
        opening, ok = input_number(self, "إضافة صندوق", "الرصيد الافتتاحي:", 0, 0, 1e12, 3)
        if not ok:
            return
        try:
            self.con.execute("INSERT INTO cashboxes(name,opening_balance,balance) VALUES(?,?,?)",
                             (name.strip(), opening, opening))
            self.con.commit()
        except Exception as exc:  # noqa: BLE001
            msg_error(self, "خطأ", f"تعذّر إضافة الصندوق: {exc}")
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
            msg_error(self, "خطأ", f"تعذّر إنشاء السند: {exc}")
            return
        msg_info(self, "سند", f"تم إنشاء السند {number}.")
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
            msg_error(self, "خطأ", f"تعذّر تسجيل المصروف: {exc}")
            return
        msg_info(self, "مصروف", "تم تسجيل المصروف بقيد متوازن وخصمه من الصندوق.")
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
            msg_error(self, "خطأ", f"تعذّر تسجيل الإيراد: {exc}")
            return
        msg_info(self, "إيراد", "تم تسجيل الإيراد بقيد متوازن وإضافته إلى الصندوق.")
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
        to_box = QComboBox()
        for row in self.con.execute("SELECT id, name FROM cashboxes ORDER BY id"):
            to_box.addItem(row["name"], row["id"])
        if to_box.count() > 1:
            to_box.setCurrentIndex(1)
        amount = QDoubleSpinBox()
        amount.setRange(0.01, 10_000_000_000)
        amount.setDecimals(currency_decimals(_cur(self.con)))
        note = QLineEdit()
        form.addRow("من صندوق:", from_box)
        form.addRow("إلى صندوق:", to_box)
        form.addRow("المبلغ:", amount)
        form.addRow("ملاحظة:", note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        arabic_button_box(buttons, ok_text="تحويل")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addWidget(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            transfer_cashbox(self.con, from_box.currentData(), to_box.currentData(),
                             amount.value(), self._uid(), note.text().strip())
            msg_info(self, "تحويل", "تم التحويل بين الصندوقين.")
        except Exception as exc:  # noqa: BLE001
            msg_error(self, "خطأ", f"تعذّر التحويل: {exc}")
            return
        self.refresh()

    def _on_close_day(self):
        """تسكير اليوم — زر واحد: مطابقة + تسوية الفرق + إيداع النقد وتصفير الصندوق."""
        if not self._need_perm("cash.shift"):
            return
        cb_id = self._selected_cashbox_id()
        from datetime import date as _date
        today = _date.today().isoformat()
        summ = cashbox_summary(self.con, today, today)
        bal = self.con.execute("SELECT balance FROM cashboxes WHERE id=?", (cb_id,)).fetchone()
        last_close = self.con.execute(
            "SELECT MAX(id) m FROM cash_movements WHERE cashbox_id=? AND kind='day_close' AND date(date)=?",
            (cb_id, today)).fetchone()["m"]
        already = False
        if last_close is not None:
            later = self.con.execute(
                "SELECT COUNT(*) c FROM cash_movements WHERE cashbox_id=? AND id>? AND date(date)=?",
                (cb_id, last_close, today)).fetchone()["c"]
            already = later == 0
        elif (bal["balance"] or 0) == 0 and summ["cash_in"] == 0 and summ["cash_out"] == 0:
            already = True
        if already:
            msg_info(self, "تسكير اليوم", "اليوم مسكّر أصلاً — لا توجد حركات نقدية.")
            return
        dlg = DayCloseDialog(self.con, cb_id, self)
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            res = close_day(self.con, cb_id, dlg.actual.value(), self._uid())
        except Exception as exc:  # noqa: BLE001
            msg_error(self, "خطأ", f"تعذّر تسكير اليوم: {exc}")
            return
        cur = _cur(self.con)
        deposited = _fmt(res["deposited"], cur)
        if res["diff"] == 0:
            msg_info(self, "تسكير اليوم",
                     f"تم التسكير — مطابق تماماً. تم إيداع {deposited} وتصفير الصندوق.")
        elif res["diff"] > 0:
            msg_warn(self, "تسكير اليوم",
                     f"تم التسكير — فائض {_fmt(res['diff'], cur)} قُيّد تسوية. "
                     f"تم إيداع {deposited} وتصفير الصندوق.")
        else:
            msg_warn(self, "تسكير اليوم",
                     f"تم التسكير — عجز {_fmt(abs(res['diff']), cur)} قُيّد تسوية. "
                     f"تم إيداع {deposited} وتصفير الصندوق.")
        self.refresh()

    def _on_open_shift(self):
        if not self._need_perm("cash.shift"):
            return
        open_rows = self.con.execute("SELECT id FROM shifts WHERE status='open'").fetchall()
        if open_rows:
            msg_warn(self, "وردية", "توجد وردية مفتوحة بالفعل — أغلقها أولاً.")
            return
        try:
            sid = open_shift(self.con, self._selected_cashbox_id(), self._uid())
        except Exception as exc:  # noqa: BLE001
            msg_error(self, "خطأ", f"تعذّر فتح الوردية: {exc}")
            return
        msg_info(self, "وردية", f"تم فتح الوردية رقم {sid}.")
        self.refresh()

    def _on_close_shift(self):
        if not self._need_perm("cash.shift"):
            return
        items = self.shifts_table.selectedItems()
        open_row = self.con.execute(
            "SELECT * FROM shifts WHERE status='open' ORDER BY id DESC LIMIT 1").fetchone()
        if not open_row:
            msg_info(self, "وردية", "لا توجد وردية مفتوحة.")
            return
        expected = self.con.execute("SELECT balance FROM cashboxes WHERE id=?",
                                    (open_row["cashbox_id"],)).fetchone()["balance"]
        actual, ok = input_number(
            self, "إغلاق وردية",
            f"النقد المتوقع في الصندوق: {_fmt(expected, _cur(self.con))}\nأدخل النقد الفعلي الذي تم عدّه:",
            float(expected), 0, 1e12, currency_decimals(_cur(self.con)))
        if not ok:
            return
        try:
            diff = close_shift(self.con, open_row["id"], actual, self._uid())
        except Exception as exc:  # noqa: BLE001
            msg_error(self, "خطأ", f"تعذّر إغلاق الوردية: {exc}")
            return
        if diff == 0:
            msg_info(self, "مطابقة", "الوردية مطابقة تماماً — لا يوجد فرق.")
        elif diff > 0:
            msg_warn(self, "مطابقة", f"يوجد زيادة نقدية: {_fmt(diff, _cur(self.con))}.")
        else:
            msg_warn(self, "مطابقة", f"يوجد عجز نقدي: {_fmt(abs(diff), _cur(self.con))}.")
        self.refresh()
