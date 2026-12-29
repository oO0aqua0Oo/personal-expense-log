"""Unit tests for the Add Expense page.  Owner: Aqil Lutfi

Each test uses its own temporary database file, so the real expenses.db is never touched.
"""
import os
import tempfile
import unittest
from datetime import date, timedelta

import db
from app import app
from constants import CATEGORIES


class TestAddForm(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db_file = os.path.join(self.folder.name, "test.db")
        db.init_db(self.db_file)

        old_database = app.config["DATABASE"]
        self.addCleanup(app.config.update, DATABASE=old_database)
        app.config.update(TESTING=True, DATABASE=self.db_file)
        self.client = app.test_client()

        self.valid_form = {
            "date": "2024-01-05",
            "amount": "12.50",
            "category": "Food",
            "note": "Nasi lemak",
        }

    def saved_expenses(self):
        return db.list_expenses(db_file=self.db_file)

    def test_form_shows_today_and_all_categories(self):
        response = self.client.get("/add")
        self.assertEqual(response.status_code, 200)
        self.assertIn(f'value="{date.today().isoformat()}"', response.text)
        for category in CATEGORIES:
            self.assertIn(f'<option value="{category}"', response.text)

    def test_nav_links_to_add_page(self):
        self.assertIn('<a href="/add">Add Expense</a>', self.client.get("/").text)

    def test_valid_expense_is_saved(self):
        response = self.client.post("/add", data=self.valid_form)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/")

        expenses = self.saved_expenses()
        self.assertEqual(len(expenses), 1)
        self.assertEqual(expenses[0]["date"], "2024-01-05")
        self.assertEqual(expenses[0]["amount"], 12.5)
        self.assertEqual(expenses[0]["category"], "Food")
        self.assertEqual(expenses[0]["note"], "Nasi lemak")

    def test_success_message_is_shown_once(self):
        response = self.client.post("/add", data=self.valid_form, follow_redirects=True)
        self.assertIn("Expense added.", response.text)
        self.assertNotIn("Expense added.", self.client.get("/").text)

    def test_note_is_optional(self):
        self.valid_form["note"] = ""
        self.client.post("/add", data=self.valid_form)
        self.assertEqual(self.saved_expenses()[0]["note"], "")

    def test_errors_are_shown_and_nothing_is_saved(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        response = self.client.post("/add", data={"date": tomorrow, "amount": "0", "category": ""})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Date cannot be in the future.", response.text)
        self.assertIn("Amount must be greater than 0", response.text)
        self.assertIn("Category is required.", response.text)
        self.assertEqual(self.saved_expenses(), [])

    def test_typed_values_are_kept_after_an_error(self):
        self.valid_form["amount"] = "-5"
        response = self.client.post("/add", data=self.valid_form)
        self.assertIn('value="2024-01-05"', response.text)
        self.assertIn('value="-5"', response.text)
        self.assertIn('<option value="Food" selected>', response.text)
        self.assertIn('value="Nasi lemak"', response.text)

    def test_html_in_note_is_escaped(self):
        self.valid_form.update(amount="0", note="<script>alert(1)</script>")
        response = self.client.post("/add", data=self.valid_form)
        self.assertNotIn("<script>", response.text)


if __name__ == "__main__":
    unittest.main()
