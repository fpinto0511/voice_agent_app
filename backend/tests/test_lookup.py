import pytest

from app.agent.lookup import KINDS, MAX_PER_KIND, MIN_SCORE, find_entities
from app.db import new_cursor, open_database
from tests.fakes import football_cursor


@pytest.fixture(scope="module")
def cursor():
    return football_cursor()


def ids(matches):
    return [m["id"] for m in matches]


def test_a_league_is_found_without_accents_or_hyphens(cursor):
    matches = find_entities(cursor, "super lig", "competition")
    assert ids(matches)[0] == "TR1" and matches[0]["name"] == "super-lig"
    assert matches[0]["kind"] == "competition" and matches[0]["detail"] == "Türkiye"


def test_a_country_spelling_finds_the_national_team(cursor):
    assert ids(find_entities(cursor, "turkey", "national_team")) == ["3381"]


def test_a_misspelled_player_is_found(cursor):
    assert ids(find_entities(cursor, "kvartshkelia", "player"))[0] == "1"


def test_a_missing_accent_is_found(cursor):
    assert ids(find_entities(cursor, "hajradinovic", "player"))[0] == "4"


def test_some_of_the_words_of_a_club_name_are_enough(cursor):
    assert ids(find_entities(cursor, "man city", "club"))[0] == "281"


def test_unrelated_text_matches_nothing(cursor):
    assert find_entities(cursor, "xylophone", None) == []


def test_same_name_rows_are_all_returned_the_more_valuable_player_first(cursor):
    matches = find_entities(cursor, "diogo costa", "player")
    assert ids(matches) == ["2", "3"]
    assert "FC Porto" in matches[0]["detail"] and "FC Famalicão" in matches[1]["detail"]


def test_surname_only_finds_both_brothers(cursor):
    assert sorted(ids(find_entities(cursor, "bellingham", "player"))[:2]) == ["5", "6"]


def test_two_leagues_with_one_name_are_both_returned_before_a_similar_one(cursor):
    matches = find_entities(cursor, "premier liga", "competition")
    assert sorted(ids(matches)[:2]) == ["RU1", "UKR1"]
    assert {m["detail"] for m in matches[:2]} == {"Russia", "Ukraine"}


def test_kind_restricts_the_search(cursor):
    assert find_entities(cursor, "premier liga", "club") == []
    assert {m["kind"] for m in find_entities(cursor, "madrid", None)} == {"club"}


def test_without_a_kind_every_kind_is_searched(cursor):
    kinds = {m["kind"] for m in find_entities(cursor, "iceland", None)}
    assert kinds == {"national_team"}
    assert {m["kind"] for m in find_entities(cursor, "premier liga", None)} == {"competition"}


def test_at_most_five_matches_per_kind(cursor):
    assert MAX_PER_KIND == 5
    assert len(find_entities(cursor, "santos", "player")) == 5


def test_matches_are_best_first_and_above_the_threshold(cursor):
    scores = [m["score"] for m in find_entities(cursor, "premier liga", None)]
    assert scores == sorted(scores, reverse=True)
    assert all(score >= MIN_SCORE for score in scores) and MIN_SCORE == 0.85


@pytest.mark.parametrize("text", ["", "   ", "-", " - "])
def test_blank_text_matches_nothing(cursor, text):
    assert find_entities(cursor, text, None) == []


@pytest.mark.parametrize("text", ["'; DROP TABLE players; --", "O'Neill", '"quoted"', "%_"])
def test_the_text_is_only_data(cursor, text):
    assert isinstance(find_entities(cursor, text, None), list)
    assert cursor.execute("SELECT count(*) FROM players").fetchone()[0] == 14


def test_every_kind_reads_the_columns_the_catalog_lists():
    assert set(KINDS) == {"player", "club", "competition", "national_team"}


@pytest.fixture(scope="module")
def real(db_path):
    db = open_database(db_path)
    yield new_cursor(db)
    db.close()


@pytest.mark.data
def test_super_lig_is_the_turkish_league(real):
    assert ids(find_entities(real, "super lig", "competition"))[0] == "TR1"

@pytest.mark.data
def test_the_misspelling_from_the_eval_notes_finds_kvaratskhelia(real):
    top = find_entities(real, "kvartshkelia", "player")[0]
    assert top["name"] == "Khvicha Kvaratskhelia" and "Paris" in top["detail"]

@pytest.mark.data
def test_both_diogo_costas_come_first(real):
    matches = find_entities(real, "diogo costa", "player")
    assert [m["name"] for m in matches[:2]] == ["Diogo Costa", "Diogo Costa"]
    assert "FC Porto" in matches[0]["detail"]

@pytest.mark.data
def test_premier_liga_is_russia_and_ukraine(real):
    assert sorted(ids(find_entities(real, "premier liga", "competition"))[:2]) == ["RU1", "UKR1"]

@pytest.mark.data
def test_bundesliga_is_germany_and_austria(real):
    assert sorted(ids(find_entities(real, "bundesliga", "competition"))[:2]) == ["A1", "L1"]

@pytest.mark.data
def test_turkey_is_turkiye(real):
    assert find_entities(real, "turkey", "national_team")[0]["name"] == "Türkiye"

@pytest.mark.data
def test_man_city_is_manchester_city(real):
    assert find_entities(real, "man city", "club")[0]["name"] == "Manchester City"

@pytest.mark.data
def test_both_bellinghams_are_found(real):
    names = [m["name"] for m in find_entities(real, "bellingham", "player")[:2]]
    assert sorted(names) == ["Jobe Bellingham", "Jude Bellingham"]
