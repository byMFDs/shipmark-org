#!/usr/bin/env python
"""Django's command line (dev settings by default).

Django's command-line utility for administrative tasks."""
import os
import sys


def main():
    """Run a manage.py command."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
