# -*- coding: utf-8 -*-
"""معالج الإعداد الأولي: اسم المحل، العملة، الطابعة، إنشاء المدير admin/admin123."""
from PySide6.QtWidgets import (QWizard, QWizardPage, QVBoxLayout, QFormLayout, QLineEdit,
                               QComboBox, QLabel, QMessageBox)
from PySide6.QtCore import Qt
from ..database import set_setting, get_setting
from ..services import create_user


class _Page(QWizardPage):
    def __init__(self, title, subtitle=""):
        super().__init__()
        self.setTitle(title)
        self.setSubTitle(subtitle)
        self.setLayoutDirection(Qt.RightToLeft)


class SetupWizard(QWizard):
    def __init__(self, con, parent=None):
        super().__init__(parent)
        self.con = con
        self.setWindowTitle("معالج الإعداد الأولي")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumSize(520, 420)

        p1 = _Page("بيانات المحل", "اسم المحل والعملة الأساسية")
        f1 = QFormLayout()
        self.store_name = QLineEdit(get_setting(con, "store_name", ""))
        self.store_name.setPlaceholderText("اختياري — يُترك فارغاً إلى حين الاتفاق على الاسم")
        self.currency = QComboBox(); self.currency.addItems(["LYD", "USD", "EUR"])
        self.currency.setCurrentText(get_setting(con, "base_currency", "LYD") or "LYD")
        f1.addRow("اسم المحل:", self.store_name)
        f1.addRow("العملة الأساسية:", self.currency)
        p1.setLayout(f1)
        self.addPage(p1)

        p2 = _Page("الطابعات", "أسماء الطابعات كما تظهر في النظام (يمكن تركها فارغة وإكمالها لاحقاً من الإعدادات)")
        f2 = QFormLayout()
        self.thermal = QLineEdit(get_setting(con, "thermal_printer", ""))
        self.a4 = QLineEdit(get_setting(con, "a4_printer", ""))
        self.footer = QLineEdit(get_setting(con, "receipt_footer", "شكراً لتعاملكم معنا"))
        f2.addRow("الطابعة الحرارية:", self.thermal)
        f2.addRow("طابعة A4:", self.a4)
        f2.addRow("تذييل الفاتورة:", self.footer)
        p2.setLayout(f2)
        self.addPage(p2)

        p3 = _Page("حساب المدير", "سيُنشأ حساب المدير admin وسيُجبر على تغيير كلمة المرور عند أول دخول")
        f3 = QFormLayout()
        self.admin_name = QLineEdit("مدير النظام")
        info = QLabel("اسم المستخدم: admin\nكلمة المرور الافتراضية: admin123\n(تُغيَّر إجبارياً عند أول دخول)")
        f3.addRow("الاسم الكامل:", self.admin_name)
        lay3 = QVBoxLayout(); lay3.addLayout(f3); lay3.addWidget(info)
        p3.setLayout(lay3)
        self.addPage(p3)

        self.button(QWizard.FinishButton).setText("إنهاء الإعداد")
        self.button(QWizard.NextButton).setText("التالي")
        self.button(QWizard.BackButton).setText("السابق")
        self.button(QWizard.CancelButton).setText("إلغاء")

    def accept(self):
        name = self.store_name.text().strip()  # اختياري — بدون اسم إلى حين الاتفاق عليه
        try:
            set_setting(self.con, "store_name", name)
            set_setting(self.con, "base_currency", self.currency.currentText())
            set_setting(self.con, "thermal_printer", self.thermal.text().strip())
            set_setting(self.con, "a4_printer", self.a4.text().strip())
            set_setting(self.con, "receipt_footer", self.footer.text().strip())
            existing = self.con.execute("SELECT id FROM users WHERE username='admin'").fetchone()
            if not existing:
                create_user(self.con, "admin", "admin123", self.admin_name.text().strip() or "مدير النظام",
                            "admin", must_change=1)
                self.con.commit()
            set_setting(self.con, "setup_done", "1")
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذّر حفظ الإعدادات: {e}")
            return
        super().accept()
