"""Tiny .env loader (like the dotenv package in Node)."""

import os


def load_env_file(path=".env"):
    """Read KEY=VALUE lines into os.environ. Real environment variables win.
    shortcut: no multi-line values, no variable expansion, upgrade to python-dotenv if needed.
    """
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as env_file:
        for line in env_file:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            if key not in os.environ:
                os.environ[key] = value


def get_env(name, default=None):
    return os.environ.get(name, default)


def get_int_env(name, default):
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError:
        raise ValueError(
            "Environment variable %s must be an integer, got %r" % (name, value)
        )


def get_bool_env(name, default=False):
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")
