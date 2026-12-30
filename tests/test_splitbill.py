"""Unit tests for split bills: calculations, form checks, WhatsApp messages, pages and owing.  Owner: Aqil Lutfi"""
import unittest
from urllib.parse import unquote

import db
import splitbill
from tests.helpers import PASSWORD, log_in, make_user, set_up_app


class TestPhoneKey(unittest.TestCase):
    def test_different_formats_match(self):
        for phone in ["012-345 6789", "0123456789", "+60123456789", "60123456789"]:
            with self.subTest(phone=phone):
                self.assertEqual(splitbill.phone_key(phone), "60123456789")


class TestSplitEqually(unittest.TestCase):
    def test_even_split_including_me(self):
        self.assertEqual(splitbill.split_equally(60, 2, True), (20.0, [20.0, 20.0]))

    def test_leftover_cent_goes_to_me(self):
        my_share, shares = splitbill.split_equally(50, 2, True)
        self.assertEqual((my_share, shares), (16.68, [16.66, 16.66]))
        self.assertAlmostEqual(my_share + sum(shares), 50)

    def test_not_including_me(self):
        my_share, shares = splitbill.split_equally(10, 3, False)
        self.assertEqual(my_share, 0)
        self.assertEqual(shares, [3.34, 3.33, 3.33])


def bill_form(**changes):
    form = {"title": "Dinner at Mamak", "date": "2024-01-05", "total": "50", "split_method": "equal",
            "include_me": "yes", "category": "Food", "payment_method": "Cash",
            "name_0": "Ali", "phone_0": "012-3456789", "name_1": "Abu", "phone_1": "0198765432"}
    form.update(changes)
    return form


class TestBuildBill(unittest.TestCase):
    def test_equal_split(self):
        errors, bill = splitbill.build_bill(bill_form())
        self.assertEqual(errors, [])
        self.assertEqual(bill["my_share"], 16.68)
        self.assertEqual([p["amount"] for p in bill["people"]], [16.66, 16.66])
        self.assertEqual(bill["people"][0]["phone_key"], "60123456789")

    def test_empty_rows_are_ignored(self):
        errors, bill = splitbill.build_bill(bill_form(name_5="", phone_5=""))
        self.assertEqual(len(bill["people"]), 2)

    def test_custom_split_must_add_up(self):
        form = bill_form(split_method="custom", my_share="20", amount_0="20", amount_1="5")
        errors, _ = splitbill.build_bill(form)
        self.assertEqual(errors, ["The shares add up to RM 45.00, but the total is RM 50.00."])
        errors, bill = splitbill.build_bill(bill_form(split_method="custom", my_share="20", amount_0="20", amount_1="10"))
        self.assertEqual(errors, [])
        self.assertEqual([p["amount"] for p in bill["people"]], [20.0, 10.0])

    def test_required_fields(self):
        errors, _ = splitbill.build_bill({"split_method": "equal"})
        for message in ["Bill title is required.", "Date is required.", "Total is required.",
                        "Add at least one person to split with."]:
            self.assertIn(message, errors)

    def test_person_needs_name_and_valid_unique_phone(self):
        errors, _ = splitbill.build_bill(bill_form(name_1="", phone_1="123", name_2="Ah Kow", phone_2="+60123456789"))
        self.assertIn("Person 2: name is required.", errors)
        self.assertTrue(any(e.startswith("Person 2: Phone number must be") for e in errors))
        self.assertIn("Person 3: this phone number is already in the bill.", errors)

    def test_my_category_needed_only_if_included(self):
        errors, _ = splitbill.build_bill(bill_form(category="", payment_method=""))
        self.assertIn("Please choose a category for your share.", errors)
        errors, _ = splitbill.build_bill(bill_form(category="", payment_method="", include_me=""))
        self.assertEqual(errors, [])


