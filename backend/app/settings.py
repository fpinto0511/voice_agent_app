import os
from dataclasses import dataclass
from functools import cache


@dataclass(frozen=True)
class Settings:
    # Empty means no origin is allowed, so a missing config never opens the API to every site.
    ALLOWED_ORIGINS: list[str]
    DATA_PATH: str


@cache
def get_settings() -> Settings:
    origins = os.environ.get("ALLOWED_ORIGINS", "")
    return Settings(
        ALLOWED_ORIGINS=[o.strip() for o in origins.split(",") if o.strip()],
        DATA_PATH=os.environ.get("DATA_PATH", "backend/data/transfermarkt-datasets.duckdb"),
    )
