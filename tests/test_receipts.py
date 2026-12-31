"""Tests for uploading receipts with expenses and split bills."""
import io
import os
import unittest

import db
from helpers import log_in, make_user, set_up_app
from validation import validate_receipt_upload

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
PDF = b"%PDF-1.4 receipt"

EXPENSE = {"date": "2024-01-05", "amount": "12.50", "category": "Food", "note": "Lunch",
           "payment_method": "Cash", "merchant": "", "recurring": "No"}
BILL = {"title": "Dinner", "date": "2024-01-05", "total": "30", "split_method": "equal", "include_me": "yes",
        "category": "Food", "payment_method": "Cash", "name_0": "Ali", "phone_0": "0111111111"}


def with_file(form, content, name="receipt.png"):
    data = dict(form)
    data["receipt"] = (io.BytesIO(content), name)
    return data


class TestReceiptValidation(unittest.TestCase):
    def test_no_file_is_fine(self):
        self.assertEqual(validate_receipt_upload("", b""), [])

    def test_png_jpg_pdf_allowed(self):
        self.assertEqual(validate_receipt_upload("a.png", PNG), [])
        self.assertEqual(validate_receipt_upload("a.jpg", b"\xff\xd8\xff" + b"0" * 10), [])
        self.assertEqual(validate_receipt_upload("a.PDF", PDF), [])

    def test_bad_files(self):
        self.assertEqual(validate_receipt_upload("a.exe", PNG), ["Receipt must be a PNG, JPG or PDF file."])
        self.assertEqual(validate_receipt_upload("a.png", b"not a picture"),
                         ["The receipt is not a valid PNG, JPG or PDF file."])
        self.assertEqual(validate_receipt_upload("a.pdf", b"%PDF" + b"0" * (5 * 1024 * 1024)),
                         ["Receipt must be 5 MB or smaller."])


class TestExpenseReceipt(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        self.user = make_user(self)
        log_in(self.client)

    def saved(self):
        return db.list_expenses(self.user, db_file=self.db_file)[0]

    def test_add_with_receipt_and_view_it(self):
        self.client.post("/add", data=with_file(EXPENSE, PNG), content_type="multipart/form-data")
        expense = self.saved()
        self.assertTrue(expense["receipt_filename"].endswith(".png"))
        self.assertTrue(os.path.isfile(os.path.join(self.receipt_folder, expense["receipt_filename"])))
        self.assertIn("Receipt", self.client.get("/expenses").text)
        response = self.client.get(f"/receipts/expense/{expense['id']}")
        self.assertEqual(response.data, PNG)
        response.close()

    def test_add_without_receipt_still_works(self):
        self.client.post("/add", data=EXPENSE)
        self.assertEqual(self.saved()["receipt_filename"], "")

    def test_bad_receipt_shows_error_and_saves_nothing(self):
        response = self.client.post("/add", data=with_file(EXPENSE, b"hello", "receipt.txt"),
                                    content_type="multipart/form-data")
        self.assertIn("Receipt must be a PNG, JPG or PDF file.", response.text)
        self.assertEqual(db.list_expenses(self.user, db_file=self.db_file), [])

    def test_replace_and_remove_on_edit(self):
        self.client.post("/add", data=with_file(EXPENSE, PNG), content_type="multipart/form-data")
        expense = self.saved()
        first = expense["receipt_filename"]
        self.client.post(f"/edit/{expense['id']}", data=with_file(EXPENSE, PDF, "new.pdf"),
                         content_type="multipart/form-data")
        second = self.saved()["receipt_filename"]
        self.assertTrue(second.endswith(".pdf"))
        self.assertFalse(os.path.exists(os.path.join(self.receipt_folder, first)))  # old file deleted
        self.client.post(f"/edit/{expense['id']}", data=dict(EXPENSE, remove_receipt="yes"))
        self.assertEqual(self.saved()["receipt_filename"], "")
        self.assertFalse(os.path.exists(os.path.join(self.receipt_folder, second)))

    def test_other_users_cannot_open_receipt(self):
        self.client.post("/add", data=with_file(EXPENSE, PNG), content_type="multipart/form-data")
        expense_id = self.saved()["id"]
        make_user(self, "ahmed")
        self.client.post("/logout")
        log_in(self.client, "ahmed")
        self.assertEqual(self.client.get(f"/receipts/expense/{expense_id}").status_code, 404)


class TestBillReceipt(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        self.owner = make_user(self)  # phone 012-3456789
        log_in(self.client)
        self.client.post("/bills/new", data=with_file(BILL, PNG), content_type="multipart/form-data")
        self.bill = db.list_bills(self.owner, db_file=self.db_file)[0]

    def test_owner_sees_receipt(self):
        self.assertTrue(self.bill["receipt_filename"])
        self.assertIn("View receipt", self.client.get(f"/bills/{self.bill['id']}").text)
        response = self.client.get(f"/receipts/bill/{self.bill['id']}")
        self.assertEqual(response.data, PNG)
        response.close()

    def test_person_in_bill_can_view_it_others_cannot(self):
        friend = make_user(self, "ali")
        db.update_profile(friend, {"phone": "011-1111111"}, db_file=self.db_file)
        stranger = make_user(self, "abu")
        db.update_profile(stranger, {"phone": "0177777777"}, db_file=self.db_file)
        self.client.post("/logout")
        log_in(self.client, "ali")
        self.assertIn("View receipt", self.client.get(f"/shared/{self.bill['id']}").text)
        response = self.client.get(f"/receipts/bill/{self.bill['id']}")
        self.assertEqual(response.status_code, 200)
        response.close()
        self.client.post("/logout")
        log_in(self.client, "abu")
        self.assertEqual(self.client.get(f"/receipts/bill/{self.bill['id']}").status_code, 404)

    def test_delete_bill_deletes_receipt_file(self):
        path = os.path.join(self.receipt_folder, self.bill["receipt_filename"])
        self.assertTrue(os.path.isfile(path))
        self.client.post(f"/bills/{self.bill['id']}/delete")
        self.assertFalse(os.path.exists(path))


if __name__ == "__main__":
    unittest.main()
