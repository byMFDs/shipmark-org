# Deploy notes

Launch hosting is Heroku with managed PostgreSQL and S3-compatible object storage. The generic Linux examples below are historical operational references; Heroku steps are in `docs/DEPLOY_CHECKLIST.md`. Production uploads use S3; the disk/nginx examples below apply only to historical single-server deployments.
Paths assume the app lives in `/srv/shipmark` with its virtualenv in `.venv`; change them to yours.

## Redesign release (redesign-v2)

What ships: the new visual system (tokens, CSS, fonts, icons, logo, favicon, app icon, share images, emails). It is
plain CSS and JS in `static/`, so nothing is built:

- **Buildpacks.** Python only. No Node buildpack and no Node build step: there is no `package.json`. `collectstatic`
  runs in the Python build as before (checked with the production storage: 265 files, 755 post-processed).
- **Config Vars.** None are new. `PRO_FEATURES_FOR_ALL`, `BILLING_ENABLED`, `COMMUNITY_ENABLED`, the email and
  `SITE_CHECKS_ENABLED` flags keep their meaning and defaults.
- **Migrations.** `accounts.0014_alter_profile_accent_label`: choices only (the label of the stored accent "lime" is now
  "Blue"); no data or schema change. The `release` phase in the `Procfile` runs `migrate` by itself.
- **Fonts** (Geist, Geist Mono, Source Serif 4) and every icon are our own files in `static/fonts` and `static/icons`;
  nothing is loaded from another host, so the CSP is unchanged.
- **After the deploy.** Open the home page in both themes and one other language, run `python manage.py make_icons` only
  if the logo files change (the rasters are committed), and look at one project page and one share link preview. Share
  images of projects are regenerated on first request (`RENDER_VERSION` 4), so old cached previews on other sites may
  show the old card for a while.
- **Auto-deploy.** Check whether GitHub auto-deploy is on for the Heroku app before merging to `main`: a push deploys
  at once if it is.

## Реліз upgrade

У командах заміни `<app>` на назву застосунку Heroku, `<backup>` на номер бекапу на кшталт `b123`, а `<release>` на
номер релізу на кшталт `v42`. Перший реліз залишає `BILLING_ENABLED=false`, `COMMUNITY_ENABLED=false` та
`EMAIL_NOTIFICATIONS_ENABLED=false`.

### Як вмикати й вимикати Pro і Спільноту

У Heroku Dashboard відкрий **Settings → Reveal Config Vars** або виконай
`heroku config:set BILLING_ENABLED=true -a <app>` чи `heroku config:set COMMUNITY_ENABLED=true -a <app>`.
Для вимкнення вистав `false`. Heroku сам перезапустить dyno. Допустимі значення для ввімкнення — `true`, `1`
і `yes`, з будь-яким регістром та зовнішніми пробілами. Відсутня змінна й решта значень вимикають функцію.
У **Site → Site settings → Community** залиш **Follow the environment**, щоб діяв Config Var. Явні **On** і
**Off** мають пріоритет. Для Pro спочатку налаштуй платіжного провайдера за розділом Billing нижче.

### 1. Перевір локально перед злиттям

Увійди у віртуальне середовище та перевір гілку. Для локальної перевірки потрібна окрема база `db-upgrade.sqlite3`.

```bash
git switch upgrade
git status --short --branch
source .venv/bin/activate
pip install -r requirements/dev.txt -r requirements/prod.txt
export DJANGO_SETTINGS_MODULE=config.settings.dev
export DATABASE_URL=sqlite:///db-upgrade.sqlite3
export BILLING_ENABLED=false COMMUNITY_ENABLED=false EMAIL_NOTIFICATIONS_ENABLED=false
python manage.py migrate --noinput
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --parallel
python scripts/check_comments.py      # 0 коментарів кирилицею і 0 функцій без коментаря
python scripts/crawl.py               # усі внутрішні посилання для гостя (8 мов), учасника й адміна: 0 проблем
python manage.py runserver
```

Відкрий `http://localhost:8000/`, перевір головну, Discover, Builders та профіль. Заверши сервер через `Ctrl+C`.
Повна ручна перевірка всіх функцій на окремому демосайті (без GitHub, з fake-оплатою й console-поштою) — у
[LOCAL_TESTING.md](LOCAL_TESTING.md): `python manage.py setup_local_demo --settings=config.settings.demo`.
Для звірки з Heroku подивись основну версію в `heroku pg:info -a <app>`. Прогін має охопити такий самий PostgreSQL
локально або на staging. Для бази з рецепта нижче достатньо `DATABASE_URL=postgres://… python manage.py test`.

### 2. Зроби бекап Heroku Postgres

У Dashboard → Activity або `heroku releases -a <app>` запиши номер поточного робочого релізу. Увімкни maintenance
і призупини заплановані jobs до завершення міграцій, щоб стара версія не створювала профілі й проєкти за нової схеми.

```bash
heroku maintenance:on -a <app>
```

```bash
heroku pg:backups:capture -a <app>
heroku pg:backups -a <app>
heroku pg:backups:info <backup> -a <app>
```

