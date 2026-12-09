# -*- coding: utf-8 -*-
"""السمة الموحدة والصلاحيات والتنسيقات المشتركة."""
import json
from PySide6.QtCore import QEvent, QObject, Qt
from ..config import COLORS, FONT_FAMILY, BASE_CURRENCY, currency_decimals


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


def _trim_zeros(num_str):
    """تشذيب الأصفار الزائدة من مبلغ منسق: «3,000.00» ← «3,000»،
    و«2,500.50» ← «2,500.5»؛ والصفر يبقى «0»."""
    if "." in num_str:
        num_str = num_str.rstrip("0").rstrip(".")
    return num_str or "0"


def fmt_money(value, currency=BASE_CURRENCY):
    """مبلغ منسق: رقم فقط بلا اسم عملة وبلا أصفار زائدة؛ فاصلة آلاف محفوظة،
    وخانات عشرية تظهر فقط عند الحاجة (أمر شُهدي 2026-12-09: بلا «جنيه»
    وبلا «.00» في كل الشاشات — الأصفار بهذه الطريقة غير مفهومة)."""
    try:
        dec = currency_decimals(currency)
        return _trim_zeros(f"{float(value or 0):,.{dec}f}")
    except Exception:
        return "0"


def fmt_amount(value, currency=BASE_CURRENCY):
    """مبلغ منسق بلا كود عملة وبلا أصفار زائدة (لعرض الأرقام في الجداول)."""
    try:
        dec = currency_decimals(currency)
        return _trim_zeros(f"{float(value or 0):,.{dec}f}")
    except Exception:
        return "0"


def fmt_box_qty(qty, pack):
    """كمية الصندوق: عدد كامل إن كان كاملاً، وإلا رقم بخانتين عشريتين
    كحد أقصى بلا أصفار زائدة — قطعة واحدة من صندوق 12 ← «0.08»
    لا «0.083333» (أمر شُهدي 2026-12-09)."""
    try:
        pack = float(pack or 0)
        if pack <= 0:
            return "0"
        return _trim_zeros(f"{float(qty or 0) / pack:.2f}")
    except Exception:
        return "0"


def fmt_qty(value):
    try:
        v = float(value or 0)
        return f"{v:g}"
    except Exception:
        return "0"


