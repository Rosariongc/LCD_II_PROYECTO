"""Carga de un CSV desde la Data App: lo valida y lo limpia con las mismas reglas del pipeline."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import pandas as pd

from bookpipe.base import SourceError
from bookpipe.csv_source import CsvSource
from bookpipe.transform import transform
from bookpipe.validation import validate_extract

REQUIRED_COLUMNS = ["id", "date", "product_name", "quantity", "currency", "item_price", "shipping_price",
                    "total_amount", "category", "author", "publication", "ship_city", "ship_state",
                    "profit_percentage", "profit_inr", "cost_price"]
ORDER_KEY = ["id", "order_date", "product_name", "total_amount"]


def read_upload(content: bytes, name: str) -> pd.DataFrame:
    """Lee el CSV subido. Acepta coma o punto y coma como separador."""
    header = content.split(b"\n", 1)[0]
    sep = ";" if header.count(b";") > header.count(b",") else ","
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "carga.csv"
        path.write_bytes(content)
        raw = CsvSource(path, name=name, sep=sep).extract()
    return validate_extract(raw, name, required_columns=REQUIRED_COLUMNS)


def process_upload(content: bytes, name: str, current: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Devuelve (datos limpios, reporte). Si se pasa current, suma el archivo a esos datos."""
    raw = read_upload(content, name)
    raw["currency"] = raw["currency"].astype("string").str.strip().str.upper()
    df, report = transform(raw)
    if current is not None:
        total = len(current) + len(df)
        df = pd.concat([current, df], ignore_index=True).drop_duplicates(subset=ORDER_KEY)
        df = df.sort_values("order_date").reset_index(drop=True)
        report["pedidos_repetidos_omitidos"] = total - len(df)
    currencies = sorted(df["currency"].dropna().unique())
    if len(currencies) > 1:
        raise SourceError(f"No se pueden sumar ventas en monedas distintas: {', '.join(currencies)}. "
                          "Usa la opción de reemplazar.")
    return df, report
