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
