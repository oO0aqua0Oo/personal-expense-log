# Personal Expense Log

MMU Mini IT Project – a web app, run locally, that lets students record expenses in RM and see their spending per category.

## Team and module owners

| Member | Owns | Files |
|---|---|---|
| Aqil Lutfi | Database, add/edit forms, input validation, user accounts and profile | `db.py`, `validation.py`, `auth.py`, `templates/expense_form.html`, account and profile templates |
| Ahmed Mohamed Elhebir | Expense list, filters, delete with confirmation | `templates/expense_list.html`, list/delete routes in `app.py` |
| Mohammed Mansour | Summary calculations, HTML/CSS bar chart | `summary.py`, `templates/summary.html` |

Everyone writes unit tests for their own module in `tests/`.

## How to run

```
python -m venv venv
venv\Scripts\activate          (Windows)
source venv/bin/activate       (Mac/Linux)
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser.

## User accounts

| Page | What it does |
|---|---|
| `/register` | Create an account: username, phone number (required, for WhatsApp), password, security question |
| `/login`, Sign out | Log in / out (sign out is a POST button in the navigation bar) |
| `/forgot-password` | Username → answer security question → set a new password |
| `/change-password` | Change password while logged in |
| `/profile` | Name, student ID, phone, email, bank details, payment QR picture |
| `/pay/<username>` | "Pay me back" page for splitting bills (logged-in users only) |
| `/expenses` | Simple list of your expenses (newest first, total, Edit links; split-bill expenses show what friends still owe) |
| `/shared/<id>` | Read-only view of a bill someone else made that includes your phone (click it under "You owe") |
| `/receipts/expense/<id>`, `/receipts/bill/<id>` | Open an uploaded receipt (only the owner, and people in the bill, can) |
| `/income` | List, add, edit and delete income (allowance, scholarship, part-time pay...) |
| `/` (Home) | This month's income, expenses, balance, days left and daily allowance |
| `/bills`, `/bills/new` | Split a bill equally or by custom amounts; your share is added to your expenses |
| `/bills/<id>` | Send each person's share through WhatsApp, share/download your QR, mark paid |
| `/bills/<id>/edit` | Change a bill; your expense is updated too, and people who paid stay paid if their amount is unchanged |
| `/owing` | Who owes you, and what you owe other users |

Uploaded QR pictures are saved in `static/uploads/qr/` (not uploaded to GitHub).

## How to run the tests

```
python -m unittest discover tests
```

## Agreed rules (do not change without telling the group)

- Database: SQLite file `expenses.db`, tables `users`, `expenses` and `income`
- `expenses` columns: `id` (integer, auto), `user_id` (owner, from `users`), `date` (text, `YYYY-MM-DD`), `amount` (real, 2 decimal places), `category` (text), `note` (text, may be empty), `payment_method` (one of `PAYMENT_METHODS`), `merchant` (optional), `recurring` (`No` / `Weekly` / `Monthly`), `created_at` (filled in automatically), `receipt_filename` (optional)
- `income` columns: `id`, `user_id`, `date`, `amount`, `source` (one of `INCOME_SOURCES`), `note`
- Monthly balance and daily allowance are worked out in `balance.py` (shown on the Home page)
- `bills` columns: `id`, `owner_id` (who paid), `title`, `date`, `total_amount`, `split_method` (`equal`/`custom`), `owner_share`, `expense_id` (the expense made for the owner's share), `note`, `merchant` (optional), `created_at`, `receipt_filename` (optional)
- `bill_shares` columns: `id`, `bill_id`, `name`, `phone`, `phone_key` (standard form for matching, e.g. `60123456789`), `amount`, `status` (`Unpaid`/`Paid`), `paid_date`
- Receipts (PNG, JPG or PDF, up to 5 MB) are optional on expenses and bills. They are saved in `uploads/receipts/` (not in `static/`, so they aren't public) and that folder is not uploaded to GitHub.
- You can't add your own phone number as a person in your bill (tick "Include me in the split" instead).
- An expense made for your share of a bill is changed by editing the bill, so the two always match.
- People in a bill are identified by **phone number**, not user id. A registered user sees bills that include them on the Owing page, matched by the phone on their profile.
- `users` columns: `id`, `username` (unique), `password_hash`, `security_question`, `security_answer_hash`, `full_name`, `student_id`, `phone`, `email`, `bank_name`, `bank_account`, `qr_filename`
- **Each user only sees their own expenses.** Every expense function in `db.py` takes `user_id` first, e.g. `db.list_expenses(g.user["id"], category="Food")`
- Pages that need a logged-in user use `@login_required` (from `auth.py`); inside them, `g.user` is the logged-in user
- Passwords and security answers are only ever stored hashed (see `auth.py`)
- Categories come only from `CATEGORIES` in `constants.py` – never type them out again elsewhere
- Average daily spend = total ÷ number of calendar days in the period, counting both the start and end dates

## Git workflow

1. `git pull` before you start working
2. Work on your own branch: `git checkout -b aqil-forms` (use your name + feature)
3. Commit small, clear changes: `git commit -m "Add amount validation"`
4. Push your branch and open a Pull Request; another member checks it before merging into `main`
5. Never commit `expenses.db` or the `venv` folder (already in `.gitignore`)
