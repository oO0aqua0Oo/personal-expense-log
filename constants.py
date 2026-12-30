"""Shared values used by every module. Change only after agreeing as a group."""

CATEGORIES = ["Food", "Transport", "Printing", "Books", "Entertainment", "Other"]

DATE_FORMAT = "%Y-%m-%d"  # dates are stored as text like 2027-01-31

DATABASE_FILE = "expenses.db"

# Questions a user can pick from when they register, for "Forgot password"
SECURITY_QUESTIONS = [
    "What was the name of your first school?",
    "What is your favourite food?",
    "In which city were you born?",
    "What was the name of your first pet?",
    "What is your mother's maiden name?",
]

# Uploaded payment QR pictures
QR_UPLOAD_FOLDER = "static/uploads/qr"  # relative to the project folder
QR_ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}
QR_MAX_BYTES = 2 * 1024 * 1024  # 2 MB
