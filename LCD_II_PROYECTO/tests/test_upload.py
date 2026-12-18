"""Pruebas de la carga de CSV desde la Data App."""

from __future__ import annotations

import pandas as pd
import pytest

from bookpipe.base import SourceError
from bookpipe.transform import load_raw
from bookpipe.upload import process_upload

HEADER = ("ID,Date,Product-Name,Quantity,Currency,Item Price,Shipping-Price,Total amount,Category,Author,"
          "Publication,Ship-City,Ship-State,Profit Percentage,Profit (INR),Cost Price")
ROW = "1,1/15/2026,Libro A,1,PEN,50,10,60,school,Autor,Editorial,Lima,lima,10,5,45"
ROW_2 = "2,2/20/2026,Libro B,2,PEN,80,10,90,novela juvenil,Autor,Editorial,Cusco,Cusco,10,8,72"


def csv(*rows: str, header: str = HEADER) -> bytes:
    return "\n".join([header, *rows]).encode("utf-8")


def test_upload_replaces_and_keeps_new_categories():
    df, report = process_upload(csv(ROW, ROW_2), "ventas.csv")
    assert len(df) == 2
    assert set(df["category"]) == {"School", "Novela juvenil"}
    assert report["categorias_nuevas"] == ["Novela juvenil"]


def test_upload_accepts_semicolon():
    content = csv(ROW).replace(b",", b";")
    assert len(process_upload(content, "ventas.csv")[0]) == 1


def test_upload_adds_without_repeating_orders():
    current, _ = process_upload(csv(ROW), "a.csv")
    df, report = process_upload(csv(ROW, ROW_2), "b.csv", current)
    assert len(df) == 2
    assert report["pedidos_repetidos_omitidos"] == 1


def test_upload_rejects_mixed_currencies():
    current, _ = process_upload(csv(ROW), "a.csv")
    with pytest.raises(SourceError, match="monedas distintas"):
        process_upload(csv(ROW_2.replace("PEN", "INR")), "b.csv", current)


def test_upload_rejects_missing_columns_and_invalid_dates():
    with pytest.raises(SourceError, match="faltan columnas"):
        process_upload(csv("1,2", header="ID,Date"), "x.csv")
    with pytest.raises(ValueError, match="Ninguna fila es válida"):
        process_upload(csv(ROW.replace("1/15/2026", "2026-01-15")), "x.csv")


def test_load_raw_uses_last_run_unless_all_are_requested(tmp_path):
    for day, value in (("2026-01-01", 1), ("2026-01-02", 2)):
        folder = tmp_path / f"dt={day}"
        folder.mkdir()
        pd.DataFrame({"id": [value]}).to_parquet(folder / "part-1.parquet", index=False)
    assert load_raw(tmp_path)["id"].tolist() == [2]
    assert load_raw(tmp_path, all_runs=True)["id"].tolist() == [1, 2]
