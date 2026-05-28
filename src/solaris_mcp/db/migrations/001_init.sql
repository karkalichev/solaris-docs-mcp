CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS doc_pages (
  page_id          text PRIMARY KEY,
  doc_type         text NOT NULL CHECK (doc_type IN ('man', 'book')),
  man_name         text,
  section          text,
  legacy_section   text,
  title            text,
  url              text NOT NULL,
  content_md       text NOT NULL,
  content_hash     text NOT NULL,
  crawled_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS doc_chunks (
  id               bigserial PRIMARY KEY,
  page_id          text NOT NULL REFERENCES doc_pages(page_id) ON DELETE CASCADE,
  chunk_index      int NOT NULL,
  heading          text,
  content          text NOT NULL,
  embedding        vector(1536),
  content_tsv      tsvector,
  product          text,
  version          text,
  url              text NOT NULL,
  UNIQUE (page_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS doc_chunks_embedding_hnsw_idx
  ON doc_chunks USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS doc_chunks_content_tsv_gin_idx
  ON doc_chunks USING gin (content_tsv);

CREATE TABLE IF NOT EXISTS crawl_queue (
  url              text PRIMARY KEY,
  status           text NOT NULL CHECK (status IN ('queued', 'fetched', 'error')),
  priority         int NOT NULL DEFAULT 0,
  phase            text NOT NULL,
  last_error       text,
  fetched_at       timestamptz
);

