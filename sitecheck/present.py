"""Plain-language texts for findings: what it means for a visitor, and a fix prompt to paste into an AI coding tool.

Findings in the database hold only a code, neutral parameters and short technical evidence. The words are chosen here,
when a page is shown, so the report follows the viewer's language and every string goes through gettext.
"""
from dataclasses import dataclass

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .scanner.findings import SEVERITIES, SEVERITY_ADVICE, SEVERITY_LABELS

# Appended to every fix prompt: the details are masked, and the AI tool must not print or invent secrets.
_NO_SECRETS = gettext_lazy("Never print or log secret values.")


@dataclass(frozen=True)
class Message:
    """The texts of one finding code: a title, what it means for a visitor and a fix prompt."""

    title: object
    meaning: object
    prompt: object


MESSAGES = {
    "secret-key": Message(
        gettext_lazy("%(name)s in public code"),
        gettext_lazy(
            "Anyone who opens your site can copy this key from the page or its scripts and use it as if they were "
            "you. Treat it as already stolen: replace it with a new one, then move the code that needs it to your "
            "server."),
        gettext_lazy(
            "My live site %(host)s (detected stack: %(stack)s) exposes secret keys in the JavaScript sent to the "
            "browser:\n%(details)s\n\nPlease: 1) find where each key is used in the frontend code and move those "
            "calls to a server-side endpoint (API route or serverless function) that reads the key from a "
            "server-only environment variable (no VITE_, NEXT_PUBLIC_, REACT_APP_ or EXPO_PUBLIC_ prefix); 2) make "
            "the endpoint require a signed-in user and add basic rate limiting; 3) remove the keys from all client "
            "code and from any .env file that gets bundled; 4) tell me which keys I must rotate in each provider's "
            "dashboard."),
    ),
    "google-key": Message(
        gettext_lazy("Google API key in public code"),
        gettext_lazy(
            "Google keys for Maps or Firebase are often meant to be public, but only when they are restricted to "
            "your domain and to the APIs you use. An unrestricted key can be used for paid APIs on your bill."),
        gettext_lazy(
            "My live site %(host)s (detected stack: %(stack)s) contains a Google API key in public code:\n%(details)s"
            "\n\nPlease explain how to restrict this key in Google Cloud Console to my domain (HTTP referrers) and to "
            "only the APIs the site uses, and check that the key is really meant for the browser."),
    ),
    "debug-page": Message(
        gettext_lazy("Visible to visitors: %(name)s"),
        gettext_lazy(
            "Anyone can see internal details of your app, such as code paths and settings, on this page. Turn off "
            "debug mode in production."),
        gettext_lazy(
            "My live site %(host)s (detected stack: %(stack)s) shows a debug or error page to visitors:\n%(details)s"
            "\n\nPlease turn off debug mode for production (for example DEBUG=False or NODE_ENV=production), add a "
            "plain custom error page, and make sure stack traces go only to the server log."),
    ),
    "dev-server": Message(
        gettext_lazy("Development server in use: %(name)s"),
        gettext_lazy(
            "Development servers are not made for real visitors: they expose extra endpoints, send unminified code "
            "and are slow. Deploy a production build instead."),
        gettext_lazy(
            "My live site %(host)s (detected stack: %(stack)s) is served by a development server:\n%(details)s\n\n"
            "Please set up a production build and start command for my host, and make sure the dev server is not "
            "reachable from the internet."),
    ),
    "source-maps": Message(
        gettext_lazy("Source maps can be downloaded"),
        gettext_lazy(
            "Anyone can rebuild your original frontend code, with comments and file names, from these files."),
        gettext_lazy(
            "My live site %(host)s (detected stack: %(stack)s) publishes source maps:\n%(details)s\n\nPlease turn "
            "off public source maps in the production build, or upload them only to my error-tracking tool, and "
            "check that no secret or private comment is left in the frontend code."),
    ),
    "hsts-missing": Message(
        gettext_lazy("No HSTS header"),
        gettext_lazy(
            "Browsers are not told to always use HTTPS for this site, so the first request of a visit can still go "
            "over plain HTTP."),
        gettext_lazy(
            "My live site %(host)s (detected stack: %(stack)s) does not send the Strict-Transport-Security header.\n"
            "%(details)s\n\nPlease add \"Strict-Transport-Security: max-age=31536000; includeSubDomains\" to its "
            "responses, after checking that every subdomain works over HTTPS."),
    ),
    "csp-missing": Message(
        gettext_lazy("No Content-Security-Policy"),
        gettext_lazy(
            "If someone manages to inject a script into one of your pages, nothing stops it from running and "
            "sending your visitors' data away."),
        gettext_lazy(
            "My live site %(host)s (detected stack: %(stack)s) does not send a Content-Security-Policy header.\n"
            "%(details)s\n\nPlease add a policy that allows only the scripts, styles, images and connections my "
            "site really uses. Start in report-only mode, fix what it reports, then enforce it."),
    ),
    "csp-unsafe-inline": Message(
        gettext_lazy("The Content-Security-Policy allows inline scripts"),
        gettext_lazy(
            "The 'unsafe-inline' setting lets injected inline scripts run, which removes most of the policy's "
            "protection."),
        gettext_lazy(
            "My live site %(host)s (detected stack: %(stack)s) has a Content-Security-Policy that allows "
            "'unsafe-inline' scripts:\n%(details)s\n\nPlease remove 'unsafe-inline' from script-src by using nonces "
            "or hashes for my inline scripts. Test it in report-only mode first."),
    ),
    "clickjacking": Message(
        gettext_lazy("Other sites can embed this site in a frame"),
        gettext_lazy(
            "A malicious page could show your app invisibly and trick signed-in visitors into clicking buttons."),
        gettext_lazy(
            "My live site %(host)s (detected stack: %(stack)s) can be embedded in a frame by any other site.\n"
            "%(details)s\n\nPlease add \"Content-Security-Policy: frame-ancestors 'self'\" and \"X-Frame-Options: "
            "SAMEORIGIN\" to its responses, unless the site is meant to be embedded."),
    ),
    "security-headers": Message(
        gettext_lazy("Missing small protective headers"),
        gettext_lazy(
            "These one-line headers stop browsers from guessing file types and limit what your addresses reveal to "
            "other sites."),
        gettext_lazy(
            "My live site %(host)s (detected stack: %(stack)s) is missing these response headers:\n%(details)s\n\n"
            "Please add \"X-Content-Type-Options: nosniff\" and \"Referrer-Policy: strict-origin-when-cross-origin\" "
            "to its responses."),
    ),
    "cookie-flags": Message(
        gettext_lazy("Cookies without protective flags"),
        gettext_lazy(
            "A session cookie keeps a visitor signed in; without these flags it is easier to steal or misuse."),
        gettext_lazy(
            "My live site %(host)s (detected stack: %(stack)s) sets cookies without protective flags (cookie: "
            "missing flags):\n%(details)s\n\nPlease set Secure, HttpOnly and SameSite=Lax on session cookies, and "
            "Secure on all others."),
    ),
    "server-version": Message(
        gettext_lazy("Software versions are visible in headers"),
        gettext_lazy("Exact version numbers let automated tools look up known bugs for that version."),
        gettext_lazy(
            "My live site %(host)s (detected stack: %(stack)s) reveals software versions in its response "
            "headers:\n%(details)s\n\nPlease hide the version numbers (for example server_tokens off, or remove "
            "X-Powered-By)."),
    ),
}


