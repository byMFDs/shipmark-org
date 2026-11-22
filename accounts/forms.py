"""Account forms: sign-up confirmation, settings, new terms, deletion."""
from functools import partial

from allauth.socialaccount.forms import SignupForm
from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from config.ratelimit import is_limited
from projects.images import clean_avatar, clean_cover
from projects.models import Project, Tag
from projects.tags import parse_tag_names

from . import avatars
from .avatars import download_github_avatar, github_avatar_url
from .features import FREE_PINS, PRO_PINS, PROFILE_ACCENTS, can_use, pinned_limit
from .contact import clean_contact
from .links import MAX_LINKS, clean_link
from .models import PinnedProject, ProfileLink, User
from .usernames import is_taken, validate_display_name, validate_username

MAX_SKILLS = 10
MAX_PINNED = FREE_PINS  # Pro: PRO_PINS (accounts.features.pinned_limit)
POPULAR_SKILLS = ("python", "django", "typescript", "react", "cursor", "claude code")
SETTINGS_SECTIONS = {
    "profile": _("Profile"),
    "hiring": _("Hiring"),
    "skills": _("Skills & links"),
    "pinned": _("Pinned projects"),
    "share": _("Share & badge"),
    "account": _("Account"),
}
SECTION_FIELDS = {
    "profile": ("avatar_file", "use_github_avatar", "remove_avatar", "cover_file", "cover_focus", "remove_cover",
                "display_name", "headline", "location", "about", "profile_accent"),
    "hiring": ("status", "specialization", "contact_url"),
    "skills": ("skills_text", *(f"link{i}_{part}" for i in range(MAX_LINKS) for part in ("kind", "url"))),
    "pinned": ("pinned",),
    "share": (),
    "account": ("preferred_language",),
}


# Add CSS classes and accessibility attributes to our fields.
class StyledFormMixin:
    """Add CSS classes and accessibility attributes to our fields.

    Adds our CSS classes and accessibility attributes to every widget."""

    WIDGET_CLASSES = {"textarea": "textarea", "select": "select", "checkbox": "checkbox", "radio": "radio"}

    # Attach the data and field attributes of the form.
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            kind = self[name].widget_type
            css = self.WIDGET_CLASSES.get(kind, "input")
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {css}".strip()
            if field.help_text:
                widget.attrs["aria-describedby"] = f"{self[name].auto_id}_hint"

    # Mark fields with errors as aria-invalid and link them to the error text.
    def full_clean(self):
        """Mark fields with errors as aria-invalid and link them to the error text."""
        super().full_clean()
        for name in self.errors:
            if name in self.fields:
                attrs = self.fields[name].widget.attrs
                attrs["aria-invalid"] = "true"
                described = f"{attrs.get('aria-describedby', '')} {self[name].auto_id}_error".strip()
                attrs["aria-describedby"] = described


# The step after the first GitHub sign-in: username and agreement to the terms.
class SignupConfirmForm(StyledFormMixin, SignupForm):
    """The step after the first GitHub sign-in: username and agreement to the terms.

    The step after the first GitHub login: confirm the username and accept the Terms."""

    terms = forms.BooleanField(
        required=True,
        error_messages={"required": _("You need to accept the Terms to create an account.")},
    )

    # Attach the data and field attributes of the form.
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The email comes from GitHub and is private; the user is not asked for it.
        self.fields.pop("email", None)
        self.fields["username"].help_text = _("Your profile will be at /u/username/. Use small letters, numbers, - and _.")
        self.fields["username"].widget.attrs.update({"autocapitalize": "none", "autocorrect": "off", "spellcheck": "false"})

    # Check the username rules and whether the name is taken.
    def clean_username(self):
        """Check the username rules and whether the name is taken."""
        value = self.cleaned_data["username"].strip().lower()
        validate_username(value)
        if is_taken(value):
            raise ValidationError(User._meta.get_field("username").error_messages["unique"], code="unique")
        return value

    # Save the accepted terms version and the time of agreement.
    def save(self, request):
        """Save the accepted terms version and the time of agreement."""
        user = self.sociallogin.user
        user.terms_version_accepted = settings.TERMS_VERSION
        user.terms_accepted_at = timezone.now()
        return super().save(request)


