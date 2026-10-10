import duckdb
import pytest

from app.catalog import describe_table, get_catalog, list_tables

TABLES = {
    "appearances", "club_games", "clubs", "competitions", "countries", "game_events",
    "game_lineups", "games", "national_teams", "player_valuations", "players", "transfers",
}


@pytest.fixture(scope="module")
def con(db_path):
    connection = duckdb.connect(str(db_path), read_only=True)
    yield connection
    connection.close()


def real_columns(con) -> dict[tuple[str, str], str]:
    rows = con.execute(
        "select table_name, column_name, data_type from information_schema.columns "
        "where table_schema = 'main' and table_name != 'version'"
    ).fetchall()
    return {(table, column): data_type for table, column, data_type in rows}


def catalog_columns() -> dict[tuple[str, str], dict]:
    return {
        (table, column): spec
        for table, table_spec in get_catalog()["tables"].items()
        for column, spec in table_spec["columns"].items()
    }


@pytest.mark.data
def test_catalog_and_database_have_the_same_columns_with_the_same_types(con):
    real = real_columns(con)
    in_catalog = {key: spec["type"] for key, spec in catalog_columns().items()}
    assert in_catalog == real


@pytest.mark.data
def test_every_example_occurs_in_its_column(con):
    missing = []
    for (table, column), spec in catalog_columns().items():
        for example in spec.get("examples", []):
            found = con.execute(
                f'select count(*) from {table} where cast("{column}" as varchar) = ?', [str(example)]
            ).fetchone()[0]
            if not found:
                missing.append(f"{table}.{column}={example}")
    assert missing == []


def test_version_is_not_in_the_catalog():
    assert "version" not in get_catalog()["tables"]


def test_list_tables_has_the_12_tables_and_no_version():
    tables = list_tables()
    assert {t["name"] for t in tables} == TABLES
    assert len(tables) == 12
    assert all(t["summary"] for t in tables)


def test_describe_table_clubs_returns_all_17_columns():
    result = describe_table("clubs")
    assert result["table"] == "clubs"
    assert len(result["columns"]) == 17
    assert {"name", "type", "description"} <= set(result["columns"][0])


def test_describe_unknown_table_returns_an_error_listing_the_known_tables():
    result = describe_table("nope")
    assert "nope" in result["error"]
    assert set(result["tables"]) == TABLES


def test_every_column_has_a_description():
    empty = [key for key, spec in catalog_columns().items() if not spec["description"].strip()]
    assert empty == []


def test_name_columns_are_marked():
    columns = catalog_columns()
    for key in [("players", "name"), ("clubs", "name"), ("competitions", "name")]:
        assert columns[key].get("is_name") is True
