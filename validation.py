"""Input validation.  Owner: Aqil Lutfi

Each validate_... function returns a list of error messages.
An empty list means the input is valid.
"""
import math
import re
from datetime import date, datetime

from constants import (
    CATEGORIES,
    DATE_FORMAT,
    INCOME_SOURCES,
    PAYMENT_METHODS,
    QR_ALLOWED_EXTENSIONS,
    QR_MAX_BYTES,
    RECEIPT_ALLOWED_EXTENSIONS,
    RECEIPT_MAX_BYTES,
    RECURRING_OPTIONS,
    SECURITY_QUESTIONS,
)


def validate_expense(date_text, amount_text, category):
    """Check the form input and return a list of error messages.

    An empty list means the input is valid.
    Rules: category must be one of CATEGORIES, amount must be a number greater than 0,
    date must be a valid YYYY-MM-DD date that is not in the future.
    """
    checks = [
        _check_date(date_text),
        _check_amount(amount_text),
        _check_category(category),
    ]
    return [error for error in checks if error]


def validate_expense_details(payment_method, merchant, recurring):
    """Check the extra expense fields: payment method (required), merchant (optional), recurring."""
    errors = []
    if not payment_method:
        errors.append("Payment method is required.")
    elif payment_method not in PAYMENT_METHODS:
        errors.append("Payment method must be one of: " + ", ".join(PAYMENT_METHODS) + ".")
    if len((merchant or "").strip()) > 60:
        errors.append("Merchant must be 60 characters or fewer.")
    if recurring not in RECURRING_OPTIONS:
        errors.append("Recurring must be one of: " + ", ".join(RECURRING_OPTIONS) + ".")
    return errors


def validate_income(date_text, amount_text, source):
    """Check the Add/Edit Income form (same date and amount rules as expenses)."""
    checks = [
        _check_date(date_text),
        _check_amount(amount_text),
        _check_source(source),
    ]
    return [error for error in checks if error]


def _check_source(source):
    if not source or not source.strip():
        return "Source is required."
    if source not in INCOME_SOURCES:
        return "Source must be one of: " + ", ".join(INCOME_SOURCES) + "."
    return None


def _check_date(date_text):
    """Return an error message, or None if the date is valid."""
    if not date_text or not date_text.strip():
        return "Date is required."
    try:
        parsed = datetime.strptime(date_text, DATE_FORMAT)
    except ValueError:
        return "Date must be a valid date in YYYY-MM-DD format."
    # strptime also accepts "2027-1-5", but db.py sorts and filters dates as text,
    # so the zeros must be there.
    if parsed.strftime(DATE_FORMAT) != date_text:
        return "Date must be a valid date in YYYY-MM-DD format."
    if parsed.date() > date.today():
        return "Date cannot be in the future."
    return None


def _check_amount(amount_text):
    """Return an error message, or None if the amount is valid."""
    if amount_text is None or not str(amount_text).strip():
        return "Amount is required."
    try:
        amount = float(amount_text)
    except ValueError:
        return "Amount must be a number."
    if not math.isfinite(amount):  # float() accepts the words "nan" and "inf"
        return "Amount must be a number."
    # db.py saves 2 decimal places, so 0.001 would be stored as 0.00
    if round(amount, 2) <= 0:
        return "Amount must be greater than 0 (at least 0.01)."
    return None


def _check_category(category):
    """Return an error message, or None if the category is valid."""
    if not category or not category.strip():
        return "Category is required."
    if category not in CATEGORIES:
        return "Category must be one of: " + ", ".join(CATEGORIES) + "."
    return None


# ------------------------------------------------------- user accounts ----

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,20}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_registration(username, password, confirm_password, question, answer, phone):
    """Check the Register form."""
    errors = []
    if not username or not username.strip():
        errors.append("Username is required.")
    elif not USERNAME_PATTERN.match(username.strip()):
        errors.append("Username must be 3-20 characters: letters, numbers or _ only.")
    phone_error = _check_phone(phone)
    if phone_error:
        errors.append(phone_error)
    errors += validate_new_password(password, confirm_password)
    errors += validate_security_answer(question, answer)
    return errors


