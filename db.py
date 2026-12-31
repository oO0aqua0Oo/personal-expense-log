"""Database module.  Owner: Aqil Lutfi

All reading and writing of the database goes through these functions,
so the other modules never write SQL themselves.

Tables:
  users     - one row per account (login details + profile)
  expenses  - one row per expense; user_id says which user it belongs to
  income    - one row per income (allowance, salary...); also has user_id
  bills       - one row per split bill; owner_id is the user who paid
  bill_shares - one row per person in a bill (identified by phone number), with paid/unpaid status
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from constants import DATABASE_FILE


def get_connection(db_file=DATABASE_FILE):
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row  # lets us use row["amount"] instead of row[2]
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def open_db(db_file=DATABASE_FILE):
    """Open a connection, save changes when done, and ALWAYS close it.

    (On Windows an open connection locks the database file, so closing matters.)
    """
    conn = get_connection(db_file)
    try:
        with conn:  # commits on success, rolls back on error
            yield conn
    finally:
        conn.close()


def init_db(db_file=DATABASE_FILE):
    """Create the tables if they do not exist yet."""
    with open_db(db_file) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id                   INTEGER PRIMARY KEY AUTOINCREMENT,
                username             TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash        TEXT NOT NULL,
                security_question    TEXT NOT NULL,
                security_answer_hash TEXT NOT NULL,
                full_name            TEXT DEFAULT '',
                student_id           TEXT DEFAULT '',
                phone                TEXT DEFAULT '',
                email                TEXT DEFAULT '',
                bank_name            TEXT DEFAULT '',
                bank_account         TEXT DEFAULT '',
                qr_filename          TEXT DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id        INTEGER REFERENCES users(id),
                date           TEXT NOT NULL,
                amount         REAL NOT NULL,
                category       TEXT NOT NULL,
                note           TEXT DEFAULT '',
                payment_method TEXT DEFAULT '',
                merchant       TEXT DEFAULT '',
                recurring      TEXT DEFAULT 'No',
                created_at     TEXT DEFAULT '',
                receipt_filename TEXT DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS income (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id  INTEGER NOT NULL REFERENCES users(id),
                date     TEXT NOT NULL,
                amount   REAL NOT NULL,
                source   TEXT NOT NULL,
                note     TEXT DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bills (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id     INTEGER NOT NULL REFERENCES users(id),
                title        TEXT NOT NULL,
                date         TEXT NOT NULL,
                total_amount REAL NOT NULL,
                split_method TEXT NOT NULL,
                owner_share  REAL NOT NULL DEFAULT 0,
                expense_id   INTEGER,
                note         TEXT DEFAULT '',
                created_at   TEXT DEFAULT '',
                receipt_filename TEXT DEFAULT '',
                merchant     TEXT DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bill_shares (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                bill_id   INTEGER NOT NULL REFERENCES bills(id) ON DELETE CASCADE,
                name      TEXT NOT NULL,
                phone     TEXT NOT NULL,
                phone_key TEXT NOT NULL,
                amount    REAL NOT NULL,
                status    TEXT NOT NULL DEFAULT 'Unpaid',
                paid_date TEXT DEFAULT ''
            )
            """
        )
        # An expenses.db made with an older version of the app is missing newer columns: add them.
        columns = [row["name"] for row in conn.execute("PRAGMA table_info(expenses)")]
        new_columns = {
            "user_id": "INTEGER REFERENCES users(id)",
            "payment_method": "TEXT DEFAULT ''",
            "merchant": "TEXT DEFAULT ''",
            "recurring": "TEXT DEFAULT 'No'",
            "created_at": "TEXT DEFAULT ''",
            "receipt_filename": "TEXT DEFAULT ''",
        }
        for name, definition in new_columns.items():
            if name not in columns:
                conn.execute(f"ALTER TABLE expenses ADD COLUMN {name} {definition}")
        bill_columns = [row["name"] for row in conn.execute("PRAGMA table_info(bills)")]
        if "receipt_filename" not in bill_columns:
            conn.execute("ALTER TABLE bills ADD COLUMN receipt_filename TEXT DEFAULT ''")
        if "merchant" not in bill_columns:
            conn.execute("ALTER TABLE bills ADD COLUMN merchant TEXT DEFAULT ''")


# ---------------------------------------------------------------- users ----

