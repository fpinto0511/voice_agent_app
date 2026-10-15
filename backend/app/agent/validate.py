"""Checks on a final answer before it is returned (FR-BE-16, FR-BE-60).

Plain functions, also used by the eval scorer (FR-EV-14).
"""

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

MAX_ANSWER_CHARS = 400

# 1,200,000 | 36.43 | 1200 ; then an optional scale word. A minus sign is ignored on purpose.
NUMBER = re.compile(r"(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?:\s*(thousand|million|billion)\b)?", re.IGNORECASE)
SCALES = {"thousand": 10**3, "million": 10**6, "billion": 10**9}
SEASON_LABEL = re.compile(r"\d{2,4}/\d{2,4}")  # '22/23' or '2016/17', as stored in transfers and written in answers


def check_length(answer: str) -> bool:
    return len(answer) <= MAX_ANSWER_CHARS


def _numbers_in(text: str) -> list[tuple[str, Decimal, Decimal]]:
    """Each number as (text as written, value, precision): 1.2 million is (.., 1200000, 100000)."""
    found = []
    for match in NUMBER.finditer(text):
        whole, fraction, word = match.groups()
        scale = SCALES[word.lower()] if word else 1
        digits = whole.replace(",", "") + (fraction or "")
        decimals = len(fraction) - 1 if fraction else 0
        found.append((match.group(0), Decimal(digits) * scale, Decimal(scale) / 10**decimals))
    return found


def _is_same_number(cell: Decimal, value: Decimal, precision: Decimal) -> bool:
    # abs(): "lost 7 points" is a faithful way to say -7.
    rounded = (abs(cell) / precision).quantize(1, ROUND_HALF_UP) * precision
    return rounded == value


def _season_numbers(cell) -> list[Decimal]:
    """The numbers a season label such as '22/23' explains, including 2022 and 1922 for a two-digit part."""
    if not (isinstance(cell, str) and SEASON_LABEL.fullmatch(cell)):
        return []
    parts = cell.split("/")
    full_years = [Decimal(century + int(part)) for part in parts if len(part) == 2 for century in (1900, 2000)]
    return [Decimal(part) for part in parts] + full_years


def unmatched_numbers(answer: str, rows: list[tuple], question: str) -> list[str]:
    """The numbers in `answer` that no value in `rows`, `question` or the row count explains."""
    cells = [
        Decimal(str(cell))
        for row in rows
        for cell in row
        if isinstance(cell, (int, float, Decimal)) and not isinstance(cell, bool)
    ]
    years = {cell.year for row in rows for cell in row if isinstance(cell, date)}
    cells += [number for row in rows for cell in row for number in _season_numbers(cell)]
    given = {value for _, value, _ in _numbers_in(question)} | {Decimal(len(rows))} | years

    return [
        written
        for written, value, precision in _numbers_in(answer)
        if value not in given and not any(_is_same_number(cell, value, precision) for cell in cells)
    ]
