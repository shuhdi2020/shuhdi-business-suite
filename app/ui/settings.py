# -*- coding: utf-8 -*-
"""الإعدادات — اسم المحل، العملة الأساسية والعملات وأسعار الصرف، إعدادات الطابعة
الحرارية و A4، نسخ احتياطي يدوي واستعادة، ونسخ تلقائي عند الإغلاق إن فُعّل.

النسخ الاحتياطي يستخدم VACUUM INTO (نسخة متسقة دون إغلاق قاعدة البيانات)،
ويُتحقق من سلامة النسخة عبر integrity_check قبل اعتمادها.
"""
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

try:
    from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                                   QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
                                   QFileDialog, QCheckBox, QDoubleSpinBox, QSpinBox,
                                   QScrollArea)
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
    from .theme import (has_perm, section_label, fit_table, input_number, input_text,
                          msg_error, msg_info, msg_warn, msg_confirm, pick_item)
    from .flowlayout import FlowLayout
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

    def fit_table(table, stretch_col=None):
        pass

try:
    from ..config import COLORS, BASE_CURRENCY, currency_decimals, currency_name, db_path, backup_dir
    from ..database import init_db, get_setting, set_setting
    from .printing import available_printers
except ImportError:
    from app.config import COLORS, BASE_CURRENCY, currency_decimals, currency_name, db_path, backup_dir
    from app.database import init_db, get_setting, set_setting
    from app.ui.printing import available_printers


# ---------- دوال نسخ احتياطي مستقلة عن الواجهة (يستدعيها main عند الإغلاق) ----------

def check_integrity(db_file):
    """فحص سلامة ملف قاعدة بيانات عبر sqlite3 integrity_check. تعيد True إن كانت سليمة."""
    try:
        c = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
        row = c.execute("PRAGMA integrity_check").fetchone()
        c.close()
        return row and row[0] == "ok"
    except sqlite3.Error:
        return False


def do_backup(con, dest_path):
    """نسخ احتياطي متسق عبر VACUUM INTO ثم فحص سلامة النسخة. تعيد مسار النسخة."""
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        dest.unlink()
    con.execute("VACUUM INTO ?", (str(dest),))
    if not check_integrity(dest):
        raise ValueError("فشل فحص سلامة النسخة الاحتياطية")
    return dest


def auto_backup_if_enabled(con=None):
    """إن كان النسخ التلقائي عند الإغلاق مفعّلاً في الإعدادات، ينسخ قاعدة البيانات
    إلى مجلد النسخ باسم مؤرخ. تعيد مسار النسخة أو None. تُستدعى من main.py عند الإغلاق."""
    con = con or init_db()
    if get_setting(con, "auto_backup_on_close", "0") != "1":
        return None
    folder = Path(get_setting(con, "auto_backup_dir", "") or str(backup_dir()))
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = folder / f"data_backup_{stamp}.db"
    return do_backup(con, dest)