# The whole settings page, saved with one button.
class SettingsForm(StyledFormMixin, forms.ModelForm):
    """The whole settings page, saved with one button.

    Everything on the settings page, saved together with one button (so a chosen picture is never lost).

    Only these fields can be changed. Username and GitHub login are not editable here. Pictures go through
    the Pillow pipeline in projects.images and are stored by accounts.avatars; "use my GitHub picture" is a
    checkbox that downloads once on save. Links, skills and pinned projects are replaced as a whole.
    """

    avatar_file = forms.FileField(
        required=False, label=_("Upload a picture"),
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp", "data-preview-file": "avatar"}),
        help_text=_("PNG, JPEG or WebP, up to 5 MB. It is cropped to a square."),
    )
    use_github_avatar = forms.BooleanField(required=False, label=_("Use my GitHub picture instead"))
    remove_avatar = forms.BooleanField(required=False, label=_("Remove my picture (show initials)"))
    cover_file = forms.FileField(
        required=False, label=_("Cover image"),
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp", "data-preview-file": "cover"}),
        help_text=_("PNG, JPEG or WebP, up to 5 MB. Recommended size: 1500 × 500 px (3:1). Keep important details near the center: the avatar may cover part of the lower edge on phones."),
    )
    cover_focus = forms.ChoiceField(
        required=False, initial="center", label=_("Cover crop focus"),
        choices=[("top", _("Top")), ("center", _("Center")), ("bottom", _("Bottom"))],
        widget=forms.RadioSelect(attrs={"class": "visually-hidden"}),
    )
    remove_cover = forms.BooleanField(required=False, label=_("Remove the cover image"))
    skills_text = forms.CharField(
        required=False, max_length=400, label=_("Skills and tools"),
        help_text=_("Languages, frameworks and AI tools you use, e.g. python, django, cursor, claude code"),
    )
    contact_url = forms.CharField(
        required=False, max_length=200, strip=False, label=_("Contact address"),
        help_text=_("Public on your profile. Use mailto: for email or http:// or https:// for a link."),
    )
    pinned = forms.ModelMultipleChoiceField(
        queryset=Project.objects.none(), required=False, widget=forms.CheckboxSelectMultiple,
        label=_("Pinned projects"),
    )
    # Show a standard accent and paid palettes only while billing is on.
    profile_accent = forms.ChoiceField(
        required=False, label=_("Profile accent"), widget=forms.RadioSelect,
        help_text=_("Colours the top of your profile card, your avatar ring and your links. Only on your profile."),
    )
    preferred_language = forms.ChoiceField(
        label=_("Site language"),
        required=False,
        choices=[("", _("Automatic (browser language)"))] + list(settings.LANGUAGES),
    )

    # Define the user form fields.
    class Meta:
        model = User
        fields = ["display_name", "headline", "location", "status", "specialization", "contact_url", "about", "preferred_language"]
        widgets = {"about": forms.Textarea(attrs={"rows": 6, "maxlength": 1000})}
        labels = {
            "display_name": _("Your name"), "headline": _("Headline"), "location": _("Location"), "status": _("Status"),
            "about": pgettext_lazy("profile", "About"), "specialization": _("Specialization"),
        }
        help_texts = {
            "display_name": _("Shown instead of your username. Optional."),
            "headline": _("One line under your name, up to 80 characters. For example: Building small tools with AI."),
            "location": _("City or country. Optional."),
            "status": _("A small label on your profile. Optional."),
            "about": _("Markdown works: links, lists, bold and code. Up to 1000 characters. HTML and images are not allowed."),
        }

    # Attach the data and field attributes of the form.
    def __init__(self, *args, can_edit_profile=True, section=None, **kwargs):
        super().__init__(*args, **kwargs)
        # A muted person keeps the language setting only: every public profile field is read-only (shown, not
        # editable) and the server ignores whatever is posted for them (see clean() and save()).
        self.can_edit_profile = can_edit_profile
        self.section = section
        user = self.instance
        self.avatar_content = self.cover_content = None
        self.avatar_source = ""
        self.fields["status"].choices = [("", _("No status")), *User.Status.choices]
        self.fields["status"].required = False
        self.fields["specialization"].choices = [("", _("Not specified")), *User.Specialization.choices]
        for name in ("avatar_file", "cover_file"):
            self.fields[name].widget.attrs["class"] = "input input--file"
        for name in ("use_github_avatar", "remove_avatar", "remove_cover"):
            self.fields[name].widget.attrs["class"] = "checkbox"
        self.fields["pinned"].widget.attrs["class"] = "visually-hidden"
        self.fields["skills_text"].widget.attrs["class"] = "input"
        # A new, unsaved account (the admin's test-user form) owns nothing yet; Django refuses to filter by it.
        self.fields["pinned"].queryset = (Project.objects.filter(owner=user, status=Project.Status.PUBLISHED).order_by("name")
                                          if user.pk else Project.objects.none())
        self.fields["pinned"].label_from_instance = lambda project: project.name
        self.pin_limit = pinned_limit(user) if user.pk else FREE_PINS
        self.pro_pins = PRO_PINS
        self.can_accent = bool(user.pk) and can_use(user, PROFILE_ACCENTS)
        from billing.flags import enabled as billing_enabled

        if not billing_enabled():
            del self.fields["profile_accent"]  # no trace of Pro while billing is off
        else:
            accent = self.fields["profile_accent"]
            accent.choices = [("", _("Standard")), *(
                (key, _("Charcoal") if key == User.Accent.INK else label) for key, label in User.Accent.choices
            )]
            accent.initial = user.profile_accent if self.can_accent else ""
            accent.widget.attrs["class"] = "visually-hidden"
        self.has_github_picture = bool(github_avatar_url(user)) if user.pk else False
        if not self.has_github_picture:
            del self.fields["use_github_avatar"]
        # Initial values for the saved lists. The link rows are fixed slots (empty ones stay blank).
        links = list(user.links.all()) if user.pk else []
        for i in range(MAX_LINKS):
            link = links[i] if i < len(links) else None
            self.fields[f"link{i}_kind"] = forms.ChoiceField(
                choices=ProfileLink.Kind.choices, required=False, label=_("Kind"),
                initial=link.kind if link else ProfileLink.Kind.WEBSITE,
            )
            self.fields[f"link{i}_url"] = forms.URLField(
                required=False, max_length=200, assume_scheme="https", label=_("Address"),
                initial=link.url if link else "",
            )
            self.fields[f"link{i}_kind"].widget.attrs["class"] = "select"
            self.fields[f"link{i}_url"].widget.attrs.update({
                "class": "input", "autocapitalize": "none", "spellcheck": "false", "placeholder": "https://",
            })
        if user.pk:
            self.fields["skills_text"].initial = ", ".join(t.name for t in user.skills.all())
            self.fields["pinned"].initial = [pin.project_id for pin in user.pins.all()]
        if section:
            self.fields = {name: field for name, field in self.fields.items() if name in SECTION_FIELDS[section]}
        if not can_edit_profile:
            for name, field in self.fields.items():
                if name != "preferred_language":
                    field.disabled = True  # rendered as disabled; the posted value is ignored, the saved one is used

    # Group the link fields into rows.
    @property
    def link_rows(self):
        return [(self[f"link{i}_kind"], self[f"link{i}_url"]) for i in range(MAX_LINKS)]

    # Normalise the display name.
    def clean_display_name(self):
        value = " ".join(self.cleaned_data["display_name"].split())
        validate_display_name(value, self.instance)
        return value

    # Remove extra spaces from the headline.
    def clean_headline(self):
        return " ".join(self.cleaned_data["headline"].split())

    # Normalise the location text.
    def clean_location(self):
        return " ".join(self.cleaned_data["location"].split())

    # Normalise the line breaks of the about text.
    def clean_about(self):
        return self.cleaned_data["about"].replace("\r\n", "\n").strip()

    # Check and normalise the separate public contact.
    def clean_contact_url(self):
        return clean_contact(self.cleaned_data["contact_url"])

    # Check the skill list and the tag limit.
    def clean_skills_text(self):
        return parse_tag_names(self.cleaned_data["skills_text"], MAX_SKILLS, _("Use at most 10 skills."))

    # At most 3 pinned projects (10 with Pro); pins saved earlier with Pro may stay (they are hidden, not deleted).
    def clean_pinned(self):
        """Free: 3. Pro: 10. After Pro ends, pins saved with Pro may stay selected (the profile shows the first three;
        the rest come back with Pro), but no new pin beyond the limit can be added."""
        pinned = list(self.cleaned_data["pinned"])
        if len(pinned) <= self.pin_limit:
            return pinned
        saved = set(self.instance.pins.values_list("project_id", flat=True)) if self.instance.pk else set()
        if len(pinned) <= PRO_PINS and {p.pk for p in pinned} <= saved:
            return pinned
        if self.pin_limit == FREE_PINS:
            raise ValidationError(_("Pin at most 3 projects."))
        raise ValidationError(_("Pin at most %(n)s projects.") % {"n": self.pin_limit})

    # Reject a paid accent without access and keep the old choice when it was not editable.
    def clean_profile_accent(self):
        value = self.cleaned_data["profile_accent"]
        if value and not self.can_accent:
            raise ValidationError(_("Available with Pro"), code="locked")
        if self.can_accent and self.add_prefix("profile_accent") in self.data:
            return value
        return self.instance.profile_accent

    # Pass an uploaded picture through the shared image pipeline.
    def _image(self, field, cleaner, limit_name):
        """Pass an uploaded picture through the shared image pipeline.

        Run an uploaded picture through the pipeline. Returns the ContentFile or None (error added)."""
        upload = self.cleaned_data.get(field)
        if not upload:
            return None
        if is_limited(limit_name, self.instance.pk, limit=20, window=3600):
            self.add_error(field, _("Too many changes in a short time. Try again in a few minutes."))
        else:
            try:
                return cleaner(upload)
            except ValidationError as error:
                self.add_error(field, error)
        return None

    # Check pictures and links; a muted person can only change the language.
    def clean(self):
        """Check pictures and links; a muted person can only change the language."""
        data = super().clean()
        user = self.instance
        self.links_clean = []
        if not self.can_edit_profile:
            return data  # nothing public is read from a muted person's form
        # Pictures: an upload wins over "use my GitHub picture", which wins over "remove".
        self.avatar_content = self._image("avatar_file", clean_avatar, "profile_image")
        if self.avatar_content is not None:
            self.avatar_source = User.AvatarSource.UPLOAD
        elif data.get("use_github_avatar") and "avatar_file" not in self.errors:
            if is_limited("avatar_github", user.pk, limit=5, window=3600):
                self.add_error("use_github_avatar", _("Too many changes in a short time. Try again in a few minutes."))
            else:
                try:
                    self.avatar_content = download_github_avatar(user)
                    self.avatar_source = User.AvatarSource.GITHUB
                except ValidationError as error:
                    self.add_error("use_github_avatar", error)
        crop_cover = partial(clean_cover, focus=data.get("cover_focus") or "center")
        self.cover_content = self._image("cover_file", crop_cover, "profile_image")
        # Links.
        seen = set()
        for i in range(MAX_LINKS):
            url, kind = data.get(f"link{i}_url"), data.get(f"link{i}_kind") or ProfileLink.Kind.WEBSITE
            if not url:
                continue
            try:
                url = clean_link(kind, url, user.github_login)
            except ValidationError as error:
                self.add_error(f"link{i}_url", error)
                continue
            if url.lower() not in seen:
                seen.add(url.lower())
                self.links_clean.append((kind, url))
        return data

    # Save the profile, pictures, links and pinned projects in one transaction.
    def save(self, commit=True):
        """Save the profile, pictures, links and pinned projects in one transaction."""
        user = super().save(commit=False)
        data = self.cleaned_data
        if not self.can_edit_profile:
            # Muted: only the language is written, and only that column, whatever else was posted.
            if "preferred_language" in self.fields:
                user.save(update_fields=["preferred_language"])
            return user
        if "profile_accent" in self.fields:
            user.profile_accent = data.get("profile_accent") or ""
        with transaction.atomic():
            if self.avatar_content is not None:
                avatars.set_avatar(user, self.avatar_content, self.avatar_source)
            elif data.get("remove_avatar"):
                avatars.remove_avatar(user)
            if self.cover_content is not None:
                avatars.set_cover(user, self.cover_content)
            elif data.get("remove_cover"):
                avatars.remove_cover(user)
            if self.section and user.pk:
                fields = [name for name in self.Meta.fields if name in self.fields]
                if self.section == "profile":
                    fields += ["avatar", "avatar_source", "cover"]
                if "profile_accent" in self.fields:
                    fields.append("profile_accent")
                user.save(update_fields=fields)
            else:
                user.save()
            if "skills_text" in self.fields:
                tags = [Tag.objects.get_or_create(slug=slug, defaults={"name": name})[0]
                        for slug, name in data["skills_text"].items()]
                user.skills.set(tags)
                user.links.all().delete()
                ProfileLink.objects.bulk_create([
                    ProfileLink(user=user, kind=kind, url=url, order=i)
                    for i, (kind, url) in enumerate(self.links_clean)
                ])
            if "pinned" in self.fields:
                # Keep the saved order (the first ones show on the profile); new pins go after, by name.
                order = {pin.project_id: pin.order for pin in user.pins.all()}
                chosen = sorted(data["pinned"], key=lambda p: (p.pk not in order, order.get(p.pk, 0), p.name.lower()))
                user.pins.all().delete()
                PinnedProject.objects.bulk_create([
                    PinnedProject(user=user, project=project, order=i)
                    for i, project in enumerate(chosen)
                ])
        return user


