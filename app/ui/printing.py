# -*- coding: utf-8 -*-
"""الطباعة — توليد HTML للفواتير (حراري 80mm / A4) والمعاينة قبل الطباعة.

invoice_html مستقلة عن Qt تماماً (تُختبر دون PySide6).
print_html تستخدم QPrinter و QPrintPreviewDialog للمعاينة قبل الطباعة.
"""
import html as _html
from datetime import datetime

try:
    from ..config import COLORS, BASE_CURRENCY, currency_decimals, currency_short, currency_name, APP_NAME_AR, payment_type_name
    from ..database import get_setting
except ImportError:  # استيراد مباشر أثناء الاختبار
    from app.config import COLORS, BASE_CURRENCY, currency_decimals, currency_short, currency_name, APP_NAME_AR, payment_type_name
    from app.database import get_setting

def _fmt(value, currency=BASE_CURRENCY):
    """مبلغ منسق: رقم فقط بلا اسم عملة وبلا أصفار زائدة (أمر شُهدي
    2026-12-09 — بلا «جنيه» وبلا «.00» في كل الشاشات)."""
    try:
        dec = currency_decimals(currency)
        s = f"{float(value or 0):,.{dec}f}"
        return s.rstrip("0").rstrip(".") if "." in s else s
    except (TypeError, ValueError):
        return f"{value}"


def _fmt_num(value, currency=BASE_CURRENCY):
    """مبلغ برقم صافٍ بلا اسم عملة وبلا أصفار زائدة — لخلايا الفاتورة
    الضيقة (العملة تُذكر مرة واحدة في بيانات الفاتورة)، حتى لا ينكسر
    المبلغ على سطرين."""
    try:
        dec = currency_decimals(currency)
        s = f"{float(value or 0):,.{dec}f}"
        return s.rstrip("0").rstrip(".") if "." in s else s
    except (TypeError, ValueError):
        return f"{value}"


def _esc(value):
    return _html.escape("" if value is None else str(value))


def _invoice_setting(con, key, default):
    try:
        return get_setting(con, key, default)
    except Exception:
        return default


