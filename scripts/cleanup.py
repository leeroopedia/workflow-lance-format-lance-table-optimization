#!/usr/bin/env python3
"""Clean up old versions of a Lance dataset.

This is a standalone script for running only the cleanup step,
useful when compaction is handled separately or on a different schedule.

Usage:
    python scripts/cleanup.py /path/to/dataset.lance
    python scripts/cleanup.py /path/to/dataset.lance --older-than 30d
    python scripts/cleanup.py /path/to/dataset.lance --older-than 24h --delete-unverified
"""

import argparse
import logging
import sys
from datetime import timedelta

import lance

from src.cleanup.cleaner import VersionCleaner
from src.utils.config import parse_duration
from src.utils.logging import setup_logging

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Remove old versions and unreferenced files from a Lance dataset.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "dataset_uri",
        help="URI or path to the Lance dataset",
    )
    parser.add_argument(
        "--older-than",
        default="7d",
        help="Remove versions older than this duration (default: 7d)",
    )
    parser.add_argument(
        "--delete-unverified",
        action="store_true",
        help="Delete unverified files from incomplete transactions",
    )
    parser.add_argument(
        "--allow-tagged",
        action="store_true",
        help="Allow cleanup of tagged versions without error",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity",
    )

    args = parser.parse_args()
    setup_logging(args.log_level)

    older_than_seconds = parse_duration(args.older_than)

    dataset = lance.dataset(args.dataset_uri)

    cleaner = VersionCleaner(
        older_than=timedelta(seconds=older_than_seconds),
        delete_unverified=args.delete_unverified,
        error_if_tagged_old_versions=not args.allow_tagged,
    )

    try:
        result = cleaner.cleanup(dataset)
    except Exception:
        logger.exception("Cleanup failed")
        sys.exit(1)

    bytes_mb = result.bytes_removed / (1024 * 1024)
    print(f"\nCleanup complete:")
    print(f"  Versions removed: {result.old_versions_removed}")
    print(f"  Space reclaimed:  {bytes_mb:.2f} MB")


if __name__ == "__main__":
    main()
