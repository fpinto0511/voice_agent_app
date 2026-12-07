import pytest

from app.catalog import CatalogError, load_catalog

GOOD = """
tables:
  clubs:
    description: Football clubs.
    columns:
      name: {type: VARCHAR, description: Club name., is_name: true}
"""


def write(tmp_path, text):
    path = tmp_path / "catalog.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_valid_catalog_loads(tmp_path):
    catalog = load_catalog(write(tmp_path, GOOD))
    assert catalog["tables"]["clubs"]["columns"]["name"]["is_name"] is True


def test_missing_type_is_rejected_with_the_column_named(tmp_path):
    text = GOOD.replace("type: VARCHAR, ", "")
    with pytest.raises(CatalogError, match="clubs.name.*type"):
        load_catalog(write(tmp_path, text))


def test_empty_table_list_is_rejected(tmp_path):
    with pytest.raises(CatalogError, match="no tables"):
        load_catalog(write(tmp_path, "tables: {}"))
