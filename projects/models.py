"""Project models: tags, tools, project, screenshots, build log."""
import uuid
from functools import cached_property

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from .rendering import render_user_markdown

MAX_SCREENSHOTS = 4


# A project tag or a profile skill.
class Tag(models.Model):
    """A project tag or a profile skill."""
    name = models.CharField(max_length=30)
    slug = models.SlugField(max_length=40, unique=True, allow_unicode=True)

    # Define record ordering and constraints.
    class Meta:
        ordering = ["name"]

    # Return a readable label for the record.
    def __str__(self):
        return self.name


# The AI tool the project was made with (the owner states it).
class Tool(models.Model):
    """The AI tool the project was made with (the owner states it).

    An AI tool a project was built with. A fixed list (seeded by a migration), edited in the admin."""

    name = models.CharField(max_length=40, unique=True)
    slug = models.SlugField(max_length=40, unique=True)

    # Define record ordering and constraints.
    class Meta:
        ordering = ["name"]

    # Return a readable label for the record.
    def __str__(self):
        return self.name


# A person's project: description, addresses, status, tags, tools.
class Project(models.Model):
    """A person's project: description, addresses, status, tags, tools."""
    # Define the publication states of a project.
    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        PUBLISHED = "published", _("Published")
        HIDDEN = "hidden", _("Hidden")  # set by moderation only (admin)
        REMOVED = "removed", _("Removed")  # by a moderator, with a reason the owner sees; superusers restore or purge

    # Set the units of the self-declared build time.
    class BuildTimeUnit(models.TextChoices):
        HOURS = "hours", _("Hours")
        DAYS = "days", _("Days")

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="projects")
    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=60)  # never changes after creation, so links stay valid
    tagline = models.CharField(max_length=120)
    description = models.TextField(blank=True, max_length=5000)  # markdown
    problem = models.TextField(blank=True, max_length=500)
    ai_usage = models.TextField(blank=True, max_length=1000)
    hardest_part = models.TextField(blank=True, max_length=500)
    build_time = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1)])
    build_time_unit = models.CharField(max_length=5, choices=BuildTimeUnit, blank=True)
    featured_at = models.DateTimeField(null=True, blank=True, editable=False)
    live_url = models.URLField(max_length=200, blank=True)
    repo_full_name = models.CharField(max_length=140, blank=True)  # "owner/repo"
    # Content of the verification file for organisation and team repositories (verification/repo.py).
    # Random, made on first use, unique: never shared with or reused by another project.
    repo_token = models.CharField(max_length=64, null=True, blank=True, unique=True, editable=False)
    tags = models.ManyToManyField(Tag, blank=True, related_name="projects")
    built_with = models.ManyToManyField(Tool, blank=True, related_name="projects")  # self-declared
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    launched_at = models.DateTimeField(null=True, blank=True)
    removed_reason = models.TextField(blank=True, default="", max_length=1000)
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Define record ordering and constraints.
    class Meta:
        indexes = [
            models.Index(fields=["owner", "status"], name="project_owner_status"),
            models.Index(fields=["-featured_at", "-id"], condition=models.Q(status="published", featured_at__isnull=False),
                         name="project_public_featured"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["owner", "slug"], name="unique_project_slug_per_owner"),
            models.CheckConstraint(
                condition=(
                    models.Q(build_time__isnull=True, build_time_unit="")
                    | models.Q(build_time__isnull=False, build_time_unit="hours", build_time__range=(1, 8760))
                    | models.Q(build_time__isnull=False, build_time_unit="days", build_time__range=(1, 365))
                ),
                name="valid_project_build_time",
            ),
        ]
        ordering = ["-launched_at", "-created_at"]

    # Return a readable label for the record.
    def __str__(self):
        return f"{self.owner}/{self.slug}"

    # Check whether the project is published.
    @property
    def is_published(self):
        return self.status == self.Status.PUBLISHED

    # Return the public address of the project.
    def get_absolute_url(self):
        return reverse("projects:detail", args=[self.owner.username, self.slug])

    # Prepare cleaned HTML from the description.
    @property
    def description_html(self):
        return render_user_markdown(self.description)

    # Prepare the filled-in case answers in safe, limited Markdown.
    @property
    def case_sections(self):
        from .rendering import render_log_markdown

        labels = {"problem": _("Problem"), "ai_usage": _("How AI was used"), "hardest_part": _("Hardest part")}
        return [
            (labels[field], render_log_markdown(getattr(self, field), self._meta.get_field(field).max_length))
            for field in labels if getattr(self, field)
        ]

    # The site address, only if it is http(s).
    @property
    def safe_live_url(self):
        """The site address, only if it is http(s).

        Only http(s) links are rendered as links, whatever is stored."""
        return self.live_url if self.live_url.lower().startswith(("http://", "https://")) else ""

    # Build the GitHub address for the saved repository.
    @property
    def repo_url(self):
        return f"https://github.com/{self.repo_full_name}" if self.repo_full_name else ""

    # The project's marks, computed once per request.
    @cached_property
    def hallmarks(self):
        """The project's marks, computed once per request.

        compute_hallmarks() once per instance, so once per request. Delete the attribute to recompute."""
        from .proof import compute_hallmarks  # here: proof imports verification, which refers back to projects
        return compute_hallmarks(self)

    # The first screenshot as the cover.
    @property
    def cover(self):
        """The first screenshot as the cover.

        First screenshot. Uses the prefetch cache when the list view prefetched `screenshots`."""
        shots = list(self.screenshots.all())
        return shots[0] if shots else None


