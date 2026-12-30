"""Unit tests for validation.py.  Owner: Aqil Lutfi"""
import unittest
from datetime import date, timedelta

from constants import CATEGORIES
from validation import validate_expense, validate_expense_details

VALID_DATE = "2024-02-29"  # a real leap day, safely in the past

DATE_REQUIRED = "Date is required."
DATE_INVALID = "Date must be a valid date in YYYY-MM-DD format."
DATE_FUTURE = "Date cannot be in the future."
AMOUNT_REQUIRED = "Amount is required."
AMOUNT_NOT_NUMBER = "Amount must be a number."
AMOUNT_TOO_SMALL = "Amount must be greater than 0 (at least 0.01)."
CATEGORY_REQUIRED = "Category is required."
CATEGORY_UNKNOWN = "Category must be one of: " + ", ".join(CATEGORIES) + "."


class TestValidateExpense(unittest.TestCase):
    def test_valid_expense_has_no_errors(self):
        self.assertEqual(validate_expense(VALID_DATE, "12.50", "Food"), [])

    def test_every_problem_is_reported(self):
        self.assertEqual(
            validate_expense("not a date", "abc", ""),
            [DATE_INVALID, AMOUNT_NOT_NUMBER, CATEGORY_REQUIRED],
        )

    def test_missing_form_fields(self):
        # request.form.get() returns None when a field is missing
        self.assertEqual(
            validate_expense(None, None, None),
            [DATE_REQUIRED, AMOUNT_REQUIRED, CATEGORY_REQUIRED],
        )


class TestCategory(unittest.TestCase):
    def test_all_categories_accepted(self):
        for category in CATEGORIES:
            with self.subTest(category=category):
                self.assertEqual(validate_expense(VALID_DATE, "10", category), [])

    def test_empty_category_rejected(self):
        for category in ["", "   "]:
            with self.subTest(category=category):
                self.assertEqual(validate_expense(VALID_DATE, "10", category), [CATEGORY_REQUIRED])

    def test_unknown_category_rejected(self):
        for category in ["Rent", "food"]:
            with self.subTest(category=category):
                self.assertEqual(validate_expense(VALID_DATE, "10", category), [CATEGORY_UNKNOWN])


class TestAmount(unittest.TestCase):
    def test_smallest_amount_accepted(self):
        self.assertEqual(validate_expense(VALID_DATE, "0.01", "Food"), [])

    def test_empty_amount_rejected(self):
        for amount in ["", "   "]:
            with self.subTest(amount=amount):
                self.assertEqual(validate_expense(VALID_DATE, amount, "Food"), [AMOUNT_REQUIRED])

    def test_non_number_rejected(self):
        for amount in ["abc", "RM10", "nan", "inf"]:
            with self.subTest(amount=amount):
                self.assertEqual(validate_expense(VALID_DATE, amount, "Food"), [AMOUNT_NOT_NUMBER])

    def test_zero_or_less_rejected(self):
        # 0.001 is included because the database would round it to 0.00
        for amount in ["0", "-5", "0.001"]:
            with self.subTest(amount=amount):
                self.assertEqual(validate_expense(VALID_DATE, amount, "Food"), [AMOUNT_TOO_SMALL])


class TestDate(unittest.TestCase):
    def test_today_accepted(self):
        self.assertEqual(validate_expense(date.today().isoformat(), "10", "Food"), [])

    def test_tomorrow_rejected(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        self.assertEqual(validate_expense(tomorrow, "10", "Food"), [DATE_FUTURE])

    def test_empty_date_rejected(self):
        self.assertEqual(validate_expense("", "10", "Food"), [DATE_REQUIRED])

    def test_wrong_format_rejected(self):
        for text in ["05/01/2024", "2024-1-5", "yesterday"]:
            with self.subTest(date=text):
                self.assertEqual(validate_expense(text, "10", "Food"), [DATE_INVALID])

    def test_impossible_date_rejected(self):
        for text in ["2024-02-30", "2023-02-29", "2024-13-01"]:
            with self.subTest(date=text):
                self.assertEqual(validate_expense(text, "10", "Food"), [DATE_INVALID])


class TestExpenseDetails(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate_expense_details("Cash", "", "No"), [])
        self.assertEqual(validate_expense_details("Online banking", "Digi", "Monthly"), [])

    def test_invalid(self):
        errors = validate_expense_details("Bitcoin", "x" * 61, "Daily")
        self.assertEqual(len(errors), 3)
        self.assertIn("Payment method must be one of", errors[0])
        self.assertIn("Merchant must be 60 characters or fewer.", errors)

    def test_payment_method_required(self):
        self.assertIn("Payment method is required.", validate_expense_details("", "", "No"))


if __name__ == "__main__":
    unittest.main()
