from datetime import date, datetime
from decimal import Decimal

from app.agent.validate import MAX_ANSWER_CHARS, check_length, unmatched_numbers


def unmatched(answer, rows=(), question=""):
    return unmatched_numbers(answer, list(rows), question)


def test_max_answer_chars_is_400():
    assert MAX_ANSWER_CHARS == 400


def test_length_boundary_400_passes_401_fails():
    assert check_length("a" * 400) is True
    assert check_length("a" * 401) is False


def test_an_answer_with_no_numbers_passes():
    assert unmatched("Ajax is the oldest club.", [("Ajax",)]) == []


def test_spelled_out_numbers_are_not_checked():
    assert unmatched("Three players scored.", [("Messi",)]) == []


def test_scaled_and_plain_forms_match_the_same_value():
    rows = [(1_200_000,)]
    assert unmatched("Worth 1.2 million.", rows) == []
    assert unmatched("Worth 1,200,000.", rows) == []
    assert unmatched("Worth 1200000.", rows) == []


def test_thousand_and_billion_scaling():
    assert unmatched("Fee of 45 thousand.", [(45_000,)]) == []
    assert unmatched("Total 2.5 billion.", [(2_500_000_000,)]) == []


def test_rounding_is_half_up_to_the_stated_precision():
    rows = [(1_250_000,)]
    assert unmatched("About 1.3 million.", rows) == []
    assert unmatched("About 1.2 million.", rows) == ["1.2 million"]


def test_decimals_round_to_the_stated_precision():
    rows = [(36.43,)]
    assert unmatched("Rate of 36.4.", rows) == []
    assert unmatched("Rate of 36.5.", rows) == ["36.5"]
    assert unmatched("Rate of 36.43.", rows) == []


def test_decimal_cells_from_duckdb_match():
    assert unmatched("Average 7.5.", [(Decimal("7.50"),)]) == []


def test_currency_and_percent_signs_are_stripped():
    assert unmatched("Cost €45 million.", [(45_000_000,)]) == []
    assert unmatched("Won 61%.", [(61,)]) == []


def test_a_number_from_the_question_passes():
    assert unmatched("Here are the top 5.", [("a",), ("b",)], "Who are the top 5 scorers?") == []


def test_a_count_equal_to_the_number_of_rows_passes():
    rows = [("a",), ("b",), ("c",)]
    assert unmatched("3 players qualify.", rows) == []
    assert unmatched("4 players qualify.", rows) == ["4"]


def test_a_year_from_a_date_value_passes():
    rows = [("Ajax", date(2019, 5, 1)), ("PSV", datetime(2021, 3, 2, 12, 0))]
    assert unmatched("In 2019 and 2021.", rows) == []
    assert unmatched("In 2020.", rows) == ["2020"]


def test_a_derived_number_fails():
    assert unmatched("Messi scored 12 more.", [(30,), (18,)]) == ["12"]


def test_negative_numbers_match():
    assert unmatched("Goal difference of -7.", [(-7,)]) == []


def test_every_unmatched_number_is_listed_in_order():
    assert unmatched("Got 11, 22 and 33 goals.", [(22,)]) == ["11", "33"]


def test_numbers_held_in_text_cells_do_not_count():
    assert unmatched("He scored 9.", [("9",)]) == ["9"]


def test_a_season_label_in_a_text_cell_explains_its_numbers():
    rows = [("Yaremchuk", "22/23"), ("Thiago", "2023/24")]
    assert unmatched("In season 22/23 and 2023/24.", rows) == []


def test_a_two_digit_season_label_explains_the_four_digit_year():
    assert unmatched("Signed in 2022/23.", [("Yaremchuk", "22/23")]) == []
    assert unmatched("Signed in 2021/22.", [("Yaremchuk", "22/23")]) == ["2021"]
