# Load a separate local environment so the demo can run beside a developer's own site.
from pathlib import Path

import environ

_directory = Path(__file__).resolve().parents[2]
_config = _directory / ".env.local"
environ.Env.read_env(_config if _config.is_file() else _directory / ".env.local.example")

from .dev import *  # noqa: E402,F403

ROOT_URLCONF = "config.demo_urls"
