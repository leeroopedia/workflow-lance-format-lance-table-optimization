"""Compaction planning module.

Analyzes dataset fragment metadata to identify candidates for compaction and
produces independent rewrite tasks.
"""

from src.planning.planner import CompactionPlanner

__all__ = ["CompactionPlanner"]
