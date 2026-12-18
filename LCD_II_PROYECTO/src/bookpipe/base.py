"""Contrato común para todas las fuentes de ingesta."""

from __future__ import annotations

import re
import unicodedata
from abc import ABC, abstractmethod

import pandas as pd


class SourceError(RuntimeError):
    """Error controlado al extraer datos de una fuente (red, formato, archivo ausente)."""


def normalize_column_name(name: object) -> str:
    """Convierte un nombre de columna a snake_case ASCII: 'Precio (£)' -> 'precio'."""
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^0-9a-zA-Z]+", "_", text.strip().lower())
    return text.strip("_") or "col"


class Source(ABC):
    """Cada conector implementa extract() y devuelve un DataFrame crudo pero con columnas normalizadas."""

    name: str = "base"

    @abstractmethod
    def extract(self) -> pd.DataFrame:
        """Extrae los datos. Debe lanzar SourceError ante fallos controlados."""

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        out.columns = [normalize_column_name(c) for c in out.columns]
        return out
