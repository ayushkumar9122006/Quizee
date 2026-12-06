"""Rules for new passwords (sign-up and "Forgot password"). The app shows the same rules while typing
(frontend/src/services/passwordPolicy.js reads the same list: frontend/src/data/common-passwords.json).

Existing passwords keep working; the rules apply only when a password is set."""
import json
import os
import re
from typing import Optional

_DATA = json.load(open(os.path.join(os.path.dirname(__file__), "common_passwords.json")))
COMMON = set(_DATA["passwords"])
COMMON_WORDS = set(_DATA["words"])
MIN_LEN = 8


def password_problem(password: str, email: Optional[str] = None, name: Optional[str] = None) -> Optional[str]:
    """None when the password is allowed, else the message to show."""
    pw = password or ""
    low = pw.lower()
    if len(pw) < MIN_LEN:
        return f"You cannot use this password: use at least {MIN_LEN} characters."
    if len(pw) > 100:
        return "You cannot use this password: use at most 100 characters."
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "You cannot use this password: use at least one letter and one number."
    letters = re.sub(r"[^a-z]", "", low)
    if low in COMMON or letters in COMMON_WORDS or len(set(low)) <= 2:
        return "You cannot use this password: it is too common and easy to guess. Please choose another."
    local = (email or "").split("@")[0].lower()
    local_letters = re.sub(r"[^a-z]", "", local)
    if (len(local) >= 4 and local in low) or (len(local_letters) >= 4 and letters == local_letters):
        return "You cannot use this password: it is too close to your email. Please choose another."
    for part in re.split(r"\s+", (name or "").lower()):
        if len(part) >= 4 and letters == part:
            return "You cannot use this password: it is too close to your name. Please choose another."
    return None
