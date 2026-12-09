# -*- coding: utf-8 -*-
"""شاشة تسجيل الدخول + إجبار تغيير كلمة المرور عند must_change_password=1."""
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QMessageBox, QFormLayout)
from PySide6.QtCore import Qt
from ..config import COLORS, APP_NAME_AR
from ..services import check_pw, hash_pw


class ChangePasswordDialog(QDialog):
    def __init__(self, con, user, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        self.setWindowTitle("تغيير كلمة المرور")
        self.setFixedSize(380, 260)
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

    def _save(self):
        a, b = self.new1.text(), self.new2.text()
        if len(a) < 6:
            QMessageBox.warning(self, "خطأ", "كلمة المرور يجب أن تكون 6 أحرف على الأقل.")
            return
        if a != b:
            QMessageBox.warning(self, "خطأ", "كلمتا المرور غير متطابقتين.")
            return
        self.con.execute("UPDATE users SET password_hash=?, must_change_password=0 WHERE id=?",
                         (hash_pw(a), self.user["id"]))
        self.con.commit()
        self.user["must_change_password"] = 0
        self.accept()


class LoginDialog(QDialog):
    def __init__(self, con, parent=None):
        super().__init__(parent)
        self.con = con
        self.user = None
        self.setWindowTitle("تسجيل الدخول")
        self.setFixedSize(420, 480)
        self.setLayoutDirection(Qt.RightToLeft)
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        brand = QLabel(APP_NAME_AR)
        brand.setAlignment(Qt.AlignCenter)
        brand.setStyleSheet(f"font-size: 40px; font-weight: bold; color: {COLORS['navy']};")
        lay.addWidget(brand)
        dev = QLabel('تطوير وتصميم: شُهدي حيدر — الدعم الفني: '
                     '<a href="https://wa.me/249928251520">0928251520</a>')
        dev.setAlignment(Qt.AlignCenter)
        dev.setOpenExternalLinks(True)
        dev.setStyleSheet(f"font-size: 13px; color: {COLORS['muted']};")
        lay.addWidget(dev)
        title = QLabel("تسجيل الدخول"); title.setObjectName("title"); title.setAlignment(Qt.AlignCenter)
        lay.addWidget(title)
        sub = QLabel("سجّل الدخول للمتابعة"); sub.setAlignment(Qt.AlignCenter)
        lay.addWidget(sub)
        form = QFormLayout()
        self.username = QLineEdit(); self.username.setPlaceholderText("اسم المستخدم")
        self.password = QLineEdit(); self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("كلمة المرور")
        self.password.returnPressed.connect(self._login)
        form.addRow("اسم المستخدم:", self.username)
        form.addRow("كلمة المرور:", self.password)
        lay.addLayout(form)
        btn = QPushButton("دخول"); btn.setObjectName("gold"); btn.clicked.connect(self._login)
        lay.addWidget(btn)
        lay.addStretch()
        self.username.setFocus()

    def _login(self):
        name, pw = self.username.text().strip(), self.password.text()
        if not name or not pw:
            QMessageBox.warning(self, "خطأ", "أدخل اسم المستخدم وكلمة المرور.")
            return
        row = self.con.execute("SELECT * FROM users WHERE username=? AND active=1", (name,)).fetchone()
        if not row or not check_pw(pw, row["password_hash"]):
            QMessageBox.warning(self, "خطأ", "اسم المستخدم أو كلمة المرور غير صحيح.")
            return
        self.user = dict(row)
        if self.user.get("must_change_password"):
            dlg = ChangePasswordDialog(self.con, self.user, self)
            if dlg.exec() != QDialog.Accepted:
                self.user = None
                return
        self.accept()
