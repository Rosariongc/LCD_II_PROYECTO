"""Sesión HTTP con reintentos exponenciales y cabeceras identificables."""

from __future__ import annotations

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = "bookpipe-portfolio/0.1 (proyecto de portafolio de ingesta de datos)"
DEFAULT_TIMEOUT = 15  # segundos


def build_session(retries: int = 3, backoff: float = 1.0) -> requests.Session:
    """Reintenta solo GET ante 429 y errores 5xx, con espera creciente (1s, 2s, 4s...)."""
    retry = Retry(
        total=retries,
        backoff_factor=backoff,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )
    session = requests.Session()
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "es, en;q=0.8"})
    return session
