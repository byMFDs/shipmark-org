"""Guess the framework and hosting platform from the homepage, to word fix prompts for the right stack."""

HOST_SIGNS = (
    ("Vercel", lambda h: "x-vercel-id" in h or h.get("server", "").lower() == "vercel"),
    ("Netlify", lambda h: "x-nf-request-id" in h or h.get("server", "").lower() == "netlify"),
    ("Heroku", lambda h: "vegur" in h.get("via", "").lower() or "heroku" in h.get("via", "").lower()),
    ("Render", lambda h: "rndr-id" in h or "x-render-origin-server" in h),
    ("Fly.io", lambda h: "fly-request-id" in h or h.get("server", "").lower().startswith("fly")),
    ("Railway", lambda h: "x-railway-request-id" in h or "railway" in h.get("server", "").lower()),
    ("GitHub Pages", lambda h: h.get("server", "").lower() == "github.com"),
    ("Cloudflare", lambda h: "cf-ray" in h),
    ("AWS CloudFront", lambda h: "x-amz-cf-id" in h),
)


# The most likely framework, or an empty string.
def _framework(headers, html, cookies):
    powered = headers.get("x-powered-by", "").lower()
    cookie_text = " ".join(cookies).lower()
    if "next.js" in powered or "/_next/" in html:
        return "Next.js"
    if "/_nuxt/" in html:
        return "Nuxt"
    if "/_app/immutable/" in html:
        return "SvelteKit"
    if "/_astro/" in html:
        return "Astro"
    if "/wp-content/" in html or "/wp-includes/" in html:
        return "WordPress"
    if "csrftoken=" in cookie_text or "csrfmiddlewaretoken" in html:
        return "Django"
    if "laravel_session" in cookie_text:
        return "Laravel"
    if "express" in powered:
        return "Express"
    if "php" in powered:
        return "PHP"
    if 'type="module"' in html and "/assets/index-" in html:
        return "Vite"
    return ""


def detect_stack(home):
    """A short label such as "Next.js on Vercel" (proper names only, never translated), or "" when unknown."""
    if home is None:
        return ""
    headers = {key.lower(): value for key, value in home.headers.items()}
    framework = _framework(headers, home.text[:400_000], home.headers.get_list("set-cookie"))
    host = next((name for name, sign in HOST_SIGNS if sign(headers)), "")
    return " on ".join(part for part in (framework, host) if part)