# A slug from the name, unique for the owner.
def unique_slug(owner, name):
    """A slug from the name, unique for the owner.

    A slug from the name, with -2, -3 ... added when this owner already has it."""
    base = slugify(name)[:50].strip("-") or "project"
    taken = set(Project.objects.filter(owner=owner, slug__startswith=base).values_list("slug", flat=True))
    slug, n = base, 2
    while slug in taken:
        slug = f"{base}-{n}"
        n += 1
    return slug


# A random file name for a screenshot.
def screenshot_path(instance, filename):
    """A random file name for a screenshot.

    Random file name: the original name (which the user controls) is never used."""
    return f"screenshots/{uuid.uuid4().hex}.webp"


# Give a thumbnail a random name.
def thumb_path(instance, filename):
    return f"screenshots/thumbs/{uuid.uuid4().hex}.webp"


# A project screenshot (up to four).
class Screenshot(models.Model):
    """A project screenshot (up to four)."""
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="screenshots")
    image = models.ImageField(upload_to=screenshot_path, width_field="width", height_field="height")
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    # A small copy made on save (lists, cards, rows). Empty for rows older than the feature until
    # `manage.py make_thumbs` runs; `list_image` falls back to the full image, so nothing breaks meanwhile.
    thumb = models.ImageField(upload_to=thumb_path, blank=True, width_field="thumb_width", height_field="thumb_height")
    thumb_width = models.PositiveIntegerField(default=0)
    thumb_height = models.PositiveIntegerField(default=0)
    order = models.PositiveSmallIntegerField(default=0)

    # Define record ordering and constraints.
    class Meta:
        ordering = ["order", "id"]

    # Return a readable label for the record.
    def __str__(self):
        return f"{self.project} #{self.order}"

    # Save the image and update the thumbnail if needed.
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.image and not self.thumb:
            self.make_thumb()

    # Create or update the thumbnail.
    def make_thumb(self):
        """Create or update the thumbnail.

        (Re)build the small copy through the storage API. Returns True when it was made."""
        from .images import make_thumbnail  # here: images imports nothing from models, but keep models light

        try:
            with self.image.open("rb") as handle:
                content = make_thumbnail(handle)
        except (OSError, ValueError, SyntaxError):  # a missing or broken file: lists keep using the full image
            return False
        self.thumb.save("thumb.webp", content, save=False)
        super().save(update_fields=["thumb", "thumb_width", "thumb_height"])
        return True

    # The picture for lists: the thumbnail or the full file.
    @property
    def list_image(self):
        """The picture for lists: the thumbnail or the full file.

        The file lists and cards show: the small copy, or the full image while there is none."""
        return self.thumb if self.thumb else self.image

    # Return the image width for lists.
    @property
    def list_width(self):
        return self.thumb_width if self.thumb else self.width

    # Return the image height for lists.
    @property
    def list_height(self):
        return self.thumb_height if self.thumb else self.height


MAX_LOG_LENGTH = 500
LOG_ENTRIES_PER_DAY = 10


# A short public note about a project; one can be the "launch".
class BuildLogEntry(models.Model):
    """A short public note about a project; one can be the "launch".

    A short public update on a project. One entry per project can be the "Launched" milestone."""

    # Tell a launch from an update in the log.
    class Kind(models.TextChoices):
        UPDATE = "update", _("Update")
        LAUNCH = "launch", _("Launched")

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="log_entries")
    text = models.TextField(max_length=MAX_LOG_LENGTH)  # limited markdown
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.UPDATE)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    # Define record ordering and constraints.
    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            # Partial unique index (SQLite and PostgreSQL): at most one launch per project.
            models.UniqueConstraint(fields=["project"], condition=models.Q(kind="launch"), name="one_launch_per_project"),
        ]

    # Return a readable label for the record.
    def __str__(self):
        return f"{self.project} · {self.kind} · {self.created_at:%Y-%m-%d}"

    # Check the type of a log entry.
    @property
    def is_launch(self):
        return self.kind == self.Kind.LAUNCH

    # Prepare cleaned HTML of the log entry.
    @property
    def text_html(self):
        from .rendering import render_log_markdown
        return render_log_markdown(self.text)


# Keep the observation dates of a project's mark.
class HallmarkRecord(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="hallmark_records")
    kind = models.CharField(max_length=10)
    first_earned_at = models.DateTimeField()
    last_confirmed_at = models.DateTimeField()
    lost_at = models.DateTimeField(null=True, blank=True)

    # Guarantee one history record for each pair.
    class Meta:
        ordering = ("kind",)
        constraints = [
            models.UniqueConstraint(fields=["project", "kind"], name="unique_project_hallmark_record"),
        ]
