# عقد التكامل — اقرأه قبل كتابة أي ملف

المسار: `SHUHDI-Business-Suite/` — اللغة عربية RTL، العملة SDG، المطور شُهدي حيدر.

## ما هو جاهز (لا تعيد كتابته، استورده)
- `app/config.py`: COLORS, data_dir(), db_path(), APP_NAME, DEVELOPER
- `app/database.py`: `connect(path=None)`, `init_db(path=None)`, `get_setting/set_setting`, `account_id(con,code)`
  - جداول جاهزة: settings, users, roles, categories, products, warehouses, stock_movements,
    customers, suppliers, sales_invoices/lines, purchase_invoices/lines, returns, payments,
    cashboxes, cash_movements, vouchers, expenses, revenues, currencies, exchange_rates,
    inventory_counts/lines, chart_of_accounts, journal_entries/lines, audit_log, shifts
  - دليل حسابات افتراضي: 1000 صندوق، 1010 خزينة، 1100 عملاء، 1200 مخزون، 2000 موردون،
    3000 رأس مال، 4000 مبيعات، 4100 إيرادات أخرى، 5000 COGS، 5100 مشتريات، 5200 تشغيلية، 5400 فروقات عملة
- `app/models/accounting.py`: `post_journal(con,description,lines,ref_type,ref_id,user_id)` — lines=[(code,debit,credit)] ويجب أن تتوازن وإلا ValueError؛ `reverse_journal(con,entry_id,user_id,reason)`؛ `trial_balance(con)` -> (rows,total_debit,total_credit)
- `app/services.py`: `hash_pw/check_pw`, `create_user`, `create_product`, `create_purchase(con,supplier_id,lines,paid,payment_type,currency,exchange_rate,discount,expenses,cashbox_id,user_id)`,
  `create_sale(con,customer_id,lines,paid,payment_type,currency,exchange_rate,discount,cashbox_id,user_id,allow_credit)`,
  `record_return(con,kind,ref_invoice_id,product_id,qty,reason,user_id,cashbox_id)`,
  `collect_payment(con,party_type,party_id,amount,method,cashbox_id,user_id,note)`,
  `create_voucher(con,kind,amount,party,cashbox_id,user_id,note)`,
  `dashboard(con,start,end)`, `profit(con,start,end)`, `low_stock(con)`,
  `create_inventory_count(con,kind,product_ids,user_id)`, `approve_inventory_count(con,count_id,actuals,approver_id)`,
  `next_number`, `audit`
  - ملاحظة: كل دوال services تستدعي `con.commit()` بنفسها. في الواجهة افتح اتصالاً واحداً `con=init_db()` ومرّره.
  - لا تكتب SQL مغيّراً للمخزون/الصندوق/القيود مباشرة من الواجهة — استدعِ services فقط.

## قواعد الواجهة (PySide6)
- كل شاشة: QWidget مع `refresh()` تعيد تحميل البيانات من قاعدة البيانات، و`set_user(user_dict)` حيث user_dict = dict من جدول users.
- الصلاحيات: اقرأ `roles.permissions` (JSON)؛ `admin` لديه `*`. دالة مساعدة في `app/ui/theme.py` (أنشئها أنت إن كنت صاحب الواجهة): `has_perm(user, perm)`.
- RTL: `app.setLayoutDirection(Qt.RightToLeft)` في main.py، وخط Segoe UI.
- الألوان من `app.config.COLORS`. الشعار: `assets/logo/logo_transparent.png` (لا تضع خلفية حوله).
- لا أزرار وهمية: كل زر ينفّذ فعلاً حقيقياً أو لا يوجد أصلاً. رسائل الخطأ بالعربية وتشرح السبب.
- الطباعة: استخدم QPrinter/QPrintPreviewDialog؛ الفاتورة الحرارية عرض 80mm عبر HTML ضيق، وA4 عبر HTML عريض — انظر `app/ui/printing.py`.

## ملكية الملفات (لا تكتب خارج ملفاتك)
- الوكيل B (واجهات أساسية): `app/ui/theme.py`, `main.py`, `app/ui/main_window.py`, `app/ui/login.py`, `app/ui/setup_wizard.py`, `app/ui/dashboard.py`, `app/ui/pos.py`, `app/ui/purchases.py`, `app/ui/inventory.py`, `app/ui/parties.py`, `requirements.txt`, `README.md` (الأساسي)
- الوكيل C (تقارير/طباعة/جرد/صندوق/مستخدمون): `app/ui/printing.py`, `app/ui/reports.py`, `app/ui/counts.py`, `app/ui/cashbox.py`, `app/ui/users.py`, `app/ui/settings.py`, `app/services.py` — لا تعدّله إلا لإضافة `add_expense/add_revenue/transfer_cashbox/close_shift` إن لزم (بقيد متوازن) ووثّق الإضافة هنا
- الوكيل D (اختبار وتوثيق وبناء): `tests/test_business_logic.py`, `USER_GUIDE_AR.md`, `INSTALL_AR.md`, `TEST_REPORT.md`, `build_windows.bat`, `build_windows.ps1`, `shuhdi.spec`
- ملفات `app/__init__.py`, `app/models/__init__.py`, `app/ui/__init__.py` فارغة أو بسطر واحد — أي وكيل قد ينشئها إن لم توجد.

## الاختبار
- شغّل `python3 -m pytest tests/ -v` أو `python3 tests/test_business_logic.py`؛ يجب أن يمر دون PySide6 (منطق الأعمال مستقل عن الواجهة).
- قبل التسليم تحقق من `python3 -c "from app.database import init_db; init_db(':memory:')"` ومن استيراد services.
