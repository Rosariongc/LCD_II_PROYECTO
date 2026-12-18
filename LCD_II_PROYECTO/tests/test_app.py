"""Pruebas de la Data App con AppTest (sin navegador ni red)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def sample_data(tmp_path, monkeypatch):
    rows = [
        {"id": i, "order_date": pd.Timestamp("2018-01-01") + pd.Timedelta(days=30 * i),
         "product_name": f"Libro {i % 3}", "author": "A", "category": cat, "ship_state": st_,
         "quantity": 1, "item_price": 100.0, "total_amount": 110.0, "profit_inr": 10.0,
         "gross_sales": 100.0, "is_price_outlier": i == 0, "quarter": "2018-T1", "year": 2018}
        for i, (cat, st_) in enumerate([("School", "Lima"), ("College", "Cusco"), ("Competition", "Lima"),
                                        ("School", "Lima"), ("College", "Puno")])
    ]
    path = tmp_path / "ventas_limpias.parquet"
    pd.DataFrame(rows).to_parquet(path, index=False)
    monkeypatch.setenv("BOOKS_DATA_PATH", str(path))
    return path


def test_app_renders_kpis_without_errors(tmp_path, monkeypatch):
    sample_data(tmp_path, monkeypatch)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    labels = [m.label for m in at.metric]
    assert labels == ["Ingreso total", "Pedidos", "Unidades", "Ticket promedio", "Beneficio",
                      "Margen sobre ventas"]
    assert at.metric[1].value == "5"


def test_app_filters_by_category(tmp_path, monkeypatch):
    sample_data(tmp_path, monkeypatch)
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.multiselect[0].set_value(["School"]).run()
    assert not at.exception
    assert at.metric[1].value == "2"


def test_app_filters_by_amount(tmp_path, monkeypatch):
    sample_data(tmp_path, monkeypatch)
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.slider[0].set_value((0, 50)).run()
    assert not at.exception
    assert any("Ningún pedido" in w.value for w in at.warning)


def test_app_shows_warning_when_filters_exclude_everything(tmp_path, monkeypatch):
    sample_data(tmp_path, monkeypatch)
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.multiselect[0].set_value([]).run()
    assert not at.exception
    assert any("Ningún pedido" in w.value for w in at.warning)
