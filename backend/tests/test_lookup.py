import pytest

from app.agent.lookup import (
    KINDS,
    MAX_PER_KIND,
    MAX_TEXT_CHARS,
    MIN_SCORE,
    clean,
    find_entities,
)
from app.db import new_cursor, open_database
from tests.fakes import football_cursor


@pytest.fixture(scope="module")
def cursor():
    return football_cursor()


PLAYERS = 19  # rows in the football_cursor fixture


def ids(matches):
    return [m["id"] for m in matches]


def test_a_league_is_found_without_accents_or_hyphens(cursor):
    matches = find_entities(cursor, "super lig", "competition")
    assert ids(matches)[0] == "TR1" and matches[0]["name"] == "super-lig" and matches[0]["score"] == 1.0
    assert matches[0]["kind"] == "competition" and matches[0]["detail"] == "Türkiye"


def test_a_country_spelling_finds_the_national_team(cursor):
    assert ids(find_entities(cursor, "turkey", "national_team")) == ["3381"]


def test_a_misspelled_player_is_found(cursor):
    assert ids(find_entities(cursor, "kvartshkelia", "player"))[0] == "1"


def test_a_missing_accent_is_found(cursor):
    assert ids(find_entities(cursor, "hajradinovic", "player"))[0] == "4"


def test_some_of_the_words_of_a_club_name_are_enough(cursor):
    assert ids(find_entities(cursor, "man city", "club"))[0] == "281"


def test_a_league_written_as_two_words_matches_the_one_word_slug(cursor):
    assert ids(find_entities(cursor, "la liga", "competition"))[0] == "ES1"
    assert sorted(ids(find_entities(cursor, "bundes liga", "competition"))[:2]) == ["A1", "L1"]


def test_the_better_known_player_comes_first_when_the_name_matches_equally(cursor):
    assert ids(find_entities(cursor, "ronaldo", "player"))[:2] == ["7", "8"]


def test_the_shorter_club_name_comes_first_when_the_match_is_equal(cursor):
    """All three contain 'madrid'. 'Real Madrid' sorts last by name, so only its word count puts it first."""
    assert ids(find_entities(cursor, "madrid", "club")) == ["418", "901", "900"]


def test_a_weak_but_real_match_is_still_returned_with_its_score(cursor):
    """"man utd" scores about 0.75 against Manchester United: a guess, but the model can see it and decide."""
    match = find_entities(cursor, "man utd", "club")[0]
    assert match["id"] == "300" and MIN_SCORE <= match["score"] < 0.85


def test_same_name_players_are_ordered_by_market_value_not_by_id(cursor):
    assert ids(find_entities(cursor, "zed same", "player")) == ["10", "9"]


def test_the_best_five_are_the_ones_kept(cursor):
    assert ids(find_entities(cursor, "santos", "player")) == ["107", "106", "105", "104", "103"]


def test_a_better_match_in_a_later_kind_still_comes_first(cursor):
    """Players are searched before national teams, but the exact national team outranks 'Icelandic Jones'."""
    kinds = [m["kind"] for m in find_entities(cursor, "iceland", None)]
    assert kinds[0] == "national_team" and "player" in kinds


def test_the_detail_says_when_a_player_has_no_club(cursor):
    assert "no club" in find_entities(cursor, "santos", "player")[0]["detail"]


def test_scores_are_rounded_to_three_places(cursor):
    scores = [m["score"] for m in find_entities(cursor, "kvartshkelia", "player")]
    assert scores and all(score == round(score, 3) for score in scores)


def test_extra_spaces_around_and_between_words_change_nothing(cursor):
    assert find_entities(cursor, "  man    city ", "club") == find_entities(cursor, "man city", "club")


def test_club_prefixes_in_the_text_do_not_break_the_match(cursor):
    assert ids(find_entities(cursor, "fc bayern munchen", "club"))[0] == "27"


@pytest.mark.parametrize("text", ["fc", "FC", "a", "x", "the", "de"])
def test_text_with_no_distinguishing_word_matches_nothing(cursor, text):
    assert find_entities(cursor, text, None) == []


def test_a_very_long_text_is_cut_so_the_search_stays_fast(cursor):
    import time

    started = time.monotonic()
    matches = find_entities(cursor, "man city " * 1000, "club")
    assert time.monotonic() - started < 2
    assert MAX_TEXT_CHARS == 100 and ids(matches)[0] == "281"


def test_clean_cuts_the_text_drops_stop_words_and_hyphens_and_rejects_one_letter_text():
    assert len(clean("man city " * 1000)) <= MAX_TEXT_CHARS
    assert clean("  FC   Bayern-München ") == "bayern münchen"
    assert clean("the") == "" and clean("x") == "" and clean("e j") == "" and clean("   ") == "" and clean("-") == ""
    assert clean("psg") == "psg"


