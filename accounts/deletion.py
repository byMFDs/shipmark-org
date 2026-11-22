"""Delete an account forever: projects, files, community, support, plus an AuditLog entry.

Account deletion (internal project notes section 12). Irreversible.

Deleting the User row cascades to: projects (with screenshots and their files, build log,
repository link and commit counts, domain verifications, uptime checks, hallmark history, likes on them),
build stories, development times and editorial selections are removed with the projects. Cached sharing PNGs are
removed after commit by the project and user deletion signals. The user's likes and follows,
the GitHub account link and stored email addresses, owner-insight counters, email settings, queued emails and the
digest log. The username is free again afterwards.

Kept, without the person: reports they made (reporter emptied), reports about them or their
projects (the target becomes empty; the readable name stays for moderation), AuditLog entries.

Community (runs whether or not COMMUNITY_ENABLED is on): the person's images are deleted from storage, their
votes are taken back, their threads that nobody else replied to are deleted. Threads other people replied to and
all of the person's replies stay with their text and no author (shown as "[deleted]", no picture, no link).

Support: the person's messages are deleted with their attachment files, also the ones sent while signed out from
the account's email address.

Shipmark Pro: a live subscription is cancelled at the payment provider FIRST (immediately, nothing renews). If the
provider refuses, nothing is deleted (billing.providers.base.ProviderError reaches the view), so nobody keeps being
charged for a deleted account. The subscription rows and the customer link go with the user row; billing events keep
only provider ids and outcomes (no person). The provider keeps its own invoices as the law requires.
"""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Exists, F, OuterRef

from community.images import delete_images
from community.models import Reply, Thread, Vote
from moderation.models import AuditLog, Report
from support.models import SupportMessage


# Remove the person's community posts; return the numbers for the AuditLog.
def _clear_community(user):
    """Remove the person's community posts; return the numbers for the AuditLog.

    Returns the numbers for the AuditLog entry. The rows that stay lose their author when the user row goes
    (SET_NULL)."""
    images = delete_images(uploader=user)
    Thread.objects.filter(pk__in=Vote.objects.filter(user=user, thread__isnull=False).values("thread")).update(score=F("score") - 1)
    Reply.objects.filter(pk__in=Vote.objects.filter(user=user, reply__isnull=False).values("reply")).update(score=F("score") - 1)
    others = Reply.objects.filter(thread=OuterRef("pk")).exclude(author=user)
    lonely = Thread.objects.filter(author=user).filter(~Exists(others))
    deleted_threads = lonely.count()
    for thread in lonely:  # one by one: the rows cascade to their own replies, votes and images
        thread.delete()
    return {
        "community_images_deleted": images,
        "community_threads_deleted": deleted_threads,
        "community_threads_anonymized": Thread.objects.filter(author=user).count(),
        "community_replies_anonymized": Reply.objects.filter(author=user).count(),
    }


# Delete the person's support messages together with their attachments.
def _clear_support(user):
    """Delete the person's support messages together with their attachments.

    Deletes the person's support messages (attachment files go with them, support/signals.py). Returns the count."""
    messages = SupportMessage.objects.filter(user=user)
    if user.email:
        messages = SupportMessage.objects.filter(pk__in=messages.values("pk")) | SupportMessage.objects.filter(
            user__isnull=True, email__iexact=user.email)
    count = 0
    for message in messages.distinct():  # one by one, so every attachment row sends its delete signal
        message.delete()
        count += 1
    return count


# Delete the user and everything they own; return the AuditLog entry.
def delete_account(user):
    """Delete the user and everything they own; return the AuditLog entry.

    Delete `user` and everything they own. Returns the AuditLog entry."""
    from billing.services import cancel_for_deletion

    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=user.pk)
        cancelled = cancel_for_deletion(user)  # A provider error leaves the account in place.
        user_id = user.pk
        project_count = user.projects.count()
        anonymized = Report.objects.filter(reporter=user).update(reporter=None)
        community = _clear_community(user)
        support = _clear_support(user)
        # No username or email in the entry: the account is gone, only the fact that it was deleted stays.
        entry = AuditLog.objects.create(
            actor=None,
            action="account.deleted",
            target_type=user._meta.label_lower,
            target_id=str(user_id),
            target_repr=f"deleted user #{user_id}",
            metadata={"projects_deleted": project_count, "reports_anonymized": anonymized,
                      "support_messages_deleted": support, "subscriptions_cancelled": cancelled, **community},
        )
        user.delete()
    return entry
