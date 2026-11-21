"""Підписані токени листів: відписка від категорії (90 днів) і підтвердження адреси (3 дні).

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


# Токен відписки людини від однієї категорії.
def unsubscribe_token(user_id, category):
    return signing.dumps({"u": user_id, "c": category}, salt=UNSUBSCRIBE_SALT)


# Розбирає токен відписки; None, якщо підпис неправильний або минув термін.
def read_unsubscribe(token):
    try:
        data = signing.loads(token, salt=UNSUBSCRIBE_SALT, max_age=UNSUBSCRIBE_MAX_AGE)
        return int(data["u"]), str(data["c"])
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return None


# Токен підтвердження нової адреси (діє 3 дні).
def confirm_token(user_id, email):
    fingerprint = signing.Signer(salt=CONFIRM_ADDRESS_SALT).signature(email.lower())
    return signing.dumps({"u": user_id, "a": fingerprint}, salt=CONFIRM_SALT)


# Розбирає токен підтвердження; None, якщо підпис неправильний або минув термін.
def read_confirm(token):
    try:
        data = signing.loads(token, salt=CONFIRM_SALT, max_age=CONFIRM_MAX_AGE)
        return int(data["u"]), str(data["a"])
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return None


# Звіряє відбиток з поточною адресою, підтримуючи ротацію ключа підпису.
def matches_address(email, fingerprint):
    if not email:
        return False
    try:
        signing.Signer(salt=CONFIRM_ADDRESS_SALT).unsign(f"{email.lower()}:{fingerprint}")
    except signing.BadSignature:
        return False
    return True
