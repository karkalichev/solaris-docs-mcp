## Solaris 11.4 MCP + pgvector (man pages first, ZFS priority)

This repo builds a local **Claude Desktop MCP server** backed by **PostgreSQL + pgvector** so Solaris 11.4 docs can be retrieved on demand (instead of loading an entire documentation corpus into a Claude project).

### What’s implemented

- **Phase 1a**: ZFS-related Solaris 11.4 man pages (seed list) → crawl → parse → chunk → embed → load into pgvector.
- **MCP tools**: `search_man`, `get_man_page`, `grep_man`, `list_corpus`.
- **Phase 1b**: broad man-page ingest (all sections) once seeds are working.
- **Phase 2**: HTML books (later).

### Architecture

#### System overview

```mermaid
flowchart LR
  subgraph client["Client"]
    CD["Claude Desktop"]
  end

  subgraph ingest["Ingest CLI (`solaris-ingest`)"]
    CLI["ingest/cli.py"]
    FULL["full_man.py"]
    BOOK["books.py"]
  end

  subgraph crawl["Crawl & parse"]
    HTTP["http_client.fetch_text"]
    PARSER["oracle_man_parser"]
  end

  subgraph pipeline["Transform & store"]
    CHUNK["chunking.chunk_man_text"]
    EMBED["embeddings.embed_text"]
    STORE["store.upsert_page / replace_chunks"]
  end

  subgraph mcp["MCP server (`solaris-mcp`)"]
    TOOLS["search_man · get_man_page · grep_man · list_corpus"]
    QUERIES["db_queries"]
  end

  subgraph db["PostgreSQL + pgvector"]
    PAGES[("doc_pages")]
    CHUNKS[("doc_chunks")]
    QUEUE[("crawl_queue")]
  end

  subgraph external["External"]
    ORACLE["Oracle Solaris 11.4 docs"]
    OPENAI["OpenAI Embeddings API"]
  end

  CD <-->|stdio MCP| TOOLS
  TOOLS --> QUERIES
  QUERIES --> PAGES
  QUERIES --> CHUNKS

  CLI --> HTTP
  FULL --> HTTP
  BOOK --> HTTP
  HTTP --> ORACLE
  HTTP --> PARSER
  PARSER --> CHUNK
  CHUNK --> EMBED
  EMBED --> OPENAI
  CHUNK --> STORE
  EMBED --> STORE
  STORE --> PAGES
  STORE --> CHUNKS
```

#### Ingest pipeline

```mermaid
flowchart TD
  START([solaris-ingest]) --> MODE{zfs · man-full · book}
  MODE -->|zfs| SEED["Load seeds/zfs_man_pages.yaml"]
  MODE -->|man-full| INDEX["Fetch section index pages"]
  MODE -->|book| URL["Single book URL"]

  SEED --> FETCH
  INDEX --> DISCOVER["extract_manpage_urls"]
  DISCOVER --> FETCH
  URL --> FETCH

  FETCH["fetch_text (HTTP + hash)"] --> PARSE["parse_oracle_man_html"]
  PARSE --> UPSERT["upsert_page → doc_pages"]
  UPSERT --> CHUNK["chunk_man_text"]
  CHUNK --> EMBED{OPENAI_API_KEY set?}
  EMBED -->|yes| VEC["embed_text → vector(1536)"]
  EMBED -->|no| SKIP["embedding = NULL"]
  VEC --> REPLACE
  SKIP --> REPLACE["replace_chunks → doc_chunks + tsvector"]
  REPLACE --> COMMIT([commit])
```

#### MCP query flow

```mermaid
sequenceDiagram
  participant C as Claude Desktop
  participant M as solaris-mcp
  participant Q as db_queries
  participant D as PostgreSQL

  C->>M: search_man(query, section?)
  M->>Q: keyword_search()
  Q->>D: JOIN doc_chunks + doc_pages<br/>ts_rank(content_tsv)
  D-->>Q: ranked snippets
  Q-->>M: results
  M-->>C: JSON hits

  C->>M: get_man_page(name, section)
  M->>Q: get_page_by_name_section()
  Q->>D: SELECT doc_pages
  D-->>M: full content_md
  M-->>C: page payload

  C->>M: grep_man(pattern)
  M->>Q: grep_chunks()
  Q->>D: ILIKE on doc_chunks.content
  D-->>M: matching snippets
  M-->>C: JSON hits
```

