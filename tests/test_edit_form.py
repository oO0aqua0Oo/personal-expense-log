"""Unit tests for the Edit Expense page.  Owner: Aqil Lutfi

Each test uses its own temporary database file, so the real expenses.db is never touched.
"""
import os
import tempfile
import unittest

import db
from app import app


class TestEditForm(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db_file = os.path.join(self.folder.name, "test.db")
        db.init_db(self.db_file)

        old_database = app.config["DATABASE"]
        self.addCleanup(app.config.update, DATABASE=old_database)
        app.config.update(TESTING=True, DATABASE=self.db_file)
        self.client = app.test_client()

        # Two expenses, so we can check that only the chosen one changes
        self.expense_id = db.add_expense("2024-01-05", 12.5, "Food", "Nasi lemak", db_file=self.db_file)
        self.other_id = db.add_expense("2024-01-06", 30, "Books", "Notebook", db_file=self.db_file)
        self.url = f"/edit/{self.expense_id}"
        self.new_form = {
            "date": "2024-02-10",
            "amount": "8.90",
            "category": "Transport",
            "note": "Grab",
        }

    def get_saved(self, expense_id):
        return db.get_expense(expense_id, db_file=self.db_file)

    def test_form_is_filled_with_saved_expense(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("<h1>Edit Expense</h1>", response.text)
        self.assertIn('value="2024-01-05"', response.text)
        self.assertIn('value="12.50"', response.text)
        self.assertIn('<option value="Food" selected>', response.text)
        self.assertIn('value="Nasi lemak"', response.text)

    def test_missing_expense_shows_404(self):
        self.assertEqual(self.client.get("/edit/999").status_code, 404)
        self.assertEqual(self.client.post("/edit/999", data=self.new_form).status_code, 404)

    def test_valid_changes_are_saved(self):
        response = self.client.post(self.url, data=self.new_form)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/")
        self.assertEqual(
            self.get_saved(self.expense_id),
            {
                "id": self.expense_id,
                "date": "2024-02-10",
                "amount": 8.9,
                "category": "Transport",
                "note": "Grab",
            },
        )

    def test_other_expenses_are_not_changed(self):
        before = self.get_saved(self.other_id)
        self.client.post(self.url, data=self.new_form)
        self.assertEqual(self.get_saved(self.other_id), before)
        self.assertEqual(len(db.list_expenses(db_file=self.db_file)), 2)

    def test_success_message_is_shown(self):
        response = self.client.post(self.url, data=self.new_form, follow_redirects=True)
        self.assertIn("Expense updated.", response.text)

    def test_errors_are_shown_and_nothing_is_changed(self):
        before = self.get_saved(self.expense_id)
        response = self.client.post(self.url, data={"date": "", "amount": "abc", "category": "Rent"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Date is required.", response.text)
        self.assertIn("Amount must be a number.", response.text)
        self.assertIn("Category must be one of", response.text)
        self.assertEqual(self.get_saved(self.expense_id), before)

    def test_typed_values_are_kept_after_an_error(self):
        self.new_form["amount"] = "-5"
        response = self.client.post(self.url, data=self.new_form)
        self.assertIn('value="2024-02-10"', response.text)
        self.assertIn('value="-5"', response.text)
        self.assertIn('<option value="Transport" selected>', response.text)
        self.assertIn('value="Grab"', response.text)


if __name__ == "__main__":
    unittest.main()
