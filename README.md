# Lance Table Optimization

> Compact fragmented Lance datasets, optimize indices, and reclaim storage from old versions.

## Overview

### What is this?

A pipeline for optimizing [Lance](https://github.com/lancedb/lance) dataset storage. As Lance datasets grow through repeated writes, updates, and deletes, they accumulate many small data fragments and soft-deleted rows. This workflow consolidates those fragments, removes deleted rows, updates indices, and cleans up old files to keep datasets fast and storage-efficient.

### Why use this?

Without periodic optimization, Lance datasets degrade over time:
- **Fragmentation**: Frequent appends create many small files, increasing metadata overhead and reducing scan throughput.
- **Deletion bloat**: Deleted rows occupy space until physically removed, wasting I/O during reads.
- **Stale indices**: Newly written data isn't covered by existing indices, degrading search quality.
- **Version accumulation**: Every write creates a new version; old versions consume storage indefinitely.

This pipeline addresses all four issues in a single, configurable workflow.

### When to use this?

Run this workflow when:
- A dataset has accumulated many small fragments from frequent append operations
- Deletion ratios are high (>10% of rows deleted), causing wasted I/O during scans
- Index performance has degraded due to unindexed data from recent writes
- Storage costs need to be reduced by cleaning up old versions

**Example use cases:**
- Nightly maintenance job for a continuously-ingested ML feature store
- Post-bulk-delete cleanup after removing PII or expired records
- Pre-training optimization to ensure fast data loading
- Storage cost reduction for datasets with long write histories

---

## Quick Start

### Prerequisites
- Python 3.10+
- A Lance dataset on local disk, S3, GCS, or Azure Blob Storage

### Installation

```bash
git clone https://github.com/leeroopedia/workflow-lance-format-lance-table-optimization.git
cd workflow-lance-format-lance-table-optimization
pip install -r requirements.txt
```

### Basic Usage

```bash
# Run the full optimization pipeline on a dataset
python scripts/optimize.py /path/to/my_dataset.lance

# Analyze a dataset without modifying it
python scripts/analyze.py /path/to/my_dataset.lance

# Run only cleanup (no compaction)
python scripts/cleanup.py /path/to/my_dataset.lance --older-than 30d
```

---

## Project Structure

```
workflow-lance-format-lance-table-optimization/
├── README.md
├── requirements.txt
├── config/
│   └── default.yaml            # Default optimization parameters
├── src/
│   ├── __init__.py
│   ├── pipeline.py             # End-to-end pipeline orchestrator
│   ├── planning/
│   │   ├── __init__.py
│   │   └── planner.py          # Step 1: Compaction planning
│   ├── rewriting/
│   │   ├── __init__.py
│   │   └── executor.py         # Step 2+4: Fragment rewriting & commit
│   ├── indexing/
│   │   ├── __init__.py
│   │   └── optimizer.py        # Step 3: Index optimization
│   ├── cleanup/
│   │   ├── __init__.py
│   │   └── cleaner.py          # Step 5: Old version cleanup
│   └── utils/
│       ├── __init__.py
│       ├── config.py           # Configuration loading
│       └── logging.py          # Logging setup
├── scripts/
│   ├── optimize.py             # Full pipeline entry point
│   ├── analyze.py              # Read-only dataset analysis
│   └── cleanup.py              # Standalone cleanup
└── tests/
    ├── __init__.py
    └── test_pipeline.py        # Pipeline tests
```

**Why this structure?** The workflow has five distinct steps (planning, rewriting, index optimization, commit, cleanup) that map to separate responsibilities. Each step is isolated in its own module so it can be used independently or composed into the full pipeline. The `scripts/` directory provides entry points for common operations without requiring knowledge of the internal modules.

---

## Configuration

All parameters have sensible defaults. Override them via `config/default.yaml` or CLI flags.

### Key Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `compaction.target_rows_per_fragment` | Target row count per fragment after compaction | `1048576` (1M) |
| `compaction.materialize_deletions` | Physically remove soft-deleted rows | `true` |
| `compaction.materialize_deletions_threshold` | Minimum deletion ratio to trigger rewrite | `0.1` (10%) |
| `compaction.num_threads` | Parallel compaction threads | `null` (auto) |
| `index_optimization.num_indices_to_merge` | Delta indices to merge per pass | `null` (all) |
| `cleanup.older_than` | Retention period for old versions | `"7d"` |
| `cleanup.delete_unverified` | Delete files from incomplete transactions | `false` |

### Custom Configuration

```bash
# Use a custom config file
python scripts/optimize.py /data/features.lance --config my_config.yaml

# Override specific parameters via CLI
python scripts/optimize.py /data/features.lance \
    --target-rows 500000 \
    --deletion-threshold 0.05 \
    --older-than 30d
```

---

## Detailed Usage

### Step-by-Step Guide

The pipeline executes five steps in order:

1. **Compaction Planning** - Scans fragment metadata to identify candidates: fragments below the target row count, and fragments with deletion ratios above the threshold. Produces independent rewrite tasks.

2. **Fragment Rewriting** - Reads source fragments, skips deleted rows, and writes consolidated output fragments. Each task merges a group of small fragments into fewer, larger ones.

3. **Index Optimization** - Remaps index entries from old fragment IDs to new ones, and merges unindexed rows into existing indices.

4. **Compaction Commit** - Commits all changes as a single atomic transaction, creating a new dataset version.

5. **Old Version Cleanup** - Removes data files from versions beyond the retention window, reclaiming storage.

### Selective Execution

```bash
# Skip compaction, only optimize indices and clean up
python scripts/optimize.py /data/features.lance --skip-compaction

# Skip cleanup (useful when retention policy is managed externally)
python scripts/optimize.py /data/features.lance --skip-cleanup

# Skip index optimization
python scripts/optimize.py /data/features.lance --skip-index-optimization
```

### Analysis (Read-Only)

```bash
# Check if a dataset needs optimization
python scripts/analyze.py /data/features.lance

# Output as JSON for programmatic use
python scripts/analyze.py /data/features.lance --json
```

### Programmatic Usage

```python
import lance
from src.pipeline import OptimizationPipeline
from src.utils.config import load_config

config = load_config("config/default.yaml")
pipeline = OptimizationPipeline(config)

result = pipeline.run("/data/features.lance")
print(f"Removed {result.compaction.fragments_removed} fragments")
print(f"Reclaimed {result.cleanup.bytes_removed / 1e6:.1f} MB")
```

### Distributed Compaction

For large datasets, compaction tasks can be distributed across machines:

```python
import lance
from src.rewriting.executor import CompactionExecutor

dataset = lance.dataset("/data/large_table.lance")
executor = CompactionExecutor(target_rows_per_fragment=1_000_000)

# Step 1: Plan and execute tasks (distributable)
results = executor.plan_and_execute(dataset)

# Step 2: Commit all results atomically
metrics = CompactionExecutor.commit(dataset, results)
```

---

## Development

### Running Tests

```bash
pip install pytest
pytest tests/ -v
```

---

## References

- [Lance Format Repository](https://github.com/lancedb/lance) - Source implementation
- [Lance Read & Write Guide](https://lancedb.github.io/lance/guide/read_and_write/) - Table maintenance documentation
- [Lance Performance Guide](https://lancedb.github.io/lance/guide/performance/) - Performance optimization guidance
- [Compaction API (Rust)](https://github.com/lancedb/lance/blob/main/rust/lance/src/dataset/optimize.rs) - Rust implementation of compaction planning and execution

---

## License

Apache-2.0
