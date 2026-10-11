import duckdb
import pytest
from fastapi.testclient import TestClient

from app.db import new_cursor, open_database
from app.main import create_app

ROW_COUNTS = {
    "appearances": 1_894_350,
    "club_games": 177_916,
    "clubs": 796,
    "competitions": 65,
    "countries": 124,
    "game_events": 1_274_469,
    "game_lineups": 3_179_016,
    "games": 88_958,
    "national_teams": 124,
    "player_valuations": 656_301,
    "players": 50_149,
    "transfers": 175_165,
}


@pytest.fixture(scope="module")
def db(db_path):
    database = open_database(db_path)
    yield database
    database.close()


@pytest.mark.data
@pytest.mark.parametrize("table,expected", ROW_COUNTS.items())
def test_table_has_the_snapshot_row_count(db, table, expected):
    count = new_cursor(db).execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    assert count == expected


@pytest.mark.data
def test_writing_through_the_database_fails(db):
    with pytest.raises(duckdb.Error, match="read-only"):
        new_cursor(db).execute("INSERT INTO clubs SELECT * FROM clubs LIMIT 1")


@pytest.mark.data
def test_cursors_are_independent(db):
    first, second = new_cursor(db), new_cursor(db)
    first.execute("CREATE TEMP VIEW only_here AS SELECT 1 AS x")
    assert first.execute("SELECT x FROM only_here").fetchone() == (1,)
    with pytest.raises(duckdb.CatalogException):
        second.execute("SELECT x FROM only_here")


@pytest.mark.data
def test_external_access_is_off_and_the_configuration_is_locked(db):
    cursor = new_cursor(db)
    assert cursor.execute("SELECT current_setting('enable_external_access')").fetchone() == (False,)
    with pytest.raises(duckdb.Error, match="Cannot change configuration"):
        cursor.execute("SET enable_external_access=true")
    with pytest.raises(duckdb.PermissionException):
        cursor.execute("SELECT * FROM read_csv('/etc/passwd')")


def test_installed_duckdb_is_1_5_or_newer():
    major, minor = (int(part) for part in duckdb.__version__.split(".")[:2])
    assert (major, minor) >= (1, 5)


def test_startup_fails_naming_data_path_when_the_file_is_missing(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_PATH", str(tmp_path / "missing.duckdb"))
    with pytest.raises(RuntimeError, match="DATA_PATH"), TestClient(create_app()):
        pass


def test_health_does_not_touch_the_database(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_PATH", str(tmp_path / "missing.duckdb"))
    # No `with`: startup is bypassed, so a 200 proves /health never queries.
    assert TestClient(create_app()).get("/health").status_code == 200


@pytest.mark.data
def test_startup_opens_the_database_and_shutdown_closes_it(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")  # startup builds the provider; no call is made
    app = create_app()
    with TestClient(app):
        db = app.state.db
        assert isinstance(db, duckdb.DuckDBPyConnection)
        assert new_cursor(db).execute("SELECT 1").fetchone() == (1,)
    with pytest.raises(duckdb.Error):
        db.execute("SELECT 1")


@pytest.mark.data
def test_health_works_even_if_every_database_call_would_raise(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    class Exploding:
        def __getattr__(self, name):
            raise AssertionError(f"/health touched the database: {name}")

    app = create_app()
    with TestClient(app) as client:
        real = app.state.db
        app.state.db = Exploding()
        assert client.get("/health").status_code == 200
        app.state.db = real  # so shutdown closes the real connection
