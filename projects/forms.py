"""Forms for projects and the build log."""
import re
from urllib.parse import urlsplit

from django import forms
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from accounts.forms import StyledFormMixin
from verification.domain import forget_other_domains
from verification.repo import remove_link

from .images import clean_screenshot
from .tags import parse_tag_names
from .models import MAX_LOG_LENGTH, MAX_SCREENSHOTS, BuildLogEntry, Project, Tag, Tool, unique_slug

MAX_TAGS = 5
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$")


# A field for choosing several pictures.
class MultipleImageInput(forms.FileInput):
    """A field for choosing several pictures."""
    allow_multiple_selected = True


# Several files from one input; returns a list.
class ScreenshotsField(forms.FileField):
    """Several files from one input; returns a list.

    Several files from one <input type=file multiple>. Returns a list (empty when nothing was chosen)."""

    # Prepare a choice of several allowed formats.
    def __init__(self, **kwargs):
        kwargs.setdefault("widget", MultipleImageInput(attrs={"accept": "image/png,image/jpeg,image/webp"}))
        super().__init__(**kwargs)

    # Check every chosen file.
    def clean(self, data, initial=None):
        files = data if isinstance(data, (list, tuple)) else [data]
        return [super(ScreenshotsField, self).clean(f, initial) for f in files if f]


# Creating and editing a project (the view sets the status and owner).
class ProjectForm(StyledFormMixin, forms.ModelForm):
    """Creating and editing a project (the view sets the status and owner).

    Create/edit. Status, slug and owner are not here: they are set by views, never by the user.

    Screenshots chosen in this form are uploaded with the same Save, so a chosen file cannot be lost by
    pressing another button. They are validated and re-encoded here; the view stores them.
    """

    live_url = forms.URLField(required=False, max_length=200, assume_scheme="https", label=_("Live URL"))
    tags_text = forms.CharField(
        required=False, max_length=200, label=_("Tags"),
        help_text=_("Up to 5, separated by commas. For example: devtools, webhooks."),
    )
    screenshots = ScreenshotsField(
        required=False, label=_("Add screenshots"),
        help_text=_("Up to 4 images in total, PNG, JPEG or WebP, 5 MB each. You can choose several at once. The first one is the cover."),
    )

    # Describe the field order and limits.
    class Meta:
        model = Project
        fields = ["name", "tagline", "description", "live_url", "repo_full_name", "built_with",
                  "problem", "ai_usage", "hardest_part", "build_time", "build_time_unit"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 10, "maxlength": 5000}),
            "built_with": forms.CheckboxSelectMultiple,
            "problem": forms.Textarea(attrs={"rows": 3}),
            "ai_usage": forms.Textarea(attrs={"rows": 4}),
            "hardest_part": forms.Textarea(attrs={"rows": 3}),
        }
        labels = {
            "name": _("Name"), "tagline": _("Tagline"), "description": _("Description"),
            "repo_full_name": _("GitHub repository"),
            "problem": _("Problem"), "ai_usage": _("How AI was used"), "hardest_part": _("Hardest part"),
            "build_time": _("Build time"), "build_time_unit": _("Unit"),
        }
        help_texts = {
            "tagline": _("One line, up to 120 characters."),
            "description": _("Markdown works. Links, lists, bold and code are allowed; HTML and images are not."),
            "live_url": _("The address where people can use it."),
            "repo_full_name": _("Like owner/name, or paste the GitHub link. It is checked later."),
            "built_with": _("Self-declared: we do not check this."),
        }

    # Prepare fields, hints and existing tags.
    def __init__(self, *args, existing_screenshots=0, **kwargs):
        super().__init__(*args, **kwargs)
        self.existing_screenshots = existing_screenshots
        self.fields["screenshots"].widget.attrs.update({"class": "input input--file", "data-shot-input": ""})
        self.fields["built_with"].queryset = Tool.objects.all()
        self.fields["built_with"].widget.attrs["class"] = "checkbox"  # StyledFormMixin gave it "input"
        self.fields["repo_full_name"].widget.attrs.update({"autocapitalize": "none", "spellcheck": "false"})
        self.fields["tags_text"].widget.attrs["class"] = "input"
        if self.instance.pk:
            self.fields["tags_text"].initial = ", ".join(t.name for t in self.instance.tags.all())
        for name in ("tagline", "description", "problem", "ai_usage", "hardest_part"):
            field = self.fields[name]
            field.widget.attrs.update({"maxlength": field.max_length, "data-character-count": ""})

    # Check the number and the time unit together before saving.
    def clean(self):
        data = super().clean()
        if "build_time" not in data or "build_time_unit" not in data:
            return data
        value, unit = data["build_time"], data["build_time_unit"]
        if value is None and unit:
            self.add_error("build_time", _("Enter how long the project took."))
        elif value is not None and not unit:
            self.add_error("build_time_unit", _("Choose hours or days."))
        elif value is not None and value > (8760 if unit == Project.BuildTimeUnit.HOURS else 365):
            self.add_error("build_time", _("Enter at most 8,760 hours or 365 days."))
        return data

    # Normalise spaces in the name.
    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())

    # Reduce the tagline to one line.
    def clean_tagline(self):
        return " ".join(self.cleaned_data["tagline"].split())

    # Only an http(s) site address.
    def clean_live_url(self):
        """Only an http(s) site address."""
        url = self.cleaned_data["live_url"]
        if not url:
            return url
        parts = urlsplit(url)
        host = parts.hostname or ""
        if parts.scheme not in ("http", "https") or "." not in host or parts.username or parts.password:
            raise ValidationError(_("Enter a public web address, like https://example.com."))
        return url

    # Normalise "owner/repository" and check the format.
    def clean_repo_full_name(self):
        """Normalise "owner/repository" and check the format."""
        value = self.cleaned_data["repo_full_name"].strip()
        for prefix in ("https://github.com/", "http://github.com/", "https://www.github.com/", "github.com/"):
            if value.lower().startswith(prefix):
                value = value[len(prefix):]
                break
        value = value.strip("/").removesuffix(".git")
        if value and not REPO_RE.match(value):
            raise ValidationError(_("Use the form owner/name, for example octocat/hello-world."))
        return value

    # Re-encoded pictures; the view checks the count again.
    def clean_screenshots(self):
        """Re-encoded pictures; the view checks the count again.

        A list of re-encoded images (ContentFile). The view checks the count again under a lock."""
        files = self.cleaned_data["screenshots"]
        if not files:
            return []
        left = MAX_SCREENSHOTS - self.existing_screenshots
        if left <= 0:
            raise ValidationError(_("A project can have at most 4 screenshots. Remove one first."), code="too_many")
        if len(files) > left:
            raise ValidationError(
                _("A project can have at most 4 screenshots. You chose %(chosen)d; you can add %(left)d more."),
                code="too_many", params={"chosen": len(files), "left": left},
            )
        images, errors = [], []
        for upload in files:
            try:
                images.append(clean_screenshot(upload))
            except ValidationError as error:
                errors.append(ValidationError("%(name)s: %(error)s" % {
                    "name": (upload.name or "")[:60], "error": error.messages[0],
                }))
        if errors:
            raise ValidationError(errors)
        return images

    # Check tags and tools after the main validation.
    def _post_clean(self):
        """Check tags and tools after the main validation."""
        super()._post_clean()
        # A browser cannot keep a chosen file after a failed submit, so say what happened and what to do.
        if self._errors and self.cleaned_data.get("screenshots") and "screenshots" not in self._errors:
            self.add_error("screenshots", ValidationError(
                _("Your images were not saved because of the problems above. Choose them again, then save."),
                code="not_saved",
            ))

    # Parse tag names and check how many there are.
    def clean_tags_text(self):
        return parse_tag_names(self.cleaned_data["tags_text"], MAX_TAGS, _("Use at most 5 tags."))

    # Save the project with its owner, slug, tags and tools.
    def save(self, owner=None):
        """Save the project with its owner, slug, tags and tools."""
        project = super().save(commit=False)
        if owner is not None:
            project.owner = owner
        creating = project.pk is None
        for _attempt in range(5):  # a parallel request can take the same slug between check and insert
            try:
                with transaction.atomic():
                    if creating:
                        project.slug = unique_slug(project.owner, project.name)
                    project.save()
                break
            except IntegrityError:
                if not creating:
                    raise
        else:
            raise IntegrityError("Could not find a free slug")
        self.save_m2m()
        if not creating and "repo_full_name" in self.changed_data:
            # The old check was for another repository. Remove it so it stops blocking that repo.
            remove_link(project, "repo_changed", actor=project.owner)
        if not creating and "live_url" in self.changed_data:
            # Same idea for domains: a verification for the old domain must not keep blocking it.
            forget_other_domains(project, actor=project.owner)
        tags = []
        for slug, name in self.cleaned_data["tags_text"].items():
            tag, _created = Tag.objects.get_or_create(slug=slug, defaults={"name": name})
            tags.append(tag)
        project.tags.set(tags)
        return project


