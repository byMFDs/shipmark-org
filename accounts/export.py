"""The "Download my data" export: everything we store about a person, as JSON.

Download my data": everything we store about one user, as JSON (internal project notes section 12).

Only the user's own records. Other people appear only by their public username
(projects you liked, people you follow); nobody else's private data is included.
Keep docs/DATA_INVENTORY.md in sync when a model gets a new personal field.
"""
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.db.models import Prefetch
from django.utils import timezone

from accounts.features import pro_features_offered
from billing import flags as billing_flags
from billing.models import BillingCustomer, OpenCheckout, Subscription
from community import flags as community_flags
from community.models import CommunityImage, Reply, ReplyNotification, Thread, Vote
from config import branding
from emails.models import DigestLog, EmailOutbox, EmailPreferences
from insights.models import InsightCounter
from moderation.models import Notice, Report, Sanction
from projects.models import BuildLogEntry, Project
from social.models import Follow, Like
from support.models import SupportMessage

FORMAT_VERSION = 1


# Format a date for JSON when it is known.
def _dt(value):
    return value.isoformat() if value else None


# Profile fields for the export.
def _profile(user, absolute):
    """Profile fields for the export."""
    return {
        "username": user.username,
        "display_name": user.display_name,
        "headline": user.headline,
        "about": user.about,
        "location": user.location,
        "status": user.status,
        "specialization": user.specialization,
        "contact_url": user.contact_url,
        "completion_dismissed": user.completion_dismissed,
        "skills": [tag.name for tag in user.skills.all()],
        "links": [{"kind": link.kind, "url": link.url} for link in user.links.all()],
        "pinned_projects": [pin.project.slug for pin in user.pins.select_related("project")],
        "avatar": absolute(user.avatar.url) if user.avatar else "",
        "avatar_source": user.avatar_source,
        "cover": absolute(user.cover.url) if user.cover else "",
        "email": user.email,
        "github_login": user.github_login,
        "avatar_url": user.avatar_url,
        "preferred_language": user.preferred_language,
        "date_joined": _dt(user.date_joined),
        "last_login": _dt(user.last_login),
        "terms_version_accepted": user.terms_version_accepted,
        "terms_accepted_at": _dt(user.terms_accepted_at),
        "is_suspended": user.is_suspended,
    }


# GitHub account data and email addresses for the export.
def _github(user):
    """GitHub account data and email addresses for the export."""
    accounts = SocialAccount.objects.filter(user=user, provider="github")
    return {
        # What GitHub sent at the latest sign-in (allauth keeps it as is).
        "accounts": [
            {"uid": a.uid, "date_joined": _dt(a.date_joined), "last_login": _dt(a.last_login), "data": a.extra_data}
            for a in accounts
        ],
        "email_addresses": [
            {"email": e.email, "primary": e.primary, "verified": e.verified}
            for e in EmailAddress.objects.filter(user=user)
        ],
    }


# One project with its checks, screenshots and build log for the export.
def _project(project, absolute):
    """One project with its checks, screenshots and build log for the export."""
    repo = getattr(project, "repo_link", None)
    return {
        "name": project.name,
        "slug": project.slug,
        "url": absolute(project.get_absolute_url()),
        "status": project.status,
        "tagline": project.tagline,
        "description": project.description,
        "problem": project.problem,
        "ai_usage": project.ai_usage,
        "hardest_part": project.hardest_part,
        "build_time": project.build_time,
        "build_time_unit": project.build_time_unit,
        "featured_at": _dt(project.featured_at),
        "live_url": project.live_url,
        "repo_full_name": project.repo_full_name,
        "tags": [t.name for t in project.tags.all()],
        "built_with_self_declared": [t.name for t in project.built_with.all()],
        "launched_at": _dt(project.launched_at),
        "created_at": _dt(project.created_at),
        "updated_at": _dt(project.updated_at),
        "screenshots": [absolute(s.image.url) for s in project.screenshots.all() if s.image],
        "repository_check": {
            "repo_full_name": repo.repo_full_name,
            "github_repo_id": repo.github_repo_id,
            "github_owner_id": repo.github_owner_id,
            "is_owner": repo.is_owner,
            "token_file_found": repo.token_file_found,
            "repo_created_at": _dt(repo.repo_created_at),
            "homepage": repo.homepage,
            "root_commit_sha": repo.root_commit_sha,
            "root_commit_at": _dt(repo.root_commit_at),
            "user_commit_count": repo.user_commit_count,
            "total_commit_count": repo.total_commit_count,
            "first_commit_at": _dt(repo.first_commit_at),
            "last_commit_at": _dt(repo.last_commit_at),
            "active_weeks": repo.active_weeks,
            # The person has a right to see why a review is pending; the public page never says it.
            "review_state": repo.review_state,
            "review_reasons": repo.review_reasons,
            "reviewed_at": _dt(repo.reviewed_at),
            "checked_at": _dt(repo.checked_at),
            "earned_at": _dt(repo.earned_at),
        } if repo else None,
        "hallmark_history": [
            {"kind": row.kind, "first_earned_at": _dt(row.first_earned_at),
             "last_confirmed_at": _dt(row.last_confirmed_at), "lost_at": _dt(row.lost_at)}
            for row in project.hallmark_records.all()
        ],
        "domain_verifications": [
            {
                "domain": d.domain, "method": d.method, "status": d.status, "created_at": _dt(d.created_at),
                "verified_at": _dt(d.verified_at), "last_confirmed_at": _dt(d.last_confirmed_at),
            }
            for d in project.domain_verifications.all()
        ],
        "build_log": [
            {"kind": e.kind, "text": e.text, "created_at": _dt(e.created_at)}
            for e in project.log_entries.all()
        ],
    }


