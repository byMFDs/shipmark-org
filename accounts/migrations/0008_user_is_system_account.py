"""A stable flag for the system account instead of checking the username."""
from django.db import migrations, models
from django.db.models import Q


def mark_system_account(apps, schema_editor):
    """Mark the account created by migration 0005 (username "shipmark", no password, inactive)."""
    User = apps.get_model("accounts", "User")
    User.objects.filter(username="shipmark", is_active=False).update(is_system_account=True)


# Add the is_system_account flag and mark the existing system account.
class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0007_user_community_notified_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="is_system_account",
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(
                condition=Q(is_system_account=True), fields=("is_system_account",), name="one_system_account",
            ),
        ),
        migrations.RunPython(mark_system_account, migrations.RunPython.noop),
    ]
