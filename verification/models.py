"""Моделі перевірок: репозиторії, домени, аптайм, блокування."""
from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


# Репозиторій GitHub, що пройшов перевірку «Repo owner».
class RepoLink(models.Model):
    """Репозиторій GitHub, що пройшов перевірку «Repo owner».

    A GitHub repository that passed the Repo owner check for a project.

    Rows exist only for repositories that passed: not a fork, and owned by the user or holding the
    project's verification file. A failed check is
    never stored, so nobody can block someone else's repository by claiming it (internal project notes section 2).
    A passed link earns the mark unless it waits for a review (`review_state`).
    """

    # Перелічує стани ручного розгляду репозиторію.
    class Review(models.TextChoices):
        CLEAR = "", "Clear"
        NEEDS_REVIEW = "needs_review", "Needs review"  # a fact in review_reasons; staff decides
        NEEDS_RECHECK = "needs_recheck", "Needs re-check"  # passed under older rules; checked again
        APPROVED = "approved", "Approved"  # staff looked at the reasons and approved

    project = models.OneToOneField("projects.Project", on_delete=models.CASCADE, related_name="repo_link")
    repo_full_name = models.CharField(max_length=140)  # as GitHub spells it: "owner/repo"
    github_repo_id = models.BigIntegerField(unique=True)  # does not change when the repo is renamed
    # The account that owns the repository on GitHub. Changes only on a transfer. Empty: not backfilled yet.
    github_owner_id = models.BigIntegerField(null=True, blank=True)
    is_owner = models.BooleanField(default=False)  # a personal, non-fork repo owned by the user
    token_file_found = models.BooleanField(default=False)  # the project's .shipmark-verify file is in it
    user_commit_count = models.PositiveIntegerField(default=0)
    total_commit_count = models.PositiveIntegerField(null=True, blank=True)
    first_commit_at = models.DateTimeField(null=True, blank=True)
    last_commit_at = models.DateTimeField(null=True, blank=True)
    repo_created_at = models.DateTimeField(null=True, blank=True)  # on GitHub
    homepage = models.CharField(max_length=200, blank=True)  # the repository's "Website" field on GitHub
    root_commit_sha = models.CharField(max_length=40, blank=True, db_index=True)  # oldest commit, default branch
    root_commit_at = models.DateTimeField(null=True, blank=True)  # its author date, as written in the commit
    active_weeks = models.PositiveIntegerField(null=True, blank=True)  # None: GitHub statistics not ready yet
    stats_checked_at = models.DateTimeField(null=True, blank=True)
    review_state = models.CharField(max_length=16, choices=Review.choices, default="", blank=True, db_index=True)
    review_reasons = models.JSONField(default=list, blank=True)  # codes from verification/repo.py
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    checked_at = models.DateTimeField()  # latest successful check
    # First successful check. A failed check deletes the row, so this is when the current Authored began.
    earned_at = models.DateTimeField(default=timezone.now)

    # Описує порядок полів і обмеження.
    class Meta:
        constraints = [
            # GitHub names are case-insensitive: Octo/Repo and octo/repo are the same repository.
            models.UniqueConstraint(Lower("repo_full_name"), name="unique_repolink_name_ci"),
        ]

    # Повертає читабельну назву запису.
    def __str__(self):
        return self.repo_full_name

    # Чи посилання зараз дає марку.
    @property
    def is_verified(self):
        """Чи посилання зараз дає марку.

        Earns Repo owner: the repository passed and is not waiting for a review or re-check."""
        return (self.is_owner or self.token_file_found) and self.review_state in (self.Review.CLEAR, self.Review.APPROVED)


