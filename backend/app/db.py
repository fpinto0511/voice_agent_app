from pathlib import Path

import duckdb


def open_database(path: str | Path) -> duckdb.DuckDBPyConnection:
    """Open the snapshot read-only, with file/network access off and the config locked (FR-BE-30, 32).

    Fails fast, naming DATA_PATH, if the file is missing.
    """
    if not Path(path).is_file():
        raise RuntimeError(f"DuckDB file not found at {path}; set DATA_PATH to the snapshot file")
    return duckdb.connect(
        str(path),
        read_only=True,
        config={"enable_external_access": False, "lock_configuration": True},
    )


def new_cursor(db: duckdb.DuckDBPyConnection) -> duckdb.DuckDBPyConnection:
    """One cursor per request: DuckDB's documented way to serve concurrent readers from one database."""
    return db.cursor()
