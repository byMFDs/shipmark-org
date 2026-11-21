"""Compute whether stamps are valid from the check facts.

Current hallmarks are computed from facts. HallmarkRecord stores their dates for display (internal project notes section 2).

compute_hallmarks(project) is pure: it reads the project and its related rows and returns
a HallmarkSet. Pages use `project.hallmarks`, which caches the result on the instance, and
instances live for one request, so it is computed once per project per request.

Lists: prefetch "domain_verifications", select "repo_link" and wrap the queryset in
verification.uptime.with_uptime(), then every hallmark is computed without extra queries.
"""
from dataclasses import dataclass
from datetime import datetime

from django.utils import formats
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.utils.translation import ngettext

from verification import domain as domains
from verification import uptime
from verification.models import DomainVerification, RepoLink

HALLMARK_KINDS = ("authored", "live", "steady")

# What each hallmark means, in one or two sentences. Shown next to the large marks.
RULES = {
    "authored": gettext_lazy(
        "The linked public GitHub repository is owned by the project owner's personal GitHub account, or holds this "
        "project's verification file, which needs write access to the repository. Forks never count."
    ),
    "live": gettext_lazy(
        "The project owner proved control of the project's domain with a DNS record or a meta tag. "
        "It is checked again every 30 days and must be confirmed within 35."
    ),
    "steady": gettext_lazy(
        # xgettext:no-python-format
        "Domain verified, and at least 95% of uptime checks succeeded over the last 30 days, "
        "with at least 40 checks."
    ),
}


# One mark: kind, whether earned, the fact.
@dataclass(frozen=True)
class Hallmark:
    """One mark: kind, whether earned, the fact."""
    kind: str
    earned: bool
    reason: str  # one line, already translated: why it is earned, or what is missing
    earned_at: datetime | None = None  # start of the current run, when the facts tell it

    # Return the explanation of the mark's rule.
    @property
    def rule(self):
        return RULES[self.kind]


# Marks in display order, with lookup by kind.
class HallmarkSet(tuple):
    """Marks in display order, with lookup by kind.

    Hallmarks in display order. `hallmarks["live"]` (and `hallmarks.live` in templates) picks one."""

    # Find a mark by kind or index.
    def __getitem__(self, key):
        if isinstance(key, str):
            for item in self:
                if item.kind == key:
                    return item
            raise KeyError(key)
        return super().__getitem__(key)

    # Count the earned marks.
    @property
    def earned_count(self):
        return sum(item.earned for item in self)


# Format the share of successful checks.
def _percent_text(ok, total):
    value = uptime.percent(ok, total)
    return formats.number_format(int(value) if value == int(value) else value)


# The "Repo owner" mark from a verified repository link.
def _authored(project):
    """The "Repo owner" mark from a verified repository link."""
    if not project.repo_full_name:
        return Hallmark("authored", False, _("No repository linked."))
    link = getattr(project, "repo_link", None) if project.pk else None  # reverse 1:1, None when missing
    # A link for another repo name is stale: the project now points at a repository nobody checked.
    if link is None or link.repo_full_name.lower() != project.repo_full_name.lower():
        return Hallmark("authored", False, _("The repository check has not passed yet."))
    if link.review_state == RepoLink.Review.NEEDS_REVIEW:
        return Hallmark("authored", False, _("The repository is waiting for a routine manual review."))
    if link.review_state == RepoLink.Review.NEEDS_RECHECK:
        return Hallmark("authored", False, _("The repository is being checked again under the current rules."))
    if link.is_verified and link.is_owner:
        return Hallmark("authored", True, _("%(repo)s is owned by the project owner's GitHub account.")
                        % {"repo": link.repo_full_name}, link.earned_at)
    if link.is_verified:
        return Hallmark("authored", True, _("%(repo)s holds this project's verification file.")
                        % {"repo": link.repo_full_name}, link.earned_at)
    return Hallmark("authored", False, _("The repository check has not passed yet."))


