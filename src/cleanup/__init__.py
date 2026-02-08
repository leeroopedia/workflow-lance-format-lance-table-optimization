"""Old version cleanup module.

Removes unreferenced data files from previous dataset versions to reclaim
storage.
"""

from src.cleanup.cleaner import VersionCleaner

__all__ = ["VersionCleaner"]
