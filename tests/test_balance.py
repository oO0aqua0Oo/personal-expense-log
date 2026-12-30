"""Unit tests for the monthly balance and daily allowance.  Owner: Aqil Lutfi"""
import unittest
from datetime import date

import db
from balance import calculate_overview, month_overview, month_range
from tests.helpers import log_in, make_user, set_up_app


class TestCalculations(unittest.TestCase):
    def test_month_range(self):
        self.assertEqual(month_range(date(2026, 12, 15)), (date(2026, 12, 1), date(2026, 12, 31)))
        self.assertEqual(month_range(date(2028, 2, 10)), (date(2028, 2, 1), date(2028, 2, 29)))  # leap year

    def test_balance_and_daily_allowance(self):
        # RM 600 income, RM 410 spent, on 22 Dec: 10 days left including today -> RM 19.00 a day
        result = calculate_overview(600, 410, date(2026, 12, 22))
        self.assertEqual(result["balance"], 190)
        self.assertEqual(result["days_left"], 10)
        self.assertEqual(result["daily_allowance"], 19.0)
        self.assertEqual(result["savings_rate"], 31.7)
        self.assertFalse(result["overspent"])

    def test_last_day_of_month_counts_as_one_day(self):
        result = calculate_overview(100, 40, date(2026, 12, 31))
        self.assertEqual(result["days_left"], 1)
        self.assertEqual(result["daily_allowance"], 60.0)

    def test_overspent(self):
        result = calculate_overview(100, 130.5, date(2026, 12, 10))
        self.assertEqual(result["balance"], -30.5)
        self.assertTrue(result["overspent"])
        self.assertEqual(result["daily_allowance"], 0.0)

    def test_no_income_yet(self):
        result = calculate_overview(0, 0, date(2026, 12, 1))
        self.assertIsNone(result["savings_rate"])
        self.assertEqual(result["days_left"], 31)


class TestOverviewFromDatabase(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        self.user = make_user(self)

    def test_only_this_month_counts(self):
        db.add_income(self.user, "2026-12-01", 500, "Allowance", db_file=self.db_file)
        db.add_income(self.user, "2026-11-30", 999, "Allowance", db_file=self.db_file)  # last month
        db.add_expense(self.user, "2026-12-05", 120, "Food", db_file=self.db_file)
        result = month_overview(self.user, today=date(2026, 12, 22), db_file=self.db_file)
        self.assertEqual(result["income"], 500)
        self.assertEqual(result["expenses"], 120)
        self.assertEqual(result["balance"], 380)

    def test_home_page_shows_overview(self):
        today = date.today()
        db.add_income(self.user, today.isoformat(), 300, "Allowance", db_file=self.db_file)
        db.add_expense(self.user, today.isoformat(), 50, "Food", db_file=self.db_file)
        log_in(self.client)
        page = self.client.get("/").text
        self.assertIn("RM 300.00", page)
        self.assertIn("RM 250.00", page)
        self.assertIn("a day", page)

    def test_home_page_overspent_warning(self):
        db.add_expense(self.user, date.today().isoformat(), 50, "Food", db_file=self.db_file)
        db.add_income(self.user, date.today().isoformat(), 20, "Family", db_file=self.db_file)
        log_in(self.client)
        self.assertIn("RM 30.00 more than your income", self.client.get("/").text)


if __name__ == "__main__":
    unittest.main()
