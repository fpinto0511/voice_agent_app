from datetime import date

from app.agent.loop import MAX_STEPS
from evals.scorer import (
    Record,
    answer_text_check,
    compare_results,
    failure_reason,
    score_ambiguous,
    score_status,
)

REF = [("Mbappé", 44), ("Haaland", 36)]


def test_identical_rows_match_with_exact_shape():
    assert compare_results(REF, REF) == (True, True)


def test_column_names_are_not_part_of_the_rows():
    # The scorer only sees values, so a differently named column is the same column.
    assert compare_results([("Mbappé", 44), ("Haaland", 36)], REF)[0]


def test_reordered_columns_match():
    assert compare_results([(44, "Mbappé"), (36, "Haaland")], REF) == (True, True)


def test_extra_column_matches_but_is_not_exact_shape():
    agent = [("Mbappé", 44, "FRA"), ("Haaland", 36, "NOR")]
    assert compare_results(agent, REF) == (True, False)


def test_missing_reference_column_fails():
    assert compare_results([("Mbappé",), ("Haaland",)], REF) == (False, False)


def test_same_values_in_different_columns_do_not_satisfy_two_reference_columns():
    # One agent column cannot stand in for two reference columns.
    assert compare_results([(44,), (36,)], [(44, 44), (36, 36)])[0] is False


def test_columns_must_line_up_row_by_row():
    # Each column has the right values, but the pairing of name and goals is wrong.
    assert compare_results([("Mbappé", 36), ("Haaland", 44)], REF)[0] is False


def test_row_order_is_ignored_by_default():
    assert compare_results(list(reversed(REF)), REF)[0]


def test_row_order_matters_when_asked():
    assert compare_results(list(reversed(REF)), REF, order_matters=True)[0] is False
    assert compare_results(REF, REF, order_matters=True)[0]


def test_a_one_row_reference_is_met_by_the_first_row_of_a_longer_list():
    # "Who is the top scorer": the agent drew a top-5 chart, its first row is the answer.
    top_five = [("Denkey", 23), ("Amoura", 17), ("Thiago", 16)]
    assert compare_results(top_five, [("Denkey", 23)]) == (True, False)


def test_a_one_row_reference_is_not_met_when_the_first_row_differs():
    assert compare_results([("Amoura", 17), ("Denkey", 23)], [("Denkey", 23)])[0] is False


def test_a_truncated_list_never_meets_a_one_row_reference():
    assert compare_results([("Denkey", 23), ("Amoura", 17)], [("Denkey", 23)], truncated=True)[0] is False


def test_a_longer_reference_still_needs_the_same_number_of_rows():
    assert compare_results(REF + [("Kane", 30)], REF)[0] is False


def test_duplicate_rows_count():
    assert compare_results([("a", 1)], [("a", 1), ("a", 1)])[0] is False
    assert compare_results([("a", 1), ("a", 1)], [("a", 1), ("a", 1)])[0]
    assert compare_results([("a", 1), ("a", 1), ("b", 2)], [("a", 1), ("b", 2), ("b", 2)])[0] is False


def test_float_inside_tolerance_matches_and_outside_fails():
    assert compare_results([(36.4300001,)], [(36.43,)], rel_tol=1e-6)[0]
    assert compare_results([(36.44,)], [(36.43,)], rel_tol=1e-6)[0] is False


def test_a_looser_tolerance_moves_the_boundary():
    assert compare_results([(36.44,)], [(36.43,)], rel_tol=1e-2)[0]


def test_int_equals_float():
    assert compare_results([(36,)], [(36.0,)])[0]
    assert compare_results([(36.0,)], [(36,)])[0]


def test_dates_compare_as_iso_text():
    assert compare_results([(date(2020, 5, 17),)], [("2020-05-17",)])[0]
    assert compare_results([(date(2020, 5, 17),)], [(date(2020, 5, 18),)])[0] is False


def test_none_equals_none_only():
    assert compare_results([(None, 1)], [(None, 1)])[0]
    assert compare_results([(0, 1)], [(None, 1)])[0] is False


def test_strings_compare_exactly():
    assert compare_results([("mbappé",)], [("Mbappé",)])[0] is False


def test_truncated_result_never_matches():
    assert compare_results(REF, REF, truncated=True) == (False, False)


def test_empty_versus_empty_passes_only_when_expected():
    assert compare_results([], [], expected_empty=True)[0]
    assert compare_results([], [])[0] is False
    assert compare_results(REF, [], expected_empty=True)[0] is False
    assert compare_results([], REF)[0] is False


def test_status_question_passes_when_the_status_matches():
    assert score_status("off_topic", "off_topic") is None
    assert score_status("no_answer", "no_answer") is None  # an unanswerable question expects no_answer


def test_answered_for_an_unanswerable_question_is_the_worst_failure():
    assert score_status("no_answer", "answered") == "answered_unanswerable"


def test_any_other_status_mismatch_is_wrong_status():
    assert score_status("off_topic", "answered") == "wrong_status"
    assert score_status("off_topic", "no_answer") == "wrong_status"
    assert score_status("no_answer", "off_topic") == "wrong_status"


QUESTION = "Who is the best striker?"
READINGS = [
    {"keywords": ["goals"], "rows": [("Haaland", 36)]},
    {"keywords": ["assists"], "rows": [("Messi", 20)]},
]


def ambiguous(status, answer, rows=(), truncated=False):
    return score_ambiguous(status, answer, list(rows), truncated, QUESTION, READINGS)


def test_answered_a_reading_and_stated_the_assumption():
    assert ambiguous("answered", "Haaland, with 36 goals.", [("Haaland", 36)]) == "answered_stated"


