"""Tests for the Lance Table Optimization pipeline.

These tests create small in-memory Lance datasets to verify each
optimization step.
"""

import shutil
import tempfile
from pathlib import Path

import lance
import pyarrow as pa
import pytest

from src.cleanup.cleaner import VersionCleaner
from src.planning.planner import CompactionPlanner
from src.rewriting.executor import CompactionExecutor
from src.utils.config import load_config, parse_duration


@pytest.fixture
def sample_dataset(tmp_path):
    """Create a fragmented Lance dataset for testing."""
    uri = str(tmp_path / "test.lance")
    schema = pa.schema([
        pa.field("id", pa.int64()),
        pa.field("value", pa.float64()),
        pa.field("label", pa.string()),
    ])

    # Write many small fragments to create a fragmented dataset
    for i in range(10):
        batch = pa.record_batch(
            {
                "id": list(range(i * 100, (i + 1) * 100)),
                "value": [float(x) * 0.1 for x in range(100)],
                "label": [f"item_{x}" for x in range(i * 100, (i + 1) * 100)],
            },
            schema=schema,
        )
        if i == 0:
            lance.write_dataset(
                pa.table(batch.to_pydict(), schema=schema),
                uri,
                max_rows_per_file=100,
            )
        else:
            lance.write_dataset(
                pa.table(batch.to_pydict(), schema=schema),
                uri,
                mode="append",
                max_rows_per_file=100,
            )

    return uri


class TestCompactionPlanner:
    def test_analyze_reports_fragment_count(self, sample_dataset):
        dataset = lance.dataset(sample_dataset)
        planner = CompactionPlanner(target_rows_per_fragment=500)
        analysis = planner.analyze(dataset)

        assert analysis["num_fragments"] >= 1
        assert analysis["total_rows"] == 1000
        assert analysis["dataset_version"] == dataset.version

    def test_analyze_detects_small_fragments(self, sample_dataset):
        dataset = lance.dataset(sample_dataset)
        planner = CompactionPlanner(target_rows_per_fragment=500)
        analysis = planner.analyze(dataset)

        # With 100 rows per fragment and target of 500, all are small
        assert analysis["small_fragments"] > 0


class TestCompactionExecutor:
    def test_compact_reduces_fragments(self, sample_dataset):
        dataset = lance.dataset(sample_dataset)
        initial_fragments = len(dataset.get_fragments())

        executor = CompactionExecutor(
            target_rows_per_fragment=1000,
            num_threads=1,
        )
        result = executor.run(dataset)

        # Re-open to verify
        dataset = lance.dataset(sample_dataset)
        final_fragments = len(dataset.get_fragments())

        assert result.fragments_removed > 0
        assert final_fragments < initial_fragments

    def test_compact_preserves_row_count(self, sample_dataset):
        dataset = lance.dataset(sample_dataset)
        initial_rows = dataset.count_rows()

        executor = CompactionExecutor(
            target_rows_per_fragment=1000,
            num_threads=1,
        )
        executor.run(dataset)

        dataset = lance.dataset(sample_dataset)
        assert dataset.count_rows() == initial_rows


class TestParseConfig:
    def test_load_default_config(self):
        config = load_config()
        assert "compaction" in config
        assert "cleanup" in config
        assert config["compaction"]["target_rows_per_fragment"] == 1048576

    def test_parse_duration_days(self):
        assert parse_duration("7d") == 7 * 86400

    def test_parse_duration_hours(self):
        assert parse_duration("24h") == 24 * 3600

    def test_parse_duration_minutes(self):
        assert parse_duration("30m") == 30 * 60

    def test_parse_duration_seconds(self):
        assert parse_duration("3600s") == 3600

    def test_parse_duration_invalid(self):
        with pytest.raises(ValueError):
            parse_duration("")
