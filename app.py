"""Main Flask app: page routes.  Shared file – each member adds their own routes."""
import os
import uuid
from datetime import date

from flask import (Flask, abort, flash, g, redirect, render_template, request, send_from_directory, session,
                   url_for)

import auth
import balance
import db
import splitbill
from auth import login_required
from constants import (
    CATEGORIES,
    DATABASE_FILE,
    INCOME_SOURCES,
    PAYMENT_METHODS,
    QR_MAX_BYTES,
    QR_UPLOAD_FOLDER,
    RECEIPT_MAX_BYTES,
    RECEIPT_UPLOAD_FOLDER,
    RECURRING_OPTIONS,
    SECURITY_QUESTIONS,
)
from validation import (
    validate_expense,
    validate_expense_details,
    validate_income,
    validate_new_password,
    validate_profile,
    validate_qr_upload,
    validate_receipt_upload,
    validate_registration,
)

app = Flask(__name__)
# Sessions (who is logged in) and flash() messages are kept in a signed cookie,
# so Flask needs a secret key. The default is only for running on our own computers.
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-secret-key")
app.config["DATABASE"] = DATABASE_FILE  # the tests change this to a temporary file
app.config["QR_FOLDER"] = os.path.join(app.root_path, QR_UPLOAD_FOLDER)  # the tests change this too
app.config["RECEIPT_FOLDER"] = os.path.join(app.root_path, RECEIPT_UPLOAD_FOLDER)  # and this
app.config["MAX_CONTENT_LENGTH"] = RECEIPT_MAX_BYTES + 1024 * 1024  # refuse very large uploads early


@app.before_request
def load_logged_in_user():
    """Before every page, look up who is logged in (None if nobody)."""
    user_id = session.get("user_id")
    g.user = db.get_user(user_id, db_file=app.config["DATABASE"]) if user_id else None


@app.route("/")
def home():
    overview = owing = None
    if g.user:
        overview = balance.month_overview(g.user["id"], db_file=app.config["DATABASE"])
        owing = owing_totals()
    return render_template("home.html", overview=overview, owing=owing)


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
    flash("That file is too big. QR pictures can be up to 2 MB and receipts up to 5 MB.", "error")
    if request.path.startswith("/profile"):
        return redirect(url_for("profile"))
    return redirect(request.path)  # back to the form (opened again with GET)


@app.route("/pay/<username>")
@login_required
def pay(username):
    """'Pay me back' page for splitting bills: shows a user's bank details and QR."""
    person = db.get_user_by_username(username, db_file=app.config["DATABASE"])
    if person is None:
        abort(404)
    return render_template("pay.html", person=person)


# ------------------------------------------------------------ receipts ----

def read_receipt():
    """The receipt chosen in the form, if any. Returns (errors, upload) where upload is
    (file_bytes, extension) or None when no file was chosen."""
    uploaded = request.files.get("receipt")
    if not uploaded or not uploaded.filename:
        return [], None
    file_bytes = uploaded.read()
    errors = validate_receipt_upload(uploaded.filename, file_bytes)
    if errors:
        return errors, None
    return [], (file_bytes, uploaded.filename.rsplit(".", 1)[-1].lower())


def save_receipt_file(upload, prefix):
    """Write an uploaded receipt under our own random name (like the QR) and return the name."""
    file_bytes, extension = upload
    filename = f"{prefix}_{uuid.uuid4().hex}.{extension}"
    os.makedirs(app.config["RECEIPT_FOLDER"], exist_ok=True)
    with open(os.path.join(app.config["RECEIPT_FOLDER"], filename), "wb") as file:
        file.write(file_bytes)
    return filename


def delete_receipt_file(filename):
    if filename:
        path = os.path.join(app.config["RECEIPT_FOLDER"], filename)
        if os.path.isfile(path):
            os.remove(path)


def update_receipt(old_filename, upload, remove, prefix):
    """Work out the receipt file name after an edit: a new upload replaces the old file,
    ticking "Remove receipt" deletes it, otherwise the old one is kept."""
    if upload:
        delete_receipt_file(old_filename)
        return save_receipt_file(upload, prefix)
    if remove:
        delete_receipt_file(old_filename)
        return ""
    return old_filename


RECEIPT_AGAIN = "Please choose the receipt file again (browsers forget it when the form has errors)."


