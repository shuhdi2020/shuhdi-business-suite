# -*- coding: utf-8 -*-
"""معالج الإعداد الأولي: اسم المحل، العملة، الطابعة، إنشاء حساب المدير.

لا توجد كلمة مرور افتراضية: يختار المستخدم اسم المستخدم وكلمة المرور
الخاصين بحساب المدير أثناء الإعداد الأولي."""
from PySide6.QtWidgets import (QWizard, QWizardPage, QVBoxLayout, QLineEdit,
                               QComboBox, QLabel, QScrollArea, QWidget,
                               QHBoxLayout, QPushButton)
from PySide6.QtCore import Qt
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


def _page_shell(page, content, extra=None):
    """هيكل الصفحة: شريط العلامة الكحلي كامل العرض + جسم عاجي داخل منطقة
    تمرير عمودية — المحتوى يتمدد للأسفل بدل أن يتداخل أو يُقصّ مهما
    كانت الخطوط أعرض على ويندوز. العنوان والوصف والمحتوى وتذييل
    المطور — كشاشة الدخول تماماً."""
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
    body.addStretch()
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
        # نافذة أكبر بكثير من قبل (760×660): صفحة حساب المدير وحدها
        # تحتاج 4 حقول كبيرة + ملاحظة + تذييل، وخطوط ويندوز أعرض من
        # لينكس — الحجم القديم 640×500 كان يضغط الصفحة حتى تداخلت حقولها.
        self.setMinimumSize(760, 660)
        self.resize(760, 660)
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
        _page_shell(p1, c1)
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
        _page_shell(p2, c2)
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
        _page_shell(p3, c3, QLabel("احفظ اسم المستخدم وكلمة المرور في مكان آمن — لا يمكن استرجاعهما من البرنامج."))
        self.addPage(p3)

        # نصوص الأزرار عبر setButtonText حصراً — setText المباشر على الزر
        # يعيد QWizard كتابته عند تغيير الصفحة فيعود الإنجليزي.
        self.setButtonText(QWizard.FinishButton, "إنهاء الإعداد")
        self.setButtonText(QWizard.NextButton, "التالي")
        self.setButtonText(QWizard.BackButton, "السابق")
        self.setButtonText(QWizard.CommitButton, "تأكيد")
        self.setButtonText(QWizard.CancelButton, "إلغاء")

        # المحاذاة في كل شيء حتى الأزرار: تخطيط أزرار QWizard فيه فاصل
        # مرن في البداية فقط فيدفع الأزرار كلها لليسار (مجموعة الأزرار
        # كانت تبدأ من x=11 في نافذة 760 بينما المنتصف 380)؛ نضيف
        # فاصلاً مرناً في النهاية فيتوسط صف الأزرار في أي عرض.
        for _lay in self.findChildren(QHBoxLayout):
            _has_btn = any(
                isinstance(_lay.itemAt(i).widget(), QPushButton)
                for i in range(_lay.count()))
            if _has_btn:
                _lay.addStretch(1)
                break

        # Enter يمشي بين الخانات وآخر خانة تنفذ — كما في شاشة الدخول تماماً:
        # في صفحة المحل والطابعات ينتقل للصفحة التالية، وفي حساب المدير
        # ينهي الإعداد. بلا هذه السلسلة كان Enter في الحقول لا يفعل شيئاً
        # (أو يضغط زر «التالي» الافتراضي فيتخطى الخانات).
        chain_enter([self.store_name, self.currency], final=self.next)
        chain_enter([self.thermal, self.a4, self.footer], final=self.next)
        chain_enter([self.admin_name, self.admin_username,
                     self.admin_password, self.admin_password2], final=self.accept)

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
