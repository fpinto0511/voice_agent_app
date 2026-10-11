"""The find_entity tool: turns a spoken name into the rows it most likely means (docs/backend/functional.md FR-BE-11).

Speech-to-text drops accents and mis-spells names, and the data stores leagues as slugs ("super-lig") and
Türkiye with an accent. The model cannot guess those spellings, so this ranks the closest names for it.

The SQL is fixed and the text is a bound parameter, so nothing the user says reaches the query as code.
Score of a name: each word of the text is matched to the closest word of the name (Jaro-Winkler, after removing
accents, case and hyphens) and the scores are averaged; the text and the name with their spaces removed are also
compared, so "la liga" finds "laliga". Equal scores are ordered by the tie-break below, then by fewer words.

The floor is low on purpose: the right row is often not the highest score ("man utd" 0.75, a misspelled player
0.78), so the model gets the best few with their scores and decides. Scores near 1 are confident, below 0.85 guesses.
"""

import duckdb

MIN_SCORE = 0.7
MAX_PER_KIND = 5
MAX_TEXT_CHARS = 100  # the search costs about 1 ms per character on 50,000 players, and a name is shorter than this
# Words that fit many names and say nothing about which one is meant ("fc bayern" should be "bayern").
# Not "club" or "a": they tell Club Brugge from Cercle Brugge and Serie A from Serie B.
STOP_WORDS = {"fc", "cf", "sc", "afc", "ac", "as", "sv", "fk", "cd", "ud", "the", "de", "of"}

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
    return f"string_split({NORMALISE.format(expression)}, ' ')"  # the text is cleaned in Python first


def search_sql(kind: str) -> str:
    table, id_column, name_column, detail, tie_break = KINDS[kind]
    return f"""
        WITH q AS (SELECT {words('?')} AS words),
        c AS (SELECT CAST({id_column} AS VARCHAR) AS id, {name_column} AS name, {detail} AS detail,
                     {tie_break} AS tie, {words(name_column)} AS words
              FROM {table}),
        scored AS (
            SELECT c.*, greatest(
                       list_avg(list_transform(q.words,
                           a -> list_max(list_transform(c.words, b -> jaro_winkler_similarity(a, b))))),
                       jaro_winkler_similarity(array_to_string(q.words, ''), array_to_string(c.words, ''))) AS score
            FROM c, q)
        SELECT id, name, detail, round(score, 3)
        FROM scored WHERE score >= ?
        ORDER BY round(score, 2) DESC, tie DESC NULLS LAST, len(words), name
        LIMIT {MAX_PER_KIND}"""


def clean(text: str) -> str:
    """The text cut to MAX_TEXT_CHARS, without stop words; empty when no word could tell one name from another."""
    kept = [word for word in text[:MAX_TEXT_CHARS].lower().replace("-", " ").split() if word not in STOP_WORDS]
    return " ".join(kept) if kept and max(map(len, kept)) >= 2 else ""


def find_entities(cursor: duckdb.DuckDBPyConnection, text: str, kind: str | None = None) -> list[dict]:
    """The closest names to `text`, best first. `kind` limits the search to one of KINDS; None searches all."""
    if kind is not None and kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}, use one of: {', '.join(KINDS)}")
    text = clean(text)
    if not text:
        return []
    matches = []
    for name in [kind] if kind else KINDS:
        for id_, found, detail, score in cursor.execute(search_sql(name), [text, MIN_SCORE]).fetchall():
            matches.append({"kind": name, "id": id_, "name": found, "detail": detail, "score": score})
    # Rounded like the SQL ordering, and the sort is stable, so the tie-break inside a kind survives.
    return sorted(matches, key=lambda match: -round(match["score"], 2))