#### Data model (ER)

```mermaid
erDiagram
  doc_pages ||--o{ doc_chunks : "page_id"

  doc_pages {
    text page_id PK
    text doc_type "man | book"
    text man_name
    text section
    text legacy_section
    text title
    text url
    text content_md
    text content_hash
    timestamptz crawled_at
  }

  doc_chunks {
    bigint id PK
    text page_id FK
    int chunk_index
    text heading
    text content
    vector embedding "1536-dim HNSW"
    tsvector content_tsv "GIN index"
    text url
  }

  crawl_queue {
    text url PK
    text status "queued | fetched | error"
    int priority
    text phase
    text last_error
    timestamptz fetched_at
  }
```

#### Key types (class diagram)

```mermaid
classDiagram
  direction TB

  class Settings {
    +database_url: str
    +openai_api_key: str | None
    +openai_embedding_model: str
  }

  class FetchResult {
    +url: str
    +status_code: int
    +text: str
    +content_hash: str
  }

  class ParsedManPage {
    +title: str
    +man_name: str
    +section: str
    +legacy_section: str | None
    +content_md: str
  }

  class Chunk {
    +heading: str | None
    +content: str
  }

  class EmbeddingResult {
    +vector: list~float~
    +model: str
  }

  class UpsertedPage {
    +page_id: str
  }

  class DiscoveredIndex {
    +section_name: str
    +url: str
  }

  note for Settings "config.get_settings()"

  FetchResult <-- http_client : fetch_text
  ParsedManPage <-- oracle_man_parser : parse_oracle_man_html
  Chunk <-- chunking : chunk_man_text
  EmbeddingResult <-- embeddings : embed_text
  UpsertedPage <-- store : upsert_page
  DiscoveredIndex <-- discover : discover_section_indexes
```

#### CLI entry points

| Command | Module | Role |
|---------|--------|------|
| `solaris-db migrate` | `db/cli.py` | Apply SQL migrations (`001_init.sql`) |
| `solaris-ingest zfs` | `ingest/cli.py` | Seed ZFS man pages + optional embeddings |
| `solaris-ingest man-full` | `ingest/full_man.py` | Discover & ingest all section man pages |
| `solaris-ingest book` | `ingest/books.py` | Phase 2 single book page placeholder |
| `solaris-mcp` | `mcp_server/main.py` | FastMCP stdio server for Claude Desktop |

### Prerequisites

- Docker Desktop
- Python 3.11+

### Quickstart

1) Start Postgres + pgvector

```bash
docker compose up -d
```

2) Create a virtualenv and install this package

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

3) Create tables (first time only)

```bash
solaris-db migrate
```

4) Ingest ZFS man pages (Phase 1a)

```bash
solaris-ingest zfs
```

5) Run the MCP server (stdio)

```bash
solaris-mcp
```

### How to use in Claude Desktop

