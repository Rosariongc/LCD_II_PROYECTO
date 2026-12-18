"""Pruebas de las conclusiones del dashboard: deben salir de los datos recibidos."""

from __future__ import annotations

import pandas as pd

from bookpipe import insights


def pedidos(filas):
    """Cada fila: fecha, título, categoría, estado, precio, beneficio (sin envío)."""
    df = pd.DataFrame(filas, columns=["order_date", "product_name", "category", "ship_state", "gross_sales", "profit_inr"])
    df["order_date"] = pd.to_datetime(df["order_date"])
    df["total_amount"] = df["gross_sales"]
    df["id"] = range(len(df))
    return df


def test_trend_names_best_month_and_compares_full_years():
    filas = [(f"{a}-{m:02}-10", "L", "School", "LIMA", v, 1) for a, v in ((2018, 100), (2019, 150)) for m in range(1, 13)]
    filas.append(("2019-03-15", "L", "School", "LIMA", 300, 1))
    texto = insights.trend_insight(pedidos(filas), "PEN")
    assert "marzo de 2019, con PEN 450" in texto
    assert "En 2019 el ingreso fue 75.0 % mayor que en 2018" in texto


def test_trend_does_not_compare_incomplete_years():
    texto = insights.trend_insight(pedidos([("2018-11-01", "L", "School", "LIMA", 100, 1),
                                            ("2019-01-01", "L", "School", "LIMA", 200, 1)]), "PEN")
    assert "diciembre de 2018, con PEN 0" in texto
    assert "mayor que" not in texto


def test_category_separates_revenue_from_margin():
    texto = insights.category_insight(pedidos([("2018-01-01", "A", "College", "LIMA", 900, 90),
                                               ("2018-01-01", "B", "School", "LIMA", 100, 20)]))
    assert "College genera el mayor ingreso (90.0 % del total), pero su margen es de 10.0 %" in texto
    assert "School, con 20.0 %" in texto


def test_books_and_states_shares():
    df = pedidos([("2018-01-01", f"Libro {i}", "School", "LIMA" if i < 12 else f"E{i}", 800 if i == 0 else 10, 1)
                  for i in range(20)])
    assert "5 de los 20 títulos suman el 84.8 %" in insights.books_insight(df)
    assert "inventario" in insights.books_insight(df)
    assert "Lima concentra el 60.0 % de los pedidos (12)" in insights.states_insight(df)