"""Fuente de archivos locales (CSV), por ejemplo el Books Sold Dataset descargado de Kaggle."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from bookpipe.base import Source, SourceError


class CsvSource(Source):
    def __init__(self, path: str | Path, name: str = "csv_local", sep: str = ","):
        self.path = Path(path)
        self.name = name
        self.sep = sep

    def extract(self) -> pd.DataFrame:
        if not self.path.is_file():
            raise SourceError(
                f"Archivo no encontrado: {self.path}. "
                "Descárgalo desde Kaggle y colócalo en esa ruta."
            )
        last_error: UnicodeDecodeError | None = None
        for encoding in ("utf-8-sig", "latin-1"):
            try:
                df = pd.read_csv(self.path, sep=self.sep, encoding=encoding)
            except UnicodeDecodeError as exc:
                last_error = exc
                continue
            except pd.errors.ParserError as exc:
                raise SourceError(f"CSV mal formado {self.path}: {exc}") from exc
            # Filas y columnas completamente vacías (exportaciones de Excel) no son datos.
            df = df.dropna(how="all").dropna(how="all", axis=1)
            return self.normalize(df)
        raise SourceError(f"No se pudo decodificar {self.path}: {last_error}")
