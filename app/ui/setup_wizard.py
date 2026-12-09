# -*- coding: utf-8 -*-
"""معالج الإعداد الأولي: اسم المحل، العملة، الطابعة، إنشاء حساب المدير.

لا توجد كلمة مرور افتراضية: يختار المستخدم اسم المستخدم وكلمة المرور
الخاصين بحساب المدير أثناء الإعداد الأولي."""
from PySide6.QtWidgets import (QApplication, QWizard, QWizardPage, QVBoxLayout,
                               QLineEdit, QComboBox, QLabel, QScrollArea,
                               QWidget, QHBoxLayout, QPushButton)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from ..config import BASE_CURRENCY, CURRENCIES, COLORS, currency_name
from ..database import set_setting, get_setting
from ..services import create_user
from .theme import developer_credit_footer, brand_band, chain_enter, msg_warn, msg_error
from PySide6.QtCore import QEvent, QObject, Qt


def _field_row(label_text, widget):
    """صف إدخال واحد: التسمية فوق الحقل بكامل العرض — كشاشة الدخول.
    لا تسمية بجانب الحقل إطلاقاً: التسمية الجانبية تضيق الحقل وتدفع
    النصوص للتداخل على خطوط ويندوز الأعرض (كما حدث في صفحة حساب
    المدير في v1.0.5 على لابتوب شُهدي)."""
    lay = QVBoxLayout()
    lay.setSpacing(2)
    lab = QLabel(label_text)
    lab.setStyleSheet(f"font-weight: bold; color: {COLORS['navy']};")
    lay.addWidget(lab)
    lay.addWidget(widget)
    return lay


def _nav_row(wizard, last=False):
    """صف أزرار المعالج داخل الصفحة نفسها — تحت آخر حقل مباشرة،
    لا في آخر الشاشة: شريط أزرار QWizard المدمج مثبّت في أسفل
    النافذة فيترك فراغاً كبيراً بين الحقول والأزرار في الصفحات
    القصيرة؛ فأزرارنا هنا جزء من محتوى الصفحة: السابق يميناً،
    التالي/إنهاء في المنتصف، إلغاء يساراً — كما كانت — لكنها
    تجلس تحت آخر حقل مباشرة، وتحت الأزرار يأتي تذييل المطور.
    الأزرار كحلية كزر الدخول (نمط QWizard ينطبق عليها لأنها
    أبناء للمعالج)."""
    row = QHBoxLayout()
    row.setSpacing(10)
    row.addStretch(1)
    back = QPushButton("السابق")
    back.clicked.connect(wizard.back)
    nxt = QPushButton("إنهاء الإعداد" if last else "التالي")
    nxt.clicked.connect(wizard.accept if last else wizard.next)
    cancel = QPushButton("إلغاء")
    cancel.clicked.connect(wizard.reject)
    row.addWidget(back)
    row.addWidget(nxt)
    row.addWidget(cancel)
    row.addStretch(1)
    return row, back


def _page_shell(page, content, extra=None, nav=None):
    """هيكل الصفحة: شريط العلامة الكحلي كامل العرض + جسم عاجي داخل منطقة
    تمرير عمودية — المحتوى يتمدد للأسفل بدل أن يتداخل أو يُقصّ مهما
    كانت الخطوط أعرض على ويندوز. الترتيب من الأعلى: العنوان والوصف،
    الحقول، الملاحظة، صف الأزرار، ثم تذييل المطور تحت الأزرار —
    بلا فاصل مرن يدفع الأزرار والنصوص لآخر الشاشة: كل شيء يجلس
    تحت آخر حقل مباشرة بشكل موزون."""
    outer = QVBoxLayout()
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)
    outer.addWidget(brand_band())
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    body_widget = QWidget()
    body = QVBoxLayout(body_widget)
    body.setContentsMargins(20, 14, 20, 12)
    body.setSpacing(10)
    title, sub = page.header_widgets()
    sub.setWordWrap(True)
    body.addWidget(title)
    body.addWidget(sub)
    body.addLayout(content)
    if extra is not None:
        extra.setWordWrap(True)
        body.addWidget(extra)
    if nav is not None:
        body.addLayout(nav)
    body.addWidget(developer_credit_footer())
    scroll.setWidget(body_widget)
    outer.addWidget(scroll)
    page.setLayout(outer)


class _Page(QWizardPage):
    """صفحة معالج: العنوان والوصف تسميتان خاصتان أسفل الشريط (كحلي عريض
    على عاجي) — لا عنوان QWizard المدمج، لأنه يُرسم فوق الشريط الكحلي
    فيُقرأ داكناً على داكن ويُقصّ عند حواف النافذة."""

    def __init__(self, title, subtitle=""):
        super().__init__()
        self.setTitle("")
        self.setSubTitle("")
        self.setLayoutDirection(Qt.RightToLeft)
        self._title = title
        self._subtitle = subtitle

    def header_widgets(self):
        """عنوان الصفحة + وصفها — يُضافان أعلى محتوى الصفحة."""
        title = QLabel(self._title)
        title.setStyleSheet(f"font-size: 20px; font-weight: bold; color: {COLORS['navy']};")
        sub = QLabel(self._subtitle)
        sub.setStyleSheet(f"font-size: 13px; color: {COLORS['royal']};")
        return title, sub


