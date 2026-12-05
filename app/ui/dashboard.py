# -*- coding: utf-8 -*-
"""لوحة التحكم: أرقام حقيقية حسب الفترة، رسم بياني مرسوم بـ QPainter، منخفض الكمية، آخر الفواتير."""
from datetime import date, timedelta
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                               QDateEdit, QPushButton, QTableWidget, QTableWidgetItem,
                               QGridLayout, QGroupBox, QFrame, QScrollArea)
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtCore import Qt, QDate
from ..config import COLORS
from ..services import dashboard, profit, low_stock
from .theme import fmt_money, stat_card, align_numbers


class SalesChart(QWidget):
    """أعمدة مبيعات مرسومة يدوياً بـ QPainter — بدون مكتبة خارجية."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = []  # [(label, value)]
        self.setMinimumHeight(180)

    def set_data(self, data):
        self.data = data or []
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.data:
            p.drawText(self.rect(), Qt.AlignCenter, "لا توجد مبيعات في هذه الفترة")
            return
        mx = max(v for _, v in self.data) or 1
        w, h = self.width(), self.height()
        n = len(self.data)
        bw = max(10, (w - 20) // n - 8)
        for i, (label, value) in enumerate(self.data):
            bh = int((h - 50) * value / mx)
            x = 10 + i * (bw + 8)
            p.setBrush(QColor(COLORS["royal"])); p.setPen(Qt.NoPen)
            p.drawRect(x, h - 30 - bh, bw, bh)
            p.setPen(QPen(QColor(COLORS["text"])))
            p.drawText(x - 4, h - 30 - bh - 4, bw + 8, 14, Qt.AlignCenter, f"{value:,.0f}")
            p.drawText(x - 4, h - 26, bw + 8, 20, Qt.AlignCenter, label)


class DashboardPage(QWidget):
    """الشاشة الرئيسية على نمط الفيديو: لوحة زرقاء بزرّين كبيرين
    (نقطة بيع أخضر / نقطة ترجيع أحمر)، ثم ملخص اليوم ورسم المبيعات
    وآخر الفواتير — بدون اسم وبدون شعار."""

    def __init__(self, con, user=None, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        # المحتوى داخل منطقة تمرير حتى لا يُقصّ على الشاشات القصيرة
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(10)

        # اللوحة الزرقاء (شاشة البداية): زران كبيران فقط — بدون اسم وبدون شعار
        splash = QFrame()
        splash.setStyleSheet(
            "QFrame { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, "
            "stop:0 #0A2A5E, stop:1 #1F5FA8); border: 1px solid #174A7C; border-radius: 4px; }"
            "QLabel { background: transparent; color: white; }")
        s_lay = QVBoxLayout(splash)
        s_lay.setContentsMargins(20, 18, 20, 18)
        s_lay.setSpacing(12)
        hint = QLabel("العملة: الدينار الليبي (LYD) — 3 خانات عشرية")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet("font-size: 13px; color: #D6E4F5;")
        s_lay.addWidget(hint)
        btns = QHBoxLayout()
        btns.addStretch()
        self.pos_btn = QPushButton("نقطة بيع")
        self.pos_btn.setObjectName("gold")
        self.pos_btn.setMinimumSize(230, 92)
        self.pos_btn.setStyleSheet("font-size: 20px; font-weight: bold;")
        self.pos_btn.clicked.connect(self._go_pos)
        btns.addWidget(self.pos_btn)
        btns.addSpacing(24)
        self.ret_btn = QPushButton("نقطة ترجيع")
        self.ret_btn.setObjectName("danger")
        self.ret_btn.setMinimumSize(230, 92)
        self.ret_btn.setStyleSheet("font-size: 20px; font-weight: bold;")
        self.ret_btn.clicked.connect(self._go_returns)
        btns.addWidget(self.ret_btn)
        btns.addStretch()
        s_lay.addLayout(btns)
        lay.addWidget(splash)

        # ملخص اليوم في صندوق أبيض
        summary = QGroupBox("ملخص اليوم")
        sbox = QVBoxLayout(summary)
        bar = QHBoxLayout()
        self.period = QComboBox(); self.period.addItems(["اليوم", "هذا الشهر", "تخصيص"])
        self.period.currentTextChanged.connect(self._on_period)
        self.from_date = QDateEdit(QDate.currentDate()); self.from_date.setCalendarPopup(True)
        self.from_date.setDisplayFormat("yyyy-MM-dd")
        self.to_date = QDateEdit(QDate.currentDate()); self.to_date.setCalendarPopup(True)
        self.to_date.setDisplayFormat("yyyy-MM-dd")
        self.from_date.setEnabled(False); self.to_date.setEnabled(False)
        btn = QPushButton("تحديث"); btn.clicked.connect(self.refresh)
        bar.addWidget(QLabel("الفترة:")); bar.addWidget(self.period)
        bar.addWidget(QLabel("من:")); bar.addWidget(self.from_date)
        bar.addWidget(QLabel("إلى:")); bar.addWidget(self.to_date)
        bar.addWidget(btn); bar.addStretch()
        sbox.addLayout(bar)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.cards = {}
        for i, key in enumerate(["sales_today", "gross_profit", "net_profit", "purchases",
                                 "expenses", "cash", "customers_debt", "suppliers_due"]):
            labels = {"sales_today": "المبيعات", "gross_profit": "إجمالي الربح", "net_profit": "صافي الربح",
                      "purchases": "المشتريات", "expenses": "المصروفات", "cash": "رصيد الصندوق",
                      "customers_debt": "ديون العملاء", "suppliers_due": "مستحقات الموردين"}
            card, val = stat_card(labels[key], "0.000")
            self.cards[key] = val
            grid.addWidget(card, i // 4, i % 4)
        sbox.addLayout(grid)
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

        scroll = QScrollArea()
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        page_lay = QVBoxLayout(self)
        page_lay.setContentsMargins(0, 0, 0, 0)
        page_lay.addWidget(scroll)
        self.refresh()

    def _go_pos(self):
        win = self.window()
        if win is not None and hasattr(win, "show_page"):
            win.show_page("نقطة بيع")

    def _go_returns(self):
        win = self.window()
        if win is not None and hasattr(win, "_open_returns"):
            win._open_returns()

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
        curr = cur["value"] if cur else "LYD"
        for key, val in self.cards.items():
            val.setText(fmt_money(d.get(key, 0), curr))
        # بيانات الرسم: مبيعات يومية
        rows = self.con.execute(
            "SELECT date, SUM(total) t FROM sales_invoices WHERE date BETWEEN ? AND ? AND status='posted' GROUP BY date ORDER BY date",
            (start, end)).fetchall()
        self.chart.set_data([(r["date"][5:], r["t"] or 0) for r in rows])
        # منخفض الكمية
        lows = low_stock(self.con)
        self.low_table.setRowCount(len(lows))
        for i, p in enumerate(lows):
            self.low_table.setItem(i, 0, QTableWidgetItem(p["name"]))
            self.low_table.setItem(i, 1, QTableWidgetItem(str(p["qty"])))
            self.low_table.setItem(i, 2, QTableWidgetItem(str(p["reorder_level"])))
        invs = self.con.execute(
            "SELECT i.number, i.date, COALESCE(c.name,'نقدي') cust, i.total, i.remaining FROM sales_invoices i "
            "LEFT JOIN customers c ON c.id=i.customer_id ORDER BY i.id DESC LIMIT 10").fetchall()
        self.inv_table.setRowCount(len(invs))
        for i, r in enumerate(invs):
            for j, v in enumerate([r["number"], r["date"], r["cust"], fmt_money(r["total"], curr), fmt_money(r["remaining"], curr)]):
                self.inv_table.setItem(i, j, QTableWidgetItem(str(v)))
        align_numbers(self.low_table, (1, 2))
        align_numbers(self.inv_table, (3, 4))
        self.low_table.resizeColumnsToContents()
        self.inv_table.resizeColumnsToContents()
