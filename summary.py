"""Summary calculations.  Owner: Mohammed Mansour

These functions take a list of expense dicts (from db.list_expenses),
so they can be written and tested with sample data before the database is ready.
"""


def totals_by_category(expenses):
    """Return a dict like {"Food": 120.50, "Transport": 30.00, ...}."""
    raise NotImplementedError


def overall_total(expenses):
    """Return the sum of all amounts."""
    raise NotImplementedError


def average_daily_spend(expenses, start_date, end_date):
    """Return total / number of calendar days from start_date to end_date (both included)."""
    raise NotImplementedError
