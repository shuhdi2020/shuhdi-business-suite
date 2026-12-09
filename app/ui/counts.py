# -*- coding: utf-8 -*-
"""إدارة الجرد — إنشاء جرد بأنواعه، إدخال الكمية الفعلية، مراجعة الفروقات،
الاعتماد عبر services.approve_inventory_count فقط (لا تعديل أرصدة قبل الاعتماد)،
وتقرير نهائي قابل للطباعة.

ملاحظة: الكميات الفعلية المدخلة مسودة في ذاكرة الشاشة حتى الاعتماد؛
الاعتماد هو ما يثبّتها ويعدّل الأرصدة ويقيّد الفروقات.
"""
import json

try:
    from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                                   QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
                                   QDialog, QDialogButtonBox, QListWidget,
                                   QListWidgetItem, QAbstractItemView)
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
    from .theme import (has_perm, section_label, align_numbers, fit_table, msg_error,
                          msg_info, msg_warn, msg_confirm, arabic_button_box, fmt_qty)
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

    def section_label(text):
        from PySide6.QtWidgets import QLabel
        return QLabel(text)

    def align_numbers(table, cols):
        pass

    def fit_table(table, stretch_col=None):
        pass

try:
    from ..config import COLORS, BASE_CURRENCY, currency_decimals, count_status_name
    from ..database import init_db, get_setting
    from ..services import create_inventory_count, approve_inventory_count
    from .printing import table_html, print_html
except ImportError:
    from app.config import COLORS, BASE_CURRENCY, currency_decimals, count_status_name
    from app.database import init_db, get_setting
    from app.services import create_inventory_count, approve_inventory_count
    from app.ui.printing import table_html, print_html

COUNT_KINDS = ["يومي", "شهري", "ربع سنوي", "نصف سنوي", "سنوي", "مفاجئ",
               "حسب صنف", "تصنيف", "شامل"]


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