PROFILE_FIELDS = ["full_name", "student_id", "phone", "email", "bank_name", "bank_account"]


def add_user(username, password_hash, security_question, security_answer_hash, phone="", db_file=DATABASE_FILE):
    """Create an account and return its id, or None if the username is already taken.

    Passwords and security answers must already be hashed (see auth.py).
    """
    try:
        with open_db(db_file) as conn:
            cursor = conn.execute(
                "INSERT INTO users (username, password_hash, security_question, security_answer_hash, phone)"
                " VALUES (?, ?, ?, ?, ?)",
                (username, password_hash, security_question, security_answer_hash, (phone or "").strip()),
            )
            return cursor.lastrowid
    except sqlite3.IntegrityError:  # UNIQUE username
        return None


def get_user(user_id, db_file=DATABASE_FILE):
    """Return one user as a dict, or None if not found."""
    with open_db(db_file) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def get_user_by_username(username, db_file=DATABASE_FILE):
    """Return one user as a dict (username is not case-sensitive), or None."""
    with open_db(db_file) as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    return dict(row) if row else None


def update_password(user_id, password_hash, db_file=DATABASE_FILE):
    """Save a new (already hashed) password. Returns True if the user exists."""
    with open_db(db_file) as conn:
        cursor = conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))
        return cursor.rowcount == 1


def update_profile(user_id, profile, db_file=DATABASE_FILE):
    """Save the profile details in PROFILE_FIELDS (a dict). Returns True if the user exists."""
    values = [(profile.get(field) or "").strip() for field in PROFILE_FIELDS]
    with open_db(db_file) as conn:
        cursor = conn.execute(
            "UPDATE users SET full_name = ?, student_id = ?, phone = ?, email = ?,"
            " bank_name = ?, bank_account = ? WHERE id = ?",
            (*values, user_id),
        )
        return cursor.rowcount == 1


def update_qr_filename(user_id, qr_filename, db_file=DATABASE_FILE):
    """Save the file name of the user's uploaded QR picture ("" to remove it)."""
    with open_db(db_file) as conn:
        cursor = conn.execute("UPDATE users SET qr_filename = ? WHERE id = ?", (qr_filename, user_id))
        return cursor.rowcount == 1


# ------------------------------------------------------------- expenses ----
# Every expense function takes user_id, so a user can only ever see or change
# their own expenses.

EXPENSE_COLUMNS = "id, date, amount, category, note, payment_method, merchant, recurring, created_at, receipt_filename"


def add_expense(user_id, date, amount, category, note="", payment_method="", merchant="", recurring="No",
                db_file=DATABASE_FILE):
    """Insert a new expense for this user and return its id. created_at is filled in automatically."""
    created_at = datetime.now().isoformat(sep=" ", timespec="seconds")  # e.g. 2026-12-30 10:42:05
    with open_db(db_file) as conn:
        cursor = conn.execute(
            "INSERT INTO expenses (user_id, date, amount, category, note, payment_method, merchant, recurring,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, date, round(float(amount), 2), category, note or "", payment_method or "",
             (merchant or "").strip(), recurring or "No", created_at),
        )
        return cursor.lastrowid


def get_expense(user_id, expense_id, db_file=DATABASE_FILE):
    """Return one of this user's expenses as a dict, or None if not found."""
    with open_db(db_file) as conn:
        row = conn.execute(
            f"SELECT {EXPENSE_COLUMNS} FROM expenses WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def update_expense(user_id, expense_id, date, amount, category, note="", payment_method="", merchant="",
                   recurring="No", db_file=DATABASE_FILE):
    """Update one of this user's expenses (created_at stays the same). Returns True if a record was changed."""
    with open_db(db_file) as conn:
        cursor = conn.execute(
            "UPDATE expenses SET date = ?, amount = ?, category = ?, note = ?, payment_method = ?,"
            " merchant = ?, recurring = ? WHERE id = ? AND user_id = ?",
            (date, round(float(amount), 2), category, note or "", payment_method or "",
             (merchant or "").strip(), recurring or "No", expense_id, user_id),
        )
        return cursor.rowcount == 1


