from __future__ import annotations

import psycopg
from psycopg.rows import dict_row


def keyword_search(
    conn: psycopg.Connection,
    *,
    query: str,
    limit: int,
    section: str | None = None,
    man_name_prefix: str | None = None,
) -> list[dict]:
    where = ["doc_pages.doc_type = 'man'"]
    params: dict[str, object] = {"query": query, "limit": limit}
    if section:
        where.append("doc_pages.section = %(section)s")
        params["section"] = section
    if man_name_prefix:
        where.append("doc_pages.man_name ILIKE %(man_name_prefix)s")
        params["man_name_prefix"] = f"{man_name_prefix}%"

    sql = f"""
      SELECT
        doc_chunks.id AS chunk_id,
        doc_pages.man_name,
        doc_pages.section,
        doc_pages.title,
        doc_pages.url,
        doc_chunks.heading,
        doc_chunks.content,
        ts_rank(doc_chunks.content_tsv, websearch_to_tsquery('english', %(query)s)) AS score
      FROM doc_chunks
      JOIN doc_pages ON doc_pages.page_id = doc_chunks.page_id
      WHERE {" AND ".join(where)}
      ORDER BY score DESC
      LIMIT %(limit)s
    """

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()

    out = []
    for r in rows:
        content = r["content"] or ""
        out.append(
            {
                "chunk_id": r["chunk_id"],
                "man_name": r["man_name"],
                "section": r["section"],
                "title": r["title"],
                "url": r["url"],
                "heading": r["heading"],
                "snippet": content[:1200],
                "score": float(r["score"] or 0.0),
            }
        )
    return out


def get_page_by_name_section(
    conn: psycopg.Connection, *, name: str, section: str
) -> dict | None:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT page_id, doc_type, man_name, section, legacy_section, title, url, content_md, crawled_at
            FROM doc_pages
            WHERE doc_type='man' AND man_name=%(name)s AND section=%(section)s
            LIMIT 1
            """,
            {"name": name, "section": section},
        )
        row = cur.fetchone()
    return dict(row) if row else None


def grep_chunks(
    conn: psycopg.Connection,
    *,
    pattern: str,
    limit: int,
    section: str | None = None,
    man_name_prefix: str | None = None,
) -> list[dict]:
    where = ["doc_pages.doc_type = 'man'", "doc_chunks.content ILIKE %(pattern)s"]
    params: dict[str, object] = {"pattern": f"%{pattern}%", "limit": limit}
    if section:
        where.append("doc_pages.section = %(section)s")
        params["section"] = section
    if man_name_prefix:
        where.append("doc_pages.man_name ILIKE %(man_name_prefix)s")
        params["man_name_prefix"] = f"{man_name_prefix}%"

    sql = f"""
      SELECT
        doc_chunks.id AS chunk_id,
        doc_pages.man_name,
        doc_pages.section,
        doc_pages.title,
        doc_pages.url,
        doc_chunks.heading,
        doc_chunks.content
      FROM doc_chunks
      JOIN doc_pages ON doc_pages.page_id = doc_chunks.page_id
      WHERE {" AND ".join(where)}
      ORDER BY doc_pages.man_name, doc_chunks.chunk_index
      LIMIT %(limit)s
    """

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()

    out = []
    for r in rows:
        content = r["content"] or ""
        out.append(
            {
                "chunk_id": r["chunk_id"],
                "man_name": r["man_name"],
                "section": r["section"],
                "title": r["title"],
                "url": r["url"],
                "heading": r["heading"],
                "snippet": content[:1200],
            }
        )
    return out


def corpus_counts(conn: psycopg.Connection) -> dict:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT
              count(*) FILTER (WHERE doc_type='man') AS man_pages,
              count(*) FILTER (WHERE doc_type='book') AS book_pages
            FROM doc_pages
            """
        )
        pages = cur.fetchone() or {}
        cur.execute("SELECT count(*) AS chunks FROM doc_chunks")
        chunks = cur.fetchone() or {}
    return {
        "pages": {"man": int(pages.get("man_pages") or 0), "book": int(pages.get("book_pages") or 0)},
        "chunks": int(chunks.get("chunks") or 0),
    }

