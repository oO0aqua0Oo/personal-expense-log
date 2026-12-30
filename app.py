"""Main Flask app: page routes.  Shared file – each member adds their own routes."""
import os
import uuid
from datetime import date

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

import auth
import db
from auth import login_required
from constants import (
    CATEGORIES,
    DATABASE_FILE,
    QR_MAX_BYTES,
    QR_UPLOAD_FOLDER,
    SECURITY_QUESTIONS,
)
from validation import (
    validate_expense,
    validate_new_password,
    validate_profile,
    validate_qr_upload,
    validate_registration,
)

app = Flask(__name__)
# Sessions (who is logged in) and flash() messages are kept in a signed cookie,
# so Flask needs a secret key. The default is only for running on our own computers.
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-secret-key")
app.config["DATABASE"] = DATABASE_FILE  # the tests change this to a temporary file
app.config["QR_FOLDER"] = os.path.join(app.root_path, QR_UPLOAD_FOLDER)  # the tests change this too
app.config["MAX_CONTENT_LENGTH"] = QR_MAX_BYTES + 1024 * 1024  # refuse very large uploads early


@app.before_request
def load_logged_in_user():
    """Before every page, look up who is logged in (None if nobody)."""
    user_id = session.get("user_id")
    g.user = db.get_user(user_id, db_file=app.config["DATABASE"]) if user_id else None


@app.route("/")
def home():
    return render_template("home.html")


# ------------------------------------------------------------ accounts ----

@app.route("/register", methods=["GET", "POST"])
def register():
    errors = []
    form = {"username": "", "phone": "", "security_question": ""}

    if request.method == "POST":
        form = {
            "username": request.form.get("username", "").strip(),
            "phone": request.form.get("phone", "").strip(),
            "security_question": request.form.get("security_question", ""),
        }
        password = request.form.get("password", "")
        answer = request.form.get("security_answer", "")
        errors = validate_registration(
            form["username"], password, request.form.get("confirm_password", ""),
            form["security_question"], answer, form["phone"],
        )
        if not errors:
            user_id = db.add_user(
                form["username"],
                auth.hash_password(password),
                form["security_question"],
                auth.hash_answer(answer),
                phone=form["phone"],
                db_file=app.config["DATABASE"],
            )
            if user_id is None:
                errors = ["That username is already taken."]
            else:
                auth.log_in(user_id)
                flash("Account created. Add your details below.")
                return redirect(url_for("profile"))

    return render_template("register.html", form=form, questions=SECURITY_QUESTIONS, errors=errors)


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        user = db.get_user_by_username(username, db_file=app.config["DATABASE"])
        # Same message whether the username or the password is wrong,
        # so nobody can use this page to find out which usernames exist.
        if user is None or not auth.check_password(user["password_hash"], request.form.get("password")):
            error = "Incorrect username or password."
        else:
            auth.log_in(user["id"])
            flash(f"Welcome back, {user['username']}!")
            return redirect(auth.safe_next_url(request.args.get("next")))
    return render_template("login.html", username=username, error=error)


@app.route("/logout", methods=["POST"])  # POST, so a link on another site can't log you out
def logout():
    auth.log_out()
    flash("You have signed out.")
    return redirect(url_for("login"))


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    """Step 1: enter your username.  Step 2: answer your security question and set a new password."""
    errors = []
    user = None

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        user = db.get_user_by_username(username, db_file=app.config["DATABASE"])
        if user is None:
            errors = ["No account found with that username."]
        elif request.form.get("step") == "reset":
            if not auth.check_answer(user["security_answer_hash"], request.form.get("security_answer")):
                errors = ["The answer to your security question is incorrect."]
            else:
                new_password = request.form.get("new_password", "")
                errors = validate_new_password(new_password, request.form.get("confirm_password", ""))
                if not errors:
                    db.update_password(user["id"], auth.hash_password(new_password), db_file=app.config["DATABASE"])
                    flash("Your password has been reset. Please log in.")
                    return redirect(url_for("login"))

    return render_template("forgot_password.html", user=user, errors=errors)


@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    errors = []
    if request.method == "POST":
        new_password = request.form.get("new_password", "")
        if not auth.check_password(g.user["password_hash"], request.form.get("current_password")):
            errors = ["Your current password is incorrect."]
        else:
            errors = validate_new_password(new_password, request.form.get("confirm_password", ""))
            if not errors and auth.check_password(g.user["password_hash"], new_password):
                errors = ["The new password must be different from your current one."]
        if not errors:
            db.update_password(g.user["id"], auth.hash_password(new_password), db_file=app.config["DATABASE"])
            flash("Your password has been changed.")
            return redirect(url_for("profile"))
    return render_template("change_password.html", errors=errors)


