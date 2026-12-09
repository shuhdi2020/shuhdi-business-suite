# -*- coding: utf-8 -*-
"""معالج الإعداد الأولي: اسم المحل، العملة، الطابعة، إنشاء حساب المدير.

لا توجد كلمة مرور افتراضية: يختار المستخدم اسم المستخدم وكلمة المرور
الخاصين بحساب المدير أثناء الإعداد الأولي."""
from PySide6.QtWidgets import (QWizard, QWizardPage, QVBoxLayout, QFormLayout, QLineEdit,
                               QComboBox, QLabel)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from ..config import BASE_CURRENCY, CURRENCIES, COLORS, currency_name
from ..database import set_setting, get_setting
from ..services import create_user
from .theme import developer_credit_footer, brand_band


def _page_shell(page, content, extra=None):
    """هيكل الصفحة: شريط العلامة الكحلي كامل العرض + جسم عاجي فيه العنوان
    والوصف والمحتوى وتذييل المطور — كشاشة الدخول تماماً."""
    outer = QVBoxLayout()
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)
    outer.addWidget(brand_band())
    body = QVBoxLayout()
    body.setContentsMargins(20, 14, 20, 12)
    body.setSpacing(8)
    title, sub = page.header_widgets()
    body.addWidget(title)
    body.addWidget(sub)
    body.addLayout(content)
    if extra is not None:
        body.addWidget(extra)
    body.addStretch()
    body.addWidget(developer_credit_footer())
    outer.addLayout(body)
    page.setLayout(outer)


class _Page(QWizardPage):
    """صفحة معالج: العنوان والوصف تسميتان خاصتان أسفل الشريط (كحلي عريض
    على عاجي) — لا عنوان QWizard المدمج، لأنه يُرسم فوق الشريط الكحلي
    فيُقرأ داكناً على داكن ويُقصّ عند حواف النافذة."""

    def __init__(self, title, subtitle=""):
        super().__init__()
        self.setTitle("")
        self.setSubTitle("")
        self.setLayoutDirection(Qt.RightToLeft)
        self._title = title
        self._subtitle = subtitle

    def header_widgets(self):
        """عنوان الصفحة + وصفها — يُضافان أعلى محتوى الصفحة."""
        title = QLabel(self._title)
        title.setStyleSheet(f"font-size: 20px; font-weight: bold; color: {COLORS['navy']};")
        sub = QLabel(self._subtitle)
        sub.setStyleSheet(f"font-size: 13px; color: {COLORS['royal']};")
        return title, sub


class SetupWizard(QWizard):
    def __init__(self, con, parent=None):
        super().__init__(parent)
        self.con = con
        self.setWindowTitle("معالج الإعداد الأولي")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumSize(640, 500)
        self.setFont(QFont("Segoe UI", 12))
        # أزرار كحلية عريضة كزر الدخول — بنفس جمال شاشة الدخول
        self.setStyleSheet(f"""
            QWizard QPushButton {{ background: {COLORS['navy']}; color: white;
                font-size: 15px; font-weight: bold; border-radius: 6px;
                min-width: 96px; min-height: 38px; padding: 6px 16px; }}
            QWizard QPushButton:disabled {{ background: {COLORS['muted']}; }}
        """)
        self.setWizardStyle(QWizard.ModernStyle)

        p1 = _Page("بيانات المحل", "اسم المحل والعملة الأساسية")
        f1 = QFormLayout()
        self.store_name = QLineEdit(get_setting(con, "store_name", ""))
        self.store_name.setPlaceholderText("اختياري")
        self.currency = QComboBox()
        for code in CURRENCIES:
            self.currency.addItem(currency_name(code), code)
        _idx = self.currency.findData(get_setting(con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY)
        if _idx >= 0:
            self.currency.setCurrentIndex(_idx)
        f1.addRow("اسم المحل:", self.store_name)
        f1.addRow("العملة الأساسية:", self.currency)
        _page_shell(p1, f1)
        self.addPage(p1)

        p2 = _Page("الطابعات", "الطابعات وتذييل الفاتورة — يمكن تركها فارغة")
        f2 = QFormLayout()
        self.thermal = QLineEdit(get_setting(con, "thermal_printer", ""))
        self.a4 = QLineEdit(get_setting(con, "a4_printer", ""))
        self.footer = QLineEdit(get_setting(con, "receipt_footer", "شكراً لتعاملكم معنا"))
        f2.addRow("الطابعة الحرارية:", self.thermal)
        f2.addRow("طابعة A4:", self.a4)
        f2.addRow("تذييل الفاتورة:", self.footer)
        _page_shell(p2, f2)
        self.addPage(p2)

        p3 = _Page("حساب المدير", "لا توجد كلمة مرور افتراضية — اختر بياناتك")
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
        _page_shell(p3, f3, QLabel("احفظ اسم المستخدم وكلمة المرور في مكان آمن — لا يمكن استرجاعهما من البرنامج."))
        self.addPage(p3)

        # نصوص الأزرار عبر setButtonText حصراً — setText المباشر على الزر
        # يعيد QWizard كتابته عند تغيير الصفحة فيعود الإنجليزي.
        self.setButtonText(QWizard.FinishButton, "إنهاء الإعداد")
        self.setButtonText(QWizard.NextButton, "التالي")
        self.setButtonText(QWizard.BackButton, "السابق")
        self.setButtonText(QWizard.CommitButton, "تأكيد")
        self.setButtonText(QWizard.CancelButton, "إلغاء")

    def accept(self):
        name = self.store_name.text().strip()  # اختياري — بدون اسم إلى حين الاتفاق عليه
        # حساب المدير يُنشأ فقط إن لم يوجد أي مستخدم بعد — لا حساب افتراضي إطلاقاً
        has_users = self.con.execute("SELECT id FROM users LIMIT 1").fetchone() is not None
        username = self.admin_username.text().strip()
        password = self.admin_password.text()
        password2 = self.admin_password2.text()
        if not has_users:
            if not username:
                msg_warn(self, "بيانات ناقصة", "أدخل اسم المستخدم لحساب المدير.")
                return
            if len(password) < 6:
                msg_warn(self, "كلمة المرور", "كلمة المرور يجب أن تكون 6 أحرف على الأقل.")
                return
            if password != password2:
                msg_warn(self, "كلمة المرور", "كلمتا المرور غير متطابقتين.")
                return
            if self.con.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone():
                msg_warn(self, "اسم المستخدم", f"اسم المستخدم {username} موجود بالفعل — اختر اسماً آخر.")
                return
        try:
            set_setting(self.con, "store_name", name)
            set_setting(self.con, "base_currency", self.currency.currentData())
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
            msg_error(self, "خطأ", f"تعذّر حفظ الإعدادات: {e}")
            return
        super().accept()
