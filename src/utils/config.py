"""Configuration loading utilities."""

from pathlib import Path
from typing import Any, Dict, Optional

import yaml


def load_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    """Load optimization configuration from a YAML file.

    Args:
        config_path: Path to a YAML configuration file. If None, loads
            the default configuration from config/default.yaml.

    Returns:
        Dictionary of configuration values.

    Raises:
        FileNotFoundError: If the specified config file does not exist.
        yaml.YAMLError: If the config file contains invalid YAML.
    """
    if config_path is None:
        config_path = str(
            Path(__file__).resolve().parent.parent.parent / "config" / "default.yaml"
        )

    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    with open(path) as f:
        config = yaml.safe_load(f)

    return config or {}


def parse_duration(duration_str: str) -> int:
    """Parse a human-readable duration string into seconds.

    Supports suffixes: s (seconds), m (minutes), h (hours), d (days).

    Args:
        duration_str: Duration string like "7d", "24h", "30m", "3600s".

    Returns:
        Duration in seconds.

    Raises:
        ValueError: If the duration string is malformed.
    """
    duration_str = duration_str.strip()
    if not duration_str:
        raise ValueError("Empty duration string")

    multipliers = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    suffix = duration_str[-1].lower()

    if suffix in multipliers:
        try:
            value = float(duration_str[:-1])
        except ValueError:
            raise ValueError(f"Invalid duration: {duration_str}")
        return int(value * multipliers[suffix])

    # Assume seconds if no suffix
    try:
        return int(float(duration_str))
    except ValueError:
        raise ValueError(f"Invalid duration: {duration_str}")
