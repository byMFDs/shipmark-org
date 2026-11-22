"""Community models: boards, threads, replies (three levels), pictures, votes, notifications.

Community: boards, threads, replies (three levels), images, upvotes.

Nothing is ever hard-deleted by a normal action. An author's delete wipes the text for real and sets `deleted_at`;
a moderator's removal sets `status = removed` and keeps the text for appeals (the image files go at once).
`score` and `reply_count` are denormalized: changed with F() in the same transaction as the vote or reply,
and repaired by `manage.py community_daily`.
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from accounts.models import User
from moderation.visibility import banned

from . import limits, stickers


class TestDataSet(models.Model):
    """The id of the private test set and the position in the local corpus."""
    name = models.SlugField(max_length=60, unique=True)
    seed = models.IntegerField(default=7)
    profile_cursor = models.PositiveIntegerField(default=0)
    thread_cursor = models.PositiveIntegerField(default=0)


class TestDataRun(models.Model):
    """A separate explicit generator run, saved for the report."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dataset = models.ForeignKey(TestDataSet, on_delete=models.CASCADE, related_name="runs")
    mode = models.CharField(max_length=20)
    created_at = models.DateTimeField(default=timezone.now)


class TestDataObject(models.Model):
    """A registry of exact IDs; name prefixes do not decide whether something belongs to the set."""
    run = models.ForeignKey(TestDataRun, on_delete=models.CASCADE, related_name="records")
    model_label = models.CharField(max_length=100)
    object_id = models.PositiveBigIntegerField()

    # Each registered object appears in the test registry only once.
    class Meta:
        constraints = [models.UniqueConstraint(fields=["model_label", "object_id"], name="test_data_object_once")]


class TestDataFile(models.Model):
    """Generator files with checksums and a retry-delete queue."""
    run = models.ForeignKey(TestDataRun, on_delete=models.CASCADE, related_name="files")
    name = models.CharField(max_length=300, unique=True)
    sha256 = models.CharField(max_length=64)
    pending_delete = models.BooleanField(default=False)


def visible_author(queryset, field="author"):
    """Rows whose author is not suspended and not banned.

    Rows whose author (at the `field` path) is not suspended or banned. A deleted account (NULL) stays visible."""
    return queryset.filter(
        Q(**{f"{field}__isnull": True}) | Q(**{f"{field}__is_suspended": False})).filter(~banned(field))


class Board(models.Model):
    """A community board."""
    slug = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=200, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True, help_text=_("Inactive boards and their threads are hidden."))

    # Boards are listed by their order.
    class Meta:
        ordering = ["order", "id"]

    # Return the board name.
    def __str__(self):
        return self.name

    # The board name in the current language.
    @property
    def display_name(self):
        return gettext(self.name) if self.name else ""

    # The board description in the current language.
    @property
    def display_description(self):
        return gettext(self.description) if self.description else ""

    # The public address of the board.
    def get_absolute_url(self):
        return reverse("community:board", args=[self.slug])


class ThreadQuerySet(models.QuerySet):
    """Queries for threads."""
    def public(self):
        """Threads everyone can read.

        What everyone may read: published or locked, on an active board, the author not hidden.
        A thread its author deleted stays only while it has replies (shown as "[deleted]")."""
        queryset = self.filter(status__in=Thread.PUBLIC_STATES, board__is_active=True)
        return visible_author(queryset.exclude(deleted_at__isnull=False, reply_count=0))


