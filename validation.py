"""Input validation.  Owner: Aqil Lutfi"""
import math
from datetime import date, datetime

from constants import CATEGORIES, DATE_FORMAT


def validate_expense(date_text, amount_text, category):
    """Check the form input and return a list of error messages.

    An empty list means the input is valid.
    Rules: category must be one of CATEGORIES, amount must be a number greater than 0,
    date must be a valid YYYY-MM-DD date that is not in the future.
    """
    checks = [
        _check_date(date_text),
        _check_amount(amount_text),
        _check_category(category),
    ]
    return [error for error in checks if error]


def _check_date(date_text):
    """Return an error message, or None if the date is valid."""
    if not date_text or not date_text.strip():
        return "Date is required."
    try:
        parsed = datetime.strptime(date_text, DATE_FORMAT)
    except ValueError:
        return "Date must be a valid date in YYYY-MM-DD format."
    # strptime also accepts "2027-1-5", but db.py sorts and filters dates as text,
    # so the zeros must be there.
    if parsed.strftime(DATE_FORMAT) != date_text:
        return "Date must be a valid date in YYYY-MM-DD format."
    if parsed.date() > date.today():
        return "Date cannot be in the future."
    return None


def _check_amount(amount_text):
    """Return an error message, or None if the amount is valid."""
    if amount_text is None or not str(amount_text).strip():
        return "Amount is required."
    try:
        amount = float(amount_text)
    except ValueError:
        return "Amount must be a number."
    if not math.isfinite(amount):  # float() accepts the words "nan" and "inf"
        return "Amount must be a number."
    # db.py saves 2 decimal places, so 0.001 would be stored as 0.00
    if round(amount, 2) <= 0:
        return "Amount must be greater than 0 (at least 0.01)."
    return None


def _check_category(category):
    """Return an error message, or None if the category is valid."""
    if not category or not category.strip():
        return "Category is required."
    if category not in CATEGORIES:
        return "Category must be one of: " + ", ".join(CATEGORIES) + "."
    return None
