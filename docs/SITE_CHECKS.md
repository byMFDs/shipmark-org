# Site checks

A signed-in owner can scan the live site of one of their projects for leaked keys and risky settings, read the result
in plain language, copy a ready-made fix prompt for an AI coding tool, and have the site re-checked once a day.

The feature is **off by default** (`SITE_CHECKS_ENABLED`). There is no anonymous or standalone scanner.

## Who can run a check

All of these must be true, and the **service layer** (`sitecheck/service.py`) enforces them, not only the view or the
template:

1. The person is signed in and is the **owner** of the project (anyone else gets a 404 on every site check URL).
2. The owner's account is active and not suspended.
3. The project is **published**.
4. The project's live address is on a domain that is **verified now** (`verification.domain.is_live`: a verified row for
   the current domain, confirmed within the last 35 days).

If something is missing, the project page shows a locked state that says what is needed, with a link to that step.

The host that is scanned is **never an argument**. It is read from the project's own saved live URL. No route takes a
URL, domain or host: the only parameters are the owner's username and the project slug, and `POST` bodies, query strings
and headers are ignored (`sitecheck/test_views.py::InjectionTests`).

## What is checked

Passive checks only. The scanner downloads the homepage (`https://<verified host>/`), then the scripts and stylesheets
that page references (up to 20 scripts, 5 stylesheets), the code-split chunks those scripts import, and up to 3 source
map files they name (`HEAD` only). Everything is on the verified host or its `www` twin.

| Check | Finding |
|---|---|
| Secret keys in public code | About 20 key formats (OpenAI, Anthropic, Stripe, AWS, GitHub, Supabase service role, database URLs with a password, private keys, and more) in the page and its scripts and stylesheets. Google API keys are reported at low severity. |
| Debug pages and dev servers | Django, Werkzeug, Rails, Laravel, PHP, ASP.NET and similar error pages on the homepage; Vite, Webpack and Next.js development servers |
| Source maps | `.map` files named by the scripts that can be downloaded |
| HSTS | `Strict-Transport-Security` missing |
| Content-Security-Policy | Missing, or allowing `'unsafe-inline'` scripts |
| Clickjacking | No `X-Frame-Options` and no CSP `frame-ancestors` |
| Small headers | `X-Content-Type-Options: nosniff`, `Referrer-Policy` |
| Cookies | `Secure`, `HttpOnly`, `SameSite` on cookies the homepage sets (names only; values are never read) |
| Server versions | Version numbers in `Server` and `X-Powered-By` |

Each finding carries a severity (critical, high, medium, low, note), a plain sentence on what it means for a visitor,
masked evidence, and a fix prompt.

## What is not checked

The old standalone scanner (branch `upgrade`) had deeper checks. They are **deliberately not ported**, because they are
not passive:

- Probing paths (`/.env`, `/.git/`, `/admin/`, `/phpmyadmin/`, backups, `.sql` dumps), also called fuzzing.
- Asking a Supabase or Firebase project, with its public key, whether tables or the database answer anonymous reads.
- The extra request for a made-up path to see the 404 page.
- The `http://` to `https://` redirect test, the raw TLS certificate check, and SPF/DMARC lookups in DNS.
- Anything on another host: no third-party scripts, no CDN, no sibling subdomains (`api.example.com` is not scanned when
  `example.com` is the verified domain).
- Crawling beyond the files the page itself references; submitting forms; logging in; guessing credentials.

It also does not prove that a site is safe. "No problems found" means none of the checks above matched.

## Safety rules

- All requests use `verification.net.safe_fetch`: only `http`/`https` on ports 80 and 443, DNS resolved and every address
  checked (private, loopback, link-local, CGNAT and reserved ranges are refused, including IPv4 inside IPv6), the
  connection pinned to the checked address, 5 s per request, bodies limited in size after decompression.
- `safe_fetch` has an `allowed_hosts` option used by site checks: **every hop**, including each redirect, must be the
  verified host or its `www` twin, otherwise the fetch is refused before any connection is made
  (`host_not_allowed`). A site that redirects elsewhere is reported as "sends visitors to a different domain".
