from functools import cache
from pathlib import Path

import yaml

CATALOG_PATH = Path(__file__).parent / "schema_catalog.yaml"


class CatalogError(ValueError):
    pass


def load_catalog(path: Path = CATALOG_PATH) -> dict:
    catalog = yaml.safe_load(path.read_text(encoding="utf-8"))
    tables = (catalog or {}).get("tables")
    if not tables:
        raise CatalogError(f"{path.name} has no tables")
    for table, spec in tables.items():
        if not spec.get("description"):
            raise CatalogError(f"{table} has no description")
        if not spec.get("columns"):
            raise CatalogError(f"{table} has no columns")
        for column, col_spec in spec["columns"].items():
            for key in ("type", "description"):
                if not col_spec.get(key):
                    raise CatalogError(f"{table}.{column} has no {key}")
    return catalog


@cache
def get_catalog() -> dict:
    return load_catalog()


def list_tables() -> list[dict]:
    tables = get_catalog()["tables"]
    return [{"name": name, "summary": spec["description"]} for name, spec in tables.items()]


def describe_table(name: str) -> dict:
    tables = get_catalog()["tables"]
    if name not in tables:
        # A result for the LLM to read and retry with, not an exception.
        return {"error": f"Unknown table '{name}'.", "tables": list(tables)}
    columns = [{"name": column, **spec} for column, spec in tables[name]["columns"].items()]
    return {"table": name, "description": tables[name]["description"], "columns": columns}
