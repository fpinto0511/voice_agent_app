from pathlib import Path

import pytest

CONFTEST = Path(__file__).with_name("conftest.py")


@pytest.fixture
def inner(pytester, monkeypatch, tmp_path):
    """A tiny project whose conftest is a copy of the real one, with a `data` test and no data file."""
    monkeypatch.setenv("DATA_PATH", str(tmp_path / "missing.duckdb"))
    pytester.makeconftest(CONFTEST.read_text())
    pytester.makepyfile("import pytest\n\n@pytest.mark.data\ndef test_needs_data():\n    pass\n")
    return pytester


def test_missing_file_skips_data_tests_with_a_message(inner, monkeypatch):
    monkeypatch.delenv("REQUIRE_DATA", raising=False)
    result = inner.runpytest("-rs")
    result.assert_outcomes(skipped=1)
    result.stdout.fnmatch_lines(["*DuckDB file not found at *missing.duckdb*"])


def test_missing_file_fails_data_tests_when_required(inner, monkeypatch):
    monkeypatch.setenv("REQUIRE_DATA", "1")
    result = inner.runpytest()
    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*DuckDB file not found at *missing.duckdb*"])


def test_existing_file_runs_data_tests(inner, monkeypatch, tmp_path):
    (tmp_path / "missing.duckdb").write_bytes(b"")
    monkeypatch.setenv("REQUIRE_DATA", "1")
    inner.runpytest().assert_outcomes(passed=1)
