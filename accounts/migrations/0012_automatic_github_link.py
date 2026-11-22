# Use the sign-in link for the owner and keep other saved GitHub links as Other.
from itertools import batched
from urllib.parse import unquote, urlsplit

from django.db import migrations, models


# Check whether the saved URL duplicates the sign-in link, including older URL spellings.
def is_sign_in_link(url, login):
    if not login:
        return False
    url = url.strip()
    if "://" not in url and not url.startswith("//"):
        url = f"//{url}"
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").rstrip(".").removeprefix("www.")
    return (host == "github.com" and parts.username is None and "\\" not in url
            and unquote(parts.path).strip("/").casefold() == login.casefold())


# Remove only duplicate rows and keep the exact URL, order and ID of every other link.
def consolidate_github_links(apps, schema_editor):
    links = apps.get_model("accounts", "ProfileLink").objects.using(schema_editor.connection.alias)
    legacy = links.filter(kind="github").order_by("pk")
    rows = legacy.values_list("pk", "url", "user__github_login").iterator(chunk_size=500)
    for batch in batched(rows, 500):
        duplicates, others = [], []
        for pk, url, login in batch:
            (duplicates if is_sign_in_link(url, login) else others).append(pk)
        legacy.filter(pk__in=duplicates).delete()
        legacy.filter(pk__in=others).update(kind="other")


# Restore the old list of choices on rollback. Its UI already accepts Other and adds the sign-in link.
class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0011_add_russian_language_choice'),
    ]

    operations = [
        migrations.RunPython(consolidate_github_links, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='profilelink',
            name='kind',
            field=models.CharField(choices=[('website', 'Website'), ('x', 'X'), ('linkedin', 'LinkedIn'), ('telegram', 'Telegram'), ('other', 'Other')], default='website', max_length=10),
        ),
    ]