class _CreateCountDialog(QDialog):
    """حوار إنشاء جرد: النوع + النطاق (شامل / أصناف محددة / تصنيف)."""

    def __init__(self, con, parent=None):
        super().__init__(parent)
        self.con = con
        self.setWindowTitle("إنشاء جرد جديد")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("نوع الجرد:"))
        self.kind_combo = QComboBox()
        self.kind_combo.addItems(COUNT_KINDS)
        self.kind_combo.currentTextChanged.connect(self._on_kind_changed)
        layout.addWidget(self.kind_combo)
        layout.addWidget(QLabel("النطاق:"))
        self.scope_combo = QComboBox()
        self.scope_combo.addItems(["شامل — كل الأصناف النشطة", "حسب صنف — اختيار أصناف",
                                   "حسب تصنيف"])
        self.scope_combo.currentTextChanged.connect(self._on_scope_changed)
        layout.addWidget(self.scope_combo)
        self.category_combo = QComboBox()
        for row in con.execute("SELECT id, name FROM categories ORDER BY name"):
            self.category_combo.addItem(row["name"], row["id"])
        self.category_combo.hide()
        layout.addWidget(self.category_combo)
        self.products_list = QListWidget()
        self.products_list.setSelectionMode(QAbstractItemView.MultiSelection)
        for row in con.execute("SELECT id, name, qty FROM products WHERE active=1 ORDER BY name"):
            item = QListWidgetItem(f"{row['name']} — الكمية: {row['qty']}")
            item.setData(Qt.UserRole, row["id"])
            item.setCheckState(Qt.Unchecked)
            self.products_list.addItem(item)
        self.products_list.hide()
        layout.addWidget(self.products_list)
        self.note_edit = QLineEdit()
        self.note_edit.setPlaceholderText("ملاحظة (اختياري)")
        self.note_edit.returnPressed.connect(self.accept)
        layout.addWidget(self.note_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        arabic_button_box(buttons, ok_text="إنشاء")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_kind_changed(self, kind):
        if kind == "حسب صنف":
            self.scope_combo.setCurrentIndex(1)
        elif kind == "تصنيف":
            self.scope_combo.setCurrentIndex(2)
        elif kind == "شامل":
            self.scope_combo.setCurrentIndex(0)

    def _on_scope_changed(self, _text):
        idx = self.scope_combo.currentIndex()
        self.products_list.setVisible(idx == 1)
        self.category_combo.setVisible(idx == 2)

    def selected_product_ids(self):
        idx = self.scope_combo.currentIndex()
        if idx == 0:
            return [r["id"] for r in self.con.execute(
                "SELECT id FROM products WHERE active=1")]
        if idx == 1:
            return [self.products_list.item(i).data(Qt.UserRole)
                    for i in range(self.products_list.count())
                    if self.products_list.item(i).checkState() == Qt.Checked]
        cat_id = self.category_combo.currentData()
        return [r["id"] for r in self.con.execute(
            "SELECT id FROM products WHERE active=1 AND category_id=?", (cat_id,))]


class CountsWidget(QWidget):
    """قسم إدارة الجرد المستقل."""

    def __init__(self, con=None, user=None, parent=None):
        if not QT_AVAILABLE:
            raise RuntimeError("إدارة الجرد تتطلب PySide6")
        super().__init__(parent)
        self.con = con or init_db()
        self.user = user
        self.current_count_id = None
        self._lines = []          # صفوف الجرد الحالي (dict)
        self._actuals = {}        # {product_id: actual_qty} مسودة حتى الاعتماد
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)
        title = QLabel("إدارة الجرد")
        title.setStyleSheet(f"font-size:18px;font-weight:bold;color:{COLORS['navy']};")
        layout.addWidget(title)

        bar = QHBoxLayout()
        self.new_btn = QPushButton("إنشاء جرد جديد")
        self.new_btn.clicked.connect(self._on_create)
        bar.addWidget(self.new_btn)
        self.approve_btn = QPushButton("حفظ الجرد")
        self.approve_btn.setObjectName("gold")
        self.approve_btn.clicked.connect(self._on_approve)
        bar.addWidget(self.approve_btn)
        self.print_btn = QPushButton("طباعة التقرير النهائي")
        self.print_btn.clicked.connect(self._on_print)
        bar.addWidget(self.print_btn)
        self.refresh_btn = QPushButton("تحديث")
        self.refresh_btn.clicked.connect(self.refresh)
        bar.addWidget(self.refresh_btn)
        bar.addStretch()
        layout.addLayout(bar)

        layout.addWidget(section_label("عمليات الجرد:"))
        self.counts_table = QTableWidget()
        self.counts_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.counts_table.setColumnCount(6)
        self.counts_table.setHorizontalHeaderLabels(
            ["رقم الجرد", "النوع", "تاريخ البداية", "تاريخ النهاية", "الحالة", "المنشئ"])
        self.counts_table.setMaximumHeight(260)
        fit_table(self.counts_table, 5)
        self.counts_table.itemSelectionChanged.connect(self._on_count_selected)
        layout.addWidget(self.counts_table)

        layout.addWidget(section_label("تفاصيل الجرد — أدخل الكمية الفعلية في عمود «الفعلي»:"))
        self.lines_table = QTableWidget()
        self.lines_table.setColumnCount(6)
        self.lines_table.setHorizontalHeaderLabels(
            ["الصنف", "الكمية الدفترية (مجمّدة)", "الكمية الفعلية", "الفرق", "قيمة الفرق", "متوسط التكلفة"])
        self.lines_table.setMaximumHeight(300)
        fit_table(self.lines_table, 0)
        self.lines_table.cellChanged.connect(self._on_actual_edited)
        layout.addWidget(self.lines_table)
        self.summary_label = QLabel("")
        self.summary_label.setStyleSheet(f"color:{COLORS['muted']};")
        layout.addWidget(self.summary_label)

    def set_user(self, user):
        self.user = dict(user) if user else None
        if self.user:
            row = self.con.execute(
                "SELECT permissions FROM roles WHERE name=?", (self.user.get("role"),)).fetchone()
            if row:
                self.user["permissions"] = json.loads(row["permissions"])
        self.refresh()

    def refresh(self):
        rows = self.con.execute(
            """SELECT c.*, COALESCE(u.full_name, u.username, '') AS creator
               FROM inventory_counts c LEFT JOIN users u ON u.id=c.created_by
               ORDER BY c.id DESC""").fetchall()
        self.counts_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, v in enumerate([r["number"], r["kind"], r["start_date"] or "",
                                   r["end_date"] or "", count_status_name(r["status"]), r["creator"]]):
                self.counts_table.setItem(i, j, QTableWidgetItem(str(v)))
        fit_table(self.counts_table, 5)
        if self.current_count_id:
            self._load_lines(self.current_count_id)

    # ---------- إنشاء ----------
    def _on_create(self):
        if self.user and not has_perm(self.user, "counts.create"):
            msg_warn(self, "صلاحية", "ليس لديك صلاحية إنشاء جرد.")
            return
        dlg = _CreateCountDialog(self.con, self)
        if dlg.exec() != QDialog.Accepted:
            return
        product_ids = dlg.selected_product_ids()
        if not product_ids:
            msg_warn(self, "الجرد", "لم يتم اختيار أي صنف للجرد.")
            return
        kind = dlg.kind_combo.currentText()
        try:
            cid, number = create_inventory_count(
                self.con, kind, product_ids, self.user.get("id") if self.user else None)
        except Exception as exc:  # noqa: BLE001
            msg_error(self, "خطأ", f"تعذّر إنشاء الجرد: {exc}")
            return
        if dlg.note_edit.text().strip():
            self.con.execute("UPDATE inventory_counts SET note=? WHERE id=?",
                             (dlg.note_edit.text().strip(), cid))
            self.con.commit()
        msg_info(
            self, "الجرد", f"تم إنشاء الجرد {number} ({len(product_ids)} صنفاً) — "
                           "اكتب الكمية الفعلية بجانب كل صنف ثم اضغط «حفظ الجرد».")
        self.current_count_id = cid
        self.refresh()

    # ---------- التفاصيل والمسودة ----------
    def _on_count_selected(self):
        items = self.counts_table.selectedItems()
        if not items:
            return
        number = items[0].text()
        row = self.con.execute("SELECT id FROM inventory_counts WHERE number=?", (number,)).fetchone()
        if row:
            self.current_count_id = row["id"]
            self._load_lines(self.current_count_id)

    def _load_lines(self, count_id):
        self._lines = [dict(r) for r in self.con.execute(
            """SELECT l.*, p.name, p.avg_cost FROM inventory_count_lines l
               JOIN products p ON p.id=l.product_id WHERE l.count_id=? ORDER BY p.name""",
            (count_id,))]
        count = self.con.execute("SELECT status FROM inventory_counts WHERE id=?", (count_id,)).fetchone()
        approved = count and count["status"] == "approved"
        # المسودة: من الجدول إن كان الجرد معتمداً (قيم مثبتة) وإلا من إدخال المستخدم
        self._actuals = {}
        for ln in self._lines:
            self._actuals[ln["product_id"]] = ln["actual_qty"] if approved else ln["book_qty"]
        self.lines_table.blockSignals(True)
        self.lines_table.setRowCount(len(self._lines))
        for i, ln in enumerate(self._lines):
            actual = self._actuals[ln["product_id"]]
            diff = round(actual - ln["book_qty"], 3)
            diff_value = round(diff * (ln["avg_cost"] or 0), 3)
            values = [ln["name"], fmt_qty(ln["book_qty"]), fmt_qty(actual), fmt_qty(diff),
                      _fmt(diff_value, _cur(self.con)), _fmt(ln["avg_cost"], _cur(self.con))]
            for j, v in enumerate(values):
                item = QTableWidgetItem(v)
                if j != 2 or approved:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.lines_table.setItem(i, j, item)
        self.lines_table.blockSignals(False)
        fit_table(self.lines_table, 0)
        align_numbers(self.lines_table, (1, 2, 3, 4, 5))
        self._update_summary()

    def _on_actual_edited(self, row, col):
        if col != 2 or row >= len(self._lines):
            return
        item = self.lines_table.item(row, col)
        try:
            actual = float(item.text())
            if actual < 0:
                raise ValueError
        except ValueError:
            msg_warn(self, "الكمية", "الكمية الفعلية يجب أن تكون رقماً غير سالب.")
            # تُستعاد الخانة المُعدَّلة وحدها فقط — لا إعادة تحميل الصفحة
            # كلها، لأنها تمسح مسودة الكميات الفعلية المدخلة لباقي الأصناف.
            ln = self._lines[row]
            self.lines_table.blockSignals(True)
            self.lines_table.setItem(row, col, QTableWidgetItem(
                fmt_qty(self._actuals.get(ln["product_id"], ln["book_qty"]))))
            self.lines_table.blockSignals(False)
            return
        ln = self._lines[row]
        self._actuals[ln["product_id"]] = actual
        diff = round(actual - ln["book_qty"], 3)
        diff_value = round(diff * (ln["avg_cost"] or 0), 3)
        self.lines_table.blockSignals(True)
        self.lines_table.setItem(row, 3, QTableWidgetItem(str(diff)))
        self.lines_table.setItem(row, 4, QTableWidgetItem(_fmt(diff_value, _cur(self.con))))
        self.lines_table.blockSignals(False)
        self._update_summary()

    def _update_summary(self):
        total_diff = sum(round(self._actuals.get(ln["product_id"], ln["book_qty"]) - ln["book_qty"], 3)
                         for ln in self._lines)
        total_value = sum(round((self._actuals.get(ln["product_id"], ln["book_qty"]) - ln["book_qty"]) * (ln["avg_cost"] or 0), 3)
                          for ln in self._lines)
        self.summary_label.setText(
            f"إجمالي الفرق: {total_diff} | قيمة الفرق: {_fmt(total_value, _cur(self.con))} "
            f"| عدد الأصناف: {len(self._lines)}")

    # ---------- الاعتماد ----------
    def _on_approve(self):
        if not self.current_count_id:
            msg_info(self, "الجرد", "اختر جرداً من القائمة أولاً.")
            return
        if self.user and not has_perm(self.user, "counts.approve"):
            msg_warn(self, "صلاحية", "ليس لديك صلاحية اعتماد الجرد.")
            return
        count = self.con.execute("SELECT * FROM inventory_counts WHERE id=?",
                                 (self.current_count_id,)).fetchone()
        if not count:
            return
        if count["status"] == "approved":
            msg_info(self, "الجرد", "هذا الجرد معتمد مسبقاً ولا يمكن تعديله.")
            return
        diffs = [(ln["name"], round(self._actuals.get(ln["product_id"], ln["book_qty"]) - ln["book_qty"], 3))
                 for ln in self._lines]
        changed = [f"{n}: {d:+}" for n, d in diffs if d]
        msg = ("حفظ الجرد يعدّل الأرصدة نهائياً — راجع الفروقات أولاً:\n"
               + ("\n".join(changed) if changed else "لا توجد فروقات."))
        if not msg_confirm(self, "اعتماد الجرد", msg):
            return
        try:
            approve_inventory_count(self.con, self.current_count_id, dict(self._actuals),
                                    self.user.get("id") if self.user else None)
        except Exception as exc:  # noqa: BLE001
            msg_error(self, "خطأ", f"تعذّر اعتماد الجرد: {exc}")
            return
        msg_info(self, "الجرد", "تم اعتماد الجرد وتسوية الفروقات في المخزون والقيود.")
        self.refresh()

    # ---------- طباعة التقرير النهائي ----------
    def _on_print(self):
        if not self.current_count_id:
            msg_info(self, "طباعة", "اختر جرداً من القائمة أولاً.")
            return
        count = self.con.execute("SELECT * FROM inventory_counts WHERE id=?",
                                 (self.current_count_id,)).fetchone()
        headers = ["الصنف", "الكمية الدفترية", "الكمية الفعلية", "الفرق", "قيمة الفرق"]
        rows = []
        for ln in self._lines:
            actual = self._actuals.get(ln["product_id"], ln["book_qty"])
            diff = round(actual - ln["book_qty"], 3)
            rows.append([ln["name"], fmt_qty(ln["book_qty"]), fmt_qty(actual), fmt_qty(diff),
                         _fmt(round(diff * (ln["avg_cost"] or 0), 3), _cur(self.con))])
        totals = {"الحالة": count["status"], "النوع": count["kind"]}
        html_doc = table_html(f"تقرير جرد {count['number']}", headers, rows,
                              period=f"{count['start_date'] or ''} إلى {count['end_date'] or ''}",
                              totals=totals)
        try:
            print_html(self, html_doc, printer_name=get_setting(self.con, "a4_printer", "") or None)
        except RuntimeError as exc:
            msg_warn(self, "الطباعة", str(exc))
