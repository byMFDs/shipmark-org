# Check that old GitHub links retain their public destinations across the migration.
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


# Run the real migration in both directions with saved links from the old form.
class GithubLinkMigrationTests(TransactionTestCase):
    # Drop copies of the sign-in link and keep every other row with its existing URL and order.
    def test_cleanup_and_safe_rollback(self):
        old_target = [("accounts", "0011_add_russian_language_choice")]
        new_target = [("accounts", "0012_automatic_github_link")]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(old_target)
            old_apps = executor.loader.project_state(old_target).apps
            users = old_apps.get_model("accounts", "User").objects
            links = old_apps.get_model("accounts", "ProfileLink").objects
            user = users.create(username="ana", github_login="ana-gh")
            other_user = users.create(username="sam")
            for order, url in enumerate(("https://www.github.com/ANA-GH/?a=1", "github.com/ana-gh/", "https://github.com/ana-gh")):
                links.create(user=user, kind="github", url=url, order=order)
            survivors = [
                links.create(user=user, kind="github", url="https://github.com/ana-gh/repo", order=3),
                links.create(user=user, kind="github", url="https://github.com/team", order=4),
                links.create(user=other_user, kind="github", url="https://github.com/sam", order=0),
                links.create(user=user, kind="other", url="https://github.com/already-other", order=5),
                links.create(user=user, kind="website", url="https://ana.example", order=6),
            ]
            expected = [(link.pk, link.url, link.order, "other" if link.kind == "github" else link.kind)
                        for link in survivors]
            MigrationExecutor(connection).migrate(new_target)
            self.assertEqual(list(links.order_by("pk").values_list("pk", "url", "order", "kind")), expected)
            MigrationExecutor(connection).migrate(old_target)
            self.assertEqual(list(links.order_by("pk").values_list("pk", "url", "order", "kind")), expected)
            self.assertEqual(users.get(pk=user.pk).github_login, "ana-gh")
        finally:
            MigrationExecutor(connection).migrate(executor.loader.graph.leaf_nodes())
