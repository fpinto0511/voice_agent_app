"""The find_entity tool: turns a spoken name into the rows it most likely means (docs/backend/functional.md FR-BE-11).

Speech-to-text drops accents and mis-spells names, and the data stores leagues as slugs ("super-lig") and
Türkiye with an accent. The model cannot guess those spellings, so this ranks the closest names for it.

The SQL is fixed and the text is a bound parameter, so nothing the user says reaches the query as code.
Score of a name: each word of the text is matched to the closest word of the name (Jaro-Winkler, after removing
accents, case and hyphens); the scores are averaged and each extra word in the name costs 0.02.
"""

import duckdb

MIN_SCORE = 0.85
MAX_PER_KIND = 5

# kind -> (table, id column, name column, SQL for the detail text, SQL tie-break; higher comes first)
KINDS = {
    "player": (
        "players",
        "player_id",
        "name",
        "coalesce(current_club_name, 'no club') || ', ' || coalesce(country_of_citizenship, 'unknown country')",
        "market_value_in_eur",  # the better-known player first when two share a name
    ),
    "club": ("clubs", "club_id", "name", "coalesce(domestic_competition_id, 'unknown league')", "0"),
    "competition": ("competitions", "competition_id", "name", "coalesce(country_name, type)", "0"),
    "national_team": ("national_teams", "national_team_id", "name", "coalesce(confederation, 'unknown')", "0"),
}

NORMALISE = "lower(strip_accents(replace({}, '-', ' ')))"


def words(expression: str) -> str:
    return f"list_filter(string_split(trim({NORMALISE.format(expression)}), ' '), w -> w != '')"


def search_sql(kind: str) -> str:
    table, id_column, name_column, detail, tie_break = KINDS[kind]
    return f"""
        WITH q AS (SELECT {words('?')} AS words),
        c AS (SELECT CAST({id_column} AS VARCHAR) AS id, {name_column} AS name, {detail} AS detail,
                     {tie_break} AS tie, {words(name_column)} AS words
              FROM {table}),
        scored AS (
            SELECT c.*, list_avg(list_transform(q.words,
                       a -> list_max(list_transform(c.words, b -> jaro_winkler_similarity(a, b)))))
                       - 0.02 * greatest(len(c.words) - len(q.words), 0) AS score
            FROM c, q)
        SELECT id, name, detail, round(score, 3)
        FROM scored WHERE score >= ?
        ORDER BY score DESC, tie DESC NULLS LAST, name
        LIMIT {MAX_PER_KIND}"""


def find_entities(cursor: duckdb.DuckDBPyConnection, text: str, kind: str | None = None) -> list[dict]:
    """The closest names to `text`, best first. `kind` limits the search to one of KINDS; None searches all."""
    matches = []
    for name in [kind] if kind else KINDS:
        for id_, found, detail, score in cursor.execute(search_sql(name), [text, MIN_SCORE]).fetchall():
            matches.append({"kind": name, "id": id_, "name": found, "detail": detail, "score": score})
    return sorted(matches, key=lambda match: -match["score"])
