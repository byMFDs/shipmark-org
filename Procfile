web: gunicorn config.wsgi
release: python manage.py migrate --noinput --settings=config.settings.prod