class Thread(models.Model):
    """A thread on a board."""
    # Thread states: published, locked or removed.
    class Status(models.TextChoices):
        PUBLISHED = "published", _("Published")
        LOCKED = "locked", _("Locked")  # readable; only moderators reply
        REMOVED = "removed", _("Removed")  # by a moderator; only the author and moderators see it

    PUBLIC_STATES = (Status.PUBLISHED, Status.LOCKED)

    board = models.ForeignKey(Board, on_delete=models.PROTECT, related_name="threads")
    # NULL after the author deleted their account: the thread stays, shown as "[deleted]".
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="community_threads",
    )
    title = models.CharField(max_length=limits.MAX_TITLE)
    slug = models.SlugField(max_length=60)  # for readable URLs only; the id finds the thread
    body = models.TextField(max_length=limits.MAX_THREAD_BODY, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PUBLISHED, db_index=True)
    pinned = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    edited_at = models.DateTimeField(null=True, blank=True)  # only set by an edit after the silent window
    last_activity_at = models.DateTimeField(default=timezone.now)
    score = models.IntegerField(default=0)
    reply_count = models.PositiveIntegerField(default=0)  # replies that are published and not deleted
    deleted_at = models.DateTimeField(null=True, blank=True)  # by the author; the body is wiped
    removed_reason = models.TextField(blank=True, default="")
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )
    lock_reason = models.TextField(blank=True, default="")

    objects = ThreadQuerySet.as_manager()

    # Newest first, with indexes for the list pages.
    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["status", "-created_at"], name="thread_status_new"),
            models.Index(fields=["board", "status", "-last_activity_at"], name="thread_board_active"),
            models.Index(fields=["status", "-score"], name="thread_status_top"),
        ]

    # Return the thread title.
    def __str__(self):
        return self.title

    # Build a slug from the title before the first save.
    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)[:60].strip("-") or "thread"
        super().save(*args, **kwargs)

    # The public address of the thread.
    def get_absolute_url(self):
        return reverse("community:thread", args=[self.pk, self.slug])

    # Whether the author deleted the thread.
    @property
    def is_deleted(self):
        return self.deleted_at is not None

    # Whether moderators locked the thread.
    @property
    def is_locked(self):
        return self.status == self.Status.LOCKED

    # Whether moderators removed the thread.
    @property
    def is_removed(self):
        return self.status == self.Status.REMOVED

    # The thread text as safe HTML.
    @property
    def body_html(self):
        from .rendering import render_thread_body

        return render_thread_body(self.body)


class Reply(models.Model):
    """A reply in a thread (nested up to three levels)."""
    # Reply states: published or removed.
    class Status(models.TextChoices):
        PUBLISHED = "published", _("Published")
        REMOVED = "removed", _("Removed")

    thread = models.ForeignKey(Thread, on_delete=models.CASCADE, related_name="replies")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="children")
    # The top-level reply of this branch (NULL for a top-level reply): a page of the tree loads in one query.
    root = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    depth = models.PositiveSmallIntegerField(default=1)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="community_replies",
    )
    body = models.TextField(max_length=limits.MAX_REPLY_BODY, blank=True)
    sticker_key = models.CharField(max_length=40, blank=True, default="")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PUBLISHED)
    score = models.IntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)
    edited_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    removed_reason = models.TextField(blank=True, default="")
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )

    # Oldest first, with an index for the reply tree and the nesting rules.
    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["thread", "root", "created_at"], name="reply_thread_tree")]
        constraints = [
            models.CheckConstraint(condition=Q(depth__gte=1) & Q(depth__lte=limits.MAX_DEPTH), name="reply_depth_1_to_3"),
        ]

    # A short label: the reply number and the thread title.
    def __str__(self):
        return f"#{self.pk} · {self.thread.title}"[:200]

    # The thread address with an anchor to this reply.
    def get_absolute_url(self):
        return f"{self.thread.get_absolute_url()}#r{self.pk}"

    # Whether the author deleted the reply.
    @property
    def is_deleted(self):
        return self.deleted_at is not None

    # Whether moderators removed the reply.
    @property
    def is_removed(self):
        return self.status == self.Status.REMOVED

    @property
    def is_alive(self):
        """A published and not deleted reply.

        Published and not deleted: it counts in `reply_count`, accepts votes, replies and edits."""
        return self.status == self.Status.PUBLISHED and self.deleted_at is None

    # The reply text as safe HTML.
    @property
    def body_html(self):
        from .rendering import render_reply_body

        return render_reply_body(self.body)

    # The label of an old sticker key (always empty now).
    @property
    def sticker_label(self):
        return stickers.label(self.sticker_key)


# A random picture path inside a year/month folder.
def _dated(folder):
    now = timezone.now()
    return f"community/{now:%Y}/{now:%m}/{folder}{uuid.uuid4().hex}.webp"


def image_path(instance, filename):
    """A random file name for a picture.

    Random name: the uploaded file name is never used."""
    return _dated("")


# A random path for a picture thumbnail.
def thumb_path(instance, filename):
    return _dated("t/")


