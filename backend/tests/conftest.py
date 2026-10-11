import os
from pathlib import Path

import pytest

from app.settings import get_settings


@pytest.fixture(autouse=True)
def reset_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def db_path() -> Path:
    return Path(get_settings().DATA_PATH)


def pytest_addoption(parser):
    parser.addoption("--run-live", action="store_true", help="run the tests marked `live` (they call real services)")


def pytest_collection_modifyitems(config, items):
    """Tests marked `live` call a real service, so they run only with --run-live."""
    if config.getoption("--run-live"):
        return
    skip = pytest.mark.skip(reason="live test: pass --run-live to run it")
    for item in items:
        if item.get_closest_marker("live"):
            item.add_marker(skip)


def pytest_runtest_setup(item):
    """Tests marked `data` need the DuckDB file. CI sets REQUIRE_DATA=1 so a missing file fails the build."""
    if item.get_closest_marker("data") is None:
        return
    path = Path(get_settings().DATA_PATH)
    if path.exists():
        return
    message = f"DuckDB file not found at {path} (fetch it with gcloud storage cp, see SETUP.md)"
    if os.environ.get("REQUIRE_DATA") == "1":
        pytest.fail(message, pytrace=False)
    pytest.skip(message)
