# -*- coding: utf-8 -*-
"""إدارة المستخدمين والأدوار — إضافة/تعديل/تعطيل مستخدم، تغيير كلمة المرور،
إنشاء الأدوار المخصصة وإعادة تسميتها وحذفها، تعديل صلاحيات الأدوار،
وسجل عمليات (audit_log) للعرض فقط.

ملاحظة: عمليات المستخدمين والأدوار SQL مباشر على جدولي users/roles فقط،
وهي خارج نطاق الحظر (المخزون/الصندوق/القيود) الذي يبقى عبر services حصراً.
"""
import json

try:
    from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                                   QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
                                   QDialog, QDialogButtonBox, QFormLayout,
                                   QCheckBox, QListWidget, QListWidgetItem)
    from PySide6.QtCore import Qt
    QT_AVAILABLE = True
except ImportError:
    QT_AVAILABLE = False

    class _QtMissing:
        def __init__(self, *a, **k):
            raise RuntimeError("هذه الشاشة تتطلب PySide6 وهي غير مثبتة في هذه البيئة")
    QWidget = _QtMissing
    QDialog = _QtMissing

try:
    from .theme import (has_perm, section_label, fit_table, input_text, msg_error,
                          msg_info, msg_warn, msg_confirm, pick_item, arabic_button_box)
except ImportError:
    def has_perm(user, perm):
        if not user:
            return False
        if user.get("role") == "admin":
            return True
        perms = user.get("permissions") or []
        if "*" in perms or perm in perms:
            return True
        return any(p.endswith(".*") and perm.startswith(p[:-2]) for p in perms)

    def section_label(text):
        from PySide6.QtWidgets import QLabel
        return QLabel(text)

    def fit_table(table, stretch_col=None):
        pass

try:
    from ..config import COLORS, role_name, perm_name, action_name, entity_name
    from ..database import init_db
    from ..services import hash_pw, create_user
except ImportError:
    from app.config import COLORS, role_name, perm_name, action_name, entity_name
    from app.database import init_db
    from app.services import hash_pw, create_user

KNOWN_PERMISSIONS = [
    "sales.view", "sales.add", "sales.*", "purchases.view", "purchases.*",
    "accounting.*", "reports.*", "reports.sales", "reports.inventory",
    "reports.parties", "reports.accounting", "reports.cash",
    "cash.view", "cash.*", "cash.voucher", "cash.expense", "cash.revenue",
    "cash.transfer", "cash.shift", "cash.manage",
    "parties.view", "parties.*", "inventory.view", "inventory.*",
    "counts.*", "counts.create", "counts.approve",
    "users.manage", "settings.manage",
]

# الأدوار الأساسية الخمسة: لا يمكن حذفها أو إعادة تسميتها أبداً.
# الأدوار المخصصة التي ينشئها المدير فقط هي القابلة للحذف وإعادة التسمية.
BUILTIN_ROLES = {"admin", "accountant", "cashier", "storekeeper", "custom"}