@app.route("/receipts/expense/<int:expense_id>")
@login_required
def expense_receipt(expense_id):
    """Open an expense's receipt. Only its owner can."""
    expense = db.get_expense(g.user["id"], expense_id, db_file=app.config["DATABASE"])
    if expense is None or not expense["receipt_filename"]:
        abort(404)
    return send_from_directory(app.config["RECEIPT_FOLDER"], expense["receipt_filename"])


@app.route("/receipts/bill/<int:bill_id>")
@login_required
def bill_receipt(bill_id):
    """Open a bill's receipt: for the person who made the bill, and for people in it (by phone)."""
    bill = db.get_bill(g.user["id"], bill_id, db_file=app.config["DATABASE"]) or db.get_shared_bill(
        bill_id, splitbill.phone_key(g.user["phone"]), g.user["id"], db_file=app.config["DATABASE"])
    if bill is None or not bill["receipt_filename"]:
        abort(404)
    return send_from_directory(app.config["RECEIPT_FOLDER"], bill["receipt_filename"])


# ------------------------------------------------------------ expenses ----

def read_expense_form():
    """Return what the user typed in expense_form.html as a dict."""
    return {
        "date": request.form.get("date", ""),
        "amount": request.form.get("amount", ""),
        "category": request.form.get("category", ""),
        "note": request.form.get("note", "").strip(),
        "payment_method": request.form.get("payment_method", ""),
        "merchant": request.form.get("merchant", "").strip(),
        "recurring": request.form.get("recurring", "No"),
    }


def check_expense_form(expense):
    """All the checks for the Add/Edit Expense form."""
    return (validate_expense(expense["date"], expense["amount"], expense["category"])
            + validate_expense_details(expense["payment_method"], expense["merchant"], expense["recurring"]))


def save_fields(expense):
    """The form values in the order db.add_expense / db.update_expense expect after the ids."""
    return dict(date=expense["date"], amount=expense["amount"], category=expense["category"],
                note=expense["note"], payment_method=expense["payment_method"],
                merchant=expense["merchant"], recurring=expense["recurring"])


def render_expense_form(page_title, expense, errors, expense_id=None):
    return render_template(
        "expense_form.html",
        page_title=page_title,
        expense=expense,
        expense_id=expense_id,
        categories=CATEGORIES,
        payment_methods=PAYMENT_METHODS,
        recurring_options=RECURRING_OPTIONS,
        errors=errors,
    )


@app.route("/add", methods=["GET", "POST"])
@login_required
def add_expense():
    """Show the empty form (GET), or check and save what the user typed (POST)."""
    errors = []
    expense = {"date": date.today().isoformat(), "amount": "", "category": "", "note": "",
               "payment_method": "", "merchant": "", "recurring": "No"}

    if request.method == "POST":
        expense = read_expense_form()
        receipt_errors, upload = read_receipt()
        errors = check_expense_form(expense) + receipt_errors
        if errors and upload:
            errors.append(RECEIPT_AGAIN)
        if not errors:
            expense_id = db.add_expense(g.user["id"], **save_fields(expense), db_file=app.config["DATABASE"])
            if upload:
                db.set_expense_receipt(g.user["id"], expense_id, save_receipt_file(upload, f"user{g.user['id']}"),
                                       db_file=app.config["DATABASE"])
            flash("Expense added.")
            return redirect(url_for("expenses"))

    return render_expense_form("Add Expense", expense, errors)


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
    bill = db.bills_by_expense(g.user["id"], db_file=app.config["DATABASE"]).get(expense_id)
    if bill:
        # this expense is your share of a split bill, so change the bill instead
        flash("This expense is your share of a split bill. Edit the bill to change it.")
        return redirect(url_for("edit_bill", bill_id=bill["id"]))
    expense["amount"] = f"{expense['amount']:.2f}"  # show 12.5 as 12.50

    if request.method == "POST":
        old_receipt = expense["receipt_filename"]
        expense = read_expense_form()
        expense["receipt_filename"] = old_receipt
        receipt_errors, upload = read_receipt()
        errors = check_expense_form(expense) + receipt_errors
        if errors and upload:
            errors.append(RECEIPT_AGAIN)
        if not errors:
            db.update_expense(g.user["id"], expense_id, **save_fields(expense), db_file=app.config["DATABASE"])
            new_receipt = update_receipt(old_receipt, upload, request.form.get("remove_receipt") == "yes",
                                         f"user{g.user['id']}")
            db.set_expense_receipt(g.user["id"], expense_id, new_receipt, db_file=app.config["DATABASE"])
            flash("Expense updated.")
            return redirect(url_for("expenses"))

    return render_expense_form("Edit Expense", expense, errors, expense_id=expense_id)


