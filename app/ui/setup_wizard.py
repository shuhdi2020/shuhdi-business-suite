# -*- coding: utf-8 -*-
"""معالج الإعداد الأولي: اسم المحل، العملة، الطابعة، إنشاء حساب المدير.

لا توجد كلمة مرور افتراضية: يختار المستخدم اسم المستخدم وكلمة المرور
الخاصين بحساب المدير أثناء الإعداد الأولي."""
from PySide6.QtWidgets import (QWizard, QWizardPage, QVBoxLayout, QFormLayout, QLineEdit,
                               QComboBox, QLabel, QMessageBox)
from PySide6.QtCore import Qt
from ..config import BASE_CURRENCY, CURRENCIES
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
        self.currency = QComboBox(); self.currency.addItems(list(CURRENCIES))
        self.currency.setCurrentText(get_setting(con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY)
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

        p3 = _Page("حساب المدير", "اختر اسم المستخدم وكلمة المرور الخاصة بك — لا توجد كلمة مرور افتراضية")
        f3 = QFormLayout()
        self.admin_name = QLineEdit("مدير النظام")
        self.admin_username = QLineEdit()
        self.admin_username.setPlaceholderText("اسم المستخدم (إلزامي)")
        self.admin_password = QLineEdit()
        self.admin_password.setEchoMode(QLineEdit.Password)
        self.admin_password.setPlaceholderText("كلمة المرور (6 أحرف على الأقل)")
        self.admin_password2 = QLineEdit()
        self.admin_password2.setEchoMode(QLineEdit.Password)
        self.admin_password2.setPlaceholderText("تأكيد كلمة المرور")
        f3.addRow("الاسم الكامل:", self.admin_name)
        f3.addRow("اسم المستخدم:", self.admin_username)
        f3.addRow("كلمة المرور:", self.admin_password)
        f3.addRow("تأكيد كلمة المرور:", self.admin_password2)
        lay3 = QVBoxLayout(); lay3.addLayout(f3)
        lay3.addWidget(QLabel("احفظ اسم المستخدم وكلمة المرور في مكان آمن — لا يمكن استرجاعهما من البرنامج."))
        p3.setLayout(lay3)
        self.addPage(p3)

        self.button(QWizard.FinishButton).setText("إنهاء الإعداد")
        self.button(QWizard.NextButton).setText("التالي")
        self.button(QWizard.BackButton).setText("السابق")
        self.button(QWizard.CancelButton).setText("إلغاء")

    def accept(self):
        name = self.store_name.text().strip()  # اختياري — بدون اسم إلى حين الاتفاق عليه
        # حساب المدير يُنشأ فقط إن لم يوجد أي مستخدم بعد — لا حساب افتراضي إطلاقاً
        has_users = self.con.execute("SELECT id FROM users LIMIT 1").fetchone() is not None
        username = self.admin_username.text().strip()
        password = self.admin_password.text()
        password2 = self.admin_password2.text()
        if not has_users:
            if not username:
                QMessageBox.warning(self, "بيانات ناقصة", "أدخل اسم المستخدم لحساب المدير.")
                return
            if len(password) < 6:
                QMessageBox.warning(self, "كلمة المرور", "كلمة المرور يجب أن تكون 6 أحرف على الأقل.")
                return
            if password != password2:
                QMessageBox.warning(self, "كلمة المرور", "كلمتا المرور غير متطابقتين.")
                return
            if self.con.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone():
                QMessageBox.warning(self, "اسم المستخدم", f"اسم المستخدم {username} موجود بالفعل — اختر اسماً آخر.")
                return
        try:
            set_setting(self.con, "store_name", name)
            set_setting(self.con, "base_currency", self.currency.currentText())
            set_setting(self.con, "thermal_printer", self.thermal.text().strip())
            set_setting(self.con, "a4_printer", self.a4.text().strip())
            set_setting(self.con, "receipt_footer", self.footer.text().strip())
            if not has_users:
                create_user(self.con, username, password,
                            self.admin_name.text().strip() or "مدير النظام",
                            "admin", must_change=0)
                self.con.commit()
            set_setting(self.con, "setup_done", "1")
        except Exception as e:
            QMessageBox.critical(self, "خطأ", f"تعذّر حفظ الإعدادات: {e}")
            return
        super().accept()
