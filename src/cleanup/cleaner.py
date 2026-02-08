"""Old version cleanup: remove unreferenced data files.

After compaction creates new fragments, the old fragments become unreferenced
once their versions expire. This module removes those files to reclaim
storage.

Corresponds to Step 5 of the Table Optimization workflow.
"""

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Optional

import lance

logger = logging.getLogger(__name__)


@dataclass
class CleanupResult:
    """Results from version cleanup."""

    bytes_removed: int
    old_versions_removed: int


class VersionCleaner:
    """Cleans up old dataset versions and unreferenced files.

    After compaction, old fragments are no longer referenced by the latest
    version but remain on disk until explicitly cleaned up. This class
    provides a safe cleanup mechanism that respects a configurable
    retention period to avoid removing files still in use by active readers.

    Args:
        older_than: Remove versions older than this timedelta.
            Defaults to 7 days.
        delete_unverified: If True, delete files from incomplete transactions
            even if they appear recent. Only safe when no concurrent writes
            are happening.
        error_if_tagged_old_versions: If True, raise an error when tagged
            versions fall within the cleanup window.
    """

    def __init__(
        self,
        older_than: Optional[timedelta] = None,
        delete_unverified: bool = False,
        error_if_tagged_old_versions: bool = True,
    ) -> None:
        self.older_than = older_than or timedelta(days=7)
        self.delete_unverified = delete_unverified
        self.error_if_tagged_old_versions = error_if_tagged_old_versions

    def cleanup(self, dataset: lance.LanceDataset) -> CleanupResult:
        """Remove old versions and unreferenced files from the dataset.

        This removes:
        - Old manifest files beyond the retention window
        - Data files not referenced by any retained version
        - Deletion vector files no longer needed
        - Index files from removed versions

        Args:
            dataset: An open Lance dataset.

        Returns:
            Statistics on bytes and versions removed.
        """
        logger.info(
            "Starting cleanup on dataset v%d (retention: %s, "
            "delete_unverified: %s)",
            dataset.version,
            self.older_than,
            self.delete_unverified,
        )

        stats = dataset.cleanup_old_versions(
            older_than=self.older_than,
            delete_unverified=self.delete_unverified,
            error_if_tagged_old_versions=self.error_if_tagged_old_versions,
        )

        result = CleanupResult(
            bytes_removed=stats.bytes_removed,
            old_versions_removed=stats.old_versions,
        )

        bytes_mb = result.bytes_removed / (1024 * 1024)
        logger.info(
            "Cleanup complete: removed %d old versions, reclaimed %.2f MB",
            result.old_versions_removed,
            bytes_mb,
        )

        return result
