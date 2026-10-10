from app.settings import get_settings


def test_origins_drop_whitespace_and_empty_items(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", " https://a.app , ")
    get_settings.cache_clear()
    assert get_settings().ALLOWED_ORIGINS == ["https://a.app"]


def test_origins_unset_means_none(monkeypatch):
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    get_settings.cache_clear()
    assert get_settings().ALLOWED_ORIGINS == []


def test_data_path_default_resolves_from_backend(monkeypatch):
    monkeypatch.delenv("DATA_PATH", raising=False)
    assert get_settings().DATA_PATH == "data/transfermarkt-datasets.duckdb"


def test_data_path_can_be_overridden(monkeypatch):
    monkeypatch.setenv("DATA_PATH", "/tmp/other.duckdb")
    assert get_settings().DATA_PATH == "/tmp/other.duckdb"
