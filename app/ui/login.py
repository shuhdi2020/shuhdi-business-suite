# -*- coding: utf-8 -*-
"""شاشة تسجيل الدخول + إجبار تغيير كلمة المرور عند must_change_password=1."""
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QLineEdit,
                               QPushButton, QFormLayout)
from PySide6.QtCore import Qt
from ..config import COLORS
from ..services import check_pw, hash_pw
from .theme import developer_credit_compact, chain_enter, msg_warn, brand_band


class ChangePasswordDialog(QDialog):
    def __init__(self, con, user, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        self.setWindowTitle("تغيير كلمة المرور")
        # العرض 450: الصفوف تحتاج 413 كحد أدنى (التسمية + خانة كلمة المرور)،
        # و380 السابقة كانت أضيق من المحتوى فتضغط الخانات.
        self.resize(450, 280)
        self.setMinimumSize(420, 240)  # قابلة لتغيير الحجم — لا حجم ثابت
        self.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("يجب تغيير كلمة المرور قبل الدخول (أول دخول أو إعادة تعيين)."))
        form = QFormLayout()
        self.new1 = QLineEdit(); self.new1.setEchoMode(QLineEdit.Password)
        self.new2 = QLineEdit(); self.new2.setEchoMode(QLineEdit.Password)
        form.addRow("كلمة المرور الجديدة:", self.new1)
        form.addRow("تأكيد كلمة المرور:", self.new2)
        lay.addLayout(form)
        btn = QPushButton("حفظ والدخول"); btn.setObjectName("gold")
        btn.clicked.connect(self._save)
        lay.addWidget(btn)
        # Enter: الجديدة → التأكيد → الحفظ
        chain_enter([self.new1, self.new2], final=self._save)

    def _save(self):
        a, b = self.new1.text(), self.new2.text()
        if len(a) < 6:
            msg_warn(self, "خطأ", "كلمة المرور يجب أن تكون 6 أحرف على الأقل.")
            return
        if a != b:
            msg_warn(self, "خطأ", "كلمتا المرور غير متطابقتين.")
            return
        self.con.execute("UPDATE users SET password_hash=?, must_change_password=0 WHERE id=?",
                         (hash_pw(a), self.user["id"]))
        self.con.commit()
        self.user["must_change_password"] = 0
        self.accept()


class LoginDialog(QDialog):
    """شاشة الدخول — شريط كحلي بهوية «التاجر»، عنوان واحد فقط، حقول بتسميات
    فوقها، زر دخول كحلي، وشريط كحلي بارز في الأسفل باسم المطور والرقم.
    بلا أي نص زائد."""

    def __init__(self, con, parent=None):
        super().__init__(parent)
        self.con = con
        self.user = None
        self.setWindowTitle("تسجيل الدخول")
        self.resize(400, 540)
        self.setMinimumSize(360, 500)  # قابلة لتغيير الحجم — لا حجم ثابت
        self.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        # شريط علوي كحلي: الاسم + الوصف — نفس شريط معالج الإعداد
        lay.addWidget(brand_band())
        # الجسم: عنوان واحد + الحقول + زر الدخول
        body = QVBoxLayout()
        body.setContentsMargins(28, 22, 28, 12)
        body.setSpacing(8)
        title = QLabel("تسجيل الدخول")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(f"font-size: 22px; font-weight: bold; color: {COLORS['navy']};")
        body.addWidget(title)
        user_lbl = QLabel("اسم المستخدم")
        user_lbl.setStyleSheet(f"font-size: 15px; font-weight: bold; color: {COLORS['navy']};")
        body.addWidget(user_lbl)
        self.username = QLineEdit()
        self.username.setMinimumHeight(44)
        body.addWidget(self.username)
        pw_lbl = QLabel("كلمة المرور")
        pw_lbl.setStyleSheet(f"font-size: 15px; font-weight: bold; color: {COLORS['navy']};")
        body.addWidget(pw_lbl)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setMinimumHeight(44)
        body.addWidget(self.password)
        btn = QPushButton("دخول")
        btn.setMinimumHeight(48)
        btn.setStyleSheet(f"background: {COLORS['navy']}; color: white; font-size: 18px; "
                          "font-weight: bold; border-radius: 6px;")
        btn.clicked.connect(self._login)
        body.addWidget(btn)
        body.addStretch()
        lay.addLayout(body)
        # شريط المصمم الكحلي البارز في الأسفل — الاسم والرقم ظاهران بقوة
        lay.addWidget(developer_credit_compact())
        # Enter: اسم المستخدم → كلمة المرور → الدخول — بلا فأرة
        chain_enter([self.username, self.password], final=self._login)
        self.username.setFocus()

    def _login(self):
        name, pw = self.username.text().strip(), self.password.text()
        if not name or not pw:
            msg_warn(self, "خطأ", "أدخل اسم المستخدم وكلمة المرور.")
            return
        row = self.con.execute("SELECT * FROM users WHERE username=? AND active=1", (name,)).fetchone()
        if not row or not check_pw(pw, row["password_hash"]):
            msg_warn(self, "خطأ", "اسم المستخدم أو كلمة المرور غير صحيح.")
            return
        self.user = dict(row)
        if self.user.get("must_change_password"):
            dlg = ChangePasswordDialog(self.con, self.user, self)
            if dlg.exec() != QDialog.Accepted:
                self.user = None
                return
        self.accept()
