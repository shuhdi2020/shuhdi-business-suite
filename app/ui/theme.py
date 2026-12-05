# -*- coding: utf-8 -*-
"""السمة الموحدة والصلاحيات والتنسيقات المشتركة."""
import json
from ..config import COLORS, FONT_FAMILY


def _perm_list(user):
    """قائمة صلاحيات المستخدم من user['permissions'] إن وُجدت، وإلا من دوره."""
    if not user:
        return []
    perms = user.get("permissions")
    if isinstance(perms, str):
        try:
            perms = json.loads(perms)
        except Exception:
            perms = []
    if isinstance(perms, (list, tuple)):
        return list(perms)
    if user.get("role") == "admin":
        return ["*"]
    return []


def load_permissions(con, user):
    """يقرأ roles.permissions من قاعدة البيانات ويخزّنها في user['permissions'].
    يعيد القائمة. يُستدعى مرة واحدة بعد تسجيل الدخول (في main.py / MainWindow)."""
    if not user or con is None:
        return _perm_list(user)
    try:
        row = con.execute("SELECT permissions FROM roles WHERE name=?", (user.get("role"),)).fetchone()
        perms = json.loads(row["permissions"]) if row else []
    except Exception:
        perms = ["*"] if user.get("role") == "admin" else []
    user["permissions"] = perms
    return perms


def has_perm(user, perm):
    """صحيح إن كان للمستخدم الصلاحية. admin لديه '*'، وتدعم أنماط 'sales.*'."""
    if not user:
        return False
    if user.get("role") == "admin":
        return True
    perms = _perm_list(user)
    if "*" in perms:
        return True
    if perm in perms:
        return True
    prefix = perm.split(".")[0] + ".*"
    return prefix in perms


def fmt_money(value, currency="LYD"):
    try:
        return f"{float(value or 0):,.3f} {currency}"
    except Exception:
        return f"0.000 {currency}"


def fmt_qty(value):
    try:
        v = float(value or 0)
        return f"{v:g}"
    except Exception:
        return "0"


def apply_theme(app):
    """ستايل Qt موحد: أزرق داكن #0B2C4A وأزرق ملكي #1F5FA8 وذهبي #C9A227، خط Segoe UI."""
    c = COLORS
    app.setStyleSheet(f"""
    QWidget {{ font-family: "{FONT_FAMILY}"; font-size: 13px; color: {c['text']}; background: {c['light_grey']}; }}
    QMainWindow, QDialog, QWizard {{ background: {c['light_grey']}; }}
    QPushButton {{ background: {c['navy']}; color: white; border: none; border-radius: 6px; padding: 8px 16px; min-height: 28px; }}
    QPushButton:hover {{ background: {c['navy_light']}; }}
    QPushButton:disabled {{ background: #9AA8B5; }}
    QPushButton#gold {{ background: {c['gold']}; color: {c['navy']}; font-weight: bold; }}
    QPushButton#danger {{ background: {c['red']}; }}
    QPushButton#ghost {{ background: white; color: {c['navy']}; border: 1px solid {c['grey']}; }}
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QTextEdit {{
        background: white; border: 1px solid {c['grey']}; border-radius: 6px; padding: 6px 8px; min-height: 28px; }}
    QLineEdit:focus, QComboBox:focus {{ border: 1px solid {c['gold']}; }}
    QTableWidget {{ background: white; border: 1px solid {c['grey']}; gridline-color: {c['grey']}; selection-background-color: {c['navy']}; }}
    QHeaderView::section {{ background: {c['navy']}; color: white; padding: 6px; border: none; font-weight: bold; }}
    QLabel#title {{ font-size: 20px; font-weight: bold; color: {c['navy']}; }}
    QLabel#cardValue {{ font-size: 20px; font-weight: bold; color: {c['navy']}; }}
    QLabel#cardLabel {{ font-size: 12px; color: {c['muted']}; }}
    QFrame#card {{ background: white; border: 1px solid {c['grey']}; border-radius: 10px; }}
    QListWidget {{ background: {c['navy']}; color: white; border: none; }}
    QListWidget::item {{ padding: 12px 10px; color: white; }}
    QListWidget::item:selected {{ background: {c['gold']}; color: {c['navy']}; font-weight: bold; }}
    QTabWidget::pane {{ border: 1px solid {c['grey']}; background: white; }}
    QTabBar::tab {{ padding: 8px 16px; background: {c['grey']}; }}
    QTabBar::tab:selected {{ background: white; font-weight: bold; }}
    """)


def stat_card(title, value, subtitle=""):
    """بطاقة إحصائية جاهزة للوحة التحكم."""
    from PySide6.QtWidgets import QFrame, QVBoxLayout, QLabel
    frame = QFrame()
    frame.setObjectName("card")
    lay = QVBoxLayout(frame)
    lab = QLabel(title); lab.setObjectName("cardLabel")
    val = QLabel(value); val.setObjectName("cardValue")
    lay.addWidget(lab); lay.addWidget(val)
    if subtitle:
        sub = QLabel(subtitle); sub.setObjectName("cardLabel"); lay.addWidget(sub)
    return frame, val
