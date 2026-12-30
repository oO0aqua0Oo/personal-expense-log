"""Unit tests for income: database functions, validation and pages.  Owner: Aqil Lutfi"""
import unittest
from datetime import date, timedelta

import db
from tests.helpers import log_in, make_user, set_up_app
from validation import validate_income


class TestIncomeValidation(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate_income("2024-01-05", "500", "Allowance"), [])

    def test_invalid(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        self.assertEqual(
            validate_income(tomorrow, "0", "Lottery"),
            ["Date cannot be in the future.", "Amount must be greater than 0 (at least 0.01).",
             "Source must be one of: Allowance, PTPTN / Scholarship, Part-time job, Family, Other."],
        )

    def test_missing_source(self):
        self.assertIn("Source is required.", validate_income("2024-01-05", "10", ""))


class TestIncomeDatabase(unittest.TestCase):
    def setUp(self):
        set_up_app(self)
        self.user = make_user(self)
        self.other = make_user(self, "ahmed")

    def test_add_get_update_delete(self):
        income_id = db.add_income(self.user, "2024-01-05", 500.555, "Allowance", "Jan", db_file=self.db_file)
        self.assertEqual(db.get_income(self.user, income_id, db_file=self.db_file)["amount"], 500.56)
        db.update_income(self.user, income_id, "2024-01-06", 450, "Family", "", db_file=self.db_file)
        self.assertEqual(db.get_income(self.user, income_id, db_file=self.db_file)["source"], "Family")
        self.assertTrue(db.delete_income(self.user, income_id, db_file=self.db_file))
        self.assertIsNone(db.get_income(self.user, income_id, db_file=self.db_file))

    def test_list_newest_first_and_private(self):
        db.add_income(self.user, "2024-01-01", 100, "Allowance", db_file=self.db_file)
        db.add_income(self.user, "2024-02-01", 200, "Allowance", db_file=self.db_file)
        theirs = db.add_income(self.other, "2024-03-01", 999, "Family", db_file=self.db_file)
        records = db.list_income(self.user, db_file=self.db_file)
        self.assertEqual([r["date"] for r in records], ["2024-02-01", "2024-01-01"])
        self.assertIsNone(db.get_income(self.user, theirs, db_file=self.db_file))
        self.assertFalse(db.delete_income(self.user, theirs, db_file=self.db_file))

    def test_totals_use_date_range_and_user(self):
        db.add_income(self.user, "2024-01-01", 100, "Allowance", db_file=self.db_file)
        db.add_income(self.user, "2024-01-31", 50.5, "Family", db_file=self.db_file)
        db.add_income(self.user, "2024-02-01", 999, "Allowance", db_file=self.db_file)  # outside range
        db.add_income(self.other, "2024-01-15", 999, "Allowance", db_file=self.db_file)  # other user
        db.add_expense(self.user, "2024-01-10", 20.25, "Food", db_file=self.db_file)
        db.add_expense(self.user, "2024-01-20", 9.75, "Books", db_file=self.db_file)
        self.assertEqual(db.total_income(self.user, "2024-01-01", "2024-01-31", db_file=self.db_file), 150.5)
        self.assertEqual(db.total_expenses(self.user, "2024-01-01", "2024-01-31", db_file=self.db_file), 30.0)
        self.assertEqual(db.total_income(self.user, "2023-01-01", "2023-01-31", db_file=self.db_file), 0)


class TestIncomePages(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        self.user = make_user(self)
        log_in(self.client)
        self.form = {"date": "2024-01-05", "amount": "500", "source": "Allowance", "note": "January"}

    def test_needs_login(self):
        self.client.post("/logout")
        for url in ["/income", "/income/add"]:
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_add_income(self):
        response = self.client.post("/income/add", data=self.form, follow_redirects=True)
        self.assertIn("Income added.", response.text)
        self.assertIn("January", response.text)
        self.assertEqual(len(db.list_income(self.user, db_file=self.db_file)), 1)

    def test_add_income_errors_keep_values(self):
        self.form.update(amount="-1", source="")
        response = self.client.post("/income/add", data=self.form)
        self.assertIn("Amount must be greater than 0", response.text)
        self.assertIn("Source is required.", response.text)
        self.assertIn('value="January"', response.text)
        self.assertEqual(db.list_income(self.user, db_file=self.db_file), [])

    def test_edit_income(self):
        income_id = db.add_income(self.user, "2024-01-05", 500, "Allowance", db_file=self.db_file)
        self.assertIn('value="500.00"', self.client.get(f"/income/edit/{income_id}").text)
        self.form["amount"] = "650"
        self.client.post(f"/income/edit/{income_id}", data=self.form)
        self.assertEqual(db.get_income(self.user, income_id, db_file=self.db_file)["amount"], 650)

    def test_delete_needs_confirmation(self):
        income_id = db.add_income(self.user, "2024-01-05", 500, "Allowance", db_file=self.db_file)
        response = self.client.get(f"/income/delete/{income_id}")
        self.assertIn("Delete this income?", response.text)
        self.assertIsNotNone(db.get_income(self.user, income_id, db_file=self.db_file))  # not deleted yet
        self.client.post(f"/income/delete/{income_id}")
        self.assertIsNone(db.get_income(self.user, income_id, db_file=self.db_file))

    def test_other_users_income_is_404(self):
        other = make_user(self, "ahmed")
        theirs = db.add_income(other, "2024-01-05", 500, "Allowance", db_file=self.db_file)
        for url in [f"/income/edit/{theirs}", f"/income/delete/{theirs}"]:
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(f"/income/delete/{theirs}").status_code, 404)


if __name__ == "__main__":
    unittest.main()
