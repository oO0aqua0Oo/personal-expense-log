"""Main Flask app: page routes.  Shared file – each member adds their own routes."""
from flask import Flask, render_template

import db

app = Flask(__name__)


@app.route("/")
def home():
    return render_template("home.html")


# TODO (Aqil):   /add and /edit/<id>   routes for the expense form
# TODO (Ahmed):  /expenses             list page with filters
#                /delete/<id>          delete after confirmation
# TODO (Mohammed): /summary            totals, average daily spend, bar chart


if __name__ == "__main__":
    db.init_db()
    app.run(debug=True)
