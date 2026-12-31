"""Split bill logic: dividing a bill, checking the form, and building WhatsApp messages.  Owner: Aqil Lutfi

People in a bill are identified by PHONE NUMBER (not user id), because you always
know a friend's phone number and WhatsApp needs it anyway. If that friend is also a
registered user, the app finds their bills by matching the phone on their profile.
"""
import re
from urllib.parse import quote

from constants import CATEGORIES, PAYMENT_METHODS
from validation import _check_amount, _check_date, _check_phone

MAX_PEOPLE = 8  # rows shown on the New Bill form (besides you)


def phone_key(phone):
    """Turn any way of writing a Malaysian phone number into one standard form for matching and WhatsApp.

    "012-345 6789", "0123456789", "+60123456789" and "60123456789" all become "60123456789".
    """
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("0"):
        digits = "6" + digits  # 012... -> 6012... (Malaysia's country code is 60)
    return digits


def to_cents(amount):
    return int(round(float(amount) * 100))


def split_equally(total, people_count, include_me):
    """Split `total` equally. Returns (my_share, [each friend's share]).

    Money is worked out in cents so nothing is lost to rounding. Any leftover cent goes to
    you if you're in the split, otherwise to the first friend. E.g. RM 50 between 3 people:
    16.68 (you) + 16.66 + 16.66.
    """
    total_cents = to_cents(total)
    ways = people_count + (1 if include_me else 0)
    base, leftover = divmod(total_cents, ways)
    friend_cents = [base] * people_count
    if include_me:
        my_cents = base + leftover
    else:
        my_cents = 0
        friend_cents[0] += leftover
    return my_cents / 100, [cents / 100 for cents in friend_cents]


def read_people(form):
    """The filled-in rows of the New Bill form. A row with no name and no phone is ignored."""
    people = []
    for i in range(MAX_PEOPLE):
        name = (form.get(f"name_{i}") or "").strip()
        phone = (form.get(f"phone_{i}") or "").strip()
        amount = (form.get(f"amount_{i}") or "").strip()
        if name or phone or amount:
            people.append({"row": i + 1, "name": name, "phone": phone, "amount_text": amount})
    return people


def build_bill(form, owner_phone=""):
    """Check the New/Edit Bill form and work out everyone's share.

    owner_phone is the logged-in user's phone: they can't add themselves as a
    person (they tick "Include me in the split" instead).
    Returns (errors, bill). `bill` is only complete when there are no errors.
    """
    errors = []
    title = (form.get("title") or "").strip()
    date_text = form.get("date") or ""
    total_text = form.get("total") or ""
    split_method = form.get("split_method") or "equal"
    include_me = form.get("include_me") == "yes"
    category = form.get("category") or ""
    payment_method = form.get("payment_method") or ""
    merchant = (form.get("merchant") or "").strip()
    people = read_people(form)

    if not title:
        errors.append("Bill title is required.")
    elif len(title) > 60:
        errors.append("Bill title must be 60 characters or fewer.")
    if len(merchant) > 60:
        errors.append("Merchant must be 60 characters or fewer.")
    for error in (_check_date(date_text), _check_amount(total_text)):
        if error:
            errors.append(error.replace("Amount", "Total"))
    if split_method not in ("equal", "custom"):
        errors.append("Please choose how to split the bill.")
    if include_me:
        if category not in CATEGORIES:
            errors.append("Please choose a category for your share.")
        if payment_method not in PAYMENT_METHODS:
            errors.append("Please choose how you paid.")

    if not people:
        errors.append("Add at least one person to split with.")
    seen_phones = set()
    my_key = phone_key(owner_phone) if owner_phone else ""
    for person in people:
        label = f"Person {person['row']}"
        if not person["name"]:
            errors.append(f"{label}: name is required.")
        phone_error = _check_phone(person["phone"])
        if phone_error:
            errors.append(f"{label}: {phone_error}")
        else:
            key = phone_key(person["phone"])
            if my_key and key == my_key:
                errors.append(f"{label}: that's your own phone number. Tick \"Include me in the split\" instead.")
            elif key in seen_phones:
                errors.append(f"{label}: this phone number is already in the bill.")
            seen_phones.add(key)
            person["phone_key"] = key

    bill = {"title": title, "date": date_text, "total": total_text, "split_method": split_method,
            "include_me": include_me, "category": category, "payment_method": payment_method, "merchant": merchant,
            "note": (form.get("note") or "").strip(), "people": people, "my_share": 0.0}
    if errors:
        return errors, bill

    total = round(float(total_text), 2)
    bill["total"] = total
    if split_method == "equal":
        my_share, shares = split_equally(total, len(people), include_me)
        bill["my_share"] = my_share
        for person, share in zip(people, shares):
            person["amount"] = share
    else:
        cents = 0
        for person in people:
            error = _check_amount(person["amount_text"])
            if error:
                errors.append(f"Person {person['row']}: {error}")
            else:
                person["amount"] = round(float(person["amount_text"]), 2)
                cents += to_cents(person["amount"])
        if include_me:
            my_text = form.get("my_share") or ""
            error = _check_amount(my_text)
            if error:
                errors.append("Your share: " + error)
            else:
                bill["my_share"] = round(float(my_text), 2)
                cents += to_cents(bill["my_share"])
        if not errors and cents != to_cents(total):
            errors.append(f"The shares add up to RM {cents / 100:.2f}, but the total is RM {total:.2f}.")
    return errors, bill


def whatsapp_message(owner, bill, share):
    """The text sent to a friend, asking them to pay their share."""
    owner_name = owner.get("full_name") or owner.get("username")
    lines = [
        f"Hi {share['name']}!",
        f"Your share for *{bill['title']}* ({bill['date']}) is *RM {share['amount']:.2f}*.",
        f"(Total bill: RM {bill['total_amount']:.2f})",
        "",
    ]
    if owner.get("bank_account"):
        lines.append(f"Please pay {owner_name}: {owner.get('bank_name')} {owner.get('bank_account')}.")
    else:
        lines.append(f"Please pay {owner_name}.")
    if owner.get("qr_filename"):
        lines.append("You can also scan the QR code I'm sending.")
    lines.append("Thank you!")
    return "\n".join(lines)


def whatsapp_link(phone, message):
    """A link that opens WhatsApp with the message already typed in."""
    return f"https://wa.me/{phone_key(phone)}?text={quote(message)}"
