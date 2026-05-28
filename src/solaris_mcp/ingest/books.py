from __future__ import annotations

import hashlib

import psycopg
from rich.console import Console

from solaris_mcp.config import get_settings
from solaris_mcp.crawl.http_client import fetch_text
from solaris_mcp.ingest.store import replace_chunks, upsert_page


console = Console(stderr=True)


def _page_id_from_url(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def ingest_book_page(url: str) -> None:
    """
    Phase 2 placeholder: ingest a single HTML book page by URL.

    For Solaris 11.4, book pages under /en/operating-systems/solaris/oracle-solaris/11.4/
    can be added on demand. This keeps Phase 2 minimal until a concrete book TOC is chosen.
    """
    settings = get_settings()
    user_agent = "solaris-mcp/0.1 (+local)"
    fr = fetch_text(url, user_agent=user_agent)
    if fr.status_code != 200:
        raise RuntimeError(f"Fetch failed {fr.status_code} for {url}")

    # Keep initial Phase 2 simple: store raw visible text as markdown-ish content.
    # A dedicated book parser can be added once a specific Solaris 11.4 book is targeted.
    content_md = fr.text

    page_id = _page_id_from_url(fr.url)
    with psycopg.connect(settings.database_url) as conn:
        upsert_page(
            conn,
            page_id=page_id,
            doc_type="book",
            man_name=None,
            section=None,
            legacy_section=None,
            title=None,
            url=fr.url,
            content_md=content_md,
            content_hash=fr.content_hash,
        )
        # One chunk for now.
        replace_chunks(
            conn,
            page_id=page_id,
            url=fr.url,
            chunks=[{"chunk_index": 0, "heading": None, "content": content_md, "embedding": None}],
        )
        conn.commit()

