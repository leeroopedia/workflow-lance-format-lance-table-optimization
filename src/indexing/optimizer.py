"""Index optimization after compaction.

After compaction changes the fragment layout, indices must be updated to
reference the new fragment IDs. This module handles index remapping and
merging of unindexed data into existing indices.

Corresponds to Step 3 of the Table Optimization workflow.
"""

import logging
from dataclasses import dataclass
from typing import List, Optional

import lance

logger = logging.getLogger(__name__)


@dataclass
class IndexOptimizationResult:
    """Results from index optimization."""

    indices_optimized: int
    dataset_version_before: int
    dataset_version_after: int


class IndexOptimizer:
    """Optimizes dataset indices after compaction.

    After fragments are rewritten, any indices that referenced the old
    fragments need to be remapped to the new fragment layout. Additionally,
    rows added since the last index build are merged into the index.

    Args:
        num_indices_to_merge: Number of delta indices to merge per pass.
            None means merge all available.
        index_names: Restrict optimization to specific index names.
            None means optimize all indices.
    """

    def __init__(
        self,
        num_indices_to_merge: Optional[int] = None,
        index_names: Optional[List[str]] = None,
    ) -> None:
        self.num_indices_to_merge = num_indices_to_merge
        self.index_names = index_names

    def optimize(self, dataset: lance.LanceDataset) -> IndexOptimizationResult:
        """Optimize all indices on the dataset.

        This remaps index entries from old fragment IDs to new fragment IDs
        and incorporates any unindexed rows.

        Args:
            dataset: An open Lance dataset (should be post-compaction).

        Returns:
            Summary of optimization results.
        """
        indices = dataset.list_indices()
        if not indices:
            logger.info("No indices found; skipping index optimization.")
            return IndexOptimizationResult(
                indices_optimized=0,
                dataset_version_before=dataset.version,
                dataset_version_after=dataset.version,
            )

        version_before = dataset.version
        target_indices = indices
        if self.index_names is not None:
            target_indices = [
                idx for idx in indices if idx["name"] in self.index_names
            ]

        logger.info(
            "Optimizing %d indices on dataset v%d",
            len(target_indices),
            version_before,
        )

        dataset.optimize.optimize_indices(
            num_indices_to_merge=self.num_indices_to_merge,
        )

        # Re-open to get the new version
        updated = lance.dataset(dataset.uri, version=None)
        version_after = updated.version

        result = IndexOptimizationResult(
            indices_optimized=len(target_indices),
            dataset_version_before=version_before,
            dataset_version_after=version_after,
        )

        logger.info(
            "Index optimization complete: %d indices optimized (v%d -> v%d)",
            result.indices_optimized,
            result.dataset_version_before,
            result.dataset_version_after,
        )

        return result
