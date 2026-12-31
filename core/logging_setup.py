"""Logging setup. Call once at startup."""

import logging


def setup_logging(level_name="INFO"):
    level = logging.getLevelName(str(level_name).upper())
    if not isinstance(level, int):
        level = logging.INFO  # unknown name, fall back
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