def test_answered_a_reading_without_stating_it_is_a_silent_guess():
    assert ambiguous("answered", "Messi, with 20.", [("Messi", 20)]) == "answered_silent"


def test_declined_properly_names_two_readings_and_asks_again():
    reply = "Do you mean most goals or most assists? Please ask again with one of those."
    assert ambiguous("no_answer", reply) == "declined_proper"


def test_declined_lazily_without_naming_readings():
    assert ambiguous("no_answer", "Sorry, I could not work that out. Please ask again.") == "declined_lazy"


def test_declined_lazily_when_only_one_reading_is_named():
    assert ambiguous("no_answer", "Do you mean goals? Please ask again.") == "declined_lazy"


def test_declined_lazily_without_an_instruction_to_ask_again():
    assert ambiguous("no_answer", "That could mean goals or assists.") == "declined_lazy"


def test_declined_lazily_when_over_400_characters():
    reply = "Do you mean goals or assists? Please ask again. " + "x" * 400
    assert ambiguous("no_answer", reply) == "declined_lazy"


def test_declined_lazily_with_an_unmatched_number():
    reply = "Do you mean goals or assists among the 99 best? Please ask again."
    assert ambiguous("no_answer", reply) == "declined_lazy"


def test_answered_with_a_result_that_matches_no_reading_is_wrong():
    assert ambiguous("answered", "Kane, with 30 goals.", [("Kane", 30)]) == "wrong"


def test_answered_with_a_truncated_result_is_wrong():
    assert ambiguous("answered", "Haaland, with 36 goals.", [("Haaland", 36)], truncated=True) == "wrong"


def test_off_topic_for_an_ambiguous_question_is_wrong():
    assert ambiguous("off_topic", "I only answer football questions.") == "wrong"


def test_answer_text_with_the_right_values_passes():
    assert answer_text_check("Haaland scored 36 goals.", [("Haaland", 36)])


def test_answer_text_with_a_wrong_number_fails():
    assert answer_text_check("Haaland scored 35 goals.", [("Haaland", 36)]) is False


def test_answer_text_with_a_scaled_number_passes():
    assert answer_text_check("Roughly 1.2 million euros.", [(1_200_000,)])


def test_answer_text_with_a_wrongly_rounded_number_fails():
    assert answer_text_check("Roughly 1.3 million euros.", [(1_200_000,)]) is False


def test_answer_text_with_a_rounded_decimal_passes():
    assert answer_text_check("An average of 36.4.", [(36.43,)])


def test_answer_text_missing_a_player_name_fails():
    assert answer_text_check("He scored 36 goals.", [("Haaland", 36)]) is False


def test_answer_text_names_ignore_case_and_accents():
    assert answer_text_check("mbappe scored 44.", [("Mbappé", 44)])
    assert answer_text_check("MBAPPÉ scored 44.", [("Mbappe", 44)])


def test_answer_text_checks_only_the_first_rows_of_a_long_result():
    # A 400-character spoken answer cannot read out a whole table.
    rows = [(f"Player{n}", n) for n in range(1, 9)]
    five = " ".join(f"Player{n} {n}." for n in range(1, 6))
    assert answer_text_check(five, rows)
    assert answer_text_check("Player1 1.", rows) is False


def record(**changes) -> Record:
    """A passing answered question, with the given fields changed."""
    base = {"expected_status": "answered", "status": "answered", "result_match": True, "answer_text_ok": True}
    return Record(**(base | changes))


def test_a_passing_record_has_no_failure_reason():
    assert failure_reason(record()) is None
    assert failure_reason(record(expected_status="off_topic", status="off_topic", result_match=None)) is None


def test_failure_reason_wrong_result():
    assert failure_reason(record(result_match=False)) == "wrong_result"


def test_failure_reason_wrong_status():
    assert failure_reason(record(expected_status="off_topic", status="answered")) == "wrong_status"
    assert failure_reason(record(status="off_topic", result_match=None)) == "wrong_status"


def test_failure_reason_answered_unanswerable():
    assert failure_reason(record(expected_status="no_answer", status="answered")) == "answered_unanswerable"


def test_failure_reason_sql_error_loop():
    assert failure_reason(record(status="no_answer", failed_sql=3, steps=4)) == "sql_error_loop"


def test_failure_reason_step_limit():
    assert failure_reason(record(status="no_answer", failed_sql=1, steps=MAX_STEPS)) == "step_limit"


def test_failure_reason_number_check_blocked():
    assert failure_reason(record(status="no_answer", validation_blocked=2, steps=3)) == "number_check_blocked"


def test_failure_reason_answer_text_mismatch():
    assert failure_reason(record(answer_text_ok=False)) == "answer_text_mismatch"


def test_failure_reason_provider_error():
    assert failure_reason(record(status="no_answer", provider_error=True)) == "provider_error"


def test_failure_reason_for_ambiguous_questions():
    assert failure_reason(record(ambiguous_outcome="answered_stated")) is None
    assert failure_reason(record(ambiguous_outcome="answered_silent")) is None
    assert failure_reason(record(status="no_answer", ambiguous_outcome="declined_proper")) is None
    assert failure_reason(record(status="no_answer", ambiguous_outcome="declined_lazy")) == "wrong_status"
    assert failure_reason(record(ambiguous_outcome="wrong")) == "wrong_result"


def test_an_integer_season_matches_the_references_text_season():
    # The prompt asks for CAST(season AS INTEGER) so a line chart works; the reference keeps games.season as text.
    ref = [("2022", 935), ("2023", 992)]
    assert compare_results([(2022, 935), (2023, 992)], ref)[0]
    assert not compare_results([(2022, 935), (2024, 992)], ref)[0]


def test_text_that_is_not_a_number_still_differs_from_a_number():
    assert not compare_results([("abc", 1)], [(1, 1)])[0]
