import pytest


@pytest.mark.data
def test_db_path_points_at_an_existing_file(db_path):
    assert db_path.is_file()
