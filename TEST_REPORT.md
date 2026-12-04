# تقرير الاختبار — SHUHDI BUSINESS SUITE v1.0.0

> **تاريخ التشغيل:** 2026-12-04 · **الملف:** `tests/test_business_logic.py`
> **النتيجة النهائية بعد إصلاح المنسّق: 19 اختباراً — 19 ناجحاً ✅ (Ran 19 tests in 0.050s — OK)**
> التشغيل الأول كان 18 ناجحاً و1 فاشل (قسم 3)؛ أصلح المنسّق العيب وأعاد التشغيل فنجحت كلها — انظر «ملحق المنسّق» في نهاية التقرير.

---

## 1. بيئة الاختبار

| البند | القيمة |
|---|---|
| نظام التشغيل | Linux (بيئة التطوير الحالية — انظر قسم 4) |
| Python | 3.12.3 |
| pytest | **غير مثبّت** — الاختبارات مكتوبة بـ `unittest` من المكتبة القياسية فقط وتعمل بدونه |
| PySide6 | **غير مستخدم إطلاقاً** في الاختبارات (منطق الأعمال مستقل عن الواجهة) |
| قاعدة البيانات | SQLite في الذاكرة (`init_db(':memory:')`) — قاعدة نظيفة خاصة بكل اختبار |
| طريقة التشغيل | `python3 tests/test_business_logic.py` و `python3 -m unittest tests.test_business_logic` (نفس النتيجة في الطريقتين) |

### بصمات الملفات المُختبَرة (وقت التشغيل)

| الملف | MD5 |
|---|---|
| `app/services.py` | `e44b5e59841009bedf490729d4ef121b` |
| `app/database.py` | `af877884625fff2b07dbc9ebbb5ee69a` |
| `app/models/accounting.py` | `0fab1594acd273d2a4ad31269f34bcf2` |

> **ملاحظة عن نسخة `services.py`:** أثناء كتابة الاختبارات تغيّر الملف (أضاف وكيل آخر دوال `add_expense` / `add_revenue` / `transfer_cashbox` / `open_shift` / `close_shift` ووحّد توقيع `_cashbox`)؛ لذلك أُعيد فحص الملف كاملاً قبل التشغيل النهائي، وكل النتائج أدناه تخص النسخة ذات البصمة أعلاه. لم يُعدَّل `services.py` ولا أي ملف خارج ملفات الوكيل D.

### فحوصات العقد قبل التشغيل

```
python3 -c "from app.database import init_db; init_db(':memory:')"   → OK
python3 -c "from app import services; from app.models.accounting import post_journal, reverse_journal, trial_balance" → OK
```

---

## 2. نتائج الاختبارات

### الناتج الحرفي

```
Ran 19 tests in 0.051s
FAILED (failures=1)
```

### قائمة الاختبارات

| # | الاختبار | النتيجة |
|---|---|---|
| 1 | `test_create_product_initial_values` — قيم الصنف الافتتاحية ومتوسط التكلفة = سعر الشراء | ✅ ناجح |
| 2 | `test_create_product_and_credit_sale_reduces_stock` — إنشاء صنف وبيعه آجلاً، خصم المخزون، COGS مخزّنة في السطر | ✅ ناجح |
| 3 | `test_cash_sale_increases_cashbox` — بيع نقدي يزيد الصندوق ويصفّر المتبقي | ✅ ناجح |
| 4 | `test_purchase_updates_stock_and_weighted_average` — شراء 10@100 ثم 10@200 ← كمية 20 ومتوسط 150 | ✅ ناجح |
| 5 | `test_purchase_with_cash_payment_reduces_cashbox_and_supplier_due` — شراء بمدفوع جزئي 400/1000 | ✅ ناجح |
| 6 | `test_sale_return_restores_stock_and_refunds_cash` — مرتجع بيع يعيد الكمية ويسترد 150 للعميل | ✅ ناجح |
| 7 | `test_purchase_return_reduces_stock` — مرتجع شراء يخصم الكمية (200 = 2 × سعر الشراء) | ✅ ناجح |
| 8 | `test_credit_sale_and_collection_reduces_customer_debt` — بيع آجل 600 وتحصيل 300 | ❌ **فاشل** (انظر قسم 3) |
| 9 | `test_cogs_and_profit` — مبيعات 600، COGS 400، إجمالي ربح 200، صافي 200 | ✅ ناجح |
| 10 | `test_multi_currency_invoice_keeps_rate_at_transaction_time` — فاتورة USD بسعر 600 لا تتغير بعد تحديث السعر إلى 700 | ✅ ناجح |
| 11 | `test_quarterly_inventory_count_with_shortage` — جرد ربع سنوي بعجز 2 (فرق −200) واعتماد | ✅ ناجح |
| 12 | `test_semiannual_inventory_count_with_surplus` — جرد نصف سنوي بزيادة 2 (فرق +200) وقيد تسوية | ✅ ناجح |
| 13 | `test_annual_inventory_count_without_difference` — جرد سنوي بلا فرق (لا قيد تسوية) | ✅ ناجح |
| 14 | `test_trial_balance_is_balanced` — ميزان المراجعة متوازن بعد شراء وبيع ومرتجع وجرد (مدين = دائن) | ✅ ناجح |
| 15 | `test_unbalanced_journal_raises_value_error` — قيد غير متوازن وقيد صفري يرفعان ValueError ولا يُحفظان | ✅ ناجح |
| 16 | `test_oversell_raises_value_error` — بيع 5 من مخزون 3 مرفوض والمخزون يبقى 3 | ✅ ناجح |
| 17 | `test_cashier_role_has_no_accounting_permission` — دور cashier بلا `accounting.*` وبلا `*`؛ admin يملك `*` | ✅ ناجح |
| 18 | `test_reverse_journal_keeps_original_and_balances` — قيد عكسي يعكس المدين/الدائن، الأصلي يبقى بحالة reversed، الميزان متوازن، والعكس الثاني مرفوض | ✅ ناجح |
| 19 | `test_expense_and_revenue_affect_cashbox` — مصروف 1000 وإيراد 500 يحرّكان الصندوق (5000 ← 4000 ← 4500) | ✅ ناجح |

