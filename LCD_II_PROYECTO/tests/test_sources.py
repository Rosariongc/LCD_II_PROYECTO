"""Pruebas sin red: se usan fixtures HTML/JSON y sesiones falsas."""

from __future__ import annotations

import pandas as pd
import pytest
import requests

from bookpipe.api_source import OpenLibrarySource
from bookpipe.base import SourceError, normalize_column_name
from bookpipe.cloud_source import S3CsvSource
from bookpipe.csv_source import CsvSource
from bookpipe.scraper_source import BooksToScrapeSource, parse_catalogue_page, parse_price
from bookpipe.validation import validate_extract

PRODUCT_HTML = """
<html><body><ol>
<li><article class="product_pod">
  <div class="image_container"><a href="the-coming-woman_978-1/index.html"><img alt="x"></a></div>
  <p class="star-rating Three"><i></i></p>
  <h3><a href="the-coming-woman_978-1/index.html" title="The Coming Woman: A Novel">The Coming...</a></h3>
  <div class="product_price">
    <p class="price_color">&pound;17.46</p>
    <p class="instock availability"><i class="icon-ok"></i> In stock</p>
  </div>
</article></li>
</ol></body></html>
"""


class FakeResponse:
    def __init__(self, payload=None, status=200, text=""):
        self._payload = payload
        self.status_code = status
        self.text = text
        self.encoding = None

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        if self._payload is None:
            raise ValueError("sin JSON")
        return self._payload


class FakeSession:
    """Devuelve respuestas en orden y guarda los parámetros de cada llamada."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, timeout=None, **_):
        self.calls.append({"url": url, "params": params})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


# --- utilidades -------------------------------------------------------------

@pytest.mark.parametrize(
    "raw, expected",
    [("Precio (£)", "precio"), ("  Año de publicación ", "ano_de_publicacion"), ("ISBN-13", "isbn_13"), ("", "col")],
)
def test_normalize_column_name(raw, expected):
    assert normalize_column_name(raw) == expected


def test_parse_price_handles_currency_symbol():
    assert parse_price("£51.77") == 51.77
    assert parse_price("sin precio") is None


def test_validate_extract_rejects_empty_and_missing_columns():
    with pytest.raises(SourceError, match="0 filas"):
        validate_extract(pd.DataFrame(), "t")
    with pytest.raises(SourceError, match="faltan columnas"):
        validate_extract(pd.DataFrame({"a": [1]}), "t", required_columns=["b"])
    df = pd.DataFrame({"a": [1]})
    assert validate_extract(df, "t", required_columns=["a"]) is df


# --- CSV --------------------------------------------------------------------

def test_csv_source_normalizes_headers(tmp_path):
    path = tmp_path / "books.csv"
    path.write_text("Book Title,Units Sold\nDune,10\n", encoding="utf-8")
    df = CsvSource(path).extract()
    assert list(df.columns) == ["book_title", "units_sold"]
    assert len(df) == 1


def test_csv_source_drops_fully_empty_rows(tmp_path):
    path = tmp_path / "vacio.csv"
    path.write_text("ID,Title\n,\n,\n", encoding="utf-8")
    df = CsvSource(path).extract()
    assert len(df) == 0


def test_csv_source_missing_file_raises_clear_error(tmp_path):
    with pytest.raises(SourceError, match="Archivo no encontrado"):
        CsvSource(tmp_path / "no_existe.csv").extract()


# --- API Open Library -------------------------------------------------------

def test_openlibrary_maps_docs_and_paginates():
    page1 = {"docs": [
        {"key": "/works/1", "title": "Growth Hacking", "author_name": ["A", "B"],
         "first_publish_year": 2010, "isbn": ["0123456789", "9780123456789"],
         "subject": ["Marketing"], "language": ["eng"], "edition_count": 3},
        {"key": "/works/2", "title": "Sin autor"},
    ]}
    session = FakeSession([FakeResponse(page1)])
    src = OpenLibrarySource(query="marketing", max_pages=1, page_size=2, session=session)
    df = src.extract()

    assert len(session.calls) == 1  # max_pages alcanzado
    assert session.calls[0]["params"]["q"] == "marketing"
    assert df.loc[0, "author"] == "A; B"
    assert df.loc[0, "isbn13"] == "9780123456789"
    assert pd.isna(df.loc[1, "author"])


def test_openlibrary_stops_when_last_page_is_short():
    session = FakeSession([FakeResponse({"docs": [{"key": "/works/1", "title": "T"}]})])
    OpenLibrarySource(query="x", max_pages=5, page_size=100, session=session).extract()
    assert len(session.calls) == 1


def test_openlibrary_http_error_becomes_source_error():
    session = FakeSession([FakeResponse(status=500)])
    with pytest.raises(SourceError, match="página 1"):
        OpenLibrarySource(query="x", session=session).extract()


# --- Web scraping -----------------------------------------------------------

def test_parse_catalogue_page_extracts_book_fields():
    rows = parse_catalogue_page(PRODUCT_HTML)
    assert rows == [{
        "title": "The Coming Woman: A Novel",
        "detail_url": "https://books.toscrape.com/catalogue/the-coming-woman_978-1/index.html",
        "price_gbp": 17.46,
        "rating": 3,
        "availability": "In stock",
    }]


def test_scraper_stops_on_404_and_respects_max_pages():
    session = FakeSession([FakeResponse(text=PRODUCT_HTML), FakeResponse(status=404)])
    src = BooksToScrapeSource(max_pages=5, delay_seconds=0, session=session)
    df = src.extract()
    assert len(df) == 1
    assert len(session.calls) == 2


def test_scraper_network_error_becomes_source_error():
    session = FakeSession([requests.ConnectionError("sin red")])
    with pytest.raises(SourceError, match="Error de red"):
        BooksToScrapeSource(max_pages=1, delay_seconds=0, session=session).extract()


# --- Cloud S3 (cliente falso) -----------------------------------------------

class FakeS3:
    def __init__(self, body=b"", error=None):
        self._body = body
        self._error = error

    def get_object(self, Bucket, Key):
        if self._error:
            raise self._error
        import io
        return {"Body": io.BytesIO(self._body)}


def test_s3_source_reads_csv_from_client():
    client = FakeS3(body=b"Title,Price\nDune,9.5\n")
    df = S3CsvSource("bucket", "raw/x.csv", client=client).extract()
    assert list(df.columns) == ["title", "price"]
    assert df.loc[0, "price"] == 9.5


def test_s3_source_wraps_client_errors():
    client = FakeS3(error=RuntimeError("AccessDenied"))
    with pytest.raises(SourceError, match="AccessDenied"):
        S3CsvSource("bucket", "raw/x.csv", client=client).extract()
