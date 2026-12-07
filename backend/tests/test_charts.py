import datetime as dt

import pytest

from app.charts import column_kind, validate_chart_spec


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


# ---------- validate_chart_spec ----------

TABLE = {"type": "table"}


def cols(**types):
    """Column names and DuckDB types in the order given."""
    return list(types), list(types.values())


def names(n):
    return [(f"c{i}", i) for i in range(n)]


NAME_GOALS = cols(name="VARCHAR", goals="BIGINT")


def line_rows(n):
    return [(i, i * 2) for i in range(n)]


def line_series_rows(n):
    """n rows, two series (A, B) sharing each x, so (x, series) pairs are unique."""
    return [(i // 2, "AB"[i % 2], i) for i in range(n)]


def grouped_rows(n_series, n_y=1):
    """Two categories for each of n_series series."""
    return [(c, f"s{s}", *range(n_y)) for c in ("a", "b") for s in range(n_series)]


def grouped_cols(n_y):
    return cols(
        club="VARCHAR", player="VARCHAR", **{f"y{i}": "BIGINT" for i in range(n_y)}
    )


def bar(**extra):
    return {"type": "bar", "x": "name", "y": ["goals"], "title": "Goals", **extra}


def line(**extra):
    return {"type": "line", "x": "season", "y": ["goals"], "title": "Goals", **extra}


SEASON_GOALS = cols(season="INTEGER", goals="BIGINT")
SEASON_PLAYER_GOALS = cols(season="INTEGER", player="VARCHAR", goals="BIGINT")
VALUE = {"type": "value", "y": ["total"], "title": "Total goals"}

# (id, spec, (columns, types), rows)  -- every one must pass through unchanged
VALID = [
    ("value-1-row", VALUE, cols(total="BIGINT"), [(10,)]),
    ("value-decimal", VALUE, cols(total="DECIMAL(18,3)"), [(10,)]),
    ("bar-2-x", bar(), NAME_GOALS, names(2)),
    ("bar-25-x", bar(), NAME_GOALS, names(25)),
    (
        "bar-3-y",
        bar(y=["a", "b", "c"]),
        cols(name="VARCHAR", a="INTEGER", b="DOUBLE", c="HUGEINT"),
        [("x", 1, 2, 3), ("y", 1, 2, 3)],
    ),
    ("line-3-rows", line(), SEASON_GOALS, line_rows(3)),
    ("line-200-rows-no-series", line(), SEASON_GOALS, line_rows(200)),
    (
        "line-date-x",
        line(x="day"),
        cols(day="DATE", goals="BIGINT"),
        [(dt.date(2020, 1, d), d) for d in (1, 2, 3)],
    ),
    (
        "line-3-y",
        line(y=["a", "b", "c"]),
        cols(season="INTEGER", a="INTEGER", b="INTEGER", c="INTEGER"),
        [(1, 1, 1, 1), (2, 1, 1, 1), (3, 1, 1, 1)],
    ),
    (
        "line-600-rows-with-series",
        line(series="player"),
        SEASON_PLAYER_GOALS,
        line_series_rows(600),
    ),
    (
        "bar-series-12-lines",
        bar(x="club", y=["y0", "y1"], series="player"),
        grouped_cols(2),
        grouped_rows(6, 2),
    ),
    ("table", TABLE, NAME_GOALS, names(100)),
    (
        "table-with-title",
        {"type": "table", "title": "All players"},
        NAME_GOALS,
        names(100),
    ),
    ("title-80-chars", bar(title="t" * 80), NAME_GOALS, names(3)),
]


@pytest.mark.parametrize(
    ("spec", "schema", "rows"), [c[1:] for c in VALID], ids=[c[0] for c in VALID]
)
def test_valid_spec_passes_through_unchanged(spec, schema, rows):
    out_spec, out_rows, reason = validate_chart_spec(spec, *schema, rows)
    assert out_spec == spec
    assert out_rows == rows
    assert reason is None


# (id, spec, (columns, types), rows, text the reason must contain)
INVALID = [
    # value
    ("value-2-rows", VALUE, cols(total="BIGINT"), [(1,), (2,)], "exactly 1 row"),
    (
        "value-2-y",
        {**VALUE, "y": ["a", "b"]},
        cols(a="BIGINT", b="BIGINT"),
        [(1, 2)],
        "exactly one y",
    ),
    ("value-text-y", VALUE, cols(total="VARCHAR"), [("ten",)], "numeric"),
    ("value-with-x", {**VALUE, "x": "total"}, cols(total="BIGINT"), [(1,)], "no x"),
    (
        "value-with-series",
        {**VALUE, "series": "p"},
        cols(total="BIGINT", p="VARCHAR"),
        [(1, "a")],
        "only on bar and line",
    ),
    # bar
    ("bar-1-distinct-x", bar(), NAME_GOALS, [("a", 1), ("a", 2)], "2 to 25 distinct x"),
    ("bar-1-row", bar(), NAME_GOALS, names(1), "2 to 25 distinct x"),
    ("bar-26-distinct-x", bar(), NAME_GOALS, names(26), "2 to 25 distinct x"),
    (
        "bar-4-y",
        bar(y=["a", "b", "c", "d"]),
        cols(name="VARCHAR", a="INTEGER", b="INTEGER", c="INTEGER", d="INTEGER"),
        [("x", 1, 1, 1, 1), ("y", 1, 1, 1, 1)],
        "1 to 3 numeric y",
    ),
    ("bar-0-y", bar(y=[]), NAME_GOALS, names(3), "1 to 3 numeric y"),
    (
        "bar-text-y",
        bar(),
        cols(name="VARCHAR", goals="VARCHAR"),
        [("a", "x"), ("b", "y")],
        "1 to 3 numeric y",
    ),
    (
        "bar-numeric-x",
        bar(),
        cols(name="BIGINT", goals="BIGINT"),
        [(1, 1), (2, 2)],
        "x must be a text",
    ),
    # line
    ("line-2-rows", line(), SEASON_GOALS, line_rows(2), "3 to 600 rows"),
    (
        "line-201-rows-no-series",
        line(),
        SEASON_GOALS,
        line_rows(201),
        "200 rows without series",
    ),
    (
        "line-601-rows-with-series",
        line(series="player"),
        SEASON_PLAYER_GOALS,
        line_series_rows(601),
        "3 to 600 rows",
    ),
    (
        "line-repeated-x",
        line(),
        SEASON_GOALS,
        [(1, 1), (1, 2), (2, 3)],
        "x values must be unique",
    ),
    (
        "line-repeated-x-series",
        line(series="player"),
        SEASON_PLAYER_GOALS,
        [(1, "A", 1), (1, "A", 2), (2, "A", 3)],
        "(x, series) pairs must be unique",
    ),
    (
        "line-text-x",
        line(x="name"),
        cols(name="VARCHAR", goals="BIGINT"),
        [("a", 1), ("b", 2), ("c", 3)],
        "date/time or numeric",
    ),
    (
        "line-4-y",
        line(y=["a", "b", "c", "d"]),
        cols(season="INTEGER", a="INTEGER", b="INTEGER", c="INTEGER", d="INTEGER"),
        [(i, 1, 1, 1, 1) for i in range(3)],
        "1 to 3 numeric y",
    ),
    (
        "line-text-y",
        line(),
        cols(season="INTEGER", goals="VARCHAR"),
        [(1, "a"), (2, "b"), (3, "c")],
        "1 to 3 numeric y",
    ),
    # series
    (
        "series-unknown-column",
        bar(series="nope"),
        NAME_GOALS,
        names(3),
        "unknown column",
    ),
    (
        "series-numeric-column",
        bar(series="goals"),
        NAME_GOALS,
        names(3),
        "series must be a text",
    ),
    (
        "series-on-table",
        {"type": "table", "series": "name"},
        NAME_GOALS,
        names(3),
        "only on bar and line",
    ),
    (
        "series-7x2-lines",
        bar(x="club", y=["y0", "y1"], series="player"),
        grouped_cols(2),
        grouped_rows(7, 2),
        "too many lines (14",
    ),
    # columns, type, empty, title
    ("unknown-x", bar(x="nope"), NAME_GOALS, names(3), "unknown column"),
    ("unknown-y", bar(y=["nope"]), NAME_GOALS, names(3), "unknown column"),
    (
        "unknown-type",
        {"type": "pie", "title": "t"},
        NAME_GOALS,
        names(3),
        "unknown chart type",
    ),
    ("missing-type", {"title": "t"}, NAME_GOALS, names(3), "unknown chart type"),
    ("not-a-dict", None, NAME_GOALS, names(3), "unknown chart type"),
    ("empty-result-bar", bar(), NAME_GOALS, [], "empty result"),
    ("title-81-chars", bar(title="t" * 81), NAME_GOALS, names(3), "title"),
]


@pytest.mark.parametrize(
    ("spec", "schema", "rows", "expected_reason"),
    [c[1:] for c in INVALID],
    ids=[c[0] for c in INVALID],
)
def test_invalid_spec_falls_back_to_table_with_a_reason(
    spec, schema, rows, expected_reason
):
    out_spec, out_rows, reason = validate_chart_spec(spec, *schema, rows)
    assert out_spec == TABLE
    assert out_rows == rows
    assert expected_reason in reason


def test_line_over_a_text_season_falls_back_but_a_cast_season_stays_a_line():
    """season is VARCHAR in the data, so the prompt asks for CAST(season AS INTEGER)."""
    spec = line(x="season", y=["goals"])
    rows = [(2022, 20), (2023, 36), (2024, 27)]
    _, _, reason = validate_chart_spec(
        spec, ["season", "goals"], ["VARCHAR", "BIGINT"], [(str(s), g) for s, g in rows]
    )
    assert reason == "line x must be a date/time or numeric column"
    kept, _, reason = validate_chart_spec(spec, ["season", "goals"], ["INTEGER", "BIGINT"], rows)
    assert (kept, reason) == (spec, None)


def test_line_rows_come_back_sorted_by_x_then_series():
    rows = [(2, "B", 1), (1, "B", 2), (2, "A", 3), (1, "A", 4)]
    _, out_rows, reason = validate_chart_spec(
        line(series="player"), *SEASON_PLAYER_GOALS, rows
    )
    assert reason is None
    assert out_rows == [(1, "A", 4), (1, "B", 2), (2, "A", 3), (2, "B", 1)]


def test_line_without_series_sorts_by_x():
    _, out_rows, _ = validate_chart_spec(
        line(), *SEASON_GOALS, [(3, 1), (1, 1), (2, 1)]
    )
    assert out_rows == [(1, 1), (2, 1), (3, 1)]


def test_bar_rows_keep_their_order():
    rows = [("z", 1), ("a", 2)]
    _, out_rows, _ = validate_chart_spec(bar(), *NAME_GOALS, rows)
    assert out_rows == rows


@pytest.mark.parametrize(
    ("n_series", "n_y", "max_series", "ok"),
    [
        (6, 2, 12, True),
        (7, 2, 12, False),
        (7, 2, 14, True),
        (8, 2, 14, False),
        (6, 1, 5, False),
        (5, 1, 5, True),
    ],
)
def test_max_series_argument_moves_the_line_limit(n_series, n_y, max_series, ok):
    spec = bar(x="club", y=[f"y{i}" for i in range(n_y)], series="player")
    out_spec, _, reason = validate_chart_spec(
        spec, *grouped_cols(n_y), grouped_rows(n_series, n_y), max_series=max_series
    )
    assert (out_spec == spec) is ok
    assert (reason is None) is ok


def test_does_not_modify_the_input_spec():
    spec = bar(title="t" * 81)
    validate_chart_spec(spec, *NAME_GOALS, names(3))
    assert spec["type"] == "bar"


# (id, spec, schema, rows, reason) - NULLs and mixed types must fall back, never raise
NULL_CASES = [
    ("line-null-x", line(), SEASON_GOALS, [(1, 1), (None, 2), (3, 3)], "null x"),
    ("line-mixed-x", line(), SEASON_GOALS, [(1, 1), ("a", 2), (3, 3)], "mixed"),
    (
        "line-null-series",
        line(series="player"),
        SEASON_PLAYER_GOALS,
        [(1, "p", 1), (1, None, 2), (1, "q", 3)],
        "null series",
    ),
]


@pytest.mark.parametrize(
    ("spec", "schema", "rows", "expected_reason"),
    [c[1:] for c in NULL_CASES],
    ids=[c[0] for c in NULL_CASES],
)
def test_null_or_mixed_values_fall_back_to_table(spec, schema, rows, expected_reason):
    out_spec, out_rows, reason = validate_chart_spec(spec, *schema, rows)
    assert out_spec == TABLE
    assert out_rows == rows
    assert expected_reason in reason


MALFORMED = [
    ("x-list", bar(x=["name"])),
    ("x-int", bar(x=5)),
    ("x-empty-string", bar(x="")),
    ("y-int", bar(y=5)),
    ("y-none", bar(y=None)),
    ("y-list-of-ints", bar(y=[1])),
    ("y-bare-string", bar(y="goals")),
    ("y-bare-single-char", bar(y="b")),
    ("y-duplicate", bar(y=["goals", "goals"])),
    ("series-list", bar(series=["name"])),
    ("series-int", bar(series=3)),
    ("title-none", bar(title=None)),
    ("title-int", bar(title=5)),
]


@pytest.mark.parametrize(
    ("spec"), [c[1] for c in MALFORMED], ids=[c[0] for c in MALFORMED]
)
def test_malformed_spec_falls_back_to_table_and_never_raises(spec):
    out_spec, out_rows, reason = validate_chart_spec(spec, *NAME_GOALS, names(3))
    assert out_spec == TABLE
    assert out_rows == names(3)
    assert reason


def test_table_spec_comes_back_clean_without_stray_keys():
    spec = {
        "type": "table",
        "title": "All",
        "x": "nope",
        "y": 5,
        "series": None,
        "extra": 1,
    }
    out_spec, _, reason = validate_chart_spec(spec, *NAME_GOALS, names(3))
    assert out_spec == {"type": "table", "title": "All"}
    assert reason is None


def test_empty_result_with_a_table_spec_needs_no_reason():
    out_spec, out_rows, reason = validate_chart_spec(TABLE, *NAME_GOALS, [])
    assert out_spec == TABLE
    assert out_rows == []
    assert reason is None


def test_duplicate_column_names_fall_back_to_table():
    # SELECT a, a would make column lookups by name ambiguous
    spec = {"type": "bar", "x": "a", "y": ["a"], "title": "t"}
    out_spec, _, reason = validate_chart_spec(
        spec, ["a", "a"], ["VARCHAR", "BIGINT"], [("x", 1), ("y", 2)]
    )
    assert out_spec == TABLE
    assert "duplicate column" in reason
