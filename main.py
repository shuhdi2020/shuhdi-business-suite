# -*- coding: utf-8 -*-
"""نقطة الدخول: init_db()، معالج الإعداد إن لم يكتمل، تسجيل الدخول، ثم النافذة الرئيسية. RTL كامل، بدون إنترنت.

وضع إضافي: --smoke-test — يبني النافذة الرئيسية وكل صفحاتها الإحدى عشرة
ونافذة البيع المستقلة دون معالج إعداد أو تسجيل دخول أو لمس قاعدة البيانات الحقيقية، لاختبار
الـ EXE المبني نفسه على جهاز البناء (يفشل إن غابت أي صفحة من الـ EXE)."""
import sys
from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from app.config import APP_NAME  # فارغ عمداً — بدون اسم تجاري
from app.database import init_db, get_setting
from app.ui.theme import apply_theme, install_qt_arabic
from app.ui.setup_wizard import SetupWizard
from app.ui.login import LoginDialog
from app.ui.main_window import MainWindow


def _smoke_test():
    """اختبار دخان للـ EXE المبني: يبني كل الصفحات ويتحقق منها دون أي واجهة
    تفاعلية. يُشغَّل: Tajer.exe --smoke-test (مع QT_QPA_PLATFORM=offscreen).
    يعيد 0 ويطبع «SMOKE OK: 10 pages» عند النجاح، أو 1 عند أي فشل.
    لا يلمس قاعدة البيانات الحقيقية (ذاكرة فقط) ولا الشبكة، ولا يعرض أي حوار.
    يكتب السجل أيضاً في ملف مؤقت %TEMP%/Tajer-smoke-test.log لأن
    الـ EXE بلا نافذة طرفية (console=False) فلا يظهر stdout."""
    import os
    import tempfile
    import traceback
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    # طرفية البناء على Windows ترميزها cp1252 ولا تستطيع ترميز العربية —
    # أعد ضبط دفقي الطرفية إلى UTF-8 حتى لا تقتل طباعة السطور الاختبار أبداً
    # (ملف السجل UTF-8 هو مصدر الحقيقة). محمي: الـ EXE بلا نافذة طرفية
    # قد لا يكون له دفق طرفية أصلاً (None).
    for _stream in (sys.stdout, sys.stderr):
        try:
            if _stream is not None:
                _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    log_path = os.path.join(tempfile.gettempdir(), "Tajer-smoke-test.log")
    log = open(log_path, "w", encoding="utf-8")

    def emit(line):
        log.write(line + "\n")
        log.flush()
        # طباعة الطرفية جهدٌ إضافي فقط: أي فشل في ترميزها لا يقتل الاختبار.
        try:
            print(line, flush=True)
        except Exception:
            pass

    try:
        from PySide6.QtWidgets import QMessageBox
        from PySide6.QtCore import QObject
        from app import services as s
        from app.ui.main_window import MainWindow as _MainWindow

        app = QApplication.instance() or QApplication(["smoke-test"])
        app.setApplicationName("Tajer")  # معرّف داخلي فقط، لا يظهر للمستخدم
        app.setLayoutDirection(Qt.RightToLeft)
        apply_theme(app)

        # الحوارات المنبثقة تحجب التنفيذ حتى في offscreen؛ استبدالها بنسخ صامتة
        # أثناء الاختبار فقط (كما في tests/test_screens.py).
        orig = {}
        for name in ("information", "warning", "critical"):
            orig[name] = getattr(QMessageBox, name)
            setattr(QMessageBox, name, staticmethod(lambda *a, **k: None))
        orig["question"] = QMessageBox.question
        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

        try:
            con = init_db(":memory:")
            s.create_user(con, "admin", "admin123", "مدير النظام", "admin", must_change=0)
            con.commit()
            s.create_product(con, "صابون سائل", barcode="2088",
                             purchase_price=100, sale_price=150, qty=10)
            admin = {"id": 1, "username": "admin", "full_name": "مدير النظام",
                     "role": "admin", "permissions": ["*"]}

            win = _MainWindow(con, admin)
            if win.stack.count() != 10:
                raise RuntimeError(
                    f"عدد الصفحات stack={win.stack.count()} وليس 10")
            if len(win._order) != 10:
                raise RuntimeError(f"ترتيب الصفحات {len(win._order)} وليس 10 صفحات")

            bad_words = ("قيد التطوير", "SHUHDI", "شُهدي", "دلفي")
            for i, title in enumerate(win._order):
                page = win.pages[title]
                if page is None:
                    raise RuntimeError(f"الصفحة مفقودة: {title}")
                if "Placeholder" in type(page).__name__:
                    raise RuntimeError(f"صفحة بديلة بدل {title}")
                win.show_page(title)
                app.processEvents()
                page.refresh()  # أي استثناء هنا = فشل (لا يُبتلع كما في _switch)
                app.processEvents()
                texts = [title]
                for w in page.findChildren(QObject):
                    try:
                        texts.append(w.text())
                    except Exception:
                        pass
                    try:
                        texts.append(w.windowTitle())
                    except Exception:
                        pass
                joined = " ".join(t for t in texts if isinstance(t, str))
                for bad in bad_words:
                    if bad in joined:
                        raise RuntimeError(f"نص ممنوع «{bad}» في صفحة {title}")
                emit(f"SMOKE OK: {title} ({type(page).__name__})")
            # نافذة البيع المستقلة: تُبنى وتُفتح وتُغلق إغلاقاً حقيقياً
            win.open_pos_window()
            app.processEvents()
            pos_win = win._pos_window
            if pos_win is None or pos_win.page is None:
                raise RuntimeError("نافذة البيع المستقلة لم تُبنَ")
            if pos_win.centralWidget() is not pos_win.page:
                raise RuntimeError("محتوى نافذة البيع ليس صفحة البيع")
            emit("SMOKE OK: نقطة بيع (نافذة مستقلة)")
            # فحص النصوص الممنوعة في نافذة البيع ونافذة الترجيع أيضاً
            ret_win = pos_win.page.open_return_window()
            app.processEvents()
            for w in list(pos_win.findChildren(QObject)) + list(ret_win.findChildren(QObject)):
                try:
                    t = w.text()
                except Exception:
                    t = None
                if isinstance(t, str):
                    for bad in bad_words:
                        if bad in t:
                            raise RuntimeError(f"نص ممنوع «{bad}» في نافذة البيع/الترجيع")
            emit("SMOKE OK: نقطة ترجيع (نافذة مستقلة)")
            ret_win.force_close()
            app.processEvents()
            pos_win.force_close()
            app.processEvents()
            # نافذة المشتريات المستقلة: تُبنى وتُفتح وتُغلق إغلاقاً حقيقياً
            win.open_purchases_window()
            app.processEvents()
            pur_win = win._purchases_window
            if pur_win is None or pur_win.page is None:
                raise RuntimeError("نافذة المشتريات المستقلة لم تُبنَ")
            if pur_win.centralWidget() is not pur_win.page:
                raise RuntimeError("محتوى نافذة المشتريات ليس صفحة المشتريات")
            emit("SMOKE OK: المشتريات (نافذة مستقلة)")
            pur_win.force_close()
            app.processEvents()
            win.close()
            con.close()
            emit("SMOKE OK: 10 pages")
            return 0
        finally:
            for name, fn in orig.items():
                setattr(QMessageBox, name, fn)
    except Exception:
        try:
            traceback.print_exc()
        except Exception:
            pass
        try:
            log.write(traceback.format_exc())
            log.flush()
        except Exception:
            pass
        return 1
    finally:
        try:
            log.close()
        except Exception:
            pass


def main():
    if "--smoke-test" in sys.argv:
        return _smoke_test()
    app = QApplication(sys.argv)
    app.setApplicationName("Tajer")  # معرّف داخلي فقط، لا يظهر للمستخدم
    # ترجمة حوارات Qt الجاهزة (إعداد الصفحة، معاينة الطباعة...) إلى العربية
    # قبل فتح أي حوار؛ بلا هذا تبقى تلك الحوارات إنجليزية من Qt نفسها.
    install_qt_arabic(app)
    app.setLayoutDirection(Qt.RightToLeft)
    # خط واضح ومقروء في كل مكان (حتى الحوارات ورسائل النظام): Segoe UI أولاً،
    # ثم Tahoma — لا خطوط زخرفية/يدوية أبداً.
    app.setFont(QFont("Segoe UI", 11))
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
    win.showMaximized()  # تفتح مملوءة الشاشة دائماً — لا جزء مخفي يميناً أو أسفل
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
