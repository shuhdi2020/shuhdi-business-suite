# -*- coding: utf-8 -*-
"""الشاشة الرئيسية: ملخص اليوم (أرقام حقيقية) في الأعلى، وزرا البيع والترجيع
الكبيران في شريط أزرق أسفلها — لا شاشة بداية فارغة."""
from datetime import date, timedelta
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                               QDateEdit, QPushButton, QTableWidget, QTableWidgetItem,
                               QGridLayout, QGroupBox, QFrame, QScrollArea)
from PySide6.QtGui import QPainter, QColor, QPen, QFont
from PySide6.QtCore import Qt, QDate
from ..config import COLORS, BASE_CURRENCY, currency_label, role_name
from ..database import get_setting
from ..services import dashboard, profit, low_stock
from .theme import fmt_money, fmt_amount, fmt_qty, stat_card, align_numbers, fit_table
from .flowlayout import FlowLayout
class SalesChart(QWidget):
    """أعمدة مبيعات مرسومة يدوياً بـ QPainter — بدون مكتبة خارجية."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = []  # [(label, value)]
        self.setMinimumHeight(200)
    def set_data(self, data):
        self.data = data or []
        self.update()
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.data:
            p.setPen(QPen(QColor(COLORS["muted"])))
            p.setFont(QFont(p.font().family(), 14))
            p.drawText(self.rect(), Qt.AlignCenter, "لا توجد مبيعات في هذه الفترة")
            return
        mx = max(v for _, v in self.data) or 1
        w, h = self.width(), self.height()
        n = len(self.data)
        top = 24  # مساحة فوق الأعمدة لرقم القيمة — الرقم فوق العمود لا تحته أبداً
        base_y = h - 30  # قاعدة الأعمدة (التاريخ تحتها)
        max_bh = base_y - top
        # خطوط أفقية خفيفة للقراءة
        p.setPen(QPen(QColor(COLORS["grey"]), 1))
        for k in range(1, 4):
            y = top + max_bh * k // 4
            p.drawLine(10, y, w - 10, y)
        # عرض العمود محدود (70 كحد أقصى) والأعمدة متمركزة — يوم واحد
        # لا يتحول لجدار كحلي يملأ الشاشة ويغطي الأرقام
        bw = min(70, max(10, (w - 20) // n - 8))
        total_w = n * (bw + 8) - 8
        x0 = max(10, (w - total_w) // 2)
        bold = QFont(p.font().family(), 12, QFont.Bold)
        plain = QFont(p.font().family(), 12)
        for i, (label, value) in enumerate(self.data):
            bh = int(max_bh * value / mx)
            x = x0 + i * (bw + 8)
            # أعلى عمود (أعلى مبيعات) كحلي للتمييز، والباقي أزرق مخملي
            p.setBrush(QColor(COLORS["navy"] if value == mx else COLORS["royal"]))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(x, base_y - bh, bw, bh, 4, 4)
            p.setPen(QPen(QColor(COLORS["navy"])))
            p.setFont(bold)
            p.drawText(x - 4, base_y - bh - 18, bw + 8, 16, Qt.AlignCenter, f"{value:,.0f}")
            p.setPen(QPen(QColor(COLORS["muted"])))
            p.setFont(plain)
            p.drawText(x - 4, h - 26, bw + 8, 20, Qt.AlignCenter, label)
class SummaryPanel(QWidget):
    """لوحة ملخص اليوم: أرقام حقيقية حسب الفترة، رسم بياني، منخفض الكمية،
    آخر الفواتير. تعيش في الشاشة الرئيسية، ولها نسخة ثانية في تبويب
    «ملخص اليوم» داخل صفحة التقارير."""
    def __init__(self, con, user=None, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(12)
        # ملخص اليوم في صندوق أبيض
        summary = QGroupBox("ملخص اليوم")
        sbox = QVBoxLayout(summary)
        # شريط الفترة متدفق: يلتف لصف ثانٍ على الشاشة الضيقة بدل أن يدفع
        # الملخص أعرض من الشاشة (كان عرضه الأدنى 734 من 768 المتاحة).
        bar = FlowLayout()
        self.period = QComboBox(); self.period.addItems(["اليوم", "هذا الشهر", "تخصيص"])
        self.period.currentTextChanged.connect(self._on_period)
        self.from_date = QDateEdit(QDate.currentDate())
        self.from_date.setDisplayFormat("yyyy-MM-dd")
        self.to_date = QDateEdit(QDate.currentDate())
        self.to_date.setDisplayFormat("yyyy-MM-dd")
        self.from_date.setEnabled(False); self.to_date.setEnabled(False)
        btn = QPushButton("تحديث"); btn.clicked.connect(self.refresh)
        bar.addWidget(QLabel("الفترة:")); bar.addWidget(self.period)
        bar.addWidget(QLabel("من:")); bar.addWidget(self.from_date)
        bar.addWidget(QLabel("إلى:")); bar.addWidget(self.to_date)
        bar.addWidget(btn)
        sbox.addLayout(bar)
        # بطاقات الأرقام في تخطيط متدفق: 4 في الصف على الشاشة الواسعة،
        # وتلتف لصفين أو أقل على الشاشة الضيقة — بلا قص وبلا تمرير أفقي
        flow = FlowLayout()
        flow.setSpacing(12)
        self.cards = {}
        for i, key in enumerate(["sales_today", "gross_profit", "net_profit", "purchases",
                                 "expenses", "cash", "customers_debt", "suppliers_due"]):
            labels = {"sales_today": "المبيعات", "gross_profit": "إجمالي الربح", "net_profit": "صافي الربح",
                      "purchases": "المشتريات", "expenses": "المصروفات", "cash": "رصيد الصندوق",
                      "customers_debt": "ديون العملاء", "suppliers_due": "مستحقات الموردين"}
            card, val, cur_lab = stat_card(labels[key], "0.000")
            card.setMinimumWidth(200)
            self.cards[key] = (val, cur_lab)
            flow.addWidget(card)
        sbox.addLayout(flow)
        lay.addWidget(summary)
        chart_box = QGroupBox("مبيعات الفترة (يومياً)")
        cbox = QVBoxLayout(chart_box)
        self.chart = SalesChart(); cbox.addWidget(self.chart)
        lay.addWidget(chart_box)
        low_box = QGroupBox("الأصناف منخفضة الكمية")
        lbox = QVBoxLayout(low_box)
        self.low_table = QTableWidget(0, 3)
        self.low_table.setHorizontalHeaderLabels(["الصنف", "الكمية", "حد إعادة الطلب"])
        self.low_table.setMaximumHeight(170)
        lbox.addWidget(self.low_table)
        lay.addWidget(low_box)
        inv_box = QGroupBox("آخر الفواتير")
        ibox = QVBoxLayout(inv_box)
        self.inv_table = QTableWidget(0, 5)
        self.inv_table.setHorizontalHeaderLabels(["الرقم", "التاريخ", "العميل", "الإجمالي", "المتبقي"])
        self.inv_table.setMaximumHeight(170)
        ibox.addWidget(self.inv_table)
        lay.addWidget(inv_box)
        self.refresh()
    def set_user(self, user):
        self.user = user; self.refresh()
    def _on_period(self, text):
        custom = text == "تخصيص"
        self.from_date.setEnabled(custom); self.to_date.setEnabled(custom)
        if text == "اليوم":
            self.from_date.setDate(QDate.currentDate()); self.to_date.setDate(QDate.currentDate())
        elif text == "هذا الشهر":
            d = date.today()
            self.from_date.setDate(QDate(d.year, d.month, 1)); self.to_date.setDate(QDate.currentDate())
        self.refresh()
    def _range(self):
        return self.from_date.date().toString("yyyy-MM-dd"), self.to_date.date().toString("yyyy-MM-dd")
    def refresh(self):
        if self.con is None:
            return
        start, end = self._range()
        try:
            d = profit(self.con, start, end)
        except Exception:
            d = {}
        cur = self.con.execute("SELECT value FROM settings WHERE key='base_currency'").fetchone()
        curr = cur["value"] if cur else BASE_CURRENCY
        # ألوان قيم البطاقات حسب معناها المالي: ربح أخضر، خسارة/مصروف أحمر،
        # مبيعات وصندوق كحلي، ديون العملاء كهرماني، مستحقات الموردين أحمر.
        value_colors = {"sales_today": COLORS["navy"], "gross_profit": COLORS["green"],
                        "purchases": COLORS["muted"], "expenses": COLORS["red"],
                        "cash": COLORS["navy"], "customers_debt": "#B7791F",
                        "suppliers_due": COLORS["red"]}
        for key, (val, cur_lab) in self.cards.items():
            val.setText(fmt_amount(d.get(key, 0), curr))
            cur_lab.setText("")  # بلا تسمية عملة — أمر شُهدي 2026-12-09
            if key == "net_profit":
                color = COLORS["green"] if (d.get(key, 0) or 0) >= 0 else COLORS["red"]
            else:
                color = value_colors[key]
            val.setStyleSheet(f"color: {color};")
        # بيانات الرسم: مبيعات يومية
        rows = self.con.execute(
            "SELECT date, SUM(total) t FROM sales_invoices WHERE date BETWEEN ? AND ? AND status='posted' GROUP BY date ORDER BY date",
            (start, end)).fetchall()
        self.chart.set_data([(r["date"][5:], r["t"] or 0) for r in rows])
        # منخفض الكمية — تنبيه بالألوان: الكمية بالأحمر لأنها عند الحد أو تحته.
        lows = low_stock(self.con)
        self.low_table.setRowCount(len(lows))
        for i, p in enumerate(lows):
            self.low_table.setItem(i, 0, QTableWidgetItem(p["name"]))
            qty_cell = QTableWidgetItem(fmt_qty(p["qty"]))
            qty_cell.setBackground(QColor(COLORS["red_bg"]))
            qty_cell.setForeground(QColor(COLORS["red"]))
            self.low_table.setItem(i, 1, qty_cell)
            self.low_table.setItem(i, 2, QTableWidgetItem(fmt_qty(p["reorder_level"])))
        invs = self.con.execute(
            "SELECT i.number, i.date, COALESCE(c.name,'نقدي') cust, i.total, i.remaining FROM sales_invoices i "
            "LEFT JOIN customers c ON c.id=i.customer_id ORDER BY i.id DESC LIMIT 10").fetchall()
        self.inv_table.setRowCount(len(invs))
        for i, r in enumerate(invs):
            for j, v in enumerate([r["number"], r["date"], r["cust"], fmt_money(r["total"], curr), fmt_money(r["remaining"], curr)]):
                cell = QTableWidgetItem(str(v))
                # المتبقي غير الصفر: دين لم يُسدَّد بعد — بالأحمر ليلفت النظر فوراً
                if j == 4 and (r["remaining"] or 0) > 0:
                    cell.setForeground(QColor(COLORS["red"]))
                    f = cell.font(); f.setBold(True); cell.setFont(f)
                self.inv_table.setItem(i, j, cell)
        align_numbers(self.low_table, (1, 2))
        align_numbers(self.inv_table, (3, 4))
        fit_table(self.low_table, 0)
        fit_table(self.inv_table, 2)
class DashboardPage(QWidget):
    """الشاشة الرئيسية: ملخص اليوم (مبيعات اليوم، الربح، الصندوق، منخفض
    الكمية، آخر الفواتير) في الأعلى، وزرا نقطة البيع والترجيع الكبيران
    في شريط أزرق أسفلها — بدون اسم وبدون شعار."""
    def __init__(self, con, user=None, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(12)
        # بطاقة المستخدم الحالية في الأعلى (مثل الأنظمة الكبيرة): الاسم والدور ظاهران بوضوح.
        self.user_card = QFrame()
        self.user_card.setStyleSheet(
            f"QFrame {{ background: white; border: 1px solid {COLORS['grey']}; "
            f"border-right: 5px solid {COLORS['gold']}; border-radius: 6px; }}")
        u_lay = QHBoxLayout(self.user_card)
        u_lay.setContentsMargins(14, 8, 14, 8)
        self.user_label = QLabel("")
        self.user_label.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {COLORS['navy']};")
        u_lay.addWidget(self.user_label)
        u_lay.addStretch()
        self.user_role = QLabel("")
        self.user_role.setStyleSheet(
            f"background: {COLORS['royal']}; color: white; font-size: 13px; "
            "font-weight: bold; border-radius: 10px; padding: 4px 12px;")
        u_lay.addWidget(self.user_role)
        lay.addWidget(self.user_card)
        # ملخص اليوم أولاً (قابل للتمرير)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        self.summary = SummaryPanel(con, user)
        scroll.setWidget(self.summary)
        lay.addWidget(scroll, 1)
        # شريط أسفل الملخص: تلميح العملة + زرا البيع والترجيع
        bar = QFrame()
        bar.setStyleSheet(
            "QFrame { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, "
            f"stop:0 {COLORS['navy']}, stop:1 {COLORS['royal']}); border: none; }}"
            "QLabel { background: transparent; color: white; }")
        b_lay = QVBoxLayout(bar)
        b_lay.setContentsMargins(20, 14, 20, 16)
        b_lay.setSpacing(10)
        self.hint = QLabel("")
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setStyleSheet("font-size: 14px; color: #D6E4F5;")
        b_lay.addWidget(self.hint)
        btns = QHBoxLayout()
        btns.addStretch()
        self.pos_btn = QPushButton("نقطة بيع")
        self.pos_btn.setObjectName("posBtn")
        self.pos_btn.setMinimumSize(260, 84)
        self.pos_btn.clicked.connect(self._go_pos)
        btns.addWidget(self.pos_btn)
        btns.addSpacing(32)
        self.ret_btn = QPushButton("نقطة ترجيع")
        self.ret_btn.setObjectName("retBtn")
        self.ret_btn.setMinimumSize(260, 84)
        self.ret_btn.clicked.connect(self._go_returns)
        btns.addWidget(self.ret_btn)
        btns.addStretch()
        b_lay.addLayout(btns)
        # أزرار سريعة لأعمال اليوم — ضغطة واحدة تفتح الشاشة المطلوبة مباشرة
        quick = QHBoxLayout()
        quick.addStretch()
        for label, slot in (("شراء جديد", self._go_purchases),
                            ("صنف جديد", self._go_new_product),
                            ("تحصيل", self._go_collect),
                            ("مصروف", self._go_expense)):
            b = QPushButton(label)
            b.setObjectName("ghost")
            b.setMinimumSize(150, 56)
            b.setStyleSheet("font-size: 16px; font-weight: bold;")
            b.clicked.connect(slot)
            quick.addWidget(b)
        quick.addStretch()
        b_lay.addLayout(quick)
        lay.addWidget(bar)
        self.refresh()
    def _go_purchases(self):
        win = self.window()
        if win is not None and hasattr(win, "open_purchases_window"):
            win.open_purchases_window()
    def _go_new_product(self):
        win = self.window()
        if win is not None and hasattr(win, "show_page"):
            win.show_page("بطاقة صنف")
            page = win.pages.get("بطاقة صنف")
            if page and hasattr(page, "_add"):
                page._add()
    def _go_collect(self):
        win = self.window()
        if win is not None and hasattr(win, "show_page"):
            win.show_page("بطاقة عميل")
    def _go_expense(self):
        win = self.window()
        if win is not None and hasattr(win, "show_page"):
            win.show_page("الصندوق والمصروفات")
            page = win.pages.get("الصندوق والمصروفات")
            if page and hasattr(page, "_on_expense"):
                page._on_expense()
    def _go_pos(self):
        win = self.window()
        if win is not None and hasattr(win, "open_pos_window"):
            win.open_pos_window()
    def _go_returns(self):
        win = self.window()
        if win is not None and hasattr(win, "_open_returns"):
            win._open_returns()
    def set_user(self, user):
        self.user = user
        self.summary.set_user(user)
        self._refresh_user_card()
    def _refresh_user_card(self):
        u = self.user or {}
        self.user_label.setText(f"المستخدم: {u.get('full_name') or u.get('username') or '—'}")
        self.user_role.setText(f"الدور: {role_name(u.get('role')) if u.get('role') else '—'}")
    def refresh(self):
        if self.con is None:
            return
        cur = get_setting(self.con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        self.hint.setText(f"العملة: {currency_label(cur)}")
        self._refresh_user_card()
        self.summary.refresh()