def test_club_and_a_are_not_stop_words_because_they_tell_names_apart(cursor):
    assert clean("club brugge") == "club brugge" and clean("serie a") == "serie a"
    assert ids(find_entities(cursor, "club brugge", "club"))[0] == "2282"  # not Cercle Brugge
    assert ids(find_entities(cursor, "serie a", "competition"))[0] == "IT1"  # not serie-b


def test_two_letter_text_is_kept_and_one_letter_text_is_not():
    assert clean("ab") == "ab" and clean("a") == ""


def test_accents_are_ignored_exactly_not_just_approximately(cursor):
    assert find_entities(cursor, "turkiye", "national_team")[0]["score"] == 1.0
    assert find_entities(cursor, "hajradinovic", "player")[0]["score"] == 1.0


@pytest.mark.parametrize("text", ["", " ", "-", "fc"])
def test_text_with_no_words_matches_nothing_even_if_a_name_is_empty(cursor, text):
    """The fixture holds a club with an empty name, which would match empty text if it reached the search."""
    assert find_entities(cursor, text, "club") == []


def test_an_unknown_kind_is_a_clear_error(cursor):
    with pytest.raises(ValueError, match="referee"):
        find_entities(cursor, "x", "referee")


def test_unrelated_text_never_gives_a_confident_match(cursor):
    """Jaro-Winkler is generous on short strings, so nonsense can still pass the floor, but not 0.85."""
    assert all(m["score"] < 0.85 for m in find_entities(cursor, "xylophone", None))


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
    assert {m["kind"] for m in find_entities(cursor, "premier liga", "club")} <= {"club"}
    assert {m["kind"] for m in find_entities(cursor, "madrid", "competition")} <= {"competition"}


def test_without_a_kind_every_kind_is_searched(cursor):
    assert find_entities(cursor, "iceland", None)[0]["kind"] == "national_team"
    assert find_entities(cursor, "premier liga", None)[0]["kind"] == "competition"
    assert {m["kind"] for m in find_entities(cursor, "madrid", None)} >= {"club", "player"}


def test_at_most_five_matches_per_kind(cursor):
    assert MAX_PER_KIND == 5
    assert len(find_entities(cursor, "santos", "player")) == 5


def test_matches_are_best_first_and_above_the_threshold(cursor):
    scores = [m["score"] for m in find_entities(cursor, "premier liga", None)]
    assert [round(s, 2) for s in scores] == sorted([round(s, 2) for s in scores], reverse=True)
    assert all(score >= MIN_SCORE for score in scores) and MIN_SCORE == 0.7


@pytest.mark.parametrize("text", ["", "   ", "-", " - "])
def test_blank_text_matches_nothing(cursor, text):
    assert find_entities(cursor, text, None) == []


@pytest.mark.parametrize("text", ["'; DROP TABLE players; --", "O'Neill", '"quoted"', "%_"])
def test_the_text_is_only_data(cursor, text):
    assert isinstance(find_entities(cursor, text, None), list)
    assert cursor.execute("SELECT count(*) FROM players").fetchone()[0] == PLAYERS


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


@pytest.mark.data
def test_man_utd_still_finds_manchester_united_with_a_low_score(real):
    names = [m["name"] for m in find_entities(real, "man utd", "club")]
    assert "Manchester United" in names


@pytest.mark.data
def test_a_phonetic_spelling_still_finds_de_bruyne(real):
    assert "Kevin De Bruyne" in [m["name"] for m in find_entities(real, "kevin the broyna", "player")]


@pytest.mark.data
def test_la_liga_and_bundes_liga_find_the_one_word_slugs(real):
    assert find_entities(real, "la liga", "competition")[0]["id"] == "ES1"
    assert sorted(ids(find_entities(real, "bundes liga", "competition"))[:2]) == ["A1", "L1"]


@pytest.mark.data
def test_the_famous_ronaldo_comes_first(real):
    assert find_entities(real, "ronaldo", "player")[0]["name"] == "Cristiano Ronaldo"


@pytest.mark.data
def test_a_long_text_is_fast_on_the_real_file(real):
    import time

    started = time.monotonic()
    find_entities(real, "man city " * 300, "player")
    assert time.monotonic() - started < 2  # 15 s without the cap


@pytest.mark.data
@pytest.mark.parametrize("text", ["x", "q", "fc", "a"])
def test_one_letter_and_generic_text_matches_nothing_on_the_real_file(real, text):
    assert find_entities(real, text, None) == []
