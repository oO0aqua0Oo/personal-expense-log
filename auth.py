"""Login helpers.  Owner: Aqil Lutfi

Passwords and security answers are never saved as plain text. They are
"hashed": scrambled one way, so even someone who opens expenses.db cannot
read them. To check a login we hash what was typed and compare.
"""
from functools import wraps

from flask import g, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


def hash_password(password):
    return generate_password_hash(password)


def check_password(password_hash, password):
    return check_password_hash(password_hash, password or "")


def _normalise_answer(answer):
    """'  Kuala   Lumpur ' and 'kuala lumpur' count as the same answer."""
    return " ".join((answer or "").lower().split())


def hash_answer(answer):
    return generate_password_hash(_normalise_answer(answer))


def check_answer(answer_hash, answer):
    return check_password_hash(answer_hash, _normalise_answer(answer))


def log_in(user_id):
    session.clear()  # start a fresh session so an old one can't be reused
    session["user_id"] = user_id


def log_out():
    session.clear()


def login_required(view):
    """Put @login_required above a route to make it need a logged-in user.

    Inside the route, g.user is the logged-in user (a dict from db.get_user).
    """
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def safe_next_url(next_url):
    """Only follow ?next= to a page on this site (never to another website)."""
    if next_url and next_url.startswith("/") and not next_url.startswith("//"):
        return next_url
    return url_for("home")