class _UserDialog(QDialog):
    """حوار إضافة/تعديل مستخدم."""

    def __init__(self, con, user_row=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("تعديل مستخدم" if user_row else "إضافة مستخدم")
        self._is_new = user_row is None
        form = QFormLayout(self)
        self.username = QLineEdit(user_row["username"] if user_row else "")
        # اسم المستخدم قابل للتغيير من داخل البرنامج أيضاً — إضافةً وتعديلاً
        form.addRow("اسم المستخدم:", self.username)
        self.full_name = QLineEdit(user_row["full_name"] or "" if user_row else "")
        form.addRow("الاسم الكامل:", self.full_name)
        self.role = QComboBox()
        for row in con.execute("SELECT name FROM roles ORDER BY name"):
            self.role.addItem(role_name(row["name"]), row["name"])
        if user_row:
            idx = self.role.findData(user_row["role"])
            if idx >= 0:
                self.role.setCurrentIndex(idx)
        form.addRow("الدور:", self.role)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("اتركها فارغة للإبقاء على الحالية" if user_row else "كلمة المرور")
        form.addRow("كلمة المرور:", self.password)
        self.must_change = QCheckBox("إلزامه بتغيير كلمة المرور عند أول دخول")
        if user_row:
            self.must_change.setChecked(bool(user_row["must_change_password"]))
        form.addRow(self.must_change)
        self.active = QCheckBox("الحساب مفعّل")
        self.active.setChecked(bool(user_row["active"]) if user_row else True)
        form.addRow(self.active)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        arabic_button_box(buttons)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addWidget(buttons)


class _RoleDialog(QDialog):
    """حوار تعديل صلاحيات دور (ما عدا admin الذي يملك كل شيء)."""

    def __init__(self, con, role_key, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"صلاحيات الدور: {role_name(role_key)}")
        self.role_name = role_key
        layout = QVBoxLayout(self)
        row = con.execute("SELECT permissions FROM roles WHERE name=?", (role_key,)).fetchone()
        current = json.loads(row["permissions"]) if row else []
        self.list = QListWidget()
        for perm in KNOWN_PERMISSIONS:
            item = QListWidgetItem(perm_name(perm))
            item.setData(Qt.UserRole, perm)
            item.setCheckState(Qt.Checked if perm in current or "*" in current else Qt.Unchecked)
            self.list.addItem(item)
        layout.addWidget(QLabel("حدّد الصلاحيات الممنوحة لهذا الدور:"))
        layout.addWidget(self.list)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        arabic_button_box(buttons)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_permissions(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked]


class _NewRoleDialog(QDialog):
    """حوار إنشاء دور جديد: الاسم + قائمة الصلاحيات."""

    def __init__(self, con, parent=None):
        super().__init__(parent)
        self.setWindowTitle("إضافة دور جديد")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("اسم الدور (مثال: مشرف مبيعات)")
        form.addRow("اسم الدور:", self.name)
        layout.addLayout(form)
        self.list = QListWidget()
        for perm in KNOWN_PERMISSIONS:
            item = QListWidgetItem(perm_name(perm))
            item.setData(Qt.UserRole, perm)
            item.setCheckState(Qt.Unchecked)
            self.list.addItem(item)
        layout.addWidget(QLabel("حدّد الصلاحيات الممنوحة لهذا الدور:"))
        layout.addWidget(self.list)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        arabic_button_box(buttons)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_permissions(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked]


class UsersWidget(QWidget):
    """شاشة إدارة المستخدمين والأدوار وسجل العمليات."""

    def __init__(self, con=None, user=None, parent=None):
        if not QT_AVAILABLE:
            raise RuntimeError("إدارة المستخدمين تتطلب PySide6")
        super().__init__(parent)
        self.con = con or init_db()
        self.user = user
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)
        title = QLabel("إدارة المستخدمين والأدوار")
        title.setStyleSheet(f"font-size:18px;font-weight:bold;color:{COLORS['navy']};")
        layout.addWidget(title)

        # صفان من الأزرار (4 + 4) حتى لا تتزاحم في صف واحد
        btn_defs = [
            ("add_btn", "إضافة مستخدم", self._on_add),
            ("edit_btn", "تعديل المستخدم المحدد", self._on_edit),
            ("toggle_btn", "تعطيل / تفعيل", self._on_toggle),
            ("pw_btn", "تغيير كلمة المرور", self._on_change_password),
            ("role_btn", "تعديل صلاحيات دور", self._on_edit_role),
            ("add_role_btn", "إضافة دور", self._on_add_role),
            ("rename_role_btn", "إعادة تسمية دور", self._on_rename_role),
            ("del_role_btn", "حذف دور", self._on_delete_role),
        ]
        for start in (0, 4):
            bar = QHBoxLayout()
            for attr, label, slot in btn_defs[start:start + 4]:
                b = QPushButton(label)
                b.clicked.connect(slot)
                setattr(self, attr, b)
                bar.addWidget(b)
            bar.addStretch()
            layout.addLayout(bar)

        self.users_table = QTableWidget()
        self.users_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.users_table.setColumnCount(5)
        self.users_table.setHorizontalHeaderLabels(
            ["اسم المستخدم", "الاسم الكامل", "الدور", "الحالة", "تاريخ الإنشاء"])
        layout.addWidget(self.users_table)

        layout.addWidget(section_label("سجل العمليات (للعرض فقط — أحدث 500 عملية):"))
        filter_bar = QHBoxLayout()
        self.audit_filter = QLineEdit()
        self.audit_filter.setPlaceholderText("تصفية سجل العمليات…")
        self.audit_filter.textChanged.connect(self._load_audit)
        filter_bar.addWidget(self.audit_filter)
        layout.addLayout(filter_bar)
        self.audit_table = QTableWidget()
        self.audit_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.audit_table.setColumnCount(6)
        self.audit_table.setHorizontalHeaderLabels(
            ["التاريخ", "المستخدم", "الإجراء", "الكيان", "رقم الكيان", "التفاصيل"])
        layout.addWidget(self.audit_table)

    def set_user(self, user):
        self.user = dict(user) if user else None
        if self.user:
            row = self.con.execute(
                "SELECT permissions FROM roles WHERE name=?", (self.user.get("role"),)).fetchone()
            if row:
                self.user["permissions"] = json.loads(row["permissions"])
        self.refresh()

    def _uid(self):
        return self.user.get("id") if self.user else None

    def _need_perm(self):
        if self.user and not has_perm(self.user, "users.manage"):
            msg_warn(self, "صلاحية", "إدارة المستخدمين مقصورة على المدير.")
            return False
        return True

    def refresh(self):
        rows = self.con.execute("SELECT * FROM users ORDER BY id").fetchall()
        self.users_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, v in enumerate([r["username"], r["full_name"] or "", role_name(r["role"]),
                                   "مفعّل" if r["active"] else "معطّل", r["created_at"] or ""]):
                self.users_table.setItem(i, j, QTableWidgetItem(str(v)))
        fit_table(self.users_table, 1)
        self._load_audit()

    def _load_audit(self, _text=None):
        filt = (self.audit_filter.text() or "").strip() if hasattr(self, "audit_filter") else ""
        rows = self.con.execute(
            """SELECT a.created_at, COALESCE(u.username,''), a.action, a.entity, a.entity_id, a.details
               FROM audit_log a LEFT JOIN users u ON u.id=a.user_id
               ORDER BY a.id DESC LIMIT 500""").fetchall()
        if filt:
            rows = [r for r in rows if filt in " ".join(str(c or "") for c in r)]
        self.audit_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, v in enumerate([r[0], r[1], action_name(r[2]), entity_name(r[3]),
                                   r[4] if r[4] is not None else "", r[5] or ""]):
                self.audit_table.setItem(i, j, QTableWidgetItem(str(v)))
        fit_table(self.audit_table, 5)

    def _selected_user_row(self):
        items = self.users_table.selectedItems()
        if not items:
            msg_info(self, "مستخدم", "اختر مستخدماً من القائمة أولاً.")
            return None
        row = self.con.execute("SELECT * FROM users WHERE username=?", (items[0].text(),)).fetchone()
        return row

    def _on_add(self):
        if not self._need_perm():
            return
        dlg = _UserDialog(self.con, None, self)
        if dlg.exec() != QDialog.Accepted:
            return
        username = dlg.username.text().strip()
        password = dlg.password.text()
        if not username or not password:
            msg_warn(self, "بيانات ناقصة", "اسم المستخدم وكلمة المرور مطلوبان.")
            return
        if len(password) < 4:
            msg_warn(self, "كلمة المرور", "كلمة المرور قصيرة جداً (4 أحرف على الأقل).")
            return
        try:
            create_user(self.con, username, password, dlg.full_name.text().strip(),
                        dlg.role.currentData(), 1 if dlg.must_change.isChecked() else 0)
            self.con.commit()
            if not dlg.active.isChecked():
                self.con.execute("UPDATE users SET active=0 WHERE username=?", (username,))
                self.con.commit()
        except Exception as exc:  # noqa: BLE001
            msg_error(self, "خطأ", f"تعذّر إنشاء المستخدم: {exc}")
            return
        msg_info(self, "مستخدم", f"تم إنشاء المستخدم {username}.")
        self.refresh()

    def _on_edit(self):
        if not self._need_perm():
            return
        row = self._selected_user_row()
        if not row:
            return
        dlg = _UserDialog(self.con, row, self)
        if dlg.exec() != QDialog.Accepted:
            return
        new_username = dlg.username.text().strip()
        if not new_username:
            msg_warn(self, "بيانات ناقصة", "اسم المستخدم مطلوب.")
            return
        clash = self.con.execute(
            "SELECT id FROM users WHERE username=? AND id<>?", (new_username, row["id"])).fetchone()
        if clash:
            msg_warn(self, "اسم المستخدم", f"اسم المستخدم {new_username} مستخدم بالفعل — اختر اسماً آخر.")
            return
        try:
            self.con.execute(
                "UPDATE users SET username=?, full_name=?, role=?, must_change_password=?, active=? WHERE id=?",
                (new_username, dlg.full_name.text().strip(), dlg.role.currentData(),
                 1 if dlg.must_change.isChecked() else 0,
                 1 if dlg.active.isChecked() else 0, row["id"]))
            if dlg.password.text():
                if len(dlg.password.text()) < 4:
                    raise ValueError("كلمة المرور قصيرة جداً (4 أحرف على الأقل).")
                self.con.execute("UPDATE users SET password_hash=? WHERE id=?",
                                 (hash_pw(dlg.password.text()), row["id"]))
            self.con.commit()
        except Exception as exc:  # noqa: BLE001
            self.con.rollback()
            msg_error(self, "خطأ", f"تعذّر تعديل المستخدم: {exc}")
            return
        # إن غيّر المستخدم الحالي اسمه، يسري من تسجيل الدخول التالي
        if self.user and row["id"] == self.user.get("id"):
            self.user["username"] = new_username
        msg_info(self, "مستخدم", "تم حفظ التعديلات.")
        self.refresh()

    def _on_toggle(self):
        if not self._need_perm():
            return
        row = self._selected_user_row()
        if not row:
            return
        if self.user and row["id"] == self.user.get("id"):
            msg_warn(self, "تعطيل", "لا يمكنك تعطيل حسابك الحالي.")
            return
        new_state = 0 if row["active"] else 1
        self.con.execute("UPDATE users SET active=? WHERE id=?", (new_state, row["id"]))
        self.con.commit()
        msg_info(self, "مستخدم",
                                f"تم {'تفعيل' if new_state else 'تعطيل'} المستخدم {row['username']}.")
        self.refresh()

    def _on_change_password(self):
        if not self._need_perm():
            return
        row = self._selected_user_row()
        if not row:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"تغيير كلمة مرور {row['username']}")
        form = QFormLayout(dlg)
        pw1 = QLineEdit(); pw1.setEchoMode(QLineEdit.Password)
        pw2 = QLineEdit(); pw2.setEchoMode(QLineEdit.Password)
        form.addRow("كلمة المرور الجديدة:", pw1)
        form.addRow("تأكيد كلمة المرور:", pw2)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        arabic_button_box(buttons)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addWidget(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        if pw1.text() != pw2.text():
            msg_warn(self, "كلمة المرور", "كلمتا المرور غير متطابقتين.")
            return
        if len(pw1.text()) < 4:
            msg_warn(self, "كلمة المرور", "كلمة المرور قصيرة جداً (4 أحرف على الأقل).")
            return
        self.con.execute("UPDATE users SET password_hash=?, must_change_password=0 WHERE id=?",
                         (hash_pw(pw1.text()), row["id"]))
        self.con.commit()
        msg_info(self, "كلمة المرور", "تم تغيير كلمة المرور.")
        self.refresh()

    def _on_edit_role(self):
        if not self._need_perm():
            return
        roles = [r["name"] for r in self.con.execute("SELECT name FROM roles ORDER BY name")]
        role, ok = pick_item(self, "تعديل صلاحيات دور", "اختر الدور:",
                             [(role_name(r), r) for r in roles])
        if not ok or not role:
            return
        if role == "admin":
            msg_info(self, "الدور", "دور المدير يملك كل الصلاحيات ولا تُعدَّل.")
            return
        dlg = _RoleDialog(self.con, role, self)
        if dlg.exec() != QDialog.Accepted:
            return
        self.con.execute("UPDATE roles SET permissions=? WHERE name=?",
                         (json.dumps(dlg.selected_permissions(), ensure_ascii=False), role))
        self.con.commit()
        msg_info(self, "الدور", f"تم حفظ صلاحيات الدور {role_name(role)}.")
        self.refresh()

    def _pick_role(self, title, label):
        """اختيار دور من القائمة، أو None إن ألغى المستخدم."""
        roles = [r["name"] for r in self.con.execute("SELECT name FROM roles ORDER BY name")]
        role, ok = pick_item(self, title, label, [(role_name(r), r) for r in roles])
        if not ok or not role:
            return None
        return role

    def _on_add_role(self):
        if not self._need_perm():
            return
        dlg = _NewRoleDialog(self.con, self)
        if dlg.exec() != QDialog.Accepted:
            return
        name = dlg.name.text().strip()
        if not name:
            msg_warn(self, "بيانات ناقصة", "اسم الدور مطلوب.")
            return
        exists = self.con.execute("SELECT name FROM roles WHERE name=?", (name,)).fetchone()
        if exists:
            msg_warn(self, "الدور", f"الدور {name} موجود بالفعل — اختر اسماً آخر.")
            return
        self.con.execute("INSERT INTO roles(name, permissions) VALUES(?, ?)",
                         (name, json.dumps(dlg.selected_permissions(), ensure_ascii=False)))
        self.con.commit()
        msg_info(self, "الدور", f"تم إنشاء الدور {name}.")
        self.refresh()

    def _on_rename_role(self):
        if not self._need_perm():
            return
        role = self._pick_role("إعادة تسمية دور", "اختر الدور:")
        if not role:
            return
        if role in BUILTIN_ROLES:
            msg_warn(self, "الدور", f"الدور {role_name(role)} من الأدوار الأساسية ولا يمكن إعادة تسميته.")
            return
        new_name, ok = input_text(self, "إعادة تسمية دور", f"الاسم الجديد للدور {role_name(role)}:")
        if not ok:
            return
        new_name = (new_name or "").strip()
        if not new_name:
            msg_warn(self, "بيانات ناقصة", "اسم الدور مطلوب.")
            return
        if new_name == role:
            return
        clash = self.con.execute("SELECT name FROM roles WHERE name=?", (new_name,)).fetchone()
        if clash:
            msg_warn(self, "الدور", f"الدور {new_name} موجود بالفعل — اختر اسماً آخر.")
            return
        try:
            self.con.execute("UPDATE roles SET name=? WHERE name=?", (new_name, role))
            self.con.execute("UPDATE users SET role=? WHERE role=?", (new_name, role))
            self.con.commit()
        except Exception as exc:  # noqa: BLE001
            self.con.rollback()
            msg_error(self, "خطأ", f"تعذّر إعادة تسمية الدور: {exc}")
            return
        if self.user and self.user.get("role") == role:
            self.user["role"] = new_name
            self.set_user(self.user)
        msg_info(
            self, "الدور", f"تمت إعادة تسمية الدور {role_name(role)} إلى {new_name}، ويسري فوراً على مستخدميه.")
        self.refresh()

    def _on_delete_role(self):
        if not self._need_perm():
            return
        role = self._pick_role("حذف دور", "اختر الدور:")
        if not role:
            return
        if role in BUILTIN_ROLES:
            msg_warn(self, "الدور", f"الدور {role_name(role)} من الأدوار الأساسية ولا يمكن حذفه.")
            return
        assigned = self.con.execute(
            "SELECT COUNT(*) FROM users WHERE role=?", (role,)).fetchone()[0]
        if assigned:
            msg_warn(
                self, "الدور",
                f"لا يمكن حذف الدور {role_name(role)} — ما زال {assigned} مستخدم مسند إليه. "
                "انقل هؤلاء المستخدمين إلى دور آخر أولاً ثم أعد المحاولة.")
            return
        if not msg_confirm(self, "تأكيد الحذف", f"هل تريد حذف الدور {role_name(role)}؟"):
            return
        self.con.execute("DELETE FROM roles WHERE name=?", (role,))
        self.con.commit()
        msg_info(self, "الدور", f"تم حذف الدور {role_name(role)}.")
        self.refresh()
