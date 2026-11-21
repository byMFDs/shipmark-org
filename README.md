# Shipmark

Shipmark is a portfolio for people who build with AI. Project pages show repository ownership, domain control and
uptime checks. Builders helps clients and employers find people with published work. Members can see private weekly
statistics. Email notifications and Pro are enabled separately.

## Setup (Linux)

Needs Python 3.12+ and git.

```bash
git clone <repo-url> shipmark && cd shipmark
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements/dev.txt
cp .env.example .env
# Use a separate database when testing the upgrade over an existing checkout.
export DATABASE_URL=sqlite:///db-upgrade.sqlite3
python manage.py migrate
python manage.py runserver
```

Always open **http://localhost:8000/**, not 127.0.0.1. GitHub sign-in works only there (the OAuth
app's callback is a localhost URL), and a browser keeps cache, theme and cookies per address, so the
two can look different. In development `127.0.0.1` is redirected to `localhost` automatically, and
static files are sent with `Cache-Control: no-cache`, so CSS and JS edits show on a normal reload.

## Everyday commands

Private community test data, safe cleanup and recovery: [docs/TEST_DATA.md](docs/TEST_DATA.md).

```bash
source .venv/bin/activate
python manage.py check
python manage.py test               # all tests
python manage.py test --parallel    # all tests across several processes
python manage.py test pages         # one app
python manage.py makemigrations && python manage.py migrate
```

## Settings

- `config.settings.dev` is the default for `manage.py` (SQLite, DEBUG on, insecure dev key).
- `config.settings.prod` is the default for `wsgi.py`/`asgi.py`. It requires `SECRET_KEY`,
  `BAN_HASH_KEY` and `DATABASE_URL` (PostgreSQL) and fails at startup if they are missing.
- All variables are documented in `.env.example`.

## Production dependencies

```bash
pip install -r requirements/prod.txt
python manage.py collectstatic --noinput
gunicorn config.wsgi
```

The production release uses Heroku Postgres, private Cloudflare R2 and GitHub deploys. Follow [Реліз upgrade](docs/DEPLOY_NOTES.md#реліз-upgrade).
