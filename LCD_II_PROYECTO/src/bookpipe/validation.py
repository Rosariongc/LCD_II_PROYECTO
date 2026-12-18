"""Validaciones mínimas tras la extracción: falla temprano si la fuente llega vacía o incompleta."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from bookpipe.base import SourceError


def validate_extract(
    df: pd.DataFrame,
    source: str,
    min_rows: int = 1,
    required_columns: Iterable[str] = (),
) -> pd.DataFrame:
    if df is None or len(df) < min_rows:
        raise SourceError(f"{source}: extracción con {0 if df is None else len(df)} filas (mínimo {min_rows})")
    missing = [c for c in required_columns if c not in df.columns]
    if missing:
        raise SourceError(f"{source}: faltan columnas requeridas {missing}")
    return df
