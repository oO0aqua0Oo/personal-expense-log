"""Shared setup for the page tests: a temporary database, QR folder and test client."""
import os
import tempfile

import auth
import db
from app import app

PASSWORD = "secret123"
ANSWER = "Kuala Lumpur"
QUESTION = "In which city were you born?"
PHONE = "012-3456789"


def set_up_app(test):
    """Point the app at a fresh temporary database for this test, and return a test client."""
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    test.db_file = os.path.join(folder.name, "test.db")
    test.qr_folder = os.path.join(folder.name, "qr")
    test.receipt_folder = os.path.join(folder.name, "receipts")
    db.init_db(test.db_file)

    old_settings = {key: app.config[key] for key in ("DATABASE", "QR_FOLDER", "RECEIPT_FOLDER")}
    test.addCleanup(app.config.update, old_settings)
    app.config.update(TESTING=True, DATABASE=test.db_file, QR_FOLDER=test.qr_folder,
                      RECEIPT_FOLDER=test.receipt_folder)
    return app.test_client()


def make_user(test, username="aqil"):
    """Create an account directly in the database and return its id."""
    return db.add_user(
        username, auth.hash_password(PASSWORD), QUESTION, auth.hash_answer(ANSWER), phone=PHONE,
        db_file=test.db_file
    )


def log_in(client, username="aqil", password=PASSWORD):
    return client.post("/login", data={"username": username, "password": password})
