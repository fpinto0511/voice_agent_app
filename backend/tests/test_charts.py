import pytest

from app.charts import column_kind


@pytest.mark.parametrize(
    ("duckdb_type", "kind"),
    [
        ("TINYINT", "numeric"),
        ("SMALLINT", "numeric"),
        ("INTEGER", "numeric"),
        ("BIGINT", "numeric"),
        ("HUGEINT", "numeric"),
        ("UTINYINT", "numeric"),
        ("UBIGINT", "numeric"),
        ("UHUGEINT", "numeric"),
        ("FLOAT", "numeric"),
        ("DOUBLE", "numeric"),
        ("DECIMAL(18,3)", "numeric"),
        ("DECIMAL(38,0)", "numeric"),
        ("VARCHAR", "text"),
        ("ENUM('a', 'b')", "text"),
        ("DATE", "datetime"),
        ("TIMESTAMP", "datetime"),
        ("TIMESTAMP WITH TIME ZONE", "datetime"),
        ("TIMESTAMP_MS", "datetime"),
        ("TIME", "datetime"),
        ("BOOLEAN", "other"),
        ("BLOB", "other"),
        ("INTEGER[]", "other"),
        ("STRUCT(a INTEGER)", "other"),
    ],
)
def test_column_kind_maps_duckdb_type_names(duckdb_type, kind):
    assert column_kind(duckdb_type) == kind
