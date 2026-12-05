# -*- coding: utf-8 -*-
"""نقطة الدخول: init_db()، معالج الإعداد إن لم يكتمل، تسجيل الدخول، ثم النافذة الرئيسية. RTL كامل، بدون إنترنت."""
import sys
from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtCore import Qt
from app.config import APP_NAME  # فارغ عمداً — بدون اسم تجاري
from app.database import init_db, get_setting
from app.ui.theme import apply_theme
from app.ui.setup_wizard import SetupWizard
from app.ui.login import LoginDialog
from app.ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("TradingSystem")  # معرّف داخلي فقط، لا يظهر للمستخدم
    app.setLayoutDirection(Qt.RightToLeft)
    apply_theme(app)

    con = init_db()
    if get_setting(con, "setup_done", "0") != "1":
        wiz = SetupWizard(con)
        if wiz.exec() != QDialog.Accepted:
            return 0

    user = None
    while user is None:
        dlg = LoginDialog(con)
        if dlg.exec() != QDialog.Accepted:
            return 0
        user = dlg.user

    win = MainWindow(con, user)
    win.show()
    code = app.exec()
    # نسخ احتياطي تلقائي عند الإغلاق إن فُعّل في الإعدادات
    try:
        from app.ui.settings import auto_backup_if_enabled
        auto_backup_if_enabled(con)
    except Exception:
        pass
    return code


if __name__ == "__main__":
    sys.exit(main())
