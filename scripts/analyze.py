#!/usr/bin/env python3
"""Analyze a Lance dataset to assess optimization needs.

This is a read-only inspection tool that reports fragment metrics
without modifying the dataset.

Usage:
    python scripts/analyze.py /path/to/dataset.lance
    python scripts/analyze.py /path/to/dataset.lance --target-rows 500000
"""

import argparse
import json
import logging

import lance

from src.planning.planner import CompactionPlanner
from src.utils.logging import setup_logging

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analyze a Lance dataset and report optimization metrics.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "dataset_uri",
        help="URI or path to the Lance dataset",
    )
    parser.add_argument(
        "--target-rows",
        type=int,
        default=1024 * 1024,
        help="Target rows per fragment for analysis (default: 1048576)",
    )
    parser.add_argument(
        "--deletion-threshold",
        type=float,
        default=0.1,
        help="Deletion ratio threshold (default: 0.1)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output analysis as JSON",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity",
    )

    args = parser.parse_args()
    setup_logging(args.log_level)

    dataset = lance.dataset(args.dataset_uri)

    planner = CompactionPlanner(
        target_rows_per_fragment=args.target_rows,
        materialize_deletions_threshold=args.deletion_threshold,
    )

    analysis = planner.analyze(dataset)

    # Add dataset-level info
    analysis["dataset_uri"] = args.dataset_uri
    analysis["schema_fields"] = [f.name for f in dataset.schema]
    analysis["target_rows_per_fragment"] = args.target_rows
    analysis["materialize_deletions_threshold"] = args.deletion_threshold

    # Compute recommendations
    needs_compaction = (
        analysis["small_fragments"] > 0 or analysis["high_deletion_fragments"] > 0
    )
    analysis["recommendation"] = (
        "COMPACTION RECOMMENDED" if needs_compaction else "NO COMPACTION NEEDED"
    )

    if args.json:
        print(json.dumps(analysis, indent=2))
    else:
        print(f"\nDataset Analysis: {args.dataset_uri}")
        print("=" * 60)
        print(f"  Version:              {analysis['dataset_version']}")
        print(f"  Total fragments:      {analysis['num_fragments']}")
        print(f"  Total rows:           {analysis['total_rows']}")
        print(f"  Total deletions:      {analysis['total_deletions']}")
        print(f"  Small fragments:      {analysis['small_fragments']}")
        print(f"  High-deletion frags:  {analysis['high_deletion_fragments']}")
        print(f"  Schema fields:        {', '.join(analysis['schema_fields'])}")
        print(f"\n  >> {analysis['recommendation']}")
        print("=" * 60)


if __name__ == "__main__":
    main()
