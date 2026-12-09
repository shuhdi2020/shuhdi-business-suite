# -*- coding: utf-8 -*-
"""قاعدة البيانات SQLite — المخطط الكامل + دليل حسابات افتراضي + أدوار.
لا توجد بيانات تجريبية للعمليات (لا أصناف ولا فواتير وهمية)؛ فقط
دليل حسابات وأدوار وعملة أساسية SDG (الجنيه السوداني، خانة عشرية 2).
حقول بطاقة العميل من مواصفة دلفي: المنطقة، المندوب، الباركود، نوع الزبون
(عام/خاص)، نوع البيع (قطاعي/جملة1/جملة2/تكلفة)، خصم مكتسب/مسموح به،
تصنيف مورد/زبون. إشارة رصيد أول المدة (دلفي): سالب = العميل مدين لنا
(نطالبه)، موجب = العميل دائن (يطالبنا).
"""
import sqlite3, json
from pathlib import Path
from .config import db_path, BASE_CURRENCY, CURRENCIES

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL, full_name TEXT, role TEXT NOT NULL DEFAULT 'cashier',
  must_change_password INTEGER DEFAULT 0, active INTEGER DEFAULT 1, created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS roles(name TEXT PRIMARY KEY, permissions TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, parent_id INTEGER);
CREATE TABLE IF NOT EXISTS warehouses(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, location TEXT);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, barcode TEXT UNIQUE,
  category_id INTEGER REFERENCES categories(id), unit TEXT DEFAULT 'قطعة', purchase_price REAL DEFAULT 0,
  sale_price REAL DEFAULT 0, avg_cost REAL DEFAULT 0, qty REAL DEFAULT 0, reorder_level REAL DEFAULT 0,
  warehouse_id INTEGER DEFAULT 1, active INTEGER DEFAULT 1, created_at TEXT DEFAULT (datetime('now')),
  pack_qty REAL DEFAULT 0, dozen_price REAL DEFAULT 0, pack_price REAL DEFAULT 0,
  wholesale_price REAL DEFAULT 0, company TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS product_flavors(id INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id INTEGER NOT NULL REFERENCES products(id), name TEXT NOT NULL, barcode TEXT UNIQUE,
  created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS stock_movements(id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER NOT NULL REFERENCES products(id),
  qty_change REAL NOT NULL, cost REAL DEFAULT 0, ref_type TEXT, ref_id INTEGER, note TEXT, created_at TEXT DEFAULT (datetime('now')), user_id INTEGER);
CREATE TABLE IF NOT EXISTS banks(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
  kind TEXT DEFAULT 'بنك', balance REAL DEFAULT 0, created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS bank_movements(id INTEGER PRIMARY KEY AUTOINCREMENT, bank_id INTEGER NOT NULL REFERENCES banks(id),
  date TEXT DEFAULT (date('now')), direction TEXT NOT NULL, kind TEXT, amount REAL NOT NULL,
  ref_type TEXT, ref_id INTEGER, note TEXT, user_id INTEGER, created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT, address TEXT,
  opening_balance REAL DEFAULT 0, region TEXT, sales_rep TEXT, barcode TEXT, landline TEXT, email TEXT,
  start_date TEXT, notes TEXT, customer_type TEXT DEFAULT 'عام', sale_type TEXT DEFAULT 'قطاعي',
  earned_discount REAL DEFAULT 0, allowed_discount REAL DEFAULT 0, is_supplier INTEGER DEFAULT 0,
  is_customer INTEGER DEFAULT 1, credit_limit REAL DEFAULT 0, created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS assets(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, code TEXT,
  category TEXT, purchase_date TEXT, purchase_value REAL DEFAULT 0, current_value REAL DEFAULT 0,
  location TEXT, note TEXT, created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT,
  job TEXT, salary REAL DEFAULT 0, hire_date TEXT, note TEXT, active INTEGER DEFAULT 1,
  created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT, address TEXT,
  opening_balance REAL DEFAULT 0, created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS sales_invoices(id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT UNIQUE, customer_id INTEGER,
  date TEXT DEFAULT (date('now')), subtotal REAL DEFAULT 0, discount REAL DEFAULT 0, total REAL DEFAULT 0,
  paid REAL DEFAULT 0, remaining REAL DEFAULT 0, payment_type TEXT DEFAULT 'cash', currency TEXT DEFAULT 'SDG',
  exchange_rate REAL DEFAULT 1, status TEXT DEFAULT 'posted', user_id INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS sales_lines(id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id INTEGER NOT NULL REFERENCES sales_invoices(id),
  product_id INTEGER, name TEXT, qty REAL, price REAL, cost REAL, discount REAL DEFAULT 0, total REAL);
CREATE TABLE IF NOT EXISTS purchase_invoices(id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT UNIQUE, supplier_id INTEGER,
  date TEXT DEFAULT (date('now')), subtotal REAL DEFAULT 0, discount REAL DEFAULT 0, expenses REAL DEFAULT 0, total REAL DEFAULT 0,
  paid REAL DEFAULT 0, remaining REAL DEFAULT 0, payment_type TEXT DEFAULT 'cash', currency TEXT DEFAULT 'SDG',
  exchange_rate REAL DEFAULT 1, status TEXT DEFAULT 'posted', user_id INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS purchase_lines(id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_id INTEGER NOT NULL REFERENCES purchase_invoices(id),
  product_id INTEGER, name TEXT, qty REAL, price REAL, total REAL);
CREATE TABLE IF NOT EXISTS returns(id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT UNIQUE, kind TEXT NOT NULL,
  ref_invoice_id INTEGER, product_id INTEGER, qty REAL, amount REAL, date TEXT DEFAULT (date('now')),
  reason TEXT, user_id INTEGER, status TEXT DEFAULT 'posted');
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY AUTOINCREMENT, party_type TEXT, party_id INTEGER,
  amount REAL, direction TEXT, method TEXT DEFAULT 'cash', cashbox_id INTEGER, date TEXT DEFAULT (date('now')),
  ref_type TEXT, ref_id INTEGER, note TEXT, user_id INTEGER);
CREATE TABLE IF NOT EXISTS cashboxes(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, opening_balance REAL DEFAULT 0,
  balance REAL DEFAULT 0, currency TEXT DEFAULT 'SDG');
CREATE TABLE IF NOT EXISTS cash_movements(id INTEGER PRIMARY KEY AUTOINCREMENT, cashbox_id INTEGER NOT NULL,
  amount REAL, direction TEXT, kind TEXT, ref_type TEXT, ref_id INTEGER, date TEXT DEFAULT (datetime('now')), note TEXT, user_id INTEGER);
CREATE TABLE IF NOT EXISTS vouchers(id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT UNIQUE, kind TEXT NOT NULL,
  amount REAL, party TEXT, cashbox_id INTEGER, date TEXT DEFAULT (date('now')), note TEXT, user_id INTEGER, status TEXT DEFAULT 'posted');
CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, amount REAL, category TEXT,
  cashbox_id INTEGER, date TEXT DEFAULT (date('now')), note TEXT, user_id INTEGER);
CREATE TABLE IF NOT EXISTS revenues(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, amount REAL, category TEXT,
  cashbox_id INTEGER, date TEXT DEFAULT (date('now')), note TEXT, user_id INTEGER);
CREATE TABLE IF NOT EXISTS currencies(code TEXT PRIMARY KEY, name TEXT, is_base INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS exchange_rates(id INTEGER PRIMARY KEY AUTOINCREMENT, currency TEXT NOT NULL,
  rate REAL NOT NULL, date TEXT DEFAULT (date('now')));
CREATE TABLE IF NOT EXISTS inventory_counts(id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT UNIQUE,
  kind TEXT NOT NULL, start_date TEXT, end_date TEXT, status TEXT DEFAULT 'draft',
  created_by INTEGER, approved_by INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS inventory_count_lines(id INTEGER PRIMARY KEY AUTOINCREMENT, count_id INTEGER NOT NULL REFERENCES inventory_counts(id),
  product_id INTEGER, book_qty REAL, actual_qty REAL, diff REAL, diff_value REAL, reason TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS chart_of_accounts(id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL, type TEXT NOT NULL, parent_id INTEGER, balance REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS journal_entries(id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT UNIQUE,
  date TEXT DEFAULT (date('now')), description TEXT, ref_type TEXT, ref_id INTEGER, status TEXT DEFAULT 'posted', user_id INTEGER);
CREATE TABLE IF NOT EXISTS journal_lines(id INTEGER PRIMARY KEY AUTOINCREMENT, entry_id INTEGER NOT NULL REFERENCES journal_entries(id),
  account_id INTEGER NOT NULL, debit REAL DEFAULT 0, credit REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, action TEXT,
  entity TEXT, entity_id INTEGER, details TEXT, created_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS shifts(id INTEGER PRIMARY KEY AUTOINCREMENT, cashbox_id INTEGER, user_id INTEGER,
  opened_at TEXT DEFAULT (datetime('now')), closed_at TEXT, expected_cash REAL, actual_cash REAL, diff REAL, status TEXT DEFAULT 'open');
"""

DEFAULT_ACCOUNTS = [
    ("1000","الصندوق","asset"),("1010","الخزينة الرئيسية","asset"),("1020","البنوك والشركات","asset"),("1100","العملاء","asset"),
    ("1200","المخزون","asset"),("1300","المصروفات المدفوعة مقدماً","asset"),
    ("2000","الموردون","liability"),("2100","مستحقات أخرى","liability"),
    ("3000","رأس المال","equity"),("3100","أرباح محتجزة","equity"),
    ("4000","المبيعات","revenue"),("4100","إيرادات أخرى","revenue"),
    ("5000","تكلفة البضاعة المباعة","expense"),("5100","المشتريات","expense"),
    ("5200","مصروفات تشغيلية","expense"),("5300","مصروفات إدارية","expense"),
    ("5400","فروقات عملة","expense"),
]
DEFAULT_ROLES = {
 "admin": ["*"],
 "accountant": ["sales.view","sales.add","purchases.*","accounting.*","reports.*","cash.*","parties.*","inventory.view"],
 "cashier": ["sales.*","cash.view","parties.view","inventory.view"],
 "storekeeper": ["inventory.*","purchases.view","counts.*","reports.inventory"],
 "custom": ["sales.view"],
}

def connect(path=None):
    p = Path(path) if path else db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p)); con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON"); return con

CUSTOMER_COLUMNS = {
    "region": "TEXT", "sales_rep": "TEXT", "barcode": "TEXT", "landline": "TEXT",
    "email": "TEXT", "start_date": "TEXT", "notes": "TEXT",
    "customer_type": "TEXT DEFAULT 'عام'", "sale_type": "TEXT DEFAULT 'قطاعي'",
    "earned_discount": "REAL DEFAULT 0", "allowed_discount": "REAL DEFAULT 0",
    "is_supplier": "INTEGER DEFAULT 0", "is_customer": "INTEGER DEFAULT 1",
    "credit_limit": "REAL DEFAULT 0",
}

PRODUCT_COLUMNS = {
    "pack_qty": "REAL DEFAULT 0", "dozen_price": "REAL DEFAULT 0",
    "pack_price": "REAL DEFAULT 0", "wholesale_price": "REAL DEFAULT 0",
    "company": "TEXT DEFAULT ''",
}

def _migrate(con):
    """إضافة أعمدة بطاقة العميل (دلفي) إن كانت قاعدة البيانات قديمة،
    وإضافة العملات القياسية الناقصة إلى جدول العملات (دون تغيير العملة
    الأساسية المخزنة في قاعدة بيانات قائمة — مبالغها مسجلة بتلك العملة).
    وأعمدة بطاقة الصنف (أسعار الدستة/العبوة/الجملة + الشركة + عدد العبوة)
    وجدول النكهات، لقواعد البيانات القائمة."""
    have = {r[1] for r in con.execute("PRAGMA table_info(customers)").fetchall()}
    for col, ddl in CUSTOMER_COLUMNS.items():
        if col not in have:
            con.execute(f"ALTER TABLE customers ADD COLUMN {col} {ddl}")
    have_p = {r[1] for r in con.execute("PRAGMA table_info(products)").fetchall()}
    for col, ddl in PRODUCT_COLUMNS.items():
        if col not in have_p:
            con.execute(f"ALTER TABLE products ADD COLUMN {col} {ddl}")
    con.execute("""CREATE TABLE IF NOT EXISTS product_flavors(id INTEGER PRIMARY KEY AUTOINCREMENT,
      product_id INTEGER NOT NULL REFERENCES products(id), name TEXT NOT NULL, barcode TEXT UNIQUE,
      created_at TEXT DEFAULT (datetime('now')))""")
    for code, (name, _dec) in CURRENCIES.items():
        con.execute("INSERT OR IGNORE INTO currencies(code,name,is_base) VALUES(?,?,0)",
                    (code, name))
    # تأكيد وجود عملة أساسية واحدة: إن لم توجد، تُجعل عملة الإعدادات
    # المخزنة (أو الافتراضية SDG) أساسية.
    if not con.execute("SELECT 1 FROM currencies WHERE is_base=1 LIMIT 1").fetchone():
        base = get_setting(con, "base_currency", BASE_CURRENCY) or BASE_CURRENCY
        con.execute("UPDATE currencies SET is_base=1 WHERE code=?", (base,))
    for tbl, ddl in (("assets", """(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, code TEXT,
  category TEXT, purchase_date TEXT, purchase_value REAL DEFAULT 0, current_value REAL DEFAULT 0,
  location TEXT, note TEXT, created_at TEXT DEFAULT (datetime('now')))"""),
                     ("employees", """(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT,
  job TEXT, salary REAL DEFAULT 0, hire_date TEXT, note TEXT, active INTEGER DEFAULT 1,
  created_at TEXT DEFAULT (datetime('now')))""")):
        con.execute(f"CREATE TABLE IF NOT EXISTS {tbl} {ddl}")

def init_db(path=None):
    con = connect(path); cur = con.cursor(); cur.executescript(SCHEMA); _migrate(con)
    for code, name, typ in DEFAULT_ACCOUNTS:
        cur.execute("INSERT OR IGNORE INTO chart_of_accounts(code,name,type) VALUES(?,?,?)", (code, name, typ))
    for name, perms in DEFAULT_ROLES.items():
        cur.execute("INSERT OR IGNORE INTO roles(name,permissions) VALUES(?,?)", (name, json.dumps(perms, ensure_ascii=False)))
    cur.execute("INSERT OR IGNORE INTO currencies(code,name,is_base) VALUES('SDG','الجنيه السوداني',1)")
    cur.execute("INSERT OR IGNORE INTO currencies(code,name,is_base) VALUES('LYD','الدينار الليبي',0)")
    cur.execute("INSERT OR IGNORE INTO currencies(code,name,is_base) VALUES('USD','الدولار الأمريكي',0)")
    cur.execute("INSERT OR IGNORE INTO currencies(code,name,is_base) VALUES('SAR','الريال السعودي',0)")
    cur.execute("INSERT OR IGNORE INTO currencies(code,name,is_base) VALUES('AED','الدرهم الإماراتي',0)")
    cur.execute("INSERT OR IGNORE INTO currencies(code,name,is_base) VALUES('EGP','الجنيه المصري',0)")
    cur.execute("INSERT OR IGNORE INTO currencies(code,name,is_base) VALUES('EUR','اليورو',0)")
    cur.execute("INSERT OR IGNORE INTO warehouses(name) VALUES('المخزن الرئيسي')")
    cur.execute("INSERT OR IGNORE INTO cashboxes(name,opening_balance,balance) VALUES('الصندوق الرئيسي',0,0)")
    defaults = {"store_name":"","base_currency":BASE_CURRENCY,"setup_done":"0",
                "thermal_printer":"","a4_printer":"","receipt_footer":"شكراً لتعاملكم معنا"}
    for k, v in defaults.items():
        cur.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
    con.commit(); return con

def get_setting(con, key, default=""):
    r = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else default

def set_setting(con, key, value):
    con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
    con.commit()

def account_id(con, code):
    r = con.execute("SELECT id FROM chart_of_accounts WHERE code=?", (code,)).fetchone()
    return r["id"] if r else None
