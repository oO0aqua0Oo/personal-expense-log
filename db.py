"""Database module.  Owner: Aqil Lutfi

All reading and writing of expense records goes through these functions,
so the other modules never write SQL themselves.
"""
import sqlite3
from contextlib import contextmanager

from constants import DATABASE_FILE


def get_connection(db_file=DATABASE_FILE):
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row  # lets us use row["amount"] instead of row[2]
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
    """Create the expenses table if it does not exist yet."""
    with open_db(db_file) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                date     TEXT NOT NULL,
                amount   REAL NOT NULL,
                category TEXT NOT NULL,
                note     TEXT DEFAULT ''
            )
            """
        )


def add_expense(date, amount, category, note="", db_file=DATABASE_FILE):
    """Insert a new expense and return its id."""
    with open_db(db_file) as conn:
        cursor = conn.execute(
            "INSERT INTO expenses (date, amount, category, note) VALUES (?, ?, ?, ?)",
            (date, round(float(amount), 2), category, note or ""),
        )
        return cursor.lastrowid


def get_expense(expense_id, db_file=DATABASE_FILE):
    """Return one expense as a dict, or None if not found."""
    with open_db(db_file) as conn:
        row = conn.execute(
            "SELECT * FROM expenses WHERE id = ?", (expense_id,)
        ).fetchone()
    return dict(row) if row else None


def update_expense(expense_id, date, amount, category, note="", db_file=DATABASE_FILE):
    """Update an existing expense. Returns True if a record was changed."""
    with open_db(db_file) as conn:
        cursor = conn.execute(
            "UPDATE expenses SET date = ?, amount = ?, category = ?, note = ? WHERE id = ?",
            (date, round(float(amount), 2), category, note or "", expense_id),
        )
        return cursor.rowcount == 1


def list_expenses(category=None, start_date=None, end_date=None, db_file=DATABASE_FILE):
    """Return expenses as a list of dicts, newest first.

    Optional filters: category, and a date range (both dates included).
    Used by Ahmed's list page and Mohammed's summary.
    A month filter is just a date range, e.g. "2027-01-01" to "2027-01-31".
    """
    sql = "SELECT * FROM expenses WHERE 1 = 1"
    params = []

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


def delete_expense(expense_id, db_file=DATABASE_FILE):
    """Delete an expense (called by Ahmed's delete route after confirmation).

    Returns True if a record was deleted.
    """
    with open_db(db_file) as conn:
        cursor = conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        return cursor.rowcount == 1
