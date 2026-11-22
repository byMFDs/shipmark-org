# Tests for badge responses, SVG contents and the embed panel.
import xml.etree.ElementTree as ET

from django.test import TestCase, override_settings
from django.utils import timezone
from django.utils.translation import override
from django.urls import reverse
from django.conf import settings

from verification.models import RepoLink

from . import badges
from .models import Project
from .tests import make_project, make_user

SVG_NS = "{http://www.w3.org/2000/svg}"


# Parse the SVG and return the root element.
def parse(response):
    return ET.fromstring(response.content)  # raises if the SVG is not well-formed XML


class BadgeResponseTests(TestCase):
    """Badge responses: cache, CSP, neutral badge."""
    # Prepare a visible owner and a project.
    def setUp(self):
        self.ana = make_user("ana")
        self.project = make_project(self.ana, name="Tallyhook", repo_full_name="ana/tallyhook")
        RepoLink.objects.create(project=self.project, repo_full_name="ana/tallyhook", github_repo_id=1,
                                is_owner=True, checked_at=timezone.now())

    # Build the project badge route.
    def url(self, project=None):
        project = project or self.project
        return reverse("projects:badge_project", args=[project.owner.username, project.slug])

    # Confirm the headers and content of the project SVG.
    def test_project_badge_headers_and_content(self):
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/svg+xml; charset=utf-8")
        self.assertIn("max-age=3600", response["Cache-Control"])
        self.assertIn("public", response["Cache-Control"])
        root = parse(response)
        self.assertEqual(root.tag, SVG_NS + "svg")
        self.assertIn("Tallyhook", root.get("aria-label"))
        self.assertIn("Repo owner", root.get("aria-label"))

    # Check there are no cookies even after sign-in.
    def test_no_cookies_even_for_a_signed_in_visitor(self):
        self.client.force_login(self.ana)
        for url in (self.url(), reverse("projects:badge_profile", args=["ana"]),
                    reverse("projects:badge_project", args=["nobody", "nothing"])):
            response = self.client.get(url)
            self.assertNotIn("Set-Cookie", response.headers, url)
            self.assertEqual(len(response.cookies), 0, url)
            vary = response.headers.get("Vary", "")
            self.assertNotIn("Cookie", vary, url)
            self.assertNotIn("Accept-Language", vary, url)

    # Compare the neutral SVGs of a draft, a hidden and an unknown project.
    def test_hidden_draft_and_unknown_give_the_same_neutral_badge(self):
        hidden = make_project(self.ana, name="Hidden one", status=Project.Status.HIDDEN)
        draft = make_project(self.ana, name="Draft one", status=Project.Status.DRAFT)
        unknown = self.client.get(reverse("projects:badge_project", args=["ana", "nothing-here"]))
        self.assertEqual(unknown.status_code, 200)
        self.assertIn("not found", unknown.content.decode())
        for project in (hidden, draft):
            response = self.client.get(self.url(project))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, unknown.content)  # nothing tells the cases apart
            self.assertNotIn(project.name, response.content.decode())

    # Confirm the neutral SVG of a suspended owner.
    def test_suspended_owner_gives_neutral_badge(self):
        self.ana.is_suspended = True
        self.ana.save()
        self.assertIn("not found", self.client.get(self.url()).content.decode())
        self.assertIn("not found", self.client.get(reverse("projects:badge_profile", args=["ana"])).content.decode())

    # Check that the name ignores letter case.
    def test_username_is_case_insensitive(self):
        url = reverse("projects:badge_project", args=["ANA", self.project.slug])
        self.assertNotIn("not found", self.client.get(url).content.decode())

    # Count only stamps of published projects in the profile SVG.
    def test_profile_badge_counts_hallmarks_of_published_projects_only(self):
        make_project(self.ana, name="Secret", status=Project.Status.DRAFT, repo_full_name="ana/secret")
        response = self.client.get(reverse("projects:badge_profile", args=["ana"]))
        self.assertEqual(response["Content-Type"], "image/svg+xml; charset=utf-8")
        self.assertIn("1 hallmark", response.content.decode())
        self.assertNotIn("1 hallmarks", response.content.decode())
        parse(response)

    # Confirm the neutral SVG of an unknown profile.
    def test_unknown_profile_is_neutral(self):
        response = self.client.get(reverse("projects:badge_profile", args=["ghost"]))
        self.assertEqual(response.status_code, 200)
        self.assertIn("not found", response.content.decode())

    # Refuse POST to the SVG.
    def test_post_is_not_allowed(self):
        self.assertEqual(self.client.post(self.url()).status_code, 405)


