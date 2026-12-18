"""Pruebas de transformación con datos sintéticos (sin red ni archivos grandes)."""

from __future__ import annotations

import pandas as pd
import pytest

from bookpipe.transform import clean_catalog, transform


def raw_row(**overrides) -> dict:
    base = {
        "id": 1, "date": "1/2/2018", "time": "8:57 AM", "gender": 1,
        "gender_f_1665_m_1815": "F", "product_name": "  Libro A ", "quantity": 1,
        "item_price": 100.0, "shipping_price": 10.0, "total_amount": 110.0,
        "profit_percentage": 10, "profit_inr": 10.0, "cost_price": 90.0,
        "category": " School", "author": "Autor", "publication": "Editorial",
        "ship_city": "Lima", "ship_state": "Lima", "date_1": 2,
        "_source": "kaggle_books_sold", "_ingested_at": "t1", "_batch_id": "b1",
    }
    base.update(overrides)
    return base


def test_dates_categories_and_derived_columns():
    df, report = transform(pd.DataFrame([raw_row()]))
    assert df.loc[0, "order_date"] == pd.Timestamp("2018-01-02")
    assert df.loc[0, "quarter"] == "2018-T1"
    assert df.loc[0, "category"] == "School"
    assert df.loc[0, "product_name"] == "Libro A"
    assert df.loc[0, "gross_sales"] == 100.0
    assert df.loc[0, "profit_margin_pct"] == pytest.approx(10.0)
    assert report["categorias_nuevas"] == []
    assert report["genero_flag_y_etiqueta_coinciden"] is True


def test_exact_duplicates_removed_ignoring_metadata():
    rows = pd.DataFrame([raw_row(), raw_row(_batch_id="b2", _ingested_at="t2")])
    df, report = transform(rows)
    assert len(df) == 1
    assert report["duplicados_exactos_eliminados"] == 1


def test_rows_with_missing_key_values_are_excluded():
    rows = pd.DataFrame([raw_row(), raw_row(id=2, item_price=None)])
    df, report = transform(rows)
    assert len(df) == 1
    assert report["filas_excluidas_por_nulos_clave"] == 1


def test_business_rule_violations_are_reported():
    rows = pd.DataFrame([raw_row(profit_inr=99.0), raw_row(id=2, total_amount=500.0)])
    _, report = transform(rows)
    assert report["reglas"]["beneficio_inconsistente"] == 1
    assert report["reglas"]["total_inconsistente"] == 1


def test_item_price_already_includes_quantity():
    rows = pd.DataFrame([raw_row(quantity=2, item_price=200.0, shipping_price=10.0,
                                 total_amount=210.0, profit_inr=20.0, cost_price=180.0)])
    df, report = transform(rows)
    assert report["reglas"]["total_inconsistente"] == 0
    assert df.loc[0, "gross_sales"] == 200.0
    assert df.loc[0, "unit_price"] == 100.0
    assert df.loc[0, "profit_margin_pct"] == pytest.approx(10.0)


def test_states_are_unified():
    names = ["DELHI", "New delhi", " Tamilnadu", "TAMIL  NADU", "UP"]
    df, report = transform(pd.DataFrame([raw_row(id=i, ship_state=n) for i, n in enumerate(names)]))
    assert sorted(df["ship_state"].unique()) == ["DELHI", "TAMIL NADU", "UTTAR PRADESH"]
    assert report["estados_antes"] == 5 and report["estados_despues"] == 3


def test_clean_catalog_removes_repeated_keys_and_empty_titles():
    raw = pd.DataFrame({"ol_key": ["a", "a", "b"], "title": ["Libro ", "Libro", None]})
    df = clean_catalog(raw, "ol_key")
    assert df["title"].tolist() == ["Libro"]


def test_price_outliers_are_flagged_not_removed():
    prices = [100.0] * 9 + [10_000.0]
    rows = pd.DataFrame([raw_row(id=i, item_price=p, profit_inr=p * 0.1, cost_price=p * 0.9,
                                 total_amount=p + 10) for i, p in enumerate(prices, start=1)])
    df, report = transform(rows)
    assert len(df) == 10
    assert report["precios_atipicos_marcados"] == 1
    assert df["is_price_outlier"].sum() == 1
