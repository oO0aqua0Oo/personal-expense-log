"""Unit tests for the Profile page, QR upload and the 'Pay me' page.  Owner: Aqil Lutfi"""
import io
import os
import unittest

import db
from tests.helpers import log_in, make_user, set_up_app

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100  # starts like a real PNG file
JPG = b"\xff\xd8\xff" + b"0" * 100


class TestProfile(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        self.user_id = make_user(self)
        log_in(self.client)
        self.form = {"full_name": "Aqil Lutfi", "student_id": "1211100001", "phone": "012-3456789",
                     "email": "aqil@example.com", "bank_name": "Maybank", "bank_account": "1234 5678 90"}

    def user(self):
        return db.get_user(self.user_id, db_file=self.db_file)

    def test_needs_login(self):
        self.client.post("/logout")
        self.assertEqual(self.client.get("/profile").status_code, 302)

    def test_save_profile(self):
        response = self.client.post("/profile", data=self.form, follow_redirects=True)
        self.assertIn("Profile saved.", response.text)
        self.assertEqual(self.user()["full_name"], "Aqil Lutfi")
        self.assertEqual(self.user()["bank_name"], "Maybank")
        self.assertIn('value="aqil@example.com"', self.client.get("/profile").text)

    def test_invalid_details_rejected(self):
        self.form.update(student_id="12", phone="abc", email="not-an-email", bank_name="", bank_account="12ab")
        response = self.client.post("/profile", data=self.form)
        for message in ["Student ID must be", "Phone number must be", "Email address is not valid.",
                        "Bank account number must be", "Please enter the bank name"]:
            self.assertIn(message, response.text)
        self.assertEqual(self.user()["full_name"], "")  # nothing saved

    def test_only_phone_is_required(self):
        response = self.client.post("/profile", data={"phone": "0123456789"})
        self.assertEqual(response.status_code, 302)

    def test_phone_cannot_be_removed(self):
        self.form["phone"] = ""
        response = self.client.post("/profile", data=self.form)
        self.assertIn("Phone number is required.", response.text)
        self.assertEqual(self.user()["phone"], "012-3456789")  # still the phone from registration


class TestQrUpload(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        self.user_id = make_user(self)
        log_in(self.client)

    def upload(self, content, filename):
        return self.client.post("/profile/qr", data={"qr_code": (io.BytesIO(content), filename)},
                                content_type="multipart/form-data", follow_redirects=True)

    def qr_filename(self):
        return db.get_user(self.user_id, db_file=self.db_file)["qr_filename"]

    def test_upload_png(self):
        response = self.upload(PNG, "my qr.png")
        self.assertIn("QR code uploaded.", response.text)
        filename = self.qr_filename()
        self.assertTrue(filename.startswith(f"user{self.user_id}_") and filename.endswith(".png"))
        self.assertTrue(os.path.isfile(os.path.join(self.qr_folder, filename)))

    def test_upload_jpg(self):
        self.upload(JPG, "qr.JPG")
        self.assertTrue(self.qr_filename().endswith(".jpg"))

    def test_replacing_deletes_old_picture(self):
        self.upload(PNG, "first.png")
        first = self.qr_filename()
        self.upload(JPG, "second.jpg")
        self.assertFalse(os.path.exists(os.path.join(self.qr_folder, first)))

    def test_wrong_file_type_rejected(self):
        response = self.upload(b"hello", "notes.txt")
        self.assertIn("must be a PNG or JPG", response.text)
        self.assertEqual(self.qr_filename(), "")

    def test_renamed_non_image_rejected(self):
        response = self.upload(b"MZ this is not a picture", "virus.png")
        self.assertIn("not a valid PNG or JPG", response.text)

    def test_too_large_rejected(self):
        response = self.upload(PNG + b"0" * (2 * 1024 * 1024), "big.png")
        self.assertIn("2 MB or smaller", response.text)
        self.assertEqual(self.qr_filename(), "")

    def test_dangerous_file_name_is_not_used(self):
        self.upload(PNG, "../../app.png")
        self.assertNotIn("..", self.qr_filename())

    def test_remove_qr(self):
        self.upload(PNG, "qr.png")
        path = os.path.join(self.qr_folder, self.qr_filename())
        response = self.client.post("/profile/qr/delete", follow_redirects=True)
        self.assertIn("QR code removed.", response.text)
        self.assertEqual(self.qr_filename(), "")
        self.assertFalse(os.path.exists(path))


class TestPayPage(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        self.friend = make_user(self, "ahmed")
        make_user(self, "aqil")
        log_in(self.client, "aqil")

    def test_shows_friends_bank_details(self):
        db.update_profile(self.friend, {"full_name": "Ahmed", "bank_name": "CIMB", "bank_account": "7654321"},
                          db_file=self.db_file)
        response = self.client.get("/pay/ahmed")
        self.assertIn("Pay Ahmed", response.text)
        self.assertIn("CIMB", response.text)
        self.assertIn("7654321", response.text)

    def test_no_details_yet(self):
        self.assertIn("hasn't added any payment details", self.client.get("/pay/ahmed").text)

    def test_unknown_user_404(self):
        self.assertEqual(self.client.get("/pay/nobody").status_code, 404)

    def test_needs_login(self):
        self.client.post("/logout")
        self.assertEqual(self.client.get("/pay/ahmed").status_code, 302)


if __name__ == "__main__":
    unittest.main()
