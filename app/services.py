# -*- coding: utf-8 -*-
"""منطق الأعمال — المصدر الوحيد للحقيقة. الواجهات والاختبارات تستدعي هذه الدوال فقط
للعمليات المغيّرة، فتبقى المخزون والحسابات والصندوق مترابطة في معاملة واحدة.
تكلفة المخزون: المتوسط المرجح المتحرك، ولا تتغير تكلفة المعاملات التاريخية.
"""
import hashlib
from .config import BASE_CURRENCY
from .database import account_id, get_setting
from .models.accounting import post_journal

def hash_pw(pw): return hashlib.sha256(pw.encode()).hexdigest()
def check_pw(pw, h): return hash_pw(pw) == h

def audit(con, user_id, action, entity, entity_id, details=""):
    con.execute("INSERT INTO audit_log(user_id,action,entity,entity_id,details) VALUES(?,?,?,?,?)",
                (user_id, action, entity, entity_id, details))

def next_number(con, table, prefix):
    n = con.execute(f"SELECT COUNT(*) c FROM {table}").fetchone()["c"] + 1
    return f"{prefix}-{n:06d}"

def create_user(con, username, password, full_name, role, must_change=0):
    cur = con.cursor()
    cur.execute("INSERT INTO users(username,password_hash,full_name,role,must_change_password) VALUES(?,?,?,?,?)",
                (username, hash_pw(password), full_name, role, must_change))
    return cur.lastrowid

