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
    """ستايل Qt موحد على نمط الفيديو: شريط علوي أزرق داكن جداً #0A2A5E،
    أزرار وشبكات أزرق ملكي #1F5FA8، خلفيات رمادي فاتح، حقول بيضاء بحد رمادي،
    رأس جدول أزرق، صف محدد أزرق فاتح، خط Tahoma/Segoe UI."""
    c = COLORS
    app.setStyleSheet(f"""
    QWidget {{ font-family: "Tahoma", "{FONT_FAMILY}", sans-serif; font-size: 13px; color: {c['text']}; background: {c['light_grey']}; }}
    QLabel {{ background: transparent; }}
    QMainWindow, QDialog, QWizard {{ background: {c['light_grey']}; }}
    QMainWindow::separator {{ background: {c['grey']}; width: 2px; height: 2px; }}
    QMenuBar {{ background: {c['navy']}; color: white; font-size: 13px; font-weight: bold; padding: 2px 4px; }}
    QMenuBar::item {{ background: transparent; color: white; padding: 6px 12px; }}
    QMenuBar::item:selected {{ background: {c['royal']}; }}
    QMenuBar::item:pressed {{ background: {c['royal_dark']}; }}
    QMenu {{ background: white; color: {c['text']}; border: 1px solid {c['grey']}; padding: 2px; }}
    QMenu::item {{ padding: 6px 28px 6px 12px; }}
    QMenu::item:selected {{ background: {c['royal']}; color: white; }}
    QToolBar {{ background: {c['grey']}; border-bottom: 1px solid #AEB8C2; spacing: 4px; padding: 4px; }}
    QToolButton {{ background: white; color: {c['royal_dark']}; border: 1px solid #AEB8C2; border-radius: 3px; font-weight: bold; font-size: 11px; min-width: 80px; min-height: 56px; padding: 4px 6px; }}
    QToolButton:hover {{ background: {c['select_blue']}; }}
    QToolButton:pressed {{ background: {c['royal']}; color: white; }}
    QStatusBar {{ background: {c['light_grey']}; color: {c['muted']}; border-top: 1px solid {c['grey']}; font-size: 12px; }}
    QPushButton {{ background: {c['royal']}; color: white; border: 1px solid {c['royal_dark']}; border-radius: 3px; padding: 7px 16px; min-height: 30px; min-width: 90px; font-weight: bold; }}
    QPushButton:hover {{ background: {c['royal_light']}; }}
    QPushButton:pressed {{ background: {c['royal_dark']}; }}
    QPushButton:disabled {{ background: #B9C4CE; border-color: #AEB8C2; color: #6B7A88; }}
    QPushButton#gold {{ background: {c['green']}; border-color: #14663F; }}
    QPushButton#gold:hover {{ background: #27A468; }}
    QPushButton#danger {{ background: {c['red']}; border-color: #922B21; }}
    QPushButton#danger:hover {{ background: #D35446; }}
    QPushButton#ghost {{ background: white; color: {c['royal_dark']}; border: 1px solid {c['royal']}; }}
    QPushButton#ghost:hover {{ background: {c['select_blue']}; }}
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QTextEdit {{
        background: white; border: 1px solid #9AA7B4; border-radius: 2px; padding: 6px 8px; min-height: 28px; }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus {{ border: 2px solid {c['royal']}; }}
    QLineEdit:read-only {{ background: {c['light_grey']}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QTableWidget {{ background: white; border: 1px solid #9AA7B4; gridline-color: {c['grey']}; selection-background-color: {c['select_blue']}; selection-color: {c['text']}; alternate-background-color: #F7F9FB; }}
    QTableWidget::item:selected {{ background: {c['select_blue']}; color: {c['text']}; }}
    QHeaderView::section {{ background: {c['header_blue']}; color: white; padding: 7px 6px; border: none; font-weight: bold; font-size: 13px; }}
    QHeaderView::section:horizontal {{ border-left: 1px solid {c['royal_dark']}; }}
    QLabel#title {{ font-size: 20px; font-weight: bold; color: {c['navy']}; }}
    QLabel#section {{ font-size: 14px; font-weight: bold; color: {c['royal_dark']}; padding: 4px 0px 2px 0px; }}
    QLabel#cardValue {{ font-size: 20px; font-weight: bold; color: {c['navy']}; }}
    QLabel#bigBalance {{ font-size: 26px; font-weight: bold; }}
    QLabel#cardLabel {{ font-size: 12px; color: {c['muted']}; }}
    QFrame#card {{ background: white; border: 1px solid {c['grey']}; border-radius: 4px; }}
    QGroupBox {{ background: white; border: 1px solid #9AA7B4; border-radius: 3px; margin-top: 12px; font-weight: bold; color: {c['royal_dark']}; }}
    QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top right; padding: 2px 10px; color: {c['royal_dark']}; }}
    QListWidget {{ background: white; color: {c['text']}; border: 1px solid #9AA7B4; }}
    QListWidget::item {{ padding: 10px 12px; color: {c['text']}; border-bottom: 1px solid {c['light_grey']}; }}
    QListWidget::item:selected {{ background: {c['royal']}; color: white; font-weight: bold; }}
    QListWidget::item:hover {{ background: {c['select_blue']}; }}
    QTabWidget::pane {{ border: 1px solid #9AA7B4; background: white; }}
    QTabBar::tab {{ padding: 8px 18px; background: {c['grey']}; border: 1px solid #9AA7B4; border-bottom: none; font-weight: bold; color: {c['text']}; }}
    QTabBar::tab:selected {{ background: white; color: {c['royal_dark']}; }}
    QRadioButton, QCheckBox {{ spacing: 6px; background: transparent; }}
    QScrollArea {{ border: none; background: {c['light_grey']}; }}
    QWizard::title {{ font-size: 16px; font-weight: bold; color: {c['navy']}; }}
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


def section_label(text):
    """عنوان قسم موحد (أزرق ملكي عريض) — كما في عناوين أقسام الفيديو."""
    from PySide6.QtWidgets import QLabel
    lab = QLabel(text)
    lab.setObjectName("section")
    return lab


def align_numbers(table, cols):
    """محاذاة أعمدة الأرقام إلى اليمين (كما في جداول الفيديو). آمنة إن كان الجدول فارغاً."""
    from PySide6.QtCore import Qt
    for row in range(table.rowCount()):
        for col in cols:
            item = table.item(row, col)
            if item is not None:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)


def tidy_page(page, hmargin=10, vmargin=8, spacing=8):
    """هوامش وتباعد موحدة لصفحة: 10px يمين/يسار، 8px أعلى/أسفل، 8px بين العناصر."""
    lay = page.layout()
    if lay is not None:
        lay.setContentsMargins(hmargin, vmargin, hmargin, vmargin)
        lay.setSpacing(spacing)
