"""Fuente API REST: Open Library Search API (pública, sin API key)."""

from __future__ import annotations

from typing import Any

import pandas as pd
import requests

from bookpipe.base import Source, SourceError
from bookpipe.http_client import DEFAULT_TIMEOUT, build_session

OPEN_LIBRARY_URL = "https://openlibrary.org/search.json"
FIELDS = "key,title,author_name,first_publish_year,isbn,subject,language,edition_count"


class OpenLibrarySource(Source):
    name = "api_openlibrary"

    def __init__(
        self,
        query: str,
        max_pages: int = 2,
        page_size: int = 100,
        session: requests.Session | None = None,
    ):
        if max_pages < 1:
            raise ValueError("max_pages debe ser >= 1")
        self.query = query
        self.max_pages = max_pages
        self.page_size = page_size
        self.session = session or build_session()

    def extract(self) -> pd.DataFrame:
        rows: list[dict[str, Any]] = []
        for page in range(1, self.max_pages + 1):
            docs = self._fetch_page(page).get("docs", [])
            rows.extend(self._to_row(doc) for doc in docs)
            if len(docs) < self.page_size:  # última página alcanzada
                break
        if not rows:
            raise SourceError(f"Open Library no devolvió resultados para '{self.query}'")
        return self.normalize(pd.DataFrame(rows))

    def _fetch_page(self, page: int) -> dict[str, Any]:
        params = {"q": self.query, "page": page, "limit": self.page_size, "fields": FIELDS}
        try:
            resp = self.session.get(OPEN_LIBRARY_URL, params=params, timeout=DEFAULT_TIMEOUT)
            resp.raise_for_status()
            return resp.json()
        except (requests.RequestException, ValueError) as exc:
            raise SourceError(f"Fallo en Open Library (página {page}): {exc}") from exc

    @staticmethod
    def _to_row(doc: dict[str, Any]) -> dict[str, Any]:
        authors = doc.get("author_name") or []
        subjects = doc.get("subject") or []
        languages = doc.get("language") or []
        isbns = doc.get("isbn") or []
        isbn13 = next((i for i in isbns if len(str(i)) == 13), None)
        return {
            "ol_key": doc.get("key"),
            "title": doc.get("title"),
            "author": "; ".join(authors) or None,
            "first_publish_year": doc.get("first_publish_year"),
            "isbn13": isbn13 or (isbns[0] if isbns else None),
            "subjects": "; ".join(subjects[:10]) or None,
            "languages": "; ".join(languages) or None,
            "edition_count": doc.get("edition_count"),
        }
