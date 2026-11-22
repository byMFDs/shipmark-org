"""Numbers for the admin home page and the sidebar.

Numbers for the admin dashboard and the sidebar badge."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from projects.models import Project
from verification.uptime import with_uptime

from .models import Report
from .visibility import visible_owner


# The number of open reports for the badge in the admin sidebar.
def open_reports_badge(request):
    count = Report.objects.filter(status=Report.Status.OPEN).count()
    return count or None


# Public projects for the admin counters.
def public_projects():
    """Published projects of people who are not suspended.

    Published projects of users who are not suspended: what visitors can see."""
    return visible_owner(Project.objects.filter(status=Project.Status.PUBLISHED))


# How many public projects have each mark.
def hallmark_counts():
    """How many public projects have each mark.

    How many public projects hold each hallmark right now. One pass, no per-project queries."""
    projects = list(with_uptime(
        public_projects().select_related("repo_link").prefetch_related("domain_verifications")
    ))
    counts = {"authored": 0, "live": 0, "steady": 0}
    for project in projects:
        for mark in project.hallmarks:
            counts[mark.kind] += mark.earned
    return counts


# Data for the admin home page, including the mail row.
def dashboard_callback(request, context):
    """Data for the admin home page: people, projects, marks, reports."""
    people = get_user_model().objects.exclude(is_system_account=True)  # the system account is not a person
    week_ago = timezone.now() - timedelta(days=7)
    marks = hallmark_counts()
    open_reports = Report.objects.filter(status=Report.Status.OPEN)
    context.update({
        "stats": [
            {"label": _("Users"), "value": people.count()},
            {"label": _("Published projects"), "value": public_projects().count()},
            {"label": _("Signups, last 7 days"), "value": people.filter(date_joined__gte=week_ago).count()},
            {"label": _("Open reports"), "value": open_reports.count(),
             "link": reverse("admin:moderation_report_changelist") + "?status__exact=open"},
        ],
        "hallmark_stats": [
            {"label": _("Repo owner"), "value": marks["authored"]},
            {"label": _("Domain verified"), "value": marks["live"]},
            {"label": _("Steady"), "value": marks["steady"]},
        ],
        "latest_reports": list(open_reports.select_related("reporter").order_by("-created_at")[:5]),
    })
    from emails.models import EmailOutbox, EmailPreferences

    sent = EmailOutbox.objects.filter(created_at__gte=week_ago)
    context["email_stats"] = [
        {"label": _("Emails sent, last 7 days"), "value": sent.filter(status=EmailOutbox.Status.SENT).count(),
         "link": reverse("admin:emails_emailoutbox_changelist") + "?status__exact=sent"},
        {"label": _("Email errors, last 7 days"), "value": sent.filter(status=EmailOutbox.Status.FAILED).count(),
         "link": reverse("admin:emails_emailoutbox_changelist") + "?status__exact=failed"},
        {"label": _("Undeliverable addresses"), "value": EmailPreferences.objects.exclude(undeliverable_email="").count(),
         "link": reverse("admin:emails_emailpreferences_changelist")},
    ]
    from billing.admin import dashboard_stats, sidebar_permission  # superusers only, and only with Pro switched on

    if sidebar_permission(request):
        context["billing_stats"] = dashboard_stats()
    from support.admin import can_view_inbox, unread_count  # only people with the support permission see it

    if can_view_inbox(request):
        context["support_stat"] = {
            "label": _("Unread support messages"), "value": unread_count(),
            "link": reverse("admin:support_supportmessage_changelist") + "?status__exact=new",
        }
    return context
