"""Fuente de web scraping: books.toscrape.com (sitio de práctica diseñado para scraping)."""

from __future__ import annotations

import re
import time
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup

from bookpipe.base import Source, SourceError
from bookpipe.http_client import DEFAULT_TIMEOUT, build_session

BASE_URL = "https://books.toscrape.com/catalogue/"
RATING_WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}


def parse_price(text: str) -> float | None:
    """'£51.77' -> 51.77. Ignora el símbolo de moneda y separadores."""
    match = re.search(r"\d+(?:\.\d+)?", text.replace(",", ""))
    return float(match.group(0)) if match else None


def parse_catalogue_page(html: str) -> list[dict]:
    """Parser puro (sin red): extrae una fila por libro de una página del catálogo."""
    soup = BeautifulSoup(html, "html.parser")
    rows: list[dict] = []
    for article in soup.select("article.product_pod"):
        link = article.select_one("h3 a")
        price = article.select_one("p.price_color")
        rating = article.select_one("p.star-rating")
        availability = article.select_one("p.availability")
        rating_word = next((c for c in rating.get("class", []) if c in RATING_WORDS), None) if rating else None
        rows.append(
            {
                "title": link.get("title") if link else None,
                "detail_url": urljoin(BASE_URL, link["href"]) if link else None,
                "price_gbp": parse_price(price.get_text(strip=True)) if price else None,
                "rating": RATING_WORDS.get(rating_word),
                "availability": availability.get_text(strip=True) if availability else None,
            }
        )
    return rows


class BooksToScrapeSource(Source):
    name = "web_books_toscrape"

    def __init__(
        self,
        max_pages: int = 2,
        delay_seconds: float = 1.0,
        session: requests.Session | None = None,
    ):
        if max_pages < 1:
            raise ValueError("max_pages debe ser >= 1")
        self.max_pages = max_pages
        self.delay_seconds = delay_seconds  # cortesía: pausa entre peticiones
        self.session = session or build_session()

    def extract(self) -> pd.DataFrame:
        rows: list[dict] = []
        for page in range(1, self.max_pages + 1):
            html = self._fetch(f"{BASE_URL}page-{page}.html")
            if html is None:  # 404 = no hay más páginas
                break
            rows.extend(parse_catalogue_page(html))
            time.sleep(self.delay_seconds)
        if not rows:
            raise SourceError("El scraper no obtuvo libros; revisa la URL o el HTML de la página")
        return self.normalize(pd.DataFrame(rows))

    def _fetch(self, url: str) -> str | None:
        try:
            resp = self.session.get(url, timeout=DEFAULT_TIMEOUT)
        except requests.RequestException as exc:
            raise SourceError(f"Error de red en {url}: {exc}") from exc
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise SourceError(f"HTTP {resp.status_code} en {url}")
        resp.encoding = "utf-8"
        return resp.text