class SettingsWidget(QWidget):
    """شاشة الإعدادات."""

    def __init__(self, con=None, user=None, parent=None):
        if not QT_AVAILABLE:
            raise RuntimeError("شاشة الإعدادات تتطلب PySide6")
        super().__init__(parent)
        self.con = con or init_db()
        self.user = user
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        # الصفحة كلها داخل منطقة تمرير عمودية بلا تمرير أفقي إطلاقاً:
        # على الشاشة الضيقة تتمدد المحتويات للأسفل بدل أن تُقص من اليمين
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        title = QLabel("الإعدادات")
        title.setStyleSheet(f"font-size:18px;font-weight:bold;color:{COLORS['navy']};")
        layout.addWidget(title)

        # ---- عام: صفان بدل صف واحد طويل — لا قص على الشاشة الضيقة ----
        # الصفوف هنا FlowLayout: تلتف للسطر التالي بدل أن تدفع المحتوى
        # أعرض من الشاشة (على ويندوز كانت الخطوط أعرض ببكسلين فظهر شريط
        # تمرير أفقي في اختبار الملاءمة — الآن يستحيل أن يحدث).
        layout.addWidget(section_label("البيانات العامة:"))
        row = FlowLayout()
        row.addWidget(QLabel("اسم المحل (اختياري):"))
        self.store_name = QLineEdit()
        row.addWidget(self.store_name)
        row.addWidget(QLabel("العملة الأساسية:"))
        self.base_currency = QComboBox()
        self.base_currency.currentIndexChanged.connect(self._on_currency_changed)
        row.addWidget(self.base_currency)
        layout.addLayout(row)
        row2 = FlowLayout()
        self.currency_decimals_label = QLabel("")
        self.currency_decimals_label.setStyleSheet(f"color:{COLORS['muted']};")
        self.currency_decimals_label.setWordWrap(True)
        row2.addWidget(self.currency_decimals_label)
        self.save_general_btn = QPushButton("حفظ البيانات العامة")
        self.save_general_btn.clicked.connect(self._on_save_general)
        row2.addWidget(self.save_general_btn)
        layout.addLayout(row2)
        layout.addWidget(QLabel("عبارة أسفل الفاتورة (تذييل الإيصال):"))
        self.receipt_footer = QLineEdit()
        layout.addWidget(self.receipt_footer)

        # ---- العملات وأسعار الصرف ----
        layout.addWidget(section_label("العملات وأسعار الصرف (يُحفظ سعر الصرف بتاريخه ويُسجَّل وقت كل معاملة):"))
        cur_row = QHBoxLayout()
        self.currencies_table = QTableWidget()
        self.currencies_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.currencies_table.setMaximumHeight(150)
        self.currencies_table.setColumnCount(3)
        self.currencies_table.setHorizontalHeaderLabels(["الكود", "الاسم", "آخر سعر صرف"])
        cur_row.addWidget(self.currencies_table)
        cur_btns = QVBoxLayout()
        self.add_currency_btn = QPushButton("إضافة عملة")
        self.add_currency_btn.clicked.connect(self._on_add_currency)
        cur_btns.addWidget(self.add_currency_btn)
        self.add_rate_btn = QPushButton("إضافة سعر صرف")
        self.add_rate_btn.clicked.connect(self._on_add_rate)
        cur_btns.addWidget(self.add_rate_btn)
        cur_btns.addStretch()
        cur_row.addLayout(cur_btns)
        layout.addLayout(cur_row)

        # ---- الطابعات ----
        layout.addWidget(section_label("الطابعات:"))
        pr_row = FlowLayout()
        pr_row.addWidget(QLabel("الطابعة الحرارية:"))
        self.thermal_printer = QComboBox()
        pr_row.addWidget(self.thermal_printer)
        pr_row.addWidget(QLabel("طابعة A4:"))
        self.a4_printer = QComboBox()
        pr_row.addWidget(self.a4_printer)
        self.save_printers_btn = QPushButton("حفظ إعدادات الطابعة")
        self.save_printers_btn.clicked.connect(self._on_save_printers)
        pr_row.addWidget(self.save_printers_btn)
        layout.addLayout(pr_row)

        # ---- إعدادات الفاتورة: حجم الورق والخط وما يظهر فيها ----
        layout.addWidget(section_label("إعدادات الفاتورة:"))
        inv_row = FlowLayout()
        inv_row.addWidget(QLabel("حجم الورق:"))
        self.invoice_size = QComboBox()
        self.invoice_size.addItem("حراري 80 مم", "thermal")
        self.invoice_size.addItem("ورقة A4", "a4")
        inv_row.addWidget(self.invoice_size)
        inv_row.addWidget(QLabel("حجم الخط:"))
        self.invoice_font = QSpinBox()
        self.invoice_font.setRange(11, 22)
        self.invoice_font.setSuffix(" نقطة")
        inv_row.addWidget(self.invoice_font)
        self.save_invoice_btn = QPushButton("حفظ إعدادات الفاتورة")
        self.save_invoice_btn.clicked.connect(self._on_save_invoice)
        inv_row.addWidget(self.save_invoice_btn)
        layout.addLayout(inv_row)
        inv_row2 = FlowLayout()
        self.invoice_show_footer = QCheckBox("إظهار التذييل أسفل الفاتورة")
        inv_row2.addWidget(self.invoice_show_footer)
        self.invoice_show_datetime = QCheckBox("إظهار تاريخ ووقت الطباعة")
        inv_row2.addWidget(self.invoice_show_datetime)
        layout.addLayout(inv_row2)

        # ---- النسخ الاحتياطي ----
        layout.addWidget(section_label("النسخ الاحتياطي والاستعادة:"))
        bk_row = FlowLayout()
        self.auto_backup = QCheckBox("نسخ احتياطي تلقائي عند إغلاق البرنامج")
        self.auto_backup.stateChanged.connect(self._on_toggle_auto_backup)
        bk_row.addWidget(self.auto_backup)
        self.backup_btn = QPushButton("نسخ احتياطي يدوي الآن")
        self.backup_btn.clicked.connect(self._on_backup)
        bk_row.addWidget(self.backup_btn)
        self.restore_btn = QPushButton("استعادة نسخة احتياطية")
        self.restore_btn.clicked.connect(self._on_restore)
        bk_row.addWidget(self.restore_btn)
        layout.addLayout(bk_row)
        self.backup_info = QLabel("")
        self.backup_info.setStyleSheet(f"color:{COLORS['muted']};")
        self.backup_info.setWordWrap(True)
        layout.addWidget(self.backup_info)
        layout.addStretch()

    def set_user(self, user):
        self.user = dict(user) if user else None
        if self.user:
            row = self.con.execute(
                "SELECT permissions FROM roles WHERE name=?", (self.user.get("role"),)).fetchone()
            if row:
                self.user["permissions"] = json.loads(row["permissions"])
        self.refresh()

    def _need_perm(self):
        if self.user and not has_perm(self.user, "settings.manage"):
            msg_warn(self, "صلاحية", "تعديل الإعدادات مقصور على المدير.")
            return False
        return True

    def refresh(self):
        self.store_name.setText(get_setting(self.con, "store_name", ""))
        self.receipt_footer.setText(get_setting(self.con, "receipt_footer", ""))
        currencies = self.con.execute("SELECT * FROM currencies ORDER BY is_base DESC, code").fetchall()
        self.base_currency.clear()
        for c in currencies:
            self.base_currency.addItem(c["name"], c["code"])
        base = get_setting(self.con, "base_currency", BASE_CURRENCY)
        idx = self.base_currency.findData(base)
        if idx >= 0:
            self.base_currency.setCurrentIndex(idx)
        self._update_decimals_label()
        # إعدادات الفاتورة الخاصة
        _inv_size = get_setting(self.con, "invoice_size", "thermal") or "thermal"
        _idx = self.invoice_size.findData(_inv_size)
        if _idx >= 0:
            self.invoice_size.setCurrentIndex(_idx)
        try:
            self.invoice_font.setValue(int(get_setting(self.con, "invoice_font", "15") or 15))
        except (TypeError, ValueError):
            self.invoice_font.setValue(15)
        self.invoice_show_footer.setChecked(
            str(get_setting(self.con, "invoice_show_footer", "1")) != "0")
        self.invoice_show_datetime.setChecked(
            str(get_setting(self.con, "invoice_show_datetime", "1")) != "0")
        self.currencies_table.setRowCount(len(currencies))
        for i, c in enumerate(currencies):
            rate = self.con.execute(
                "SELECT rate FROM exchange_rates WHERE currency=? ORDER BY date DESC, id DESC LIMIT 1",
                (c["code"],)).fetchone()
            for j, v in enumerate([c["code"], c["name"] or "",
                                   str(rate["rate"]) if rate else ("1" if c["is_base"] else "—")]):
                self.currencies_table.setItem(i, j, QTableWidgetItem(str(v)))
        fit_table(self.currencies_table, 1)
        printers = [""] + available_printers()
        for combo, key in ((self.thermal_printer, "thermal_printer"), (self.a4_printer, "a4_printer")):
            combo.clear()
            combo.addItems(printers)
            saved = get_setting(self.con, key, "")
            if saved in printers:
                combo.setCurrentText(saved)
        self.auto_backup.setChecked(get_setting(self.con, "auto_backup_on_close", "0") == "1")
        self.backup_info.setText(
            f"ملف قاعدة البيانات الحالي: {db_path()}\n"
            f"مجلد النسخ التلقائي: {get_setting(self.con, 'auto_backup_dir', '') or backup_dir()}")

    def _on_currency_changed(self):
        self._update_decimals_label()

    def _update_decimals_label(self):
        code = self.base_currency.currentData()
        if code:
            self.currency_decimals_label.setText(
                f"الخانات العشرية: {currency_decimals(code)} — تُطبق على كل المبالغ في النظام")

    # ---------- حفظ ----------
    def _on_save_general(self):
        if not self._need_perm():
            return
        name = self.store_name.text().strip()  # اختياري — بدون اسم إلى حين الاتفاق عليه
        code = self.base_currency.currentData()
        set_setting(self.con, "store_name", name)
        set_setting(self.con, "base_currency", code)
        set_setting(self.con, "receipt_footer", self.receipt_footer.text().strip())
        self.con.execute("UPDATE currencies SET is_base=0")
        self.con.execute("UPDATE currencies SET is_base=1 WHERE code=?", (code,))
        self.con.commit()
        msg_info(self, "الإعدادات", "تم حفظ البيانات العامة.")
        self.refresh()

    def _on_add_currency(self):
        if not self._need_perm():
            return
        code, ok = input_text(self, "إضافة عملة", "كود العملة:")
        if not ok or not code.strip():
            return
        code = code.strip().upper()
        name, ok = input_text(self, "إضافة عملة", "اسم العملة:")
        if not ok:
            return
        try:
            self.con.execute("INSERT INTO currencies(code,name,is_base) VALUES(?,?,0)",
                             (code, name.strip() or code))
            self.con.commit()
        except Exception as exc:  # noqa: BLE001
            msg_error(self, "خطأ", f"تعذّر إضافة العملة: {exc}")
            return
        self.refresh()

    def _on_add_rate(self):
        if not self._need_perm():
            return
        currencies = [r["code"] for r in self.con.execute(
            "SELECT code FROM currencies WHERE is_base=0 ORDER BY code")]
        if not currencies:
            msg_info(self, "سعر الصرف", "لا توجد عملات غير أساسية — أضف عملة أولاً.")
            return
        code, ok = pick_item(self, "إضافة سعر صرف", "العملة:",
                               [(currency_name(c), c) for c in currencies])
        if not ok or not code:
            return
        rate, ok = input_number(
            self, "إضافة سعر صرف", f"سعر صرف {code} مقابل العملة الأساسية:", 1.0, 0.0001, 1e12, 4)
        if not ok:
            return
        self.con.execute("INSERT INTO exchange_rates(currency,rate,date) VALUES(?,?,date('now'))",
                         (code, rate))
        self.con.commit()
        msg_info(self, "سعر الصرف", f"تم حفظ سعر صرف {currency_name(code)} = {rate} بتاريخ اليوم.")
        self.refresh()

    def _on_save_printers(self):
        if not self._need_perm():
            return
        set_setting(self.con, "thermal_printer", self.thermal_printer.currentText())
        set_setting(self.con, "a4_printer", self.a4_printer.currentText())
        msg_info(self, "الطابعات", "تم حفظ إعدادات الطابعة.")

    def _on_save_invoice(self):
        """حفظ إعدادات الفاتورة الخاصة: حجم الورق والخط وما يظهر فيها."""
        if not self._need_perm():
            return
        set_setting(self.con, "invoice_size", self.invoice_size.currentData())
        set_setting(self.con, "invoice_font", str(self.invoice_font.value()))
        set_setting(self.con, "invoice_show_footer", "1" if self.invoice_show_footer.isChecked() else "0")
        set_setting(self.con, "invoice_show_datetime", "1" if self.invoice_show_datetime.isChecked() else "0")
        self.con.commit()
        msg_info(self, "الفاتورة", "تم حفظ إعدادات الفاتورة.")

    def _on_toggle_auto_backup(self, state):
        if not self._need_perm():
            self.auto_backup.blockSignals(True)
            self.auto_backup.setChecked(not state)
            self.auto_backup.blockSignals(False)
            return
        set_setting(self.con, "auto_backup_on_close", "1" if state == Qt.Checked else "0")

    # ---------- نسخ احتياطي واستعادة ----------
    def _on_backup(self):
        default = str(backup_dir() / f"data_backup_{datetime.now():%Y%m%d_%H%M%S}.db")
        path, _ = QFileDialog.getSaveFileName(
            self, "حفظ نسخة احتياطية", default, "قاعدة بيانات (*.db)")
        if not path:
            return
        try:
            dest = do_backup(self.con, path)
        except Exception as exc:  # noqa: BLE001
            msg_error(self, "خطأ", f"تعذّر إنشاء النسخة الاحتياطية: {exc}")
            return
        msg_info(
            self, "نسخة احتياطية",
            f"تم إنشاء النسخة الاحتياطية وفحص سلامتها بنجاح:\n{dest}\n"
            "احفظها خارج مجلد البرنامج وفي مكان آمن.")

    def _on_restore(self):
        if not self._need_perm():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "اختر نسخة احتياطية للاستعادة", "", "قاعدة بيانات (*.db)")
        if not path:
            return
        if not check_integrity(path):
            msg_error(self, "استعادة", "ملف النسخة تالف أو ليس قاعدة بيانات صالحة — أُلغيت الاستعادة.")
            return
        if not msg_confirm(
                self, "استعادة",
                "سيتم استبدال قاعدة البيانات الحالية بنسخة الاستعادة.\n"
                "تأكد من وجود نسخة احتياطية من البيانات الحالية أولاً.\nمتابعة؟"):
            return
        try:
            current = db_path()
            self.con.close()
            shutil.copy2(path, current)
            if not check_integrity(current):
                raise ValueError("فشل فحص سلامة قاعدة البيانات بعد الاستعادة")
            self.con = init_db()
        except Exception as exc:  # noqa: BLE001
            msg_error(self, "خطأ", f"تعذّرت الاستعادة: {exc}")
            self.con = init_db()
            return
        msg_info(
            self, "استعادة", "تمت الاستعادة بنجاح. يُنصح بإعادة تشغيل البرنامج للتأكد من تحميل كل الشاشات للبيانات الجديدة.")
        self.refresh()
