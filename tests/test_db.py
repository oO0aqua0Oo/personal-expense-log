"""Unit tests for db.py.  Owner: Aqil Lutfi

Each test uses its own temporary database file, so the real expenses.db is never touched.
"""
import os
import tempfile
import unittest

import db


class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.db_file = os.path.join(self.folder.name, "test.db")
        db.init_db(self.db_file)

    def tearDown(self):
        self.folder.cleanup()

    def test_add_and_get_expense(self):
        new_id = db.add_expense("2027-01-05", 12.5, "Food", "Nasi lemak", db_file=self.db_file)
        expense = db.get_expense(new_id, db_file=self.db_file)
        self.assertEqual(expense["date"], "2027-01-05")
        self.assertEqual(expense["amount"], 12.5)
        self.assertEqual(expense["category"], "Food")
        self.assertEqual(expense["note"], "Nasi lemak")

    def test_get_missing_expense_returns_none(self):
        self.assertIsNone(db.get_expense(999, db_file=self.db_file))

    def test_amount_rounded_to_two_decimals(self):
        new_id = db.add_expense("2027-01-05", 3.456, "Printing", db_file=self.db_file)
        self.assertEqual(db.get_expense(new_id, db_file=self.db_file)["amount"], 3.46)

    def test_update_expense(self):
        new_id = db.add_expense("2027-01-05", 10, "Food", db_file=self.db_file)
        changed = db.update_expense(new_id, "2027-01-06", 15, "Transport", "Grab", db_file=self.db_file)
        self.assertTrue(changed)
        expense = db.get_expense(new_id, db_file=self.db_file)
        self.assertEqual(expense["date"], "2027-01-06")
        self.assertEqual(expense["amount"], 15)
        self.assertEqual(expense["category"], "Transport")
        self.assertEqual(expense["note"], "Grab")

    def test_update_missing_expense_returns_false(self):
        self.assertFalse(db.update_expense(999, "2027-01-06", 15, "Food", db_file=self.db_file))

    def test_delete_expense(self):
        new_id = db.add_expense("2027-01-05", 10, "Food", db_file=self.db_file)
        self.assertTrue(db.delete_expense(new_id, db_file=self.db_file))
        self.assertIsNone(db.get_expense(new_id, db_file=self.db_file))

    def test_list_is_newest_first(self):
        db.add_expense("2027-01-01", 5, "Food", db_file=self.db_file)
        db.add_expense("2027-01-10", 6, "Food", db_file=self.db_file)
        db.add_expense("2027-01-05", 7, "Food", db_file=self.db_file)
        dates = [e["date"] for e in db.list_expenses(db_file=self.db_file)]
        self.assertEqual(dates, ["2027-01-10", "2027-01-05", "2027-01-01"])

    def test_list_filter_by_category(self):
        db.add_expense("2027-01-01", 5, "Food", db_file=self.db_file)
        db.add_expense("2027-01-02", 6, "Books", db_file=self.db_file)
        result = db.list_expenses(category="Books", db_file=self.db_file)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["category"], "Books")

    def test_list_date_range_includes_both_ends(self):
        for day in ["2027-01-01", "2027-01-05", "2027-01-10", "2027-01-11"]:
            db.add_expense(day, 1, "Food", db_file=self.db_file)
        result = db.list_expenses(start_date="2027-01-05", end_date="2027-01-10", db_file=self.db_file)
        self.assertEqual([e["date"] for e in result], ["2027-01-10", "2027-01-05"])


if __name__ == "__main__":
    unittest.main()
