from __future__ import annotations

import re
from dataclasses import dataclass

from bs4 import BeautifulSoup


_LANG_NULL_RE = re.compile(r"null(English|日本語|简体中文)")


@dataclass(frozen=True)
class ParsedManPage:
    title: str
    man_name: str
    section: str
    legacy_section: str | None
    content_md: str


def _clean_text(text: str) -> str:
    text = _LANG_NULL_RE.sub(r"\1", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_name_and_section(title: str) -> tuple[str, str]:
    # Title usually contains "## zfs(8)" as an H2 heading, but WebFetch text is lossy.
    # Prefer parsing from the page text structure when possible.
    m = re.search(r"\b([A-Za-z0-9_+-]+)\((\d[A-Za-z0-9]*)\)\b", title)
    if m:
        return m.group(1), m.group(2)
    return title.strip(), ""


def parse_oracle_man_html(html: str) -> ParsedManPage:
    soup = BeautifulSoup(html, "lxml")

    h2 = soup.find("h2")
    title = _clean_text(h2.get_text(" ", strip=True)) if h2 else "manpage"
    man_name, section = _extract_name_and_section(title)

    # Oracle’s print view pages tend to have the man content under a main content container.
    main = soup.find(id="main_content") or soup.find("main") or soup.body
    if main is not None and main.name == "a":
        # Oracle uses an empty <a id="main_content"></a> anchor; the content lives in its parent.
        main = main.parent or soup.body
    if main:
        # Preserve heading structure by rewriting headers into Markdown-style headings.
        for tag in main.find_all(["h2", "h3", "h4"]):
            t = tag.get_text(" ", strip=True)
            if not t:
                continue
            level = 2 if tag.name == "h2" else 3 if tag.name == "h3" else 4
            tag.string = f"\n{'#' * level} {t}\n"
        text = main.get_text("\n", strip=True)
    else:
        text = soup.get_text("\n", strip=True)

    text = _clean_text(text)

    # Keep this simple for now: Markdown as plain text with code fences preserved by the HTML-to-text conversion.
    # Later we can structure by headings (Name/Synopsis/Description/...) for better chunking.
    return ParsedManPage(
        title=title,
        man_name=man_name,
        section=section,
        legacy_section=None,
        content_md=text,
    )