# Names of key types, debug pages and development servers as the viewer reads them. The scanner stores the English
# identifier; it is translated here, when a page is shown.
NAMES = {
    "OpenAI API key": gettext_lazy("OpenAI API key"),
    "Anthropic API key": gettext_lazy("Anthropic API key"),
    "OpenRouter API key": gettext_lazy("OpenRouter API key"),
    "Groq API key": gettext_lazy("Groq API key"),
    "xAI API key": gettext_lazy("xAI API key"),
    "Replicate API token": gettext_lazy("Replicate API token"),
    "Hugging Face token": gettext_lazy("Hugging Face token"),
    "Stripe live secret key": gettext_lazy("Stripe live secret key"),
    "Stripe test secret key": gettext_lazy("Stripe test secret key"),
    "AWS access key ID": gettext_lazy("AWS access key ID"),
    "GitHub token": gettext_lazy("GitHub token"),
    "Supabase secret key": gettext_lazy("Supabase secret key"),
    "Slack token": gettext_lazy("Slack token"),
    "Slack webhook URL": gettext_lazy("Slack webhook URL"),
    "Discord webhook URL": gettext_lazy("Discord webhook URL"),
    "Telegram bot token": gettext_lazy("Telegram bot token"),
    "SendGrid API key": gettext_lazy("SendGrid API key"),
    "Resend API key": gettext_lazy("Resend API key"),
    "Private key": gettext_lazy("Private key"),
    "Database connection string with a password": gettext_lazy("Database connection string with a password"),
    "Supabase service_role key": gettext_lazy("Supabase service_role key"),
    "Google Gemini API key": gettext_lazy("Google Gemini API key"),
    "Django debug page": gettext_lazy("Django debug page"),
    "Werkzeug interactive debugger": gettext_lazy("Werkzeug interactive debugger"),
    "Python traceback": gettext_lazy("Python traceback"),
    "Laravel / Ignition error page": gettext_lazy("Laravel / Ignition error page"),
    "PHP error with file paths": gettext_lazy("PHP error with file paths"),
    "PHP warning with file paths": gettext_lazy("PHP warning with file paths"),
    "Ruby on Rails routing error page": gettext_lazy("Ruby on Rails routing error page"),
    "Symfony debug toolbar": gettext_lazy("Symfony debug toolbar"),
    "ASP.NET detailed error page": gettext_lazy("ASP.NET detailed error page"),
    "Node.js stack trace": gettext_lazy("Node.js stack trace"),
    "Vite development server": gettext_lazy("Vite development server"),
    "Next.js development mode": gettext_lazy("Next.js development mode"),
    "Webpack dev server": gettext_lazy("Webpack dev server"),
}