**المجموع: 18 ناجحاً / 1 فاشل.**

---

## 3. الفشل الوحيد — عيب حقيقي في `services.py` (لم يُصلَح هنا)

### الاختبار الفاشل

```
FAIL: test_credit_sale_and_collection_reduces_customer_debt
AssertionError: 600.0 != 300
```

### السيناريو

1. بيع آجل: 4 وحدات × 150 = **600**، `remaining = 600` ✅
2. تحصيل 300 من العميل عبر `collect_payment(con, 'customer', ...)`

### ما يعمل فعلاً في التحصيل ✅

- يُسجَّل صف في جدول `payments` (المبلغ 300، الاتجاه `in`).
- يُرحَّل القيد: مدين الصندوق 1000 / دائن العملاء 1100 بمبلغ 300.
- رصيد الصندوق يزيد 300.
- ميزان المراجعة يبقى متوازناً.

### ما لا يعمل ❌

- **`sales_invoices.remaining` يبقى 600 ولا ينقص إلى 300.**
- وبالتالي `dashboard()["customers_debt"]` (وهو `SUM(remaining)`) لا ينقص أبداً بعد أي تحصيل، فتظهر مديونية العميل أكبر من الحقيقة.
- السبب الجذري: دالة `collect_payment` في `app/services.py` **لا تنفّذ أي `UPDATE` على `sales_invoices` أو `purchase_invoices`** — فهي تسجّل الدفعة والقيد وحركة الصندوق فقط. وينطبق الأمر نفسه على الدفع للموردين (`purchase_invoices.remaining` لا ينقص عند `collect_payment(..., 'supplier', ...)`).

### الإصلاح المطلوب (لمن يجمع المشروع — ليس من ملفاتي)

في `collect_payment`، بعد تسجيل الدفعة، إنقاص `remaining` (وزيادة `paid`) في فاتورة الطرف — ويفضَّل توزيع التحصيل على أقدم الفواتير المفتوحة للعميل/المورد أولاً، أو على فاتورة محددة إن مرّرها الاستدعاء — ثم إعادة تشغيل هذا الاختبار حتى ينجح.

> لم يُعدَّل `services.py` في هذا التسليم التزاماً بعقد الملكية؛ الفشل موثّق هنا فقط.

---

## 4. ما لم يُختبر — ولماذا

| ما لم يُختبر | السبب |
|---|---|
| الطباعة الفعلية على طابعة حرارية 80mm أو A4 | لا توجد طابعة متصلة ببيئة التطوير (Linux بلا طابعات)؛ منطق توليد HTML للطباعة يخص الواجهة (وكيل C) ولم يُختبر إخراجه الورقي |
| تثبيت وتشغيل ملف EXE على Windows | هذا الجهاز Linux؛ ملف EXE يُبنى على Windows فقط (انظر `INSTALL_AR.md` قسم 4) ولم يُبنَ هنا |
| واجهات PySide6 (تسجيل الدخول، POS، الشاشات) | الاختبارات تغطي منطق الأعمال فقط عمداً؛ الواجهة تتطلب بيئة رسومية وتُختبر يدوياً على Windows |
| النسخ الاحتياطي واستعادة `data.db` | عملية ملفات يدوية خارج منطق الأعمال؛ موثقة في دليل الاستخدام |
| `pytest` نفسه | غير مثبّت على هذا الجهاز؛ الاختبارات تعمل بـ `unittest` القياسي، وهي متوافقة مع pytest أيضاً (`pytest tests/ -v` يعمل عند تثبيته) |

---

## 5. ملفات التسليم (الوكيل D)

