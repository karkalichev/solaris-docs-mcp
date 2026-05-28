from __future__ import annotations

import argparse
import hashlib
import pathlib
import sys

import psycopg
import yaml
from rich.console import Console

from solaris_mcp.config import get_settings
from solaris_mcp.crawl.http_client import fetch_text
from solaris_mcp.crawl.oracle_man_parser import parse_oracle_man_html
from solaris_mcp.ingest.chunking import chunk_man_text
from solaris_mcp.ingest.embeddings import embed_text
from solaris_mcp.ingest.store import replace_chunks, upsert_page


console = Console(stderr=True)


def _repo_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parents[3]


def _load_seed_yaml(path: pathlib.Path) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"Seed file must contain a YAML list: {path}")
    return data


def _page_id_from_url(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def ingest_zfs() -> None:
    settings = get_settings()
    do_embeddings = bool(settings.openai_api_key)

    seed_path = _repo_root() / "seeds" / "zfs_man_pages.yaml"
    seeds = _load_seed_yaml(seed_path)
    user_agent = "solaris-mcp/0.1 (+local)"

    with psycopg.connect(settings.database_url) as conn:
        for item in seeds:
            url = item["url"]
            console.print(f"[bold]fetch[/bold] {url}")
            fr = fetch_text(url, user_agent=user_agent)
            if fr.status_code != 200:
                raise RuntimeError(f"Fetch failed {fr.status_code} for {url}")

            parsed = parse_oracle_man_html(fr.text)
            page_id = _page_id_from_url(fr.url)

            upsert_page(
                conn,
                page_id=page_id,
                doc_type="man",
                man_name=item.get("name") or parsed.man_name,
                section=item.get("section") or parsed.section,
                legacy_section=None,
                title=parsed.title,
                url=fr.url,
                content_md=parsed.content_md,
                content_hash=fr.content_hash,
            )

            chunks = []
            for idx, ch in enumerate(chunk_man_text(parsed.content_md)):
                emb_vec = None
                if do_embeddings:
                    emb = embed_text(
                        ch.content,
                        api_key=settings.openai_api_key or "",
                        model=settings.openai_embedding_model,
                    )
                    emb_vec = emb.vector
                chunks.append(
                    {
                        "chunk_index": idx,
                        "heading": ch.heading,
                        "content": ch.content,
                        "embedding": emb_vec,
                    }
                )
            replace_chunks(conn, page_id=page_id, url=fr.url, chunks=chunks)
            conn.commit()
            console.print(f"[green]ok[/green] {item.get('name')}({item.get('section')}) chunks={len(chunks)}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="solaris-ingest")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("zfs", help="Ingest ZFS man-page seed set.")
    full = sub.add_parser("man-full", help="Phase 1b: ingest all man pages (slow).")
    full.add_argument("--limit-pages", type=int, default=0, help="Optional cap for a test run.")
    book = sub.add_parser("book", help="Phase 2: ingest a single HTML book page URL.")
    book.add_argument("url", help="Book page URL to ingest.")

    args = parser.parse_args(argv)
    if args.cmd == "zfs":
        ingest_zfs()
        return
    if args.cmd == "man-full":
        from solaris_mcp.ingest.full_man import ingest_all_man_pages

        ingest_all_man_pages(limit_pages=int(args.limit_pages))
        return
    if args.cmd == "book":
        from solaris_mcp.ingest.books import ingest_book_page

        ingest_book_page(str(args.url))
        return

    print(f"Unknown command: {args.cmd}", file=sys.stderr)
    raise SystemExit(2)


if __name__ == "__main__":
    main()

