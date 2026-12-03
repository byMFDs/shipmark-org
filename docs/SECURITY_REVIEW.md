# Перевірка безпеки Shipmark

Стан на 21 листопада 2026 року (фінальний аудит, гілка `upgrade`). Перевірено весь код, не лише зміни.
Кожне виправлення має тест. Що не можна перевірити локально — у розділі «Залишкові ризики».

## Що перевірено

| Область | Як перевірено | Результат |
|---|---|---|
| Права доступу й IDOR | Матриця GET через Django client (`pages.test_routes`: гість, учасник, власник, чужий, staff без прав, модератор, суперкористувач, mute, ban); тести підміни id/власника в `projects.tests`, `accounts.tests`, `community.tests`, `moderation.test_mod` | Чужі чернетки й приховані об'єкти — 404. Усі view, що пишуть дані, перевіряють власника (`owned_project`, `own_thread`, `own_reply`). Підміна полів форми (`author`, `status`, `pinned`) ігнорується. |
| CSRF | `grep csrf_exempt` по всьому коду; `config.test_launch_security` (POST без токена на кожну групу дій) | `csrf_exempt` лише на трьох маршрутах: вебхук Billing і вебхук пошти (обидва перевіряють підпис/автентифікацію до роботи з базою) та one-click відписка RFC 8058 (діє лише підписаний токен, вимикає одну категорію). fetch надсилає `X-CSRFToken`. |
| XSS | `grep mark_safe` / `|safe`; тести `test_markdown_is_sanitized`, екранування в SVG, OG, JSON-LD, листах | `mark_safe` лише для SVG з репозиторію, JSON-LD (екранує `<`, `>`, `&`) і markdown після `nh3`. Усі `|safe` у шаблонах — поля `*_html`, які проходять `render_user_markdown` → `nh3`. `javascript:` і `data:` посилання вирізаються (тести в `projects.tests`). SVG-бейджі будуються з екранованого тексту, мають власну жорстку CSP. |
| SSRF | `grep httpx` | `httpx` лише в `verification/net.py` (`safe_fetch`), `verification/repo.py` (фіксований GitHub API) і `billing/providers/paddle.py` (фіксований API Paddle). Тест `test_net` стежить, щоб нових клієнтів не з'явилось. `safe_fetch`: http/https, порти 80/443, блок приватних/loopback/link-local/CGNAT/multicast для IPv4 і IPv6, перевірка кожного редиректу (≤3), 5 с, 512 КБ. |
| Відкриті редиректи | `grep url_has_allowed_host_and_scheme` | `next=` при вході й виході, повернення після follow/like, мовний перемикач, `/mod/` — лише адреси цього сайту. Visit live і Contact ведуть лише на збережену й перевірену адресу (`safe_live_url`, `contact.py`), checkout — лише на фіксовані платіжні хости. |
| Завантаження файлів | `projects/images.py`, `support/forms.py`, тести скриншотів, аватарів і вкладень | Лише JPEG/PNG/WebP за вмістом (Pillow), SVG і HTML не приймаються, перекодування у WebP без метаданих, 5 МБ і ліміт пікселів, випадкові імена. Вкладення підтримки — у приватному сховищі без URL. |
| Ліміти частоти | `grep is_limited` | Створення й редагування проєктів, скриншоти, журнал, перевірки домену й репозиторію, лайки, підписки, скарги, підтримка, пошук людей, експорт і видалення акаунта, вхід в адмінку й демо-вхід. IP за роутером Heroku береться з довіреного проксі (`CLIENT_IP_HEADER`, `TRUSTED_PROXY_COUNT`; тест `support.test_proxy_ip`: підробка лівої частини `X-Forwarded-For` не обходить ліміт). |
| Вебхуки | `billing/webhooks.py`, `emails/webhooks.py`, тести | Підпис і мітка часу перевіряються до запису в базу, тіло обмежене за розміром, `BillingEvent` унікальний за (провайдер, id події) — повтор не застосовується двічі; помилка бази повертає 500, щоб провайдер повторив. |
| Підписані токени | `emails/tokens.py`, тести | Відписка — 90 днів, підтвердження адреси — 3 дні з відбитком адреси; підробка й прострочення відхиляються; журнали приховують обидва шляхи з токенами. |
| Секрети й приватні дані | `config/errorlog.py`, `config.test_launch_security`, `config.test_errors` | Секрети лише з env. Журнали прибирають паролі, токени, адреси, IP й імена в шляхах. Експорт не містить даних інших людей і платіжних даних. IP та user agent ніде не зберігаються (статистика — лише агреговані лічильники). |
| Production-налаштування | `check --deploy` з production-налаштуваннями (тест `ProductionSettingsTests` і ручний запуск) | Без попереджень: HSTS, secure cookies, `SECURE_PROXY_SSL_HEADER`, SSL redirect. CSP без `unsafe-inline` (шаблони не мають вбудованих скриптів і стилів — тест), `frame-ancestors 'none'`, Referrer-Policy, `nosniff`, Permissions-Policy. Адмінка лише за `ADMIN_URL` (типовий `/admin/` у production заборонений), лише staff, вхід обмежений. |
| Тестові дані в production | `config/settings/prod.py`, `config.test_heroku` | `TEST_DATA_ADMIN_ENABLED` примусово вимкнено в production навіть зі старим Config Var. Демо-вхід `/_dev/login/` існує лише в `config.settings.demo` при DEBUG і SQLite і лише для акаунтів групи демо. |
| Залежності | `pip-audit` у `.venv` | «No known vulnerabilities found» (21.11.2026). `pip` закріплено на безпечній версії в dev-залежностях. |