- `tests/test_business_logic.py` — 19 اختباراً (18 ناجحاً، 1 فاشل موثّق أعلاه)
- `USER_GUIDE_AR.md` — دليل استخدام عربي شامل
- `INSTALL_AR.md` — دليل تثبيت عربي (EXE / المصدر / البناء على Windows)
- `TEST_REPORT.md` — هذا التقرير
- `build_windows.bat` + `build_windows.ps1` + `shuhdi.spec` — سكربتات بناء PyInstaller لـ Windows (لم يُبنَ EXE هنا)

> **تنبيه للتجميع:** أثناء كتابة هذا التقرير ظهر ملفا `main.py` و`requirements.txt` (الوكيل B، الساعة 20:41–20:42)، فسكربتات البناء أصبحت قابلة للتشغيل على Windows. لم يُبنَ EXE هنا لأن هذا الجهاز Linux.

---

## ملحق المنسّق — التجميع والإصلاح (2026-12-04)

### إصلاحات المنسّق في `app/services.py`
1. **`collect_payment` (العيب في قسم 3):** توزيع FIFO على أقدم الفواتير المفتوحة وتحديث `paid`/`remaining` فيها — دين العميل ينقص فعلاً بعد التحصيل، وكذلك مستحقات المورد بعد الدفع. أُعيد التشغيل: `Ran 19 tests in 0.050s — OK` (19/19).
2. **مرتجعات:** `record_return` يخفّض الآن `total`/`remaining` للفاتورة المرجعية (بيع/شراء) بما لا يقل عن صفر.
3. تنظيف كود ميت مكرر في `create_purchase` (سطر قيد مكرر).

### إصلاحات تكامل الواجهة
4. **`app/ui/main_window.py`:** أسماء الأصناف كانت خاطئة (`CountsPage`...) بينما الأصناف الحقيقية `CountsWidget`/`CashboxWidget`/`ReportsWidget`/`UsersWidget`/`SettingsWidget` — فكانت الصفحات ستظهر «قيد التطوير». صُححت الأسماء، و`_load_page` يجرب `(con, user)` ثم `(con)` + `set_user(user)` لأن بعض الصفحات بصيغة `(con, parent=None)`.
5. **`main.py`:** ربط النسخ الاحتياطي التلقائي عند الإغلاق عبر `auto_backup_if_enabled(con)` (كان غير مربوط).

### اختبار دخاني تكاملي إضافي (أجراه المنسّق، قاعدة مؤقتة)
شراء 10@100 بمدفوع 500 ← بيع 4@150 نقدي 300 (COGS 400) ← بيع آجل 2@150 ثم تحصيل 150 (المتبقي 300→150) ← فاتورة حرارية HTML بطول 1,169,084 حرفاً تتضمن `80mm` والإجمالي ← ميزان مراجعة متوازن 2650/2650 ← ربح إجمالي 300. كلها صحيحة.

### ما زال غير مختبَر (قيود صريحة)
- الواجهة الرسومية بصرياً: PySide6 تثبّت جزئياً في venv مؤقت لكن `libEGL.so.1` مفقود من النظام و`apt-get update` لم يكمل في الوقت المتاح؛ لذلك لم تُفتح أي نافذة هنا. `py_compile` ناجح على كل الملفات، والمنطق والطباعة HTML مختبَران بدون Qt.
- الطباعة الورقية الفعلية (حرارية/A4) وتثبيت EXE على Windows: تتطلب جهاز Windows وطابعة — لم تُبنَ EXE هنا ولم يُدَّعَ وجوده.
- بصمة `app/services.py` بعد الإصلاح: `723038306f2c81926dbeb45dc02e41a0`.

## إصلاح v1.0.1 (2026-12-05)
- عطل مُبلَّغ من المستخدم بعد تشغيل EXE v1.0.0 على Windows: كل الشاشات ما عدا الإعدادات تظهر صفحة «قيد التطوير».
- السبب الجذري: صفحات الواجهة تُحمَّل ديناميكياً عبر `importlib.import_module` بأسماء نصية في `main_window.py`، فلا يكتشفها PyInstaller ولا يضمّها في الـ EXE؛ الإعدادات وحدها عملت لأن `main.py` يستوردها استيراداً ثابتاً (`auto_backup_if_enabled`).
- الإصلاح: استيراد ثابت لكل وحدات الصفحات في `main_window.py` + `hiddenimports` في `shuhdi.spec`، وإصلاح استيراد الطباعة `QtPrintSupport` (Qt5) إلى `QtGui`/`QtWidgets` (Qt6) في `parties.py` و`printing.py`، وتسجيل خطأ تحميل أي صفحة في `error.log` وعرضه في الصفحة البديلة بدل إخفائه.
- التحقق: `py_compile` ناجح، واختبارات المنطق 19/19 ناجحة. الاختبار البصري للواجهة على Windows يبقى بيد المستخدم بعد تنزيل الـ EXE الجديد.