class BadgeSvgTests(TestCase):
    """Contents of SVG badges."""
    # Check that every public badge uses the same rounded clip and matching inset border.
    def test_badges_have_rounded_backgrounds_and_borders(self):
        examples = {
            "project": badges.project_badge("Tally", {"live"}),
            "classic": badges.profile_badge("ana", 1),
            "neutral": badges.not_found_badge(),
        }
        for style in badges.PRO_STYLES:
            examples[style] = badges.styled_profile_badge("ana", style, verified=1, weeks=1)
        for language, _name in settings.LANGUAGES:
            with override(language):
                examples[f"builder/{language}"] = badges.profile_badge("ana", 1, builder=(1, 1))
        for name, svg in examples.items():
            with self.subTest(name=name):
                root = ET.fromstring(svg)
                width, height = root.get("width"), root.get("height")
                self.assertEqual(root.get("viewBox"), f"0 0 {width} 28")
                clip = root.find(SVG_NS + "clipPath")
                clip_rect = clip.find(SVG_NS + "rect")
                self.assertEqual((clip_rect.get("width"), clip_rect.get("height")), (width, height))
                self.assertEqual(root.find(SVG_NS + "g").get("clip-path"), f"url(#{clip.get('id')})")
                border = root.find(SVG_NS + "rect")
                self.assertEqual(float(clip_rect.get("rx")), 7)
                self.assertEqual(float(border.get("rx")) + 0.5, float(clip_rect.get("rx")))

    # Confirm safe XML for special characters in the name.
    def test_hostile_names_stay_valid_xml(self):
        for name in ('<script>alert(1)</script>', 'a & b "quoted" \'x\'', "ctrl\x00\x08char", "rtl‮evil", "]]> <![CDATA["):
            root = ET.fromstring(badges.project_badge(name, {"live"}))
            self.assertEqual(root.tag, SVG_NS + "svg")
            self.assertNotIn("<script", badges.project_badge(name, set()))

    # Cut names that are too long.
    def test_long_names_are_cut(self):
        svg = badges.project_badge("W" * 200, set())
        self.assertIn("…", svg)
        self.assertLess(float(ET.fromstring(svg).get("width")), 400)

    # Confirm Cyrillic and empty names.
    def test_cyrillic_and_empty_names(self):
        ET.fromstring(badges.project_badge("Тестовий проєкт", {"authored", "live", "steady"}))
        self.assertIn("Project", badges.project_badge("\x00", set()))

    # Check there are no external SVG resources.
    def test_no_external_resources(self):
        svg = badges.project_badge("X", {"authored", "live", "steady"})
        self.assertEqual(svg.count("http"), 1)  # only the xmlns namespace
        for forbidden in ("<image", "@import", "<script", "<foreignObject"):
            self.assertNotIn(forbidden, svg)
        self.assertIn("font-family", svg)


class EmbedPanelTests(TestCase):
    """The badge embed panel."""
    # Prepare a project for the badge panel check.
    def setUp(self):
        self.ana = make_user("ana")
        self.project = make_project(self.ana, name="Tally [one]")

    # Show badge codes to the project and profile owner.
    def test_owner_sees_snippets_on_project_and_share_settings(self):
        self.client.force_login(self.ana)
        page = self.client.get(self.project.get_absolute_url())
        self.assertContains(page, "Embed badge")
        self.assertContains(page, "http://localhost:8000/badge/ana/%s.svg" % self.project.slug)  # dev SITE_URL
        self.assertEqual(page.context["embed"]["markdown"].count("["), 2)  # only the link and image openers: brackets in the name are dropped
        profile = self.client.get(reverse("accounts:profile", args=["ana"]))
        self.assertNotContains(profile, "Embed badge")
        share = self.client.get(reverse("accounts:settings") + "?section=share")
        self.assertContains(share, "http://localhost:8000/badge/ana.svg")
        self.assertContains(share, "?style=builder")

    # Compare the embed code with the canonical SITE_URL.
    @override_settings(SITE_URL="https://shipmark.org")
    def test_snippets_use_the_canonical_site_url_not_the_request_host(self):
        self.client.force_login(self.ana)
        page = self.client.get(self.project.get_absolute_url(), HTTP_HOST="localhost:8000")
        embed = page.context["embed"]
        badge = "https://shipmark.org/badge/ana/%s.svg" % self.project.slug
        self.assertEqual(embed["badge_url"], badge)
        self.assertIn(f"]({badge})](https://shipmark.org{self.project.get_absolute_url()})", embed["markdown"])
        self.assertIn(f'<a href="https://shipmark.org{self.project.get_absolute_url()}"><img src="{badge}"', embed["html"])
        for text in (embed["markdown"], embed["html"]):
            self.assertNotIn("localhost", text)
        html = page.content.decode()
        # The preview on our own page loads the badge from this server (CSP img-src 'self').
        self.assertIn(f'<img src="/badge/ana/{self.project.slug}.svg"', html)
        self.assertIn(f'<link rel="canonical" href="https://shipmark.org{self.project.get_absolute_url()}">', html)
        self.assertIn(f'<meta property="og:url" content="https://shipmark.org{self.project.get_absolute_url()}">', html)
        self.assertIn(f'<meta property="og:image" content="https://shipmark.org/u/ana/{self.project.slug}/og/', html)
        self.assertIn("for a GitHub README", html)

    # Hide the panel for guests and drafts.
    def test_others_and_drafts_get_no_panel(self):
        other = make_user("bob")
        self.client.force_login(other)
        self.assertNotContains(self.client.get(self.project.get_absolute_url()), "Embed badge")
        self.assertNotContains(self.client.get(reverse("accounts:profile", args=["ana"])), "Embed badge")
        self.client.force_login(self.ana)
        draft = make_project(self.ana, name="Draft", status=Project.Status.DRAFT)
        self.assertNotContains(self.client.get(draft.get_absolute_url()), "Embed badge")