# Build log entry form.
class BuildLogForm(StyledFormMixin, forms.Form):
    """Build log entry form."""
    text = forms.CharField(
        max_length=MAX_LOG_LENGTH, strip=True, label=_("What changed?"),
        help_text=_("Up to 500 characters. **Bold**, *italic*, [links](https://…) and `code` work."),
        widget=forms.Textarea(attrs={"rows": 3, "maxlength": MAX_LOG_LENGTH}),
        error_messages={"required": _("Write a few words about the update first.")},
    )
    is_launch = forms.BooleanField(
        required=False, label=_("This is the launch"),
        help_text=_("Marks this entry as Launched and sets the project's launch date to today. Only one per project."),
    )

    # Remember the project for the new entry.
    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project

    # The "launch" mark can be used only once.
    def clean_is_launch(self):
        """The "launch" mark can be used only once."""
        is_launch = self.cleaned_data["is_launch"]
        if is_launch and self.project.log_entries.filter(kind=BuildLogEntry.Kind.LAUNCH).exists():
            raise ValidationError(_("This project already has a launch entry. Delete it first to mark another one."))
        return is_launch

    # Create the entry; a launch also sets the launch date.
    def save(self):
        """Create the entry; a launch also sets the launch date.

        Creates the entry. A launch entry also sets Project.launched_at, in the same transaction."""
        kind = BuildLogEntry.Kind.LAUNCH if self.cleaned_data["is_launch"] else BuildLogEntry.Kind.UPDATE
        try:
            with transaction.atomic():
                entry = BuildLogEntry.objects.create(project=self.project, text=self.cleaned_data["text"], kind=kind)
                if entry.is_launch:
                    self.project.launched_at = entry.created_at
                    self.project.save(update_fields=["launched_at", "updated_at"])
        except IntegrityError:  # two launch entries posted at the same moment: the unique index stops the second
            self.add_error("is_launch", _("This project already has a launch entry. Delete it first to mark another one."))
            return None
        return entry
