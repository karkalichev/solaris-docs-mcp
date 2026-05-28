from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    openai_api_key: str | None
    openai_embedding_model: str


def get_settings() -> Settings:
    database_url = os.environ.get(
        "DATABASE_URL", "postgresql://solaris:solaris@localhost:5432/solaris_docs"
    )
    return Settings(
        database_url=database_url,
        openai_api_key=os.environ.get("OPENAI_API_KEY"),
        openai_embedding_model=os.environ.get(
            "OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"
        ),
    )

