"""Unit tests for register, log in, sign out, forgot password and change password.  Owner: Aqil Lutfi"""
import unittest

import auth
import db
from tests.helpers import ANSWER, PASSWORD, PHONE, QUESTION, log_in, make_user, set_up_app


class TestRegister(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        self.form = {
            "username": "aqil",
            "phone": PHONE,
            "password": PASSWORD,
            "confirm_password": PASSWORD,
            "security_question": QUESTION,
            "security_answer": ANSWER,
        }

    def test_register_creates_account_and_logs_in(self):
        response = self.client.post("/register", data=self.form)
        self.assertEqual(response.location, "/profile")
        user = db.get_user_by_username("aqil", db_file=self.db_file)
        self.assertIsNotNone(user)
        self.assertEqual(self.client.get("/add").status_code, 200)  # logged in

    def test_phone_is_saved(self):
        self.client.post("/register", data=self.form)
        self.assertEqual(db.get_user_by_username("aqil", db_file=self.db_file)["phone"], PHONE)

    def test_phone_is_required(self):
        for phone, message in [("", "Phone number is required."), ("12ab", "Phone number must be 9-15 digits")]:
            with self.subTest(phone=phone):
                self.form["phone"] = phone
                response = self.client.post("/register", data=self.form)
                self.assertIn(message, response.text)
                self.assertIsNone(db.get_user_by_username("aqil", db_file=self.db_file))

    def test_password_is_not_stored_as_plain_text(self):
        self.client.post("/register", data=self.form)
        user = db.get_user_by_username("aqil", db_file=self.db_file)
        self.assertNotEqual(user["password_hash"], PASSWORD)
        self.assertNotIn(ANSWER.lower(), user["security_answer_hash"].lower())
        self.assertTrue(auth.check_password(user["password_hash"], PASSWORD))

    def test_duplicate_username_rejected(self):
        make_user(self, "Aqil")
        response = self.client.post("/register", data=self.form)
        self.assertIn("That username is already taken.", response.text)

    def test_weak_password_and_mismatch_rejected(self):
        self.form.update(password="short", confirm_password="different")
        response = self.client.post("/register", data=self.form)
        self.assertIn("at least 8 characters", response.text)
        self.assertIn("do not match", response.text)
        self.assertIsNone(db.get_user_by_username("aqil", db_file=self.db_file))

    def test_invalid_username_and_missing_question_rejected(self):
        self.form.update(username="a b!", security_question="")
        response = self.client.post("/register", data=self.form)
        self.assertIn("Username must be 3-20 characters", response.text)
        self.assertIn("Please choose a security question.", response.text)
        self.assertIn('value="a b!"', response.text)  # typed username kept


class TestLoginLogout(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        make_user(self)

    def test_correct_login(self):
        response = log_in(self.client)
        self.assertEqual(response.location, "/")
        self.assertIn("Sign out", self.client.get("/").text)

    def test_wrong_password_or_username_gives_same_message(self):
        for username, password in [("aqil", "wrongpass1"), ("nobody", PASSWORD)]:
            with self.subTest(username=username):
                response = log_in(self.client, username, password)
                self.assertEqual(response.status_code, 200)
                self.assertIn("Incorrect username or password.", response.text)

    def test_login_redirects_back_to_requested_page(self):
        self.assertEqual(self.client.get("/profile").location, "/login?next=/profile")
        response = self.client.post("/login?next=/profile", data={"username": "aqil", "password": PASSWORD})
        self.assertEqual(response.location, "/profile")

    def test_next_cannot_send_user_to_another_website(self):
        response = self.client.post("/login?next=//evil.example.com", data={"username": "aqil", "password": PASSWORD})
        self.assertEqual(response.location, "/")

    def test_sign_out(self):
        log_in(self.client)
        response = self.client.post("/logout", follow_redirects=True)
        self.assertIn("You have signed out.", response.text)
        self.assertEqual(self.client.get("/add").status_code, 302)  # needs login again

    def test_sign_out_needs_post(self):
        self.assertEqual(self.client.get("/logout").status_code, 405)


class TestForgotPassword(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        self.user_id = make_user(self)
        self.reset = {"step": "reset", "username": "aqil", "security_answer": "  kuala   LUMPUR ",
                      "new_password": "newpass456", "confirm_password": "newpass456"}

    def test_step_one_shows_security_question(self):
        response = self.client.post("/forgot-password", data={"step": "find", "username": "AQIL"})
        self.assertIn(QUESTION, response.text)

    def test_unknown_username(self):
        response = self.client.post("/forgot-password", data={"step": "find", "username": "nobody"})
        self.assertIn("No account found with that username.", response.text)

    def test_correct_answer_resets_password(self):
        response = self.client.post("/forgot-password", data=self.reset)
        self.assertEqual(response.location, "/login")
        self.assertEqual(log_in(self.client, password="newpass456").location, "/")

    def test_wrong_answer_does_not_reset(self):
        self.reset["security_answer"] = "Penang"
        response = self.client.post("/forgot-password", data=self.reset)
        self.assertIn("incorrect", response.text)
        self.assertEqual(log_in(self.client).location, "/")  # old password still works

    def test_new_password_must_be_valid(self):
        self.reset.update(new_password="abc", confirm_password="abc")
        response = self.client.post("/forgot-password", data=self.reset)
        self.assertIn("at least 8 characters", response.text)


class TestChangePassword(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        make_user(self)
        log_in(self.client)
        self.form = {"current_password": PASSWORD, "new_password": "newpass456", "confirm_password": "newpass456"}

    def test_needs_login(self):
        self.client.post("/logout")
        self.assertEqual(self.client.get("/change-password").status_code, 302)

    def test_change_password(self):
        response = self.client.post("/change-password", data=self.form)
        self.assertEqual(response.location, "/profile")
        self.client.post("/logout")
        self.assertEqual(log_in(self.client, password="newpass456").location, "/")

    def test_wrong_current_password(self):
        self.form["current_password"] = "wrongpass1"
        response = self.client.post("/change-password", data=self.form)
        self.assertIn("Your current password is incorrect.", response.text)

    def test_new_password_must_differ(self):
        self.form.update(new_password=PASSWORD, confirm_password=PASSWORD)
        response = self.client.post("/change-password", data=self.form)
        self.assertIn("must be different", response.text)


if __name__ == "__main__":
    unittest.main()