# The "Domain verified" mark from a confirmed domain.
def _live(project, now):
    """The "Domain verified" mark from a confirmed domain."""
    if not project.live_url:
        return Hallmark("live", False, _("No live URL."))
    if domains.host_from_url(project.live_url) is None:
        return Hallmark("live", False, _("The live URL is not a public domain name, so it cannot be verified."))
    row = domains.current_row(project)
    if domains.row_is_live(row, now):
        return Hallmark("live", True, _("Control of %(domain)s confirmed %(date)s.") % {
            "domain": row.domain, "date": formats.date_format(row.last_confirmed_at, "DATE_FORMAT"),
        }, row.verified_at)
    if row is None or row.status == DomainVerification.Status.PENDING:
        return Hallmark("live", False, _("The domain has not been verified yet."))
    if row.status == DomainVerification.Status.FAILED:
        return Hallmark("live", False, _("Lost: %(domain)s failed re-verification.") % {"domain": row.domain})
    return Hallmark("live", False, _("Lost: %(domain)s was not confirmed in the last 35 days.") % {"domain": row.domain})


# The "Steady" mark: Live plus uptime.
def _steady(project, live, now):
    """The "Steady" mark: Live plus uptime."""
    if not live.earned:
        return Hallmark("steady", False, _("Needs Domain verified first."))
    ok, total = uptime.window_counts(project, now)
    if uptime.steady_rule(ok, total):
        return Hallmark("steady", True, ngettext(
            "%(percent)s%% of %(total)s check succeeded in the last 30 days.",
            "%(percent)s%% of %(total)s checks succeeded in the last 30 days.", total,
        ) % {"percent": _percent_text(ok, total), "total": total})  # no single start date: a rolling window
    if total < uptime.STEADY_MIN_CHECKS:
        return Hallmark("steady", False, _("%(total)s of %(min)s uptime checks so far.") % {
            "total": total, "min": uptime.STEADY_MIN_CHECKS,
        })
    return Hallmark("steady", False, _("%(percent)s%% of checks succeeded in the last 30 days; %(min)s%% needed.") % {
        "percent": _percent_text(ok, total), "min": uptime.STEADY_MIN_PERCENT,
    })


# How the repository points to the confirmed domain (a fact, not a mark).
def repo_domain_link(project, now=None):
    """How the repository points to the confirmed domain (a fact, not a mark).

    How the linked repository points at the verified domain, as a fact (it is not a hallmark rule).

    "homepage": the repository's Website field on GitHub is on the verified domain (only the
    repository's admins can set it); "token_file": the repository holds this project's verification
    file, and the project's domain is verified. None: no link shown, or nothing to compare.
    """
    link = getattr(project, "repo_link", None) if project.pk else None
    row = domains.current_row(project)
    if link is None or not domains.row_is_live(row, now):
        return None
    if link.homepage and domains.domain_key(domains.host_from_url(link.homepage)) == row.domain_key:
        return "homepage"
    if link.token_file_found:
        return "token_file"
    return None


# One checked fact with a date.
@dataclass(frozen=True)
class CheckedFact:
    """One checked fact with a date."""
    label: str  # short mono label: Repository, History, Domain, Uptime
    text: str  # one sentence, already translated, dates included


# Format a check date for the current language.
def _date(value):
    return formats.date_format(value, "DATE_FORMAT")


