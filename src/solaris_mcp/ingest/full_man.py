from __future__ import annotations

import hashlib

import psycopg
from rich.console import Console

from solaris_mcp.config import get_settings
from solaris_mcp.crawl.http_client import fetch_text
from solaris_mcp.crawl.oracle_man_parser import parse_oracle_man_html
from solaris_mcp.ingest.chunking import chunk_man_text
from solaris_mcp.ingest.discover import extract_manpage_urls
from solaris_mcp.ingest.store import replace_chunks, upsert_page


console = Console(stderr=True)


def _page_id_from_url(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def ingest_all_man_pages(*, limit_pages: int = 0) -> None:
    """
    Phase 1b: Discover and ingest man pages by walking each section index.

    This intentionally does NOT start from site-wide search. It only follows links from
    known section index pages, and it is resumable via the DB content_hash de-dupe.
    """
    settings = get_settings()
    user_agent = "solaris-mcp/0.1 (+local)"

    # Known section-8 index (seed). Extend later if Oracle reorganizes.
    section_indexes = [
        "https://docs.oracle.com/cd/E88353_01/html/E72487/index.html",
        "https://docs.oracle.com/cd/E88353_01/html/E37839/index.html",
    ]

    urls: list[str] = []
    for idx_url in section_indexes:
        console.print(f"[bold]index[/bold] {idx_url}")
        fr = fetch_text(idx_url, user_agent=user_agent)
        if fr.status_code != 200:
            raise RuntimeError(f"Fetch failed {fr.status_code} for {idx_url}")
        urls.extend(extract_manpage_urls(fr.text, fr.url))

    # De-dupe
    seen = set()
    man_urls = []
    for u in urls:
        if u in seen:
            continue
        seen.add(u)
        man_urls.append(u)

    if limit_pages and limit_pages > 0:
        man_urls = man_urls[:limit_pages]

    console.print(f"[bold]pages[/bold] {len(man_urls)}")

    with psycopg.connect(settings.database_url) as conn:
        for url in man_urls:
            fr = fetch_text(url, user_agent=user_agent)
            if fr.status_code != 200:
                console.print(f"[yellow]skip[/yellow] {fr.status_code} {url}")
                continue
            parsed = parse_oracle_man_html(fr.text)
            page_id = _page_id_from_url(fr.url)
            upsert_page(
                conn,
                page_id=page_id,
                doc_type="man",
                man_name=parsed.man_name,
                section=parsed.section or None,
                legacy_section=None,
                title=parsed.title,
                url=fr.url,
                content_md=parsed.content_md,
                content_hash=fr.content_hash,
            )
            chunks = [
                {"chunk_index": idx, "heading": ch.heading, "content": ch.content, "embedding": None}
                for idx, ch in enumerate(chunk_man_text(parsed.content_md))
            ]
            replace_chunks(conn, page_id=page_id, url=fr.url, chunks=chunks)
            conn.commit()

