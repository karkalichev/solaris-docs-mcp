from __future__ import annotations

from typing import Any

import psycopg
from mcp.server.fastmcp import FastMCP

from solaris_mcp.config import get_settings
from solaris_mcp.mcp_server.db_queries import (
    corpus_counts,
    get_page_by_name_section,
    grep_chunks,
    keyword_search,
)


mcp = FastMCP("solaris-docs")


def _connect() -> psycopg.Connection:
    settings = get_settings()
    return psycopg.connect(settings.database_url)


@mcp.tool()
def search_man(
    query: str,
    limit: int = 8,
    section: str | None = None,
    man_name_prefix: str | None = None,
) -> dict[str, Any]:
    """Search Solaris man pages (keyword + ranked)."""
    limit = max(1, min(20, int(limit)))
    with _connect() as conn:
        hits = keyword_search(
            conn,
            query=query,
            limit=limit,
            section=section,
            man_name_prefix=man_name_prefix,
        )
    return {"query": query, "results": hits}


@mcp.tool()
def get_man_page(name: str, section: str) -> dict[str, Any]:
    """Fetch a full Solaris man page by name + section."""
    with _connect() as conn:
        row = get_page_by_name_section(conn, name=name, section=section)
    if not row:
        return {"isError": True, "message": f"Not found: {name}({section})"}
    return {
        "name": row["man_name"],
        "section": row["section"],
        "title": row["title"],
        "url": row["url"],
        "content_md": row["content_md"],
        "crawled_at": str(row["crawled_at"]),
    }


@mcp.tool()
def grep_man(
    pattern: str,
    limit: int = 20,
    section: str | None = None,
    man_name_prefix: str | None = None,
) -> dict[str, Any]:
    """Simple substring grep over ingested man chunks."""
    limit = max(1, min(50, int(limit)))
    with _connect() as conn:
        hits = grep_chunks(
            conn,
            pattern=pattern,
            limit=limit,
            section=section,
            man_name_prefix=man_name_prefix,
        )
    return {"pattern": pattern, "results": hits}


@mcp.tool()
def list_corpus() -> dict[str, Any]:
    """Return counts of indexed pages/chunks."""
    with _connect() as conn:
        return corpus_counts(conn)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()