## Що знайдено й виправлено під час аудиту

1. **One-click відписка** змінювала налаштування за порожнім POST. Тепер потрібне поле `List-Unsubscribe=One-Click` і чинний токен (тести в `emails.tests`).
2. **Адмінські сторінки тестових даних** мали жорстко прописаний український текст і повідомлення помилок — тепер англійською через переклади (не безпека, але витік внутрішніх повідомлень мовою розробника).
3. **Перемикачі й чекбокси адмінки** (наприклад «Active» у тарифі) майже не було видно — контур тепер ≥ 3:1 в обох темах; це важливо, щоб випадково не вимкнути тариф (`scripts/contrast.py`).

## Залишкові ризики (не перевірено локально)

- Реальні ключі Stripe/Paddle, поштового провайдера й GitHub OAuth та налаштування Heroku (Config Vars, домен, TLS) — перевіряються при релізі за `docs/DEPLOY_NOTES.md`.
- Вебхуки Brevo і Postmark автентифікуються Basic Auth через HTTPS, а не підписом тіла (так працює anymail для цих провайдерів). Для першого релізу пошта вимкнена; перед увімкненням краще обрати Resend або SendGrid, де перевіряється підпис.
- Ліміти частоти живуть у кеші бази даних; при дуже великому навантаженні кеш варто винести в окреме сховище.
- Юридичні тексти — чернетки для перевірки юристом.

## Review 2026-11-26 (polish/core-fixes)

Tools: `manage.py check --deploy` (prod settings, dummy env): no issues. `pip-audit` (installed packages and
`requirements/prod.txt`): no known vulnerabilities. `bandit` on application code: no real findings (`mark_safe` only on
nh3-cleaned Markdown, our own SVG files, escaped JSON-LD and already-escaped template output; one parameterised raw
`DELETE` on the cache table; the B613 hit is the regex that strips bidi characters).

Checked by hand: CSRF on every state-changing view (the three exemptions are signed webhooks and RFC 8058 one-click
unsubscribe); owner checks on project edit/delete, screenshots, checks and settings (route matrix tests); `next`
redirects validated with `url_has_allowed_host_and_scheme`; every `|safe` is sanitised or our own content; uploads are
re-encoded images (PNG/JPEG/WebP, 5 MB, pixel limit) or size-limited text served to staff as downloads with nosniff;
outgoing fetches (domain meta tag, uptime, avatar) go through `verification.net.safe_fetch` (non-global IPs blocked,
address pinned, no automatic redirects); rate limits on likes, follows, support, checks, uploads, announcements, admin
login; OAuth state by allauth with login on POST only; `DEBUG` forced off, `ALLOWED_HOSTS` and a private `ADMIN_URL`
required in production; CSP, frame denial, nosniff, referrer and permissions policies.

