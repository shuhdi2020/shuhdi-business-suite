# دليل التثبيت — نظام التجارة والمحاسبة

> **الإصدار:** 1.0.0 · **المنصة المستهدفة:** Windows 10 / 11 (64-bit)
> **بدون اسم تجاري وبدون شعار.**

## 1. التثبيت من ملف EXE (الأسهل)

1. احصل على ملف `TradingSystem.exe` (يُبنى على Windows — انظر قسم 4).
2. ضعه في أي مجلد تريده، مثلاً `C:\TradingSystem\`، وشغّله بالنقر المزدوج.
3. أول تشغيل يفتح معالج الإعداد الأولي: العملة (الدينار الليبي LYD)، أسماء
   الطابعات (يمكن تركها فارغة)، تذييل الفاتورة.
4. أنشئ حساب المدير في المعالج: اختر اسم المستخدم وكلمة المرور الخاصة بك — لا توجد كلمة مرور افتراضية.
5. بياناتك تُحفظ في `%APPDATA%\TradingSystem\data.db` — خارج مجلد البرنامج،
   فلا تضيع عند تحديث البرنامج أو إعادة تثبيته.

## 2. تنبيه Windows Defender SmartScreen

الملف غير موقَّع رقمياً (برنامج خاص بك)، فقد يظهر تحذير «تطبيق غير معروف».
اضغط **«مزيد من المعلومات»** ثم **«تشغيل على أي حال»** — هذا طبيعي وليس فيروساً.

## 3. التشغيل من المصدر (للمطورين)

```bash
python --version        # يلزم Python 3.11 أو أحدث
pip install -r requirements.txt
python main.py
```

- على Linux/macOS يعمل للاختبار فقط، وتحفظ البيانات في `~/.trading-system/data.db`.
- لتشغيل اختبارات الواجهات على Linux يلزم تثبيت مكتبات Qt النظامية
  (`libegl1 libgl1 libxkbcommon0 libdbus-1-3 libfontconfig1`) ثم:
  `QT_QPA_PLATFORM=offscreen python -m unittest tests.test_screens -v`

## 4. بناء EXE على Windows

```bat
build_windows.bat
```

أو PowerShell:

```powershell
.\build_windows.ps1
```

أو يدوياً:

```bat
pip install -r requirements.txt
pip install pyinstaller
python -m PyInstaller delphi.spec --noconfirm --clean
```

- يخرج الملف النهائي في: `dist\TradingSystem.exe`.
- وزّع ملف `dist\TradingSystem.exe` وحده؛ لا حاجة لأي ملفات أخرى معه.
- لا يمكن بناء EXE ويندوز على Linux/macOS.

## 5. البناء عبر GitHub Actions

1. ارفع المشروع إلى مستودع GitHub.
2. من تبويب Actions شغّل العمل «Build Windows EXE» يدوياً (أو ادفع إلى `main`).
3. نزّل الملف من Artifacts باسم `TradingSystem-Windows` — وستجد داخله
   `TradingSystem.exe` (يحتفظ به GitHub 90 يوماً).

## 6. أماكن الملفات

| العنصر | المسار |
|---|---|
| قاعدة البيانات | `%APPDATA%\TradingSystem\data.db` |
| النسخ الاحتياطية | `%APPDATA%\TradingSystem\backups\` |
| مجلد البيانات كاملاً | `%APPDATA%\TradingSystem\` |
| سجل الأخطاء (إن وجد) | `%APPDATA%\TradingSystem\error.log` |

- **مثال فعلي:** `C:\Users\<اسمك>\AppData\Roaming\TradingSystem\data.db`

## 7. استكشاف الأخطاء

| المشكلة | الحل |
|---|---|
| البرنامج يطلب كلمة مرور ولا تعرفها | احذف الحساب؟ لا — استخدم حساب مدير آخر، أو أعد تعيين كلمة المرور من جدول `users` في قاعدة البيانات عبر أداة SQLite (بعد نسخة احتياطية) |
| البرنامج يعمل لكن لا تظهر بياناتك | تأكد أنك تشغّل نفس النسخة ونفس حساب Windows؛ البيانات في `%APPDATA%\TradingSystem` لحساب المستخدم الحالي |
| صفحة لا تفتح | أرسل ملف `error.log` من مجلد البيانات — كل خطأ يُسجَّل فيه |
| الطابعة لا تعمل | تأكد من اسم الطابعة في **الإعدادات**، وأن الطابعة متصلة ومعرّفة في Windows |