def invoice_html(con, invoice_id, kind="sale", size=None):
    """تعيد HTML كاملاً لفاتورة بيع أو شراء — بالشكل المعروف في المحلات:
    كبيرة وواضحة، مسطّرة بخطوط كحلية على كل خلية (نظام أعمدة وصفوف
    كالإكسل)، بعمود ترقيم، وبحجم وخط يتبعان إعدادات الفاتورة الخاصة.

    kind: 'sale' | 'purchase' — size: None (من الإعدادات) | 'thermal' | 'a4'.
    الإعدادات: invoice_size (thermal/a4)، invoice_font (حجم الخط الأساسي)،
    invoice_show_footer (إظهار التذييل)، invoice_show_datetime (إظهار وقت الطباعة).
    ترفع ValueError إن لم توجد الفاتورة.
    """
    if kind not in ("sale", "purchase"):
        raise ValueError("نوع الفاتورة غير صحيح")
    if size is None:
        size = _invoice_setting(con, "invoice_size", "thermal") or "thermal"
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
    store_name = get_setting(con, "store_name", "")
    footer = get_setting(con, "receipt_footer", "شكراً لتعاملكم معنا")
    show_footer = str(_invoice_setting(con, "invoice_show_footer", "1")) != "0"
    show_datetime = str(_invoice_setting(con, "invoice_show_datetime", "1")) != "0"
    currency = inv.get("currency") or BASE_CURRENCY
    title = "فاتورة بيع" if kind == "sale" else "فاتورة شراء"
    width = "80mm" if size == "thermal" else "190mm"
    # حجم الخط من الإعدادات (11–22) — الحراري يستخدمه كما هو، وA4 أكبر بنقطتين.
    try:
        base = int(_invoice_setting(con, "invoice_font", "15") or 15)
    except (TypeError, ValueError):
        base = 15
    base = max(11, min(22, base))
    if size == "thermal":
        font, brand_size, title_size, grand_size, small = base, base + 11, base + 4, base + 5, base - 2
        items_font = base - 3  # جدول الأصناف أصغر قليلاً ليتسع لـ 5 أعمدة في 80مم
    else:
        font, brand_size, title_size, grand_size, small = base + 2, base + 15, base + 7, base + 7, base
        items_font = base + 2
    # عمود الخصم يظهر فقط عند وجود خصم فعلي — فاتورة أنظف بلا أعمدة صفرية.
    has_discount = kind == "sale" and (
        any(float(dict(ln).get("discount") or 0) > 0 for ln in lines)
        or float(inv.get("discount") or 0) > 0)
    # عمود الترقيم «م» يظهر في A4 فقط — الحراري 80مم ضيق وتسع 4 أعمدة فقط.
    show_num = size == "a4"
    rows_html = []
    for i, ln in enumerate(lines, 1):
        ln = dict(ln)
        disc = (f"<td class=\"num\">{_fmt_num(ln.get('discount', 0), currency)}</td>"
                if has_discount else "")
        num_cell = f"<td class=\"num\">{i}</td>" if show_num else ""
        try:
            qty_txt = f"{float(ln.get('qty') or 0):g}"
        except (TypeError, ValueError):
            qty_txt = _esc(ln.get('qty'))
        rows_html.append(
            "<tr>"
            f"{num_cell}"
            f"<td>{_esc(ln.get('name'))}</td>"
            f"<td class=\"num\">{qty_txt}</td>"
            f"<td class=\"num\">{_fmt_num(ln.get('price'), currency)}</td>"
            f"{disc}"
            f"<td class=\"num\">{_fmt_num(ln.get('total'), currency)}</td>"
            "</tr>")
    disc_head = "<th>الخصم</th>" if has_discount else ""
    num_head = '<th class="num">م</th>' if show_num else ""
    colspan = (6 if has_discount else 5) if show_num else (5 if has_discount else 4)
    rate_row = ""
    if inv.get("exchange_rate") and float(inv["exchange_rate"]) != 1:
        rate_row = (f"<tr><td>سعر الصرف</td><td class=\"num\">{inv['exchange_rate']} "
                    f"({currency_short(currency)} مقابل {currency_short(BASE_CURRENCY)})</td></tr>")
    payment_label = payment_type_name(inv.get("payment_type"))
    expenses_row = ""
    if kind == "purchase":
        expenses_row = (f"<tr><td>مصروفات إضافية</td>"
                        f"<td class=\"num\">{_fmt_num(inv.get('expenses'), currency)}</td></tr>")
    remaining = float(inv.get("remaining") or 0)
    due_cls = "due" if remaining > 0 else "paid-ok"
    printed_at = datetime.now().strftime("%d/%m/%Y %H:%M")
    store_row = (f"<br><span class=\"store\">{_esc(store_name)}</span>"
                 if store_name else "")
    footer_html = f"<p class=\"footer\">{_esc(footer)}</p>" if show_footer and footer else ""
    printed_html = f"<p class=\"printed\">طُبعت: {printed_at}</p>" if show_datetime else ""
    return f"""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<style>
  body {{ font-family: 'Segoe UI', Tahoma, sans-serif; font-size: {font}px; color: #292D38; margin: 0; }}
  .page {{ width: {width}; margin: 0 auto; padding: 4mm; }}
  .brand {{ width: 100%; border-collapse: collapse; }}
  .brand td {{ background: #18233F; color: #fff; text-align: center; font-size: {brand_size}px; font-weight: bold; padding: 8px 4px; }}
  .brand .store {{ font-size: {small + 2}px; color: #D7B8A1; font-weight: normal; }}
  .inv-title {{ text-align: center; font-size: {title_size}px; font-weight: bold; margin: 10px 0 6px; }}
  .meta {{ width: 100%; border-collapse: collapse; margin: 6px 0; }}
  .meta td {{ border: 1.5px solid #18233F; padding: 5px 6px; }}
  .meta td:first-child {{ color: #18233F; font-weight: bold; width: 30%; }}
  table.items {{ width: 100%; border-collapse: collapse; margin: 8px 0; font-size: {items_font}px; }}
  table.items th, table.items td {{ border: 1.5px solid #18233F; padding: 3px 4px; }}
  table.items td.num {{ white-space: nowrap; }}  /* المبلغ لا ينكسر أبداً في منتصف الرقم */
  table.items th {{ background: #18233F; color: #fff; text-align: right; white-space: nowrap; }}
  table.items th.num {{ text-align: center; }}
  .num {{ text-align: left; }}
  .totals {{ width: 100%; border-collapse: collapse; margin: 8px 0; }}
  .totals td {{ border: 1.5px solid #18233F; padding: 5px 6px; }}
  .totals tr.grand td {{ background: #18233F; color: #fff; font-size: {grand_size}px; font-weight: bold; padding: 7px 6px; }}
  .paid-ok {{ color: #1E9E6A; font-weight: bold; }}
  .due {{ color: #D64545; font-weight: bold; }}
  .footer {{ text-align: center; margin-top: 12px; font-size: {small}px; color: #555; border-top: 1.5px solid #18233F; padding-top: 8px; }}
  .printed {{ text-align: center; font-size: {small - 1}px; color: #888; }}
</style></head><body><div class="page">
<table class="brand"><tr><td>{APP_NAME_AR}{store_row}</td></tr></table>
<div class="inv-title">{title} رقم {_esc(inv.get('number'))}</div>
<table class="meta">
<tr><td>التاريخ</td><td class="num">{_esc(inv.get('date'))}</td></tr>
<tr><td>{'العميل' if kind == 'sale' else 'المورد'}</td><td>{_esc(party or '—')}</td></tr>
<tr><td>طريقة الدفع</td><td>{_esc(payment_label)}</td></tr>
<tr><td>العملة</td><td>{_esc(currency_name(currency))}</td></tr>{rate_row}</table>
<table class="items"><thead><tr>{num_head}<th>الصنف</th><th class="num">الكمية</th><th class="num">السعر</th>{disc_head}<th class="num">الإجمالي</th></tr></thead>
<tbody>{''.join(rows_html) or f'<tr><td colspan="{colspan}">لا توجد أصناف</td></tr>'}</tbody></table>
<table class="totals">
<tr><td>المجموع</td><td class="num">{_fmt_num(inv.get('subtotal'), currency)}</td></tr>
<tr><td>الخصم</td><td class="num">{_fmt_num(inv.get('discount'), currency)}</td></tr>
{expenses_row}
<tr class="grand"><td>الإجمالي</td><td class="num">{_fmt_num(inv.get('total'), currency)}</td></tr>
<tr><td>المدفوع</td><td class="num paid-ok">{_fmt_num(inv.get('paid'), currency)}</td></tr>
<tr><td>المتبقي</td><td class="num {due_cls}">{_fmt_num(inv.get('remaining'), currency)}</td></tr>
</table>
{footer_html}
{printed_html}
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
<style>body{{font-family:'Segoe UI',Tahoma,sans-serif;font-size:14px;color:#292D38;margin:0}}
.page{{width:190mm;margin:0 auto;padding:5mm}}h1{{font-size:19px;margin:4px 0}}
table{{width:100%;border-collapse:collapse;margin:8px 0}}th,td{{border:1px solid #999;padding:4px 6px;text-align:right}}
th{{background:#18233F;color:#fff}}</style></head><body><div class="page">
<h1>{_esc(title)}</h1><p>الفترة: {_esc(period or '—')}</p>
<table><thead><tr>{head}</tr></thead><tbody>{body or '<tr><td colspan="99">لا توجد بيانات في هذه الفترة</td></tr>'}</tbody></table>
{totals_html}</div></body></html>"""