# The person's community threads, replies, pictures and votes.
def _community(user, absolute, include_links):
    """The person's community threads, replies, pictures and votes.

    The person's threads, replies, images and upvotes. Text they deleted is not stored any more, so it is
    not here either; a post removed by moderators is included with the reason."""
    # Export saved records without publishing links to disabled pages or images.
    def url_field(url):
        return {"url": absolute(url)} if include_links else {}

    images = {}
    for image in CommunityImage.objects.filter(uploader=user).order_by("order", "id"):
        images.setdefault(("thread", image.thread_id) if image.thread_id else ("reply", image.reply_id), []).append(
            {**url_field(image.image.url), "width": image.width, "height": image.height, "alt": image.alt})
    votes = Vote.objects.filter(user=user).select_related("thread", "reply__thread").order_by("created_at", "id")
    return {
        "threads": [
            {
                **url_field(t.get_absolute_url()), "board": t.board.slug, "title": t.title, "text": t.body,
                "status": t.status, "pinned": t.pinned, "created_at": _dt(t.created_at), "edited_at": _dt(t.edited_at),
                "deleted_at": _dt(t.deleted_at), "removed_at": _dt(t.removed_at), "removed_reason": t.removed_reason,
                "images": images.get(("thread", t.pk), []),
            }
            for t in Thread.objects.filter(author=user).select_related("board").order_by("created_at", "id")
        ],
        "replies": [
            {
                **url_field(r.get_absolute_url()), "thread": r.thread.title, "text": r.body,
                "sticker": r.sticker_key, "status": r.status, "created_at": _dt(r.created_at),
                "edited_at": _dt(r.edited_at), "deleted_at": _dt(r.deleted_at), "removed_at": _dt(r.removed_at),
                "removed_reason": r.removed_reason, "images": images.get(("reply", r.pk), []),
            }
            for r in Reply.objects.filter(author=user).select_related("thread").order_by("created_at", "id")
        ],
        "upvotes": [
            {**url_field((v.thread or v.reply).get_absolute_url()), "created_at": _dt(v.created_at)}
            for v in votes
        ],
        # Replies to you: only the address and dates, not the other person's text or name.
        "notifications": [
            {"kind": n.kind, **url_field(n.reply.get_absolute_url()), "created_at": _dt(n.created_at),
             "read_at": _dt(n.read_at)}
            for n in ReplyNotification.objects.filter(recipient=user).select_related("reply__thread").order_by("created_at", "id")
        ],
    }


# Build the full export dictionary for one person.
# Email settings and the log of sent emails (without the email texts).
def _email(user, billing_on):
    prefs = EmailPreferences.objects.filter(user=user).first()
    settings_part = None
    if prefs:
        settings_part = {
            "weekly_digest": prefs.digest, "project_status": prefs.project_alerts,
            "new_followers": prefs.new_followers, "news": prefs.news,
            "other_address": prefs.custom_email or None, "other_address_confirmed_at": _dt(prefs.custom_email_confirmed_at),
            "undeliverable_address": prefs.undeliverable_email or None, "undeliverable_reason": prefs.undeliverable_reason or None,
        }
    sent = EmailOutbox.objects.filter(user=user).order_by("created_at", "id")
    if not billing_on:
        sent = sent.exclude(kind__in=EmailOutbox.BILLING_KINDS)
    return {
        "settings": settings_part,
        "sent": [
            {"kind": e.kind, "to": e.to_email, "status": e.status, "created_at": _dt(e.created_at), "sent_at": _dt(e.sent_at)}
            for e in sent
        ],
        "weekly_digests": [
            {"week_start": d.week_start.isoformat(), "status": d.status}
            for d in DigestLog.objects.filter(user=user).order_by("week_start")
        ],
    }


