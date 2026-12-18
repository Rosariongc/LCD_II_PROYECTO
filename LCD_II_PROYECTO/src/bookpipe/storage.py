"""Persistencia en Parquet particionado por fuente y fecha: data/raw/<fuente>/dt=AAAA-MM-DD/."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd


def _arrow_friendly(df: pd.DataFrame) -> pd.DataFrame:
    """Parquet exige tipos homogéneos: las columnas de texto mixto pasan a dtype 'string'."""
    out = df.copy()
    for col in out.columns:
        if out[col].dtype == "object":
            out[col] = out[col].astype("string")
    return out


def write_partitioned_parquet(df: pd.DataFrame, root: str | Path, source: str, ts: datetime) -> Path:
    part_dir = Path(root) / source / f"dt={ts:%Y-%m-%d}"
    part_dir.mkdir(parents=True, exist_ok=True)
    out = part_dir / f"part-{ts:%H%M%S%f}.parquet"
    _arrow_friendly(df).to_parquet(out, index=False, compression="snappy", engine="pyarrow")
    return out
