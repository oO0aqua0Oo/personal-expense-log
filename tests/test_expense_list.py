"""Tests for the simple Expenses list page (/expenses)."""
import unittest

import db
from helpers import log_in, make_user, set_up_app


class TestExpenseList(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        self.user = make_user(self)
        log_in(self.client)

    def test_needs_login(self):
        self.client.post("/logout")
        self.assertEqual(self.client.get("/expenses").status_code, 302)

    def test_empty_list(self):
        self.assertIn("No expenses yet", self.client.get("/expenses").text)

    def test_shows_my_expenses_newest_first_with_total(self):
        db.add_expense(self.user, "2024-01-01", 5, "Food", note="Old lunch", payment_method="Cash", db_file=self.db_file)
        db.add_expense(self.user, "2024-01-09", 7.5, "Books", note="New book", payment_method="Cash", db_file=self.db_file)
        page = self.client.get("/expenses").text
        self.assertLess(page.index("New book"), page.index("Old lunch"))
        self.assertIn("12.50", page)  # total
        self.assertIn("/edit/", page)

    def test_only_my_expenses(self):
        other = make_user(self, "ahmed")
        db.add_expense(other, "2024-01-01", 5, "Food", note="Ahmed's lunch", payment_method="Cash", db_file=self.db_file)
        self.assertNotIn("Ahmed&#39;s lunch", self.client.get("/expenses").text)

    def test_split_bill_expense_shows_what_friends_owe(self):
        self.client.post("/bills/new", data={
            "title": "Grab", "date": "2024-01-05", "total": "30", "split_method": "equal",
            "include_me": "yes", "category": "Transport", "payment_method": "Cash",
            "name_0": "Ali", "phone_0": "0111111111"})
        page = self.client.get("/expenses").text
        self.assertIn("Split bill", page)
        self.assertIn("friends still owe you RM 15.00", page)
        self.assertIn("Edit bill", page)


if __name__ == "__main__":
    unittest.main()
