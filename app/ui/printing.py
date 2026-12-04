# -*- coding: utf-8 -*-
"""الطباعة — توليد HTML للفواتير (حراري 80mm / A4) والمعاينة قبل الطباعة.

invoice_html مستقلة عن Qt تماماً (تُختبر دون PySide6).
print_html تستخدم QPrinter و QPrintPreviewDialog للمعاينة قبل الطباعة.
"""
import base64
import html as _html
from pathlib import Path

try:
    from ..config import COLORS, BASE_CURRENCY
    from ..database import get_setting
except ImportError:  # استيراد مباشر أثناء الاختبار
    from app.config import COLORS, BASE_CURRENCY
    from app.database import get_setting

LOGO_PATH = Path(__file__).resolve().parents[2] / "assets" / "logo" / "logo_transparent.png"


def _fmt(value, currency=BASE_CURRENCY):
    try:
        return f"{float(value or 0):,.2f} {currency}"
    except (TypeError, ValueError):
        return f"{value} {currency}"


def _logo_data_uri():
    """الشعار كـ base64 حتى يظهر في المعاينة/الطباعة دون الاعتماد على مسار ملف."""
    try:
        if LOGO_PATH.exists():
            return "data:image/png;base64," + base64.b64encode(LOGO_PATH.read_bytes()).decode()
    except OSError:
        pass
    return ""


def _esc(value):
    return _html.escape("" if value is None else str(value))


def invoice_html(con, invoice_id, kind="sale", size="thermal"):
    """تعيد HTML كاملاً لفاتورة بيع أو شراء.

    kind: 'sale' | 'purchase' — size: 'thermal' (عرض 80mm) | 'a4'.
    ترفع ValueError إن لم توجد الفاتورة.
    """
    if kind not in ("sale", "purchase"):
        raise ValueError("نوع الفاتورة غير صحيح")
    if size not in ("thermal", "a4"):
        raise ValueError("مقاس الطباعة غير صحيح")
    table = "sales_invoices" if kind == "sale" else "purchase_invoices"
    lines_table = "sales_lines" if kind == "sale" else "purchase_lines"
    party_table = "customers" if kind == "sale" else "suppliers"
    party_col = "customer_id" if kind == "sale" else "supplier_id"
    inv = con.execute(f"SELECT * FROM {table} WHERE id=?", (invoice_id,)).fetchone()
    if not inv:
        raise ValueError("الفاتورة غير موجودة")
    inv = dict(inv)
    party = ""
    if inv.get(party_col):
        row = con.execute(f"SELECT name FROM {party_table} WHERE id=?", (inv[party_col],)).fetchone()
        party = row["name"] if row else ""
    lines = con.execute(
        f"SELECT * FROM {lines_table} WHERE invoice_id=? ORDER BY id", (invoice_id,)).fetchall()
    store_name = get_setting(con, "store_name", "شُهدي لإدارة الأعمال")
    footer = get_setting(con, "receipt_footer", "شكراً لتعاملكم معنا")
    currency = inv.get("currency") or BASE_CURRENCY
    logo = _logo_data_uri()
    logo_tag = f'<img src="{logo}" alt="الشعار" style="max-height:64px;max-width:180px;">' if logo else ""
    title = "فاتورة بيع" if kind == "sale" else "فاتورة شراء"
    width = "80mm" if size == "thermal" else "190mm"
    font = "12px" if size == "thermal" else "14px"
    has_discount_col = kind == "sale"
    rows_html = []
    for ln in lines:
        ln = dict(ln)
        disc = f"<td>{_fmt(ln.get('discount', 0), currency)}</td>" if has_discount_col else ""
        rows_html.append(
            "<tr>"
            f"<td>{_esc(ln.get('name'))}</td>"
            f"<td>{ln.get('qty')}</td>"
            f"<td>{_fmt(ln.get('price'), currency)}</td>"
            f"{disc}"
            f"<td>{_fmt(ln.get('total'), currency)}</td>"
            "</tr>")
    disc_head = "<th>الخصم</th>" if has_discount_col else ""
    rate_note = ""
    if inv.get("exchange_rate") and float(inv["exchange_rate"]) != 1:
        rate_note = (f"<p>سعر الصرف وقت المعاملة: {inv['exchange_rate']} "
                     f"({currency} مقابل {BASE_CURRENCY})</p>")
    payment_label = {"cash": "نقدي", "credit": "آجل", "bank": "بنكي"}.get(
        inv.get("payment_type"), inv.get("payment_type") or "")
    expenses_row = ""
    if kind == "purchase":
        expenses_row = (f"<tr><td>مصروفات إضافية</td>"
                        f"<td>{_fmt(inv.get('expenses'), currency)}</td></tr>")
    return f"""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<style>
  body {{ font-family: 'Segoe UI', Tahoma, sans-serif; font-size: {font}; color: #1A2733; margin: 0; }}
  .page {{ width: {width}; margin: 0 auto; padding: 4mm; }}
  .center {{ text-align: center; }} h1 {{ font-size: 18px; margin: 4px 0; }}
  h2 {{ font-size: 15px; margin: 6px 0; border-bottom: 1px solid #0B2C4A; padding-bottom: 2px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 6px 0; }}
  th, td {{ border: 1px solid #999; padding: 3px 5px; text-align: right; }}
  th {{ background: #0B2C4A; color: #fff; }}
  .totals td {{ border: none; padding: 2px 5px; }}
  .totals tr td:last-child {{ font-weight: bold; }}
  .footer {{ text-align: center; margin-top: 10px; font-size: 12px; color: #555; }}
  .meta p {{ margin: 2px 0; }}
</style></head><body><div class="page">
<div class="center">{logo_tag}<h1>{_esc(store_name)}</h1><h2>{title} رقم {_esc(inv.get('number'))}</h2></div>
<div class="meta">
<p>التاريخ: {_esc(inv.get('date'))}</p>
<p>{'العميل' if kind == 'sale' else 'المورد'}: {_esc(party or '—')}</p>
<p>طريقة الدفع: {_esc(payment_label)}</p>{rate_note}</div>
<table><thead><tr><th>الصنف</th><th>الكمية</th><th>السعر</th>{disc_head}<th>الإجمالي</th></tr></thead>
<tbody>{''.join(rows_html) or '<tr><td colspan="5">لا توجد أصناف</td></tr>'}</tbody></table>
<table class="totals">
<tr><td>المجموع الفرعي</td><td>{_fmt(inv.get('subtotal'), currency)}</td></tr>
<tr><td>الخصم</td><td>{_fmt(inv.get('discount'), currency)}</td></tr>
{expenses_row}
<tr><td>الإجمالي</td><td>{_fmt(inv.get('total'), currency)}</td></tr>
<tr><td>المدفوع</td><td>{_fmt(inv.get('paid'), currency)}</td></tr>
<tr><td>المتبقي</td><td>{_fmt(inv.get('remaining'), currency)}</td></tr>
</table>
<p class="footer">{_esc(footer)}</p>
</div></body></html>"""


