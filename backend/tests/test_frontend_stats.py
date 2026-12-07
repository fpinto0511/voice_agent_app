"""The numbers on the landing page must be the numbers in the data file."""

import json
from pathlib import Path

import pytest

from app.db import new_cursor, open_database

STATS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "config" / "datasetStats.json"
COUNTS = {
    "players": "SELECT count(*) FROM players",
    "games": "SELECT count(*) FROM games",
    "goals": "SELECT sum(goals) FROM appearances",
    "transfers": "SELECT count(*) FROM transfers",
}


@pytest.fixture()
def db(db_path):
    database = open_database(db_path)
    yield database
    database.close()


@pytest.mark.data
def test_landing_page_stats_match_the_data_file(db):
    stats = json.loads(STATS.read_text(encoding="utf-8"))
    assert set(stats) == set(COUNTS)
    with new_cursor(db) as cursor:
        for name, sql in COUNTS.items():
            assert stats[name] == cursor.execute(sql).fetchone()[0], name