# Fill a text with its values; a broken translation (a lost placeholder) falls back to the text as written.
def _fill(text, values):
    try:
        return str(text) % values
    except (KeyError, ValueError, TypeError):
        return str(text)


# The stack label for a prompt, or a neutral word when nothing was recognised.
def _stack_text(stack):
    return stack or _("not detected")


def describe(finding, host, stack=""):
    """The display data of one stored finding: title, meaning, fix prompt, severity label and evidence.

    An unknown code (from a newer or older version) still renders, with its code as the title, so a page never fails.
    """
    message = MESSAGES.get(finding["code"])
    params = {key: str(NAMES.get(value, value)) for key, value in finding.get("params", {}).items()}
    details = "\n".join(f"- {line}" for line in finding.get("evidence", []))
    values = {"host": host, "stack": _stack_text(stack), "details": details or "-", **params}
    if message is None:
        title, meaning, prompt = finding["code"], "", ""
    else:
        title = _fill(message.title, values)
        meaning = str(message.meaning)
        prompt = f"{_fill(message.prompt, values)}\n\n{_NO_SECRETS}"
    severity = finding["severity"]
    return {
        "title": title,
        "meaning": meaning,
        "prompt": prompt,
        "severity": severity,
        "severity_label": SEVERITY_LABELS.get(severity, severity),
        "advice": SEVERITY_ADVICE.get(severity, ""),
        "evidence": finding.get("evidence", []),
        "fingerprint": finding.get("fingerprint", ""),
    }


# The display data of every finding of a stored check, most severe first (they are stored in that order).
def describe_all(check):
    return [describe(finding, check.domain, check.stack) for finding in check.findings]


# Count lines such as "2 Critical" for the summary, in severity order, skipping zeros.
def count_lines(counts):
    return [{"severity": name, "label": SEVERITY_LABELS[name], "count": counts.get(name, 0)}
            for name in SEVERITIES if counts.get(name, 0)]


# Why the site could not be reached, in plain words, for a reason code stored on a check.
def unreachable_text(code):
    texts = {
        "dns": gettext_lazy("The domain did not answer in DNS. Try again in a few minutes."),
        "private_ip": gettext_lazy("The domain points to a private network, so it cannot be checked from the internet."),
        "timeout": gettext_lazy("The site did not answer in time. Is it up?"),
        "connect": gettext_lazy("Could not connect to the site over HTTPS. Is it up and public?"),
        "host_not_allowed": gettext_lazy("The site sends visitors to a different domain. Only your verified domain is checked."),
        "too_many_redirects": gettext_lazy("The site redirects too many times."),
        "too_large": gettext_lazy("The page is too large to check."),
    }
    return str(texts.get(code, gettext_lazy("The check could not finish. Try again later.")))


# What the owner needs to do first, in plain words, for a gate state that says no.
def locked_text(state):
    texts = {
        "unpublished": gettext_lazy("Site checks run only for published projects. Publish this project first."),
        "no_domain": gettext_lazy("Site checks run only on a domain you have proved is yours. Add your live address first."),
        "unverified": gettext_lazy("Site checks run only on a domain you have proved is yours. Verify your domain first."),
        "suspended": gettext_lazy("Your account cannot run site checks right now."),
    }
    return str(texts.get(state, gettext_lazy("You cannot run a site check for this project.")))