- A whole check has a 20 second deadline and a total limit on downloaded script and stylesheet text.
- **Masking.** Every detected secret is masked before it is stored or shown: the first 4 and last 4 characters only
  (2 characters for values of 16 or fewer; a connection string loses its password; a private key shows only its marker
  line). The fingerprint that links the same finding across checks is a hash. The downloaded page and scripts are never
  stored. Tests assert that no full secret appears in any stored column, page or prompt.
- The database stores codes and neutral data (`SiteCheck.findings`), not sentences, so reports are translated when shown.

## Limits

| Limit | Value |
|---|---|
| Manual checks per project | 1 per 10 minutes |
| Manual checks per user | 10 per 24 hours (all projects together) |
| Scheduled checks per project | 1 per 24 hours |
| Stored checks per project | newest 30 |

Failed attempts (site unreachable) count toward the manual limits. Limits are kept in the database, so they hold across
web workers.

## Turning it on (Heroku)

1. Deploy the code. The release phase runs `migrate`, which creates the `sitecheck_sitecheck` table (migration
   `sitecheck/0001_initial`). The table is empty and nothing reads it while the flag is off.
2. Switch the feature on:

   ```bash
   heroku config:set SITE_CHECKS_ENABLED=true
   ```

   Accepted values for "on" are `true`, `1`, `yes`, `on`. Unset or anything else means off. Off means: no section on the
   project page, every site check URL answers 404, and the command does nothing.
3. Add the daily re-check in Heroku Scheduler (**Add job**, frequency **Every day**), with this command:

   ```bash
   python manage.py run_site_checks
   ```

   Nothing in the code adds a scheduler job. The command is safe to add before the flag is on: it prints
   `Site checks are switched off` and exits.

To switch the feature off again: `heroku config:unset SITE_CHECKS_ENABLED`. Stored checks stay in the database.

## The daily command

`python manage.py run_site_checks [--limit N]` looks at published projects whose owner has run at least one check (nothing
is scanned that the owner never asked for). For each, in order:

1. The gate applies again (published, verified now, owner in good standing). Otherwise the project is skipped.
2. A project checked in the last 24 hours is skipped. The run is claimed with a compare-and-swap on `checked_at`, so two
   overlapping runs cannot check the same project twice.
3. After the scan, a result is stored **only when the findings changed** (compared by a hash of the finding
   fingerprints and the error code). When nothing changed, the previous check's `checked_at` moves forward ("still the
   same as of ...") and no row is added.

It prints one line, for example `Stored 1, unchanged 12, skipped 3, errors 0.`, and logs errors per project without
stopping the run. `--limit` (default 200) caps the projects checked in one run.

## Files

| Path | What |
|---|---|
| `sitecheck/scanner/` | Collector, analysers, secret patterns and masking, stack detection. No database, no Django request. |
| `sitecheck/service.py` | The gate, rate limits, running and storing checks, the daily logic. |
| `sitecheck/present.py` | All display texts (gettext): titles, meanings, fix prompts, reasons. |
| `sitecheck/views.py`, `urls.py` | `POST .../site-check/run/` and `GET .../site-check/` (owner only, `noindex`). |
| `sitecheck/flags.py` | `SITE_CHECKS_ENABLED` and the decorator that makes every view 404 while off. |
| `templates/sitecheck/` | The project page section and the report. Existing components and tokens only. |
| `static/css/pages/sitecheck.css` | Spacing and a severity edge for the report, from the shared tokens. |

## Tests

`python manage.py test sitecheck --settings=config.settings.dev` runs everything for this feature with no network:
scanner tests on fixture HTML and JS, gating (anonymous, stranger, draft, unverified, stale proof, suspended), URL
injection, SSRF (private IPs, localhost, redirects to private or other hosts, through the real `safe_fetch` with mocked
DNS and HTTP), masking, rate limits, the flag, and the daily command.