def create_product(con, name, barcode=None, category_id=None, unit="قطعة", purchase_price=0, sale_price=0, qty=0, reorder_level=0,
                   pack_qty=0, dozen_price=0, pack_price=0, wholesale_price=0, company=""):
    cur = con.cursor()
    cur.execute("""INSERT INTO products(name,barcode,category_id,unit,purchase_price,sale_price,avg_cost,qty,reorder_level,
                   pack_qty,dozen_price,pack_price,wholesale_price,company)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (name, barcode, category_id, unit, purchase_price, sale_price, purchase_price, qty, reorder_level,
                 pack_qty, dozen_price, pack_price, wholesale_price, company or ""))
    return cur.lastrowid

_PRODUCT_FIELDS = {"name", "barcode", "category_id", "unit", "purchase_price", "sale_price",
                   "reorder_level", "pack_qty", "dozen_price", "pack_price",
                   "wholesale_price", "company"}

def update_product(con, product_id, **fields):
    """تحديث حقول تعريف الصنف فقط (الكمية لا تتغير هنا؛ حركتها عبر الفواتير والجرد)."""
    sets = {k: v for k, v in fields.items() if k in _PRODUCT_FIELDS}
    if not sets:
        return
    sets["barcode"] = sets.get("barcode") or None
    cols = ", ".join(f"{k}=?" for k in sets)
    con.execute(f"UPDATE products SET {cols} WHERE id=?", (*sets.values(), product_id))
    con.commit()

def add_flavor(con, product_id, name, barcode=None):
    """نكهة/نوع فرعي للصنف بباركودها الخاص (مثل نكهات العصير في نظام دلفي)."""
    cur = con.cursor()
    cur.execute("INSERT INTO product_flavors(product_id,name,barcode) VALUES(?,?,?)",
                (product_id, name.strip(), (barcode or "").strip() or None))
    con.commit()
    return cur.lastrowid

def list_flavors(con, product_id):
    return [dict(r) for r in con.execute(
        "SELECT id, name, barcode FROM product_flavors WHERE product_id=? ORDER BY id", (product_id,)).fetchall()]

def delete_flavor(con, flavor_id):
    con.execute("DELETE FROM product_flavors WHERE id=?", (flavor_id,))
    con.commit()

def find_product_by_barcode(con, code):
    """إيجاد الصنف بباركوده أو بباركود إحدى نكهاته (لمسح الباركود في نقطة البيع)."""
    row = con.execute(
        "SELECT id, name, barcode, sale_price, qty, avg_cost, unit FROM products WHERE active=1 AND barcode=?",
        (code,)).fetchone()
    if row:
        return dict(row)
    row = con.execute(
        """SELECT p.id, p.name, p.barcode, p.sale_price, p.qty, p.avg_cost, p.unit
           FROM product_flavors f JOIN products p ON p.id=f.product_id
           WHERE p.active=1 AND f.barcode=?""", (code,)).fetchone()
    return dict(row) if row else None

def _apply_stock(con, product_id, qty_change, cost, ref_type, ref_id, user_id):
    """تحديث الكمية + المتوسط المرجح عند الشراء فقط (qty_change>0 وسعر شراء)."""
    p = con.execute("SELECT qty, avg_cost FROM products WHERE id=?", (product_id,)).fetchone()
    if not p: raise ValueError("الصنف غير موجود")
    new_qty = p["qty"] + qty_change
    if new_qty < -0.001: raise ValueError("الكمية غير كافية في المخزون")
    new_avg = p["avg_cost"]
    if qty_change > 0 and cost and cost > 0:
        total_cost = p["qty"] * p["avg_cost"] + qty_change * cost
        new_avg = total_cost / new_qty if new_qty else cost
    con.execute("UPDATE products SET qty=?, avg_cost=? WHERE id=?", (round(new_qty, 3), round(new_avg, 4), product_id))
    con.execute("INSERT INTO stock_movements(product_id,qty_change,cost,ref_type,ref_id,user_id) VALUES(?,?,?,?,?,?)",
                (product_id, qty_change, cost or 0, ref_type, ref_id, user_id))

def _cashbox(con, cashbox_id, amount, direction, kind, ref_id, user_id):
    cb = con.execute("SELECT balance FROM cashboxes WHERE id=?", (cashbox_id,)).fetchone()
    if not cb: raise ValueError("الصندوق غير موجود")
    new_bal = cb["balance"] + (amount if direction == "in" else -amount)
    if new_bal < -0.005: raise ValueError("رصيد الصندوق غير كافٍ")
    con.execute("UPDATE cashboxes SET balance=? WHERE id=?", (round(new_bal, 3), cashbox_id))
    con.execute("INSERT INTO cash_movements(cashbox_id,amount,direction,kind,ref_type,ref_id,user_id) VALUES(?,?,?,?,?,?,?)",
                (cashbox_id, amount, direction, kind, kind, ref_id, user_id))

def create_purchase(con, supplier_id, lines, paid=0, payment_type="cash", currency=BASE_CURRENCY, exchange_rate=1.0,
                    discount=0, expenses=0, cashbox_id=1, user_id=None):
    """lines: [(product_id, qty, price)] — يحدّث المخزون (متوسط مرجح) وحساب المورد والصندوق والقيد."""
    if not lines: raise ValueError("فاتورة الشراء فارغة")
    subtotal = round(sum(q * p for _, q, p in lines), 3)
    total = round(subtotal - discount + expenses, 3)
    if paid < 0 or paid > total: raise ValueError("المدفوع غير صحيح")
    number = next_number(con, "purchase_invoices", "PUR")
    cur = con.cursor()
    cur.execute("""INSERT INTO purchase_invoices(number,supplier_id,subtotal,discount,expenses,total,paid,remaining,
                   payment_type,currency,exchange_rate,user_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (number, supplier_id, subtotal, discount, expenses, total, paid, round(total - paid, 3), payment_type, currency, exchange_rate, user_id))
    inv_id = cur.lastrowid
    for pid, qty, price in lines:
        p = con.execute("SELECT name FROM products WHERE id=?", (pid,)).fetchone()
        cur.execute("INSERT INTO purchase_lines(invoice_id,product_id,name,qty,price,total) VALUES(?,?,?,?,?,?)",
                    (inv_id, pid, p["name"], qty, price, round(qty * price, 3)))
        _apply_stock(con, pid, qty, price, "purchase", inv_id, user_id)
    # قيد صحيح: المخزون مدين، المورد دائن بالباقي، الصندوق دائن بالمدفوع
    jl = [("1200", total, 0), ("2000", 0, round(total - paid, 3))]
    if paid: jl.append(("1000", 0, paid))
    post_journal(con, f"فاتورة شراء {number}", jl, ref_type="purchase", ref_id=inv_id, user_id=user_id)
    if paid: _cashbox(con, cashbox_id, paid, "out", "purchase", inv_id, user_id)
    audit(con, user_id, "create", "purchase_invoices", inv_id, number)
    con.commit(); return inv_id, number, total

def create_sale(con, customer_id, lines, paid=0, payment_type="cash", currency=BASE_CURRENCY, exchange_rate=1.0,
                discount=0, cashbox_id=1, user_id=None, allow_credit=True, number=None,
                card_paid=0, bank_id=None):
    """lines: [(product_id, qty, price)] — البيع الآجل مسموح فقط إن allow_credit.
    يخصم المخزون، ويحسب COGS بالمتوسط المرجح وقت البيع (مخزّن في السطر ولا يتغير لاحقاً).
    number: رقم فاتورة مخصص (مثل ترقيم نقطة البيع 97000001)؛ إن لم يُعطَ يُولَّد تلقائياً.
    paid = المدفوع نقداً، card_paid = المدفوع بالبطاقة (يذهب إلى البنك المختار، لا إلى الصندوق)."""
    if not lines: raise ValueError("فاتورة البيع فارغة")
    subtotal = round(sum(q * p for _, q, p in lines), 3)
    total = round(subtotal - discount, 3)
    if paid < 0 or card_paid < 0 or paid + card_paid > total: raise ValueError("المدفوع غير صحيح")
    if card_paid and not bank_id: raise ValueError("اختر البنك للمدفوع بالبطاقة")
    if paid + card_paid < total and not allow_credit: raise ValueError("البيع الآجل غير مسموح لهذا المستخدم")
    total_paid = round(paid + card_paid, 3)
    remaining = round(total - total_paid, 3)
    if total_paid >= total:
        payment_type = "card" if card_paid and not paid else ("mixed" if card_paid else "cash")
    else:
        payment_type = "credit"
    number = number or next_number(con, "sales_invoices", "SAL")
    cur = con.cursor()
    cur.execute("""INSERT INTO sales_invoices(number,customer_id,subtotal,discount,total,paid,remaining,
                   payment_type,currency,exchange_rate,user_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (number, customer_id, subtotal, discount, total, total_paid, remaining, payment_type, currency, exchange_rate, user_id))
    inv_id = cur.lastrowid
    cogs = 0.0
    for pid, qty, price in lines:
        p = con.execute("SELECT name, avg_cost, qty FROM products WHERE id=?", (pid,)).fetchone()
        if p["qty"] < qty: raise ValueError(f"الكمية غير كافية للصنف {p['name']}")
        cost = p["avg_cost"]; cogs += round(qty * cost, 3)
        cur.execute("INSERT INTO sales_lines(invoice_id,product_id,name,qty,price,cost,total) VALUES(?,?,?,?,?,?,?)",
                    (inv_id, pid, p["name"], qty, price, cost, round(qty * price, 3)))
        _apply_stock(con, pid, -qty, cost, "sale", inv_id, user_id)
    # قيد المبيعات: مدين صندوق (نقدي) / بنك (بطاقة) / عملاء (المتبقي)، دائن مبيعات؛
    # وقيد التكلفة: مدين COGS دائن مخزون
    entries = []
    if paid: entries.append(("1000", paid, 0))
    if card_paid: entries.append(("1020", card_paid, 0))
    if remaining: entries.append(("1100", remaining, 0))
    entries.append(("4000", 0, total))
    post_journal(con, f"فاتورة بيع {number}", entries, ref_type="sale", ref_id=inv_id, user_id=user_id)
    if cogs: post_journal(con, f"تكلفة بضاعة فاتورة {number}", [("5000", cogs, 0), ("1200", 0, cogs)], ref_type="sale_cogs", ref_id=inv_id, user_id=user_id)
    if paid: _cashbox(con, cashbox_id, paid, "in", "sale", inv_id, user_id)
    if card_paid: _bank_move(con, bank_id, card_paid, "in", "card", "sale", inv_id, user_id)
    audit(con, user_id, "create", "sales_invoices", inv_id, number)
    con.commit(); return inv_id, number, total, cogs

def record_return(con, kind, ref_invoice_id, product_id, qty, reason="", user_id=None, cashbox_id=1):
    """kind: 'sale' أو 'purchase' — يعيد الكمية للمخزون (مرتجع بيع) أو يخصمها (مرتجع شراء)، ويعكس القيد جزئياً."""
    p = con.execute("SELECT name, avg_cost, sale_price, purchase_price FROM products WHERE id=?", (product_id,)).fetchone()
    if not p: raise ValueError("الصنف غير موجود")
    price = p["sale_price"] if kind == "sale" else p["purchase_price"]
    amount = round(qty * price, 3)
    number = next_number(con, "returns", "RET")
    cur = con.cursor()
    cur.execute("INSERT INTO returns(number,kind,ref_invoice_id,product_id,qty,amount,reason,user_id) VALUES(?,?,?,?,?,?,?,?)",
                (number, kind, ref_invoice_id, product_id, qty, amount, reason, user_id))
    rid = cur.lastrowid
    if kind == "sale":
        _apply_stock(con, product_id, qty, p["avg_cost"], "sale_return", rid, user_id)
        post_journal(con, f"مرتجع بيع {number}", [("4000", amount, 0), ("1000", 0, amount)], ref_type="return", ref_id=rid, user_id=user_id)
        _cashbox(con, cashbox_id, amount, "out", "sale_return", rid, user_id)
        if ref_invoice_id:
            con.execute("UPDATE sales_invoices SET total=MAX(0,total-?), remaining=MAX(0,remaining-?) WHERE id=?",
                        (amount, amount, ref_invoice_id))
    else:
        _apply_stock(con, product_id, -qty, p["avg_cost"], "purchase_return", rid, user_id)
        post_journal(con, f"مرتجع شراء {number}", [("2000", amount, 0), ("1200", 0, amount)], ref_type="return", ref_id=rid, user_id=user_id)
        if ref_invoice_id:
            con.execute("UPDATE purchase_invoices SET total=MAX(0,total-?), remaining=MAX(0,remaining-?) WHERE id=?",
                        (amount, amount, ref_invoice_id))
    audit(con, user_id, "create", "returns", rid, number)
    con.commit(); return rid, number, amount

def collect_payment(con, party_type, party_id, amount, method="cash", cashbox_id=1, user_id=None, note=""):
    """تحصيل من عميل (in) أو دفع لمورد (out). party_type: 'customer'|'supplier'
    يوزّع المبلغ على أقدم الفواتير المفتوحة (FIFO) ويحدّث paid/remaining فيها،
    فينقص دين العميل / مستحقات المورد فعلاً."""
    if amount <= 0: raise ValueError("المبلغ يجب أن يكون أكبر من صفر")
    cur = con.cursor()
    direction = "in" if party_type == "customer" else "out"
    cur.execute("INSERT INTO payments(party_type,party_id,amount,direction,method,cashbox_id,user_id,note) VALUES(?,?,?,?,?,?,?,?)",
                (party_type, party_id, amount, direction, method, cashbox_id, user_id, note))
    pid = cur.lastrowid
    # توزيع FIFO على الفواتير المفتوحة
    if party_type == "customer":
        table, col = "sales_invoices", "customer_id"
    elif party_type == "supplier":
        table, col = "purchase_invoices", "supplier_id"
    else:
        raise ValueError("نوع الطرف غير صحيح")
    remaining_to_allocate = round(amount, 3)
    open_invs = con.execute(
        f"SELECT id, paid, remaining FROM {table} WHERE {col}=? AND status='posted' AND remaining>0 ORDER BY id",
        (party_id,)).fetchall()
    for inv in open_invs:
        if remaining_to_allocate <= 0: break
        applied = min(round(inv["remaining"], 3), remaining_to_allocate)
        con.execute(f"UPDATE {table} SET paid=?, remaining=? WHERE id=?",
                    (round(inv["paid"] + applied, 3), round(inv["remaining"] - applied, 3), inv["id"]))
        remaining_to_allocate = round(remaining_to_allocate - applied, 3)
    if party_type == "customer":
        post_journal(con, f"تحصيل من عميل #{party_id}", [("1000", amount, 0), ("1100", 0, amount)], ref_type="payment", ref_id=pid, user_id=user_id)
    else:
        post_journal(con, f"دفع لمورد #{party_id}", [("2000", amount, 0), ("1000", 0, amount)], ref_type="payment", ref_id=pid, user_id=user_id)
    _cashbox(con, cashbox_id, amount, direction, "payment", pid, user_id)
    audit(con, user_id, "create", "payments", pid, f"{party_type} {party_id} {amount}")
    con.commit(); return pid

def create_voucher(con, kind, amount, party="", cashbox_id=1, user_id=None, note=""):
    """kind: 'receipt' قبض أو 'payment' صرف."""
    if amount <= 0: raise ValueError("المبلغ يجب أن يكون أكبر من صفر")
    number = next_number(con, "vouchers", "VOU")
    cur = con.cursor()
    cur.execute("INSERT INTO vouchers(number,kind,amount,party,cashbox_id,user_id,note) VALUES(?,?,?,?,?,?,?)",
                (number, kind, amount, party, cashbox_id, user_id, note))
    vid = cur.lastrowid
    if kind == "receipt":
        post_journal(con, f"سند قبض {number}", [("1000", amount, 0), ("4100", 0, amount)], ref_type="voucher", ref_id=vid, user_id=user_id)
        _cashbox(con, cashbox_id, amount, "in", "voucher", vid, user_id)
    else:
        post_journal(con, f"سند صرف {number}", [("5200", amount, 0), ("1000", 0, amount)], ref_type="voucher", ref_id=vid, user_id=user_id)
        _cashbox(con, cashbox_id, amount, "out", "voucher", vid, user_id)
    audit(con, user_id, "create", "vouchers", vid, number)
    con.commit(); return vid, number

def customer_balance(con, customer_id):
    """رصيد العميل الحالي بإشارة دلفي: سالب = العميل مدين لنا (نطالبه)،
    موجب = العميل دائن (يطالبنا).
    الرصيد = رصيد أول المدة − مجموع المتبقي من فواتير البيع المرحّلة
    (المتبقي يخصم منه التحصيل تلقائياً عبر FIFO في collect_payment)."""
    row = con.execute("SELECT opening_balance FROM customers WHERE id=?", (customer_id,)).fetchone()
    opening = row["opening_balance"] if row else 0
    rem = con.execute("SELECT COALESCE(SUM(remaining),0) s FROM sales_invoices WHERE customer_id=? AND status='posted'",
                      (customer_id,)).fetchone()["s"]
    return round((opening or 0) - (rem or 0), 3)


def supplier_balance(con, supplier_id):
    """رصيد المورد الحالي: موجب = نحن مدينون للمورد (يطالبنا).
    الرصيد = رصيد أول المدة + مجموع المتبقي من فواتير الشراء المرحّلة."""
    row = con.execute("SELECT opening_balance FROM suppliers WHERE id=?", (supplier_id,)).fetchone()
    opening = row["opening_balance"] if row else 0
    rem = con.execute("SELECT COALESCE(SUM(remaining),0) s FROM purchase_invoices WHERE supplier_id=? AND status='posted'",
                      (supplier_id,)).fetchone()["s"]
    return round((opening or 0) + (rem or 0), 3)


def debt_statement(con, party="customer", basis="current", kind="debtors", sale_type=None):
    """كشف الديون (دلفي): basis أول المدة/الحالي، kind مدينين/دائنين،
    وتصفية حسب نوع البيع (الكل/قطاعي/جملة1/جملة2/تكلفة).
    يعيد [(id, name, balance, region, sales_rep)] مرتبة حسب |الرصيد| تنازلياً."""
    out = []
    if party == "customer":
        rows = con.execute("SELECT * FROM customers ORDER BY name").fetchall()
        for r in rows:
            bal = (r["opening_balance"] or 0) if basis == "opening" else customer_balance(con, r["id"])
            if sale_type and r["sale_type"] != sale_type:
                continue
            if kind == "debtors" and bal < -0.0005:
                out.append((r["id"], r["name"], round(bal, 3), r["region"] or "", r["sales_rep"] or ""))
            elif kind == "creditors" and bal > 0.0005:
                out.append((r["id"], r["name"], round(bal, 3), r["region"] or "", r["sales_rep"] or ""))
    else:
        rows = con.execute("SELECT * FROM suppliers ORDER BY name").fetchall()
        for r in rows:
            bal = (r["opening_balance"] or 0) if basis == "opening" else supplier_balance(con, r["id"])
            if kind == "creditors" and bal > 0.0005:
                out.append((r["id"], r["name"], round(bal, 3), "", ""))
            elif kind == "debtors" and bal < -0.0005:
                out.append((r["id"], r["name"], round(bal, 3), "", ""))
    return sorted(out, key=lambda t: -abs(t[2]))


def create_asset(con, name, code="", category="", purchase_date=None, purchase_value=0, current_value=None, location="", note=""):
    """إضافة أصل ثابت (بطاقة أصل — دلفي)."""
    if not name or not name.strip():
        raise ValueError("اسم الأصل مطلوب")
    cur = con.cursor()
    cur.execute("""INSERT INTO assets(name,code,category,purchase_date,purchase_value,current_value,location,note)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (name.strip(), code or "", category or "", purchase_date,
                 round(purchase_value, 3), round(current_value if current_value is not None else purchase_value, 3),
                 location or "", note or ""))
    con.commit(); return cur.lastrowid


def create_employee(con, name, phone="", job="", salary=0, hire_date=None, note=""):
    """إضافة موظف (بطاقة موظف — دلفي)."""
    if not name or not name.strip():
        raise ValueError("اسم الموظف مطلوب")
    cur = con.cursor()
    cur.execute("INSERT INTO employees(name,phone,job,salary,hire_date,note) VALUES(?,?,?,?,?,?)",
                (name.strip(), phone or "", job or "", round(salary, 3), hire_date, note or ""))
    con.commit(); return cur.lastrowid


def dashboard(con, start, end):
    """أرقام حقيقية حسب الفترة [start,end] تواريخ YYYY-MM-DD."""
    q = lambda sql, p=(): con.execute(sql, p).fetchone()[0] or 0
    return {
        "sales_today": q("SELECT SUM(total) FROM sales_invoices WHERE date BETWEEN ? AND ? AND status='posted'", (start, end)),
        "purchases": q("SELECT SUM(total) FROM purchase_invoices WHERE date BETWEEN ? AND ? AND status='posted'", (start, end)),
        "expenses": q("SELECT SUM(amount) FROM expenses WHERE date BETWEEN ? AND ?", (start, end)),
        "cogs": q("SELECT SUM(qty*cost) FROM sales_lines l JOIN sales_invoices i ON i.id=l.invoice_id WHERE i.date BETWEEN ? AND ? AND i.status='posted'", (start, end)),
        "cash": q("SELECT SUM(balance) FROM cashboxes"),
        "customers_debt": q("SELECT SUM(remaining) FROM sales_invoices WHERE status='posted'"),
        "suppliers_due": q("SELECT SUM(remaining) FROM purchase_invoices WHERE status='posted'"),
        "stock_value": q("SELECT SUM(qty*avg_cost) FROM products WHERE active=1"),
    }

def settlement(con, start, end):
    """تصفية مبسطة بلغة واضحة (لأي شخص، حتى بلا خلفية محاسبية): رأس المال، الربح،
    قيمة البضاعة، النقدية، ما لك وما عليك — صفحة واحدة قابلة للطباعة."""
    d = dashboard(con, start, end)
    q = lambda sql, p=(): con.execute(sql, p).fetchone()[0] or 0
    capital = q("""SELECT SUM(l.credit - l.debit) FROM journal_lines l
                   JOIN chart_of_accounts a ON a.id=l.account_id WHERE a.code='3000'""")
    banks = q("SELECT SUM(balance) FROM banks")
    gross = round(d["sales_today"] - d["cogs"], 3)
    net = round(gross - d["expenses"], 3)
    own_now = round(d["cash"] + banks + d["stock_value"] + d["customers_debt"], 3)
    return {
        "capital": capital,
        "sales": d["sales_today"], "cogs": d["cogs"], "gross_profit": gross,
        "expenses": d["expenses"], "net_profit": net,
        "stock_value": d["stock_value"], "cash": d["cash"], "banks": banks,
        "customers_debt": d["customers_debt"], "suppliers_due": d["suppliers_due"],
        "own_now": own_now, "after_debts": round(own_now - d["suppliers_due"], 3),
    }

def profit(con, start, end):
    d = dashboard(con, start, end)
    d["gross_profit"] = round(d["sales_today"] - d["cogs"], 3)
    d["net_profit"] = round(d["gross_profit"] - d["expenses"], 3)
    return d

def low_stock(con):
    return [dict(r) for r in con.execute("SELECT * FROM products WHERE active=1 AND qty<=reorder_level ORDER BY qty").fetchall()]

def add_expense(con, title, amount, category="تشغيلية", cashbox_id=1, user_id=None, note=""):
    """مصروف تشغيلي: قيد متوازن (مدين 5200 مصروفات تشغيلية / دائن 1000 الصندوق) + حركة صندوق خارجة."""
    if amount <= 0: raise ValueError("المبلغ يجب أن يكون أكبر من صفر")
    if not title: raise ValueError("عنوان المصروف مطلوب")
    cur = con.cursor()
    cur.execute("INSERT INTO expenses(title,amount,category,cashbox_id,user_id,note) VALUES(?,?,?,?,?,?)",
                (title, amount, category, cashbox_id, user_id, note))
    eid = cur.lastrowid
    post_journal(con, f"مصروف: {title}", [("5200", amount, 0), ("1000", 0, amount)],
                 ref_type="expense", ref_id=eid, user_id=user_id)
    _cashbox(con, cashbox_id, amount, "out", "expense", eid, user_id)
    audit(con, user_id, "create", "expenses", eid, title)
    con.commit(); return eid

def add_revenue(con, title, amount, category="أخرى", cashbox_id=1, user_id=None, note=""):
    """إيراد تشغيلي: قيد متوازن (مدين 1000 الصندوق / دائن 4100 إيرادات أخرى) + حركة صندوق واردة."""
    if amount <= 0: raise ValueError("المبلغ يجب أن يكون أكبر من صفر")
    if not title: raise ValueError("عنوان الإيراد مطلوب")
    cur = con.cursor()
    cur.execute("INSERT INTO revenues(title,amount,category,cashbox_id,user_id,note) VALUES(?,?,?,?,?,?)",
                (title, amount, category, cashbox_id, user_id, note))
    rid = cur.lastrowid
    post_journal(con, f"إيراد: {title}", [("1000", amount, 0), ("4100", 0, amount)],
                 ref_type="revenue", ref_id=rid, user_id=user_id)
    _cashbox(con, cashbox_id, amount, "in", "revenue", rid, user_id)
    audit(con, user_id, "create", "revenues", rid, title)
    con.commit(); return rid

def create_bank(con, name, kind="بنك"):
    """بنك أو شركة (مثل مصرف الجمهورية أو شركة معاملات) — وجهة للتحويل وللمقبوضات بالبطاقة."""
    cur = con.cursor()
    cur.execute("INSERT INTO banks(name,kind) VALUES(?,?)", (name.strip(), kind))
    con.commit()
    return cur.lastrowid

def list_banks(con):
    return [dict(r) for r in con.execute("SELECT * FROM banks ORDER BY id").fetchall()]

def _bank_move(con, bank_id, amount, direction, kind, ref_type, ref_id, user_id, note=""):
    row = con.execute("SELECT balance FROM banks WHERE id=?", (bank_id,)).fetchone()
    if not row:
        raise ValueError("البنك/الشركة غير موجود")
    new_bal = row["balance"] + (amount if direction == "in" else -amount)
    if new_bal < -0.005:
        raise ValueError("رصيد البنك/الشركة غير كافٍ")
    con.execute("UPDATE banks SET balance=? WHERE id=?", (round(new_bal, 3), bank_id))
    con.execute("""INSERT INTO bank_movements(bank_id,direction,kind,amount,ref_type,ref_id,note,user_id)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (bank_id, direction, kind, amount, ref_type, ref_id, note, user_id))

def transfer_to_bank(con, from_cashbox_id, bank_id, amount, user_id=None, note=""):
    """تحويل من صندوق إلى بنك/شركة (كما في نظام دلفي): نقد يخرج من الصندوق
    ويدخل رصيد البنك، بقيد محاسبي: مدين البنوك (1020) دائن الصندوق (1000)."""
    if amount <= 0:
        raise ValueError("المبلغ يجب أن يكون أكبر من صفر")
    if not con.execute("SELECT 1 FROM banks WHERE id=?", (bank_id,)).fetchone():
        raise ValueError("البنك/الشركة غير موجود")
    _cashbox(con, from_cashbox_id, amount, "out", "transfer_bank", None, user_id)
    _bank_move(con, bank_id, amount, "in", "transfer", None, None, user_id, note)
    post_journal(con, f"تحويل إلى بنك/شركة {note}",
                 [("1020", amount, 0), ("1000", 0, amount)],
                 ref_type="transfer_bank", ref_id=None, user_id=user_id)
    audit(con, user_id, "create", "bank_movements", None,
          f"تحويل {amount} من صندوق {from_cashbox_id} إلى بنك {bank_id}: {note}")
    con.commit()

def cashbox_summary(con, start, end):
    """ملخص الصندوق لفترة (مثل ملخص الفيديو): مقبوضات نقدية، مقبوضات بطاقة، صادر، والصافي."""
    cash_in = con.execute(
        "SELECT COALESCE(SUM(amount),0) t FROM cash_movements WHERE direction='in' AND date(date) BETWEEN ? AND ?",
        (start, end)).fetchone()["t"]
    cash_out = con.execute(
        "SELECT COALESCE(SUM(amount),0) t FROM cash_movements WHERE direction='out' AND date(date) BETWEEN ? AND ?",
        (start, end)).fetchone()["t"]
    card_in = con.execute(
        "SELECT COALESCE(SUM(amount),0) t FROM bank_movements WHERE direction='in' AND kind='card' AND date(date) BETWEEN ? AND ?",
        (start, end)).fetchone()["t"]
    return {"cash_in": cash_in, "card_in": card_in, "cash_out": cash_out,
            "net": round(cash_in + card_in - cash_out, 3)}

def transfer_cashbox(con, from_id, to_id, amount, user_id=None, note=""):
    """تحويل بين صندوقين: حركة خارجة من المصدر وواردة إلى الهدف (نفس الحساب 1000 فلا قيد محاسبي
    إضافي — التحويل لا يغيّر إجمالي النقدية). يُرفض إن تساوى الصندوقان أو نقص الرصيد."""
    if from_id == to_id: raise ValueError("صندوق المصدر والهدف متطابقان")
    if amount <= 0: raise ValueError("المبلغ يجب أن يكون أكبر من صفر")
    _cashbox(con, from_id, amount, "out", "transfer", None, user_id)
    _cashbox(con, to_id, amount, "in", "transfer", None, user_id)
    audit(con, user_id, "create", "cash_movements", None,
          f"تحويل {amount} من صندوق {from_id} إلى صندوق {to_id}: {note}")
    con.commit()

def open_shift(con, cashbox_id, user_id=None):
    """فتح وردية: النقد المتوقع عند الفتح = رصيد الصندوق الحالي (يُجمّد للمطابقة عند الإغلاق)."""
    cb = con.execute("SELECT balance FROM cashboxes WHERE id=?", (cashbox_id,)).fetchone()
    if not cb: raise ValueError("الصندوق غير موجود")
    cur = con.cursor()
    cur.execute("INSERT INTO shifts(cashbox_id,user_id,expected_cash,status) VALUES(?,?,?,'open')",
                (cashbox_id, user_id, round(cb["balance"], 3)))
    sid = cur.lastrowid
    audit(con, user_id, "open", "shifts", sid, f"صندوق {cashbox_id}")
    con.commit(); return sid

def close_shift(con, shift_id, actual_cash, user_id=None):
    """إغلاق وردية ومطابقة نقدية: المتوقع يُقاس من رصيد الصندوق لحظة الإغلاق
    (رصيد الفتح + كل حركات الوردية)، والفرق = الفعلي − المتوقع."""
    sh = con.execute("SELECT * FROM shifts WHERE id=?", (shift_id,)).fetchone()
    if not sh: raise ValueError("الوردية غير موجودة")
    if sh["status"] == "closed": raise ValueError("الوردية مغلقة مسبقاً")
    if actual_cash is None or actual_cash < 0: raise ValueError("النقد الفعلي غير صحيح")
    cb = con.execute("SELECT balance FROM cashboxes WHERE id=?", (sh["cashbox_id"],)).fetchone()
    expected = round(cb["balance"], 3) if cb else round(sh["expected_cash"] or 0, 3)
    diff = round(actual_cash - expected, 3)
    con.execute("UPDATE shifts SET closed_at=datetime('now'), expected_cash=?, actual_cash=?, diff=?, status='closed' WHERE id=?",
                (expected, round(actual_cash, 3), diff, shift_id))
    audit(con, user_id, "close", "shifts", shift_id, f"متوقع {expected} فعلي {actual_cash} فرق {diff}")
    con.commit(); return diff

def create_inventory_count(con, kind, product_ids, user_id=None):
    """إنشاء جرد بتاريخ قطع: الكمية الدفترية تُجمّد وقت الإنشاء ولا تُعدَّل الأرصدة إلا بعد الاعتماد."""
    number = next_number(con, "inventory_counts", "CNT")
    cur = con.cursor()
    cur.execute("INSERT INTO inventory_counts(number,kind,start_date,created_by) VALUES(?,?,date('now'),?)", (number, kind, user_id))
    cid = cur.lastrowid
    for pid in product_ids:
        p = con.execute("SELECT qty, avg_cost FROM products WHERE id=?", (pid,)).fetchone()
        cur.execute("INSERT INTO inventory_count_lines(count_id,product_id,book_qty,actual_qty,diff,diff_value) VALUES(?,?,?,?,?,?)",
                    (cid, pid, p["qty"], p["qty"], 0, 0))
    con.commit(); return cid, number

def approve_inventory_count(con, count_id, actuals, approver_id=None):
    """actuals: {product_id: actual_qty} — يراجع الفروقات ثم يعدّل الأرصدة ويقيّد الفرق."""
    lines = con.execute("SELECT * FROM inventory_count_lines WHERE count_id=?", (count_id,)).fetchall()
    for ln in lines:
        actual = actuals.get(ln["product_id"], ln["book_qty"])
        diff = round(actual - ln["book_qty"], 3)
        p = con.execute("SELECT avg_cost FROM products WHERE id=?", (ln["product_id"],)).fetchone()
        diff_value = round(diff * (p["avg_cost"] if p else 0), 3)
        con.execute("UPDATE inventory_count_lines SET actual_qty=?, diff=?, diff_value=? WHERE id=?", (actual, diff, diff_value, ln["id"]))
        if diff:
            con.execute("UPDATE products SET qty=? WHERE id=?", (actual, ln["product_id"]))
            con.execute("INSERT INTO stock_movements(product_id,qty_change,cost,ref_type,ref_id,user_id) VALUES(?,?,?,?,?,?)",
                        (ln["product_id"], diff, p["avg_cost"], "inventory_count", count_id, approver_id))
            if diff > 0:
                post_journal(con, f"تسوية جرد #{count_id} زيادة", [("1200", abs(diff_value), 0), ("4100", 0, abs(diff_value))], ref_type="count", ref_id=count_id, user_id=approver_id)
            else:
                post_journal(con, f"تسوية جرد #{count_id} عجز", [("5200", abs(diff_value), 0), ("1200", 0, abs(diff_value))], ref_type="count", ref_id=count_id, user_id=approver_id)
    con.execute("UPDATE inventory_counts SET status='approved', end_date=date('now'), approved_by=? WHERE id=?", (approver_id, count_id))
    audit(con, approver_id, "approve", "inventory_counts", count_id, "")
    con.commit()