# Agreement to a new terms version after TERMS_VERSION changes.
class AcceptTermsForm(StyledFormMixin, forms.Form):
    """Agreement to a new terms version after TERMS_VERSION changes.

    Shown after settings.TERMS_VERSION is bumped."""

    terms = forms.BooleanField(
        required=True,
        error_messages={"required": _("Accept the updated Terms to keep using your account.")},
    )

    # Save the checked changes of this section.
    def save(self, user):
        user.terms_version_accepted = settings.TERMS_VERSION
        user.terms_accepted_at = timezone.now()
        user.save(update_fields=["terms_version_accepted", "terms_accepted_at"])


# Deletion confirmation: the person types their username.
class DeleteAccountForm(StyledFormMixin, forms.Form):
    """Deletion confirmation: the person types their username.

    The user types their username to confirm. Case and surrounding spaces do not matter."""

    confirm = forms.CharField(label=_("Type your username to confirm"), max_length=60)

    # Attach the data and field attributes of the form.
    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        widget = self.fields["confirm"].widget
        widget.attrs.update({"autocomplete": "off", "autocapitalize": "none", "autocorrect": "off", "spellcheck": "false"})

    # The typed name must match the account's username.
    def clean_confirm(self):
        """The typed name must match the account's username."""
        value = self.cleaned_data["confirm"].strip().lower()
        if value != self.user.username:
            raise ValidationError(_("This is not your username. Type it exactly as shown."), code="mismatch")
        return value
