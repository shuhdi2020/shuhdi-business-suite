# -*- coding: utf-8 -*-
"""القيد المزدوج: كل قيد يجب أن يتوازن (مدين = دائن) وإلا يُرفض.
منع حذف القيود المرحّلة — التصحيح فقط بقيد عكسي موثّق في audit_log.
"""
from ..database import account_id

def post_journal(con, description, lines, ref_type=None, ref_id=None, user_id=None):
    """lines: [(account_code, debit, credit), ...] — يرفع ValueError إن لم يتوازن."""
    total_d = round(sum(float(d) for _, d, _ in lines), 3)
    total_c = round(sum(float(c) for _, _, c in lines), 3)
    if abs(total_d - total_c) > 0.005 or total_d <= 0:
        raise ValueError(f"القيد غير متوازن: مدين {total_d} ≠ دائن {total_c}")
    cur = con.cursor()
    n = con.execute("SELECT COUNT(*) c FROM journal_entries").fetchone()["c"] + 1
    number = f"{n:06d}"  # أرقام صافية بلا بادئة لاتينية
    cur.execute("INSERT INTO journal_entries(number,date,description,ref_type,ref_id,user_id) VALUES(?,date('now'),?,?,?,?)",
                (number, description, ref_type, ref_id, user_id))
    eid = cur.lastrowid
    for code, d, c in lines:
        aid = account_id(con, code)
        if aid is None: raise ValueError(f"حساب غير موجود: {code}")
        cur.execute("INSERT INTO journal_lines(entry_id,account_id,debit,credit) VALUES(?,?,?,?)", (eid, aid, d, c))
    return eid, number

def reverse_journal(con, entry_id, user_id=None, reason=""):
    """إلغاء محاسبي بقيد عكسي — لا حذف."""
    src = con.execute("SELECT * FROM journal_entries WHERE id=?", (entry_id,)).fetchone()
    if not src: raise ValueError("القيد غير موجود")
    if src["status"] == "reversed": raise ValueError("القيد ملغى مسبقاً")
    lines = con.execute("SELECT a.code, l.debit, l.credit FROM journal_lines l JOIN chart_of_accounts a ON a.id=l.account_id WHERE l.entry_id=?", (entry_id,)).fetchall()
    rev = [(r["code"], r["credit"], r["debit"]) for r in lines]  # عكس المدين/الدائن
    eid, num = post_journal(con, f"قيد عكسي للقيد {src['number']}: {reason}", rev, ref_type="reversal", ref_id=entry_id, user_id=user_id)
    con.execute("UPDATE journal_entries SET status='reversed' WHERE id=?", (entry_id,))
    con.execute("INSERT INTO audit_log(user_id,action,entity,entity_id,details) VALUES(?,?,?,?,?)",
                (user_id, "reverse_journal", "journal_entries", entry_id, f"عكسه القيد {num}: {reason}"))
    return eid

def trial_balance(con):
    """ميزان المراجعة: مجموع المدين والدائن لكل حساب، ويجب أن يتوازنا إجمالاً."""
    rows = con.execute("""
        SELECT a.code, a.name, a.type,
               COALESCE(SUM(l.debit),0) AS debit, COALESCE(SUM(l.credit),0) AS credit
        FROM chart_of_accounts a LEFT JOIN journal_lines l ON l.account_id=a.id
        GROUP BY a.id ORDER BY a.code""").fetchall()
    td = round(sum(r["debit"] for r in rows), 3); tc = round(sum(r["credit"] for r in rows), 3)
    return [dict(r) for r in rows], td, tc
