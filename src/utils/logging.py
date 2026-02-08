"""Logging configuration."""

import logging
import sys


def setup_logging(level: str = "INFO") -> logging.Logger:
    """Configure structured logging for the optimization pipeline.

    Args:
        level: Log level string (DEBUG, INFO, WARNING, ERROR).

    Returns:
        Root logger for the optimization pipeline.
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )

    return logging.getLogger("lance_optimizer")
