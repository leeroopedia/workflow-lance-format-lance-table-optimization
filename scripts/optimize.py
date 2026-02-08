#!/usr/bin/env python3
"""Run the full Lance table optimization pipeline.

Usage:
    python scripts/optimize.py /path/to/dataset.lance
    python scripts/optimize.py /path/to/dataset.lance --config config/default.yaml
    python scripts/optimize.py /path/to/dataset.lance --skip-cleanup
    python scripts/optimize.py /path/to/dataset.lance --target-rows 500000
"""

import argparse
import logging
import sys

from src.pipeline import OptimizationPipeline
from src.utils.config import load_config
from src.utils.logging import setup_logging

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Optimize a Lance dataset by compacting fragments, "
        "optimizing indices, and cleaning up old versions.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "dataset_uri",
        help="URI or path to the Lance dataset (e.g., /data/my_table.lance)",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Path to YAML configuration file (default: config/default.yaml)",
    )
    parser.add_argument(
        "--target-rows",
        type=int,
        default=None,
        help="Override target_rows_per_fragment from config",
    )
    parser.add_argument(
        "--deletion-threshold",
        type=float,
        default=None,
        help="Override materialize_deletions_threshold (0.0-1.0)",
    )
    parser.add_argument(
        "--num-threads",
        type=int,
        default=None,
        help="Override number of compaction threads",
    )
    parser.add_argument(
        "--older-than",
        default=None,
        help="Override cleanup retention period (e.g., '7d', '24h')",
    )
    parser.add_argument(
        "--skip-compaction",
        action="store_true",
        help="Skip the compaction step",
    )
    parser.add_argument(
        "--skip-index-optimization",
        action="store_true",
        help="Skip the index optimization step",
    )
    parser.add_argument(
        "--skip-cleanup",
        action="store_true",
        help="Skip the old version cleanup step",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default: INFO)",
    )

    args = parser.parse_args()
    setup_logging(args.log_level)

    config = load_config(args.config)

    # Apply CLI overrides
    if args.target_rows is not None:
        config.setdefault("compaction", {})["target_rows_per_fragment"] = args.target_rows
    if args.deletion_threshold is not None:
        config.setdefault("compaction", {})[
            "materialize_deletions_threshold"
        ] = args.deletion_threshold
    if args.num_threads is not None:
        config.setdefault("compaction", {})["num_threads"] = args.num_threads
    if args.older_than is not None:
        config.setdefault("cleanup", {})["older_than"] = args.older_than

    pipeline = OptimizationPipeline(config)

    try:
        result = pipeline.run(
            dataset_uri=args.dataset_uri,
            skip_compaction=args.skip_compaction,
            skip_index_optimization=args.skip_index_optimization,
            skip_cleanup=args.skip_cleanup,
        )
    except Exception:
        logger.exception("Optimization pipeline failed")
        sys.exit(1)

    # Print summary
    print("\n" + "=" * 60)
    print("OPTIMIZATION SUMMARY")
    print("=" * 60)

    if result.compaction:
        c = result.compaction
        print(f"  Compaction:")
        print(f"    Fragments removed: {c.fragments_removed}")
        print(f"    Fragments added:   {c.fragments_added}")
        print(f"    Files removed:     {c.files_removed}")
        print(f"    Files added:       {c.files_added}")

    if result.index_optimization:
        idx = result.index_optimization
        print(f"  Index Optimization:")
        print(f"    Indices optimized: {idx.indices_optimized}")
        print(f"    Version:           v{idx.dataset_version_before} -> v{idx.dataset_version_after}")

    if result.cleanup:
        cl = result.cleanup
        bytes_mb = cl.bytes_removed / (1024 * 1024)
        print(f"  Cleanup:")
        print(f"    Versions removed:  {cl.old_versions_removed}")
        print(f"    Space reclaimed:   {bytes_mb:.2f} MB")

    if result.skipped_steps:
        print(f"  Skipped: {', '.join(result.skipped_steps)}")

    print("=" * 60)


if __name__ == "__main__":
    main()