def print_html(parent, html, printer_name=None, size="a4"):
    """معاينة قبل الطباعة عبر QPrintPreviewDialog ثم الطباعة على الطابعة المختارة.

    ترفع RuntimeError إن لم تتوفر PySide6.
    """
    try:
        # PySide6 6.12 (مُتحقق بالاستيراد المباشر): QPrinter وQPrintPreviewDialog
        # غير موجودين في QtGui/QtWidgets؛ هما في PySide6.QtPrintSupport فقط.
        from PySide6.QtGui import QPrinter
        from PySide6.QtWidgets import QPrintPreviewDialog
    except ImportError:
        try:
            from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
        except ImportError as exc:
            raise RuntimeError("الطباعة تتطلب PySide6 وهي غير مثبتة في هذه البيئة") from exc
    try:
        from .theme import msg_info, arabic_preview
    except ImportError:
        from app.ui.theme import msg_info, arabic_preview
    from PySide6.QtGui import QTextDocument
    printer = QPrinter(QPrinter.HighResolution)
    if size == "thermal":
        printer.setPageSizeMM((80, 297)) if hasattr(printer, "setPageSizeMM") else None
    if printer_name:
        printer.setPrinterName(printer_name)
    doc = QTextDocument()
    doc.setHtml(html)
    preview = QPrintPreviewDialog(printer, parent)
    arabic_preview(preview, printer)
    preview.paintRequested.connect(lambda p: doc.print_(p))
    if preview.exec() != QPrintPreviewDialog.Accepted:
        return False
    msg_info(parent, "الطباعة", "تم إرسال المستند إلى الطابعة.")
    return True


def available_printers():
    """أسماء الطابعات المتاحة (قائمة فارغة إن لم تتوفر PySide6)."""
    try:
        # PySide6 6.12: QPrinterInfo في PySide6.QtPrintSupport فقط (مُتحقق بالاستيراد المباشر)
        from PySide6.QtPrintSupport import QPrinterInfo
        return [p.printerName() for p in QPrinterInfo.availablePrinters()]
    except ImportError:
        try:
            from PySide6.QtGui import QPrinterInfo
            return [p.printerName() for p in QPrinterInfo.availablePrinters()]
        except ImportError:
            return []
