from __future__ import annotations

import json
from dataclasses import dataclass

import psycopg
from psycopg.rows import dict_row


@dataclass(frozen=True)
class UpsertedPage:
    page_id: str


def upsert_page(
    conn: psycopg.Connection,
    *,
    page_id: str,
    doc_type: str,
    man_name: str | None,
    section: str | None,
    legacy_section: str | None,
    title: str | None,
    url: str,
    content_md: str,
    content_hash: str,
) -> UpsertedPage:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO doc_pages (
              page_id, doc_type, man_name, section, legacy_section,
              title, url, content_md, content_hash
            )
            VALUES (%(page_id)s, %(doc_type)s, %(man_name)s, %(section)s, %(legacy_section)s,
                    %(title)s, %(url)s, %(content_md)s, %(content_hash)s)
            ON CONFLICT (page_id) DO UPDATE SET
              doc_type = excluded.doc_type,
              man_name = excluded.man_name,
              section = excluded.section,
              legacy_section = excluded.legacy_section,
              title = excluded.title,
              url = excluded.url,
              content_md = excluded.content_md,
              content_hash = excluded.content_hash,
              crawled_at = now()
            """,
            {
                "page_id": page_id,
                "doc_type": doc_type,
                "man_name": man_name,
                "section": section,
                "legacy_section": legacy_section,
                "title": title,
                "url": url,
                "content_md": content_md,
                "content_hash": content_hash,
            },
        )
    return UpsertedPage(page_id=page_id)


def replace_chunks(
    conn: psycopg.Connection,
    *,
    page_id: str,
    url: str,
    chunks: list[dict],
    embedding_dim: int = 1536,
) -> None:
    def to_pgvector_literal(vec: list[float]) -> str:
        return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"

    with conn.cursor() as cur:
        cur.execute("DELETE FROM doc_chunks WHERE page_id = %s", (page_id,))
        for c in chunks:
            embedding = c.get("embedding")
            if embedding is not None and len(embedding) != embedding_dim:
                raise ValueError(
                    f"Embedding dim mismatch for page_id={page_id}: {len(embedding)} != {embedding_dim}"
                )
            cur.execute(
                """
                INSERT INTO doc_chunks (
                  page_id, chunk_index, heading, content, embedding, content_tsv, url
                ) VALUES (
                  %(page_id)s, %(chunk_index)s, %(heading)s, %(content)s,
                  (%(embedding)s)::vector,
                  to_tsvector('english', %(content)s), %(url)s
                )
                """,
                {
                    "page_id": page_id,
                    "chunk_index": c["chunk_index"],
                    "heading": c.get("heading"),
                    "content": c["content"],
                    "embedding": to_pgvector_literal(embedding) if embedding is not None else None,
                    "url": url,
                },
            )

