"""Database module.  Owner: Aqil Lutfi

All reading and writing of expense records goes through these functions,
so the other modules never write SQL themselves.
"""
import sqlite3

from constants import DATABASE_FILE


def get_connection(db_file=DATABASE_FILE):
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row  # lets us use row["amount"] instead of row[2]
    return conn


def init_db(db_file=DATABASE_FILE):
    """Create the expenses table if it does not exist yet."""
    with get_connection(db_file) as conn:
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


# --- TODO (Aqil): implement the functions below -------------------------

def add_expense(date, amount, category, note="", db_file=DATABASE_FILE):
    """Insert a new expense and return its id."""
    raise NotImplementedError


def get_expense(expense_id, db_file=DATABASE_FILE):
    """Return one expense as a dict, or None if not found."""
    raise NotImplementedError


def update_expense(expense_id, date, amount, category, note="", db_file=DATABASE_FILE):
    """Update an existing expense."""
    raise NotImplementedError


def list_expenses(category=None, start_date=None, end_date=None, db_file=DATABASE_FILE):
    """Return expenses as a list of dicts, newest first.

    Optional filters: category, and a date range (both dates included).
    Used by Ahmed's list page and Mohammed's summary.
    """
    raise NotImplementedError


def delete_expense(expense_id, db_file=DATABASE_FILE):
    """Delete an expense (called by Ahmed's delete route after confirmation)."""
    raise NotImplementedError