# ------------------------------------------------------------- profile ----

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    errors = []
    details = {field: g.user[field] for field in db.PROFILE_FIELDS}

    if request.method == "POST":
        details = {field: request.form.get(field, "").strip() for field in db.PROFILE_FIELDS}
        errors = validate_profile(details)
        if not errors:
            db.update_profile(g.user["id"], details, db_file=app.config["DATABASE"])
            flash("Profile saved.")
            return redirect(url_for("profile"))

    return render_template("profile.html", details=details, errors=errors)


def _delete_qr_file(filename):
    if filename:
        path = os.path.join(app.config["QR_FOLDER"], filename)
        if os.path.isfile(path):
            os.remove(path)


@app.route("/profile/qr", methods=["POST"])
@login_required
def upload_qr():
    uploaded = request.files.get("qr_code")
    file_bytes = uploaded.read() if uploaded else b""
    errors = validate_qr_upload(uploaded.filename if uploaded else "", file_bytes)
    if errors:
        for error in errors:
            flash(error, "error")
        return redirect(url_for("profile"))

    # Our own random file name, so users can't overwrite each other's files
    # or sneak in a dangerous name like "../app.py".
    extension = uploaded.filename.rsplit(".", 1)[-1].lower()
    new_filename = f"user{g.user['id']}_{uuid.uuid4().hex}.{extension}"
    os.makedirs(app.config["QR_FOLDER"], exist_ok=True)
    with open(os.path.join(app.config["QR_FOLDER"], new_filename), "wb") as file:
        file.write(file_bytes)

    _delete_qr_file(g.user["qr_filename"])  # remove the old picture
    db.update_qr_filename(g.user["id"], new_filename, db_file=app.config["DATABASE"])
    flash("QR code uploaded.")
    return redirect(url_for("profile"))


@app.route("/profile/qr/delete", methods=["POST"])
@login_required
def delete_qr():
    _delete_qr_file(g.user["qr_filename"])
    db.update_qr_filename(g.user["id"], "", db_file=app.config["DATABASE"])
    flash("QR code removed.")
    return redirect(url_for("profile"))


@app.errorhandler(413)
def file_too_large(error):
    flash("QR code picture must be 2 MB or smaller.", "error")
    return redirect(url_for("profile"))


@app.route("/pay/<username>")
@login_required
def pay(username):
    """'Pay me back' page for splitting bills: shows a user's bank details and QR."""
    person = db.get_user_by_username(username, db_file=app.config["DATABASE"])
    if person is None:
        abort(404)
    return render_template("pay.html", person=person)


# ------------------------------------------------------------ expenses ----

def read_expense_form():
    """Return what the user typed in expense_form.html as a dict."""
    return {
        "date": request.form.get("date", ""),
        "amount": request.form.get("amount", ""),
        "category": request.form.get("category", ""),
        "note": request.form.get("note", "").strip(),
    }


@app.route("/add", methods=["GET", "POST"])
@login_required
def add_expense():
    """Show the empty form (GET), or check and save what the user typed (POST)."""
    errors = []
    expense = {"date": date.today().isoformat(), "amount": "", "category": "", "note": ""}

    if request.method == "POST":
        expense = read_expense_form()
        errors = validate_expense(expense["date"], expense["amount"], expense["category"])
        if not errors:
            db.add_expense(
                g.user["id"],
                expense["date"],
                expense["amount"],
                expense["category"],
                expense["note"],
                db_file=app.config["DATABASE"],
            )
            flash("Expense added.")
            return redirect(url_for("home"))  # TODO: go to Ahmed's list page when it exists

    return render_template(
        "expense_form.html",
        page_title="Add Expense",
        expense=expense,
        categories=CATEGORIES,
        errors=errors,
    )


@app.route("/edit/<int:expense_id>", methods=["GET", "POST"])
@login_required
def edit_expense(expense_id):
    """Show the form filled with a saved expense (GET), or check and save the changes (POST).

    Users can only open their own expenses; anyone else's shows 404.
    """
    errors = []
    expense = db.get_expense(g.user["id"], expense_id, db_file=app.config["DATABASE"])
    if expense is None:
        abort(404)
    expense["amount"] = f"{expense['amount']:.2f}"  # show 12.5 as 12.50

    if request.method == "POST":
        expense = read_expense_form()
        errors = validate_expense(expense["date"], expense["amount"], expense["category"])
        if not errors:
            db.update_expense(
                g.user["id"],
                expense_id,
                expense["date"],
                expense["amount"],
                expense["category"],
                expense["note"],
                db_file=app.config["DATABASE"],
            )
            flash("Expense updated.")
            return redirect(url_for("home"))  # TODO: go to Ahmed's list page when it exists

    return render_template(
        "expense_form.html",
        page_title="Edit Expense",
        expense=expense,
        categories=CATEGORIES,
        errors=errors,
    )


# TODO (Ahmed):  /expenses             list page with filters      (use @login_required and g.user["id"])
#                /delete/<id>          delete after confirmation
# TODO (Mohammed): /summary            totals, average daily spend, bar chart  (same)


if __name__ == "__main__":
    db.init_db(app.config["DATABASE"])
    app.run(debug=True)
