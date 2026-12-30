"""Checks the project is set up correctly. Each member adds their own test file,
e.g. test_validation.py (Aqil), test_filters.py (Ahmed), test_summary.py (Mohammed)."""
import os
import tempfile
import unittest

import db
from constants import CATEGORIES


class TestSetup(unittest.TestCase):
    def test_six_categories(self):
        self.assertEqual(len(CATEGORIES), 6)

    def test_database_tables_are_created(self):
        with tempfile.TemporaryDirectory() as folder:
            db_file = os.path.join(folder, "test.db")
            db.init_db(db_file)
            with db.open_db(db_file) as conn:
                tables = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            names = [t["name"] for t in tables]
            self.assertIn("expenses", names)
            self.assertIn("users", names)


if __name__ == "__main__":
    unittest.main()
