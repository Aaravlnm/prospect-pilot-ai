"""
Web scraper module.

Uses httpx + BeautifulSoup4 to extract meaningful text from company
websites. Targets pages most likely to reveal customer-support signals:
the homepage, /about, /support, /contact, /careers.
"""

from __future__ import annotations

import httpx
from bs4 import BeautifulSoup
from urllib.parse import urljoin

from config import (
    SCRAPE_MAX_CONTENT_LENGTH,
    SCRAPE_MAX_RETRIES,
    SCRAPE_TIMEOUT_SECONDS,
    SCRAPE_USER_AGENT,
)
from logger_setup import get_logger

log = get_logger(__name__)

_HEADERS = {
    "User-Agent": SCRAPE_USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}

# Sub-paths likely to contain support / company-fit signals
_SUBPATHS = ["", "/about", "/support", "/contact", "/careers", "/help"]


def _extract_text(html: str) -> str:
    """Strip tags and collapse whitespace from raw HTML."""
    soup = BeautifulSoup(html, "html.parser")
    # Remove scripts and styles
    for tag in soup(["script", "style", "noscript", "svg", "img", "link", "meta"]):
        tag.decompose()
    text = soup.get_text(separator=" ", strip=True)
    # Collapse runs of whitespace
    return " ".join(text.split())


def _fetch_page(url: str, client: httpx.Client) -> str | None:
    """Fetch a single URL with retries. Returns text or None."""
    for attempt in range(1, SCRAPE_MAX_RETRIES + 1):
        try:
            resp = client.get(url, follow_redirects=True, timeout=SCRAPE_TIMEOUT_SECONDS)
            resp.raise_for_status()
            return _extract_text(resp.text)
        except httpx.TimeoutException:
            log.warning("Timeout fetching %s (attempt %d/%d)", url, attempt, SCRAPE_MAX_RETRIES)
        except httpx.HTTPStatusError as exc:
            log.warning(
                "HTTP %d for %s (attempt %d/%d)",
                exc.response.status_code, url, attempt, SCRAPE_MAX_RETRIES,
            )
        except httpx.RequestError as exc:
            log.warning("Request error for %s: %s (attempt %d/%d)", url, exc, attempt, SCRAPE_MAX_RETRIES)
    return None


def scrape_company(website: str) -> str:
    """
    Scrape a company website and return concatenated text from key pages.

    Returns an empty string on total failure (caller should handle gracefully).
    """
    collected: list[str] = []
    total_len = 0

    with httpx.Client(headers=_HEADERS) as client:
        for path in _SUBPATHS:
            if total_len >= SCRAPE_MAX_CONTENT_LENGTH:
                break
            url = urljoin(website.rstrip("/") + "/", path.lstrip("/"))
            log.info("Scraping %s", url)
            text = _fetch_page(url, client)
            if text:
                collected.append(f"[PAGE: {url}]\n{text}")
                total_len += len(text)

    combined = "\n\n".join(collected)
    # Truncate to budget
    if len(combined) > SCRAPE_MAX_CONTENT_LENGTH:
        combined = combined[:SCRAPE_MAX_CONTENT_LENGTH] + "\n... [truncated]"

    log.info(
        "Scraped %d pages from %s (%d chars total).",
        len(collected), website, len(combined),
    )
    return combined