def apply_theme(app):
    """ستايل Qt موحد بهوية «التاجر» الفاخرة: كحلي ليلي + أزرق مخملي + شمبانيا،
    خلفية عاجية دافئة، خط Segoe UI (مع بدائل عربية حديثة إن وُجدت)،
    تنبيهات بالألوان (أحمر خطر / أخضر نجاح / كهرماني تحذير).
    مسافات مريحة في كل الشاشات: تباعد افتراضي واسع بين العناصر (14 عمودياً
    و16 أفقياً) وخلايا جدول واسعة بنظام أعمدة وصفوف واضح كالإكسل — الكود
    والصنف وباقي الأعمدة مفصولة بمساحة كافية فلا تتداخل القراءة."""
    from PySide6.QtCore import QLocale
    # الأرقام إنجليزية دائماً (0-9) في كل حقول الأرقام والتواريخ — حتى لو
    # لغة ويندوز عربية، لأن اللغة العربية في Qt ترسم الأرقام هندية.
    QLocale.setDefault(QLocale(QLocale.English, QLocale.UnitedStates))
    from PySide6.QtWidgets import QProxyStyle, QStyle

    class _RoomyStyle(QProxyStyle):
        """تباعد افتراضي مريح لكل التخطيطات التي لم تحدد تباعدها بنفسها."""

        def pixelMetric(self, metric, option=None, widget=None):
            if metric == QStyle.PM_LayoutVerticalSpacing:
                return 14
            if metric == QStyle.PM_LayoutHorizontalSpacing:
                return 16
            return super().pixelMetric(metric, option, widget)

    app.setStyle(_RoomyStyle())
    c = COLORS
    app.setStyleSheet(f"""
    QWidget {{ font-family: "{FONT_FAMILY}", "Tahoma", "Arial", sans-serif; font-size: 15px; color: {c['text']}; background: {c['light_grey']}; }}
    QLabel {{ background: transparent; }}
    QMainWindow, QDialog, QWizard {{ background: {c['light_grey']}; }}
    QMainWindow::separator {{ background: {c['grey']}; width: 2px; height: 2px; }}
    QMenuBar {{ background: {c['navy']}; color: white; font-size: 14px; font-weight: bold; padding: 2px 4px; }}
    QMenuBar::item {{ background: transparent; color: white; padding: 5px 8px; }}
    QMenuBar::item:selected {{ background: {c['royal']}; }}
    QMenuBar::item:pressed {{ background: {c['royal_dark']}; }}
    QMenu {{ background: white; color: {c['text']}; border: 1px solid {c['grey']}; padding: 2px; }}
    QMenu::item {{ padding: 6px 28px 6px 12px; }}
    QMenu::item:selected {{ background: {c['royal']}; color: white; }}
    QToolBar {{ background: {c['navy']}; border-bottom: 1px solid {c['royal_dark']}; spacing: 4px; padding: 4px; }}
    QToolButton {{ background: white; color: {c['royal_dark']}; border: 1px solid #AEB8C2; border-radius: 3px; font-weight: bold; font-size: 13px; min-width: 80px; min-height: 64px; padding: 4px 6px; }}
    QToolButton:hover {{ background: {c['select_blue']}; }}
    QToolButton:pressed {{ background: {c['royal']}; color: white; }}
    QStatusBar {{ background: {c['light_grey']}; color: {c['muted']}; border-top: 1px solid {c['grey']}; font-size: 13px; }}
    QPushButton {{ background: {c['royal']}; color: white; border: 1px solid {c['royal_dark']}; border-radius: 3px; padding: 7px 16px; min-height: 34px; min-width: 90px; font-weight: bold; }}
    QPushButton:hover {{ background: {c['royal_light']}; }}
    QPushButton:pressed {{ background: {c['royal_dark']}; }}
    QPushButton:disabled {{ background: #B9C4CE; border-color: #AEB8C2; color: #6B7A88; }}
    QPushButton#gold {{ background: {c['green']}; border-color: #157347; }}
    QPushButton#gold:hover {{ background: #27A468; }}
    QPushButton#danger {{ background: {c['red']}; border-color: #922B21; }}
    QPushButton#danger:hover {{ background: #D35446; }}
    QPushButton#posBtn {{ background: {c['gold']}; color: {c['navy']}; border: 1px solid #C9A97E; border-radius: 8px; font-size: 22px; min-width: 226px; min-height: 68px; }}
    QPushButton#posBtn:hover {{ background: {c['gold_light']}; }}
    QPushButton#retBtn {{ background: white; color: {c['red']}; border: 2px solid {c['red']}; border-radius: 8px; font-size: 22px; min-width: 226px; min-height: 68px; }}
    QPushButton#retBtn:hover {{ background: {c['red_bg']}; }}
    QPushButton#ghost {{ background: white; color: {c['royal_dark']}; border: 1px solid {c['royal']}; }}
    QPushButton#ghost:hover {{ background: {c['select_blue']}; }}
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QTextEdit {{
        background: white; border: 1px solid #9AA7B4; border-radius: 2px; padding: 6px 8px; min-height: 38px;
        font-family: "Segoe UI", "Tahoma", "Arial", sans-serif; font-size: 17px; }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus {{ border: 2px solid {c['royal']}; }}
    QLineEdit:read-only {{ background: {c['light_grey']}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QTableWidget {{ background: white; border: 1px solid #9AA7B4; gridline-color: {c['grey']}; selection-background-color: {c['select_blue']}; selection-color: {c['text']}; alternate-background-color: #FBF8F3; }}
    QTableWidget::item {{ padding: 10px 12px; }}
    QTableWidget::item:selected {{ background: {c['select_blue']}; color: {c['text']}; }}
    QHeaderView::section {{ background: {c['header_blue']}; color: white; padding: 10px 8px; border: none; font-weight: bold; font-size: 15px; }}
    QHeaderView::section:horizontal {{ border-left: 1px solid {c['royal_dark']}; }}
    QLabel#title {{ font-size: 22px; font-weight: bold; color: {c['navy']}; }}
    QLabel#section {{ font-size: 16px; font-weight: bold; color: {c['royal_dark']}; padding: 4px 0px 2px 0px; }}
    QLabel#cardValue {{ font-size: 28px; font-weight: bold; color: {c['navy']}; }}
    QLabel#bigBalance {{ font-size: 26px; font-weight: bold; }}
    QLabel#cardLabel {{ font-size: 14px; color: {c['muted']}; }}
    QFrame#card {{ background: white; border: 1px solid {c['grey']}; border-top: 3px solid {c['gold']}; border-radius: 8px; }}
    QGroupBox {{ background: white; border: 1px solid {c['grey']}; border-radius: 8px; margin-top: 12px; font-size: 16px; font-weight: bold; color: {c['royal_dark']}; }}
    QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top right; padding: 4px 12px; color: {c['royal_dark']}; }}
    QListWidget {{ background: white; color: {c['text']}; border: 1px solid #9AA7B4; }}
    QListWidget::item {{ padding: 12px 14px; color: {c['text']}; border-bottom: 1px solid {c['light_grey']}; }}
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
    """بطاقة إحصائية جاهزة للوحة التحكم: الرقم كبير بلا التفاف، واسم العملة
    تسمية صغيرة بجانبه — فلا ينكسر المبلغ على سطرين أبداً مهما كَبُر."""
    from PySide6.QtWidgets import QFrame, QVBoxLayout, QHBoxLayout, QLabel
    from PySide6.QtCore import Qt
    frame = QFrame()
    frame.setObjectName("card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(14, 10, 14, 12)
    lay.setSpacing(2)
    lab = QLabel(title); lab.setObjectName("cardLabel")
    row = QHBoxLayout()
    row.setSpacing(6)
    val = QLabel(value); val.setObjectName("cardValue")
    val.setWordWrap(False)
    cur = QLabel(""); cur.setObjectName("cardLabel")
    cur.setAlignment(Qt.AlignBottom)
    row.addWidget(val)
    row.addWidget(cur)
    row.addStretch()
    lay.addWidget(lab); lay.addLayout(row)
    if subtitle:
        sub = QLabel(subtitle); sub.setObjectName("cardLabel"); lay.addWidget(sub)
    return frame, val, cur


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


def fit_table(table, stretch_col=None):
    """يضبط عرض الأعمدة على المحتوى، ويمدّ عمود الاسم/البيان (الأعرض، أو المحدد)
    ليملأ عرض الجدول — كما في جداول الفيديو التي تملأ النافذة.
    صفوف عالية (44px) بنظام الإكسل: مساحة كافية بين بند وآخر فلا تتداخل القراءة."""
    from PySide6.QtWidgets import QHeaderView
    n = table.columnCount()
    if n == 0:
        return
    table.verticalHeader().setDefaultSectionSize(44)
    table.resizeColumnsToContents()
    if stretch_col is None:
        stretch_col = max(range(n), key=lambda c: table.columnWidth(c))
    header = table.horizontalHeader()
    for c in range(n):
        header.setSectionResizeMode(
            c, QHeaderView.Stretch if c == stretch_col else QHeaderView.Interactive)


def tidy_page(page, hmargin=12, vmargin=10, spacing=12):
    """هوامش وتباعد مريحة لصفحة: 12px يمين/يسار، 10px أعلى/أسفل، 12px بين العناصر."""
    lay = page.layout()
    if lay is not None:
        lay.setContentsMargins(hmargin, vmargin, hmargin, vmargin)
        lay.setSpacing(spacing)


# ---------- أيقونات مرسومة برمجياً (لا توجد ملفات صور في المشروع) ----------
# كل زر شريط له أيقونة ملوّنة كبيرة + تسمية + اختصار؛ نرسمها بـ QPainter
# حتى تعمل في الـ EXE دون ملفات خارجية. الألوان من لوحة المشروع نفسها (لا قيم جديدة).
_ICON_COLORS = {
    "cube": "#536D9D", "cart": "#1E9E6A", "receipt": "#A67C52", "register": "#536D9D",
    "import": "#7A8FB5", "person": "#536D9D", "banknote": "#1E9E6A", "building": "#18233F",
    "employee": "#A67C52", "coins": "#D64545", "chart": "#536D9D", "document": "#737D8F",
    "plus": "#1E9E6A", "pencil": "#536D9D", "disk": "#536D9D", "trash": "#D64545",
    "first": "#536D9D", "last": "#536D9D", "undo": "#A67C52", "gear": "#737D8F",
    "search": "#536D9D", "refresh": "#1E9E6A", "clock": "#A67C52", "tag": "#536D9D",
    "dots": "#737D8F", "printer": "#536D9D", "idcard": "#536D9D", "check": "#1E9E6A",
    "close": "#D64545",
}


def _draw_glyph(p, kind, r, c):
    """يرسم أيقونة واحدة داخل المستطيل r بلون أساسي c (مع درجة أفتح/أغمق للتفاصيل)."""
    from PySide6.QtGui import QPen, QPolygon, QColor
    from PySide6.QtCore import QPoint, QRectF, Qt
    cd = QColor(c); cd = cd.darker(130)
    cl = QColor(c); cl = cl.lighter(135)
    x, y, w, h = r.x(), r.y(), r.width(), r.height()
    cx, cy = x + w // 2, y + h // 2
    p.setPen(Qt.NoPen)

    def poly(points, color):
        p.setBrush(QColor(color))
        p.drawPolygon(QPolygon([QPoint(int(a), int(b)) for a, b in points]))

    def rect(rx, ry, rw, rh, color, radius=0):
        p.setBrush(QColor(color))
        if radius:
            p.drawRoundedRect(QRectF(rx, ry, rw, rh), radius, radius)
        else:
            p.drawRect(QRectF(rx, ry, rw, rh))

    def ell(ex, ey, ew, eh, color):
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(ex, ey, ew, eh))

    def line(x1, y1, x2, y2, color, width=3):
        p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(int(x1), int(y1), int(x2), int(y2))
        p.setPen(Qt.NoPen)

    if kind == "cube":
        poly([(cx, y + 2), (x + w - 2, y + h * 0.36), (cx, y + h * 0.62), (x + 2, y + h * 0.36)], cl)
        poly([(x + 2, y + h * 0.36), (cx, y + h * 0.62), (cx, y + h - 2), (x + 2, y + h * 0.64)], c)
        poly([(cx, y + h * 0.62), (x + w - 2, y + h * 0.36), (x + w - 2, y + h * 0.64), (cx, y + h - 2)], cd)
    elif kind == "cart":
        poly([(x + 5, y + 13), (x + w - 5, y + 13), (x + w - 9, y + 29), (x + 9, y + 29)], c)
        line(x + 5, y + 13, x + 1, y + 6, cd, 3)
        ell(x + 10, y + 31, 6, 6, cd)
        ell(x + w - 16, y + 31, 6, 6, cd)
    elif kind == "receipt":
        rect(x + 9, y + 3, w - 18, h - 10, c, 2)
        poly([(x + 9, y + h - 7), (x + w - 9, y + h - 7), (cx, y + h - 2)], c)
        line(x + 13, y + 12, x + w - 13, y + 12, cl, 2)
        line(x + 13, y + 18, x + w - 13, y + 18, cl, 2)
        line(x + 13, y + 24, x + w - 16, y + 24, cl, 2)
    elif kind == "register":
        rect(x + 6, y + 4, w - 12, h * 0.42, c, 2)
        rect(x + 10, y + 8, w - 20, h * 0.42 - 8, cl, 1)
        rect(cx - 2, y + h * 0.48, 4, h * 0.14, cd)
        rect(x + 4, y + h * 0.64, w - 8, h * 0.12, c, 2)
        rect(x + 8, y + h * 0.80, w - 16, h * 0.12, cd, 2)
    elif kind == "import":
        rect(cx - 3, y + 3, 6, h * 0.42, c)
        poly([(cx - 8, y + h * 0.42), (cx + 8, y + h * 0.42), (cx, y + h * 0.60)], c)
        poly([(x + 3, y + h * 0.68), (x + w - 3, y + h * 0.68), (x + w - 7, y + h - 3), (x + 7, y + h - 3)], cd)
    elif kind == "person":
        ell(cx - 6, y + 3, 12, 12, c)
        rect(x + 5, y + 19, w - 10, h - 19, c, 8)
    elif kind == "banknote":
        rect(x + 2, y + 10, w - 4, h - 20, c, 3)
        ell(cx - 6, cy - 6, 12, 12, cd)
        ell(cx - 3, cy - 3, 6, 6, cl)
    elif kind == "building":
        poly([(x + 4, y + 13), (cx, y + 3), (x + w - 4, y + 13)], cd)
        rect(x + 7, y + 13, w - 14, h - 13, c)
        rect(cx - 8, y + 18, 5, 5, cl)
        rect(cx + 3, y + 18, 5, 5, cl)
        rect(cx - 8, y + 27, 5, 5, cl)
        rect(cx + 3, y + 27, 5, 5, cl)
    elif kind == "employee":
        ell(cx - 10, y + 3, 11, 11, c)
        rect(x + 3, y + 16, 18, h - 16, c, 6)
        rect(x + w - 15, y + 18, 12, 15, cd, 2)
        line(x + w - 12, y + 22, x + w - 6, y + 22, cl, 2)
        line(x + w - 12, y + 26, x + w - 6, y + 26, cl, 2)
    elif kind == "coins":
        ell(cx - 11, y + h - 12, 22, 9, cd)
        ell(cx - 11, y + h - 19, 22, 9, c)
        ell(cx - 11, y + h - 26, 22, 9, cl)
        ell(cx + 3, y + 3, 12, 12, c)
    elif kind == "chart":
        rect(x + 4, y + h - 14, 8, 14, cd)
        rect(x + 16, y + h - 22, 8, 22, c)
        rect(x + 28, y + h - 30, 8, 30, cl)
    elif kind == "document":
        rect(x + 8, y + 3, w - 16, h - 6, c, 2)
        poly([(x + w - 8, y + 3), (x + w - 8, y + 11), (x + w - 16, y + 3)], cd)
        line(x + 12, y + 15, x + w - 12, y + 15, cl, 2)
        line(x + 12, y + 21, x + w - 12, y + 21, cl, 2)
        line(x + 12, y + 27, x + w - 16, y + 27, cl, 2)
    elif kind == "plus":
        rect(cx - 3, y + 6, 6, h - 12, c, 1)
        rect(x + 6, cy - 3, w - 12, 6, c, 1)
    elif kind == "pencil":
        p.save()
        p.translate(cx, cy)
        p.rotate(45)
        rect(-4, -14, 8, 20, c, 1)
        poly([(-4, 6), (4, 6), (0, 14)], cd)
        p.restore()
    elif kind == "disk":
        rect(x + 6, y + 4, w - 12, h - 8, c, 3)
        rect(cx - 7, y + 4, 14, 10, cd)
        rect(x + 10, y + h - 13, w - 20, 9, cl, 1)
    elif kind == "trash":
        rect(x + 6, y + 8, w - 12, 4, cd, 1)
        rect(cx - 4, y + 3, 8, 4, cd, 1)
        poly([(x + 8, y + 13), (x + w - 8, y + 13), (x + w - 11, y + h - 3), (x + 11, y + h - 3)], c)
        line(cx - 4, y + 17, cx - 4, y + h - 8, cl, 2)
        line(cx + 4, y + 17, cx + 4, y + h - 8, cl, 2)
    elif kind == "first":
        rect(x + 5, y + 9, 4, h - 18, c)
        poly([(x + w - 5, y + 9), (x + w - 5, y + h - 9), (x + 12, cy)], c)
    elif kind == "last":
        rect(x + w - 9, y + 9, 4, h - 18, c)
        poly([(x + 5, y + 9), (x + 5, y + h - 9), (x + w - 12, cy)], c)
    elif kind == "undo":
        line(cx + 8, y + 9, x + 11, y + 9, c, 4)
        line(x + 11, y + 9, x + 11, y + h - 9, c, 4)
        poly([(x + 4, y + 9), (x + 13, y + 3), (x + 13, y + 15)], c)
    elif kind == "gear":
        for angle in range(0, 360, 45):
            p.save()
            p.translate(cx, cy)
            p.rotate(angle)
            rect(-3, -17, 6, 8, c, 1)
            p.restore()
        ell(cx - 8, cy - 8, 16, 16, c)
        ell(cx - 3, cy - 3, 6, 6, cl)
    elif kind == "search":
        p.setPen(QPen(QColor(c), 4, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(cx - 10, y + 3, 19, 19))
        p.setPen(Qt.NoPen)
        line(cx + 6, y + 21, cx + 12, y + 27, c, 4)
    elif kind == "refresh":
        p.setPen(QPen(QColor(c), 4, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(x + 5, y + 5, w - 10, h - 10), 30 * 16, 300 * 16)
        p.setPen(Qt.NoPen)
        poly([(cx + 11, y + 4), (cx + 17, y + 13), (cx + 6, y + 13)], c)
    elif kind == "clock":
        p.setPen(QPen(QColor(c), 4, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(x + 5, y + 5, w - 10, h - 10))
        p.setPen(Qt.NoPen)
        line(cx, cy, cx, y + 11, c, 3)
        line(cx, cy, cx + 7, cy + 3, c, 3)
    elif kind == "tag":
        poly([(x + 4, cy), (x + 14, y + 5), (x + w - 4, y + 5), (x + w - 4, y + h - 5), (x + 14, y + h - 5)], c)
        ell(cx + 2, cy - 3, 6, 6, cl)
    elif kind == "dots":
        for gy in (y + 9, cy - 3, y + h - 15):
            for gx in (x + 9, cx - 3, x + w - 15):
                ell(gx, gy, 6, 6, c)
    elif kind == "printer":
        rect(x + 9, y + 4, w - 18, 9, cd, 1)
        rect(x + 4, y + 13, w - 8, 12, c, 2)
        rect(x + 11, y + 23, w - 22, 11, cl, 1)
        line(x + 14, y + 27, x + w - 14, y + 27, cd, 2)
    elif kind == "idcard":
        rect(x + 4, y + 7, w - 8, h - 14, c, 3)
        rect(x + 9, y + 12, 9, 11, cl, 1)
        line(x + 22, y + 14, x + w - 9, y + 14, cl, 2)
        line(x + 22, y + 20, x + w - 9, y + 20, cl, 2)
        line(x + 22, y + 26, x + w - 12, y + 26, cl, 2)
    elif kind == "check":
        line(x + 6, cy + 1, x + 15, cy + 10, c, 5)
        line(x + 15, cy + 10, x + w - 5, cy - 9, c, 5)
    elif kind == "close":
        line(x + 8, y + 8, x + w - 8, y + h - 8, c, 5)
        line(x + w - 8, y + 8, x + 8, y + h - 8, c, 5)
    else:
        ell(x + 6, y + 6, w - 12, h - 12, c)


def toolbar_icon(kind, color=None, size=40):
    """أيقونة QIcon مرسومة برمجياً لنوع معيّن؛ color=None يعني لون النوع الملوّن،
    وإلا تُرسم بلون واحد (مثلاً أبيض على زر أزرق)."""
    from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor
    from PySide6.QtCore import QRect, QSize, Qt
    base = color or _ICON_COLORS.get(kind, COLORS["royal"])
    px = QPixmap(QSize(size, size))
    px.fill(Qt.transparent)
    painter = QPainter(px)
    painter.setRenderHint(QPainter.Antialiasing)
    _draw_glyph(painter, kind, QRect(2, 2, size - 4, size - 4), QColor(base))
    painter.end()
    return QIcon(px)


SUPPORT_PHONE = "0928251520"

# خط فني عريض لاسم المطور: خط عربي تقليدي أنيق (موجود في ويندوز العربي)
# مع بدائل آمنة إن لم يوجد — يبقى الاسم بارزاً وجميلاً في كل الأحوال.
ART_FONT = '"Traditional Arabic", "Segoe UI", "Tahoma", "Arial", sans-serif'


def _gold_divider():
    """زخرفة ذهبية: خط — ◆ — خط، تفصل اسم المطور وتبرزه بشكل فني."""
    from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QFrame
    from PySide6.QtCore import Qt
    row = QWidget()
    h = QHBoxLayout(row)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(8)
    h.setAlignment(Qt.AlignCenter)
    for _ in range(2):
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFixedWidth(56)
        line.setStyleSheet(f"color: {COLORS['gold']}; background: {COLORS['gold']}; "
                           "border: none; height: 2px;")
        h.addWidget(line)
        if _ == 0:
            gem = QLabel("◆")
            gem.setStyleSheet(f"font-size: 11px; color: {COLORS['gold']};")
            h.addWidget(gem)
    return row


def _artistic(label, spacing=106):
    """تباعد حروف خفيف يعطي الاسم نفساً فنياً دون فكّ اتصال الحروف العربية."""
    from PySide6.QtGui import QFont
    f = label.font()
    f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, spacing)
    label.setFont(f)


def developer_credit():
    """بيانات المصمم — بارزة وجميلة بلا رابط واتساب وبلا لون باهت:
    اسم ذهبي-كحلي بخط فني عريض، والرقم ظاهر كنص عادي."""
    from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel
    from PySide6.QtCore import Qt
    box = QWidget()
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 6, 0, 0)
    v.setSpacing(6)
    v.addWidget(_gold_divider())
    name = QLabel("تطوير وتصميم: شُهدي حيدر")
    name.setAlignment(Qt.AlignCenter)
    name.setStyleSheet(f"font-family: {ART_FONT}; font-size: 17px; font-weight: bold; "
                       f"color: {COLORS['navy']};")
    _artistic(name)
    v.addWidget(name)
    phone = QLabel(f"الدعم الفني: {SUPPORT_PHONE}")
    phone.setAlignment(Qt.AlignCenter)
    phone.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {COLORS['royal']};")
    v.addWidget(phone)
    return box


def chain_enter(fields, final=None):
    """سلسلة Enter للسرعة: كل خانة تنقل للتي بعدها عند الضغط على Enter،
    وآخر خانة تنفذ final (مثلاً زر الحفظ). تعمل مع QLineEdit ومع
    QSpinBox/QDoubleSpinBox (عبر مرشح Enter — إشارة returnPressed الداخلية
    للسبين تنطلق مرتين لنفس الضغطة، فالمرشح يضمن التنفيذ مرة واحدة فقط).
    المرشح يبتلع الحدث بعد تنفيذه حتى لا يصل إلى الحوار فيفعّل زرّه
    الافتراضي قبل أوانه. الخانات التي بلا إشارة Enter (قوائم غير قابلة
    للكتابة) تُتخطى في السلسلة — الوصول إليها بالتاب أو الفأرة كالمعتاد."""
    from PySide6.QtCore import QEvent, QObject, Qt

    class _ChainEnterFilter(QObject):
        """يلتقط Enter من الخانة وينفذ الإجراء مرة واحدة، ويبتلع الحدث.

        الابتلاع ضروري: QLineEdit يطلق returnPressed ثم يمرّر الحدث إلى
        الحوار، فيفعّل زرّه الافتراضي (الدخول/الحفظ) قبل أوانه — في الدخول
        مثلاً كان Enter في اسم المستخدم يحاول الدخول بكلمة مرور فارغة رغم
        أن السلسلة نقلت التركيز إلى كلمة المرور. للسبين يُثبَّت الرقم
        المكتوب أولاً عبر interpretText.
        """

        def __init__(self, target, action, spin=None):
            super().__init__(target)
            self._action = action
            self._spin = spin
            target.installEventFilter(self)

        def eventFilter(self, obj, event):
            if (event.type() == QEvent.KeyPress
                    and event.key() in (Qt.Key_Return, Qt.Key_Enter)):
                if self._spin is not None and hasattr(self._spin, "interpretText"):
                    self._spin.interpretText()
                self._action()
                return True
            return False

    for i, w in enumerate(fields):
        if w is None:
            continue
        if i + 1 < len(fields):
            nxt = fields[i + 1]
            if nxt is None:
                continue
            action = lambda _n=nxt: _n.setFocus()
        elif final is not None:
            action = final
        else:
            continue
        if hasattr(w, "interpretText"):
            _ChainEnterFilter(w.lineEdit(), action, spin=w)
        elif hasattr(w, "returnPressed"):
            _ChainEnterFilter(w, action)
        elif hasattr(w, "isEditable") and not w.isEditable():
            # قائمة غير قابلة للكتابة (مثل عملة المعالج): Enter فيها لا
            # إشارة له، فمرشح يلتقطه وينفذ الإجراء — لكن إن كانت القائمة
            # المنبثقة مفتوحة يُترك Enter ليختار العنصر المظلل كالمعتاد.
            _ComboEnterFilter(w, action)


class _ComboEnterFilter(QObject):
    """Enter على قائمة مغلقة ينفذ الإجراء (التالي/الحفظ) بدل فتح القائمة."""

    def __init__(self, combo, action):
        super().__init__(combo)
        self._combo = combo
        self._action = action
        combo.installEventFilter(self)

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.KeyPress
                and event.key() in (Qt.Key_Return, Qt.Key_Enter)
                and not self._combo.view().isVisible()):
            self._action()
            return True
        return False


def brand_band():
    """شريط العلامة الكحلي — «التاجر» أبيض عريض بتباعد فني + الوصف
    الذهبي العريض + زخرفة ذهبية. نفس الشريط في شاشة الدخول ومعالج
    الإعداد — جمال واحد لا يقلّ في أي شاشة."""
    from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QFrame
    from PySide6.QtCore import Qt
    band = QFrame()
    band.setStyleSheet(f"background: {COLORS['navy']};")
    v = QVBoxLayout(band)
    v.setContentsMargins(12, 20, 12, 16)
    v.setSpacing(2)
    brand = QLabel("التاجر")
    brand.setAlignment(Qt.AlignCenter)
    # اسم المنظومة هو النجم: خط فني عريض أكبر من اسم المطور بوضوح،
    # أبيض ناصع — جماله لا يقل عن جمال اسم المطور ولا يطغى عليه المطور.
    brand.setStyleSheet(f"font-family: {ART_FONT}; font-size: 40px; font-weight: bold; "
                        "color: white; background: transparent;")
    _artistic(brand, spacing=108)
    v.addWidget(brand)
    tag = QLabel("نظام التجارة والمحاسبة")
    tag.setAlignment(Qt.AlignCenter)
    tag.setStyleSheet(f"font-size: 15px; font-weight: bold; color: {COLORS['gold']}; "
                      "background: transparent;")
    v.addWidget(tag)
    v.addWidget(_gold_divider())
    return band


def developer_credit_footer():
    """تذييل مدمج بخلفية عاجية لصفحات معالج الإعداد — زخرفة ذهبية +
    اسم المطور كحلي بخط فني عريض + الرقم أزرق مخملي عريض، بلا رابط
    وبلا أيقونة، بحجم مناسب لا يطغى على الصفحة."""
    from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel
    from PySide6.QtCore import Qt
    box = QWidget()
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 8, 0, 0)
    v.setSpacing(4)
    v.addWidget(_gold_divider())
    name = QLabel("تطوير وتصميم: شُهدي حيدر")
    name.setAlignment(Qt.AlignCenter)
    name.setStyleSheet(f"font-family: {ART_FONT}; font-size: 15px; font-weight: bold; "
                       f"color: {COLORS['navy']};")
    _artistic(name)
    v.addWidget(name)
    phone = QLabel(f"الدعم الفني: {SUPPORT_PHONE}")
    phone.setAlignment(Qt.AlignCenter)
    phone.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {COLORS['royal']};")
    v.addWidget(phone)
    return box


def developer_credit_compact():
    """شريط كحلي بارز في أسفل شاشة الدخول: زخرفة ذهبية + اسم المطور ذهبي
    بخط فني عريض + الرقم أبيض عريض — ظاهر كنص عادي بلا رابط واتساب
    وبلا أيقونة وبلا لون رمادي باهت. بحجم مناسب لا يطغى على الشاشة:
    محكم ومنسق ومحاذٍ بلطف."""
    from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QFrame
    from PySide6.QtCore import Qt
    band = QFrame()
    band.setStyleSheet(f"background: {COLORS['navy']};")
    v = QVBoxLayout(band)
    v.setContentsMargins(12, 10, 12, 12)
    v.setSpacing(4)
    v.addWidget(_gold_divider())
    name = QLabel("تطوير وتصميم: شُهدي حيدر")
    name.setAlignment(Qt.AlignCenter)
    name.setStyleSheet(f"font-family: {ART_FONT}; font-size: 16px; font-weight: bold; "
                       f"color: {COLORS['gold']}; background: transparent;")
    _artistic(name)
    v.addWidget(name)
    phone = QLabel(f"الدعم الفني: {SUPPORT_PHONE}")
    phone.setAlignment(Qt.AlignCenter)
    phone.setStyleSheet("font-size: 14px; font-weight: bold; color: white; "
                        "background: transparent;")
    v.addWidget(phone)
    return band


def page_icon_button(label, kind, slot):
    """زر أدوات صفحة: أيقونة بيضاء فوق التسمية والاختصار، خلفية تركوازية."""
    from PySide6.QtWidgets import QToolButton
    from PySide6.QtCore import QSize, Qt
    b = QToolButton()
    b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
    b.setIcon(toolbar_icon(kind, color="white", size=32))
    b.setIconSize(QSize(26, 26))
    b.setText(label)
    b.setMinimumSize(78, 62)
    b.setStyleSheet(
        f"QToolButton {{ background: {COLORS['royal']}; color: white; border: 1px solid {COLORS['royal_dark']}; "
        "border-radius: 3px; font-weight: bold; font-size: 12px; min-width: 76px; "
        f"min-height: 60px; padding: 3px 1px; }} QToolButton:hover {{ background: {COLORS['royal_light']}; }} "
        f"QToolButton:pressed {{ background: {COLORS['royal_dark']}; }} "
        "QToolButton:disabled { background: #B9C4CE; color: #6B7A88; }")
    b.clicked.connect(slot)
    return b


# ---------- حوارات عربية بالكامل: لا زر إنجليزي في البرنامج ----------
# أزرار Qt القياسية (OK/Cancel/Yes/No) إنجليزية افتراضياً، لذا كل رسائل
# البرنامج تمر من هنا: زر واحد «حسناً» للمعلومات والتحذيرات والأخطاء،
# و«نعم / لا» لأسئلة التأكيد، و«موافق / إلغاء» لحوارات الإدخال.

def _arabic_box(parent, icon, title, text):
    """صندوق رسالة أساسي بعنوان ونص عربيين واتجاه RTL — بلا أزرار بعد."""
    from PySide6.QtWidgets import QMessageBox
    from PySide6.QtCore import Qt
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    box.setLayoutDirection(Qt.RightToLeft)
    return box


def msg_info(parent, title, text):
    """رسالة معلومات بزر «حسناً»."""
    from PySide6.QtWidgets import QMessageBox
    box = _arabic_box(parent, QMessageBox.Information, title, text)
    box.addButton("حسناً", QMessageBox.AcceptRole)
    box.exec()


def msg_warn(parent, title, text):
    """رسالة تحذير بزر «حسناً»."""
    from PySide6.QtWidgets import QMessageBox
    box = _arabic_box(parent, QMessageBox.Warning, title, text)
    box.addButton("حسناً", QMessageBox.AcceptRole)
    box.exec()


def msg_error(parent, title, text):
    """رسالة خطأ بزر «حسناً»."""
    from PySide6.QtWidgets import QMessageBox
    box = _arabic_box(parent, QMessageBox.Critical, title, text)
    box.addButton("حسناً", QMessageBox.AcceptRole)
    box.exec()


def msg_confirm(parent, title, text):
    """سؤال تأكيد بزرَّي «نعم / لا» — يعيد True عند «نعم» فقط."""
    from PySide6.QtWidgets import QMessageBox
    box = _arabic_box(parent, QMessageBox.Question, title, text)
    yes = box.addButton("نعم", QMessageBox.YesRole)
    box.addButton("لا", QMessageBox.NoRole)
    box.setDefaultButton(yes)
    box.exec()
    return box.clickedButton() == yes


def _input_dialog(parent, title, label):
    """حوار إدخال أساسي بزرَّي «موافق / إلغاء» واتجاه RTL."""
    from PySide6.QtWidgets import QInputDialog
    from PySide6.QtCore import Qt
    dlg = QInputDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    dlg.setOkButtonText("موافق")
    dlg.setCancelButtonText("إلغاء")
    dlg.setLayoutDirection(Qt.RightToLeft)
    return dlg


def input_text(parent, title, label, default=""):
    """إدخال نص قصير — يعيد (النص، هل وافق المستخدم)."""
    from PySide6.QtWidgets import QInputDialog, QDialog
    dlg = _input_dialog(parent, title, label)
    dlg.setInputMode(QInputDialog.TextInput)
    dlg.setTextValue(default)
    ok = dlg.exec() == QDialog.Accepted
    return dlg.textValue(), ok


def input_number(parent, title, label, value=0.0, minimum=0.0, maximum=1e12, decimals=3):
    """إدخال رقم — يعيد (الرقم، هل وافق المستخدم)."""
    from PySide6.QtWidgets import QInputDialog, QDialog
    dlg = _input_dialog(parent, title, label)
    dlg.setInputMode(QInputDialog.DoubleInput)
    dlg.setDoubleDecimals(decimals)
    dlg.setDoubleRange(minimum, maximum)
    dlg.setDoubleValue(value)
    ok = dlg.exec() == QDialog.Accepted
    return dlg.doubleValue(), ok


def pick_item(parent, title, label, items):
    """اختيار عنصر من قائمة منسدلة.
    items: نصوص، أو أزواج (الاسم المعروض، القيمة) — يعيد (القيمة، هل وافق)."""
    from PySide6.QtWidgets import QInputDialog, QDialog
    pairs = [(it, it) if isinstance(it, str) else it for it in items]
    dlg = _input_dialog(parent, title, label)
    dlg.setComboBoxItems([p[0] for p in pairs])
    dlg.setComboBoxEditable(False)
    ok = dlg.exec() == QDialog.Accepted
    if not ok:
        return None, False
    chosen = dlg.textValue()
    for disp, val in pairs:
        if disp == chosen:
            return val, True
    return chosen, True


def arabic_button_box(box, ok_text="حفظ", cancel_text="إلغاء"):
    """يعرّب زرَّي صندوق أزرار حوار (تأكيد/إلغاء) ويعيده."""
    from PySide6.QtWidgets import QDialogButtonBox
    ok = box.button(QDialogButtonBox.Ok)
    if ok is not None:
        ok.setText(ok_text)
    cancel = box.button(QDialogButtonBox.Cancel)
    if cancel is not None:
        cancel.setText(cancel_text)
    return box


# تسميات أزرار شريط معاينة الطباعة الإنجليزية ← العربية (مطابقة بلا حساسية لحالة الأحرف،
# لأن Qt تكتبها بصيغ مختلفة: «First page» أو «First Page»).
_PREVIEW_LABELS = {
    "print": "طباعة", "close": "إغلاق", "page setup": "إعداد الصفحة",
    "first page": "الصفحة الأولى", "previous page": "الصفحة السابقة",
    "next page": "الصفحة التالية", "last page": "الصفحة الأخيرة",
    "zoom in": "تكبير", "zoom out": "تصغير",
    "fit width": "ملاءمة العرض", "fit page": "ملاءمة الصفحة",
    "portrait": "عمودي", "landscape": "أفقي",
    "show single page": "صفحة واحدة", "show facing pages": "صفحتان",
    "show overview of all pages": "كل الصفحات",
}


def arabic_preview(preview, printer=None):
    """يعرّب أزرار شريط معاينة الطباعة (نصاً وتلميحاً) وعنوان نافذتها.

    الطابعة تُمرَّر صراحةً لأن QPrintPreviewDialog لا يملكها: إن
    أُنشئت الطابعة مؤقتاً في سطر إنشاء المعاينة تُحذف فوراً فيبقى
    مؤشرها معلقاً وينهار preview.printer() — فالمتصل يحتفظ بها
    ويمررها هنا."""
    from PySide6.QtWidgets import QToolButton
    preview.setWindowTitle("معاينة قبل الطباعة")
    for b in preview.findChildren(QToolButton):
        for src in (b.text(), b.toolTip()):
            ar = _PREVIEW_LABELS.get((src or "").lower())
            if ar:
                b.setText(ar)
                b.setToolTip(ar)
                break
    # زر «إعداد الصفحة» الجاهز يفتح حوار Qt — ترجمته العربية ناقصة (الحجم
    # والهوامش تبقى إنجليزية) — فنعيد توجيهه إلى حوارنا العربي بالكامل.
    _rewire_page_setup(preview, printer)
    return preview


def arabic_page_setup(printer, parent=None):
    """حوار «إعداد الصفحة» عربي بالكامل — بديل لحوار Qt الجاهز.

    ترجمة Qt العربية (qtbase_ar) لا تترجم كل تسميات ذلك الحوار (الحجم،
    المصدر، الهوامش، يمين/يسار/أعلى/أسفل تبقى إنجليزية)، فهذا الحوار يبنيها
    من شيفرتنا عربياً ويطبّق الاختيار على الطابعة. يعيد True عند «موافق»،
    وFalse عند «إلغاء». رموز مقاسات الورق (A4 وLetter) أسماء مقاسات عالمية،
    مثل A4 المسموح بها في البرنامج.
    """
    from PySide6.QtCore import QMarginsF, Qt
    from PySide6.QtGui import QPageLayout, QPageSize
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
                                   QComboBox, QDoubleSpinBox, QGroupBox, QLabel,
                                   QPushButton, QRadioButton)
    layout = printer.pageLayout()
    margins = layout.margins(QPageLayout.Unit.Millimeter)
    dlg = QDialog(parent)
    dlg.setWindowTitle("إعداد الصفحة")
    dlg.setLayoutDirection(Qt.RightToLeft)
    dlg.setMinimumWidth(340)
    lay = QVBoxLayout(dlg)
    # هامش علوي 20px: عنوان أول مجموعة («الورق») يرسم نصف حروفه
    # فوق إطارها، فهامش افتراضي ضيق كان يقصّ نصفه العلوي.
    lay.setContentsMargins(14, 20, 14, 14)

    paper = QGroupBox("الورق")
    form = QFormLayout(paper)
    size_box = QComboBox()
    for text, size_id in (("A4", QPageSize.PageSizeId.A4),
                          ("Letter", QPageSize.PageSizeId.Letter),
                          ("A5", QPageSize.PageSizeId.A5)):
        size_box.addItem(text, size_id)
    cur_id = layout.pageSize().id()
    idx = size_box.findData(cur_id)
    if idx >= 0:
        size_box.setCurrentIndex(idx)
    form.addRow("الحجم:", size_box)
    lay.addWidget(paper)

    orient = QGroupBox("الاتجاه")
    o_lay = QHBoxLayout(orient)
    portrait = QRadioButton("عمودي")
    landscape = QRadioButton("أفقي")
    if layout.orientation() == QPageLayout.Orientation.Landscape:
        landscape.setChecked(True)
    else:
        portrait.setChecked(True)
    o_lay.addWidget(portrait); o_lay.addWidget(landscape); o_lay.addStretch()
    lay.addWidget(orient)

    mg = QGroupBox("الهوامش (ملم)")
    m_lay = QHBoxLayout(mg)
    spins = {}
    for key, label, value in (("right", "يمين", margins.right()),
                              ("left", "يسار", margins.left()),
                              ("top", "أعلى", margins.top()),
                              ("bottom", "أسفل", margins.bottom())):
        col = QVBoxLayout(); col.setSpacing(2)
        col.addWidget(QLabel(label))
        spin = QDoubleSpinBox()
        spin.setRange(0, 50); spin.setDecimals(1); spin.setValue(float(value))
        spin.setSuffix(" ملم")
        spins[key] = spin
        col.addWidget(spin)
        m_lay.addLayout(col)
    lay.addWidget(mg)

    btns = QHBoxLayout()
    b_ok = QPushButton("موافق"); b_ok.setObjectName("gold")
    b_ok.clicked.connect(dlg.accept)
    b_cl = QPushButton("إلغاء"); b_cl.setObjectName("ghost")
    b_cl.clicked.connect(dlg.reject)
    btns.addWidget(b_ok); btns.addWidget(b_cl); btns.addStretch()
    lay.addLayout(btns)

    if dlg.exec() != QDialog.Accepted:
        return False
    printer.setPageSize(QPageSize(size_box.currentData()))
    printer.setPageOrientation(
        QPageLayout.Orientation.Landscape if landscape.isChecked()
        else QPageLayout.Orientation.Portrait)
    printer.setPageMargins(
        QMarginsF(spins["left"].value(), spins["top"].value(),
                  spins["right"].value(), spins["bottom"].value()),
        QPageLayout.Unit.Millimeter)
    return True


def _rewire_page_setup(preview, printer=None):
    """يعيد توجيه زر إعداد الصفحة في معاينة الطباعة إلى حوارنا العربي.

    التوصيلة الحقيقية ليست إشارة clicked للزر (لا اتصال عليها أصلاً —
    فصلها كان يفشل بتحذير) بل QAction الافتراضي «Page setup»؛ ففصل
    triggered عنه هو ما يمنع حوار Qt الإنجليزي من الظهور، ثم نوصل
    clicked إلى حوارنا العربي. بلا هذا الفصل كان الزر يفتح الحوارين
    معاً (العربي + الإنجليزي)."""
    import re
    from PySide6.QtWidgets import QToolButton

    def _norm(s):
        return re.sub(r"[\u064b-\u0652\u0640]", "", s or "").strip().lower()

    targets = {"page setup", "إعداد الصفحة", "اعداد الصفحة"}
    for b in preview.findChildren(QToolButton):
        if _norm(b.text()) in targets or _norm(b.toolTip()) in targets:
            act = b.defaultAction()
            if act is not None:
                try:
                    act.triggered.disconnect()
                except (TypeError, RuntimeError):
                    pass
            printer = printer if printer is not None else preview.printer()
            b.clicked.connect(
                lambda _checked=False, p=printer, w=preview: arabic_page_setup(p, w))
            return True
    return False


def install_qt_arabic(app):
    """يثبّت ترجمة Qt العربية (qtbase_ar.qm) على التطبيق كله.

    حوارات Qt الجاهزة — «إعداد الصفحة» و«معاينة الطباعة» وأزرارها و«اختيار
    الملف» ورسائل النظام — لا تكتبها شيفرتنا، بل تأتي نصوصها الإنجليزية من Qt
    نفسها؛ وهذه الترجمة المرفقة مع PySide6 تعرّبها كلها دفعة واحدة. تُستدعى
    مرة واحدة عند إنشاء QApplication وقبل فتح أي حوار. تعيد True إن نجح
    التثبيت، وFalse إن لم يوجد ملف الترجمة (تبقى الحوارات إنجليزية حينها).
    """
    from PySide6.QtCore import QTranslator, QLibraryInfo
    translator = QTranslator(app)
    paths = []
    try:
        paths.append(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))
    except Exception:
        pass
    try:
        import os
        import PySide6
        paths.append(os.path.join(os.path.dirname(PySide6.__file__), "Qt", "translations"))
    except Exception:
        pass
    for path in paths:
        if path and translator.load("qtbase_ar", path):
            app.installTranslator(translator)
            # إبقاء المترجم حياً طوال عمر التطبيق؛ جمعه يلغي الترجمة.
            app._qt_ar_translator = translator
            return True
    return False
