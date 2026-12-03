"""Analysers: turn collected data into findings. Pure functions: no network, no database."""
import re
from urllib.parse import urlsplit

from .findings import Finding
from .secrets import find_secrets

DEBUG_SIGNS = (
    ("Django debug page", "high", ("You're seeing this error because you have", "DEBUG = True")),
    ("Werkzeug interactive debugger", "critical", ("Werkzeug Debugger",)),
    ("Werkzeug interactive debugger", "critical", ("The debugger caught an exception",)),
    ("Python traceback", "high", ("Traceback (most recent call last)",)),
    ("Laravel / Ignition error page", "high", ("Ignition", "laravel")),
    ("PHP error with file paths", "medium", ("<b>Fatal error</b>:", " on line <b>")),
    ("PHP warning with file paths", "medium", ("<b>Warning</b>:", " on line <b>")),
    ("Ruby on Rails routing error page", "high", ("Routing Error", "Rails.root")),
    ("Symfony debug toolbar", "high", ("sf-toolbar",)),
    ("ASP.NET detailed error page", "high", ("Server Error in '/' Application", "Stack Trace")),
    ("Node.js stack trace", "high", ("at Layer.handle", "node_modules/express")),
)
DEV_SERVER_SIGNS = (
    ("Vite development server", ("/@vite/client",)),
    ("Next.js development mode", ('"buildId":"development"',)),
    ("Webpack dev server", ("webpack-dev-server", "sockjs-node")),
)
SESSION_COOKIE = re.compile(r"(sess|sid|auth|token|jwt|login|remember)", re.I)
VERSION = re.compile(r"\d+\.\d+")
HSTS_MIN_AGE = 15552000  # about six months


# The path part of a URL, for compact evidence (the host is already known).
def _path(url):
    parts = urlsplit(url)
    return parts.path + (f"?{parts.query}" if parts.query else "")


# Run every analyser on what was collected and return the findings.
def analyse(collected):
    findings = []
    for analyser in (secrets, debug, source_maps, hsts, headers, cookies, server_version):
        findings += analyser(collected)
    return findings


# Known secret key formats in the page and its files. Evidence holds the masked value and the file path only.
def secrets(collected):
    found = {}
    for url, text in collected.sources:
        for hit in find_secrets(text, url):
            found.setdefault(hit.fingerprint, hit)
    findings = []
    for hit in found.values():
        key = hit.key_type
        code = "google-key" if key.slug == "google" else "secret-key"
        findings.append(Finding(
            check="exposed-api-keys", severity=key.severity, code=code, params={"name": key.name},
            evidence=[f"{hit.masked} — {_path(hit.location)}"], location=_path(hit.location),
            fingerprint=hit.fingerprint,
        ))
    return findings


# Debug pages shown on the homepage and development servers behind it.
def debug(collected):
    home = collected.home
    if home is None:
        return []
    findings = []
    text = home.text[:600_000]
    for name, severity, needles in DEBUG_SIGNS:
        if all(needle in text for needle in needles):
            findings.append(Finding(check="debug-mode", severity=severity, code="debug-page", params={"name": name},
                                    evidence=[needles[0]], fingerprint=f"debug-mode:debug-page:{name}"))
            break
    for name, needles in DEV_SERVER_SIGNS:
        if any(needle in text for needle in needles):
            findings.append(Finding(check="debug-mode", severity="high", code="dev-server", params={"name": name},
                                    evidence=[needles[0]], fingerprint=f"debug-mode:dev-server:{name}"))
    return findings


# Source map files that can be downloaded by anyone.
def source_maps(collected):
    public = [url for url, status, kind in collected.maps if status == 200 and "html" not in kind]
    if not public:
        return []
    return [Finding(check="source-maps", severity="low", code="source-maps",
                    evidence=[_path(url) for url in public], fingerprint="source-maps:public")]


# Lowercased headers of the homepage answer, or None.
def _home_headers(collected):
    home = collected.home
    return None if home is None else {key.lower(): value for key, value in home.headers.items()}


# Strict-Transport-Security on the homepage answer.
def hsts(collected):
    found = _home_headers(collected)
    if found is None or found.get("strict-transport-security"):
        return []
    return [Finding(check="hsts", severity="low", code="hsts-missing", evidence=["Strict-Transport-Security"])]


# Content-Security-Policy, frame protection, nosniff and referrer policy.
def headers(collected):
    found = _home_headers(collected)
    if found is None:
        return []
    findings = []
    csp = found.get("content-security-policy", "")
    if not csp:
        findings.append(Finding(check="content-security-policy", severity="low", code="csp-missing",
                                evidence=["Content-Security-Policy"]))
    elif "'unsafe-inline'" in csp and "script-src" in csp and "nonce-" not in csp and "strict-dynamic" not in csp:
        findings.append(Finding(check="content-security-policy", severity="info", code="csp-unsafe-inline",
                                evidence=[f"content-security-policy: {csp[:160]}"]))
    if not ("frame-ancestors" in csp or found.get("x-frame-options")):
        findings.append(Finding(check="clickjacking", severity="low", code="clickjacking",
                                evidence=["X-Frame-Options", "Content-Security-Policy: frame-ancestors"]))
    missing = []
    if found.get("x-content-type-options", "").lower() != "nosniff":
        missing.append("X-Content-Type-Options: nosniff")
    if not found.get("referrer-policy"):
        missing.append("Referrer-Policy")
    if missing:
        findings.append(Finding(
            check="security-headers", severity="low" if "X-Content-Type-Options: nosniff" in missing else "info",
            code="security-headers", evidence=missing, fingerprint="security-headers:" + ",".join(missing)))
    return findings


# Secure, HttpOnly and SameSite on the cookies the homepage sets (names only, values are never read).
def cookies(collected):
    home = collected.home
    if home is None:
        return []
    problems = []
    for cookie in home.headers.get_list("set-cookie"):
        name = cookie.split("=", 1)[0].strip()
        attrs = cookie.lower()
        sessionish = bool(SESSION_COOKIE.search(name)) and "csrf" not in name.lower()
        missing = []
        if "; secure" not in attrs:
            missing.append("Secure")
        if sessionish and "httponly" not in attrs:
            missing.append("HttpOnly")
        if sessionish and "samesite" not in attrs:
            missing.append("SameSite")
        if missing:
            problems.append((name, missing, sessionish))
    if not problems:
        return []
    severe = any(sessionish and ("HttpOnly" in missing or "Secure" in missing) for _n, missing, sessionish in problems)
    return [Finding(
        check="cookie-flags", severity="medium" if severe else "low", code="cookie-flags",
        evidence=[f"{name}: {', '.join(missing)}" for name, missing, _s in problems[:6]],
        fingerprint="cookie-flags:" + ",".join(sorted(name for name, _m, _s in problems)),
    )]


# Software versions in Server and X-Powered-By.
def server_version(collected):
    found = _home_headers(collected)
    if found is None:
        return []
    shown = [f"{name}: {found[name]}" for name in ("server", "x-powered-by", "x-aspnet-version")
             if name in found and VERSION.search(found[name])]
    if not shown:
        return []
    return [Finding(check="server-version", severity="low", code="server-version", evidence=shown)]
