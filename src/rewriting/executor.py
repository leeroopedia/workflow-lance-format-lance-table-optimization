"""Fragment rewriting: execute compaction tasks.

This module handles the I/O-intensive step of reading source fragments,
materializing deletions, and writing consolidated output fragments. It
supports both local single-machine execution and distributed task execution.

Corresponds to Step 2 (Fragment Rewriting) and Step 4 (Compaction Commit)
of the Table Optimization workflow.
"""

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import lance

logger = logging.getLogger(__name__)


@dataclass
class CompactionResult:
    """Results from a compaction execution."""

    fragments_removed: int
    fragments_added: int
    files_removed: int
    files_added: int


class CompactionExecutor:
    """Executes compaction: rewrites fragments and commits changes.

    This class provides two execution modes:

    1. **Simple mode** (``run``): Calls ``dataset.optimize.compact_files()``
       which internally plans, executes, and commits in one step.

    2. **Distributed mode** (``plan_and_execute`` + ``commit``): Uses the
       lower-level ``Compaction`` API for plan/execute/commit separation,
       allowing tasks to be distributed across machines.

    Args:
        target_rows_per_fragment: Target row count per fragment.
        materialize_deletions: Whether to remove soft-deleted rows.
        materialize_deletions_threshold: Minimum deletion ratio to trigger.
        num_threads: Parallel compaction threads. None = auto-detect.
        batch_size: Batch size for scanning. None = default.
    """

    def __init__(
        self,
        target_rows_per_fragment: int = 1024 * 1024,
        materialize_deletions: bool = True,
        materialize_deletions_threshold: float = 0.1,
        num_threads: Optional[int] = None,
        batch_size: Optional[int] = None,
    ) -> None:
        self.target_rows_per_fragment = target_rows_per_fragment
        self.materialize_deletions = materialize_deletions
        self.materialize_deletions_threshold = materialize_deletions_threshold
        self.num_threads = num_threads
        self.batch_size = batch_size

    def run(self, dataset: lance.LanceDataset) -> CompactionResult:
        """Run compaction end-to-end using the high-level API.

        This is the simplest way to compact a dataset. It plans, executes
        all tasks, and commits atomically.

        Args:
            dataset: An open Lance dataset.

        Returns:
            Compaction metrics showing fragments and files affected.
        """
        logger.info(
            "Starting compaction on dataset v%d (%d fragments)",
            dataset.version,
            len(dataset.get_fragments()),
        )

        metrics = dataset.optimize.compact_files(
            target_rows_per_fragment=self.target_rows_per_fragment,
            materialize_deletions=self.materialize_deletions,
            materialize_deletions_threshold=self.materialize_deletions_threshold,
            num_threads=self.num_threads,
            batch_size=self.batch_size,
        )

        result = CompactionResult(
            fragments_removed=metrics.fragments_removed,
            fragments_added=metrics.fragments_added,
            files_removed=metrics.files_removed,
            files_added=metrics.files_added,
        )

        logger.info(
            "Compaction complete: removed %d fragments (%d files), "
            "added %d fragments (%d files)",
            result.fragments_removed,
            result.files_removed,
            result.fragments_added,
            result.files_added,
        )

        return result

    def plan_and_execute(
        self, dataset: lance.LanceDataset
    ) -> List[Any]:
        """Plan and execute compaction tasks without committing.

        Use this method when you want to inspect or distribute tasks before
        committing. Call ``commit()`` with the results to finalize.

        Args:
            dataset: An open Lance dataset.

        Returns:
            List of RewriteResult objects from executed tasks.
        """
        from lance.lance import Compaction

        opts: Dict[str, Any] = {
            "target_rows_per_fragment": self.target_rows_per_fragment,
            "materialize_deletions": self.materialize_deletions,
            "materialize_deletions_threshold": self.materialize_deletions_threshold,
        }
        if self.num_threads is not None:
            opts["num_threads"] = self.num_threads

        logger.info("Planning compaction tasks...")
        plan = Compaction.plan(dataset, options=opts)

        if not plan.tasks:
            logger.info("No compaction needed.")
            return []

        logger.info("Executing %d compaction tasks...", len(plan.tasks))
        results = []
        for i, task in enumerate(plan.tasks):
            logger.info("Executing task %d/%d...", i + 1, len(plan.tasks))
            result = task.execute(dataset)
            results.append(result)

        return results

    @staticmethod
    def commit(
        dataset: lance.LanceDataset, results: List[Any]
    ) -> CompactionResult:
        """Commit previously executed compaction tasks.

        Args:
            dataset: The Lance dataset to commit to.
            results: List of RewriteResult objects from ``plan_and_execute()``.

        Returns:
            Compaction metrics.
        """
        from lance.lance import Compaction

        if not results:
            logger.info("No results to commit.")
            return CompactionResult(
                fragments_removed=0, fragments_added=0,
                files_removed=0, files_added=0,
            )

        logger.info("Committing %d compaction results...", len(results))
        metrics = Compaction.commit(dataset, results)

        result = CompactionResult(
            fragments_removed=metrics.fragments_removed,
            fragments_added=metrics.fragments_added,
            files_removed=metrics.files_removed,
            files_added=metrics.files_added,
        )

        logger.info(
            "Commit complete: -%d/+%d fragments, -%d/+%d files",
            result.fragments_removed,
            result.fragments_added,
            result.files_removed,
            result.files_added,
        )

        return result
