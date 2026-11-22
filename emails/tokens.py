"""Signed email tokens: unsubscribing from a category (90 days) and confirming an address (3 days).

Signed with SECRET_KEY (django.core.signing), each kind with its own salt, so a token of one kind is never accepted
as another. A changed character makes the signature fail: the views answer with a plain "not valid" page.
"""
from datetime import timedelta

from django.core import signing

UNSUBSCRIBE_SALT = "emails.unsubscribe.v2"
CONFIRM_SALT = "emails.confirm.v2"
CONFIRM_ADDRESS_SALT = "emails.confirm.address"
UNSUBSCRIBE_MAX_AGE = timedelta(days=90)
CONFIRM_MAX_AGE = timedelta(days=3)


# A token that unsubscribes a person from one category.
def unsubscribe_token(user_id, category):
    return signing.dumps({"u": user_id, "c": category}, salt=UNSUBSCRIBE_SALT)


# Parse an unsubscribe token; None if the signature is wrong or it expired.
def read_unsubscribe(token):
    try:
        data = signing.loads(token, salt=UNSUBSCRIBE_SALT, max_age=UNSUBSCRIBE_MAX_AGE)
        return int(data["u"]), str(data["c"])
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return None


# A token confirming a new address (valid 3 days).
def confirm_token(user_id, email):
    fingerprint = signing.Signer(salt=CONFIRM_ADDRESS_SALT).signature(email.lower())
    return signing.dumps({"u": user_id, "a": fingerprint}, salt=CONFIRM_SALT)


# Parse a confirmation token; None if the signature is wrong or it expired.
def read_confirm(token):
    try:
        data = signing.loads(token, salt=CONFIRM_SALT, max_age=CONFIRM_MAX_AGE)
        return int(data["u"]), str(data["a"])
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return None


# Compare the fingerprint with the current address, supporting signing key rotation.
def matches_address(email, fingerprint):
    if not email:
        return False
    try:
        signing.Signer(salt=CONFIRM_ADDRESS_SALT).unsign(f"{email.lower()}:{fingerprint}")
    except signing.BadSignature:
        return False
    return True