class TestWhatsApp(unittest.TestCase):
    def setUp(self):
        self.bill = {"title": "Dinner", "date": "2024-01-05", "total_amount": 50.0}
        self.share = {"name": "Ali", "amount": 16.66}

    def test_message_includes_amount_and_bank_details(self):
        owner = {"username": "aqil", "full_name": "Aqil Lutfi", "bank_name": "Maybank",
                 "bank_account": "1234567890", "qr_filename": "user1_x.png"}
        message = splitbill.whatsapp_message(owner, self.bill, self.share)
        self.assertIn("Hi Ali!", message)
        self.assertIn("*RM 16.66*", message)
        self.assertIn("Maybank 1234567890", message)
        self.assertIn("QR code", message)

    def test_message_without_bank_details(self):
        owner = {"username": "aqil", "full_name": "", "bank_name": "", "bank_account": "", "qr_filename": ""}
        message = splitbill.whatsapp_message(owner, self.bill, self.share)
        self.assertIn("Please pay aqil.", message)
        self.assertNotIn("QR", message)

    def test_link(self):
        link = splitbill.whatsapp_link("012-3456789", "Hi Ali!\nRM 5")
        self.assertTrue(link.startswith("https://wa.me/60123456789?text="))
        self.assertEqual(unquote(link.split("text=")[1]), "Hi Ali!\nRM 5")