@app.route("/expenses")
@login_required
def expenses():
    """Simple list of this user's expenses, newest first, with Edit links.

    TODO (Ahmed): add the category / month / date-range filters and Delete here.
    """
    rows = db.list_expenses(g.user["id"], db_file=app.config["DATABASE"])
    from_bills = db.bills_by_expense(g.user["id"], db_file=app.config["DATABASE"])
    for row in rows:
        row["bill"] = from_bills.get(row["id"])
    return render_template("expenses.html", expenses=rows,
                           total=round(sum(row["amount"] for row in rows), 2))


# -------------------------------------------------------------- income ----

def read_income_form():
    """Return what the user typed in income_form.html as a dict."""
    return {
        "date": request.form.get("date", ""),
        "amount": request.form.get("amount", ""),
        "source": request.form.get("source", ""),
        "note": request.form.get("note", "").strip(),
    }


def render_income_form(page_title, income, errors):
    return render_template(
        "income_form.html", page_title=page_title, income=income, sources=INCOME_SOURCES, errors=errors
    )


@app.route("/income")
@login_required
def income_list():
    """All of the user's income, newest first, with this month's total."""
    first_day, last_day = balance.month_range(date.today())
    records = db.list_income(g.user["id"], db_file=app.config["DATABASE"])
    month_total = db.total_income(g.user["id"], first_day.isoformat(), last_day.isoformat(),
                                  db_file=app.config["DATABASE"])
    return render_template("income_list.html", records=records, month_total=month_total,
                           month_name=date.today().strftime("%B %Y"))


@app.route("/income/add", methods=["GET", "POST"])
@login_required
def add_income():
    errors = []
    income = {"date": date.today().isoformat(), "amount": "", "source": "", "note": ""}
    if request.method == "POST":
        income = read_income_form()
        errors = validate_income(income["date"], income["amount"], income["source"])
        if not errors:
            db.add_income(g.user["id"], income["date"], income["amount"], income["source"], income["note"],
                          db_file=app.config["DATABASE"])
            flash("Income added.")
            return redirect(url_for("income_list"))
    return render_income_form("Add Income", income, errors)


@app.route("/income/edit/<int:income_id>", methods=["GET", "POST"])
@login_required
def edit_income(income_id):
    errors = []
    income = db.get_income(g.user["id"], income_id, db_file=app.config["DATABASE"])
    if income is None:
        abort(404)
    income["amount"] = f"{income['amount']:.2f}"
    if request.method == "POST":
        income = read_income_form()
        errors = validate_income(income["date"], income["amount"], income["source"])
        if not errors:
            db.update_income(g.user["id"], income_id, income["date"], income["amount"], income["source"],
                             income["note"], db_file=app.config["DATABASE"])
            flash("Income updated.")
            return redirect(url_for("income_list"))
    return render_income_form("Edit Income", income, errors)


@app.route("/income/delete/<int:income_id>", methods=["GET", "POST"])
@login_required
def delete_income(income_id):
    """GET shows 'Are you sure?'; POST deletes."""
    income = db.get_income(g.user["id"], income_id, db_file=app.config["DATABASE"])
    if income is None:
        abort(404)
    if request.method == "POST":
        db.delete_income(g.user["id"], income_id, db_file=app.config["DATABASE"])
        flash("Income deleted.")
        return redirect(url_for("income_list"))
    return render_template("income_delete.html", income=income)


# ---------------------------------------------------------- split bill ----

def owing_totals():
    """How much friends owe the logged-in user, and how much the user owes others (for Home and Owing pages)."""
    owed_to_me = db.list_owed_to_me(g.user["id"], db_file=app.config["DATABASE"])
    i_owe = db.list_i_owe(g.user["id"], splitbill.phone_key(g.user["phone"]), db_file=app.config["DATABASE"])
    return {
        "owed_to_me": owed_to_me,
        "i_owe": i_owe,
        "owed_to_me_total": round(sum(s["amount"] for s in owed_to_me), 2),
        "i_owe_total": round(sum(s["amount"] for s in i_owe), 2),
    }