Fixed: the language cookie is now HttpOnly and SameSite=Lax everywhere and Secure in production (test added).

Left on purpose:
- HSTS starts at 1 hour by design; set the Config Var `SECURE_HSTS_SECONDS=31536000` once HTTPS is confirmed on every
  subdomain (preload needs a year).
- The site CSP has no `form-action`: sign-in and checkout POST to this site and then redirect to GitHub, Stripe or
  Paddle, and browsers apply `form-action` to those redirects, so a strict value would break them. Add it only with the
  provider hosts listed and a browser test of both flows.

## Review 2026-12-03 (redesign-v2)

Scope: a visual redesign (tokens, CSS, templates, icons, fonts, brand images, emails). No change to views, sign-in,
uploads, rate limits or the code that fetches other sites. One migration, `accounts.0014`, is a choices-only
`AlterField` (the label of a stored profile accent): no database change.

Tools:
- `manage.py check --deploy` (prod settings, dummy env): no issues. A real `collectstatic` with the production storage
  (`CompressedManifestStaticFilesStorage`): 265 files, 755 post-processed, no missing `url()`; no Node build is needed.
- `pip-audit` on `requirements.txt` and `requirements/prod.txt`: no known vulnerabilities, so no package was changed.
- `bandit -r .` (not `.venv`, not tests): 31 findings (1 high, 17 medium, 13 low), each reviewed.
  - High B613 (`projects/badges.py`): the regex that strips bidi and zero-width characters held those characters
    literally. Fixed: it is now written with `\u` escapes (same character set, checked) and the finding is gone.
  - Medium B308/B703 `mark_safe` (`pages/templatetags/ui.py` x6, `announcements/admin.py`): static SVG files named in
    templates and `branding.py` only (class and label escaped); build-log text cleaned by nh3 (`render_log_markdown`);
    output of the `capture` tag that Django already escaped; JSON-LD with `<`, `>` and `&` escaped (`seo.json_ld`); the
    admin preview of nh3-cleaned announcement HTML. No user text reaches `mark_safe` raw.
  - Medium B314/B405 (`pages/brand_icons.py`): ElementTree reads our own `static/brand/*.svg` when icons are drawn
    (and in tests), never user input.
  - Medium B608 (`support/management/commands/prune_support.py`): the table name comes from the model and goes through
    `quote_name`; the value is a bound parameter.
  - Medium B310 and the low B404/B603/B607 sit in `scripts/` (local development tools, not served).
  - Low B105 are names and salts, not secrets (`shipmark-verify`, a signing salt, a log-redaction pattern, Django's `!`
    unusable-password marker); low B110 are the two parsers of broken HTML that keep what they parsed.

Checked by hand in the new templates, CSS and JS:
- No new `|safe`. Every existing one sits on sanitised `*_html` fields (nh3), staff-written content pages or escaped
  JSON-LD. The redesign templates (home, header, footer, cards, stamps, emails) use none.
- No inline `<script>` (only `application/ld+json`), no `on*=` handlers, no `javascript:` links, no `style=` attributes
  in site templates (only in emails, where mail clients need them).
- No external origin anywhere: fonts, icons and images are our own files; CSS and JS name no other host. The CSP is
  unchanged (`default-src 'self'`, no `unsafe-inline`); `scripts/screens.py` fails a page whose CSP header is missing
  or permissive, on every page, theme and width it visits (more than 3,000 page loads in this review, none failed).
- The four `innerHTML` / `insertAdjacentHTML` uses in the JS were not touched; each inserts HTML rendered by our own
  endpoints from escaped templates (build log, feed, project preview, domain status).
- New JS: none. The theme and menu scripts changed only in markup hooks.

Re-run: the site check and SSRF tests (`manage.py test sitecheck verification`): 303 tests OK. The whole suite: 1,605
tests OK. In the browser (`scripts/functional_check.py`) a site check was run from the project page and its report
opened; the domain check, publish, edit and delete flows answered without server errors.

Left on purpose: the Django admin (django-unfold) keeps its own mobile padding and is checked only for page scroll;
the earlier notes about HSTS and `form-action` still stand.
