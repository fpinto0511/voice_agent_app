from app.settings import get_settings


def test_origins_drop_whitespace_and_empty_items(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", " https://a.app , ")
    get_settings.cache_clear()
    assert get_settings().ALLOWED_ORIGINS == ["https://a.app"]


def test_origins_unset_means_none(monkeypatch):
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    get_settings.cache_clear()
    assert get_settings().ALLOWED_ORIGINS == []