def table_html(title, headers, rows, period="", totals=None, currency=BASE_CURRENCY):
    """HTML عام لطباعة أي تقرير جدولي (يستخدمه reports.py و counts.py)."""
    head = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in row) + "</tr>" for row in rows)
    totals_html = ""
    if totals:
        totals_html = "<p><strong>" + " | ".join(
            f"{_esc(k)}: {_esc(v)}" for k, v in totals.items()) + "</strong></p>"
    return f"""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<style>body{{font-family:'Segoe UI',Tahoma,sans-serif;font-size:13px;color:#1A2733;margin:0}}
.page{{width:190mm;margin:0 auto;padding:5mm}}h1{{font-size:17px;margin:4px 0}}
table{{width:100%;border-collapse:collapse;margin:8px 0}}th,td{{border:1px solid #999;padding:4px 6px;text-align:right}}
th{{background:#0B2C4A;color:#fff}}</style></head><body><div class="page">
<h1>{_esc(title)}</h1><p>الفترة: {_esc(period or '—')}</p>
<table><thead><tr>{head}</tr></thead><tbody>{body or '<tr><td colspan="99">لا توجد بيانات في هذه الفترة</td></tr>'}</tbody></table>
{totals_html}</div></body></html>"""


def print_html(parent, html, printer_name=None, size="a4"):
    """معاينة قبل الطباعة عبر QPrintPreviewDialog ثم الطباعة على الطابعة المختارة.

    ترفع RuntimeError إن لم تتوفر PySide6.
    """
    try:
        # Qt6: QPrinter في QtGui، وQPrintPreviewDialog في QtWidgets
        # (وحدة QtPrintSupport كانت في Qt5 فقط)
        from PySide6.QtGui import QPrinter
        from PySide6.QtWidgets import QPrintPreviewDialog, QMessageBox
    except ImportError:
        try:
            from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
            from PySide6.QtWidgets import QMessageBox
        except ImportError as exc:
            raise RuntimeError("الطباعة تتطلب PySide6 وهي غير مثبتة في هذه البيئة") from exc
    from PySide6.QtGui import QTextDocument
    printer = QPrinter(QPrinter.HighResolution)
    if size == "thermal":
        printer.setPageSizeMM((80, 297)) if hasattr(printer, "setPageSizeMM") else None
    if printer_name:
        printer.setPrinterName(printer_name)
    doc = QTextDocument()
    doc.setHtml(html)
    preview = QPrintPreviewDialog(printer, parent)
    preview.setWindowTitle("معاينة قبل الطباعة")
    preview.paintRequested.connect(lambda p: doc.print_(p))
    if preview.exec() != QPrintPreviewDialog.Accepted:
        return False
    QMessageBox.information(parent, "الطباعة", "تم إرسال المستند إلى الطابعة.")
    return True


def available_printers():
    """أسماء الطابعات المتاحة (قائمة فارغة إن لم تتوفر PySide6)."""
    try:
        # Qt6: QPrinterInfo في QtGui وليس QtPrintSupport (التي كانت في Qt5)
        from PySide6.QtGui import QPrinterInfo
        return [p.printerName() for p in QPrinterInfo.availablePrinters()]
    except ImportError:
        try:
            from PySide6.QtPrintSupport import QPrinterInfo
            return [p.printerName() for p in QPrinterInfo.availablePrinters()]
        except ImportError:
            return []
