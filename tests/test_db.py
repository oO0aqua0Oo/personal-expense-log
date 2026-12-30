"""Unit tests for db.py.  Owner: Aqil Lutfi

Each test uses its own temporary database file, so the real expenses.db is never touched.
"""
import os
import sqlite3
import tempfile
import unittest

import db


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db_file = os.path.join(self.folder.name, "test.db")
        db.init_db(self.db_file)
        self.user = db.add_user("aqil", "hash1", "Q?", "ahash", db_file=self.db_file)
        self.other_user = db.add_user("ahmed", "hash2", "Q?", "ahash", db_file=self.db_file)


class TestExpenses(DatabaseTestCase):
    def test_add_and_get_expense(self):
        new_id = db.add_expense(self.user, "2027-01-05", 12.5, "Food", "Nasi lemak", db_file=self.db_file)
        expense = db.get_expense(self.user, new_id, db_file=self.db_file)
        self.assertEqual(expense["date"], "2027-01-05")
        self.assertEqual(expense["amount"], 12.5)
        self.assertEqual(expense["category"], "Food")
        self.assertEqual(expense["note"], "Nasi lemak")

    def test_extra_columns_saved_and_created_at_filled(self):
        new_id = db.add_expense(self.user, "2027-01-05", 30, "Other", "Phone bill", payment_method="Online banking",
                                merchant=" Digi ", recurring="Monthly", db_file=self.db_file)
        expense = db.get_expense(self.user, new_id, db_file=self.db_file)
        self.assertEqual(expense["payment_method"], "Online banking")
        self.assertEqual(expense["merchant"], "Digi")
        self.assertEqual(expense["recurring"], "Monthly")
        self.assertRegex(expense["created_at"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")

    def test_update_keeps_created_at(self):
        new_id = db.add_expense(self.user, "2027-01-05", 30, "Other", db_file=self.db_file)
        before = db.get_expense(self.user, new_id, db_file=self.db_file)["created_at"]
        db.update_expense(self.user, new_id, "2027-01-06", 35, "Other", payment_method="Cash", db_file=self.db_file)
        after = db.get_expense(self.user, new_id, db_file=self.db_file)
        self.assertEqual(after["created_at"], before)
        self.assertEqual(after["payment_method"], "Cash")

    def test_defaults_when_not_given(self):
        new_id = db.add_expense(self.user, "2027-01-05", 1, "Food", db_file=self.db_file)
        expense = db.get_expense(self.user, new_id, db_file=self.db_file)
        self.assertEqual((expense["payment_method"], expense["merchant"], expense["recurring"]), ("", "", "No"))

    def test_get_missing_expense_returns_none(self):
        self.assertIsNone(db.get_expense(self.user, 999, db_file=self.db_file))

    def test_amount_rounded_to_two_decimals(self):
        new_id = db.add_expense(self.user, "2027-01-05", 3.456, "Printing", db_file=self.db_file)
        self.assertEqual(db.get_expense(self.user, new_id, db_file=self.db_file)["amount"], 3.46)

    def test_update_expense(self):
        new_id = db.add_expense(self.user, "2027-01-05", 10, "Food", db_file=self.db_file)
        changed = db.update_expense(self.user, new_id, "2027-01-06", 15, "Transport", "Grab", db_file=self.db_file)
        self.assertTrue(changed)
        expense = db.get_expense(self.user, new_id, db_file=self.db_file)
        self.assertEqual(expense["date"], "2027-01-06")
        self.assertEqual(expense["amount"], 15)
        self.assertEqual(expense["category"], "Transport")
        self.assertEqual(expense["note"], "Grab")

    def test_update_missing_expense_returns_false(self):
        self.assertFalse(db.update_expense(self.user, 999, "2027-01-06", 15, "Food", db_file=self.db_file))

    def test_delete_expense(self):
        new_id = db.add_expense(self.user, "2027-01-05", 10, "Food", db_file=self.db_file)
        self.assertTrue(db.delete_expense(self.user, new_id, db_file=self.db_file))
        self.assertIsNone(db.get_expense(self.user, new_id, db_file=self.db_file))

    def test_list_is_newest_first(self):
        db.add_expense(self.user, "2027-01-01", 5, "Food", db_file=self.db_file)
        db.add_expense(self.user, "2027-01-10", 6, "Food", db_file=self.db_file)
        db.add_expense(self.user, "2027-01-05", 7, "Food", db_file=self.db_file)
        dates = [e["date"] for e in db.list_expenses(self.user, db_file=self.db_file)]
        self.assertEqual(dates, ["2027-01-10", "2027-01-05", "2027-01-01"])

    def test_list_filter_by_category(self):
        db.add_expense(self.user, "2027-01-01", 5, "Food", db_file=self.db_file)
        db.add_expense(self.user, "2027-01-02", 6, "Books", db_file=self.db_file)
        result = db.list_expenses(self.user, category="Books", db_file=self.db_file)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["category"], "Books")

    def test_list_date_range_includes_both_ends(self):
        for day in ["2027-01-01", "2027-01-05", "2027-01-10", "2027-01-11"]:
            db.add_expense(self.user, day, 1, "Food", db_file=self.db_file)
        result = db.list_expenses(self.user, start_date="2027-01-05", end_date="2027-01-10", db_file=self.db_file)
        self.assertEqual([e["date"] for e in result], ["2027-01-10", "2027-01-05"])


class TestExpensesArePrivate(DatabaseTestCase):
    """A user must never see or change another user's expenses."""

    def setUp(self):
        super().setUp()
        self.mine = db.add_expense(self.user, "2027-01-05", 10, "Food", db_file=self.db_file)
        self.theirs = db.add_expense(self.other_user, "2027-01-05", 99, "Books", db_file=self.db_file)

    def test_list_shows_only_own_expenses(self):
        result = db.list_expenses(self.user, db_file=self.db_file)
        self.assertEqual([e["id"] for e in result], [self.mine])

    def test_cannot_get_other_users_expense(self):
        self.assertIsNone(db.get_expense(self.user, self.theirs, db_file=self.db_file))

    def test_cannot_update_other_users_expense(self):
        self.assertFalse(db.update_expense(self.user, self.theirs, "2027-01-06", 1, "Food", db_file=self.db_file))
        self.assertEqual(db.get_expense(self.other_user, self.theirs, db_file=self.db_file)["amount"], 99)

    def test_cannot_delete_other_users_expense(self):
        self.assertFalse(db.delete_expense(self.user, self.theirs, db_file=self.db_file))
        self.assertIsNotNone(db.get_expense(self.other_user, self.theirs, db_file=self.db_file))


class TestUsers(DatabaseTestCase):
    def test_add_and_get_user(self):
        user = db.get_user(self.user, db_file=self.db_file)
        self.assertEqual(user["username"], "aqil")
        self.assertEqual(user["password_hash"], "hash1")
        self.assertEqual(user["full_name"], "")

    def test_add_user_saves_phone(self):
        user_id = db.add_user("ali", "h", "Q?", "a", phone=" 0123456789 ", db_file=self.db_file)
        self.assertEqual(db.get_user(user_id, db_file=self.db_file)["phone"], "0123456789")

    def test_username_must_be_unique_ignoring_case(self):
        self.assertIsNone(db.add_user("AQIL", "h", "Q?", "a", db_file=self.db_file))

    def test_get_user_by_username_ignores_case(self):
        self.assertEqual(db.get_user_by_username("Aqil", db_file=self.db_file)["id"], self.user)
        self.assertIsNone(db.get_user_by_username("nobody", db_file=self.db_file))

    def test_update_password(self):
        self.assertTrue(db.update_password(self.user, "newhash", db_file=self.db_file))
        self.assertEqual(db.get_user(self.user, db_file=self.db_file)["password_hash"], "newhash")

    def test_update_profile(self):
        profile = {"full_name": " Aqil Lutfi ", "student_id": "1211100001", "phone": "0123456789",
                   "email": "aqil@example.com", "bank_name": "Maybank", "bank_account": "1234567890"}
        db.update_profile(self.user, profile, db_file=self.db_file)
        user = db.get_user(self.user, db_file=self.db_file)
        self.assertEqual(user["full_name"], "Aqil Lutfi")  # spaces trimmed
        self.assertEqual(user["bank_account"], "1234567890")

    def test_update_qr_filename(self):
        db.update_qr_filename(self.user, "user1_abc.png", db_file=self.db_file)
        self.assertEqual(db.get_user(self.user, db_file=self.db_file)["qr_filename"], "user1_abc.png")


class TestOldDatabaseUpgrade(unittest.TestCase):
    def test_new_columns_added_to_old_expenses_table(self):
        with tempfile.TemporaryDirectory() as folder:
            db_file = os.path.join(folder, "old.db")
            conn = sqlite3.connect(db_file)
            conn.execute("CREATE TABLE expenses (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL,"
                         " amount REAL NOT NULL, category TEXT NOT NULL, note TEXT DEFAULT '')")
            conn.close()
            db.init_db(db_file)
            with db.open_db(db_file) as conn:
                columns = [row["name"] for row in conn.execute("PRAGMA table_info(expenses)")]
            for name in ["user_id", "payment_method", "merchant", "recurring", "created_at"]:
                self.assertIn(name, columns)


if __name__ == "__main__":
    unittest.main()