class TestBillPages(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        self.user = make_user(self)
        log_in(self.client)

    def create(self, **changes):
        return self.client.post("/bills/new", data=bill_form(**changes))

    def test_needs_login(self):
        self.client.post("/logout")
        for url in ["/bills", "/bills/new", "/owing"]:
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_create_bill_and_my_share_becomes_expense(self):
        response = self.create()
        self.assertTrue(response.location.startswith("/bills/"))
        bill = db.list_bills(self.user, db_file=self.db_file)[0]
        self.assertEqual((bill["people"], bill["outstanding"]), (2, 33.32))
        expenses = db.list_expenses(self.user, db_file=self.db_file)
        self.assertEqual(len(expenses), 1)
        self.assertEqual(expenses[0]["amount"], 16.68)
        self.assertEqual(expenses[0]["note"], "Split bill: Dinner at Mamak")

    def test_not_included_means_no_expense(self):
        self.create(include_me="", category="", payment_method="")
        self.assertEqual(db.list_expenses(self.user, db_file=self.db_file), [])

    def test_errors_keep_typed_values(self):
        response = self.create(total="", name_0="Ali")
        self.assertIn("Total is required.", response.text)
        self.assertIn('value="Ali"', response.text)
        self.assertEqual(db.list_bills(self.user, db_file=self.db_file), [])

    def test_detail_page_has_whatsapp_links(self):
        location = self.create().location
        page = self.client.get(location).text
        self.assertIn("https://wa.me/60123456789?text=", page)
        self.assertIn("https://wa.me/60198765432?text=", page)

    def test_mark_paid_and_unpaid(self):
        location = self.create().location
        bill_id = int(location.rsplit("/", 1)[1])
        share_id = db.get_bill(self.user, bill_id, db_file=self.db_file)["shares"][0]["id"]
        self.client.post(f"/bills/{bill_id}/shares/{share_id}/paid", data={"paid": "yes"})
        share = db.get_bill(self.user, bill_id, db_file=self.db_file)["shares"][0]
        self.assertEqual(share["status"], "Paid")
        self.assertNotEqual(share["paid_date"], "")
        self.assertEqual(db.list_bills(self.user, db_file=self.db_file)[0]["outstanding"], 16.66)
        self.client.post(f"/bills/{bill_id}/shares/{share_id}/paid", data={"paid": "no"})
        self.assertEqual(db.get_bill(self.user, bill_id, db_file=self.db_file)["shares"][0]["status"], "Unpaid")

    def test_delete_bill_removes_my_share_expense(self):
        bill_id = int(self.create().location.rsplit("/", 1)[1])
        self.assertIn("Delete this bill?", self.client.get(f"/bills/{bill_id}/delete").text)
        self.client.post(f"/bills/{bill_id}/delete")
        self.assertEqual(db.list_bills(self.user, db_file=self.db_file), [])
        self.assertEqual(db.list_expenses(self.user, db_file=self.db_file), [])

    def test_other_users_bill_is_404(self):
        other = make_user(self, "ahmed")
        bill_id = db.add_bill(other, "Theirs", "2024-01-05", 10, "equal", 5,
                              [{"name": "X", "phone": "0111111111", "phone_key": "60111111111", "amount": 5}],
                              db_file=self.db_file)
        share_id = db.get_bill(other, bill_id, db_file=self.db_file)["shares"][0]["id"]
        self.assertEqual(self.client.get(f"/bills/{bill_id}").status_code, 404)
        self.assertEqual(self.client.post(f"/bills/{bill_id}/shares/{share_id}/paid",
                                          data={"paid": "yes"}).status_code, 404)
        self.assertEqual(self.client.post(f"/bills/{bill_id}/delete").status_code, 404)


class TestOwing(unittest.TestCase):
    def setUp(self):
        self.client = set_up_app(self)
        self.me = make_user(self)  # phone 012-3456789 (from helpers)
        self.friend = make_user(self, "ahmed")
        db.update_profile(self.friend, {"full_name": "Ahmed", "phone": "0199999999"}, db_file=self.db_file)

    def test_owed_to_me_and_i_owe(self):
        # I split a bill with Ali
        db.add_bill(self.me, "Grab", "2024-01-05", 20, "equal", 10,
                    [{"name": "Ali", "phone": "0111111111", "phone_key": "60111111111", "amount": 10}],
                    db_file=self.db_file)
        # Ahmed split a bill that includes MY phone, written differently
        db.add_bill(self.friend, "Movie", "2024-01-06", 30, "equal", 15,
                    [{"name": "Aqil", "phone": "+60123456789", "phone_key": "60123456789", "amount": 15}],
                    db_file=self.db_file)
        log_in(self.client)
        page = self.client.get("/owing").text
        self.assertIn("RM 10.00", page)  # friends owe me
        self.assertIn("RM 15.00", page)  # I owe
        self.assertIn("Ahmed", page)
        self.assertIn("/pay/ahmed", page)
        self.assertIn("friends owe you", self.client.get("/").text)

    def test_paid_shares_not_listed(self):
        bill_id = db.add_bill(self.me, "Grab", "2024-01-05", 20, "equal", 10,
                              [{"name": "Ali", "phone": "0111111111", "phone_key": "60111111111", "amount": 10}],
                              db_file=self.db_file)
        share_id = db.get_bill(self.me, bill_id, db_file=self.db_file)["shares"][0]["id"]
        db.set_share_paid(self.me, share_id, True, "2024-01-07", db_file=self.db_file)
        self.assertEqual(db.list_owed_to_me(self.me, db_file=self.db_file), [])

    def test_mark_paid_from_owing_page_returns_there(self):
        bill_id = db.add_bill(self.me, "Grab", "2024-01-05", 20, "equal", 10,
                              [{"name": "Ali", "phone": "0111111111", "phone_key": "60111111111", "amount": 10}],
                              db_file=self.db_file)
        share_id = db.get_bill(self.me, bill_id, db_file=self.db_file)["shares"][0]["id"]
        log_in(self.client)
        response = self.client.post(f"/bills/{bill_id}/shares/{share_id}/paid", data={"paid": "yes", "back": "/owing"})
        self.assertEqual(response.location, "/owing")
        response = self.client.post(f"/bills/{bill_id}/shares/{share_id}/paid",
                                    data={"paid": "yes", "back": "//evil.example.com"})
        self.assertEqual(response.location, "/")  # never redirects to another website


if __name__ == "__main__":
    unittest.main()
