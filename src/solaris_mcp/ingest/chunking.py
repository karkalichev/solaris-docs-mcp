from __future__ import annotations

import re
from dataclasses import dataclass


_HEADING_RE = re.compile(r"^(Name|Synopsis|Description|Options|Examples|Attributes|See Also)$", re.I)


@dataclass(frozen=True)
class Chunk:
    heading: str | None
    content: str


def chunk_man_text(content_md: str) -> list[Chunk]:
    """
    Chunk Oracle man-page text into section-based chunks.

    Oracle pages use headings like "### Name" and "### Synopsis" in HTML; our parser
    flattens to text, so we look for those heading lines.
    """
    lines = [ln.rstrip() for ln in content_md.splitlines()]
    chunks: list[Chunk] = []

    cur_heading: str | None = None
    buf: list[str] = []

    def flush() -> None:
        nonlocal buf
        text = "\n".join(buf).strip()
        if text:
            chunks.append(Chunk(heading=cur_heading, content=text))
        buf = []

    for ln in lines:
        stripped = ln.strip()
        if stripped.startswith("### "):
            flush()
            cur_heading = stripped.removeprefix("### ").strip() or None
            continue

        if _HEADING_RE.match(stripped) and (not buf):
            # Sometimes headings appear without ###, keep a light heuristic.
            cur_heading = stripped
            continue

        buf.append(ln)

    flush()

    # Fallback: if we failed to detect headings, return a single chunk.
    if not chunks:
        text = content_md.strip()
        return [Chunk(heading=None, content=text)] if text else []

    return chunks

