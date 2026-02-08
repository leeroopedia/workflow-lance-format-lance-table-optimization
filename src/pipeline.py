"""End-to-end optimization pipeline orchestrator.

Combines compaction planning, fragment rewriting, index optimization,
and version cleanup into a single configurable pipeline.
"""

import logging
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Dict, Optional

import lance

from src.cleanup.cleaner import CleanupResult, VersionCleaner
from src.indexing.optimizer import IndexOptimizationResult, IndexOptimizer
from src.planning.planner import CompactionPlanner
from src.rewriting.executor import CompactionExecutor, CompactionResult

logger = logging.getLogger(__name__)


@dataclass
class PipelineResult:
    """Aggregated results from the full optimization pipeline."""

    compaction: Optional[CompactionResult] = None
    index_optimization: Optional[IndexOptimizationResult] = None
    cleanup: Optional[CleanupResult] = None
    skipped_steps: list = field(default_factory=list)


class OptimizationPipeline:
    """Orchestrates the full table optimization workflow.

    The pipeline executes five logical steps:

    1. **Compaction Planning** - Identify fragments needing compaction.
    2. **Fragment Rewriting** - Rewrite and merge fragments.
    3. **Index Optimization** - Remap indices to the new layout.
    4. **Compaction Commit** - Commit changes atomically (part of step 2).
    5. **Version Cleanup** - Remove unreferenced old files.

    Steps 1-4 are handled together by the compaction executor, while
    step 5 (cleanup) runs separately afterward.

    Args:
        config: Configuration dictionary (from config/default.yaml).
    """

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config

        compact_cfg = config.get("compaction", {})
        self.planner = CompactionPlanner(
            target_rows_per_fragment=compact_cfg.get(
                "target_rows_per_fragment", 1024 * 1024
            ),
            materialize_deletions=compact_cfg.get("materialize_deletions", True),
            materialize_deletions_threshold=compact_cfg.get(
                "materialize_deletions_threshold", 0.1
            ),
            num_threads=compact_cfg.get("num_threads"),
            batch_size=compact_cfg.get("batch_size"),
        )

        self.executor = CompactionExecutor(
            target_rows_per_fragment=compact_cfg.get(
                "target_rows_per_fragment", 1024 * 1024
            ),
            materialize_deletions=compact_cfg.get("materialize_deletions", True),
            materialize_deletions_threshold=compact_cfg.get(
                "materialize_deletions_threshold", 0.1
            ),
            num_threads=compact_cfg.get("num_threads"),
            batch_size=compact_cfg.get("batch_size"),
        )

        idx_cfg = config.get("index_optimization", {})
        self.index_optimizer = IndexOptimizer(
            num_indices_to_merge=idx_cfg.get("num_indices_to_merge"),
            index_names=idx_cfg.get("index_names"),
        )

        cleanup_cfg = config.get("cleanup", {})
        older_than_str = cleanup_cfg.get("older_than", "7d")
        older_than_seconds = _parse_duration_to_seconds(older_than_str)
        self.cleaner = VersionCleaner(
            older_than=timedelta(seconds=older_than_seconds),
            delete_unverified=cleanup_cfg.get("delete_unverified", False),
            error_if_tagged_old_versions=cleanup_cfg.get(
                "error_if_tagged_old_versions", True
            ),
        )

    def run(
        self,
        dataset_uri: str,
        skip_compaction: bool = False,
        skip_index_optimization: bool = False,
        skip_cleanup: bool = False,
    ) -> PipelineResult:
        """Execute the full optimization pipeline.

        Args:
            dataset_uri: URI of the Lance dataset to optimize.
            skip_compaction: Skip compaction steps (planning + rewriting + commit).
            skip_index_optimization: Skip index optimization.
            skip_cleanup: Skip old version cleanup.

        Returns:
            Aggregated results from all executed steps.
        """
        result = PipelineResult()

        logger.info("Opening dataset: %s", dataset_uri)
        dataset = lance.dataset(dataset_uri)
        logger.info(
            "Dataset v%d: %d fragments, %d rows",
            dataset.version,
            len(dataset.get_fragments()),
            dataset.count_rows(),
        )

        # Step 1-2-4: Compaction (plan + execute + commit)
        if skip_compaction:
            logger.info("Skipping compaction (--skip-compaction)")
            result.skipped_steps.append("compaction")
        else:
            logger.info("=== Step 1-2: Compaction Planning & Fragment Rewriting ===")
            analysis = self.planner.analyze(dataset)
            logger.info(
                "Analysis: %d fragments, %d small, %d with high deletions",
                analysis["num_fragments"],
                analysis["small_fragments"],
                analysis["high_deletion_fragments"],
            )

            compaction_result = self.executor.run(dataset)
            result.compaction = compaction_result

            # Re-open dataset to see the new version
            dataset = lance.dataset(dataset_uri)
            logger.info("Dataset now at v%d", dataset.version)

        # Step 3: Index Optimization
        if skip_index_optimization:
            logger.info("Skipping index optimization (--skip-index-optimization)")
            result.skipped_steps.append("index_optimization")
        else:
            logger.info("=== Step 3: Index Optimization ===")
            idx_result = self.index_optimizer.optimize(dataset)
            result.index_optimization = idx_result

            # Re-open dataset if version changed
            dataset = lance.dataset(dataset_uri)

        # Step 5: Version Cleanup
        if skip_cleanup:
            logger.info("Skipping cleanup (--skip-cleanup)")
            result.skipped_steps.append("cleanup")
        else:
            logger.info("=== Step 5: Old Version Cleanup ===")
            cleanup_result = self.cleaner.cleanup(dataset)
            result.cleanup = cleanup_result

        logger.info("=== Optimization pipeline complete ===")
        return result


def _parse_duration_to_seconds(duration_str: str) -> int:
    """Parse a duration string like '7d' or '24h' into seconds."""
    from src.utils.config import parse_duration

    return parse_duration(duration_str)