def list_expenses(user_id, category=None, start_date=None, end_date=None, db_file=DATABASE_FILE):
    """Return this user's expenses as a list of dicts, newest first.

    Optional filters: category, and a date range (both dates included).
    Used by Ahmed's list page and Mohammed's summary.
    A month filter is just a date range, e.g. "2027-01-01" to "2027-01-31".
    """
    sql = f"SELECT {EXPENSE_COLUMNS} FROM expenses WHERE user_id = ?"
    params = [user_id]

    if category:
        sql += " AND category = ?"
        params.append(category)
    if start_date:
        sql += " AND date >= ?"
        params.append(start_date)
    if end_date:
        sql += " AND date <= ?"
        params.append(end_date)

    sql += " ORDER BY date DESC, id DESC"  # newest date first; same date -> newest added first

    with open_db(db_file) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def delete_expense(user_id, expense_id, db_file=DATABASE_FILE):
    """Delete one of this user's expenses (Ahmed's delete route, after confirmation).

    Returns True if a record was deleted.
    """
    with open_db(db_file) as conn:
        cursor = conn.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (expense_id, user_id))
        return cursor.rowcount == 1


# --------------------------------------------------------------- income ----
# Same idea as expenses: every function takes user_id first.

def add_income(user_id, date, amount, source, note="", db_file=DATABASE_FILE):
    """Insert a new income for this user and return its id."""
    with open_db(db_file) as conn:
        cursor = conn.execute(
            "INSERT INTO income (user_id, date, amount, source, note) VALUES (?, ?, ?, ?, ?)",
            (user_id, date, round(float(amount), 2), source, note or ""),
        )
        return cursor.lastrowid


def get_income(user_id, income_id, db_file=DATABASE_FILE):
    """Return one of this user's income records as a dict, or None if not found."""
    with open_db(db_file) as conn:
        row = conn.execute(
            "SELECT id, date, amount, source, note FROM income WHERE id = ? AND user_id = ?",
            (income_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def update_income(user_id, income_id, date, amount, source, note="", db_file=DATABASE_FILE):
    """Update one of this user's income records. Returns True if a record was changed."""
    with open_db(db_file) as conn:
        cursor = conn.execute(
            "UPDATE income SET date = ?, amount = ?, source = ?, note = ? WHERE id = ? AND user_id = ?",
            (date, round(float(amount), 2), source, note or "", income_id, user_id),
        )
        return cursor.rowcount == 1


def list_income(user_id, start_date=None, end_date=None, db_file=DATABASE_FILE):
    """Return this user's income as a list of dicts, newest first (optional date range, both ends included)."""
    sql = "SELECT id, date, amount, source, note FROM income WHERE user_id = ?"
    params = [user_id]
    if start_date:
        sql += " AND date >= ?"
        params.append(start_date)
    if end_date:
        sql += " AND date <= ?"
        params.append(end_date)
    sql += " ORDER BY date DESC, id DESC"
    with open_db(db_file) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def delete_income(user_id, income_id, db_file=DATABASE_FILE):
    """Delete one of this user's income records. Returns True if a record was deleted."""
    with open_db(db_file) as conn:
        cursor = conn.execute("DELETE FROM income WHERE id = ? AND user_id = ?", (income_id, user_id))
        return cursor.rowcount == 1


# --------------------------------------------------------------- totals ----

def total_income(user_id, start_date, end_date, db_file=DATABASE_FILE):
    """Sum of this user's income between two dates (both included)."""
    with open_db(db_file) as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM income WHERE user_id = ? AND date BETWEEN ? AND ?",
            (user_id, start_date, end_date),
        ).fetchone()
    return round(row["total"], 2)


def total_expenses(user_id, start_date, end_date, db_file=DATABASE_FILE):
    """Sum of this user's expenses between two dates (both included)."""
    with open_db(db_file) as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses WHERE user_id = ? AND date BETWEEN ? AND ?",
            (user_id, start_date, end_date),
        ).fetchone()
    return round(row["total"], 2)


# ---------------------------------------------------------------- bills ----