class CommunityImage(models.Model):
    """A post picture: a display copy and a thumbnail, both WebP.

    A picture on a thread or a reply: a display copy (longest side 1600) and a 640 thumbnail, both WebP,
    re-encoded by projects.images (no metadata). The files are deleted with the row (community/signals.py)."""

    thread = models.ForeignKey(Thread, null=True, blank=True, on_delete=models.CASCADE, related_name="images")
    reply = models.ForeignKey(Reply, null=True, blank=True, on_delete=models.CASCADE, related_name="images")
    uploader = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="community_images",
    )
    image = models.ImageField(upload_to=image_path, width_field="width", height_field="height")
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    thumb = models.ImageField(upload_to=thumb_path, width_field="thumb_width", height_field="thumb_height")
    thumb_width = models.PositiveIntegerField(default=0)
    thumb_height = models.PositiveIntegerField(default=0)
    alt = models.CharField(max_length=limits.MAX_ALT, blank=True)
    order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    # Pictures keep their order and belong to exactly one post.
    class Meta:
        ordering = ["order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(thread__isnull=False) & Q(reply__isnull=True)) | (Q(thread__isnull=True) & Q(reply__isnull=False)),
                name="community_image_one_target",
            ),
        ]

    # Return the picture file name.
    def __str__(self):
        return self.image.name


class Vote(models.Model):
    """An upvote (there are no downvotes).

    An upvote. There are no downvotes. Not shown in the admin: nobody browses who voted for what."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="community_votes")
    thread = models.ForeignKey(Thread, null=True, blank=True, on_delete=models.CASCADE, related_name="votes")
    reply = models.ForeignKey(Reply, null=True, blank=True, on_delete=models.CASCADE, related_name="votes")
    created_at = models.DateTimeField(auto_now_add=True)

    # A vote belongs to exactly one thread or one reply, once per person.
    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(Q(thread__isnull=False) & Q(reply__isnull=True)) | (Q(thread__isnull=True) & Q(reply__isnull=False)),
                name="community_vote_one_target",
            ),
            models.UniqueConstraint(fields=["user", "thread"], condition=Q(thread__isnull=False), name="one_vote_per_thread"),
            models.UniqueConstraint(fields=["user", "reply"], condition=Q(reply__isnull=False), name="one_vote_per_reply"),
        ]

    # A short label: who voted for which post.
    def __str__(self):
        return f"{self.user_id} -> {'thread' if self.thread_id else 'reply'} {self.thread_id or self.reply_id}"


class ReplyNotificationQuerySet(models.QuerySet):
    """Queries for notifications."""
    def visible(self):
        """Only notifications about replies that can still be read.

        Only about replies that can still be read: published, not deleted, in a public thread, by an author
        who is not hidden. A notification about a reply that was removed later simply stops showing."""
        return visible_author(self.filter(
            reply__status=Reply.Status.PUBLISHED, reply__deleted_at__isnull=True,
            reply__thread__status__in=Thread.PUBLIC_STATES, reply__thread__board__is_active=True,
        ), "reply__author")


class ReplyNotification(models.Model):
    """An in-app "someone replied to you" notification (no email).

    In-app only (no email): "someone replied to your thread / your reply". One per recipient and reply."""

    # Notification kinds: a reply to your thread or to your reply.
    class Kind(models.TextChoices):
        THREAD = "thread", _("Reply to your thread")
        REPLY = "reply", _("Reply to your reply")

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="community_notifications",
    )
    reply = models.ForeignKey(Reply, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    objects = ReplyNotificationQuerySet.as_manager()

    # Newest first, with an index for the inbox.
    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["recipient", "-created_at"], name="notification_inbox")]
        constraints = [
            models.UniqueConstraint(fields=["recipient", "reply"], name="one_notification_per_reply"),
        ]

    # A short label: recipient, kind and reply.
    def __str__(self):
        return f"{self.recipient_id}: {self.kind} {self.reply_id}"



# ---------- Admin proxies for hand-made test data (community/admin_testdata.py) ----------
# No tables: the same rows as User, Thread and Reply. Each admin lists only rows in the test-data registry.

class TestAccount(User):
    """A test account in the admin's "Test data" section."""
    # Test users shown in the admin's "Test data" section.
    class Meta:
        proxy = True
        verbose_name = _("test user")
        verbose_name_plural = _("test users")


class TestThread(Thread):
    """A test thread in the admin's "Test data" section."""
    # Test threads shown in the admin's "Test data" section.
    class Meta:
        proxy = True
        verbose_name = _("test thread")
        verbose_name_plural = _("test threads")


class TestReply(Reply):
    """A test reply in the admin's "Test data" section."""
    # Test replies shown in the admin's "Test data" section.
    class Meta:
        proxy = True
        verbose_name = _("test reply")
        verbose_name_plural = _("test replies")