# The Pro plan and its history (no payment data: only the provider stores it).
def _billing(user):
    pending = OpenCheckout.objects.filter(user=user).first()
    return {
        "customers": [{"provider": c.provider, "id": c.external_id} for c in BillingCustomer.objects.filter(user=user)],
        "open_checkout": ({"provider": pending.provider, "id": pending.external_id, "price_id": pending.price_id,
                           "expires_at": _dt(pending.expires_at)} if pending else None),
        "subscriptions": [
            {"plan": s.plan.name if s.plan else None, "period": s.period or None, "status": s.status, "source": s.source,
             "provider": s.provider or None, "subscription_id": s.external_id or None, "price_id": s.price_id or None,
             "amount": s.amount, "currency": s.currency or None,
             "started_at": _dt(s.started_at), "paid_until": _dt(s.current_period_end),
             "cancel_at_period_end": s.cancel_at_period_end, "grace_until": _dt(s.grace_until), "ended_at": _dt(s.ended_at)}
            for s in Subscription.objects.filter(user=user).select_related("plan").order_by("started_at", "id")
        ],
    }


# Build the full export dictionary for one person.
def build_export(user, absolute=lambda url: url):
    """Build the full export dictionary for one person.

    A JSON-ready dict. `absolute` turns site paths into full URLs (config.site.absolute_url: SITE_URL)."""
    projects = (
        Project.objects.filter(owner=user)
        .select_related("owner", "repo_link")
        .prefetch_related(
            "tags", "built_with", "screenshots", "domain_verifications", "hallmark_records",
            Prefetch("log_entries", queryset=BuildLogEntry.objects.order_by("created_at", "id")),
        )
        .order_by("created_at", "id")
    )
    likes = Like.objects.filter(user=user).select_related("project__owner").order_by("created_at", "id")
    follows = Follow.objects.filter(follower=user).select_related("following").order_by("created_at", "id")
    reports = Report.objects.filter(reporter=user).order_by("created_at", "id")
    billing_on = billing_flags.enabled()
    community_on = community_flags.enabled()
    community = _community(user, absolute, include_links=community_on)
    data = {
        "format_version": FORMAT_VERSION,
        "site": branding.SITE_NAME,
        "exported_at": _dt(timezone.now()),
        "profile": _profile(user, absolute),
        "github": _github(user),
        "projects": [_project(p, absolute) for p in projects],
        "likes": [
            {"project": f"{like.project.owner.username}/{like.project.slug}", "created_at": _dt(like.created_at)}
            for like in likes
        ],
        "following": [{"username": f.following.username, "created_at": _dt(f.created_at)} for f in follows],
        # Messages to support sent from this account (staff notes about them are internal and not included).
        "support_messages": [
            {
                "category": m.category, "subject": m.subject, "message": m.body, "email": m.email,
                "reference": m.reference, "status": m.status, "created_at": _dt(m.created_at),
                "attachments": [{"kind": a.kind, "name": a.name, "size": a.size} for a in m.attachments.all()],
            }
            for m in SupportMessage.objects.filter(user=user).prefetch_related("attachments").order_by("created_at", "id")
        ],
        "reports_made": [
            {
                "target": r.target_repr, "reason": r.reason, "details": r.details,
                "status": r.status, "created_at": _dt(r.created_at),
            }
            for r in reports
        ],
        # Moderation decisions about you. Who reported you is never included.
        "sanctions": [
            {
                "kind": s.kind, "reason": s.reason, "starts_at": _dt(s.starts_at), "expires_at": _dt(s.expires_at),
                "revoked_at": _dt(s.revoked_at),
            }
            for s in Sanction.objects.filter(user=user).order_by("starts_at", "id")
        ],
        "notices": [
            {"kind": n.kind, "about": n.target_repr, "reason": n.reason, "created_at": _dt(n.created_at),
             "dismissed_at": _dt(n.dismissed_at)}
            for n in Notice.objects.filter(user=user).order_by("created_at", "id")
        ],
        # Owner insights: weekly totals for your profile and projects (nothing about visitors exists to export).
        "insights": [
            {"week_start": c.week_start.isoformat(), "kind": c.kind,
             "project": c.project.slug if c.project_id else None, "count": c.count}
            for c in InsightCounter.objects.filter(owner=user).select_related("project").order_by("week_start", "kind", "id")
        ],
        "email": _email(user, billing_on),
    }
    if community_on or any(community.values()):
        data["community"] = community
    if pro_features_offered():
        data["profile"]["profile_accent"] = user.profile_accent
    if billing_on:
        data["profile"]["show_pro_badge"] = user.show_pro_badge
        data["billing"] = _billing(user)
    return data