# Return the commit share of the current repository and the check date.
def commit_share(project):
    link = getattr(project, "repo_link", None)
    if (not link or link.repo_full_name.lower() != project.repo_full_name.lower()
            or link.review_state == RepoLink.Review.NEEDS_RECHECK
            or link.total_commit_count is None or link.total_commit_count < 5
            or not 0 <= link.user_commit_count <= link.total_commit_count):
        return None
    return CheckedFact(
        _("%(percent)s%% of commits from this account") % {
            "percent": formats.number_format(link.user_commit_count * 100 // link.total_commit_count),
        },
        _("Checked %(date)s.") % {"date": _date(link.checked_at)},
    )


# The "What was checked" panel: facts with dates.
def checked_facts(project, now=None):
    """The "What was checked" panel: facts with dates.

    The "What was checked" panel: facts we checked ourselves, with dates. Never a verdict on who wrote
    the code, and never the reason of a review (the owner only sees that a review is pending)."""
    facts = []
    link = getattr(project, "repo_link", None) if project.pk else None
    if link is not None and link.repo_full_name.lower() != project.repo_full_name.lower():
        link = None  # left over from another repository
    repo_label, history_label = _("Repository"), _("History")
    if link is not None and link.review_state != RepoLink.Review.NEEDS_RECHECK:
        values = {"repo": link.repo_full_name, "date": _date(link.checked_at)}
        if link.review_state == RepoLink.Review.NEEDS_REVIEW:
            facts.append(CheckedFact(repo_label, _(
                "%(repo)s passed the ownership check on %(date)s and is waiting for a routine manual review.") % values))
        elif link.is_owner:
            facts.append(CheckedFact(repo_label, _(
                "%(repo)s is owned by the project owner's GitHub account, matched by account id. Checked %(date)s.") % values))
        else:
            facts.append(CheckedFact(repo_label, _(
                "%(repo)s holds this project's verification file, which needs write access. Checked %(date)s.") % values))
        facts.append(CheckedFact(repo_label, _("Not a fork.")))
        if link.repo_created_at:
            facts.append(CheckedFact(history_label, _("Repository created on GitHub %(date)s.")
                                     % {"date": _date(link.repo_created_at)}))
        if link.root_commit_at:
            facts.append(CheckedFact(history_label, _("First commit in its history: %(date)s.")
                                     % {"date": _date(link.root_commit_at)}))
        if link.user_commit_count and link.first_commit_at and link.last_commit_at:
            facts.append(CheckedFact(history_label, _("Commits from this account: %(count)s, from %(first)s to %(last)s.") % {
                "count": link.user_commit_count, "first": _date(link.first_commit_at), "last": _date(link.last_commit_at),
            }))
        if link.active_weeks is not None:
            facts.append(CheckedFact(history_label, _("Weeks with code changes from this account: %(weeks)s.")
                                     % {"weeks": link.active_weeks}))
        if link.root_commit_sha and not (RepoLink.objects.filter(root_commit_sha=link.root_commit_sha)
                                         .exclude(pk=link.pk).exists()):
            facts.append(CheckedFact(history_label, _("No other project here has the same history.")))
    elif project.repo_full_name:
        facts.append(CheckedFact(repo_label, _("%(repo)s is not verified. The project owner supplied the link.")
                                 % {"repo": project.repo_full_name}))

    row = domains.current_row(project)
    if domains.row_is_live(row, now):
        values = {"domain": row.domain, "first": _date(row.verified_at), "last": _date(row.last_confirmed_at)}
        text = (_("Control of %(domain)s proven with a meta tag on %(first)s, last confirmed %(last)s.")
                if row.method == DomainVerification.Method.META else
                _("Control of %(domain)s proven with a DNS record on %(first)s, last confirmed %(last)s."))
        facts.append(CheckedFact(_("Domain"), text % values))
        binding = repo_domain_link(project, now)
        if binding == "homepage":
            facts.append(CheckedFact(_("Domain"), _("The repository's website field on GitHub points to %(domain)s.")
                                     % {"domain": row.domain}))
        elif binding == "token_file":
            facts.append(CheckedFact(_("Domain"), _(
                "The repository holds this project's verification file, and %(domain)s is verified for the same project.")
                % {"domain": row.domain}))
        ok, total = uptime.window_counts(project, now)
        if total:
            facts.append(CheckedFact(_("Uptime"), _(
                "%(ok)s of %(total)s checks in the last 30 days got an answer from %(domain)s.")
                % {"ok": ok, "total": total, "domain": row.domain}))
    return facts


# Compute all marks of a project.
def compute_hallmarks(project, now=None):
    """Compute all marks of a project.

    Return a HallmarkSet (Authored, Live, Steady) for a project. Steady always requires Live."""
    live = _live(project, now)
    return HallmarkSet((_authored(project), live, _steady(project, live, now)))
