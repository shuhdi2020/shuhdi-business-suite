@echo off
REM ============================================================
REM  بناء SHUHDI BUSINESS SUITE — Windows فقط
REM  يخرج الملف: dist\SHUHDI-Business-Suite.exe
REM  يُشغَّل من جذر المشروع. يتطلب Python 3.11+ واتصال إنترنت
REM  لتثبيت الاعتماديات أول مرة فقط.
REM  ملاحظة: لا يمكن بناء EXE ويندوز على Linux/macOS.
REM ============================================================
chcp 65001 >nul
setlocal

REM --- التحقق من Python ---
python --version >nul 2>&1
if errorlevel 1 (
    echo [خطأ] Python غير مثبّت أو غير مضاف إلى PATH. ثبّت Python 3.11+ مع خيار "Add Python to PATH".
    exit /b 1
)
for /f "tokens=2 delims= " %%v in ('python --version') do set PYVER=%%v
echo Python: %PYVER%
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
    echo [خطأ] يلزم Python 3.11 أو أحدث. الإصدار الحالي: %PYVER%
    exit /b 1
)

REM --- التحقق من وجود نقطة الدخول ---
if not exist main.py (
    echo [خطأ] ملف main.py غير موجود في جذر المشروع. أكمل ملفات الواجهة أولاً ثم أعد البناء.
    exit /b 1
)

REM --- تثبيت الاعتماديات ---
echo [1/3] تثبيت الاعتماديات...
python -m pip install --upgrade pip
if exist requirements.txt (
    python -m pip install -r requirements.txt
) else (
    echo [تنبيه] requirements.txt غير موجود — يُثبَّت PySide6 مباشرةً.
    python -m pip install PySide6
)
if errorlevel 1 (
    echo [خطأ] فشل تثبيت الاعتماديات.
    exit /b 1
)

REM --- تثبيت PyInstaller ---
echo [2/3] تثبيت PyInstaller...
python -m pip install pyinstaller
if errorlevel 1 (
    echo [خطأ] فشل تثبيت PyInstaller.
    exit /b 1
)

REM --- البناء ---
echo [3/3] بناء EXE (قد يستغرق بضع دقائق)...
python -m PyInstaller shuhdi.spec --noconfirm --clean
if errorlevel 1 (
    echo [خطأ] فشل البناء. راجع رسائل PyInstaller أعلاه.
    exit /b 1
)

echo.
echo [تم] الملف التنفيذي: dist\SHUHDI-Business-Suite.exe
echo بيانات المستخدم تُحفظ في %%APPDATA%%\ShuhdiBusinessSuite\data.db (خارج EXE).
endlocal
