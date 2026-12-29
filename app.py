"""Main Flask app: page routes.  Shared file – each member adds their own routes."""
import os
from datetime import date

from flask import Flask, abort, flash, redirect, render_template, request, url_for

import db
from constants import CATEGORIES, DATABASE_FILE
from validation import validate_expense

app = Flask(__name__)
# flash() keeps its message in a signed cookie, so Flask needs a secret key.
# The default is only for running on our own computers.
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-secret-key")
app.config["DATABASE"] = DATABASE_FILE  # the tests change this to a temporary file


@app.route("/")
def home():
    return render_template("home.html")


def read_expense_form():
    """Return what the user typed in expense_form.html as a dict."""
    return {
        "date": request.form.get("date", ""),
        "amount": request.form.get("amount", ""),
        "category": request.form.get("category", ""),
        "note": request.form.get("note", "").strip(),
    }


@app.route("/add", methods=["GET", "POST"])
def add_expense():
    """Show the empty form (GET), or check and save what the user typed (POST)."""
    errors = []
    expense = {"date": date.today().isoformat(), "amount": "", "category": "", "note": ""}

    if request.method == "POST":
        expense = read_expense_form()
        errors = validate_expense(expense["date"], expense["amount"], expense["category"])
        if not errors:
            db.add_expense(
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
def edit_expense(expense_id):
    """Show the form filled with a saved expense (GET), or check and save the changes (POST)."""
    errors = []
    expense = db.get_expense(expense_id, db_file=app.config["DATABASE"])
    if expense is None:
        abort(404)
    expense["amount"] = f"{expense['amount']:.2f}"  # show 12.5 as 12.50

    if request.method == "POST":
        expense = read_expense_form()
        errors = validate_expense(expense["date"], expense["amount"], expense["category"])
        if not errors:
            db.update_expense(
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


# TODO (Ahmed):  /expenses             list page with filters
#                /delete/<id>          delete after confirmation
# TODO (Mohammed): /summary            totals, average daily spend, bar chart


if __name__ == "__main__":
    db.init_db(app.config["DATABASE"])
    app.run(debug=True)
