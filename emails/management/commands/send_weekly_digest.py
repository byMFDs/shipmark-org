"""Команда send_weekly_digest: щодня; у понеділок (до середи — наздоганяє) ставить у чергу дайджести за минулий тиждень.

Also queues the daily new-follower summaries (at most one a day per person), so production needs one daily job for
both. Nothing happens while EMAIL_NOTIFICATIONS_ENABLED is off.
"""
from django.core.management.base import BaseCommand

from emails.digest import queue_digests, queue_follower_summaries


# Щоденна команда листів-зведень.
class Command(BaseCommand):
    """Queue last week's digests (Monday to Wednesday, once per person per week) and today's follower summaries."""
    help = "Queue the weekly digest (decides by itself whether it is due) and the daily new-follower summaries."

    # --force: дайджест у будь-який день тижня (для перевірки вручну).
    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Queue the digest even when it is not Monday to Wednesday.")

    # Ставить у чергу й друкує підсумок.
    def handle(self, *args, **options):
        digests = queue_digests(force=options["force"])
        followers = queue_follower_summaries()
        self.stdout.write(f"Digests queued {digests['queued']}, nothing to say {digests['skipped']}, "
                          f"already done {digests['done_before']}. Follower summaries queued {followers['queued']}.")