Перевір, що цей бекап має статус `Completed`, ненульовий розмір і щойно зроблену дату. Збережи його номер і звір,
що правила зберігання резервних копій R2 охоплюють той самий період. [Heroku PGBackups](https://devcenter.heroku.com/articles/heroku-postgres-backups)

### 3. Звір Config Vars до деплою

Відкрий Dashboard → Settings → Config Vars. Зберігай секретні значення в Heroku та у своєму сховищі секретів.

| Дія | Назва | Значення і навіщо |
|---|---|---|
| Встановити | `DJANGO_SETTINGS_MODULE` | `config.settings.prod` для Heroku Scheduler, збірки та ручних команд |
| Додати | `BILLING_ENABLED` | `false`, перший реліз без підписок |
| Додати | `EMAIL_NOTIFICATIONS_ENABLED` | `false`, перший реліз без листів учасникам |
| Додати | `GITHUB_API_TOKEN` | Токен GitHub для читання публічних даних, без зайвих прав. Потрібен регулярним перевіркам репозиторіїв |
| Додати за потреби | `TRUSTED_PROXY_COUNT` | `1` для самого роутера Heroku. Якщо Cloudflare тільки DNS, значення теж `1` |
| Додати за потреби | `PUBLIC_VERIFIED_COUNT_MIN` | `9` за замовчуванням. Поріг показу лічильника перевірених проєктів |
| Додати за потреби | `LEGAL_OPERATOR_NAME`, `LEGAL_CONTACT_EMAIL` | Підтверджена назва оператора і службова адреса для Privacy та Terms, наприклад `Shipmark` і адреса з `config/branding.py` |
| Додати, якщо потрібне сповіщення про підтримку | `SUPPORT_INBOX_EMAIL`, `DEFAULT_FROM_EMAIL`, `EMAIL_PROVIDER` та параметри API або SMTP | Службова пошта. Прапорець листів учасникам не керує сповіщенням команді |
| Змінити, якщо відрізняється | `CLIENT_IP_HEADER` | `HTTP_X_FORWARDED_FOR`, щоб різні відвідувачі мали окремі ліміти |
| Залишити | `ADMIN_URL` | Чинний приватний шлях із `/` у кінці, наприклад `staff-4f8k2/` |
| Залишити | `ALLOWED_HOSTS` | `shipmark.org,www.shipmark.org` і поточний Heroku hostname, якщо відкриваєш застосунок за ним |
| Залишити | `CSRF_TRUSTED_ORIGINS` | `https://shipmark.org,https://www.shipmark.org`. Додай `https://<app>.herokuapp.com` лише якщо користуєшся ним напряму |
| Залишити | `AWS_ACCESS_KEY_ID` | Чинний R2 key ID з правами на приватний bucket |
| Залишити | `AWS_SECRET_ACCESS_KEY` | Чинний секрет того самого ключа |
| Залишити | `AWS_S3_ENDPOINT_URL` | Чинний HTTPS endpoint виду `https://<account>.r2.cloudflarestorage.com`, без шляху |
| Залишити | `AWS_S3_REGION_NAME` | `auto` для R2 |
| Залишити | `AWS_STORAGE_BUCKET_NAME` | Назва поточного приватного bucket |
| Залишити | `BAN_HASH_KEY` | Чинний ключ. Заміна робить старі бан-хеші непридатними |
| Встановити | `COMMUNITY_ENABLED` | `false` для першого релізу. У **Site → Site settings** вистав **Follow the environment**, щоб змінна керувала спільнотою |
| Залишити | `DATABASE_URL` | URL, який задає Heroku Postgres |
| Залишити | `DJANGO_SETTINGS_MODULE` | `config.settings.prod` |
| Залишити | `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | Чинна OAuth-пара. Callback `https://shipmark.org/accounts/github/login/callback/` |
| Залишити | `SECRET_KEY` | Чинний ключ, щоб зберегти підписи й сесії |
| Залишити | `SITE_URL` | `https://shipmark.org` |
| Видалити | `TEST_DATA_ADMIN_ENABLED` | Production примусово вимикає створення синтетичних даних |
| Видалити, якщо лишилися | `PUBLIC_USER_COUNT_MIN`, `LEGAL_OWNER_NAME`, `STRIPE_PRICE_ID`, `PADDLE_PRICE_ID` | Старі назви. Нові ID цін зберігаються в тарифі |

Решта доступних змінних описана в [`.env.example`](../.env.example). Параметри провайдерів додай у момент налаштування
відповідної функції. Heroku встановлює `PORT` самостійно.

### 4. Злий гілку й дочекайся деплою

```bash
git switch main
git pull --ff-only origin main
git merge --no-ff upgrade
git push origin main
```

У Dashboard → Deploy перевір, що підключено правильний GitHub-репозиторій і гілку `main`. З автодеплоєм дочекайся
результату в Activity. Для ручного деплою вибери `main` у **Manual deploy** і натисни **Deploy Branch**.
Heroku Python buildpack збирає CSS, JavaScript і шрифти через `collectstatic`. Змінна `DISABLE_COLLECTSTATIC` має
бути відсутня. Потім `release` з `Procfile` виконує `python manage.py migrate --noinput --settings=config.settings.prod`
перед запуском нових web dynos. Схема `main` оновлюється автоматично, без попередньої ручної міграції. Формат токенів
і чинні підтвердження доменів зберігаються.
Перевір підсумок збірки й міграцій в Activity або через `heroku releases:output <release> -a <app>`.
[GitHub deploy](https://devcenter.heroku.com/articles/github-integration), [Django assets](https://devcenter.heroku.com/articles/django-assets), [Release phase](https://devcenter.heroku.com/articles/release-phase)

### 5. Виконай одноразові команди

```bash
heroku run "python manage.py createcachetable" -a <app>
heroku run "python manage.py backfill_hallmarks" -a <app>
heroku run "python manage.py check --deploy" -a <app>
```

`createcachetable` можна виконувати повторно. Таблиця потрібна для лімітів, дедуплікації статистики й кешу.
`backfill_hallmarks` відновлює дати штампів зі старих перевірок і AuditLog. Повторний запуск безпечний.
Якщо в старих картках відсутні мініатюри, запусти `heroku run "python manage.py make_thumbs" -a <app>`.
Дані для часток комітів оновить запланований `reverify_repos`. Текст новини й інструкцію з оновлення опису
проєкту збережені в локальному архіві `~/shipmark-archive-2026-11-22/docs/upgrade/content/news-launch.md`.

### 6. Звір Heroku Scheduler

Зайди в Dashboard → Resources → Heroku Scheduler. Щоденні jobs рознеси по часу UTC.

| Команда | Розклад | Навіщо |
|---|---|---|
| `python manage.py check_uptime` | Кожні 10 хвилин | Вибирає проєкти, для яких настав час перевірки, і прибирає старі виміри |
| `python manage.py reverify_domains` | Щодня о 04:30 | Перевіряє прострочені підтвердження доменів |
| `python manage.py reverify_repos` | Щодня о 04:45 | Перевіряє репозиторії і доповнює дані комітів |
| `python manage.py prune_bans` | Щодня о 04:15 | Прибирає хеші завершених блокувань |
| `python manage.py community_daily` | Щодня о 05:00 | Перераховує голоси і прибирає старі сповіщення Community |
| `python manage.py prune_support` | Щодня о 05:30 | Видаляє старі закриті звернення, вкладення і прострочені рядки кешу |
| `python manage.py send_email_queue` | Кожні 10 хвилин | Надсилає чергу листів. З вимкненою поштою завершується одразу |
| `python manage.py send_weekly_digest` | Щодня о 07:00 | Готує дайджест із понеділка до середи й щоденні зведення підписників. З вимкненою поштою завершується одразу |
| `python manage.py prune_insights` | Щодня о 06:00 | Видаляє лічильники, старші за 104 тижні |
| `python manage.py billing_maintenance` | Щодня о 06:30 | Звіряє стан підписок і незавершених оплат. З вимкненим Billing завершується одразу |

Видали дублікати й застарілі задачі, наприклад `refresh_builder_scores`, якщо її додавали за гілкою `update`.
`backfill_hallmarks`, `createcachetable`, `make_thumbs` і тестові команди мають одноразовий або ручний запуск.
[Розклад Heroku Scheduler](https://devcenter.heroku.com/articles/scheduler)

### 7. Перевір Cloudflare R2

Новий bucket і публічний доступ не потрібні. Застосунок записує OG PNG у `media/og/` у поточному приватному bucket,
а канонічний URL віддає PNG через Django після перевірки видимості. Чинний ключ має дозволяти читати, записувати,
перелічувати й видаляти об'єкти в цьому bucket. PDF створює браузер через друк.

### 8. Перевір production

1. Після `check --deploy` і одноразових команд вимкни maintenance (`heroku maintenance:off -a <app>`) та віднови jobs.
   Відкрий `/`, `/explore/`, `/builders/`, `/how-proof-works/`, `/news/`, `/legal/terms/`, `/legal/privacy/` та `/legal/cookies/`.
   У мобільному браузері перевір меню, теми і перший екран головної. Відсутня сторінка має показати оформлену 404.
   Перемкни мову у футері на «Русский» і назад: сторінки й юридичні тексти перекладені. Браузер, що просить лише
   російську, без явного вибору бачить англійську (так задумано: `ru` вмикає лише сама людина).
2. Увійди через GitHub. Прийми нову версію Умов і перевір For You, профіль, Settings і Insights. Відкрий
   `/pricing/`, `/settings/billing/`, `/settings/portfolio/` і `/settings/notifications/` та звір 404. Перевір, що у футері
   та sitemap немає Pricing.
3. Створи чернетку, перевір її в приватному вікні та опублікуй тестовий проєкт. Завантаж скриншот і відкрий його з
   картки та сторінки проєкту. Перевір збережену адресу Visit live, Proof, SVG-бейдж і Contact, якщо власник його додав.
4. Відкрий публічне посилання на проєкт у Telegram. Назва, короткий опис і PNG мають відповідати цьому проєкту.
   Якщо Telegram показує старий вигляд, спершу звір `og:image` в HTML і HTTP-відповідь PNG без входу.
5. Перевір приватний `ADMIN_URL`, списки Users і Projects, чергу Featured і аудит. У `/support/` надішли тестове
   звернення без таємних даних. Відкрий його в адмінці та перевір Scheduler і журнали після запуску jobs.

Оновлені Умови мають версію `2026-11-21`. Повторна згода потрібна тим, хто раніше прийняв іншу версію.
Документи мають пройти юридичну перевірку перед оприлюдненням.
Якщо сповіщення підтримки свідомо вимкнені, `support.W001` означає, що звернення видно тільки в адмінці.
`support.W002` і `support.W003` попереджають про локальний SMTP та адресу відправника за замовчуванням.

### 9. Відкат

Увімкни maintenance, зупини заплановані jobs і визнач останній робочий реліз через `heroku releases -a <app>`.
`heroku rollback <release> -a <app>` повертає код і Config Vars. Ця дія залишає базу й об'єкти R2 у їхньому поточному
стані. Перед запуском старого коду віднови сумісну схему, інакше старі форми можуть падати при створенні записів.
Для тривалого виправлення підготуй окремий коміт у `main`. [Heroku Releases](https://devcenter.heroku.com/articles/releases#rollback)

- Нові міграції додаткові. Для переходу на стару схему спершу зроби актуальний бекап і перевір зворотні міграції на
  копії. `accounts.0009_hiring_profile` технічно зворотна, але об'єднує `hiring` із порожнім статусом. Відкат схеми
  втрачає цей поділ, нові поля й нові таблиці, зокрема історію штампів, Insights, Email і Billing. Зворотні команди
  запускай до `heroku rollback`, з активним релізом `upgrade`, який ще містить нові файли міграцій. Для кожного
  рядка з таблиці нижче спочатку переглянь план через `migrate <app label> <ціль> --plan`. Потім виконай
  `heroku run "python manage.py migrate <app label> <ціль> --noinput" -a <app>` у тому ж порядку.
- Для точного відновлення стану до релізу увімкни maintenance, зупини Scheduler та інші запити на запис і за можливості
  віднови бекап в окрему базу для перевірки. Команда `heroku pg:backups:restore <backup> DATABASE_URL -a <app>`
  **заміщує діючу базу**. Записи після бекапу зникнуть. Звір також `DATABASE_URL` після rollback і файли R2, на які
  посилається відновлена база. Коли старий код і дані перевірені, віднови jobs і виконай `heroku maintenance:off -a <app>`.
  [Відновлення Heroku PGBackups](https://devcenter.heroku.com/articles/heroku-postgres-backups#restore-a-backup)

| Складова Django | Ціль для відкату до схеми `main` перед `upgrade` |
|---|---|
| `billing` | `zero` |
| `emails` | `zero` |
| `insights` | `zero` |
| `pages` | `zero` |
| `verification` | `0010` |
| `projects` | `0006` |
| `accounts` | `0008` |

### 10. Увімкни інтеграції окремими релізами

1. Для пошти налаштуй домен і надішли тестовий лист за розділом [Email](#email-провайдер-dns-сповіщення-й-дайджест).
   Після доставки ввімкни `EMAIL_NOTIFICATIONS_ENABLED=true`. Перевір підтвердження адреси, відписку, роботу черги та
   приймання події відмови.
2. Для підписок спершу виконай повний сценарій на Stripe test mode або Paddle sandbox за розділом [Billing](#billing-shipmark-pro).
   Звір валюту, суму, підписаний вебхук, доступ після оплати і скасування. Після перевірки ціни, податків і текстів
   налаштуй live-ключі та ввімкни `BILLING_ENABLED=true` окремою зміною.

## Environment variables

Set them in the real environment or in `/srv/shipmark/.env` (gitignored; real variables win over the file).
`.env.example` has the same list with comments.

| Variable | Required in prod | Meaning |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | yes (`config.settings.prod`) | Gunicorn and the Procfile release use production settings by default. Set this for Scheduler, build and shell commands because local `manage.py` defaults to dev |
| `SECRET_KEY` | yes | Signs sessions and CSRF tokens. `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `SECRET_KEY_FALLBACKS` | no | Old keys while rotating (see below) |
| `BAN_HASH_KEY` | yes | Key for the ban-evasion hash. `python -c "import secrets; print(secrets.token_urlsafe(50))"`, at least 32 characters, not the `SECRET_KEY`. **Never rotate it while a ban is active** (see "BAN_HASH_KEY" below) |
| `DATABASE_URL` | yes | `postgres://USER:PASSWORD@HOST:5432/DBNAME` (percent-encode special characters in the password) |
| `ALLOWED_HOSTS` | for extra hosts | Additional comma-separated host names. Production includes `shipmark.org` and `www.shipmark.org` |
| `CSRF_TRUSTED_ORIGINS` | for extra origins | Additional origins with the scheme. Production includes the HTTPS origins for both Shipmark domains |
| `SITE_URL` | no | Public address used in embed snippets, Open Graph, canonical links and the data export. Default `https://shipmark.org` (from `SITE_DOMAIN`); must be https. Dev default `http://localhost:8000` |
| `ADMIN_URL` | yes | Private admin address, e.g. `staff-4f8k2/`. `admin/` is refused at startup |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | for GitHub sign-in | OAuth App. Without both values the sign-in page reports that GitHub is unconfigured. Callback URL: `https://YOUR.DOMAIN/accounts/github/login/callback/` |
| `GITHUB_API_TOKEN` | **yes** (for `reverify_repos`) | Fine-grained or classic token with **no scopes** (public data only). Lifts GitHub's limit from 60 to 5000 requests/hour. One repo check costs up to ~10 requests, so without it the weekly re-check of repositories stops at the limit after a handful of repos (nothing breaks: it continues next run) |
| `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_REGION_NAME`, `AWS_S3_ENDPOINT_URL` | yes | Private S3-compatible bucket, region, HTTPS origin; no disk fallback in production |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | yes | Bucket-scoped credentials; not committed. Both media and support prefixes deny anonymous access |
| `SUPPORT_INBOX_EMAIL` | no | Where the notice about each support message goes. Empty: no email, messages wait in the admin inbox |
| `EMAIL_PROVIDER` | no | `resend`, `brevo`, `postmark`, `sendgrid` (API via django-anymail), `smtp` or `console`. Empty: SMTP in prod, terminal in dev (as before). See "Email" |
| `EMAIL_API_KEY` | with an API provider | The provider's API key (Resend `re_...`, Brevo `xkeysib-...`, Postmark server token, SendGrid `SG....`) |
| `DEFAULT_FROM_EMAIL` | yes when sending | Sender with a name, e.g. `Shipmark <hello@shipmark.org>`, on a domain the provider verified |
| `EMAIL_NOTIFICATIONS_ENABLED` | no | `true` turns on emails to members (project status, new followers, weekly digest) and the Notifications settings. Default **false**: nothing is queued or sent to members, no email settings on the site. The support notice does not depend on it |
| `ANYMAIL_WEBHOOK_SECRET` | no | `user:password` for the bounce/complaint webhook (`/email/webhooks/<provider>/tracking/`). Empty: no webhook route |
| `RESEND_WEBHOOK_SIGNING_SECRET` | with Resend webhook | The dashboard signing secret (`whsec_...`). The app verifies the raw body and timestamp |
| `SENDGRID_TRACKING_WEBHOOK_VERIFICATION_KEY` | with SendGrid webhook | The public verification key for signed event delivery |
| `BILLING_ENABLED`, `BILLING_PROVIDER` | no | Default `false`, `stripe`. Select `stripe` or `paddle` in production. `fake` works in local `DEBUG` only. See Billing below |
| `BILLING_CHECKOUT_OPEN` | no | Default `false`: Buy / Get Pro and checkout show "Subscriptions are coming soon". Set `true` (with `BILLING_ENABLED=true`) to sell |
| `BILLING_CURRENCY`, `BILLING_GRACE_DAYS` | no | Defaults `usd`, `7`. Starting currency for new plans and days of access after a failed payment |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | with Stripe | API key and signing secret for the correct environment |
| `STRIPE_AUTOMATIC_TAX` | when using Stripe Tax | Default `false`. Set `true` after configuring tax registrations. Synchronized prices use inclusive tax behavior |
| `PADDLE_API_KEY`, `PADDLE_WEBHOOK_SECRET` | with Paddle | Billing API key and signing secret for the correct environment |
| `PADDLE_ENVIRONMENT`, `PADDLE_CHECKOUT_URL` | with Paddle | `sandbox` (default) or `production`, plus the Paddle Hosted Checkout launch URL |
| `LEGAL_REFUND_POLICY_TEXT` | no | Markdown override for the refund paragraph. Empty uses `content/<lang>/_refund-policy.md` |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` | with `EMAIL_PROVIDER=smtp` (or empty in prod) | SMTP (Gmail: see "Support inbox"). Prod uses the SMTP backend when `EMAIL_PROVIDER` is empty; dev prints emails in the terminal |
| `SUPPORT_ROOT` | dev only | Private local attachments, outside MEDIA_ROOT; production uses the private S3 `support/` prefix |
| `CLIENT_IP_HEADER` | **yes on Heroku** | `HTTP_X_FORWARDED_FOR`. The router appends the real address, so the rightmost entry is trusted and a value a client writes on the left is ignored (`support/antispam.client_ip`). Empty: `REMOTE_ADDR` only (safe, but behind the router every visitor shares one rate limit; `check --deploy` warns `config.W001`). Historical nginx: overwritten `HTTP_X_REAL_IP` |
| `TRUSTED_PROXY_COUNT` | no | Proxies of your own that append to `X-Forwarded-For`. Default 1 (Heroku router). The client is that many entries from the right; a shorter chain or a value that is not an IP falls back to `REMOTE_ADDR` |
| `PUBLIC_VERIFIED_COUNT_MIN` | no | "<n> verified projects" in the header appears only once at least this many published projects have an earned hallmark. Default 9 |
| `LEGAL_OPERATOR_NAME` | before launch | Who runs the site, as Privacy and Terms name it (a person or a company). Default `Shipmark`. Nowhere else on the site; the footer says only "© <year> Shipmark" |
| `LEGAL_CONTACT_EMAIL` | no | Address for privacy and legal requests in Privacy and Terms. Default `CONTACT_EMAIL` from `config/branding.py` |
| `COMMUNITY_ENABLED` | no | `true` switches the community on (`/community/`, the header link). Default **false** in prod: every community route is 404. The admin's **Site → Site settings** overrides it (On / Off) without a deploy; "Follow the environment" (default) uses this variable. See "Community: switching it on" |
| `SECURE_HSTS_SECONDS` | no | Default 3600. Raise to 31536000 after HTTPS has worked for a few days |
| `SECURE_HSTS_INCLUDE_SUBDOMAINS`, `SECURE_HSTS_PRELOAD` | no | Default true |
| `LOG_LEVEL` | no | Default `INFO` |
| `LOG_DIR` | no | Folder for `errors.jsonl` and `notfound.jsonl`. Default `<project>/logs`. Must be writable by the gunicorn user |
| `GUNICORN_BIND`, `WEB_CONCURRENCY` | no | Without PORT: loopback default. With Heroku PORT: `0.0.0.0` on that port, overriding GUNICORN_BIND; 3 workers by default |
| `PORT` | set by Heroku | The port the router assigns the web dyno |
| `TEST_DATA_ADMIN_ENABLED` | dev only | Lets local superusers manage synthetic data. Production forces this off |
| `DEBUG` | no | Ignored in prod (always off) |

## Each release

```bash
cd /srv/shipmark && source .venv/bin/activate
export DJANGO_SETTINGS_MODULE=config.settings.prod
git pull
pip install -r requirements/prod.txt
pip-audit -r requirements/prod.txt              # no known vulnerabilities
python manage.py collectstatic --noinput        # copies static/ to staticfiles/ with hashed names
python manage.py migrate
python manage.py createcachetable               # first deploy only; harmless to repeat
python manage.py check --deploy                 # must print "no issues"
# then restart gunicorn
```

Start command (from the project root): `gunicorn config.wsgi -c gunicorn.conf.py`.
Settings are in `gunicorn.conf.py` (bind to localhost, 3 workers, 30 s timeout, workers recycled after ~2000 requests).
Run it under a process manager (systemd or similar) so it restarts after a crash or reboot.

Things that must be true on the server:

- The reverse proxy **overwrites** `X-Forwarded-Proto` (never passes the client's value through). Django trusts it
  (`SECURE_PROXY_SSL_HEADER`); if gunicorn is reachable directly, anyone can fake HTTPS.
- The proxy serves `/media/` from `MEDIA_ROOT` and allows request bodies a bit above 20 MB: the project form
  uploads up to 4 screenshots of 5 MB each with one Save (nginx: `client_max_body_size 25m;`). See "Serving media".
- The user running gunicorn can write to `MEDIA_ROOT`. Static files need nothing from the proxy: WhiteNoise serves them
  (hashed names, gzip/brotli, far-future cache) from `staticfiles/`, so run `collectstatic` before every restart.
- Static files: if `collectstatic` or a page fails with "Missing staticfiles manifest entry", a template points to a
  file that does not exist in `static/`. Fix the reference; do not work around it.

### Serving media (screenshots, avatars, covers)

Django serves uploads only when `DEBUG` is on (`config/urls.py`, development). With `DEBUG` off it does not serve
`/media/` at all, so without a proxy rule every screenshot is a broken image while the rows exist in the database.
The web server in front of gunicorn must map `MEDIA_URL` (`/media/`) to `MEDIA_ROOT`, for example in nginx:

```nginx
location /media/ {
    alias /srv/shipmark/media/;      # MEDIA_ROOT, with the trailing slash
    add_header X-Content-Type-Options nosniff;
    expires 30d;                      # file names are random and never reused
}
```

Files are always re-encoded WebP with random names (`screenshots/`, `avatars/`, `covers/` + 32 hex + `.webp`), never the user's bytes or name, so
the folder holds no executable content. Do not enable directory listing. Check after deploy: upload a screenshot, open
the project page, the image loads (status 200, `Content-Type: image/webp`). Backups: see "Backups" (the media folder is
backed up daily together with the database; restore both from the same day).

**Thumbnails (once after this release):** `python manage.py make_thumbs`. New screenshots get a small copy
(`screenshots/thumbs/<32 hex>.webp`, max 640 px) when they are saved; this command builds it for the ones saved before.
Safe to repeat; a file it cannot read is reported and skipped (the list then shows the full image). Lists, the feed and
profile rows read the thumbnail, the project page reads the full image; both are in `MEDIA_ROOT` and in the media backup.

### Uploads and later S3-compatible storage

All uploads are stored on the server's disk in `MEDIA_ROOT`: `screenshots/` (+ `screenshots/thumbs/`), `avatars/`
(profile pictures, 512×512), `covers/` (profile covers, 1500×500) and `community/<year>/<month>/` (community pictures,
up to 1600 px, thumbnails of 640 px in `t/` next to them). This is fine for one server, but the folder is part
of the data: back it up (below), and it does not follow you if the app runs on more than one machine.

- What goes in: only re-encoded WebP files with random names, made by one Pillow pipeline (`projects/images.py`).
  "Use my GitHub picture" downloads the picture **once** through `safe_fetch`, only from `avatars.githubusercontent.com`,
  so the server needs outbound HTTPS to that host (and to `api.github.com` for the repo check). Pages never hotlink GitHub.
- What goes out: a file is deleted from disk (through the storage API) when the person replaces or removes it, when a
  moderator clears the picture and cover, when a screenshot or project is deleted, and when the account is deleted.
  After that the only copies are in the backups, for up to 14 days (the privacy page says so).
- Community pictures leave the disk when the author deletes the post, when a moderator removes it (at once, the text
  is kept for appeals) and when the uploader deletes the account.
- Limits: 5 MB per upload, 20 profile-picture or cover uploads and 5 GitHub downloads per person per hour; community:
  10 pictures per person per hour, 4 per thread, 2 per reply, none in the first 24 hours of an account.
Production now uses S3-compatible storage with required environment variables (table above). `media/` objects have signed image URLs; `support/` attachments have no browser URL and are streamed only by the permission-checked staff view. Both prefixes and the bucket are private; keep anonymous access blocked. Missing variables stop startup. Dev storage is unchanged. Root `requirements.txt` selects production dependencies, `.python-version` selects Python 3.12, and the Python buildpack runs collectstatic unless explicitly disabled. See `docs/DEPLOY_CHECKLIST.md` for Heroku, backup and migration steps.

### Logs

Everything is one JSON object per line on stdout: the app, Django errors (`django.request` for 4xx/5xx), and gunicorn
(`gunicorn.access`: `METHOD /path STATUS BYTES MILLISECONDS`). The process manager collects it
(systemd: `journalctl -u shipmark -o cat | jq .`). Client IP addresses and user agents are **not** logged by the app,
because the privacy page says the application does not record raw IPs. Launch policy: Heroku routing logs include visitor IPs; routing and application stdout share the Heroku log stream, kept for up to approximately one week and readable only by the account holder. No long-term log drain or logging add-on is used at launch. Cloudflare is DNS-only: update Privacy before enabling a traffic proxy, drain or log add-on. Daily `prune_support` physically removes expired database-cache rows; stdout route redaction is regression-tested.

### Error log files and `show_errors`

Besides stdout, every worker writes two JSON-lines files to `LOG_DIR` (`config/errorlog.py`):

- `errors.jsonl`: unhandled exceptions, 5xx, 403 and CSRF failures.
- `notfound.jsonl`: 404s, the same path at most once per minute per worker, so scanners cannot flood it.

Each line: `timestamp, level, request_id, method, path, status, view, exception, message, traceback`
(404 lines have no view, exception, message or traceback). The path has no query string and `/u/<name>/` is written
as `/u/[user]/`; message and traceback are scrubbed of emails, IPs, tokens and secret-looking values. Never logged:
IP, user agent, cookies, headers, query string, POST body. Both files rotate at 5 MB and keep 5 old copies
(`errors.jsonl.1` … `.5`), so they never take more than 60 MB together; no `logrotate` rule is needed.

Every response has an `X-Request-ID` header. The 500, 403 and "form expired" pages show the same id as
"Reference: 3f9a1c2e", so when someone reports an error you can find its line.

```bash
export DJANGO_SETTINGS_MODULE=config.settings.prod
python manage.py show_errors                 # last 20 errors, grouped by exception, newest first
python manage.py show_errors --last 100 --full   # with tracebacks
python manage.py show_errors --summary       # one line per exception: count, first/last time, top paths
python manage.py show_errors --notfound      # most requested missing paths
grep 3f9a1c2e "$LOG_DIR"/errors.jsonl* | jq . # one reference
```

Error pages: 400, 403, 404, 500 and the CSRF failure are custom (`config/errors.py`, `templates/`). The 500, 400 and
CSRF pages use no database, session or context processor. With `DEBUG=True` locally you still see Django's yellow
debug pages; preview the real ones at `/_dev/errors/<400|403|404|500|csrf>/` (linked from `/styleguide/`).

## Run against PostgreSQL on your own machine (Pop!_OS 24.04)

Do this before the first deploy: SQLite is lenient, PostgreSQL is not, so a full test run on PostgreSQL is the real check.

```bash
# 1. Install and start (Pop!_OS 24.04 ships PostgreSQL 16; the service starts by itself)
sudo apt update
sudo apt install postgresql postgresql-contrib
systemctl is-active postgresql                     # -> active

# 2. Create a user and a database. CREATEDB lets the test runner create its own test database.
sudo -u postgres psql <<'SQL'
CREATE ROLE shipmark WITH LOGIN PASSWORD 'local-dev-password' CREATEDB;
CREATE DATABASE shipmark_dev OWNER shipmark;
SQL

# 3. Check that the login works over TCP (the app connects this way)
psql "postgres://shipmark:local-dev-password@localhost:5432/shipmark_dev" -c "select version();"

# 4. Point the project at it. psycopg is in requirements/prod.txt only.
cd ~/shipmark && source .venv/bin/activate
pip install -r requirements/prod.txt
echo 'DATABASE_URL=postgres://shipmark:local-dev-password@localhost:5432/shipmark_dev' >> .env

# 5. Migrate and run the whole test suite on PostgreSQL
python manage.py migrate
python manage.py test                              # creates and drops test_shipmark_dev
python manage.py createsuperuser
python manage.py runserver                         # dev settings, now on PostgreSQL
```

Then try the production settings the way the server will run them (two terminals):

```bash
# terminal 1
export DJANGO_SETTINGS_MODULE=config.settings.prod
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(50))')"
export BAN_HASH_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(50))')"
export ADMIN_URL=staff-local/ ALLOWED_HOSTS=localhost
python manage.py check --deploy                    # "no issues"
python manage.py createcachetable
python manage.py collectstatic --noinput
gunicorn config.wsgi -c gunicorn.conf.py

# terminal 2: prod redirects http to https, so pretend to be the proxy
curl -i -H 'X-Forwarded-Proto: https' -H 'Host: localhost' http://127.0.0.1:8000/
```

Expect `200`, and JSON log lines in terminal 1. Plain `curl http://127.0.0.1:8000/` without the header gives `301`.
Uploads in this mode are not served (the proxy does that in production); use `runserver` to click through the site.

Remove everything again: `sudo -u postgres dropdb shipmark_dev && sudo -u postgres dropuser shipmark`, and delete the
`DATABASE_URL` line from `.env` to go back to SQLite.

## Cron jobs

Background work runs as Django management commands from cron (no Celery).
`manage.py` defaults to the dev settings, so every line sets `DJANGO_SETTINGS_MODULE` explicitly.
The commands read `/srv/shipmark/.env` themselves, so cron needs no other variables.
`flock -n` skips a run if the previous one is still going, so slow sites never pile up runs.

```cron
SHELL=/bin/bash
DJANGO_SETTINGS_MODULE=config.settings.prod

# Uptime (Steady hallmark): every 15 minutes. Each project is still checked at most once per 3 hours;
# the frequent run only spreads the work. Also deletes checks older than 90 days.
*/15 * * * *  cd /srv/shipmark && flock -n /tmp/shipmark-uptime.lock .venv/bin/python manage.py check_uptime >> /var/log/shipmark/uptime.log 2>&1

# Domain re-verification (Live hallmark): once a day. Re-checks domains not confirmed in 30 days.
30 4 * * *    cd /srv/shipmark && flock -n /tmp/shipmark-reverify.lock .venv/bin/python manage.py reverify_domains >> /var/log/shipmark/reverify.log 2>&1

# Repository re-verification (Repo owner): once a day. Each link is re-checked when its last check is
# 7 days old (TRUST_REVERIFY_REPOS_DAYS), plus links waiting for a re-check or for GitHub statistics.
# Needs GITHUB_API_TOKEN. A rate limit ends the run early; the rest is done the next day.
45 4 * * *    cd /srv/shipmark && flock -n /tmp/shipmark-repos.lock .venv/bin/python manage.py reverify_repos >> /var/log/shipmark/repos.log 2>&1

# Ban hashes (ban evasion): once a day. Deletes the salted GitHub-id hashes of bans that have ended.
# Bans themselves need no cron: expiry is checked per request.
15 4 * * *    cd /srv/shipmark && .venv/bin/python manage.py prune_bans >> /var/log/shipmark/bans.log 2>&1

# Support: once a day. Deletes closed support messages older than 12 months, with their attachment files.
30 5 * * *    cd /srv/shipmark && .venv/bin/python manage.py prune_support >> /var/log/shipmark/support.log 2>&1

# Email queue (only with EMAIL_NOTIFICATIONS_ENABLED; harmless without): every 10 minutes.
*/10 * * * *  cd /srv/shipmark && flock -n /tmp/shipmark-mail.lock .venv/bin/python manage.py send_email_queue >> /var/log/shipmark/mail.log 2>&1

# Weekly digest (Monday, catches up until Wednesday) and daily new-follower summaries: once a day.
0 7 * * *     cd /srv/shipmark && .venv/bin/python manage.py send_weekly_digest >> /var/log/shipmark/mail.log 2>&1

# Owner insights: once a day. Deletes weekly counters older than 104 weeks.
20 5 * * *    cd /srv/shipmark && .venv/bin/python manage.py prune_insights >> /var/log/shipmark/insights.log 2>&1

# Community: once a day. Recounts scores and reply counts (votes of suspended or banned accounts stop counting)
# and deletes reply notifications older than 90 days (the privacy page promises it). Safe with the flag off.
0 5 * * *     cd /srv/shipmark && flock -n /tmp/shipmark-community.lock .venv/bin/python manage.py community_daily >> /var/log/shipmark/community.log 2>&1
```

Create the log directory once: `mkdir -p /var/log/shipmark` (owned by the user that runs cron).
These logs are not rotated by themselves: add a small `logrotate` rule for `/var/log/shipmark/*.log`.

Steady needs at least 40 checks in 30 days. With checks every 3–3.25 hours a project gets about
220 a month, so a few missed runs do not matter. If cron stops for more than a few days,
Steady disappears until enough new checks are collected.

Check by hand:

```bash
DJANGO_SETTINGS_MODULE=config.settings.prod .venv/bin/python manage.py check_uptime -v 2   # lists sites that are down
DJANGO_SETTINGS_MODULE=config.settings.prod .venv/bin/python manage.py reverify_domains -v 2
DJANGO_SETTINGS_MODULE=config.settings.prod .venv/bin/python manage.py reverify_repos -v 2      # lists removed / review
```

## Trust hardening: one-time steps after deploying it

The trust-hardening migrations only add fields. Links that earned Repo owner by commit count alone
(a rule that no longer exists) become "needs re-check": the mark is withheld with a neutral message and
each one is logged in AuditLog. Nothing is deleted by the migration.

1. Set `GITHUB_API_TOKEN` (see the table above).
2. Try it on a copy first: restore last night's `pg_dump` into a scratch database and point
   `DATABASE_URL` at it for the next two commands. Locally: `cp db.sqlite3 /tmp/copy.sqlite3` and
   `DATABASE_URL=sqlite:////tmp/copy.sqlite3`.
3. `python manage.py migrate`
4. `python manage.py backfill_repo_facts --dry-run`, read the output, then without `--dry-run`.
   It fills owner ids, repository dates, first commits and active weeks. It never removes a mark:
   review facts -> "needs review", a repository that changed on GitHub -> "needs re-check". A rate limit
   stops it; run it again, it continues where it stopped.
5. `python manage.py reverify_repos --all -v 2`: decides every "needs re-check" link with the current
   rules (removed marks are logged).
6. Admin -> Verification -> Review queue: approve, revoke or block what is waiting.

When the copy looks right, run steps 3-5 on production (with `DJANGO_SETTINGS_MODULE=config.settings.prod`).
To re-check everything later (for example after changing a threshold in `config/settings/base.py`):
`python manage.py reverify_repos --all`.

## Backups

Two things hold data: the **database** and the **media folder** (screenshots and their thumbnails, profile pictures,
covers). Back up both, daily, and keep a copy **off the server** (another provider or your own machine); a backup on
the same disk dies with it. Restore both from the **same day**: an older media folder with a newer database shows
broken images (rows point to files that are missing); a newer media folder with an older database only leaves unused
files on disk.

One-time setup for the user that runs cron (never put the password on the command line):

```bash
mkdir -p /var/backups/shipmark
printf 'localhost:5432:shipmark:shipmark:THE_DB_PASSWORD\n' > ~/.pgpass && chmod 600 ~/.pgpass
# format: host:port:database:user:password. Use your real database name and user.
```

```cron
# Database: 03:15 every day, custom format (compressed, restorable with pg_restore). Keep 14 days.
# In crontab a % must be written \% or cron cuts the line there.
15 3 * * *  pg_dump -Fc -h localhost -U shipmark shipmark -f /var/backups/shipmark/db-$(date +\%F).dump && find /var/backups/shipmark -name 'db-*.dump' -mtime +14 -delete

# Media: 03:30 every day. Same 14-day rotation.
30 3 * * *  tar -czf /var/backups/shipmark/media-$(date +\%F).tar.gz -C /srv/shipmark media && find /var/backups/shipmark -name 'media-*.tar.gz' -mtime +14 -delete

# Support attachments (private folder, SUPPORT_ROOT): 03:40, same 14 days. Keep these archives as private as the database.
40 3 * * *  tar -czf /var/backups/shipmark/support-$(date +\%F).tar.gz -C /srv/shipmark private && find /var/backups/shipmark -name 'support-*.tar.gz' -mtime +14 -delete
```

(`&&` means old backups are only deleted after a new one was written. If `MEDIA_ROOT` is elsewhere, change the `-C` path.)
Copy `/var/backups/shipmark/` off the server with `rsync`/`rclone` from another cron line or from your own computer.

**Test a restore** once before launch, then every few months. A backup you never restored is a hope, not a backup:

```bash
createdb -h localhost -U shipmark shipmark_restore            # needs CREATEDB, or use the postgres user
pg_restore -h localhost -U shipmark --no-owner -d shipmark_restore /var/backups/shipmark/db-YYYY-MM-DD.dump
DATABASE_URL=postgres://shipmark:PASSWORD@localhost:5432/shipmark_restore python manage.py shell -c "from accounts.models import User; print(User.objects.count())"
dropdb -h localhost -U shipmark shipmark_restore
```

Privacy policy: every backup copy, including off-server copies and object versions, must expire within the existing 14-day retention period. A deleted account remains only until the last containing backup rotates out. Configure and verify the provider retention and a restore before launch.

## Rotating SECRET_KEY

What depends on it: sessions, CSRF tokens. Nothing in the database is encrypted with it (verification tokens are random
values stored as they are, GitHub tokens are not stored), so rotating can never make data unreadable.
Worst case: everyone has to sign in with GitHub again. The ban hashes do **not** use it any more (see "BAN_HASH_KEY"),
except old ones that `rehash_bans` could not convert (see below).

**Planned rotation (nobody is signed out):**

1. Generate a new key: `python -c "import secrets; print(secrets.token_urlsafe(50))"`.
2. In `.env`: put the **old** key into `SECRET_KEY_FALLBACKS=` and the **new** key into `SECRET_KEY=`.
3. Restart gunicorn. Existing sessions and forms signed with the old key are still accepted.
4. After 2 weeks (sessions live 14 days) delete the `SECRET_KEY_FALLBACKS` line and restart again.

**If the key leaked:** do the same but leave `SECRET_KEY_FALLBACKS` empty. The old key stops working at once,
everyone is signed out, nothing else breaks. Also rotate `GITHUB_CLIENT_SECRET` and the database password if the whole `.env` leaked.

Do not use the same key as in development, and never commit it.

## BAN_HASH_KEY

When someone is banned we keep `HMAC-SHA256(BAN_HASH_KEY, "shipmark.moderation.banned-identity:github:<GitHub id>")`
(`moderation/bans.py`), never the id, so deleting the account and signing up again with the same GitHub account still
shows the ban page. The label is only a prefix that keeps this HMAC apart from any other; the secret is the key.
It is separate from `SECRET_KEY` on purpose: rotating `SECRET_KEY` (routine) must not free banned people.

- **Generate it once:** `python -c "import secrets; print(secrets.token_urlsafe(50))"`, put it in `.env` (chmod 600).
  Production refuses to start if it is missing, shorter than 32 characters, or equal to `SECRET_KEY`.
  Dev uses an insecure built-in default.
- **Never rotate it while any ban is active, permanent ones included.** The hashes cannot be recomputed with a new key
  (the GitHub ids are not stored), so after a rotation every hash made with the old key stops matching and every
  banned person can sign up again. If you must rotate: do it when `Moderation > Banned identities` is empty (bans end
  and are pruned daily), or accept that those bans lapse.
- **Keep it secret like a password.** GitHub ids are small numbers, so anyone who has the key and the hashes could test
  which ids are banned. Without the key the hashes tell nothing.
- **Backups:** the key lives in `.env`, not in the database, so a database backup alone does not contain it. Keep a copy
  of `.env` where your other secrets are, or a restored database cannot match its ban hashes.

**First deploy of this version:** `python manage.py rehash_bans` once (safe to repeat). It converts ban hashes made
before `BAN_HASH_KEY` existed (they were keyed from `SECRET_KEY`) for every ban whose account still exists. A ban whose
account was deleted cannot be converted (nothing to compute the new hash from); the command says how many there are,
and they keep matching through `SECRET_KEY` / `SECRET_KEY_FALLBACKS` until they expire, so do not rotate `SECRET_KEY`
without a fallback before then. When the command reports "No old-scheme hashes left", `SECRET_KEY` has nothing to do
with bans any more. **Do not roll the migration back after `rehash_bans`:** converted rows only match with this code.

## Email (провайдер, DNS, сповіщення й дайджест)

Один механізм для всіх листів: сповіщення підтримки команді (`support/notify.py`) і, коли
`EMAIL_NOTIFICATIONS_ENABLED=true`, листи учасникам (`emails/`). Листи учасникам ніколи не надсилаються прямо в
запиті: події додають рядок у чергу `EmailOutbox`, а `send_email_queue` надсилає з повторними спробами.

### 1. Провайдер (на прикладі Resend і Brevo)

- **Resend:** зареєструйся, *Domains → Add domain* → `shipmark.org` (регіон ближче до серверів). Resend покаже записи
  DNS. *API Keys → Create* з правом *Sending access* на цей домен. Інструкція: https://resend.com/docs (розділ *Domains*)
- **Brevo:** *Senders, Domains & Dedicated IPs → Domains → Add a domain* → `shipmark.org`, додай показані записи,
  потім *SMTP & API → API Keys → Generate*. Інструкція: https://help.brevo.com (стаття *Authenticate your domain with Brevo*)
- Postmark і SendGrid підключаються так само (`EMAIL_PROVIDER=postmark` / `sendgrid`).

### 2. DNS для shipmark.org (загально; точні значення бере з панелі провайдера)

| Запис | Навіщо | Як виглядає |
|---|---|---|
| **SPF** (TXT на `shipmark.org` або піддомені, який дасть провайдер) | дозволяє провайдеру надсилати від імені домену | `v=spf1 include:<домен провайдера> ~all`. Якщо SPF уже є (наприклад, для пошти на домені), **додай** `include:` у той самий запис: два SPF-записи ламають перевірку |
| **DKIM** (TXT або CNAME, ім'я на кшталт `resend._domainkey`) | підпис листів ключем провайдера | значення копіюєш з панелі як є |
| **DMARC** (TXT на `_dmarc.shipmark.org`) | що робити з листами, які не пройшли SPF/DKIM | почни з `v=DMARC1; p=none; rua=mailto:<твоя адреса>`; через 2–4 тижні без проблем — `p=quarantine` |
| Return-path / bounce (MX або CNAME, якщо провайдер просить) | відмови повертаються провайдеру | як у панелі |

Після додавання записів натисни *Verify* у панелі провайдера (DNS оновлюється від кількох хвилин до кількох годин).

### 3. Config Vars на Heroku

```
EMAIL_PROVIDER=resend                       # або brevo
EMAIL_API_KEY=<ключ з панелі>
DEFAULT_FROM_EMAIL=Shipmark <hello@shipmark.org>
SUPPORT_INBOX_EMAIL=<скринька команди>      # як і раніше, для сповіщень підтримки
EMAIL_NOTIFICATIONS_ENABLED=true            # лише коли домен підтверджено й тестовий лист дійшов
ANYMAIL_WEBHOOK_SECRET=<user>:<довгий-випадковий-пароль>   # лише для відмов і скарг
RESEND_WEBHOOK_SIGNING_SECRET=<whsec_...>                  # для вебхука Resend
```

Без `EMAIL_PROVIDER` усе працює як раніше (SMTP з `EMAIL_HOST`...).

### 4. Вебхук відмов і скарг (необов'язково, рекомендовано)

У панелі провайдера додай webhook для подій bounce / complaint (Resend: *Webhooks → Add endpoint*, події
`email.bounced`, `email.complained`; Brevo: *Transactional → Settings → Webhook*, події *Hard bounce*, *Spam*):

```
https://<user>:<пароль>@shipmark.org/email/webhooks/resend/tracking/     # або /brevo/tracking/
```

`<user>:<пароль>` — те саме значення, що в `ANYMAIL_WEBHOOK_SECRET`. Resend додатково потребує
`RESEND_WEBHOOK_SIGNING_SECRET` зі сторінки вебхука. Для SendGrid додай `SENDGRID_TRACKING_WEBHOOK_VERIFICATION_KEY`
із налаштувань підписаного Event Webhook. Для Brevo і Postmark автентифікацію виконує Basic auth через HTTPS.
Маршрут приймає лише POST до 256 КіБ. Жорстка відмова або скарга позначає адресу недоставною: листи на неї
припиняються, людина бачить це в *Settings → Notifications* і може вказати іншу адресу.
[Resend signing](https://resend.com/docs/webhooks/verify-webhooks-requests)

### 5. Heroku Scheduler

| Команда | Частота | Що робить |
|---|---|---|
| `python manage.py send_email_queue` | кожні 10 хвилин | Надсилає листи з черги; помилки — повтор через 5, 10, 20, 40 хв, після 5 спроб лист у стані Failed (адмінка → Retry sending) |
| `python manage.py send_weekly_digest` | щодня (наприклад, 07:00 UTC) | У понеділок (до середи наздоганяє пропущений запуск) ставить у чергу дайджест за минулий тиждень — один на людину на тиждень; щодня — зведення нових підписників (не частіше разу на добу) |
| `python manage.py prune_insights` | щодня | Видаляє тижневі лічильники статистики, старші за 104 тижні |

З `EMAIL_NOTIFICATIONS_ENABLED=false` перші дві команди нічого не роблять (їх можна додати заздалегідь).

### 6. Перевірка

1. Адмінка → **Email & insights → Email queue → Send test email**: лист іде на адресу твого адмін-акаунта одразу,
   результат (або помилка провайдера) показується зверху. Те саме з терміналу: `python manage.py send_test_email --to <адреса>`.
2. `python manage.py check` не показує `support.W00N` (наприклад, «EMAIL_PROVIDER resend needs EMAIL_API_KEY»).
3. Увімкни `EMAIL_NOTIFICATIONS_ENABLED`, у *Settings → Notifications* увімкни дайджест і запусти
   `python manage.py send_weekly_digest --force`, потім `send_email_queue`. Відкрий лист: посилання «Unsubscribe»
   працює без входу, у Gmail є кнопка «Відписатися» (заголовок `List-Unsubscribe`).
4. На головній адмінки рядок «Emails sent, last 7 days / Email errors / Undeliverable addresses».

## Billing (Shipmark Pro)

### 1. Прогнати локально з fake

1. Активуй `.venv`, встанови `requirements/dev.txt` і вибери окрему локальну SQLite.

   ```bash
   export DATABASE_URL=sqlite:///db-upgrade.sqlite3
   export DEBUG=true BILLING_ENABLED=true BILLING_PROVIDER=fake BILLING_CHECKOUT_OPEN=true
   export SITE_URL=http://localhost:8000
   python manage.py migrate
   python manage.py seed_fake_billing
   python manage.py runserver localhost:8000
   ```

2. Увійди тестовим акаунтом і відкрий **Pricing** у футері. Перемкни місяць і рік, звір суму й натисни Get Pro. `seed_fake_billing` створює демонстраційні ціни USD 9.99 і USD 99.90 (свої можна задати як `--month 4.99 --year 49.90`). Існуючі суми можна редагувати в адмінці.
3. Вибери **Pay (webhook later)**. Сторінка подяки чекає. Відкрий **Settings → Billing → Manage subscription**, достав відкладений вебхук і перевір активний Pro. Тестовий портал також імітує збій, успішний повтор, поновлення, скасування й повне повернення.
4. У **Billing → Billing events → Webhook health** перевір доставку. Для перевірки листів додай `EMAIL_NOTIFICATIONS_ENABLED=true` і `EMAIL_PROVIDER=console`, після зміни стану запусти `python manage.py send_email_queue`. Зупини локальний сервер після перевірки.

### 2. Підготувати Stripe у тестовому середовищі

1. У Stripe Sandbox створи або вибери окремий акаунт для перевірки. Задай `STRIPE_SECRET_KEY` із цього середовища. Налаштуй Customer Portal, де клієнти можуть бачити рахунки, оновлювати спосіб оплати і скасовувати наприкінці періоду. Вимкни в порталі зміну плану й кількості. Увімкни потрібні квитанції в Stripe. [Налаштування Customer Portal](https://docs.stripe.com/customer-management/configure-portal)
2. Додай webhook destination на `https://<host>/billing/webhook/stripe/`. Скопіюй його signing secret у `STRIPE_WEBHOOK_SECRET`. Події: `checkout.session.completed`, `customer.subscription.created`, `customer.subscription.updated`, `customer.subscription.deleted`, `customer.subscription.paused`, `customer.subscription.resumed`, `invoice.payment_failed`, `charge.refunded`. [Вебхуки Stripe](https://docs.stripe.com/webhooks)
3. Shipmark створює ціни з включеним податком і вимикає Adaptive Pricing та промокоди для сесії. Якщо завдання збирати податки підтверджено для твого акаунта, налаштуй Stripe Tax та реєстрації, потім увімкни `STRIPE_AUTOMATIC_TAX=true`. [Stripe Tax у Checkout](https://docs.stripe.com/tax/checkout)

### 3. Або підготувати Paddle Billing у sandbox

1. Створи API-ключ у sandbox з доступом читати/створювати/оновлювати ціни й продукти, створювати/читати/скасовувати транзакції, читати/скасовувати підписки, створювати сесію клієнтського порталу і читати Checkout settings та Currency conversions. Задай `PADDLE_API_KEY` і `PADDLE_ENVIRONMENT=sandbox`. [Ключі й дозволи Paddle](https://developer.paddle.com/api-reference/about/permissions/)
2. У Paddle налаштуй обов’язковий Default payment link для API транзакцій. Для кнопки Shipmark створи окремий **Hosted Checkout**. У ньому вкажи Redirect URL `https://<host>/billing/thanks/` і скопіюй Paddle URL `/checkout/...` у `PADDLE_CHECKOUT_URL`. У live доступ до Hosted Checkout потребує окремого погодження Paddle. [Default payment link](https://developer.paddle.com/build/transactions/default-payment-link/) · [Hosted Checkout і параметр transaction_id](https://developer.paddle.com/paddle-js/about/hosted-checkout/)
3. Вимкни конвертацію в інші валюти, введення промокодів і автоматичні знижки повторного залучення для цього checkout. Shipmark задає ціну з включеним податком, фіксованою кількістю 1, без регіональних цін і пробного періоду. Checkout звіряє валюту й суму транзакції з Pricing. [Налаштування Paddle](https://developer.paddle.com/api-reference/settings/)
4. Створи Notification destination на `https://<host>/billing/webhook/paddle/`. Скопіюй секрет у `PADDLE_WEBHOOK_SECRET`. Події: `transaction.completed`, `transaction.payment_failed`, усі `subscription.created`, `subscription.activated`, `subscription.updated`, `subscription.canceled`, `subscription.past_due`, `subscription.paused`, `subscription.resumed`, `subscription.trialing` і `adjustment.created`, `adjustment.updated`.

### 4. Додати ціни й перевірити до ввімкнення продажів

1. У тестовому середовищі застосуй міграції, заповни Config Vars обраного провайдера і вистав `BILLING_ENABLED=true`. Провайдер, його ключі, вебхук, база та checkout мають належати одному середовищу. На бойовому сайті тримай `BILLING_ENABLED=false` до завершення цієї перевірки.
2. Як суперкористувач відкрий **Billing → Plans → Add plan**. Введи code `pro`, назву, ISO-валюту, місячну й річну ціну звичайним числом, наприклад `9.99` або `9,99` (у базі й у провайдера це 999 центів). Почни з вимкненого **Active**. Збереження створює ціни й читає їх назад. `*_PRICE_ID` в env не потрібні. Підтверджені місячний і річний ID зберігаються в Plan.
3. Звір поля **Confirmed by the provider** і **Provider price ids**. Дія **Sync prices from provider** читає чинні ціни. Дія **Push prices to the provider** повторює створення після збою. Зміна понад утричі потребує позначки-підтвердження. Активуй тариф після звірки. Нова ціна діє для нових оплат. Підписки продовжуються на своїх цінах.
4. Для обох періодів порівняй валюту та повну суму на Pricing, екрані провайдера й квитанції. Перевір кілька країн, якщо продажі міжнародні. Кредит на рахунку клієнта може зменшувати залишок до оплати в провайдера. Перевір тестову оплату, доставку вебхука, Billing, портал, скасування, повтор доставки, повернення й видалення тестового акаунта. У **Billing events** переглянь останній час і помилки. Тіло вебхука і реквізити картки Shipmark не зберігає.
5. Для live повтори налаштування з live-ключами і live-вебхуком. Визнач комерційні ціни, перевір податки й затвердь юридичні тексти та строки повернення. Після цього ввімкни Billing і активуй контрольований тариф. `fake` і тестові ключі використовуй лише в окремому середовищі.

### 5. Супровід

- У Heroku Scheduler додай `python manage.py billing_maintenance` **щодня**. Команда завершує прострочені доступи й звіряє прострочені стани з API. Нормальний шлях оновлення підписки — підписаний вебхук. Для помилок обробки переглянь `Billing events` і повтори доставку з панелі провайдера.
- Для тимчасової зупинки **нових продажів** вимкни Active на тарифі. Вебхуки, наявні клієнти і портал тоді продовжують працювати. `BILLING_ENABLED=false` приховує Billing навіть для наявних клієнтів і повертає 404 на вебхуки. Самі поновлення в Stripe чи Paddle контролюються там. Якщо вимикаєш Billing, спершу закрий незавершені оплати й визнач, що має статися з поновленнями провайдера.
- Перевір перед релізом `manage.py check`, `makemigrations --check --dry-run` і повні тести. `python scripts/screens.py after-part-7 --widths 360,390,768,1440` використовує fake та окрему SQLite. Для перевірки прихованого Billing додай `--billing-off` і вибери іншу папку результатів.

## Support inbox (форма підтримки і пошта)

Повідомлення з `/support/` завжди зберігаються в адмінці (розділ Support → Inbox). Лист на пошту — лише
сповіщення «прийшло нове повідомлення» (простий текст, без вкладень). Якщо пошта не налаштована або не працює,
повідомлення все одно зберігається.

**Хто бачить інбокс.** Суперкористувач і персонал (`is_staff`), якому в адмінці дали дозволи
`support | support message | Can view` (читати й завантажувати вкладення) і `Can change` (статус, нотатки).
Іншим працівникам розділ не показується, а посилання на вкладення дає 404.

**Вкладення лежать приватно.** Папка `SUPPORT_ROOT` (типово `/srv/shipmark/private/support`) — поза `MEDIA_ROOT`,
nginx її **не** роздає (не додавай для неї `location`). Права: власник — користувач, від якого працює gunicorn,
`chmod 700`. Резервна копія — окремим рядком cron (розділ Backups). Перенесення в S3: у `config/settings/prod.py`
у production вже налаштовано приватний префікс `support/` через дозволений django-storages; staff view і заборона browser URL збережені. Бакет має забороняти anonymous доступ; див. DEPLOY_CHECKLIST.

**IP для ліміту.** У nginx: `proxy_set_header X-Real-IP $remote_addr;` і в `.env`: `CLIENT_IP_HEADER=HTTP_X_REAL_IP`.
Адреса не зберігається: з неї рахується солений хеш, який живе в кеші до 24 годин.

### Чому лист не приходить (діагностика, 2026-11-14)

Сповіщення надсилає `support/notify.py::notify_inbox` одразу після збереження повідомлення. Воно **мовчки нічого не
робило**, бо в `.env` не було жодної з цих змінних:

- `SUPPORT_INBOX_EMAIL` порожня → лист навіть не формується (тепер у лог пишеться
  `support notification skipped ... SUPPORT_INBOX_EMAIL is empty`).
- `EMAIL_BACKEND` у dev типово `console` (`config/settings/base.py`): лист друкується в терміналі `runserver`, у
  скриньку не йде. У prod типово `smtp` (`config/settings/prod.py`).
- `EMAIL_HOST` типово `localhost`, `EMAIL_HOST_USER`/`EMAIL_HOST_PASSWORD` порожні → SMTP не має куди і з чим
  підключатися. `DEFAULT_FROM_EMAIL` типово `webmaster@localhost` — Gmail такого відправника не прийме.

Змінні читає `django-environ` з реального оточення або з `.env` у корені проєкту (реальні змінні мають перевагу).
Помилка відправки пишеться в лог рівня ERROR без тексту повідомлення: `python manage.py show_errors` або
`logs/errors.jsonl`, рядок `support notification failed for message N: <тип помилки>`. Успіх у prod — рядок INFO
`support notification for message N handed to smtp` у stdout gunicorn.

Де видно, що пошта не налаштована:
- `python manage.py send_test_email` — друкує налаштування (пароль лише як «set, hidden»), перелічує проблеми,
  надсилає тестовий лист і пояснює помилку простими словами. Код виходу 1, якщо лист не пішов.
- У prod (`DEBUG` вимкнено) кожна команда `manage.py` (`check`, `migrate`) показує попередження `support.W00N`.
- В адмінці на сторінці Support → Inbox жовтий банер «New messages do not reach the support mailbox» з причинами.

### Gmail як скринька підтримки (покроково)

Нічого з цього не треба нікому пересилати: пароль застосунку живе лише у файлі `.env` на сервері (і на твоєму
ноутбуці, якщо перевіряєш звідти).

1. Акаунт Gmail, **з якого** сайт надсилає листи. Можна саму скриньку підтримки (`shipmark.org@gmail.com`), можна
   окремий акаунт. Особисту пошту не використовуй.
2. Увімкни **двоетапну перевірку** в цьому акаунті: myaccount.google.com → «Безпека» → «Двоетапна перевірка».
   Без неї пункт «Паролі застосунків» не з'явиться.
3. Створи **пароль застосунку**: myaccount.google.com → у пошуку «Паролі застосунків» (App passwords) → назва,
   наприклад `shipmark server` → «Створити». Google покаже 16 літер у чотирьох групах. Скопіюй їх **без пробілів**.
   Звичайний пароль від акаунта тут не працює (буде `SMTPAuthenticationError`).
4. Додай у `.env` (на сервері: `/srv/shipmark/.env`, `chmod 600`). Значення в `<...>` заміни своїми, лапки не треба:

   ```
   EMAIL_HOST=smtp.gmail.com
   EMAIL_PORT=587
   EMAIL_USE_TLS=true
   EMAIL_HOST_USER=<акаунт-відправник>@gmail.com
   EMAIL_HOST_PASSWORD=<16-літер-пароль-застосунку-без-пробілів>
   DEFAULT_FROM_EMAIL=Shipmark <<акаунт-відправник>@gmail.com>
   SUPPORT_INBOX_EMAIL=shipmark.org@gmail.com
   ```

   `DEFAULT_FROM_EMAIL` — та сама адреса, що `EMAIL_HOST_USER` (Gmail все одно підставляє свій акаунт у «Від»).
   `SUPPORT_INBOX_EMAIL` — куди приходять сповіщення; може збігатися з відправником. `EMAIL_BACKEND` у prod не
   задавай (типово SMTP).
5. Перевір із сервера:

   ```
   DJANGO_SETTINGS_MODULE=config.settings.prod python manage.py send_test_email
   ```

   Має бути `Sent to shipmark.org@gmail.com`. Лист може прийти за хвилину, перший — інколи в «Спам» (познач «Не спам»).
   З ноутбука (dev друкує листи в термінал): заповни ті самі рядки в локальному `.env` і запусти
   `python manage.py send_test_email --smtp` — тоді лист піде через Gmail.
6. Перезапусти gunicorn (так, як він у тебе запущений, наприклад `sudo systemctl restart <назва-сервісу>`), щоб воркери прочитали новий `.env`, і надішли
   повідомлення через `/support/` з іншого браузера.
7. Відповідати просто: у листі-сповіщенні натисни «Відповісти» (Reply-To — адреса людини) або в адмінці «Reply by
   email». Після відповіді постав статус «Answered», коли тема вичерпана — «Closed».

Що означає помилка `send_test_email`:
- `SMTPAuthenticationError` — неправильний пароль застосунку, пробіли в ньому, або вимкнена двоетапна перевірка.
- `gaierror` / `ConnectionRefusedError` — неправильний `EMAIL_HOST` або `EMAIL_PORT`.
- `TimeoutError` — хостинг блокує вихідний порт 587 (деякі блокують SMTP; тоді спитай підтримку хостингу).
- `SMTPSenderRefused` — `DEFAULT_FROM_EMAIL` не збігається з акаунтом.

Gmail обмежує ~500 листів на добу; для сповіщень цього вистачає. Відкликати пароль застосунку можна там само, де
створював, основний пароль не змінюється.

## Community: switching it on

The community ships switched off (`COMMUNITY_ENABLED` unset = false): no link, and every `/community/` route is 404.
Export keeps saved community records without links while the feature is off. Account deletion handles them either way.

Two switches, one answer (`community.flags.enabled()`): the admin's **Site → Site settings → Community** (superusers
only) has three choices. **On** and **Off** win over the environment and take effect on the next request in every
worker, with no deploy or restart; **Follow the environment** (the default, also when the row was never saved) uses
`COMMUNITY_ENABLED`. Every change is written to the Audit log (`admin.site_settings.community`, old and new value).

1. Back up the database and the media folder (section "Backups"); community pictures go into the same media backup,
   under `MEDIA_ROOT/community/`, so nothing new is needed there.
2. Make sure at least one person besides you has the moderator badge (`manage.py grant_badge`): there is no
   pre-moderation, so reports need someone to answer them (risk 1 in `docs/COMMUNITY_PLAN.md`).
3. Add the `community_daily` cron line (section "Cron jobs") and run it once by hand.
4. Post the pinned welcome thread from the official account: `manage.py post_welcome` (once; `--board <slug>` to choose
   the board, `--force` for a new one). It works with the flag still off, so you can check it in the admin first.
   Optionally `manage.py seed_launch_content` (idempotent, `--dry-run` to preview): five discussion starters from the
   same official account, written as the team, so the first visitors do not meet an empty forum. No other account is used.
5. Choose **On** in the admin's Site settings (or set `COMMUNITY_ENABLED=true` in the Config Vars and keep the admin
   on "Follow the environment"). Open `/community/`, post a thread with a picture from a
   second account, reply with text or an image, report it and handle the report in `/mod/`.
6. The proxy's upload limit (`client_max_body_size 25m`) already covers a thread with 4 pictures of 5 MB.
7. The Terms changed for the community (`TERMS_VERSION` 2026-11-13): signed-in people accept them again on their next
   visit. Have the community parts of Terms and Privacy reviewed with the rest before enabling the feature.

To switch it off again, choose **Off** in Site settings (or unset the variable while the admin follows the environment):
posts stay in the database and come back when it is on.
`seed_community` (demo content) refuses to run without `DEBUG`; never copy a development database with demo
accounts (`demo-*`) to production.

## Pre-launch checklist

Server
- [ ] HTTPS works; the proxy overwrites `X-Forwarded-Proto` and serves `/media/`; upload size limit is set.
- [ ] `check --deploy` prints "no issues"; `pip-audit -r requirements/prod.txt` is clean.
- [ ] `migrate`, `createcachetable`, `collectstatic` ran; `createsuperuser` done; admin opens at the private `ADMIN_URL` and `/admin/` is 404.
- [ ] Full test suite passed once on PostgreSQL (section above).
- [ ] Cron lines installed; each command run once by hand with `-v 2`; `logrotate` rule added.
- [ ] Backups run, one copy is off the server, **a restore was tested**.
- [ ] gunicorn restarts by itself after a crash and a reboot (kill it once and look).
- [ ] Logs are JSON on stdout and show no IP addresses; you know where to read them.
- [ ] `LOG_DIR` is writable by the app user; open a missing page and check that `show_errors --notfound` lists it.

Accounts and secrets
- [ ] GitHub OAuth App uses the production callback URL; a real sign-in works end to end.
- [ ] `.env` is `chmod 600`, owned by the app user; `SECRET_KEY` and `BAN_HASH_KEY` differ from dev (and from each other), and `.env` is backed up with your other secrets; no secrets in git (`git log -p | grep -i secret`).
- [ ] After a few days on HTTPS: `SECURE_HSTS_SECONDS=31536000`. Do not use hstspreload.org until you are sure.

Content and law
- [ ] `config/branding.py`: real site name and `CONTACT_EMAIL`; Config Vars `LEGAL_OPERATOR_NAME` and `LEGAL_CONTACT_EMAIL` set (Privacy and Terms); logo files in `static/brand/` replaced.
- [ ] Privacy, terms and cookies texts reviewed by a lawyer. Verify the approved proxy access-log retention (see
      `docs/DATA_INVENTORY.md`): the approved launch policy is the short Heroku log stream (up to approximately one week), no drain/add-on, Cloudflare DNS-only, and 14-day retention for every backup copy. The texts were updated on 2026-11-12 (profile data, pictures,
      moderator access, appeals, language cookie) without bumping `TERMS_VERSION`, because the site is not public yet.
      After launch, bump `TERMS_VERSION` whenever the Terms change.
- [ ] pl, de, es, fr, pt-br translations reviewed by native speakers, or remove those languages from `LANGUAGES` for now.
- [ ] Support: `SUPPORT_INBOX_EMAIL` and SMTP set, `send_test_email` arrives (no `support.W00N` warning in `manage.py check`), a test message with an attachment shows in
      the admin inbox and its attachment downloads; `/support/attachment/<id>/` is 404 when signed out; `SUPPORT_ROOT`
      is outside `MEDIA_ROOT` and not served by nginx; `CLIENT_IP_HEADER` set; `prune_support` in cron.
- [ ] Community (only if it launches): the steps in "Community: switching it on"; rules, Terms and Privacy community
      parts reviewed; a second moderator exists.

By hand, on the live site (phone and desktop)
- [ ] Sign in with GitHub, create a project, **upload a screenshot** (checks the media folder permissions), publish it.
- [ ] Verify a domain, run the repo check, open the badge SVG, like and follow from a second account.
- [ ] Report a project and handle the report in the admin; export your data; delete a test account.
- [ ] Open the browser console on the main pages: no CSP errors.

## Security headers

CSP and Permissions-Policy are added by `config/middleware.py`; the policy is `CONTENT_SECURITY_POLICY` in
`config/settings/base.py`. Pages must not use inline `<script>`, `<style>`, `style="..."` or `onclick="..."` (a test checks this).
The admin is excluded from the CSP because django-unfold needs inline code.

## Approved launch privacy decisions

- Processors are named generically in Privacy: web hosting, managed database, S3-compatible object storage, GitHub sign-in and public data, and support notification email.
- Application logs/tables contain no raw IP addresses. Salted IP hashes used for rate limits are stored in the production database cache; counters apply for at most 24 hours, and expired rows are removed by daily `prune_support` (implemented and regression-tested).
- Closed support messages and attachments are deleted 12 months after sending by that same daily command.
- Heroku routing logs include visitor IPs. Routing and sanitized JSON stdout share the account-holder-only short log stream, up to approximately one week. No long-term log drain/add-on is enabled; Cloudflare is DNS-only. Update Privacy before adding a drain/add-on or enabling a proxy. The hosting account holder must verify the actual platform retention/access settings before launch.
