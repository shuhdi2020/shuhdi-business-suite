# ============================================================
#  بناء SHUHDI BUSINESS SUITE — Windows فقط (PowerShell)
#  يخرج الملف: dist\SHUHDI-Business-Suite.exe
#  التشغيل من جذر المشروع:
#      .\build_windows.ps1
#  يتطلب Python 3.11+ واتصال إنترنت لتثبيت الاعتماديات أول مرة فقط.
#  ملاحظة: لا يمكن بناء EXE ويندوز على Linux/macOS.
# ============================================================
$ErrorActionPreference = "Stop"

# --- التحقق من Python ---
try {
    $pyVersionOutput = (python --version) 2>&1
} catch {
    Write-Error "[خطأ] Python غير مثبّت أو غير مضاف إلى PATH. ثبّت Python 3.11+ مع خيار `"Add Python to PATH`"."
    exit 1
}
Write-Host "Python: $pyVersionOutput"
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Error "[خطأ] يلزم Python 3.11 أو أحدث. الإصدار الحالي: $pyVersionOutput"
    exit 1
}

# --- التحقق من وجود نقطة الدخول ---
if (-not (Test-Path "main.py")) {
    Write-Error "[خطأ] ملف main.py غير موجود في جذر المشروع. أكمل ملفات الواجهة أولاً ثم أعد البناء."
    exit 1
}

# --- تثبيت الاعتماديات ---
Write-Host "[1/3] تثبيت الاعتماديات..."
python -m pip install --upgrade pip
if (Test-Path "requirements.txt") {
    python -m pip install -r requirements.txt
} else {
    Write-Host "[تنبيه] requirements.txt غير موجود — يُثبَّت PySide6 مباشرةً."
    python -m pip install PySide6
}

# --- تثبيت PyInstaller ---
Write-Host "[2/3] تثبيت PyInstaller..."
python -m pip install pyinstaller

# --- البناء ---
Write-Host "[3/3] بناء EXE (قد يستغرق بضع دقائق)..."
python -m PyInstaller shuhdi.spec --noconfirm --clean

Write-Host ""
Write-Host "[تم] الملف التنفيذي: dist\SHUHDI-Business-Suite.exe"
Write-Host "بيانات المستخدم تُحفظ في `$env:APPDATA\ShuhdiBusinessSuite\data.db (خارج EXE)."
