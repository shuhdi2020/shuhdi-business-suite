# -*- coding: utf-8 -*-
"""بطاقة الصنف — كما في نظام دلفي للتجارة: أسعار متعددة (قطاعي/دستة/عبوة/جملة)،
عدد القطع في العبوة، نكهات لكل نكهة باركودها، وطباعة باركود.
التنبيه بالألوان: الكمية عند حد الطلب أو تحته بالأحمر، والقريبة منه بالكهرماني."""
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QComboBox, QDoubleSpinBox,
                               QDialog, QFormLayout, QHeaderView, QScrollArea)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from ..services import create_product, update_product, set_product_qty, add_flavor, list_flavors, delete_flavor
from ..config import BASE_CURRENCY, currency_decimals, COLORS, stock_ref_name
from ..database import get_setting
from .theme import fmt_money, fmt_qty, section_label, align_numbers, fit_table, chain_enter, input_text, msg_error, msg_warn
from .barcode import barcode_label_html
from .printing import print_html

DOZEN_QTY = 12  # الدستة = 12 قطعة (كما في نظام دلفي)


class ProductDialog(QDialog):
    def __init__(self, con, product=None, parent=None):
        super().__init__(parent)
        self.con, self.product = con, product
        self.setWindowTitle("بطاقة صنف — تعديل" if product else "بطاقة صنف — إضافة")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setSpacing(6)
        # المحتوى داخل منطقة تمرير كشبكة أمان للشاشات القصيرة فقط؛
        # الترتيب الجديد (قسم «السعر والمخزون» + طيّة) يجعل البطاقة
        # تتسع بلا تمرير على الشاشات العادية، وزرا الحفظ/الطباعة
        # مثبتان أسفل النافذة دائماً.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        self._scroll = scroll
        content = QWidget()
        self._content = content
        clay = QVBoxLayout(content)
        clay.setSpacing(6)
        scroll.setWidget(content)
        dec = currency_decimals(get_setting(con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY)
        p = product or {}

        def spin(value=0):
            s = QDoubleSpinBox()
            s.setRange(0, 10 ** 9)
            s.setDecimals(dec)
            s.setValue(value or 0)
            return s

        # --- بيانات الصنف ---
        clay.addWidget(section_label("بيانات الصنف"))
        form = QFormLayout()
        self.name = QLineEdit(p.get("name") or "")
        self.barcode = QLineEdit(p.get("barcode") or "")
        self.category = QComboBox()
        self.category.addItem("بدون تصنيف", None)
        for r in con.execute("SELECT id, name FROM categories ORDER BY name").fetchall():
            self.category.addItem(r["name"], r["id"])
        if p.get("category_id"):
            idx = self.category.findData(p["category_id"])
            if idx >= 0:
                self.category.setCurrentIndex(idx)
        self.unit = QLineEdit(p.get("unit") or "قطعة")
        form.addRow("اسم الصنف:", self.name)
        form.addRow("الباركود:", self.barcode)
        form.addRow("التصنيف:", self.category)
        form.addRow("الوحدة:", self.unit)
        clay.addLayout(form)

        # --- السعر والمخزون: صفان متوازيان يظهران من أول نظرة ---
        # اليمين: سعر الشراء وسعر البيع. اليسار: الكمية الحالية وحد
        # إعادة الطلب — أهم رقمين بعد السعر، كانا تحت التمرير في قسم
        # «المخزون» فلا يظهران من أول نظرة.
        clay.addWidget(section_label("السعر والمخزون"))
        self.buy = spin(p.get("purchase_price"))
        self.sell = spin(p.get("sale_price"))
        self.qty = QDoubleSpinBox()
        self.qty.setRange(0, 10 ** 9)
        self.qty.setValue(p.get("qty") or 0)
        # الكمية قابلة للتعديل حتى عند التعديل — زر الحفظ يحفظها عبر
        # set_product_qty (يقيّد الفرق حركة «تعديل يدوي» في سجل الصنف).
        self.reorder = QDoubleSpinBox()
        self.reorder.setRange(0, 10 ** 9)
        self.reorder.setValue(p.get("reorder_level") or 0)
        grid = QGridLayout()
        grid.addWidget(QLabel("سعر الشراء:"), 0, 0)
        grid.addWidget(self.buy, 0, 1)
        grid.addWidget(QLabel("الكمية الحالية:"), 0, 2)
        grid.addWidget(self.qty, 0, 3)
        grid.addWidget(QLabel("سعر البيع (قطاعي):"), 1, 0)
        grid.addWidget(self.sell, 1, 1)
        grid.addWidget(QLabel("حد إعادة الطلب:"), 1, 2)
        grid.addWidget(self.reorder, 1, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        # خانات الأسعار/المخزون جنب بعض في صفين: حدّ أدنى صغير للعرض
        # حتى لا يتجاوز المحتوى عرض النافذة (تلميح العرض الافتراضي
        # لخانة الأرقام 182px فيجعل الشبكة أعرض من النافذة ويظهر
        # شريط تمرير أفقي ويُقصّ نص التصنيف).
        for _w in (self.buy, self.sell, self.qty, self.reorder):
            _w.setMinimumWidth(90)
        clay.addLayout(grid)
        # --- الأسعار الإضافية (مطوية افتراضياً) ---
        # الأسعار المشتقة ذكية: سعر الدستة = سعر البيع × 12، وسعر العبوة =
        # سعر البيع × عدد القطع في العبوة — تُحسب تلقائياً لحظة كتابة سعر
        # البيع، وإن عدّل المستخدم أحدها يدوياً يتوقف البرنامج عن حسابه
        # في هذه النافذة ويحترم تعديله. سعر الجملة يدوي دائماً (لا معادلة له).
        # ولأنها تُحسب تلقائياً، لا داعي لعرضها كل مرة: تبقى خلف سطر واحد.
        self.dozen = spin(p.get("dozen_price"))
        self.pack = spin(p.get("pack_price"))
        self.wholesale = spin(p.get("wholesale_price"))
        self.pack_qty = QDoubleSpinBox()
        self.pack_qty.setRange(0, 10 ** 9)
        self.pack_qty.setDecimals(0)
        self.pack_qty.setValue(p.get("pack_qty") or 0)
        self._fold_btn = QPushButton("أسعار إضافية ▸")
        self._fold_btn.setObjectName("ghost")
        self._fold_btn.clicked.connect(self._toggle_fold)
        clay.addWidget(self._fold_btn)
        self._fold_body = QWidget()
        form4 = QFormLayout(self._fold_body)
        form4.addRow(f"سعر الدستة ({DOZEN_QTY} قطعة):", self.dozen)
        form4.addRow("سعر العبوة:", self.pack)
        form4.addRow("عدد القطع في العبوة:", self.pack_qty)
        form4.addRow("سعر الجملة:", self.wholesale)
        self._fold_body.setVisible(False)
        clay.addWidget(self._fold_body)
        self._auto = False
        self._dozen_touched = False
        self._pack_touched = False
        self.sell.valueChanged.connect(self._on_sell_changed)
        self.pack_qty.valueChanged.connect(self._on_pack_qty_changed)
        self.dozen.valueChanged.connect(self._on_dozen_edited)
        self.pack.valueChanged.connect(self._on_pack_edited)

        # --- النكهات (للصنف المحفوظ فقط) ---
        clay.addWidget(section_label("النكهات — لكل نكهة باركودها"))
        if product:
            self.flav_table = QTableWidget(0, 2)
            self.flav_table.setHorizontalHeaderLabels(["النكهة", "الباركود"])
            self.flav_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            self.flav_table.setMaximumHeight(120)
            clay.addWidget(self.flav_table)
            frow = QHBoxLayout()
            self.flav_name = QLineEdit()
            self.flav_name.setPlaceholderText("اسم النكهة")
            self.flav_code = QLineEdit()
            self.flav_code.setPlaceholderText("باركود النكهة")
            b_flav_add = QPushButton("إضافة نكهة")
            b_flav_add.clicked.connect(self._add_flavor)
            b_flav_del = QPushButton("حذف المحددة")
            b_flav_del.clicked.connect(self._del_flavor)
            frow.addWidget(self.flav_name)
            frow.addWidget(self.flav_code)
            frow.addWidget(b_flav_add)
            frow.addWidget(b_flav_del)
            clay.addLayout(frow)
            self._refresh_flavors()
        else:
            clay.addWidget(QLabel("احفظ الصنف أولاً، ثم أضف نكهاته من التعديل."))
        # أي مساحة زائدة عمودياً تذهب هنا، لا إلى تمديد الخانات.
        clay.addStretch(1)

        # --- أزرار (مثبتة أسفل النافذة دائماً، خارج منطقة التمرير) ---
        lay.addWidget(scroll, 1)
        brow = QHBoxLayout()
        btn = QPushButton("حفظ")
        btn.setObjectName("gold")
        btn.clicked.connect(self._save)
        brow.addWidget(btn)
        b_print = QPushButton("طباعة باركود")
        b_print.setObjectName("ghost")
        b_print.clicked.connect(self._print_barcode)
        brow.addWidget(b_print)
        lay.addLayout(brow)
        self._fit_height()
        # Enter ينقّل بين الخانات الظاهرة وآخر خانة تحفظ — بلا فأرة
        # (التصنيف قائمة، يُتخطى). الخانات المطوية لها سلسلتها الخاصة
        # وتنتهي بالرجوع إلى الكمية، فلا يتوقف Enter عند خانة مخفية.
        chain_enter([self.name, self.barcode, self.unit, self.buy, self.sell,
                     self.qty, self.reorder],
                    final=self._save)
        chain_enter([self.dozen, self.pack, self.pack_qty, self.wholesale],
                    final=lambda: self.qty.setFocus())
        if product:
            chain_enter([self.flav_name, self.flav_code], final=self._add_flavor)

    def _fit_height(self):
        """ارتفاع النافذة بحسب محتواها، ولا يتجاوز الشاشة أبداً:
        على الشاشات القصيرة تصغر النافذة ويتولى التمرير باقي
        المحتوى، وزر «حفظ» يبقى ظاهراً."""
        try:
            avail_h = self.screen().availableGeometry().height()
        except Exception:
            avail_h = 800
        need = self._content.layout().totalMinimumSize().height() + 120
        self.resize(560, max(420, min(need, avail_h - 60)))

    def _toggle_fold(self):
        open_ = not self._fold_body.isVisible()
        self._fold_body.setVisible(open_)
        self._fold_btn.setText("أسعار إضافية ▾" if open_ else "أسعار إضافية ▸")
        self._fit_height()

    def _set_auto(self, box, value):
        """يضبط قيمة مشتقة برمجياً دون اعتبارها تعديلاً يدوياً من المستخدم."""
        self._auto = True
        try:
            box.setValue(value)
        finally:
            self._auto = False

    def _on_sell_changed(self, value):
        if self._auto:
            return
        if not self._dozen_touched:
            self._set_auto(self.dozen, value * DOZEN_QTY)
        if not self._pack_touched and self.pack_qty.value() > 0:
            self._set_auto(self.pack, value * self.pack_qty.value())

    def _on_pack_qty_changed(self, value):
        if self._auto:
            return
        if not self._pack_touched and value > 0:
            self._set_auto(self.pack, self.sell.value() * value)

    def _on_dozen_edited(self, _value):
        if not self._auto:
            self._dozen_touched = True

    def _on_pack_edited(self, _value):
        if not self._auto:
            self._pack_touched = True

    def _refresh_flavors(self):
        rows = list_flavors(self.con, self.product["id"])
        self.flav_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.flav_table.setItem(i, 0, QTableWidgetItem(r["name"]))
            self.flav_table.setItem(i, 1, QTableWidgetItem(r["barcode"] or ""))
            self.flav_table.item(i, 0).setData(Qt.UserRole, r["id"])

    def _add_flavor(self):
        name = self.flav_name.text().strip()
        code = self.flav_code.text().strip()
        if not name:
            msg_warn(self, "تنبيه", "اكتب اسم النكهة أولاً.")
            return
        try:
            add_flavor(self.con, self.product["id"], name, code or None)
        except Exception as e:
            msg_error(self, "تعذّر الإضافة", str(e))
            return
        self.flav_name.clear()
        self.flav_code.clear()
        self._refresh_flavors()

    def _del_flavor(self):
        row = self.flav_table.currentRow()
        if row < 0:
            msg_warn(self, "تنبيه", "اختر نكهة من الجدول أولاً.")
            return
        delete_flavor(self.con, self.flav_table.item(row, 0).data(Qt.UserRole))
        self._refresh_flavors()

    def _print_barcode(self):
        code = self.barcode.text().strip()
        if not code:
            msg_warn(self, "تنبيه", "اكتب الباركود أولاً.")
            return
        try:
            cur = self._cur()
            html = barcode_label_html(
                self.name.text().strip() or "صنف",
                code,
                f"سعر البيع: {fmt_money(self.sell.value(), cur)}")
            print_html(self, html, size="thermal")
        except Exception as e:
            msg_error(self, "تعذّرت الطباعة", str(e))

    def _cur(self):
        try:
            return get_setting(self.con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        except Exception:
            return BASE_CURRENCY

    def _fields(self):
        return {
            "name": self.name.text().strip(),
            "barcode": self.barcode.text().strip() or None,
            "category_id": self.category.currentData(),
            "unit": self.unit.text().strip() or "قطعة",
            "purchase_price": self.buy.value(),
            "sale_price": self.sell.value(),
            "dozen_price": self.dozen.value(),
            "pack_price": self.pack.value(),
            "pack_qty": self.pack_qty.value(),
            "wholesale_price": self.wholesale.value(),
            "reorder_level": self.reorder.value(),
        }

    def _save(self):
        if not self.name.text().strip():
            msg_warn(self, "خطأ", "أدخل اسم الصنف.")
            return
        try:
            if self.product:
                update_product(self.con, self.product["id"], **self._fields())
                # زر الحفظ يحفظ الكمية أيضاً: الفرق يُقيَّد «تعديل يدوي».
                set_product_qty(self.con, self.product["id"], self.qty.value())
            else:
                create_product(self.con, qty=self.qty.value(), **self._fields())
        except Exception as e:
            msg_error(self, "تعذّر الحفظ", str(e))
            return
        self.accept()


class InventoryPage(QWidget):
    def _cur(self):
        """العملة الأساسية الحالية من الإعدادات (افتراضياً SDG)."""
        try:
            return get_setting(self.con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        except Exception:
            return BASE_CURRENCY

    def __init__(self, con, user=None, parent=None):
        super().__init__(parent)
        self.con, self.user = con, user
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(8)
        title = QLabel("بطاقة صنف — المخزون")
        title.setObjectName("title")
        lay.addWidget(title)

        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("ابحث بالاسم أو الباركود…")
        self.search.textChanged.connect(self.refresh)
        self.cat_filter = QComboBox()
        self.cat_filter.addItem("كل التصنيفات", None)
        self.cat_filter.currentIndexChanged.connect(self.refresh)
        b_add = QPushButton("إضافة صنف")
        b_add.setObjectName("gold")
        b_add.clicked.connect(self._add)
        b_edit = QPushButton("تعديل المحدد")
        b_edit.clicked.connect(self._edit)
        b_cat = QPushButton("إضافة تصنيف")
        b_cat.setObjectName("ghost")
        b_cat.clicked.connect(self._add_category)
        top.addWidget(self.search)
        top.addWidget(self.cat_filter)
        top.addWidget(b_add)
        top.addWidget(b_edit)
        top.addWidget(b_cat)
        lay.addLayout(top)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(["الصنف", "الباركود", "سعر الشراء",
                                              "سعر البيع", "سعر الدستة", "سعر العبوة",
                                              "الكمية", "حد إعادة الطلب"])
        self.table.setMaximumHeight(380)
        fit_table(self.table, 0)
        self.table.itemSelectionChanged.connect(self._show_movements)
        lay.addWidget(self.table)

        lay.addWidget(section_label("حركة الصنف المحدد:"))
        self.mov = QTableWidget(0, 5)
        self.mov.setHorizontalHeaderLabels(["التاريخ", "نوع الحركة", "التغير", "التكلفة", "المرجع"])
        self.mov.setMaximumHeight(220)
        fit_table(self.mov, 4)
        lay.addWidget(self.mov)
        self.refresh()

    def set_user(self, user):
        self.user = user

    def refresh(self):
        if self.con is None:
            return
        cur_cat = self.cat_filter.currentData()
        self.cat_filter.blockSignals(True)
        self.cat_filter.clear()
        self.cat_filter.addItem("كل التصنيفات", None)
        for r in self.con.execute("SELECT id, name FROM categories ORDER BY name").fetchall():
            self.cat_filter.addItem(r["name"], r["id"])
        if cur_cat is not None:
            idx = self.cat_filter.findData(cur_cat)
            if idx >= 0:
                self.cat_filter.setCurrentIndex(idx)
        self.cat_filter.blockSignals(False)
        q = self.search.text().strip()
        sql = ("SELECT p.*, COALESCE(c.name,'') cat FROM products p LEFT JOIN categories c ON c.id=p.category_id "
               "WHERE p.active=1 AND (p.name LIKE ? OR p.barcode LIKE ? "
               "OR EXISTS (SELECT 1 FROM product_flavors f WHERE f.product_id=p.id AND f.barcode LIKE ?))")
        params = [f"%{q}%", f"%{q}%", f"%{q}%"]
        if self.cat_filter.currentData() is not None:
            sql += " AND p.category_id=?"
            params.append(self.cat_filter.currentData())
        rows = self.con.execute(sql, params).fetchall()
        cur = self._cur()
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r["name"], r["barcode"] or "",
                    fmt_money(r["purchase_price"], cur), fmt_money(r["sale_price"], cur),
                    fmt_money(r["dozen_price"] or 0, cur), fmt_money(r["pack_price"] or 0, cur),
                    fmt_qty(r["qty"]), fmt_qty(r["reorder_level"])]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                # الجدول للعرض فقط — خلية قابلة للكتابة بلا حفظ كانت توهم
                # المستخدم أن تعديلها يغيّر المخزون ثم يرجع صفراً.
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(i, j, it)
            self.table.item(i, 0).setData(Qt.UserRole, r["id"])
            # تنبيه الألوان: الكمية عند الحد أو تحته بالأحمر، والقريبة منه بالكهرماني.
            qty, reord = r["qty"] or 0, r["reorder_level"] or 0
            cell = self.table.item(i, 6)
            if reord > 0 and qty <= reord:
                cell.setBackground(QColor(COLORS["red_bg"]))
                cell.setForeground(QColor(COLORS["red"]))
            elif reord > 0 and qty <= reord * 1.5:
                cell.setBackground(QColor(COLORS["amber_bg"]))
                cell.setForeground(QColor(COLORS["amber"]))
        align_numbers(self.table, (2, 3, 4, 5, 6, 7))
        align_numbers(self.mov, (2, 3))
        fit_table(self.table, 0)
        fit_table(self.mov, 4)

    def _selected_id(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        return self.table.item(row, 0).data(Qt.UserRole)

    def _open_card(self, row=None):
        """بطاقة الصنف حوار غير مشروط: يبقى مفتوحاً ويمكن التنقل لباقي
        الشاشات أثناءه؛ إن كانت بطاقة مفتوحة تُغلق وتُفتح المطلوبة بدل نسخة ثانية."""
        if getattr(self, "_card_dlg", None) is not None:
            try:
                self._card_dlg.close()
            except RuntimeError:
                pass
            self._card_dlg = None
        dlg = ProductDialog(self.con, row, self)
        self._card_dlg = dlg
        dlg.finished.connect(lambda _r: self.refresh())
        dlg.finished.connect(lambda _r: setattr(self, "_card_dlg", None))
        dlg.show()

    def _add(self):
        self._open_card(None)

    def _edit(self):
        pid = self._selected_id()
        if not pid:
            msg_warn(self, "تنبيه", "اختر صنفاً من الجدول أولاً.")
            return
        row = self.con.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        self._open_card(dict(row))

    def _add_category(self):
        name, ok = input_text(self, "إضافة تصنيف", "اسم التصنيف:")
        if ok and name.strip():
            try:
                self.con.execute("INSERT INTO categories(name) VALUES(?)", (name.strip(),))
                self.con.commit()
                self.refresh()
            except Exception as e:
                msg_error(self, "خطأ", str(e))

    def _show_movements(self):
        pid = self._selected_id()
        if pid is None:
            self.mov.setRowCount(0)
            return
        rows = self.con.execute(
            "SELECT created_at, ref_type, qty_change, cost, ref_id FROM stock_movements WHERE product_id=? ORDER BY id DESC LIMIT 50",
            (pid,)).fetchall()
        self.mov.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, v in enumerate([r["created_at"], stock_ref_name(r["ref_type"]), fmt_qty(r["qty_change"]), fmt_money(r["cost"], self._cur()), str(r["ref_id"] or "")]):
                it = QTableWidgetItem(str(v))
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.mov.setItem(i, j, it)
        align_numbers(self.mov, (2, 3))
        fit_table(self.mov, 4)
