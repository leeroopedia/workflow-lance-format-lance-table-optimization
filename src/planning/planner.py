"""Compaction planning: analyze fragments and produce rewrite tasks.

This module wraps Lance's compaction planning API. It inspects fragment
metadata (row counts, deletion ratios) and groups candidate fragments into
independent rewrite tasks that can be executed in parallel.

Corresponds to Step 1 of the Table Optimization workflow.
"""

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import lance

logger = logging.getLogger(__name__)


@dataclass
class CompactionPlanSummary:
    """Summary of a compaction plan for reporting."""

    num_tasks: int
    read_version: int
    total_fragments_to_rewrite: int
    options: Dict[str, Any] = field(default_factory=dict)


class CompactionPlanner:
    """Plans compaction tasks for a Lance dataset.

    The planner examines each fragment in the dataset and classifies it as
    needing compaction when:

    1. The fragment has fewer rows than ``target_rows_per_fragment`` and has
       adjacent neighbors that are also small.
    2. The fragment's deletion ratio exceeds ``materialize_deletions_threshold``.

    Planning reads only fragment metadata, not the underlying data files.

    Args:
        target_rows_per_fragment: Target row count per fragment after compaction.
        materialize_deletions: Whether to rewrite fragments to remove deleted rows.
        materialize_deletions_threshold: Minimum deletion ratio (0.0-1.0) before
            a fragment is selected for deletion materialization.
        num_threads: Number of parallel compaction threads. None = auto-detect.
        batch_size: Batch size for scanning during rewriting. None = default.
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

    def _build_options(self) -> Dict[str, Any]:
        """Build the options dictionary for Lance's compaction API."""
        opts: Dict[str, Any] = {
            "target_rows_per_fragment": self.target_rows_per_fragment,
            "materialize_deletions": self.materialize_deletions,
            "materialize_deletions_threshold": self.materialize_deletions_threshold,
        }
        if self.num_threads is not None:
            opts["num_threads"] = self.num_threads
        if self.batch_size is not None:
            opts["batch_size"] = self.batch_size
        return opts

    def analyze(self, dataset: lance.LanceDataset) -> Dict[str, Any]:
        """Analyze dataset fragments and return diagnostic information.

        This is a lightweight inspection that does not produce a compaction
        plan, but provides the fragment-level metrics used by the planner.

        Args:
            dataset: An open Lance dataset.

        Returns:
            Dictionary containing fragment metrics and compaction candidates.
        """
        fragments = dataset.get_fragments()
        total_rows = 0
        total_deletions = 0
        small_fragments = 0
        high_deletion_fragments = 0

        for frag in fragments:
            physical_rows = frag.count_rows()
            deletion_count = frag.count_deletions()
            total_rows += physical_rows
            total_deletions += deletion_count

            active_rows = physical_rows - deletion_count
            if active_rows < self.target_rows_per_fragment:
                small_fragments += 1

            if physical_rows > 0:
                deletion_ratio = deletion_count / physical_rows
                if deletion_ratio >= self.materialize_deletions_threshold:
                    high_deletion_fragments += 1

        return {
            "num_fragments": len(fragments),
            "total_rows": total_rows,
            "total_deletions": total_deletions,
            "small_fragments": small_fragments,
            "high_deletion_fragments": high_deletion_fragments,
            "dataset_version": dataset.version,
        }

    def plan(self, dataset: lance.LanceDataset) -> CompactionPlanSummary:
        """Generate a compaction plan for the dataset.

        Uses Lance's built-in ``Compaction.plan()`` to produce a set of
        independent rewrite tasks. The plan can be inspected before executing.

        Args:
            dataset: An open Lance dataset.

        Returns:
            A summary of the generated compaction plan.
        """
        from lance.lance import Compaction

        opts = self._build_options()
        logger.info(
            "Planning compaction for dataset v%d with %d fragments",
            dataset.version,
            len(dataset.get_fragments()),
        )

        plan = Compaction.plan(dataset, options=opts)

        total_frags = sum(len(task.fragments) for task in plan.tasks)
        summary = CompactionPlanSummary(
            num_tasks=len(plan.tasks),
            read_version=plan.read_version,
            total_fragments_to_rewrite=total_frags,
            options=opts,
        )

        logger.info(
            "Compaction plan: %d tasks covering %d fragments (read version %d)",
            summary.num_tasks,
            summary.total_fragments_to_rewrite,
            summary.read_version,
        )

        return summary