def add_bill(owner_id, title, date, total_amount, split_method, owner_share, shares, note="", expense_id=None,
             merchant="", db_file=DATABASE_FILE):
    """Save a bill and everyone's share in one go, and return the bill's id.

    shares: list of dicts with name, phone, phone_key and amount.
    """
    created_at = datetime.now().isoformat(sep=" ", timespec="seconds")
    with open_db(db_file) as conn:
        cursor = conn.execute(
            "INSERT INTO bills (owner_id, title, date, total_amount, split_method, owner_share, expense_id, note,"
            " created_at, merchant) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (owner_id, title, date, round(float(total_amount), 2), split_method, round(float(owner_share), 2),
             expense_id, note or "", created_at, (merchant or "").strip()),
        )
        bill_id = cursor.lastrowid
        conn.executemany(
            "INSERT INTO bill_shares (bill_id, name, phone, phone_key, amount) VALUES (?, ?, ?, ?, ?)",
            [(bill_id, s["name"], s["phone"], s["phone_key"], round(float(s["amount"]), 2)) for s in shares],
        )
        return bill_id


def update_bill(owner_id, bill_id, title, date, total_amount, split_method, owner_share, shares, note="",
                expense_id=None, merchant="", db_file=DATABASE_FILE):
    """Change a bill and replace its shares. Returns True if the bill was found.

    A person who was already in the bill (same phone) keeps their Paid status if
    their amount did not change; anyone new, or whose amount changed, is Unpaid.
    """
    with open_db(db_file) as conn:
        cursor = conn.execute(
            "UPDATE bills SET title = ?, date = ?, total_amount = ?, split_method = ?, owner_share = ?,"
            " expense_id = ?, note = ?, merchant = ? WHERE id = ? AND owner_id = ?",
            (title, date, round(float(total_amount), 2), split_method, round(float(owner_share), 2),
             expense_id, note or "", (merchant or "").strip(), bill_id, owner_id),
        )
        if cursor.rowcount != 1:
            return False
        old = {row["phone_key"]: dict(row) for row in conn.execute(
            "SELECT phone_key, amount, status, paid_date FROM bill_shares WHERE bill_id = ?", (bill_id,))}
        conn.execute("DELETE FROM bill_shares WHERE bill_id = ?", (bill_id,))
        for share in shares:
            amount = round(float(share["amount"]), 2)
            previous = old.get(share["phone_key"])
            keep = previous and previous["status"] == "Paid" and round(previous["amount"], 2) == amount
            conn.execute(
                "INSERT INTO bill_shares (bill_id, name, phone, phone_key, amount, status, paid_date)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (bill_id, share["name"], share["phone"], share["phone_key"], amount,
                 "Paid" if keep else "Unpaid", previous["paid_date"] if keep else ""),
            )
        return True


def get_bill(owner_id, bill_id, db_file=DATABASE_FILE):
    """Return one of this user's bills as a dict with a 'shares' list, or None."""
    with open_db(db_file) as conn:
        row = conn.execute("SELECT * FROM bills WHERE id = ? AND owner_id = ?", (bill_id, owner_id)).fetchone()
        if row is None:
            return None
        bill = dict(row)
        bill["shares"] = [dict(r) for r in conn.execute(
            "SELECT * FROM bill_shares WHERE bill_id = ? ORDER BY id", (bill_id,))]
    return bill


