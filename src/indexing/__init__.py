"""Index optimization module.

Remaps indices to the new fragment layout after compaction and merges
unindexed data into existing indices.
"""

from src.indexing.optimizer import IndexOptimizer

__all__ = ["IndexOptimizer"]
