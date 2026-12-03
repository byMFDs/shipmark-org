"""The single source of the brand: name, tagline, contacts, logo files.

Single source of branding. Edit this file to rebrand the site.

Exposed to every template as `brand` (see config/context_processors.py).
Logo paths are relative to the static folder: replace the files to change the logo.
"""
from django.utils.translation import gettext_lazy as _

# SITE_NAME is used in running text and in the logo ("Shipmark").
SITE_NAME = "Shipmark"
# Shown where a URL is natural: footer, badges, profile URL, embed snippets. No scheme, no slash.
SITE_DOMAIN = "shipmark.org"
TAGLINE = _("Proof, not promises.")
CONTACT_EMAIL = "shipmark.org@gmail.com"
# Who runs the site is not branding: Privacy and Terms take it from the environment (LEGAL_OPERATOR_NAME,
# LEGAL_CONTACT_EMAIL; config/settings/base.py). The footer shows only "© <year> SITE_NAME".

# Label -> URL. Shown in the footer once the design exists. Empty for now.
SOCIAL_LINKS = {}

LOGO = "brand/logo.svg"
LOGO_MARK = "brand/logo-mark.svg"
# Light-colored copies for dark backgrounds (the admin in dark mode). Same shapes: change both together.
LOGO_DARK = "brand/logo-dark.svg"
LOGO_MARK_DARK = "brand/logo-mark-dark.svg"
# Tab icon, also served at /favicon.ico, the touch icon and the square app icon. All drawn from the vector logo by
# `python manage.py make_icons` (pages/brand_icons.py).
FAVICON_ICO = "brand/favicon.ico"
APPLE_TOUCH_ICON = "brand/apple-touch-icon.png"
APP_ICON = "brand/app-icon-512.png"
OG_DEFAULT_IMAGE = "brand/og-default.png"

# Name of the domain verification record: TXT "shipmark-verify=<token>" and
# <meta name="shipmark-verify">. Do NOT change it after launch: every verified domain
# would fail its next re-check and lose the Live hallmark.
VERIFY_TOKEN_NAME = "shipmark-verify"