def _check_phone(phone):
    """Phone is required (bills are sent through WhatsApp). Return an error message or None."""
    phone = (phone or "").strip()
    if not phone:
        return "Phone number is required."
    digits = re.sub(r"[\s-]", "", phone)
    if not re.fullmatch(r"\+?[0-9]{9,15}", digits):
        return "Phone number must be 9-15 digits, e.g. 012-3456789 or +60123456789."
    return None


def validate_new_password(password, confirm_password):
    """Check a new password (Register, Change password, Reset password)."""
    if not password:
        return ["Password is required."]
    errors = []
    if len(password) < 8:
        errors.append("Password must be at least 8 characters.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
        errors.append("Password must contain at least one letter and one number.")
    if password != confirm_password:
        errors.append("The two passwords do not match.")
    return errors


def validate_security_answer(question, answer):
    """Check the security question and answer chosen at registration."""
    errors = []
    if question not in SECURITY_QUESTIONS:
        errors.append("Please choose a security question.")
    if not answer or len(answer.strip()) < 2:
        errors.append("Security answer must be at least 2 characters.")
    return errors


# ------------------------------------------------------------- profile ----

def validate_profile(profile):
    """Check the Profile form. Phone is required; the other fields are optional but must be valid if filled in."""
    errors = []
    full_name = (profile.get("full_name") or "").strip()
    student_id = (profile.get("student_id") or "").strip()
    phone = (profile.get("phone") or "").strip()
    email = (profile.get("email") or "").strip()
    bank_name = (profile.get("bank_name") or "").strip()
    bank_account = (profile.get("bank_account") or "").strip()

    if len(full_name) > 100:
        errors.append("Name must be 100 characters or fewer.")
    if student_id and not re.fullmatch(r"[A-Za-z0-9]{5,15}", student_id):
        errors.append("Student ID must be 5-15 letters or numbers.")
    phone_error = _check_phone(phone)
    if phone_error:
        errors.append(phone_error)
    if email and (len(email) > 254 or not EMAIL_PATTERN.match(email)):
        errors.append("Email address is not valid.")
    if len(bank_name) > 50:
        errors.append("Bank name must be 50 characters or fewer.")
    if bank_account and not re.fullmatch(r"[0-9]{6,20}", re.sub(r"[\s-]", "", bank_account)):
        errors.append("Bank account number must be 6-20 digits.")
    if bank_account and not bank_name:
        errors.append("Please enter the bank name for this account number.")
    return errors


def validate_qr_upload(filename, file_bytes):
    """Check an uploaded QR picture: PNG or JPG, at most 2 MB, and really an image."""
    if not filename:
        return ["Please choose a picture to upload."]
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in QR_ALLOWED_EXTENSIONS:
        return ["QR code must be a PNG or JPG picture."]
    if len(file_bytes) > QR_MAX_BYTES:
        return ["QR code picture must be 2 MB or smaller."]
    # Check the file's first bytes, so a renamed non-image file is rejected
    is_png = file_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    is_jpg = file_bytes.startswith(b"\xff\xd8\xff")
    if not (is_png or is_jpg):
        return ["The file is not a valid PNG or JPG picture."]
    return []


def validate_receipt_upload(filename, file_bytes):
    """Check an optional receipt: PNG, JPG or PDF, at most 5 MB. No file chosen is fine."""
    if not filename:
        return []
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in RECEIPT_ALLOWED_EXTENSIONS:
        return ["Receipt must be a PNG, JPG or PDF file."]
    if len(file_bytes) > RECEIPT_MAX_BYTES:
        return ["Receipt must be 5 MB or smaller."]
    is_png = file_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    is_jpg = file_bytes.startswith(b"\xff\xd8\xff")
    is_pdf = file_bytes.startswith(b"%PDF")
    if not (is_png or is_jpg or is_pdf):
        return ["The receipt is not a valid PNG, JPG or PDF file."]
    return []
