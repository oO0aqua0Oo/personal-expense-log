"""Database module.  Owner: Aqil Lutfi

All reading and writing of the database goes through these functions,
so the other modules never write SQL themselves.

Tables:
  users     - one row per account (login details + profile)
  expenses  - one row per expense; user_id says which user it belongs to
"""
import sqlite3
from contextlib import contextmanager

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
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id  INTEGER REFERENCES users(id),
                date     TEXT NOT NULL,
                amount   REAL NOT NULL,
                category TEXT NOT NULL,
                note     TEXT DEFAULT ''
            )
            """
        )
        # An expenses.db made before login existed has no user_id column: add it.
        columns = [row["name"] for row in conn.execute("PRAGMA table_info(expenses)")]
        if "user_id" not in columns:
            conn.execute("ALTER TABLE expenses ADD COLUMN user_id INTEGER REFERENCES users(id)")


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

def add_expense(user_id, date, amount, category, note="", db_file=DATABASE_FILE):
    """Insert a new expense for this user and return its id."""
    with open_db(db_file) as conn:
        cursor = conn.execute(
            "INSERT INTO expenses (user_id, date, amount, category, note) VALUES (?, ?, ?, ?, ?)",
            (user_id, date, round(float(amount), 2), category, note or ""),
        )
        return cursor.lastrowid


def get_expense(user_id, expense_id, db_file=DATABASE_FILE):
    """Return one of this user's expenses as a dict, or None if not found."""
    with open_db(db_file) as conn:
        row = conn.execute(
            "SELECT id, date, amount, category, note FROM expenses WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def update_expense(user_id, expense_id, date, amount, category, note="", db_file=DATABASE_FILE):
    """Update one of this user's expenses. Returns True if a record was changed."""
    with open_db(db_file) as conn:
        cursor = conn.execute(
            "UPDATE expenses SET date = ?, amount = ?, category = ?, note = ?"
            " WHERE id = ? AND user_id = ?",
            (date, round(float(amount), 2), category, note or "", expense_id, user_id),
        )
        return cursor.rowcount == 1


def list_expenses(user_id, category=None, start_date=None, end_date=None, db_file=DATABASE_FILE):
    """Return this user's expenses as a list of dicts, newest first.

    Optional filters: category, and a date range (both dates included).
    Used by Ahmed's list page and Mohammed's summary.
    A month filter is just a date range, e.g. "2027-01-01" to "2027-01-31".
    """
    sql = "SELECT id, date, amount, category, note FROM expenses WHERE user_id = ?"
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
