# Personal Expense Log

MMU Mini IT Project – a web app, run locally, that lets students record expenses in RM and see their spending per category.

## Team and module owners

| Member | Owns | Files |
|---|---|---|
| Aqil Lutfi | Database, add/edit forms, input validation | `db.py`, `validation.py`, `templates/expense_form.html` |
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

## How to run the tests

```
python -m unittest discover tests
```

## Agreed rules (do not change without telling the group)

- Database: SQLite file `expenses.db`, table `expenses`
- Columns: `id` (integer, auto), `date` (text, `YYYY-MM-DD`), `amount` (real, 2 decimal places), `category` (text), `note` (text, may be empty)
- Categories come only from `CATEGORIES` in `constants.py` – never type them out again elsewhere
- Average daily spend = total ÷ number of calendar days in the period, counting both the start and end dates

## Git workflow

1. `git pull` before you start working
2. Work on your own branch: `git checkout -b aqil-forms` (use your name + feature)
3. Commit small, clear changes: `git commit -m "Add amount validation"`
4. Push your branch and open a Pull Request; another member checks it before merging into `main`
5. Never commit `expenses.db` or the `venv` folder (already in `.gitignore`)