# Доказ, що власник контролює домен проєкту.
class DomainVerification(models.Model):
    """Доказ, що власник контролює домен проєкту.

    Proof that the project owner controls the domain of the project's live URL (the Live hallmark).

    One row per project + domain, with its own random token. A new domain gets a new row and token,
    so tokens are never reused. Only verified rows block the domain for other projects.
    """

    # Розрізняє підтвердження через DNS і meta.
    class Method(models.TextChoices):
        DNS = "dns", "DNS TXT"
        META = "meta", "Meta tag"

    # Перелічує стани перевірки.
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"  # created, not proven yet
        VERIFIED = "verified", "Verified"
        FAILED = "failed", "Failed"  # was verified, a later check did not find the token

    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="domain_verifications")
    domain = models.CharField(max_length=253)  # exact host, lowercase, punycode: "www.example.com"
    domain_key = models.CharField(max_length=253)  # for comparison, without "www.": "example.com"
    method = models.CharField(max_length=4, choices=Method.choices, default=Method.DNS)
    token = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    verified_at = models.DateTimeField(null=True, blank=True)  # first success
    last_confirmed_at = models.DateTimeField(null=True, blank=True)  # latest success
    last_checked_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=40, blank=True)  # error code from verification/domain.py

    # Описує порядок полів і обмеження.
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["project", "domain_key"], name="unique_domain_per_project"),
            # One verified domain, one project. Partial unique index: works on SQLite and PostgreSQL.
            models.UniqueConstraint(
                fields=["domain_key"], condition=models.Q(status="verified"), name="unique_verified_domain",
            ),
        ]

    # Повертає читабельну назву запису.
    def __str__(self):
        return f"{self.domain} ({self.status})"


# Один запит до сайту Live-проєкту (зберігається 90 днів).
class UptimeCheck(models.Model):
    """Один запит до сайту Live-проєкту (зберігається 90 днів).

    One request to a Live project's URL (the Steady hallmark). Kept for 90 days.

    Written only by `check_uptime`, at most once per project per 3 hours (verification/uptime.py).
    """

    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="uptime_checks")
    checked_at = models.DateTimeField()
    ok = models.BooleanField()  # an HTTP answer with status < 400
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)  # None: no HTTP answer at all
    response_ms = models.PositiveIntegerField(null=True, blank=True)
    error = models.CharField(max_length=40, blank=True)  # FetchError code when there was no answer

    # Описує порядок полів і обмеження.
    class Meta:
        indexes = [
            models.Index(fields=["project", "checked_at"], name="uptime_project_time"),
            models.Index(fields=["checked_at"], name="uptime_time"),  # pruning
        ]

    # Повертає читабельну назву запису.
    def __str__(self):
        return f"{self.project_id} {self.checked_at:%Y-%m-%d %H:%M} {'ok' if self.ok else 'down'}"


# Репозиторій або домен, який більше не може отримати марку.
class Block(models.Model):
    """Репозиторій або домен, який більше не може отримати марку.

    A repository or domain staff decided must not earn a mark again (review queue in the admin).

    Repositories are blocked by GitHub repo id (a rename does not escape it), domains by domain_key.
    """

    # Розрізняє блокування репозиторію й домену.
    class Kind(models.TextChoices):
        REPO = "repo", "Repository"
        DOMAIN = "domain", "Domain"

    kind = models.CharField(max_length=6, choices=Kind.choices)
    value = models.CharField(max_length=253)  # repo id as text, or domain_key
    label = models.CharField(max_length=253, blank=True)  # readable: "owner/name" or the domain
    reason = models.CharField(max_length=200, blank=True)  # internal note, never shown to the user
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    # Описує порядок полів і обмеження.
    class Meta:
        constraints = [models.UniqueConstraint(fields=["kind", "value"], name="unique_block")]

    # Повертає читабельну назву запису.
    def __str__(self):
        return f"{self.kind}: {self.label or self.value}"

    # Перевіряє блокування за ідентифікатором репозиторію.
    @classmethod
    def repo_blocked(cls, repo_id):
        return cls.objects.filter(kind=cls.Kind.REPO, value=str(repo_id)).exists()

    # Перевіряє блокування за ключем домену.
    @classmethod
    def domain_blocked(cls, key):
        return cls.objects.filter(kind=cls.Kind.DOMAIN, value=key).exists()


# Черга розгляду в адмінці (ті самі рядки, що RepoLink).
class RepoReview(RepoLink):
    """Черга розгляду в адмінці (ті самі рядки, що RepoLink).

    The admin review queue: repo links waiting for a review or a re-check (same rows as RepoLink)."""

    # Описує порядок полів і обмеження.
    class Meta:
        proxy = True
        verbose_name = "repository review"
        verbose_name_plural = "review queue"