@app.route("/bills")
@login_required
def bills():
    return render_template("bills.html", bills=db.list_bills(g.user["id"], db_file=app.config["DATABASE"]))


@app.route("/bills/new", methods=["GET", "POST"])
@login_required
def new_bill():
    errors = []
    form = {"date": date.today().isoformat(), "split_method": "equal", "include_me": "yes"}
    if request.method == "POST":
        form = request.form.to_dict()
        errors, bill = splitbill.build_bill(form, owner_phone=g.user["phone"])
        receipt_errors, upload = read_receipt()
        errors += receipt_errors
        if errors and upload:
            errors.append(RECEIPT_AGAIN)
        if not errors:
            expense_id = None
            if bill["include_me"] and bill["my_share"] > 0:
                # Your own share is a real expense, so it is added to your expenses automatically
                expense_id = db.add_expense(
                    g.user["id"], bill["date"], bill["my_share"], bill["category"],
                    note=f"Split bill: {bill['title']}", payment_method=bill["payment_method"],
                    merchant=bill["merchant"], db_file=app.config["DATABASE"],
                )
            bill_id = db.add_bill(
                g.user["id"], bill["title"], bill["date"], bill["total"], bill["split_method"],
                bill["my_share"], bill["people"], note=bill["note"], expense_id=expense_id,
                merchant=bill["merchant"], db_file=app.config["DATABASE"],
            )
            if upload:
                db.set_bill_receipt(g.user["id"], bill_id, save_receipt_file(upload, f"user{g.user['id']}"),
                                    db_file=app.config["DATABASE"])
            flash("Bill saved. Now send each person their share through WhatsApp.")
            return redirect(url_for("bill_detail", bill_id=bill_id))
    return render_bill_form("Split a bill", form, errors)


def render_bill_form(page_title, form, errors, bill_id=None, receipt=""):
    return render_template("bill_form.html", page_title=page_title, form=form, errors=errors, bill_id=bill_id,
                           receipt=receipt,
                           categories=CATEGORIES, payment_methods=PAYMENT_METHODS, rows=range(splitbill.MAX_PEOPLE))


def bill_to_form(bill):
    """Turn a saved bill back into the values the bill form shows, for editing."""
    form = {"title": bill["title"], "date": bill["date"], "total": f"{bill['total_amount']:.2f}",
            "split_method": bill["split_method"], "note": bill["note"], "merchant": bill["merchant"],
            "include_me": "yes" if bill["owner_share"] > 0 else "",
            "my_share": f"{bill['owner_share']:.2f}" if bill["owner_share"] > 0 else ""}
    if bill["expense_id"]:
        expense = db.get_expense(g.user["id"], bill["expense_id"], db_file=app.config["DATABASE"])
        if expense:
            form["category"] = expense["category"]
            form["payment_method"] = expense["payment_method"]
    for i, share in enumerate(bill["shares"]):
        form[f"name_{i}"] = share["name"]
        form[f"phone_{i}"] = share["phone"]
        form[f"amount_{i}"] = f"{share['amount']:.2f}"
    return form