class SetupWizard(QWizard):
    def __init__(self, con, parent=None):
        super().__init__(parent)
        self.con = con
        self.setWindowTitle("معالج الإعداد الأولي")
        self.setLayoutDirection(Qt.RightToLeft)
        # النافذة تضيق وتلائم محتوى كل صفحة: الصفحات مختلفة الطول
        # (المحل حقان، الطابعات 3 حقول، المدير 4 حقول + ملاحظة)؛
        # ارتفاع ثابت 660 كان يترك فراغاً كبيراً أسفل الصفحات
        # القصيرة. الحد الأدنى 440 يكفي أقصر صفحة، والأقصى هو
        # المساحة المتاحة فعلاً (دون شريط المهام): صفحة المدير بخطوط
        # السمة تحتاج ~717px، و660 الثابت كان يجبرها على التمرير.
        self.setMinimumSize(760, 440)
        self.setMaximumHeight(QApplication.primaryScreen().availableGeometry().height())
        self.resize(760, 600)
        # بلا زر افتراضي: زر «التالي» الافتراضي كان يبتلع Enter في أي خانة
        # فيقفز للصفحة التالية بدل المشي للخانة التالية — وهذا بالضبط ما
        # اشتكى منه شُهدي («الانتر شكلو للتنفيذ فقط»). بلا زر افتراضي،
        # Enter في الخانة ينفذ سلسلة chain_enter وحدها، والزر يُضغط
        # بالفأرة أو بالتاب ثم Enter كالمعتاد.
        self.setFont(QFont("Segoe UI", 12))
        # أزرار كحلية عريضة كزر الدخول — بنفس جمال شاشة الدخول
        self.setStyleSheet(f"""
            QWizard QPushButton {{ background: {COLORS['navy']}; color: white;
                font-size: 15px; font-weight: bold; border-radius: 6px;
                min-width: 96px; min-height: 38px; padding: 6px 16px; }}
            QWizard QPushButton:disabled {{ background: {COLORS['muted']}; }}
        """)
        self.setWizardStyle(QWizard.ModernStyle)
        self.setOption(QWizard.NoDefaultButton, True)

        p1 = _Page("بيانات المحل", "اسم المحل والعملة الأساسية")
        c1 = QVBoxLayout()
        c1.setSpacing(10)
        self.store_name = QLineEdit(get_setting(con, "store_name", ""))
        self.store_name.setPlaceholderText("اختياري")
        c1.addLayout(_field_row("اسم المحل:", self.store_name))
        self.currency = QComboBox()
        for code in CURRENCIES:
            self.currency.addItem(currency_name(code), code)
        _idx = self.currency.findData(get_setting(con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY)
        if _idx >= 0:
            self.currency.setCurrentIndex(_idx)
        c1.addLayout(_field_row("العملة الأساسية:", self.currency))
        _nav1, _back1 = _nav_row(self)
        _back1.setEnabled(False)  # لا «سابق» في أول صفحة
        _page_shell(p1, c1, nav=_nav1)
        self.addPage(p1)

        p2 = _Page("الطابعات", "الطابعات وتذييل الفاتورة — يمكن تركها فارغة")
        c2 = QVBoxLayout()
        c2.setSpacing(10)
        self.thermal = QLineEdit(get_setting(con, "thermal_printer", ""))
        c2.addLayout(_field_row("الطابعة الحرارية:", self.thermal))
        self.a4 = QLineEdit(get_setting(con, "a4_printer", ""))
        c2.addLayout(_field_row("طابعة A4:", self.a4))
        self.footer = QLineEdit(get_setting(con, "receipt_footer", "شكراً لتعاملكم معنا"))
        c2.addLayout(_field_row("تذييل الفاتورة:", self.footer))
        _nav2, _back2 = _nav_row(self)
        _page_shell(p2, c2, nav=_nav2)
        self.addPage(p2)

        p3 = _Page("حساب المدير", "لا توجد كلمة مرور افتراضية — اختر بياناتك")
        c3 = QVBoxLayout()
        c3.setSpacing(10)
        self.admin_name = QLineEdit("مدير النظام")
        c3.addLayout(_field_row("الاسم الكامل:", self.admin_name))
        self.admin_username = QLineEdit()
        self.admin_username.setPlaceholderText("اسم المستخدم (إلزامي)")
        c3.addLayout(_field_row("اسم المستخدم:", self.admin_username))
        self.admin_password = QLineEdit()
        self.admin_password.setEchoMode(QLineEdit.Password)
        self.admin_password.setPlaceholderText("كلمة المرور (6 أحرف على الأقل)")
        c3.addLayout(_field_row("كلمة المرور:", self.admin_password))
        self.admin_password2 = QLineEdit()
        self.admin_password2.setEchoMode(QLineEdit.Password)
        self.admin_password2.setPlaceholderText("تأكيد كلمة المرور")
        c3.addLayout(_field_row("تأكيد كلمة المرور:", self.admin_password2))
        _page_shell(p3, c3, QLabel("احفظ اسم المستخدم وكلمة المرور في مكان آمن — لا يمكن استرجاعهما من البرنامج."),
                    nav=_nav_row(self, last=True)[0])
        self.addPage(p3)

        # نصوص الأزرار المدمجة عربية أيضاً عبر setButtonText حصراً
        # (setText المباشر على الزر يعيد QWizard كتابته عند تغيير
        # الصفحة فيعود الإنجليزي) — وإن كانت الأزرار مخفية، فالنصوص
        # اللاتينية الافتراضية («< &Back») تظهر في فحص العربية.
        self.setButtonText(QWizard.FinishButton, "إنهاء الإعداد")
        self.setButtonText(QWizard.NextButton, "التالي")
        self.setButtonText(QWizard.BackButton, "السابق")
        self.setButtonText(QWizard.CommitButton, "تأكيد")
        self.setButtonText(QWizard.CancelButton, "إلغاء")
        # زر المساعدة أيضاً — استدعاؤه في _hide_builtin_buttons ينشئه
        # (QWizard ينشئ الأزرار عند أول طلب) فيظهر نصه الافتراضي
        # الإنجليزي «&Help» في فحص العربية إن لم يُعرَّب.
        self.setButtonText(QWizard.HelpButton, "مساعدة")

        # أزرار QWizard المدمجة مخفية تماماً: صف الأزرار الآن داخل
        # كل صفحة (تحت آخر حقل) فلا حاجة لشريط الأزرار المثبّت في
        # أسفل النافذة — إخفاؤها يلغي الفراغ السفلي معه. نصوص
        # الأزرار عُيّنت مباشرة على أزرارنا فلا setButtonText.
        # setButtonLayout([]) يلغي مساحة شريط الأزرار نفسه (58px
        # فراغاً أسفل التذييل حتى مع الأزرار مخفية)؛ والإخفاء
        # الصريح أدناه يبقي الأزرار غير ظاهرة.
        self.setButtonLayout([])
        # ملاحظة: QWizard يُعيد إظهار أزراره المدمجة عند كل تغيير صفحة،
        # فإخفاؤها مرة واحدة في __init__ لا يكفي — تُخفى عند كل تغيير
        # صفحة، ومؤجلاً (singleShot) بعد تحديثات QWizard الداخلية،
        # وعند كل ظهور للنافذة.
        self._hide_builtin_buttons()
        # ارتفاع النافذة يلائم كل صفحة عند الانتقال إليها، وتتمركز
        # داخل مساحة الشاشة المتاحة (دون شريط المهام).
        self.currentIdChanged.connect(self._on_page_changed)

        # Enter يمشي بين الخانات وآخر خانة تنفذ — كما في شاشة الدخول تماماً:
        # في صفحة المحل والطابعات ينتقل للصفحة التالية، وفي حساب المدير
        # ينهي الإعداد. بلا هذه السلسلة كان Enter في الحقول لا يفعل شيئاً
        # (أو يضغط زر «التالي» الافتراضي فيتخطى الخانات).
        chain_enter([self.store_name, self.currency], final=self.next)
        chain_enter([self.thermal, self.a4, self.footer], final=self.next)
        chain_enter([self.admin_name, self.admin_username,
                     self.admin_password, self.admin_password2], final=self.accept)
        self._fit_height()

    def _hide_builtin_buttons(self):
        for _btn in (QWizard.NextButton, QWizard.BackButton,
                     QWizard.FinishButton, QWizard.CancelButton,
                     QWizard.CommitButton, QWizard.HelpButton):
            _b = self.button(_btn)
            if _b is not None:
                _b.hide()

    def _on_page_changed(self, _id):
        self._hide_builtin_buttons()
        QTimer.singleShot(0, self._hide_builtin_buttons)
        self._fit_height()

    def showEvent(self, event):
        super().showEvent(event)
        self._hide_builtin_buttons()
        # بعد الظهور تتغير مقاسات التخطيط الفعلية عن تقدير __init__ —
        # أعد الملاءمة هنا (مع التصحيح الذاتي لشريط التمرير).
        self._fit_height()

    def _fit_height(self):
        """ارتفاع النافذة يلائم الصفحة الحالية، متمركزة داخل مساحة
        الشاشة المتاحة (دون شريط المهام) — فلا فراغ كبير أسفل
        الصفحات القصيرة، ولا شريط مهام يغطي الأزرار أبداً: كل
        صفحة بطولها (المحل حقان، الطابعات 3 حقول، المدير 4 حقول
        + ملاحظة)، والأزرار والنصوص تحت آخر حقل مباشرة في كل صفحة."""
        page = self.currentPage()
        if page is None:
            return
        scroll = page.findChild(QScrollArea)
        body = scroll.widget() if scroll is not None else None
        content_h = body.sizeHint().height() if body is not None else 480
        band = page.layout().itemAt(0).widget() if page.layout() else None
        band_h = band.sizeHint().height() if band is not None else 110
        avail = QApplication.primaryScreen().availableGeometry()
        # السقف هو المساحة المتاحة فعلاً (الشاشة ناقص شريط المهام) لا
        # 660 ثابتاً: صفحة المدير بخطوط السمة تحتاج ~717px، و660 كان
        # يجبرها على التمرير 57px على لابتوبه (768px). الثابت +8 فقط
        # لأن التصحيح الذاتي أدناه يكبّر بالمقدار الدقيق عند الحاجة —
        # و+48 كان يترك 58px فراغاً أسفل التذييل في كل صفحة.
        height = max(440, min(content_h + band_h + 8, avail.height()))
        width = self.width() or 760
        self.resize(width, height)
        self.move(avail.x() + (avail.width() - width) // 2,
                  avail.y() + (avail.height() - height) // 2)
        # تصحيح ذاتي: بعد استقرار التخطيط، إن بقي شريط تمرير عمودي
        # (مقاسات الخطوط الفعلية أكبر من التقدير) فكبّر النافذة بمقدار
        # التمرير حتى السقف — فلا يظهر شريط تمرير أبداً في المعالج.
        if self.isVisible() and scroll is not None:
            QApplication.processEvents()
            extra = scroll.verticalScrollBar().maximum()
            if extra > 0:
                height2 = min(height + extra + 6, avail.height())
                if height2 > height:
                    self.resize(width, height2)
                    self.move(avail.x() + (avail.width() - width) // 2,
                              avail.y() + (avail.height() - height2) // 2)

    def keyPressEvent(self, event):
        # Enter في حقل لا يضغط أي زر إطلاقاً: QWizard يجعل زر «إنهاء
        # الإعداد» زراً افتراضياً في الصفحة الأخيرة (حتى مع NoDefaultButton)،
        # فضغطة Enter في آخر خانة في صفحة الطابعات كانت تنتقل لصفحة المدير
        # ثم تضغط «إنهاء» فوراً فينغلق المعالج قبل إدخال بيانات المدير.
        # نبلع Enter هنا دائماً: الحقل نفّذ سلسلته قبل وصول الحدث إلينا،
        # والزر حين يكون عليه التركيز يلتقط Enter بنفسه قبل أن يصل إلينا.
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            return
        super().keyPressEvent(event)

    def accept(self):
        name = self.store_name.text().strip()  # اختياري — بدون اسم إلى حين الاتفاق عليه
        # حساب المدير يُنشأ فقط إن لم يوجد أي مستخدم بعد — لا حساب افتراضي إطلاقاً
        has_users = self.con.execute("SELECT id FROM users LIMIT 1").fetchone() is not None
        username = self.admin_username.text().strip()
        password = self.admin_password.text()
        password2 = self.admin_password2.text()
        if not has_users:
            if not username:
                msg_warn(self, "بيانات ناقصة", "أدخل اسم المستخدم لحساب المدير.")
                return
            if len(password) < 6:
                msg_warn(self, "كلمة المرور", "كلمة المرور يجب أن تكون 6 أحرف على الأقل.")
                return
            if password != password2:
                msg_warn(self, "كلمة المرور", "كلمتا المرور غير متطابقتين.")
                return
            if self.con.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone():
                msg_warn(self, "اسم المستخدم", f"اسم المستخدم {username} موجود بالفعل — اختر اسماً آخر.")
                return
        try:
            set_setting(self.con, "store_name", name)
            set_setting(self.con, "base_currency", self.currency.currentData())
            set_setting(self.con, "thermal_printer", self.thermal.text().strip())
            set_setting(self.con, "a4_printer", self.a4.text().strip())
            set_setting(self.con, "receipt_footer", self.footer.text().strip())
            if not has_users:
                create_user(self.con, username, password,
                            self.admin_name.text().strip() or "مدير النظام",
                            "admin", must_change=0)
                self.con.commit()
            set_setting(self.con, "setup_done", "1")
        except Exception as e:
            msg_error(self, "خطأ", f"تعذّر حفظ الإعدادات: {e}")
            return
        super().accept()
