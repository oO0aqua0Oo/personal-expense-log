"""Monthly money overview: balance and daily allowance.  Owner: Aqil Lutfi

This answers the question from our problem statement:
"Can I make it to the end of the month with the money I have left?"
"""
import calendar
from datetime import date

import db


def month_range(day):
    """First and last day of the month that `day` is in, e.g. 2026-12-01 and 2026-12-31."""
    last = calendar.monthrange(day.year, day.month)[1]
    return day.replace(day=1), day.replace(day=last)


def calculate_overview(income, expenses, today):
    """Work out the month's figures from the totals. Kept separate from the database so it is easy to test.

    - balance          = income - expenses
    - days_left        = days from today to the end of the month, counting today
    - daily_allowance  = balance / days_left (0 if there is nothing left)
    - savings_rate     = balance / income as a percentage (None if there is no income yet)
    """
    first_day, last_day = month_range(today)
    balance = round(income - expenses, 2)
    days_left = (last_day - today).days + 1
    daily_allowance = round(balance / days_left, 2) if balance > 0 else 0.0
    savings_rate = round(balance / income * 100, 1) if income > 0 else None
    return {
        "month_name": today.strftime("%B %Y"),
        "first_day": first_day.isoformat(),
        "last_day": last_day.isoformat(),
        "income": round(income, 2),
        "expenses": round(expenses, 2),
        "balance": balance,
        "days_left": days_left,
        "daily_allowance": daily_allowance,
        "savings_rate": savings_rate,
        "overspent": balance < 0,
    }


def month_overview(user_id, today=None, db_file=db.DATABASE_FILE):
    """The overview for this user's current month, read from the database."""
    today = today or date.today()
    first_day, last_day = month_range(today)
    income = db.total_income(user_id, first_day.isoformat(), last_day.isoformat(), db_file=db_file)
    expenses = db.total_expenses(user_id, first_day.isoformat(), last_day.isoformat(), db_file=db_file)
    return calculate_overview(income, expenses, today)
