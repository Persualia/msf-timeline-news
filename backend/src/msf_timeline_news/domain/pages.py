from dataclasses import dataclass
from enum import StrEnum


class PageStatus(StrEnum):
    """Lifecycle of a source page in the ingestion pipeline."""

    PENDING = "pending"  # discovered, not downloaded yet
    FETCHED = "fetched"  # raw HTML stored, not parsed yet
    PARSED = "parsed"  # a NewsArticle was extracted from the stored HTML
    ERROR = "error"  # download or parse failed; see the page's error message


@dataclass(frozen=True, slots=True)
class StoredPage:
    """A downloaded page whose raw HTML is kept so it can be re-parsed offline."""

    url: str
    html: str


class PageFetchError(Exception):
    """The page could not be downloaded (after any retries the fetcher applies)."""
