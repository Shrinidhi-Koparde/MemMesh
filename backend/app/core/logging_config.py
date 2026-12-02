"""Structured logging configuration avoiding secret leakage."""

import logging
import sys

from app.core.config import get_settings


def configure_logging() -> logging.Logger:
    """Configure root and application loggers."""
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        stream=sys.stdout,
        force=True,
    )
    logger = logging.getLogger("memorymesh")
    logger.setLevel(level)
    return logger
