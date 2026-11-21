"""Підписані токени листів: відписка від категорії (без терміну) і підтвердження адреси (3 дні).

Signed with SECRET_KEY (django.core.signing), each kind with its own salt, so a token of one kind is never accepted
as another. A changed character makes the signature fail: the views answer with a plain "not valid" page.
"""
from datetime import timedelta

from django.core import signing

UNSUBSCRIBE_SALT = "emails.unsubscribe.v1"
CONFIRM_SALT = "emails.confirm.v1"
CONFIRM_MAX_AGE = timedelta(days=3)


# Токен відписки людини від однієї категорії.
def unsubscribe_token(user_id, category):
    return signing.Signer(salt=UNSUBSCRIBE_SALT).sign_object({"u": user_id, "c": category}, compress=False)


# Розбирає токен відписки; None, якщо підпис неправильний.
def read_unsubscribe(token):
    try:
        data = signing.Signer(salt=UNSUBSCRIBE_SALT).unsign_object(token)
        return int(data["u"]), str(data["c"])
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return None


# Токен підтвердження нової адреси (діє 3 дні).
def confirm_token(user_id, email):
    return signing.TimestampSigner(salt=CONFIRM_SALT).sign_object({"u": user_id, "e": email}, compress=False)


# Розбирає токен підтвердження; None, якщо підпис неправильний або минув термін.
def read_confirm(token):
    try:
        data = signing.TimestampSigner(salt=CONFIRM_SALT).unsign_object(token, max_age=CONFIRM_MAX_AGE)
        return int(data["u"]), str(data["e"])
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return None
