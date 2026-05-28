from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urljoin

from bs4 import BeautifulSoup


@dataclass(frozen=True)
class DiscoveredIndex:
    section_name: str
    url: str


def discover_section_indexes(reference_root_html: str, reference_root_url: str) -> list[DiscoveredIndex]:
    """
    Discover man section index pages from the Oracle Solaris 11.4 Reference Library root.
    This is intentionally heuristic: Oracle changes the TOC HTML occasionally.
    """
    soup = BeautifulSoup(reference_root_html, "lxml")
    indexes: list[DiscoveredIndex] = []
    for a in soup.find_all("a"):
        text = (a.get_text(" ", strip=True) or "").lower()
        href = a.get("href")
        if not href:
            continue
        if "man pages section" in text and href.endswith("index.html"):
            indexes.append(DiscoveredIndex(section_name=text, url=urljoin(reference_root_url, href)))
    # De-dupe by URL.
    seen = set()
    out: list[DiscoveredIndex] = []
    for idx in indexes:
        if idx.url in seen:
            continue
        seen.add(idx.url)
        out.append(idx)
    return out


def extract_manpage_urls(section_index_html: str, section_index_url: str) -> list[str]:
    soup = BeautifulSoup(section_index_html, "lxml")
    urls: list[str] = []
    for a in soup.find_all("a"):
        href = a.get("href")
        if not href:
            continue
        if href.endswith(".html") and "-" in href:
            urls.append(urljoin(section_index_url, href))
    # De-dupe while preserving order.
    seen = set()
    out: list[str] = []
    for u in urls:
        if u in seen:
            continue
        seen.add(u)
        out.append(u)
    return out