Complete the [Quickstart](#quickstart) first: Postgres must be running, tables migrated, and at least one ingest finished (`solaris-ingest zfs`).

#### 1. Configure the MCP server

Edit (or create) the Claude Desktop config file:

**macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`

Use the **absolute path** to your venv’s `solaris-mcp` binary. Adjust the repo path if yours differs:

```json
{
  "mcpServers": {
    "solaris-docs": {
      "command": "/Volumes/projects/mcp-connector-pgvector/.venv/bin/solaris-mcp",
      "args": [],
      "env": {
        "DATABASE_URL": "postgresql://solaris:solaris@localhost:5432/solaris_docs",
        "OPENAI_API_KEY": "sk-..."
      }
    }
  }
}
```

| Setting | Required | Notes |
|---------|----------|-------|
| `command` | yes | Full path to `.venv/bin/solaris-mcp` |
| `DATABASE_URL` | yes | Must match your `docker compose` Postgres |
| `OPENAI_API_KEY` | no | Only needed during ingest for embeddings; search works without it |

If you already have other MCP servers, add `"solaris-docs": { ... }` inside the existing `"mcpServers"` object — don’t replace the whole file.

#### 2. Restart Claude Desktop

Quit Claude completely (Cmd+Q), then reopen it. MCP servers load only at startup.

#### 3. Confirm the server is connected

1. Open **Settings → Developer** (or the MCP / integrations panel).
2. Look for **`solaris-docs`** in the MCP server list.
3. Status should be **Connected** with four tools available.

If it shows **Failed** or **Disconnected**, see [Troubleshooting](#troubleshooting) below.

#### 4. Ask Claude in natural language

You don’t call MCP tools yourself — describe what you need and Claude invokes them. Example prompts:

| Goal | Example prompt |
|------|----------------|
| Keyword search | *“Search Solaris 11.4 man pages for zfs snapshot rollback in section 8.”* |
| Full man page | *“Show me the full zfs(8) man page from the indexed corpus.”* |
| Grep a setting | *“Grep the ingested man pages for zfs_arc_max.”* |
| Check coverage | *“How many man pages and chunks are in the solaris-docs corpus?”* |
| Troubleshooting help | *“How do I roll back a ZFS snapshot on Solaris 11.4? Use the local man-page index.”* |

Claude will call `search_man`, `get_man_page`, `grep_man`, or `list_corpus` as needed and cite snippets from the results.

#### 5. Available tools

| Tool | Purpose | Key parameters |
|------|---------|----------------|
| `search_man` | Full-text keyword search (ranked snippets) | `query`, optional `section`, `man_name_prefix`, `limit` (1–20) |
| `get_man_page` | Full man page body | `name`, `section` (e.g. `zfs`, `8`) |
| `grep_man` | Substring match over chunks | `pattern`, optional `section`, `man_name_prefix`, `limit` (1–50) |
| `list_corpus` | Page/chunk counts | none |

**Man section filter:** pass `section` as the number only (`"8"`, `"4"`), not `zfs(8)`.

**Name prefix filter:** `man_name_prefix="zfs"` matches `zfs`, `zfsdb`, etc.

#### 6. Smoke test

After connecting, paste this into a new chat:

> Use the solaris-docs MCP tools: call `list_corpus`, then `search_man` with query `zfs snapshot rollback` and section `8`, then `get_man_page` for zfs section 8.

You should see corpus counts, ranked snippets, and the full `zfs(8)` text (if you ran `solaris-ingest zfs`).

#### Troubleshooting

| Symptom | Fix |
|---------|-----|
| `bad interpreter: .../macp-connector-pgvector/...` | Project was renamed or moved. Run `python3 -m pip install -e .` in the venv to regenerate scripts, or recreate `.venv`. |
| Server fails to start | Run `solaris-mcp` manually in a terminal — errors print to stderr. Check `DATABASE_URL` and that `docker compose up -d` is running. |
| Tools return empty results | Run `solaris-ingest zfs` (or `man-full`). Confirm with `list_corpus` that page count is non-zero. |
| `Not found: name(section)` | That man page isn’t ingested yet. Ingest it or run `solaris-ingest man-full`. |
| Config changes ignored | Fully quit and reopen Claude Desktop (not just close the window). |

**Logs (macOS):** Claude Desktop MCP logs are under `~/Library/Logs/Claude/` — look for `mcp-server-solaris-docs.log` if the server won’t connect.

### Notes

- **Source**: Solaris 11.4 man pages are under the Reference Library CD tree (e.g. `https://docs.oracle.com/cd/E88353_01/html/E72487/zfs-8.html`).
- This project crawls HTML man pages (not `/pdf/`), respects `robots.txt`, and stores `section` plus `legacy_section` so lookups like `ip(4)` can still resolve.

### Phase 2 (books) status

Phase 2 is wired as a minimal placeholder: you can ingest a single Solaris 11.4 HTML book page by URL:

```bash
solaris-ingest book "https://docs.oracle.com/en/operating-systems/solaris/oracle-solaris/11.4/"
```

Once you pick a specific Solaris 11.4 book (e.g. the ZFS administration guide), the next step is to add a dedicated book TOC crawler + cleaner/parser similar to the man-page flow.