def list_bills(owner_id, db_file=DATABASE_FILE):
    """This user's bills, newest first, each with how much is still unpaid."""
    with open_db(db_file) as conn:
        rows = conn.execute(
            """
            SELECT b.*,
                   COUNT(s.id) AS people,
                   COALESCE(SUM(CASE WHEN s.status = 'Unpaid' THEN s.amount END), 0) AS outstanding
            FROM bills b LEFT JOIN bill_shares s ON s.bill_id = b.id
            WHERE b.owner_id = ?
            GROUP BY b.id
            ORDER BY b.date DESC, b.id DESC
            """,
            (owner_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def set_share_paid(owner_id, share_id, paid, paid_date="", db_file=DATABASE_FILE):
    """Mark a share as Paid (with the date) or back to Unpaid. Only the bill's owner can do this."""
    with open_db(db_file) as conn:
        cursor = conn.execute(
            """
            UPDATE bill_shares SET status = ?, paid_date = ?
            WHERE id = ? AND bill_id IN (SELECT id FROM bills WHERE owner_id = ?)
            """,
            ("Paid" if paid else "Unpaid", paid_date if paid else "", share_id, owner_id),
        )
        return cursor.rowcount == 1


def delete_bill(owner_id, bill_id, db_file=DATABASE_FILE):
    """Delete a bill and its shares. Returns True if deleted."""
    with open_db(db_file) as conn:
        found = conn.execute("SELECT id FROM bills WHERE id = ? AND owner_id = ?", (bill_id, owner_id)).fetchone()
        if found is None:
            return False
        conn.execute("DELETE FROM bill_shares WHERE bill_id = ?", (bill_id,))
        conn.execute("DELETE FROM bills WHERE id = ?", (bill_id,))
        return True


def set_expense_receipt(user_id, expense_id, filename, db_file=DATABASE_FILE):
    """Save (or clear, with "") the receipt file name of one of this user's expenses."""
    with open_db(db_file) as conn:
        conn.execute("UPDATE expenses SET receipt_filename = ? WHERE id = ? AND user_id = ?",
                     (filename, expense_id, user_id))


def set_bill_receipt(owner_id, bill_id, filename, db_file=DATABASE_FILE):
    """Save (or clear, with "") the receipt file name of one of this user's bills."""
    with open_db(db_file) as conn:
        conn.execute("UPDATE bills SET receipt_filename = ? WHERE id = ? AND owner_id = ?",
                     (filename, bill_id, owner_id))


def get_shared_bill(bill_id, my_phone_key, user_id, db_file=DATABASE_FILE):
    """A bill someone ELSE made that includes my phone number, for the read-only Shared bill page.

    Returns None if the bill doesn't include me. Other people's phone numbers are
    left out on purpose: only the bill's owner needs them.
    """
    if not my_phone_key:
        return None
    with open_db(db_file) as conn:
        row = conn.execute(
            """
            SELECT b.id, b.title, b.date, b.total_amount, b.split_method, b.owner_share, b.note, b.merchant,
                   b.receipt_filename, u.username AS owner_username, u.full_name AS owner_name
            FROM bills b JOIN users u ON u.id = b.owner_id
            WHERE b.id = ? AND b.owner_id != ?
              AND EXISTS (SELECT 1 FROM bill_shares s WHERE s.bill_id = b.id AND s.phone_key = ?)
            """,
            (bill_id, user_id, my_phone_key),
        ).fetchone()
        if row is None:
            return None
        bill = dict(row)
        bill["shares"] = [
            {"name": r["name"], "amount": r["amount"], "status": r["status"], "paid_date": r["paid_date"],
             "is_me": r["phone_key"] == my_phone_key}
            for r in conn.execute("SELECT * FROM bill_shares WHERE bill_id = ? ORDER BY id", (bill_id,))
        ]
    bill["my_share"] = next(s for s in bill["shares"] if s["is_me"])
    return bill


def bills_by_expense(owner_id, db_file=DATABASE_FILE):
    """{expense_id: bill} for this user's bills that saved their share as an expense.

    Used by the Expenses list to show which expenses came from a split bill
    and how much friends still owe for each one.
    """
    return {bill["expense_id"]: bill for bill in list_bills(owner_id, db_file=db_file) if bill["expense_id"]}


def list_owed_to_me(owner_id, db_file=DATABASE_FILE):
    """Unpaid shares in this user's bills: who owes them money, and for which bill."""
    with open_db(db_file) as conn:
        rows = conn.execute(
            """
            SELECT s.id, s.name, s.phone, s.phone_key, s.amount, b.id AS bill_id, b.title, b.date
            FROM bill_shares s JOIN bills b ON b.id = s.bill_id
            WHERE b.owner_id = ? AND s.status = 'Unpaid'
            ORDER BY b.date DESC, s.id
            """,
            (owner_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def list_i_owe(user_id, my_phone_key, db_file=DATABASE_FILE):
    """Unpaid shares in OTHER users' bills that have this user's phone number."""
    if not my_phone_key:
        return []
    with open_db(db_file) as conn:
        rows = conn.execute(
            """
            SELECT s.id, s.amount, b.id AS bill_id, b.title, b.date, u.username AS owner_username,
                   u.full_name AS owner_name, u.phone AS owner_phone
            FROM bill_shares s
            JOIN bills b ON b.id = s.bill_id
            JOIN users u ON u.id = b.owner_id
            WHERE s.phone_key = ? AND s.status = 'Unpaid' AND b.owner_id != ?
            ORDER BY b.date DESC, s.id
            """,
            (my_phone_key, user_id),
        ).fetchall()
    return [dict(row) for row in rows]