@app.route("/bills/<int:bill_id>/edit", methods=["GET", "POST"])
@login_required
def edit_bill(bill_id):
    """Change a bill. People who already paid stay Paid if their amount did not change."""
    saved = db.get_bill(g.user["id"], bill_id, db_file=app.config["DATABASE"])
    if saved is None:
        abort(404)
    errors = []
    form = bill_to_form(saved)
    if request.method == "POST":
        form = request.form.to_dict()
        errors, bill = splitbill.build_bill(form, owner_phone=g.user["phone"])
        receipt_errors, upload = read_receipt()
        errors += receipt_errors
        if errors and upload:
            errors.append(RECEIPT_AGAIN)
        if not errors:
            expense_id = saved["expense_id"]
            my_share = bill["my_share"] if bill["include_me"] else 0.0
            if my_share > 0 and expense_id:
                # keep your own expense in step with your new share
                old = db.get_expense(g.user["id"], expense_id, db_file=app.config["DATABASE"]) or {}
                db.update_expense(
                    g.user["id"], expense_id, bill["date"], my_share, bill["category"],
                    note=f"Split bill: {bill['title']}", payment_method=bill["payment_method"],
                    merchant=bill["merchant"], recurring=old.get("recurring", "No"),
                    db_file=app.config["DATABASE"],
                )
            elif my_share > 0:
                expense_id = db.add_expense(
                    g.user["id"], bill["date"], my_share, bill["category"],
                    note=f"Split bill: {bill['title']}", payment_method=bill["payment_method"],
                    merchant=bill["merchant"], db_file=app.config["DATABASE"],
                )
            elif expense_id:
                db.delete_expense(g.user["id"], expense_id, db_file=app.config["DATABASE"])
                expense_id = None
            db.update_bill(
                g.user["id"], bill_id, bill["title"], bill["date"], bill["total"], bill["split_method"],
                my_share, bill["people"], note=bill["note"], expense_id=expense_id,
                merchant=bill["merchant"], db_file=app.config["DATABASE"],
            )
            new_receipt = update_receipt(saved["receipt_filename"], upload,
                                         request.form.get("remove_receipt") == "yes", f"user{g.user['id']}")
            db.set_bill_receipt(g.user["id"], bill_id, new_receipt, db_file=app.config["DATABASE"])
            flash("Bill updated. If someone's amount changed, send them the new WhatsApp message.")
            return redirect(url_for("bill_detail", bill_id=bill_id))
    return render_bill_form("Edit bill", form, errors, bill_id=bill_id, receipt=saved["receipt_filename"])


@app.route("/bills/<int:bill_id>")
@login_required
def bill_detail(bill_id):
    bill = db.get_bill(g.user["id"], bill_id, db_file=app.config["DATABASE"])
    if bill is None:
        abort(404)
    for share in bill["shares"]:
        message = splitbill.whatsapp_message(g.user, bill, share)
        share["message"] = message
        share["whatsapp_link"] = splitbill.whatsapp_link(share["phone"], message)
    return render_template("bill_detail.html", bill=bill)


@app.route("/bills/<int:bill_id>/shares/<int:share_id>/paid", methods=["POST"])
@login_required
def mark_share(bill_id, share_id):
    paid = request.form.get("paid") == "yes"
    if not db.set_share_paid(g.user["id"], share_id, paid, date.today().isoformat(), db_file=app.config["DATABASE"]):
        abort(404)
    flash("Marked as paid." if paid else "Marked as unpaid.")
    back = request.form.get("back")
    return redirect(auth.safe_next_url(back) if back else url_for("bill_detail", bill_id=bill_id))


@app.route("/bills/<int:bill_id>/delete", methods=["GET", "POST"])
@login_required
def delete_bill(bill_id):
    """GET shows 'Are you sure?'; POST deletes the bill (and the expense made for your share)."""
    bill = db.get_bill(g.user["id"], bill_id, db_file=app.config["DATABASE"])
    if bill is None:
        abort(404)
    if request.method == "POST":
        db.delete_bill(g.user["id"], bill_id, db_file=app.config["DATABASE"])
        delete_receipt_file(bill["receipt_filename"])
        if bill["expense_id"]:
            expense = db.get_expense(g.user["id"], bill["expense_id"], db_file=app.config["DATABASE"])
            if expense:
                delete_receipt_file(expense["receipt_filename"])
            db.delete_expense(g.user["id"], bill["expense_id"], db_file=app.config["DATABASE"])
        flash("Bill deleted.")
        return redirect(url_for("bills"))
    return render_template("bill_delete.html", bill=bill)


@app.route("/shared/<int:bill_id>")
@login_required
def shared_bill(bill_id):
    """Read-only view of a bill another user made that includes my phone number."""
    bill = db.get_shared_bill(bill_id, splitbill.phone_key(g.user["phone"]), g.user["id"],
                              db_file=app.config["DATABASE"])
    if bill is None:
        abort(404)
    return render_template("shared_bill.html", bill=bill)


@app.route("/owing")
@login_required
def owing():
    return render_template("owing.html", owing=owing_totals())


# TODO (Ahmed):  filters on /expenses (category, month, date range)   (use @login_required and g.user["id"])
#                /delete/<id>          delete after confirmation (also call delete_receipt_file(expense["receipt_filename"]))
# TODO (Mohammed): /summary            totals, average daily spend, bar chart  (same)


if __name__ == "__main__":
    db.init_db(app.config["DATABASE"])
    app.run(debug=True)
