"""Check a proposed chart_spec against the executed result (FR-BE-17).

The LLM only proposes a spec. Here the server checks it against the real
columns and rows, and replaces a bad one with {"type": "table"}.
"""

NUMERIC_TYPES = {
    "TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT",
    "UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT", "UHUGEINT",
    "FLOAT", "DOUBLE",
}  # fmt: skip
TEXT_TYPES = {"VARCHAR"}


def column_kind(duckdb_type: str) -> str:
    """Map a DuckDB type name (QueryResult.column_types) to numeric, text, datetime or other.

    DECIMAL(p,s) and ENUM(...) carry parameters, so only the part before "(" is compared.
    BOOLEAN, BLOB, lists and structs are "other": they cannot be an axis or a value.
    """
    base = duckdb_type.split("(")[0].strip().upper()
    if base in NUMERIC_TYPES or base == "DECIMAL":
        return "numeric"
    if base in TEXT_TYPES or base == "ENUM":
        return "text"
    if base == "DATE" or base == "TIME" or base.startswith("TIMESTAMP"):
        return "datetime"
    return "other"


CHART_TYPES = ("value", "bar", "line", "table")  # also the enum the final_answer tool declares to the model
MAX_TITLE = 80
BAR_X = (2, 25)  # distinct x values
LINE_ROWS = (3, 600)
LINE_ROWS_NO_SERIES = 200
MAX_Y = 3
TABLE = {"type": "table"}


def validate_chart_spec(
    spec: dict,
    columns: list[str],
    column_types: list[str],
    rows: list[tuple],
    max_series: int = 12,
) -> tuple[dict, list[tuple], str | None]:
    """Return (spec, rows, reason). A spec that breaks a rule becomes {"type": "table"}.

    reason is None when the spec is kept, otherwise a short sentence for the log.
    Rows come back unchanged, except line charts, which are sorted by x then series.
    """
    reason = _check(spec, columns, column_types, rows, max_series)
    if reason:
        return dict(TABLE), rows, reason
    if spec["type"] == "line":
        rows = _sorted_for_line(spec, columns, rows)
    if spec["type"] == "table":  # drop stray x/y/series: the frontend trusts what is left
        return {k: spec[k] for k in ("type", "title") if k in spec}, rows, None
    return spec, rows, None


def _check(spec, columns, column_types, rows, max_series) -> str | None:
    """The first broken rule as a sentence, or None."""
    if not isinstance(spec, dict) or spec.get("type") not in CHART_TYPES:
        return "unknown chart type"
    title = spec.get("title", "")
    if not isinstance(title, str):
        return "title must be a string"
    if len(title) > MAX_TITLE:
        return f"title longer than {MAX_TITLE} characters"
    chart = spec["type"]
    series = spec.get("series")
    if chart == "table":
        return "series only on bar and line" if series is not None else None
    if not rows:
        return "empty result"
    if len(set(columns)) != len(columns):
        return (
            "duplicate column names in the result"  # lookups by name would be ambiguous
        )

    # the spec comes from an LLM: check the shapes before using the values as column names
    x = spec.get("x")
    y = spec.get("y", [])
    for key, name in (("x", x), ("series", series)):
        if name is not None and not isinstance(name, str):
            return f"{key} must be a column name"
    if not isinstance(y, list) or not all(isinstance(c, str) for c in y):
        return "y must be a list of column names"
    if len(set(y)) != len(y):
        return "y has duplicate columns"

    kinds = dict(zip(columns, map(column_kind, column_types), strict=True))
    for name in [*y, *(n for n in (x, series) if n is not None)]:
        if name not in kinds:
            return f"unknown column {name!r}"

    y_ok = all(kinds[c] == "numeric" for c in y)
    if chart == "value":
        if series is not None:
            return "series only on bar and line"
        if x is not None:
            return "value has no x"
        if len(rows) != 1:
            return "value needs exactly 1 row"
        if len(y) != 1:
            return "value needs exactly one y"
        return None if y_ok else "value y must be numeric"

    if not 1 <= len(y) <= MAX_Y or not y_ok:
        return f"{chart} needs 1 to {MAX_Y} numeric y columns"
    if x is None:
        return f"{chart} needs x"
    x_values = [row[columns.index(x)] for row in rows]
    if chart == "bar":
        if kinds[x] != "text":
            return "bar x must be a text column"
        if not BAR_X[0] <= len(set(x_values)) <= BAR_X[1]:
            return f"bar needs {BAR_X[0]} to {BAR_X[1]} distinct x values"
    else:
        if kinds[x] not in ("datetime", "numeric"):
            return "line x must be a date/time or numeric column"
        if not LINE_ROWS[0] <= len(rows) <= LINE_ROWS[1]:
            return f"line needs {LINE_ROWS[0]} to {LINE_ROWS[1]} rows"
        if not series and len(rows) > LINE_ROWS_NO_SERIES:
            return f"line allows {LINE_ROWS_NO_SERIES} rows without series"
        # sorting by x (and series) needs values that can be compared
        if None in x_values:
            return "line has null x values"
        if len({type(v) for v in x_values}) > 1:
            return "line has mixed types in x"

    if series:
        if kinds[series] != "text":
            return "series must be a text column"
        series_values = [row[columns.index(series)] for row in rows]
        if chart == "line" and None in series_values:
            return "line has null series values"
        lines = len(set(series_values)) * len(y)
        if lines > max_series:
            return f"too many lines ({lines}, max {max_series})"
        keys = list(zip(x_values, series_values, strict=True))
    else:
        keys = x_values
    if chart == "line" and len(set(keys)) != len(keys):
        return (
            "line (x, series) pairs must be unique"
            if series
            else "line x values must be unique"
        )
    return None


def _sorted_for_line(spec: dict, columns: list[str], rows: list[tuple]) -> list[tuple]:
    positions = [columns.index(spec["x"])]
    if spec.get("series"):
        positions.append(columns.index(spec["series"]))
    return sorted(rows, key=lambda row: tuple(row[i] for i in positions))
